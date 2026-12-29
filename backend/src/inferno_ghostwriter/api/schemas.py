"""Request and response models for the HTTP API (the frontend's TypeScript types are generated from these)."""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

from inferno_ghostwriter.config import Connection, ImageMedium, ImageRoute, SecondaryProvider, SecondarySettings
from inferno_ghostwriter.experiments.models import DEFAULT_MODEL as DEFAULT_EXPERIMENT_MODEL
from inferno_ghostwriter.experiments.models import MAX_SCENARIOS, Experiment
from inferno_ghostwriter.writer.books import clean_tag
from inferno_ghostwriter.writer.dials import Dials, HandsOnCharts, IncludeCode, Platform, ReferenceKind
from inferno_ghostwriter.writer.formulas import ArticleType, FormulaOption, FormulaParts

Education = Literal["beginner", "intermediate", "expert"]
SampleKind = Literal["own", "influence"]


class Health(BaseModel):
    status: Literal["ok"] = "ok"
    version: str
    demo: bool = False


# -- auth / settings -------------------------------------------------------------


class AuthStatusOut(BaseModel):
    signed_in: bool
    source: str
    detail: str
    ant_installed: bool
    profile: str | None
    login_in_progress: bool
    login_output: str
    warnings: list[str]
    connection: Connection
    claude_code_installed: bool
    claude_code_version: str | None
    claude_code_signed_in: bool
    claude_code_auth_method: str | None
    claude_code_email: str | None
    subscription_type: str | None


class ApiKeyIn(BaseModel):
    api_key: str = Field(min_length=10)


class AuthTestOut(BaseModel):
    ok: bool
    message: str


class SecondaryStatusOut(BaseModel):
    provider: SecondaryProvider
    model: str
    install_url: str
    installed: bool
    signed_in: bool
    login_in_progress: bool


class SettingsOut(BaseModel):
    claude_connection: Connection
    model: str
    use_fallbacks: bool
    secondary: SecondarySettings
    revision_passes: int
    ai_detection: bool
    detector_models: list[str]
    humanize_rounds: int
    reference_max_searches: int
    check_reference_links: bool
    image_quality: Literal["lean", "max"]
    allow_code_execution: bool
    image_tool_label: str
    data_dir: str
    seed_samples_dir: str
    version: str
    demo: bool


class SettingsIn(BaseModel):
    claude_connection: Connection | None = None
    model: str | None = None
    use_fallbacks: bool | None = None
    secondary: SecondarySettings | None = None
    revision_passes: int | None = Field(None, ge=0, le=2)
    ai_detection: bool | None = None
    # Detector ids to use (see GET /detector); an empty list turns the detectors off.
    detector_models: list[str] | None = None
    humanize_rounds: int | None = Field(None, ge=0, le=2)
    reference_max_searches: int | None = Field(None, ge=1, le=8)
    check_reference_links: bool | None = None
    image_quality: Literal["lean", "max"] | None = None
    # Run the example code a post shows (hands-on data viz) on this computer; off until the author allows it.
    allow_code_execution: bool | None = None


# -- personas / samples / voice ----------------------------------------------------


class PersonaCreate(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    display_name: str = ""
    research_enabled: bool = False
    default_humor: int = Field(5, ge=0, le=10)
    default_education: Education = "intermediate"


class PersonaDefaults(BaseModel):
    """Default dials for the persona's new posts (every field optional on update)."""

    default_humor: int | None = Field(None, ge=0, le=10)
    default_education: Education | None = None
    default_target_words: int | None = Field(None, ge=300, le=6000)
    # 0 = choose automatically from the length.
    default_image_count: int | None = Field(None, ge=0, le=22)
    # null = choose from the length (about one per 150 words, 8-30), 0 = no references.
    default_reference_count: int | None = Field(None, ge=0, le=30)
    default_storytelling: int | None = Field(None, ge=0, le=10)
    default_opinion: int | None = Field(None, ge=0, le=10)
    default_formality: int | None = Field(None, ge=0, le=10)
    default_technical_depth: int | None = Field(None, ge=0, le=10)
    default_skimmability: int | None = Field(None, ge=0, le=10)
    default_include_code: IncludeCode | None = None
    default_hands_on_charts: HandsOnCharts | None = None
    default_platform: Platform | None = None
    # The formula new posts start from; {} = everything automatic.
    default_formula: FormulaParts | None = None
    # How new posts open: an opening style id or "auto" (unknown ids are stored as "auto").
    default_opening_style: str | None = Field(None, max_length=40)
    # Ask a few interview questions before writing each new post.
    default_interview: bool | None = None
    # Who quotes and social posts draw on: people the author likes quoting, and people never to quote (see writer.voices).
    favorite_voices: list[str] | None = Field(None, max_length=40)
    blocked_voices: list[str] | None = Field(None, max_length=40)
    # Where the author's own posts live (blog or profile pages), so posts can link their earlier ones.
    own_sites: list[str] | None = Field(None, max_length=10)
    # The author's Amazon Associates tag for book links ("" = none: every book link is labelled non-affiliate).
    amazon_affiliate_tag: str | None = Field(None, max_length=40)

    @field_validator("own_sites")
    @classmethod
    def _sites(cls, value: list[str] | None) -> list[str] | None:
        from inferno_ghostwriter.writer.own_posts import clean_sites  # it imports the database models

        return None if value is None else clean_sites(value)

    @field_validator("amazon_affiliate_tag")
    @classmethod
    def _tag(cls, value: str | None) -> str | None:
        return None if value is None else clean_tag(value)


class PersonaUpdate(PersonaDefaults):
    name: str | None = Field(None, min_length=1, max_length=80)
    display_name: str | None = None
    research_enabled: bool | None = None
    visual_style: str | None = None
    credit_template: str | None = None
    voice_profile_words: int | None = Field(None, ge=500, le=6000)
    voice_sample_max_words: int | None = Field(None, ge=0, le=50000)
    voice_sample_min_words: int | None = Field(None, ge=0, le=5000)
    voice_influence_weight: int | None = Field(None, ge=0, le=10)
    # Which voice profile version new posts use; null = always the latest.
    pinned_voice_profile_version: int | None = None
    # How much the image rooms draw for this persona's posts; "" = the app setting (Settings -> Images).
    image_quality: Literal["", "lean", "max"] | None = None


class VoiceProfileVersion(BaseModel):
    id: int
    version: int
    label: str
    edited_by_user: bool
    created_at: datetime


Stage = Literal["draft", "ready", "published"]
Outcome = Literal["too_early", "small", "good", "viral"]
EvolutionKind = Literal["edits", "secret_sauce"]


class PlaybookEntry(BaseModel):
    text: str
    project_id: int | None = None
    title: str = ""
    outcome: str | None = None
    added_at: str = ""


class EvolutionItemOut(BaseModel):
    id: str
    area: str
    change: str
    evidence: str
    # profile | playbook
    target: str
    applied: bool = False


class EvolutionOut(BaseModel):
    id: int
    persona_id: int
    project_id: int | None
    # edits | secret_sauce
    kind: str
    outcome: str | None
    project_title: str
    # analyzing | pending | applied | dismissed | error | clean
    state: str
    summary: str
    items: list[EvolutionItemOut]
    edit_rate: float | None
    voice_profile_version: int | None
    applied_version: int | None
    job_id: str | None
    error: str | None
    created_at: datetime
    applied_at: datetime | None


class EditRatePoint(BaseModel):
    project_id: int | None
    title: str
    edit_rate: float
    created_at: datetime


class PersonaEvolutionOut(BaseModel):
    evolutions: list[EvolutionOut]
    # Share of generated text changed in each published post, oldest first: falls as the persona learns.
    edit_rates: list[EditRatePoint]
    playbook: list[PlaybookEntry]


class EvolveIn(BaseModel):
    kind: EvolutionKind


class ApplyEvolutionIn(BaseModel):
    item_ids: list[str] = Field(min_length=1)


class DiffSegment(BaseModel):
    # equal | insert | delete
    op: str
    text: str


class BaselineDiffOut(BaseModel):
    edit_rate: float
    baseline_title: str
    segments: list[DiffSegment]


class EditLesson(BaseModel):
    # remove | replace | feedback
    kind: str
    old: str
    new: str = ""
    count: int = 1
    last_seen: str = ""


class PersonaOut(BaseModel):
    id: int
    name: str
    display_name: str
    is_active: bool
    is_example: bool
    research_enabled: bool
    default_humor: int
    default_education: str
    default_target_words: int
    default_image_count: int | None
    default_reference_count: int | None
    favorite_voices: list[str] = Field(default_factory=list)
    blocked_voices: list[str] = Field(default_factory=list)
    own_sites: list[str] = Field(default_factory=list)
    amazon_affiliate_tag: str = ""
    default_storytelling: int
    default_opinion: int
    default_formality: int
    default_technical_depth: int
    default_skimmability: int
    default_include_code: str
    default_hands_on_charts: str
    default_platform: str
    default_formula: FormulaParts
    default_opening_style: str
    default_interview: bool
    # "lean" | "max" for this persona's images, "" = the app setting.
    image_quality: str = ""
    visual_style: str
    credit_template: str
    voice_profile_words: int
    voice_sample_max_words: int
    voice_sample_min_words: int
    voice_influence_weight: int
    # Where the voice comes from: "samples" or a chosen start for authors without posts (see voice.sources).
    source: str
    source_spec: dict[str, Any]
    edit_lessons: list[EditLesson]
    playbook: list[PlaybookEntry]
    # Proposals from published posts waiting for review.
    pending_evolutions: int
    own_samples: int
    influence_samples: int
    # The version new posts use (pinned, else latest).
    voice_profile_version: int | None
    voice_profile_label: str
    latest_voice_profile_version: int | None
    pinned_voice_profile_version: int | None
    voice_profile_versions: list[VoiceProfileVersion]
    active_job_id: str | None
    created_at: datetime


class PersonaDuplicateIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    display_name: str | None = None
    # Copy this voice profile version as the new persona's v1 (null = start without one).
    voice_profile_version: int | None = None
    copy_samples: bool = True


class SampleOut(BaseModel):
    id: int
    persona_id: int
    kind: str
    source_name: str
    source_type: str
    title: str
    subtitle: str
    author: str
    word_count: int
    image_count: int
    analyzed: bool
    created_at: datetime


class SampleDetail(SampleOut):
    markdown: str
    captions: list[str]
    stylometrics: dict[str, Any]
    analysis: dict[str, Any] | None


class SampleUpdate(BaseModel):
    kind: SampleKind


class UrlImportIn(BaseModel):
    url: str
    kind: SampleKind = "influence"


class UploadResult(BaseModel):
    added: list[SampleOut]
    errors: list[str]


class SeedSamplesOut(BaseModel):
    available: bool
    directory: str
    files: list[str]


class SampleWritingOut(BaseModel):
    """The bundled sample posts a person can start from when they have none of their own."""

    files: list[str]
    author: str


class VoiceProfileOut(BaseModel):
    id: int
    persona_id: int
    version: int
    label: str
    in_use: bool
    markdown: str
    best_practices: str | None
    baseline_stylometrics: dict[str, Any]
    sample_count: int
    model: str
    edited_by_user: bool
    created_at: datetime


class VoiceProfileEdit(BaseModel):
    markdown: str = Field(min_length=20)
    label: str = Field("", max_length=80)


class VoiceProfileGenerateIn(BaseModel):
    label: str = Field("", max_length=80)


class VoiceSourceIn(BaseModel):
    """Choose where a persona's voice starts: an archetype, a surprise, named writers or an interview."""

    source: Literal["archetype", "random", "blend", "interview"]
    spec: dict[str, Any] = Field(default_factory=dict)


class ArchetypeOut(BaseModel):
    id: str
    name: str
    tagline: str
    preview: str
    dials: dict[str, int]


class InterviewQuestionOut(BaseModel):
    id: str
    question: str
    hint: str


class SurpriseOut(BaseModel):
    spec: dict[str, Any]
    archetype: ArchetypeOut
    secondary: ArchetypeOut | None


class SampleTextIn(BaseModel):
    """Pasted text added as a sample (an email, a post, a bio...)."""

    text: str = Field(min_length=1)
    title: str = Field("", max_length=200)
    kind: SampleKind = "own"


class VoiceProfileLabelIn(BaseModel):
    label: str = Field(max_length=80)


# -- formulas -----------------------------------------------------------------------


class FormulaCatalogOut(BaseModel):
    article_types: list[ArticleType]
    openers: list[FormulaOption]
    bodies: list[FormulaOption]
    closers: list[FormulaOption]


class FormulaIn(FormulaParts):
    """A formula saved under a name. Parts left out are automatic (the author's usual way)."""

    name: str = Field(min_length=1, max_length=80)
    description: str = Field("", max_length=200)


class FormulaOut(BaseModel):
    id: int
    name: str
    description: str
    article_type: str
    opener: str
    body: str
    closer: str
    opener_note: str
    body_note: str
    closer_note: str
    # The parts by name, e.g. "Tutorial Â· Cold open Â· Step by step".
    label: str
    created_at: datetime


# -- jobs -------------------------------------------------------------------------


class JobOut(BaseModel):
    id: str
    kind: str
    status: str
    progress: float
    message: str
    persona_id: int | None
    project_id: int | None
    result: dict[str, Any] | None
    error: str | None
    usage: dict[str, Any]
    created_at: datetime


class ImageJobOut(BaseModel):
    """A running job that is drawing some of a post's images: their cards show it busy (after a reload too)."""

    id: str
    kind: str
    status: str
    progress: float
    message: str
    image_ids: list[int] = Field(description="The images it has still to finish.")
    stages: dict[int, str] = Field(default_factory=dict, description='What each of those images is doing ("Judging").')


class DetectorModelOut(BaseModel):
    id: str
    label: str
    summary: str
    # Needs the one-time PyTorch and model download.
    heavy: bool
    size: str
    selected: bool
    # The trained models are installed (the light check always is).
    installed: bool


class DetectorStatusOut(BaseModel):
    """The AI-text detectors (see authenticity.local_detector): every model to pick from, and what is selected."""

    available: bool
    # Every selected model is installed.
    ready: bool
    # At least one selected model can run now.
    enabled: bool
    selected: list[str]
    models: list[DetectorModelOut]
    detail: str
    # Set while the one-time setup (install and download) runs.
    job: JobOut | None = None


# -- projects / images ------------------------------------------------------------------


class ScenarioIn(BaseModel):
    id: str = Field(min_length=1, max_length=40, pattern=r"^[a-z0-9_\-]+$")
    label: str = Field(min_length=1, max_length=80)
    library: str = Field(default="", max_length=40)
    # The one line added to the prompt for this scenario; empty = the prompt is sent as it is.
    addendum: str = Field(default="", max_length=300)


class ExperimentIn(BaseModel):
    """A library bake-off: ``prompt`` is sent once per scenario (None = the six defaults) to ``model``."""

    prompt: str = Field(min_length=3)
    model: str = DEFAULT_EXPERIMENT_MODEL
    scenarios: list[ScenarioIn] | None = Field(default=None, max_length=MAX_SCENARIOS)
    # The author agreed to run the returned code on this computer (it also needs "Run example code" in Settings).
    run_code: bool = False


SourceKind = Literal["github", "folder", "web", "text", "image"]
RepoStyleId = Literal["intro", "package_course", "course_repo", "build_story"]
SourceRole = Literal["auto", "mine", "about", "react"]
MAX_POST_SOURCES = 6


class SourceIn(BaseModel):
    """One thing the post is about. ``ref`` is a GitHub or web address or a folder path, ``text`` is pasted text,
    ``file_id`` is an uploaded screenshot. Send back a source's ``id`` to keep what was already read from it."""

    id: str = Field("", max_length=40)
    kind: SourceKind
    ref: str = Field("", max_length=2000)
    text: str = Field("", max_length=60000)
    file_id: str = Field("", max_length=64)
    # Who made it: auto lets the writer decide from the brief; mine = "I built"; about = someone else's; react = a response.
    role: SourceRole = "auto"
    note: str = Field("", max_length=500)
    # Only for a post made from a repository (see repos/): how to write about it, the repo paths it is about (empty =
    # all of it), figures left out and whether to look up similar projects.
    style: RepoStyleId | Literal[""] = ""
    focus: list[str] = Field(default_factory=list, max_length=20)
    figures_off: list[str] = Field(default_factory=list, max_length=200)
    compare: bool = False


class PostSourceOut(BaseModel):
    id: str
    kind: SourceKind
    ref: str
    text: str
    file_id: str
    role: SourceRole
    note: str
    label: str
    # pending (not read yet) | ready | error
    status: str
    error: str = ""
    warning: str = ""
    summary: str = ""
    # Exactly which files were read from a folder or repo, and what was skipped and why.
    files_read: list[str] = Field(default_factory=list)
    skipped: dict[str, int] = Field(default_factory=dict)
    # Values that looked like keys or tokens and were blanked before anything was sent.
    redacted: int = 0
    read_at: str = ""
    # A source made from a repository (see repos/): its style, focus, comparison switch and how many figures it offers.
    style: str = ""
    focus: list[str] = Field(default_factory=list)
    compare: bool = False
    figure_menu: list[dict[str, Any]] = Field(default_factory=list)


class SourcePreviewOut(BaseModel):
    kind: SourceKind
    label: str
    title: str
    files_read: list[str]
    skipped: dict[str, int]
    redacted: int
    characters: int
    truncated: bool


class SourceFileOut(BaseModel):
    file_id: str
    width: int
    height: int


class ProjectCreate(BaseModel):
    prompt: str = Field(min_length=3)
    persona_id: int | None = None
    dials: Dials = Field(default_factory=lambda: Dials())
    brand_kit: BrandKit | None = None
    # What the post is about (a repo, folder, page, pasted text or screenshot); read before the plan is written.
    sources: list[SourceIn] = Field(default_factory=list, max_length=MAX_POST_SOURCES)
    generate: bool = True
    # "ab" writes the post twice for a blind A/B test (see abtest.service) instead of once.
    mode: Literal["standard", "ab"] = "standard"
    # The Idea Lab idea this post is written from: the post takes its title and the idea is marked as used.
    idea_id: int | None = None
    # Ask 3-5 interview questions first; the post is written once the author answers (or skips) them.
    interview: bool = False
    # A library bake-off: the same prompt answered once per scenario, each answer run for real (see experiments/).
    experiment: ExperimentIn | None = None


class BrandKit(BaseModel):
    """How this post's images look; every field is optional and falls back to the persona's visual style."""

    style: str = Field("", max_length=300)
    # Hex colors, e.g. "#1b0c41"; empty = the inferno palette.
    palette: list[str] = Field(default_factory=list, max_length=8)
    font: str = Field("", max_length=80)
    motif: str = Field("", max_length=200)
    # A house colour scheme every image of the post is drawn in (a series' shared look sets it); "" = rotate as usual.
    ramp: Literal["", "inferno", "magma", "viridis"] = ""
    surface: Literal["", "white", "paper", "light_gray", "slate", "charcoal", "near_black", "ink_black"] = ""

    @field_validator("palette")
    @classmethod
    def _hex_colors(cls, value: list[str]) -> list[str]:
        colors = [c.strip().lower() for c in value if c.strip()]
        bad = [c for c in colors if not re.fullmatch(r"#[0-9a-f]{6}", c)]
        if bad:
            raise ValueError(f"Colors must look like #1b0c41: {', '.join(bad)}")
        return colors


class ProjectUpdate(BaseModel):
    title: str | None = None
    pinned_titles: list[str] | None = None
    markdown: str | None = None
    # Learn from this manual edit (what the author removes or replaces) for later posts.
    learn: bool = True
    brand_kit: BrandKit | None = None
    prompt: str | None = Field(None, min_length=3)
    dials: Dials | None = None
    persona_id: int | None = None
    # Where the post is: draft -> ready -> published. Publishing compares it with the generated text.
    stage: Stage | None = None
    # How a published post did; Medium hit or Big hit reads it for its secret sauce.
    outcome: Outcome | None = None


class GenerateIn(BaseModel):
    """Optional changes to apply before regenerating; anything left out keeps the post's current value."""

    prompt: str | None = Field(None, min_length=3)
    dials: Dials | None = None
    persona_id: int | None = None
    # The interview questions with the author's answers (an empty answer = skipped); [] clears the interview.
    interview: list[InterviewAnswer] | None = None
    # The post's sources; [] removes them all, None keeps them as they are.
    sources: list[SourceIn] | None = Field(None, max_length=MAX_POST_SOURCES)


class InterviewAnswer(BaseModel):
    question: str = Field(max_length=500)
    answer: str = Field("", max_length=6000)


class InterviewIn(BaseModel):
    answers: list[InterviewAnswer] = Field(max_length=8)


class TweakIn(BaseModel):
    feedback: str = Field(min_length=3, max_length=4000)


class RevisionOut(BaseModel):
    index: int
    label: str
    kind: str
    created_at: str
    word_count: int


class ImageHistoryOut(BaseModel):
    index: int
    url: str
    provider: str
    caption: str
    created_at: str
    # Where that version's numbers came from (see ImageOut.data_origin), so Versions can say "Real data" or "Illustrative".
    data_origin: str = ""
    # The version on show now.
    current: bool = False
    # How it was made, in the author's words ("Edit: bolder arrows · ChatGPT"); "" for versions older than labels.
    how: str = ""
    # A finalist of a run that was not put on show (kept so no picture the author saw is lost).
    runner_up: bool = False
    # Drawn for an earlier draft of the post (before the post was written again).
    earlier_draft: bool = False


class RemixTweakOut(BaseModel):
    dimension: str
    id: str
    label: str


class RemixOut(BaseModel):
    """What the last redraw tried: Claude's critique and the twist (another palette, cast, staging or medium)."""

    weakness: str
    improvements: list[str]
    fresh_angle: str
    tweaks: list[RemixTweakOut]
    # False when only a twist was tried (the critique call failed or this was an author-picked idea).
    brainstormed: bool


class PitchOut(BaseModel):
    """One idea the image's room pitched (the same shape for the opening image, the meme and in-body images)."""

    index: int
    # The meme format, opening style or in-body kind it uses, and its label.
    format: str
    format_label: str
    hook: str
    concept: str
    # A meme's words, in slot order (empty for other kinds).
    words: list[str] = []
    # The passage of the post it riffs on, and whether that quote is really in the post.
    anchor: str = ""
    anchored: bool = True
    # What the judge saw in the drawn picture ("" when it was not drawn yet).
    reads_as: str = ""
    # The judge's score, 0-10 (None when not judged).
    score: float | None = None
    note: str = ""
    ruled_out: bool = False
    tried: bool = False
    current: bool = False
    # Which round of pitching it came from (higher = newer); the board shows the newest round first.
    batch: int = 0
    # The author changed its words before drawing it.
    edited: bool = False
    # The picture this idea was drawn as before (a version of the image), or None when it was never drawn.
    thumb_url: str | None = None
    # That version's index in ``ImageOut.history`` (restoring it costs no model call).
    version: int | None = None


class WordSlotOut(BaseModel):
    """One piece of text in the image the author can retype with no model call."""

    name: str
    hint: str
    text: str
    max_chars: int
    optional: bool


class SourceOut(BaseModel):
    title: str
    url: str


class ImageRoomOut(BaseModel):
    """The image's ideas board: what it is, the pitches, and the judge's view."""

    # "opening", "meme" or "body": which formats the room can switch to (GET /api/image-formats?room=...).
    room: str
    format: str
    format_label: str
    # The judge's one line on why the current picture won ("" when not judged).
    why: str = ""
    ideas_left: int = 0
    # Label of the format tried first when this image is a stand-in for it ("" otherwise).
    fallback_from: str = ""
    pitches: list[PitchOut] = []
    # Words the author can retype (memes and code-drawn opening images).
    slots: list[WordSlotOut] = []
    sources: list[SourceOut] = []
    # Formats that suit this image best, best first (shown as "Suggested" on the board).
    suggested: list[str] = []
    # A meme: which formats its pitches were nudged toward, from the author's earlier memes ("" = none).
    taste: str = ""
    # Why the pictures on show were not compared by the judge ("" when they were): no signed-in model could see them,
    # or the judge did not answer (``judge.skip_note``).
    unjudged: str = ""
    # Why ChatGPT could not paint this picture, when code drew it instead ("" otherwise).
    paint_note: str = ""


class FinalistOut(BaseModel):
    """One of the best candidates of the last fresh run; picking it costs no model call."""

    index: int
    url: str
    label: str
    score: float | None
    reads_as: str
    current: bool


class HandsOnOut(BaseModel):
    """A hands-on data viz image: the code it was made from, measured."""

    library: str
    lines: int
    chars: int
    # The code above the image was edited after the picture was made: Rerun brings them back together.
    stale: bool = False


class ImageSourceInfo(BaseModel):
    """That an image has a source the author can read and change (the text itself: GET /api/images/{id}/source)."""

    # svg | vega | diagram | art | template | meme | paint_prompt
    kind: str
    label: str
    # svg | json | text: how the editor shows it.
    language: str
    editable: bool = True


class ImageSourceOut(ImageSourceInfo):
    """What made the picture on show, with what the author needs beside it to change it by hand."""

    text: str
    # What applying a change does ("Laid out again by code... No model call.").
    hint: str = ""
    # The brief the image was designed from (``ImageOut.prompt``; change it with PATCH /api/images/{id}).
    brief: str = ""
    # What the judge said about the picture on show: its score (1-10), what it reads as, and the one fix it asked for
    # that nobody applied yet (the next Redraw applies it).
    score: float | None = None
    reads_as: str = ""
    pending_fix: str = ""
    # Whether a new palette is applied to this picture at once with no model call (code colors it).
    recolors: bool = False


class ImageSourceIn(BaseModel):
    # The changed source (see ``ImageSourceOut.kind`` for what it is); None leaves the source as it is.
    text: str | None = Field(default=None, max_length=400_000)
    # This image's own colors: 3-8 hex colors, or an empty list to go back to the post's; None leaves them as they are.
    palette: list[str] | None = Field(default=None, max_length=8)


class ImageOut(BaseModel):
    # Where an image's numbers come from: "real" (a Real-data chart: its code ran on a real dataset), "illustrative"
    # (made-up values that show the idea), "post_numbers" (the numbers the post gives), "sourced" (an opening image's
    # researched numbers) or "joke" (a meme's chart); empty for images with no numbers.
    data_origin: str = ""
    id: int
    slot_id: str
    position: int
    kind: str
    purpose: str
    prompt: str
    alt: str
    caption: str
    credit: str
    provider: str
    seed: int | None
    width: int
    height: int
    url: str | None
    status: str
    error: str | None
    history: list[ImageHistoryOut]
    # How the kind is named in the app ("Screenshot mock", "Opening image"...): one label everywhere.
    kind_label: str = ""
    # The ideas board (every image but a hands-on data viz has one; it may have no pitches yet).
    room: ImageRoomOut | None = None
    finalists: list[FinalistOut] = []
    # The author's style reference for this image ("make it like this"), or None.
    reference_url: str | None = None
    # The slot id of the earlier image this one extends ("" = stands alone); both are drawn from one source.
    builds_on: str = ""
    # What the last redraw tried; None before the first redraw.
    remix: RemixOut | None = None
    # What Remix can vary for this image: "palette", "cast", "staging", "medium" (see GET /api/remix-options).
    remix_dimensions: list[str] = []
    # Set for images made by running the code above them (kind "hands_on_viz").
    hands_on: HandsOnOut | None = None
    # Only in the answer to a change made with no job (Replace, a finalist picked, a version restored, Words): the job
    # that reads the picture and matches the text around it, or why the text was not checked (a text job is running).
    text_job_id: str | None = None
    text_skipped: str = ""
    # The shape the author chose for this image ("16:9", "3:2", "1:1", "4:5"); "" = its kind's own shape.
    aspect: str = ""
    # The shapes the author may choose for it (Redraw options); empty = its shape is fixed (opening image, meme, code charts).
    aspects: list[str] = []
    # Why ChatGPT may not paint the picture on show ("Charts are drawn by code..."), and why it may not paint any other
    # idea for this image; "" = it may (images/paint_rules.py). "Who makes it" greys painting out with this reason.
    paint_blocked: str = ""
    ideas_paint_blocked: str = ""
    # Whether GET /api/images/{id}/svg has the picture as SVG (Claude's SVG, a code-drawn diagram or an uploaded SVG).
    has_svg: bool = False
    # Whether the picture was designed as a slide and downloads as an editable PowerPoint file (GET /images/{id}/pptx).
    has_pptx: bool = False
    # The repository figure this slot shows (see repos/): its id, set while the figure itself is on show ("" otherwise).
    asset: str = ""
    # Freeform: the house style rules are off for this image (any colors, words, characters and shape); see docs/images.md.
    freeform: bool = False
    # This image's own colors (3-8 hex) in place of the post's; empty = the post's.
    palette: list[str] = []
    # Colors the author asked for in an edit, which later redraws keep instead of snapping them to the palette.
    kept_colors: list[str] = []
    # The source behind the picture on show (Source on the card), or None when there is none to show.
    source: ImageSourceInfo | None = None
    # Only in the answer of PUT /api/images/{id}/source for a painting: the job that paints from the new prompt.
    job_id: str | None = None


class ImageFormatOut(BaseModel):
    id: str
    label: str
    # The group it is listed under (a meme family, "Opening styles", "Ways to draw it").
    group: str
    when_to_use: str
    # Only ChatGPT can make it (a meme format painted whole): offered while ChatGPT is signed in.
    paint_only: bool = False


class OpeningStyleOut(BaseModel):
    id: str
    label: str
    summary: str
    when_to_use: str
    needs_data: bool
    min_humor: int


class OpeningCatalogOut(BaseModel):
    styles: list[OpeningStyleOut]
    # Style ids that suit each article type best (key "auto" = no type), in the order the judge weighs them.
    suggested_by_type: dict[str, list[str]]


class WordsIn(BaseModel):
    # Slot name -> new text (see ``ImageOut.room.slots``); slots left out keep their words.
    words: dict[str, str] = Field(min_length=1)


class PickIn(BaseModel):
    index: int = Field(ge=0)


class ImageUpdate(BaseModel):
    caption: str | None = None
    alt: str | None = None
    credit: str | None = None
    prompt: str | None = None


class ConceptEditIn(BaseModel):
    """The author's changes to a stored idea before it is drawn (empty fields keep the pitch's own)."""

    hook: str = Field("", max_length=300)
    concept: str = Field("", max_length=1200)
    # A meme's words, in slot order (see ``PitchOut.words``).
    words: list[str] | None = Field(default=None, max_length=12)


class ModelChoiceIn(BaseModel):
    """One way to make a picture: who designs it and how it is made (see ``RedrawIn.model``/``medium``)."""

    model: ImageRoute = "auto"
    medium: ImageMedium = "auto"


class RedrawIn(BaseModel):
    rethink: bool = False
    # Pitch a new round of ideas (added to the board, which keeps the earlier ones) and draw the best of them.
    pitch: bool = False
    # Draw this stored idea (an index from ``ImageOut.room.pitches``) as it is: no new pitching, no twist.
    concept: int | None = Field(default=None, ge=0)
    # The hook of that idea as the board showed it; a mismatch means the board changed (409, reopen Ideas).
    pitch_hook: str | None = Field(default=None, max_length=600)
    # Change the stored idea before drawing it ("Adjust" on the board).
    concept_edit: ConceptEditIn | None = None
    # Pitch again in this format: a meme format, an opening style or another way to draw an in-body image
    # (see GET /api/image-formats).
    format: str | None = None
    # The author's steer in their own words ("fewer words", "more like the original").
    note: str = Field("", max_length=2000)
    # Pin parts of the redraw's twist, e.g. {"palette": "viridis", "cast": "dogs"} (see GET /api/remix-options);
    # anything left out is chosen for you.
    tweaks: dict[str, str] | None = None
    # Critique the current image first and redraw to fix it (the default); False only tries the twist.
    improve: bool = True
    # Who does this job's image work: "auto" follows Settings -> Image work; "claude", "codex" (ChatGPT) or "gemini"
    # sends the pitches and designs to that model (an optional model only while it is signed in). The judge is unchanged.
    model: ImageRoute = "auto"
    # How the pictures are made: "paint" (GPT image generation, whoever pitched), "draw" (code draws the design, no
    # painting) or "auto" (ChatGPT paints, Claude and Gemini draw, Settings decide when no model is chosen).
    medium: ImageMedium = "auto"
    # Compare models: draw the same idea once with each of these (two or more) and offer the results side by side as
    # finalists; each is also a version. ``model`` and ``medium`` are then ignored.
    compare: list[ModelChoiceIn] = Field(default_factory=list, max_length=5)
    # The shape of an in-body image ("" = its kind's own; see ``ImageOut.aspects``); None keeps the shape it has.
    aspect: Literal["", "16:9", "3:2", "1:1", "4:5"] | None = None
    # Freeform: turn the house style rules off (or back on) for this image from now on; None keeps what it has.
    freeform: bool | None = None
    # This image's own colors from now on: 3-8 hex colors, or an empty list to go back to the post's; None keeps them.
    palette: list[str] | None = Field(default=None, max_length=8)


class MoveImageIn(BaseModel):
    # Move the image's placeholder to the previous or next safe spot in the post (one paragraph break at a time).
    direction: Literal["up", "down"]


class SlotPlanIn(BaseModel):
    """What Image studio asks of one slot. Anything left out follows the run's own settings."""

    image_id: int
    # Draw the next stored idea (a fresh pitch when none is left): replaces just this image.
    next: bool = False
    # Draw this stored idea / format / meme as it is (see ``RedrawIn``).
    concept: int | None = Field(default=None, ge=0)
    pitch_hook: str | None = Field(default=None, max_length=600)
    format: str | None = None
    # This slot's own steer and look pins (palette, medium, cast, staging); None = the run's.
    note: str | None = Field(default=None, max_length=2000)
    tweaks: dict[str, str] | None = None
    model: ImageRoute | None = None
    medium: ImageMedium | None = None


class RedrawAllIn(BaseModel):
    """Image studio: start the whole set over, steer it with a note, or give each slot its own idea, look and model."""

    # Pitch all-new ideas for each slot (start over); False keeps each slot's idea on show and only redraws it.
    fresh: bool = True
    # The author's feedback for the whole run, said to every slot that has no note of its own.
    note: str = Field("", max_length=2000)
    # Who does the image work for slots with no model of their own (see ``RedrawIn.model``).
    model: ImageRoute = "auto"
    # How the pictures are made for slots with no medium of their own (see ``RedrawIn.medium``).
    medium: ImageMedium = "auto"
    # Critique the current picture first when slots are redrawn as they are (``fresh`` off).
    improve: bool = True
    # Only these slots (all drawn images when empty). A slot listed here may carry its own settings.
    slots: list[SlotPlanIn] = Field(default_factory=list, max_length=24)
    # Slots that run with the run's settings and no settings of their own.
    image_ids: list[int] = Field(default_factory=list, max_length=24)


class PriorityTagOut(BaseModel):
    """One chip of the priorities chart (``images.priorities``)."""

    id: str
    label: str
    group: str
    hint: str = ""
    # Color tags only: the palette's colors, dark to light.
    swatch: list[str] = []


class ImagePrioritiesOut(BaseModel):
    tags: list[PriorityTagOut]
    # {tag id: "prefer" | "avoid"}: this post's own choices, and the persona's defaults under them.
    post: dict[str, str]
    persona: dict[str, str]


class ImagePrioritiesIn(BaseModel):
    post: dict[str, str]
    # Also keep this chart as the persona's default for every post.
    save_as_default: bool = False


class BuildsOnIn(BaseModel):
    """Make an image extend an earlier one; it is drawn again from that image's source."""

    slot_id: str = Field(min_length=1, max_length=40)


class RemixOptionOut(BaseModel):
    id: str
    label: str
    # Palette options: their colors, dark to light.
    swatch: list[str] = []


class RemixDimensionOut(BaseModel):
    id: str
    label: str
    options: list[RemixOptionOut]


class ImageEditIn(BaseModel):
    instruction: str = Field(min_length=3, max_length=2000)
    # Freeform: turn the house style rules off (or back on) for this image from now on; None keeps what it has.
    freeform: bool | None = None
    # Who does this job's image work: "auto" follows Settings -> Image work; "claude", "codex" (ChatGPT) or "gemini"
    # sends the pitches and designs to that model (an optional model only while it is signed in). The judge is unchanged.
    model: ImageRoute = "auto"
    # How the changed picture is made (see ``RedrawIn.medium``); a painting is always changed by GPT.
    medium: ImageMedium = "auto"


class RevertIn(BaseModel):
    index: int = Field(ge=0)


class ReferenceHistoryOut(BaseModel):
    index: int
    kind: str
    url: str
    title: str
    # Who said it, for a quote or social post.
    speaker: str = ""
    created_at: str


class ReferenceOut(BaseModel):
    id: int
    slot_id: str
    position: int
    kind: str
    placement: str
    purpose: str
    url: str
    title: str
    speaker: str
    quote: str
    status: str
    error: str | None
    # True when the author pasted this link themselves.
    user_supplied: bool = False
    # False once the author edited the reference's text out of the post.
    in_post: bool
    history: list[ReferenceHistoryOut]


class ReferenceRedrawIn(BaseModel):
    # Switch to another kind (e.g. a quote instead of a source); left out = the same kind.
    kind: ReferenceKind | None = None
    # Quotes and social posts: look for something by this person ...
    speaker: str | None = Field(None, max_length=80)
    # ... or by anyone but the people this reference has quoted so far.
    other_speaker: bool = False


class ReferenceVoiceOut(BaseModel):
    name: str
    role: str
    topics: list[str]
    platforms: list[str]
    # This post's (or this topic's) bench: suggested first in the picker.
    suggested: bool = False


class EnrichIn(BaseModel):
    # How many references to add; left out = enough to reach the post's reference count.
    count: int | None = Field(None, ge=1, le=30)
    kinds: list[ReferenceKind] | None = None


class AddReferenceUrlIn(BaseModel):
    url: str = Field(min_length=4, max_length=2000)
    # Leave out to let Claude decide what the link is (a source, a resource or a related article).
    kind: Literal["source", "resource", "related_article"] | None = None
    note: str = Field("", max_length=500)


class ProjectSummary(BaseModel):
    id: int
    persona_id: int
    persona_name: str
    title: str
    prompt: str
    status: str
    stage: str
    outcome: str | None
    thumbnail_url: str | None
    # Status of an A/B test that still needs the author (generating | voting | deciding | error | decided).
    ab_status: str | None = None
    # The Idea Lab idea the post was written from.
    idea_id: int | None = None
    # The series the post is a part of, if any.
    series: SeriesLink | None = None
    created_at: datetime
    updated_at: datetime


ABPart = Literal["title", "opener", "closer", "hero", "meme", "image_style"]


class ABTestSummary(BaseModel):
    """The A/B test that currently needs the author's attention on a post."""

    id: int
    # generating | voting | deciding | error | decided (decided = the "adopt what won?" question is still open)
    status: str
    error: str | None


class ABVariantOut(BaseModel):
    """One of the two posts of an open test, by position only (left = Post 1)."""

    side: Literal["left", "right"]
    title: str
    subtitle: str
    markdown: str
    word_count: int
    status: str
    error: str | None
    images: list[ImageOut]


class ABTweakOut(BaseModel):
    id: str
    # Settings | Formula | Examples | Voice | Principles | Title | Images
    group: str
    label: str
    before: str
    after: str
    # Pre-ticked in the adopt dialog: part of what the author chose.
    suggested: bool


class ABTestOut(BaseModel):
    id: int
    project_id: int
    persona_id: int
    status: str
    error: str | None
    # The two posts, until a winner is picked.
    left: ABVariantOut | None
    right: ABVariantOut | None
    # Everything below is revealed only once the test is decided.
    winner: Literal["control", "challenger"] | None
    winner_side: Literal["left", "right"] | None
    taken: list[str]
    tweaks: list[ABTweakOut]
    # Tweak ids adopted into the persona; None = not answered yet.
    adopted: list[str] | None
    evolution_id: int | None
    created_at: datetime
    decided_at: datetime | None


class ABDecideIn(BaseModel):
    winner: Literal["left", "right"]
    # Parts to take from the other post.
    take: list[ABPart] = Field(default_factory=list)
    # Free-text blending instructions, applied as a tweak that can see the other post.
    notes: str = Field("", max_length=4000)


class ABAdoptIn(BaseModel):
    tweak_ids: list[str] = Field(default_factory=list)


class ABAdoptOut(BaseModel):
    ab_test: ABTestOut
    # Set when voice changes are being worked into a new voice profile version.
    job: JobOut | None


class ProjectOut(BaseModel):
    id: int
    persona_id: int
    title: str
    subtitle: str
    prompt: str
    dials: dict[str, Any]
    resolved_dials: dict[str, Any]
    status: str
    plan: dict[str, Any] | None
    markdown: str
    critique: dict[str, Any] | None
    fidelity: dict[str, Any] | None
    authenticity: dict[str, Any] | None
    interview: list[InterviewAnswer]
    sources: list[PostSourceOut]
    social: dict[str, Any] | None
    pinned_titles: list[str]
    brand_kit: BrandKit
    # Earlier versions, newest first: what Undo goes back to, one change at a time.
    revisions: list[RevisionOut]
    # Undone changes, the next one to redo first.
    undone: list[RevisionOut] = Field(default_factory=list)
    voice_profile_version: int | None
    error: str | None
    images: list[ImageOut]
    references: list[ReferenceOut]
    active_job_id: str | None
    active_job_kind: str | None
    stage: str
    outcome: str | None
    published_at: datetime | None
    # The published story's address and when it was last synced back ("Sync from published").
    published_url: str = ""
    published_synced_at: datetime | None = None
    # True when the generated text is on record, so edits can be compared with it.
    has_baseline: bool
    # Share of the generated text the author changed so far (None without a baseline).
    edit_rate: float | None
    evolutions: list[EvolutionOut]
    ab_test: ABTestSummary | None = None
    # The library bake-off behind the post (prompt, scenarios, code, counts), or None.
    experiment: Experiment | None = None
    # The Idea Lab idea the post was written from.
    idea_id: int | None = None
    # The series the post is a part of, if any.
    series: SeriesLink | None = None
    created_at: datetime
    updated_at: datetime


class ProjectCreated(BaseModel):
    project: ProjectOut
    job_id: str | None


class RewriteIn(BaseModel):
    selection: str = Field(min_length=1)
    instruction: str = Field(default="", max_length=4000)
    action: Literal["custom", "rewrite", "compact", "expand", "add_source", "add_quote", "humanize"] = "custom"


class AddImageIn(BaseModel):
    selection: str = Field(min_length=1)
    instruction: str = Field(default="", max_length=2000)


class ChartDataIn(BaseModel):
    """Switch charts between real data (a code example run on a real dataset) and illustrative data."""

    mode: Literal["real", "illustrative"]
    # Only these charts; empty = every chart of the post that is not already in that mode.
    image_ids: list[int] = Field(default_factory=list, max_length=24)
    # Optional steer for the example ("use a dataset about cars").
    instruction: str = Field(default="", max_length=500)


class CopyHtmlOut(BaseModel):
    html: str


class PasteImageOut(BaseModel):
    """One picture to paste by hand (the Medium copy has a marker line where it goes)."""

    slot_id: str
    number: int
    total: int
    label: str
    caption: str
    alt: str
    # The line in the copied article it replaces, e.g. "[Image 2 of 6: paste it here]".
    marker: str
    width: int
    height: int
    # Always a PNG (the browser clipboard takes no other picture type).
    png_url: str


class PublishedIn(BaseModel):
    """The published story: its address, or its HTML as the author copied it (one of the two)."""

    url: str = Field(default="", max_length=2000)
    html: str = Field(default="", max_length=8_000_000)


class SyncImageOut(BaseModel):
    action: Literal["kept", "restore", "replace", "add", "remove"]
    slot_id: str
    label: str
    # The picture in the app now, and the published one (served from the preview) when it differs.
    current_url: str | None = None
    published_url: str | None = None
    # The caption as published (without the credit), None = unchanged; and the app's caption now.
    caption: str | None = None
    old_caption: str = ""
    note: str = ""


class SyncChangeOut(BaseModel):
    before: str
    after: str


class SyncPreviewOut(BaseModel):
    token: str
    # Where it was read from: the RSS feed, the page, or what the author pasted.
    source: Literal["feed", "page", "paste"]
    url: str
    title: str
    old_title: str
    subtitle: str
    old_subtitle: str
    title_changed: bool
    subtitle_changed: bool
    changes: list[SyncChangeOut]
    images: list[SyncImageOut]
    words_before: int
    words_after: int
    # Share of the post's words that changed (0-1).
    changed_share: float
    warnings: list[str]
    # Nothing to bring back: the app already has the published version.
    unchanged: bool
    stage: str


class SyncApplyIn(BaseModel):
    token: str = Field(min_length=8, max_length=64)
    # Learn short wording fixes for the persona, as a manual save does.
    learn: bool = True
    # Mark the post published (which compares it with what was generated, for the persona's evolution).
    mark_published: bool = True


class LinkedInPostOut(BaseModel):
    text: str
    characters: int
    written_by: Literal["claude", "template"]


# -- persona insights ---------------------------------------------------------------


class InsightsOverview(BaseModel):
    persona_name: str
    own_samples: int
    influence_samples: int
    own_words: int
    voice_profile_version: int | None
    updated_at: datetime | None


class VoiceMixSlice(BaseModel):
    name: str
    description: str
    count: int
    # Percent of the labeled sentences.
    share: float


class InsightsDigestOut(BaseModel):
    headline: str
    tone: list[str]
    signature_phrases: list[str]
    steer_clear: list[str]
    voice_mix: list[VoiceMixSlice]
    sentences_sampled: int
    sentences_labeled: int
    image_habits: list[str]
    caption_example: str
    generated_at: str
    # The voice profile version the digest was made from.
    version: int
    # True when it was made from another version than the one in use (refresh to update it).
    stale: bool


class FingerprintRow(BaseModel):
    key: str
    label: str
    you: float
    reference: float | None
    unit: str


class FingerprintOut(BaseModel):
    reference_label: str
    # "influences" = measured from the persona's influence samples; "typical" = rough built-in values.
    reference_kind: Literal["influences", "typical"]
    rows: list[FingerprintRow]


# -- idea lab ---------------------------------------------------------------------------

IdeaMode = Literal["light", "medium", "heavy"]
IdeaState = Literal["new", "saved", "dismissed", "used"]
IdeaStage = Literal[
    "prospective", "serious", "generated", "ready", "published", "too_early", "small_hit", "medium_hit", "big_hit", "dismissed"
]
IdeaExtra = Literal["reader_questions", "counter_take"]


def _default_extras() -> list[IdeaExtra]:
    return ["reader_questions", "counter_take"]


ResearchDepth = Literal["quick", "standard", "deep"]


class IdeaLink(BaseModel):
    url: str
    title: str


class IdeaTrendOut(BaseModel):
    id: int
    # launch | claim | industry_pattern | creator_wave | question
    kind: str
    label: str
    summary: str
    heat: int
    industries: list[str]
    evidence: list[IdeaLink]
    first_seen: datetime
    last_seen: datetime


class IdeaSourceOut(BaseModel):
    id: str
    name: str
    group: str
    group_label: str
    url: str
    enabled: bool
    builtin: bool
    # How it answered at the last refresh; None = not read yet.
    ok: bool | None = None
    count: int = 0
    error: str = ""
    checked_at: str | None = None


class IdeaSourcesOut(BaseModel):
    sources: list[IdeaSourceOut]
    # Places with no open feed, covered by web search.
    search_only: list[str]
    voices: list[str]
    industries: list[str]


class IdeaCustomSourceIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    url: str = Field(min_length=8, max_length=500)


class IdeaSourcesIn(BaseModel):
    """The whole source setup as the author wants it; anything left out stays as it is."""

    # Ids of sources switched off (built-in or the author's own).
    disabled: list[str] | None = None
    custom: list[IdeaCustomSourceIn] | None = Field(None, max_length=40)
    voices: list[str] | None = Field(None, max_length=40)
    industries: list[str] | None = Field(None, max_length=40)
    # Put every source, the watchlist and the industries back as shipped.
    reset: bool = False


class IdeaSearchOut(BaseModel):
    query: str
    at: str
    trends: int


class IdeaLabOut(BaseModel):
    signals: int
    trends: list[IdeaTrendOut]
    last_refresh: str | None
    # True when the research is recent enough for a brainstorm to reuse it.
    fresh: bool
    scouts_failed: list[str]
    searches: list[IdeaSearchOut]
    active_job_id: str | None


class IdeaResearchIn(BaseModel):
    # The author's own search to add to the research; empty = refresh everything.
    query: str = Field("", max_length=300)
    depth: ResearchDepth = "standard"


class IdeaSessionIn(BaseModel):
    persona_id: int | None = None
    mode: IdeaMode = "light"
    focus: str = Field("", max_length=1000)
    sparks: str = Field("", max_length=6000)
    # Extra source approaches to include: reader_questions | counter_take (sparks is included when sparks are given).
    extras: list[IdeaExtra] = Field(default_factory=_default_extras)
    # True = research first, False = use what is on file, None = research only when it is more than a day old.
    refresh_research: bool | None = None
    depth: ResearchDepth = "standard"


class IdeaOut(BaseModel):
    id: int
    session_id: int
    persona_id: int
    approach: str
    approach_label: str
    theme: str
    title: str
    brief: str
    angle: str
    outline: list[str]
    why_now: str
    shelf_life: str
    tags: list[str]
    evidence: list[IdeaLink]
    article_type: str
    builds_on: str
    scores: dict[str, Any]
    score: float
    rank: int
    state: IdeaState
    # Where the idea is in its life (derived from the state and the post it became): see idealab.lifecycle.
    stage: IdeaStage
    stage_label: str
    project_id: int | None
    # The post's title, once the idea is a post.
    project_title: str | None = None
    note: str
    # The idea as a brief for the writer (what "Customize first" opens with).
    prompt: str
    created_at: datetime


class IdeaSessionSummary(BaseModel):
    id: int
    persona_id: int
    persona_name: str
    mode: str
    status: str
    ideas: int
    error: str | None
    created_at: datetime


class IdeaSessionOut(IdeaSessionSummary):
    mix: dict[str, int]
    focus: str
    sparks: str
    notes: list[str]
    job_id: str | None
    items: list[IdeaOut]


class IdeaSessionCreated(BaseModel):
    session: IdeaSessionOut
    job_id: str


class IdeaUpdate(BaseModel):
    state: Literal["new", "saved", "dismissed"] | None = None
    title: str | None = Field(None, min_length=3, max_length=200)
    brief: str | None = Field(None, max_length=2000)
    angle: str | None = Field(None, max_length=1000)
    outline: list[str] | None = Field(None, max_length=12)
    note: str | None = Field(None, max_length=2000)


class IdeaCreate(BaseModel):
    """An idea of the author's own, added straight to the bank."""

    persona_id: int | None = None
    title: str = Field(min_length=3, max_length=200)
    brief: str = Field("", max_length=2000)
    angle: str = Field("", max_length=1000)
    outline: list[str] = Field(default_factory=list, max_length=12)
    note: str = Field("", max_length=2000)


class IdeaSourceCount(BaseModel):
    id: str
    label: str
    count: int
    # How many of those posts were rated Medium hit or Big hit.
    wins: int


class IdeaWriteIn(BaseModel):
    persona_id: int | None = None
    mode: Literal["standard", "ab"] = "standard"


class CountItem(BaseModel):
    id: str
    label: str
    count: int


class FormulaNode(BaseModel):
    id: str
    stage: Literal["article_type", "opener", "body", "closer"]
    label: str


class FormulaLink(BaseModel):
    source: str
    target: str
    value: int


class FormulaFlowOut(BaseModel):
    posts: int
    nodes: list[FormulaNode]
    links: list[FormulaLink]


class PostPoint(BaseModel):
    project_id: int
    title: str
    created_at: datetime
    stage: str
    outcome: str | None
    words: int
    authenticity: float | None
    voice_match: float | None
    critique: float | None


class LessonItem(BaseModel):
    kind: str
    old: str
    new: str
    count: int


class TrackRecordOut(BaseModel):
    posts: int
    published: int
    words: int
    images: int
    references: int
    stages: list[CountItem]
    outcomes: list[CountItem]
    points: list[PostPoint]
    meme_formats: list[CountItem]
    lessons: list[LessonItem]
    playbook: int
    # Posts written from Idea Lab ideas, by the idea's source approach, with how many of them did well.
    idea_sources: list[IdeaSourceCount] = Field(default_factory=list)


class PersonaInsightsOut(BaseModel):
    overview: InsightsOverview
    digest: InsightsDigestOut | None
    fingerprint: FingerprintOut | None
    openers: list[CountItem]
    phrases: list[CountItem]
    formula: FormulaFlowOut
    track_record: TrackRecordOut


# -- hands-on kit ----------------------------------------------------------------------------


class KitFitOut(BaseModel):
    recommended: bool
    article_type: str
    reasons: list[str]


class KitLibraryOut(BaseModel):
    id: str
    label: str


class KitRepoOut(BaseModel):
    owner: str
    name: str
    visibility: Literal["public", "private"]
    url: str
    colab_url: str | None
    pushed_at: str


class KitPromptOut(BaseModel):
    """A prompt the kit ships, so the app can offer a copy button for it."""

    file: str
    title: str
    text: str


class KitOut(BaseModel):
    fit: KitFitOut
    built: bool
    built_at: str | None
    library: str
    note: str
    article_url: str
    # Paths of the kit's files, relative to the repository root.
    files: list[str]
    # What the build left out (code that failed the checks).
    notes: list[str]
    repo: KitRepoOut | None
    default_name: str
    linked: bool
    libraries: list[KitLibraryOut]
    # Every prompt in the kit (an experiment's exact prompts, else the starter prompts), each copyable.
    prompts: list[KitPromptOut] = []


class KitBuildIn(BaseModel):
    library: Literal["auto", "altair", "plotly", "matplotlib", "seaborn"] = "auto"
    note: str = Field(default="", max_length=2000)
    # The published article, for the README and notebook (optional).
    article_url: str = Field(default="", max_length=500)


class KitPushIn(BaseModel):
    # The new repository's name (default: the post's slug); ignored once the kit has a repository.
    name: str | None = Field(default=None, max_length=100)
    visibility: Literal["public", "private"] = "private"


class KitLinkOut(BaseModel):
    added: bool


class GitHubStatusOut(BaseModel):
    installed: bool
    signed_in: bool
    login: str
    message: str
    sign_in_command: str


# -- series ---------------------------------------------------------------------------------------------------------------

SeriesKindId = Literal["progression", "recurring", "chapters"]
BuildMode = Literal["linear", "parallel"]


class SeriesKindOut(BaseModel):
    id: SeriesKindId
    label: str
    hint: str
    example: str
    default_build_mode: BuildMode


class SeriesLink(BaseModel):
    """Where a post sits in its series (for the post page and the posts list)."""

    id: int
    title: str
    kind: SeriesKindId
    position: int
    count: int
    prev_id: int | None = None
    next_id: int | None = None


class SeriesLook(BaseModel):
    """The look every part shares: a house colour scheme, an opening style and brand-kit fields."""

    enabled: bool = True
    ramp: Literal["", "inferno", "magma", "viridis"] = ""
    surface: Literal["", "white", "paper", "light_gray", "slate", "charcoal", "near_black", "ink_black"] = ""
    opening_style: str = Field("auto", max_length=40)
    brand_kit: BrandKit = Field(default_factory=BrandKit)


class TemplateSectionIn(BaseModel):
    heading: str = Field(min_length=1, max_length=120)
    role: str = Field("", max_length=300)


class SeriesTemplate(BaseModel):
    """The recurring template: the sections every part has, in order (the formula is pinned in the series dials)."""

    enabled: bool = False
    sections: list[TemplateSectionIn] = Field(default_factory=list, max_length=12)
    notes: str = Field("", max_length=2000)


class SeriesRepoOut(BaseModel):
    style: RepoStyleId
    ref: str
    label: str
    part0: bool
    compare: bool
    notebooks: list[str]
    scanned_at: str = ""


class SeriesPartPlan(BaseModel):
    """What the outline asks of one part (all optional: a post grouped by hand has none)."""

    title: str = Field("", max_length=200)
    level: str = Field("", max_length=12)
    subject: str = Field("", max_length=80)
    brief: str = Field("", max_length=4000)
    covers: list[str] = Field(default_factory=list, max_length=8)
    avoids: list[str] = Field(default_factory=list, max_length=8)
    key_concepts: list[str] = Field(default_factory=list, max_length=8)
    callbacks: list[str] = Field(default_factory=list, max_length=8)
    setups: list[str] = Field(default_factory=list, max_length=8)
    examples: list[str] = Field(default_factory=list, max_length=8)
    article_type: str = "auto"
    education: Literal["beginner", "intermediate", "expert"] | None = None
    # A part of a series made from a repository: its notebook ("__part0__" for a course's introduction) and the repo
    # paths it is written from.
    notebook: str = Field("", max_length=300)
    focus: list[str] = Field(default_factory=list, max_length=8)


class SeriesPartOut(BaseModel):
    project_id: int
    position: int
    title: str
    prompt: str
    # planned (never written) | writing | written | error
    state: Literal["planned", "writing", "written", "error"]
    stage: str
    outcome: str | None
    error: str | None
    thumbnail_url: str | None
    plan: SeriesPartPlan
    # What the part covered, once written and read (summary and what it taught).
    covered: str = ""
    taught: list[str] = Field(default_factory=list)
    active_job_id: str | None = None
    active_job_kind: str | None = None
    updated_at: datetime


class SeriesSummary(BaseModel):
    id: int
    persona_id: int
    persona_name: str
    title: str
    description: str
    kind: SeriesKindId
    status: str
    part_count: int
    planned: int
    written: int
    thumbnails: list[str]
    updated_at: datetime


class SeriesOut(BaseModel):
    id: int
    persona_id: int
    persona_name: str
    title: str
    description: str
    kind: SeriesKindId
    brief: str
    part_count: int
    dials: dict[str, Any]
    look: SeriesLook
    template: SeriesTemplate
    bible: dict[str, Any]
    build_mode: BuildMode
    status: str
    job_id: str | None
    error: str | None
    stop_requested: bool
    parts: list[SeriesPartOut]
    created_at: datetime
    updated_at: datetime
    # The repository the series is made from (see repos/), or None.
    repo: SeriesRepoOut | None = None


class SeriesCreate(BaseModel):
    """Plan a new series from a brief, or group existing posts (``project_ids``) into one."""

    brief: str = Field("", max_length=8000)
    title: str = Field("", max_length=200)
    kind: SeriesKindId = "progression"
    part_count: int = Field(5, ge=2, le=10)
    persona_id: int | None = None
    dials: Dials = Field(default_factory=Dials)
    look: SeriesLook = Field(default_factory=SeriesLook)
    template: SeriesTemplate | None = None
    build_mode: BuildMode | None = None
    # Group these posts (2 or more, same persona, not in another series) in this order instead of planning.
    project_ids: list[int] = Field(default_factory=list, max_length=10)
    # Plan the outline right away (only without ``project_ids``).
    plan: bool = True
    note: str = Field("", max_length=2000)


class SeriesCreated(BaseModel):
    series: SeriesOut
    job_id: str | None = None


class SeriesUpdate(BaseModel):
    title: str | None = Field(None, max_length=200)
    description: str | None = Field(None, max_length=4000)
    brief: str | None = Field(None, max_length=8000)
    kind: SeriesKindId | None = None
    part_count: int | None = Field(None, ge=2, le=10)
    dials: Dials | None = None
    look: SeriesLook | None = None
    template: SeriesTemplate | None = None
    build_mode: BuildMode | None = None


class SeriesPlanIn(BaseModel):
    note: str = Field("", max_length=2000)


class SeriesPartIn(BaseModel):
    """Add a part: an existing post (``project_id``) or a planned one (``plan``)."""

    project_id: int | None = None
    plan: SeriesPartPlan | None = None


class SeriesPartUpdate(BaseModel):
    plan: SeriesPartPlan


class SeriesOrderIn(BaseModel):
    project_ids: list[int] = Field(min_length=1, max_length=10)


class SeriesWriteIn(BaseModel):
    mode: BuildMode | None = None
    # Only these parts (default: every part not written yet).
    project_ids: list[int] | None = None
    # Write the named parts again even when they are written.
    rewrite: bool = False


class NextPartIn(BaseModel):
    note: str = Field("", max_length=2000)


class NextPartCreated(BaseModel):
    series_id: int
    project_id: int
    job_id: str


# -- From a repo (see repos/) ------------------------------------------------------------------------------------------------


class RepoStyleOut(BaseModel):
    id: RepoStyleId
    label: str
    hint: str
    makes: Literal["post", "series"]
    compare: bool


class RepoScanIn(BaseModel):
    """A public GitHub address or a folder path on this computer."""

    ref: str = Field(min_length=2, max_length=2000)


class RepoNotebookOut(BaseModel):
    path: str
    title: str
    number: int | None = None
    summary: str = ""
    headings: list[str] = Field(default_factory=list)
    figures: list[str] = Field(default_factory=list)
    datasets: list[str] = Field(default_factory=list)


class RepoFigureOut(BaseModel):
    id: str
    url: str
    notebook: str = ""
    context: str = ""
    alt: str = ""
    kind: str = "chart"
    width: int = 0
    height: int = 0


class RepoDatasetOut(BaseModel):
    id: str
    kind: Literal["package_loader", "synthetic", "flat_file", "download"]
    name: str
    detail: str = ""
    notebooks: list[str] = Field(default_factory=list)
    size_bytes: int = 0
    columns: list[str] = Field(default_factory=list)
    rows: int | None = None


class RepoFactsOut(BaseModel):
    """What GitHub says about the repository (None for a folder with no public GitHub remote)."""

    url: str
    description: str = ""
    owner: str = ""
    owner_name: str = ""
    stars: int = 0
    forks: int = 0
    license: str = ""
    created_at: str = ""
    pushed_at: str = ""
    topics: list[str] = Field(default_factory=list)


class RepoScanOut(BaseModel):
    key: str
    kind: Literal["github", "folder"]
    ref: str
    label: str
    title: str
    about: str
    license: str
    languages: list[str]
    dependencies: list[str]
    agent_files: list[str]
    file_count: int
    notebooks: list[RepoNotebookOut]
    figures: list[RepoFigureOut]
    datasets: list[RepoDatasetOut]
    suggested: RepoStyleId
    reason: str
    facts: RepoFactsOut | None = None


class RepoStartIn(BaseModel):
    """Make a post or a series from a scanned repository."""

    ref: str = Field(min_length=2, max_length=2000)
    style: RepoStyleId
    persona_id: int | None = None
    # A course series' notebooks, in the order the parts follow (default: every notebook, in course order).
    notebooks: list[str] | None = Field(None, max_length=10)
    part0: bool = True
    # Look up similar projects (a web search); default: the style's own choice.
    compare: bool | None = None
    figures_off: list[str] = Field(default_factory=list, max_length=200)
    # What the post or series should do (optional: each style has a sensible default).
    brief: str = Field("", max_length=8000)
    title: str = Field("", max_length=200)
    # A package course's number of parts (2-10).
    part_count: int | None = Field(None, ge=2, le=10)
    dials: Dials = Field(default_factory=Dials)
    # Start writing (a post) or planning (a series) right away.
    generate: bool = True


class RepoStartOut(BaseModel):
    project_id: int | None = None
    series_id: int | None = None
    job_id: str | None = None


class RepoFigureIn(BaseModel):
    asset: str = Field(min_length=1, max_length=400)


class RepoRescanOut(BaseModel):
    series: SeriesOut
    # Notebooks new since the series was planned (each got a planned part) and ones that are gone from the repository.
    added: list[str] = Field(default_factory=list)
    missing: list[str] = Field(default_factory=list)
