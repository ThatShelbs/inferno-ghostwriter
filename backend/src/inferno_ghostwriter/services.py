"""Wiring: one place that builds every long-lived service the API uses."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from sqlalchemy import Engine
from sqlmodel import Session

from inferno_ghostwriter.config import ImageRouting, SecondaryProvider, SecondarySettings, Settings
from inferno_ghostwriter.db import AppSetting, Job, make_engine
from inferno_ghostwriter.idealab.collect import HttpSignalCollector, NoSignalCollector, SignalCollector
from inferno_ghostwriter.images import ImageService
from inferno_ghostwriter.images.service import STOPPED_PENDING
from inferno_ghostwriter.jobs import JobContext, JobFn, JobManager
from inferno_ghostwriter.kit import GitHubCLI, KitContext
from inferno_ghostwriter.legacy import LEGACY_KEYRING_SERVICE, copy_legacy_secrets
from inferno_ghostwriter.llm import LLM
from inferno_ghostwriter.llm.auth import ClaudeAuth
from inferno_ghostwriter.llm.claude import ClaudeLLM
from inferno_ghostwriter.llm.claude_code import ClaudeCodeLLM
from inferno_ghostwriter.llm.router import RoutingLLM
from inferno_ghostwriter.llm.secondary import SecondaryCLI
from inferno_ghostwriter.published.reader import HttpPublishedReader, NoPublishedReader, PublishedReader
from inferno_ghostwriter.repos.facts import HttpGitHubFacts, NoGitHubFacts
from inferno_ghostwriter.repos.reader import RepoReaders
from inferno_ghostwriter.repos.snapshot import RepoStore
from inferno_ghostwriter.sandbox import LocalSandbox, NoSandbox, Sandbox
from inferno_ghostwriter.secrets import KeyringSecretStore, SecretStore
from inferno_ghostwriter.sources.github import GitRepoCloner, NoRepoCloner
from inferno_ghostwriter.sources.service import SourceContext, SourceReaders
from inferno_ghostwriter.sources.web import HttpSocialReader, WebSourceReader
from inferno_ghostwriter.storage import Storage
from inferno_ghostwriter.writer.links import HttpLinkChecker, LinkChecker, NoLinkChecker
from inferno_ghostwriter.writer.pages import HttpPageReader, NoPageReader, PageReader

# Settings the user can change in the app; persisted in the app_setting table.
RUNTIME_SETTINGS = (
    "claude_connection",
    "model",
    "use_fallbacks",
    "secondary",
    "revision_passes",
    "ai_detection",
    "detector_models",
    "humanize_rounds",
    "reference_max_searches",
    "check_reference_links",
    "image_quality",
    "allow_code_execution",
)


@dataclass
class Services:
    settings: Settings
    engine: Engine
    storage: Storage
    secrets: SecretStore
    auth: ClaudeAuth
    secondary: dict[SecondaryProvider, SecondaryCLI]
    llm: LLM
    images: ImageService
    jobs: JobManager
    # Checks that reference URLs still exist; tests and demo mode trust every link instead of going online.
    links: LinkChecker
    # Reads a page the author pastes as a reference; tests and demo mode use a canned page.
    pages: PageReader
    # Reads the Idea Lab's free feeds; tests and demo mode use canned items instead of going online.
    signals: SignalCollector
    # The author's own GitHub CLI for pushing hands-on kits; tests and demo mode have none (or a fake).
    github: GitHubCLI
    # Runs the example code behind hands-on images; used only while ``settings.allow_code_execution`` is on.
    sandbox: Sandbox
    # Reads the repos, folders, pages and posts a post is about (see sources/); tests and demo mode never go online.
    sources: SourceReaders
    # Reads a published story back ("Sync from published"); tests and demo mode never go online.
    published: PublishedReader

    @property
    def kit(self) -> KitContext:
        return KitContext(engine=self.engine, llm=self.llm, settings=self.settings, storage=self.storage, github=self.github)

    @property
    def source_context(self) -> SourceContext:
        return SourceContext(engine=self.engine, llm=self.llm, settings=self.settings, readers=self.sources, storage=self.storage)

    def write_post_job(self, project_id: int, on_error: Callable[[Exception], None] | None = None) -> JobFn:
        """The ``generate_post`` job for one post (a new post, "Regenerate", a series part). ``on_error`` sees the real
        exception (a usage limit, say), which the job's stored error string loses."""

        async def run(ctx: JobContext) -> dict[str, Any]:
            from inferno_ghostwriter.writer import generate_article  # the writer imports much of the app

            try:
                return await generate_article(
                    engine=self.engine,
                    llm=self.llm,
                    settings=self.settings,
                    images=self.images,
                    project_id=project_id,
                    ctx=ctx,
                    links=self.links,
                    sandbox=self.sandbox,
                    sources=self.source_context,
                )
            except Exception as exc:
                if on_error is not None:
                    on_error(exc)
                raise

        return run

    def save_runtime_setting(self, key: str, value: Any) -> None:
        if key not in RUNTIME_SETTINGS:
            raise KeyError(key)
        with Session(self.engine) as session:
            row = session.get(AppSetting, key) or AppSetting(key=key)
            row.value = value.model_dump() if isinstance(value, SecondarySettings) else value
            session.add(row)
            session.commit()
        setattr(self.settings, key, value)
        if key == "image_quality":
            self.settings.apply_image_quality()


def _upgraded(secondary: Any) -> Any:
    """Saved optional-model settings with image shares from before GPT painted first moved to the new defaults."""
    if isinstance(secondary, dict) and isinstance(secondary.get("images"), dict):
        return {**secondary, "images": ImageRouting.upgrade(secondary["images"])}
    return secondary


def load_runtime_settings(engine: Engine, settings: Settings) -> None:
    with Session(engine) as session:
        for key in RUNTIME_SETTINGS:
            row = session.get(AppSetting, key)
            if row is not None and row.value is not None:
                value = SecondarySettings.model_validate(_upgraded(row.value)) if key == "secondary" else row.value
                setattr(settings, key, value)
        settings.apply_image_quality()
        # Older versions had one switch for both trained detectors ("deep_check"): keep them selected for those authors.
        old = session.get(AppSetting, "deep_check")
        if old is not None and old.value is True and session.get(AppSetting, "detector_models") is None:
            settings.detector_models = ["light", "curvature", "classifier"]


def _local_sandbox() -> Sandbox:
    """Runs example code with uv; without uv there is nothing to run it with, so hands-on images explain that."""
    from inferno_ghostwriter.authenticity.local_detector import find_uv

    uv = find_uv()
    return LocalSandbox(uv) if uv else NoSandbox(unavailable="Running example code needs uv, which was not found on this computer.")


def _tidy_stopped(jobs: JobManager, images: ImageService, job: Job) -> None:
    """Images a stopped job had still to draw say so instead of waiting forever (unless another job will draw them)."""
    if job.project_id is None:
        return
    others = {i for other, ids, _stages in jobs.images_in_progress(job.project_id) if other.id != job.id for i in ids}
    images.fail_pending(job.project_id, STOPPED_PENDING, skip=others)


def build_services(
    settings: Settings,
    *,
    secrets: SecretStore | None = None,
    llm: LLM | None = None,
    auth: ClaudeAuth | None = None,
    inline_jobs: bool = False,
    links: LinkChecker | None = None,
    pages: PageReader | None = None,
    signals: SignalCollector | None = None,
    github: GitHubCLI | None = None,
    sandbox: Sandbox | None = None,
    sources: SourceReaders | None = None,
    published: PublishedReader | None = None,
) -> Services:
    # Only the real Claude finds real links worth checking; a stand-in LLM (tests, demo mode) never goes online.
    online = llm is None and not settings.demo
    links = links or (HttpLinkChecker() if online else NoLinkChecker())
    pages = pages or (HttpPageReader() if online else NoPageReader())
    published = published or (HttpPublishedReader() if online else NoPublishedReader())
    if sources is None:
        cloner = GitRepoCloner.discover() if online else NoRepoCloner()
        sources = SourceReaders(
            cloner=cloner,
            web=WebSourceReader(pages, HttpSocialReader() if online else None),
            repos=RepoReaders(RepoStore(settings.data_dir / "repos", cloner), HttpGitHubFacts() if online else NoGitHubFacts()),
        )
    elif sources.repos is None:
        sources.repos = RepoReaders(RepoStore(settings.data_dir / "repos", sources.cloner), NoGitHubFacts())
    signals = signals or (HttpSignalCollector() if llm is None and not settings.demo else NoSignalCollector())
    llm_is_stand_in = llm is not None
    github = github or (GitHubCLI.discover() if llm is None and not settings.demo else GitHubCLI(None))
    engine = make_engine(settings.db_path)
    load_runtime_settings(engine, settings)
    storage = Storage(settings.data_dir)
    if settings.demo:
        from inferno_ghostwriter.demo import FakeLLM
        from inferno_ghostwriter.secrets import MemorySecretStore

        secrets = secrets or MemorySecretStore({"anthropic_api_key": "demo-mode"})
        llm = llm or FakeLLM(delay=0.03, showcase=True)
    if secrets is None:
        secrets = KeyringSecretStore(settings.keyring_service)
        copy_legacy_secrets(secrets, KeyringSecretStore(LEGACY_KEYRING_SERVICE))
    auth = auth or ClaudeAuth(secrets)
    secondary: dict[SecondaryProvider, SecondaryCLI] = {
        "codex": SecondaryCLI("codex", discover=llm is None),
        "gemini": SecondaryCLI("gemini", discover=llm is None),
    }
    llm = llm or RoutingLLM(
        settings,
        api=ClaudeLLM(settings, auth.build_client),
        subscription=ClaudeCodeLLM(settings, auth.claude_code),
        secondary=secondary,
        claude_ready=lambda: auth.status(settings.claude_connection).signed_in,
    )
    sandbox = sandbox or (NoSandbox() if llm_is_stand_in or settings.demo else _local_sandbox())
    images = ImageService(
        engine=engine, llm=llm, settings=settings, storage=storage, sandbox=lambda: sandbox if settings.allow_code_execution else None
    )
    jobs = JobManager(engine, inline=inline_jobs)
    jobs.on_stopped = lambda job: _tidy_stopped(jobs, images, job)
    return Services(
        settings=settings,
        engine=engine,
        storage=storage,
        secrets=secrets,
        auth=auth,
        secondary=secondary,
        llm=llm,
        images=images,
        jobs=jobs,
        links=links,
        pages=pages,
        signals=signals,
        github=github,
        sandbox=sandbox,
        sources=sources,
        published=published,
    )
