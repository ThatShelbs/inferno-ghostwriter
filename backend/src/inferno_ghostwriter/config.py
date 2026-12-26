"""Application settings.

Every value has a smart default so Inferno Ghostwriter runs with zero configuration.
Values can be overridden with ``INFERNO_GHOSTWRITER_*`` environment variables or a
``.env`` file at the repository root.
"""

from __future__ import annotations

import os
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any, ClassVar, Literal

from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from inferno_ghostwriter.legacy import adopt_legacy_env, move_legacy_app_folder

# backend/src/inferno_ghostwriter/config.py -> repository root is three levels above the package.
REPO_ROOT = Path(__file__).resolve().parents[3]

# The Windows installer build (PyInstaller, see packaging/) has no repository: the web app ships
# inside the bundle and user data lives in %LOCALAPPDATA%\Inferno Ghostwriter.
FROZEN = bool(getattr(sys, "frozen", False))
adopt_legacy_env()  # PROSEFERNO_* from before the rename
if FROZEN:
    BUNDLE_DIR = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    HOME_DIR = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "Inferno Ghostwriter"
    FRONTEND_DIST = BUNDLE_DIR / "frontend_dist"
    move_legacy_app_folder(HOME_DIR)
else:
    HOME_DIR = REPO_ROOT
    FRONTEND_DIST = REPO_ROOT / "frontend" / "dist"

Effort = Literal["low", "medium", "high", "xhigh", "max"]
ImageQuality = Literal["lean", "max"]


@dataclass(frozen=True)
class Fanout:
    """How much an image room draws: opener builds, in-body candidates, and how many finalists get the judge's fix."""

    builds: int
    body_candidates: int
    refine: int
    refine_below: float
    # A body image whose best picture still scores below this after refining gets one try at a different kind of
    # picture (another template, a chart, a slide), kept only if the judge prefers it (``BodyRoom.escalate``).
    escalate_below: float = 6.5


QUALITY_FANOUT: dict[str, Fanout] = {"lean": Fanout(3, 2, 1, 8.0, 6.5), "max": Fanout(6, 3, 3, 11.0, 7.5)}

# A persona's own image quality (``Persona.image_quality``) for the image job running now; None = the app setting.
_quality: ContextVar[str | None] = ContextVar("image_quality", default=None)


@contextmanager
def image_quality(quality: str | None) -> Iterator[None]:
    """Use ``quality`` ("lean" | "max") for the image work inside the block; "" or None keeps the app setting."""
    token = _quality.set(quality if quality in QUALITY_FANOUT else None)
    try:
        yield
    finally:
        _quality.reset(token)


def fanout(settings: Settings) -> Fanout:
    """The fan-out in force: the running persona's own quality when it has one, else the app's (``Settings``)."""
    chosen = _quality.get()
    if chosen is not None:
        return QUALITY_FANOUT[chosen]
    escalate = QUALITY_FANOUT.get(settings.image_quality, QUALITY_FANOUT["lean"]).escalate_below
    return Fanout(settings.image_builds, settings.image_body_candidates, settings.image_refine, settings.image_refine_below, escalate)


# "api": Anthropic API (Console credits). "subscription": the user's Claude Pro/Max plan via Claude Code.
Connection = Literal["api", "subscription"]
SecondaryProvider = Literal["codex", "gemini"]
WritingProvider = Literal["claude", "codex", "gemini"]


ImageRoute = Literal["auto", "claude", "codex", "gemini"]
# How one job's pictures are made: ``auto`` follows the model and Settings (the painting shares), ``paint`` has GPT
# image generation paint every candidate it can, ``draw`` has code draw them (no painting).
ImageMedium = Literal["auto", "paint", "draw"]


class ImageRouting(BaseModel):
    """Which model does each kind of image work. ``auto`` picks by fit among the signed-in optional models and
    falls back to Claude: pitches (text) and JSON specs (charts, diagram/template fills, art settings, meme
    restages) go to GPT or Gemini, the vision judge to GPT (it can see the pictures), and hand-drawn SVG
    (editorial, illustration, icon, screenshot) stays with Claude unless GPT paints the slot (the shares below)."""

    pitch: ImageRoute = "auto"
    design: ImageRoute = "auto"
    svg: ImageRoute = "auto"
    judge: ImageRoute = "auto"
    # Master switch for GPT's own image generation (Codex only).
    raster: bool = True
    # With GPT signed in and ``raster`` on, these shares of the eligible images are generated natively by GPT
    # instead of drawn by code from Claude's design (``images/raster.use_native``). Chosen per slot by a stable hash
    # that changes with each redraw; never both ways for one candidate. 0 = never, 1 = every eligible image (the
    # default: people and creatures only ever appear in paintings, so a drawn slot shows objects, systems and data).
    # Illustrations, icons and the opener's visual metaphors:
    native_share: float = Field(default=1.0, ge=0, le=1)
    # Closing and opening memes in famous, comic and caption formats (chart and artifact memes stay code-drawn):
    meme_share: float = Field(default=1.0, ge=0, le=1)
    # Abstract data art openers:
    art_share: float = Field(default=1.0, ge=0, le=1)
    # Cheat sheet openers (and cheat-sheet diagrams), painted from the exact words Claude writes:
    cheat_share: float = Field(default=1.0, ge=0, le=1)
    # Icon images: half painted, half code-drawn (labelled icon rows and slides), so a post's icons vary:
    icon_share: float = Field(default=0.5, ge=0, le=1)
    # In-body diagrams with no numbers from the post: this share gets one extra candidate painted as an infographic,
    # words included, judged beside the code-drawn ones (a misspelled one never wins):
    infographic_share: float = Field(default=0.35, ge=0, le=1)
    # Show GPT the reference library's style sheets (the character kit, the author's data art and cheat sheet, meme
    # settings) with each painting, so it paints in the author's favourite looks (``images/paint_refs.py``).
    style_refs: bool = True

    # Shares that were once the defaults. Saved settings still holding one (the author never changed it) follow the
    # default as it moves (``upgrade``); any other share is the author's own and stays.
    OLD_SHARES: ClassVar[dict[str, tuple[float, ...]]] = {
        "native_share": (0.6, 0.9),
        "meme_share": (0.8, 0.9),
        "art_share": (0.8, 0.9),
        "cheat_share": (0.9,),
    }

    @classmethod
    def upgrade(cls, raw: dict[str, Any]) -> dict[str, Any]:
        """Saved image routing with every share still at a former default moved to today's."""
        if not isinstance(raw, dict):
            return raw
        out = dict(raw)
        for key, old in cls.OLD_SHARES.items():
            if out.get(key) in old:
                out[key] = cls.model_fields[key].default
        return out


class SecondarySettings(BaseModel):
    draft: WritingProvider = "claude"
    critique: WritingProvider = "claude"
    revision: WritingProvider = "claude"
    tweak: WritingProvider = "claude"
    fallback: list[SecondaryProvider] = Field(default_factory=list, max_length=2)
    judges: list[SecondaryProvider] = Field(default_factory=list, max_length=2)
    ideation: list[SecondaryProvider] = Field(default_factory=list, max_length=2)
    images: ImageRouting = Field(default_factory=ImageRouting)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="INFERNO_GHOSTWRITER_",
        env_file=HOME_DIR / ".env",
        extra="ignore",
    )

    # Where all user data lives (database, samples, voice profiles, images, exports).
    data_dir: Path = HOME_DIR / "data"
    host: str = "127.0.0.1"
    port: int = 8732
    # Optional folder of the user's own writing, offered for one-click import.
    seed_samples_dir: Path = HOME_DIR / "my_writing_examples"
    frontend_dist: Path = FRONTEND_DIST

    # Claude
    claude_connection: Connection = "api"
    model: str = "claude-opus-5-5"
    use_fallbacks: bool = True
    secondary: SecondarySettings = Field(default_factory=SecondarySettings)
    effort_analyze: Effort = "low"
    effort_research: Effort = "medium"
    effort_synthesize: Effort = "high"
    effort_plan: Effort = "medium"
    effort_draft: Effort = "high"
    effort_critique: Effort = "medium"
    # The hands-on kit (see kit/): code, data and prompts for a companion repo, written once per export.
    effort_kit: Effort = "high"
    # Source material (see sources/): reading a repo, folder, page or screenshot into a digest the writer builds on.
    effort_sources: Effort = "low"
    # Series (see series/): planning the outline and bible is worth some thought; reading each written part is light.
    effort_series_outline: Effort = "medium"
    effort_series_digest: Effort = "low"
    # Parts a parallel "Write all" writes at once (each draws its own images too); the subscription connection uses 2.
    series_parallel: int = 3
    # Per source: files read from a folder or repo, characters of raw material handed to the digest, characters per file.
    source_max_files: int = 60
    source_max_chars: int = 60_000
    source_max_file_chars: int = 12_000
    effort_images: Effort = "medium"
    # Every redraw first critiques the current image and plans how to improve it (see images/remix.py).
    effort_image_improve: Effort = "medium"
    # Matching the text to a redrawn image is a short find/replace list: a light call.
    effort_image_text_sync: Effort = "low"
    # Reading what each in-body image must deliver from the written post (images/briefs.py): one short batched call.
    effort_image_briefs: Effort = "low"
    # The meme writers' room: pitching and judging five jokes is worth more thought than drawing one.
    effort_meme_ideas: Effort = "high"
    # The opening image is the thumbnail: pitching across styles is worth the most thought.
    effort_opening_ideas: Effort = "high"
    # The judge (images/judge.py) as "model:effort": one call ranks the pitches, one vision call ranks the drawings.
    image_judge: str = "opus:medium"
    # A fresh opening image or meme draws this many candidates (code-drawn ones cost no model call), the judge keeps the
    # best `image_finalists`, each is refined with the judge's fix, and the author picks between them.
    image_candidates: int = 6
    # The same for an in-body image (diagram, chart, illustration, screenshot, icon).
    image_body_candidates: int = 2
    image_finalists: int = 3
    # Of the pitched opening concepts, build this many (the best of different styles); the rest stay as Ideas.
    # Code-drawn memes are all drawn, since drawing them costs no model call.
    image_builds: int = 3
    # Refine this many of the judge's best with its fix, and only when the score is below `image_refine_below`
    # (1-10; most pictures score 4-7). A finalist that is not refined is shown as built.
    image_refine: int = 1
    image_refine_below: float = 8.0
    # "lean" (default): the fan-out above. "max": every pitched opener built, three in-body candidates and every
    # finalist refined, as before the lean room (more pictures to choose from, several times the model calls).
    image_quality: Literal["lean", "max"] = "lean"

    # Run the Python example code a post shows (hands-on data viz images, library experiments) on this computer to draw the
    # chart it makes. The code is checked first and runs in a scratch folder with no keys, but it is real code: off until
    # the author turns it on in Settings.
    allow_code_execution: bool = False

    def apply_image_quality(self) -> None:
        """Set the room's fan-out from ``image_quality`` (called when the setting is loaded or changed)."""
        fan = QUALITY_FANOUT[self.image_quality]
        self.image_builds = fan.builds
        self.image_body_candidates = fan.body_candidates
        self.image_refine = fan.refine
        self.image_refine_below = fan.refine_below

    # The author's reference images (memes, data art, diagrams) the judge compares against; see images/references.py.
    image_reference_dir: Path = HOME_DIR / ("references" if FROZEN else "examples")
    # Web searches for the numbers behind a data opener (chart or big number).
    opening_max_searches: int = 4
    effort_detect: Effort = "low"
    effort_insights: Effort = "low"
    # Planning, researching and weaving references (sources, quotes, social posts, resources) into a post.
    effort_references: Effort = "medium"
    # Learning from published posts: what the author's edits and their hits say about the persona.
    effort_evolve: Effort = "medium"
    # Idea Lab: the web search scouts and the digest that groups what they found into trends; writing the ideas;
    # scoring and theming them.
    effort_idea_research: Effort = "medium"
    effort_idea_ideas: Effort = "high"
    effort_idea_rank: Effort = "medium"
    # Web searches per scout at standard depth (quick halves it, deep nearly doubles it); several scouts run per refresh.
    idea_max_searches: int = 8
    # How many days back the feeds and scouts look.
    idea_window_days: int = 14
    revision_passes: int = 1
    research_max_searches: int = 8
    # Web searches per reference; each reference is researched on its own.
    reference_max_searches: int = 3
    # References researched at the same time (a post can have up to 30).
    reference_parallel: int = 4
    # Fetch every reference URL once and drop the ones that are gone (404/410/no such host).
    check_reference_links: bool = True

    # Score every generated post for AI-writing tells with a Claude judge (heuristics always run).
    ai_detection: bool = True
    # The twin test: Claude is shown passages of the post next to the author's real paragraphs and asked which is human.
    effort_twin: Effort = "low"
    twin_pairs: int = 4
    # Real AI-text detector models, run on this computer (see authenticity.local_detector). Off until set up in Settings.
    # Which detectors score a post (authenticity.local_detector.CATALOG): "light" is built in and needs no download;
    # "curvature" (Fast-DetectGPT) and "classifier" need the one-time setup. Any mix works; empty turns detection off.
    detector_models: list[str] = ["light"]
    detector_zero_shot_model: str = "openai-community/gpt2"
    detector_classifier_model: str = "fakespot-ai/roberta-base-ai-text-detection-v1"
    # Humanize rounds after the editor: rewrite only what the detectors and the twin test flag, keep the better version.
    humanize_rounds: int = 1

    # Demo mode: canned AI responses and images (no keys, no cost).
    demo: bool = False
    # In demo mode, start an empty database with the example persona and post so there is something to look at.
    demo_seed: bool = True

    # OS keychain service name for stored secrets.
    keyring_service: str = "inferno-ghostwriter"

    @property
    def db_path(self) -> Path:
        return self.data_dir / "inferno_ghostwriter.db"


@lru_cache
def get_settings() -> Settings:
    return Settings()
