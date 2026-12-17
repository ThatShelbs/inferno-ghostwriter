"""Project dials: everything is optional and resolves to a smart default."""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, Field

from inferno_ghostwriter.db import Persona
from inferno_ghostwriter.images.opening.styles import clean_style, eligible, suggested
from inferno_ghostwriter.images.opening.styles import label as opening_label
from inferno_ghostwriter.writer import roundup
from inferno_ghostwriter.writer.formulas import (
    AUTO,
    NOTE_FIELDS,
    PART_FIELDS,
    FormulaParts,
    detect_article_type,
    formula_guide,
    formula_label,
    resolve_formula,
)

Education = Literal["beginner", "intermediate", "expert"]
Platform = Literal["medium", "substack", "linkedin", "x", "gumroad", "markdown"]
IncludeCode = Literal["auto", "yes", "no"]
HandsOnCharts = Literal["auto", "lots", "few", "none"]
ReferenceKind = Literal["source", "quote", "social_post", "resource", "related_article", "book", "own_post"]
REFERENCE_KINDS: tuple[ReferenceKind, ...] = ("source", "quote", "social_post", "resource", "related_article", "book", "own_post")
MAX_REFERENCES = 30

TOPICS: dict[str, list[str]] = {
    "Data Science": ["data science", "data scientist", "analysis", "dataset", "statistics", "eda", "sql"],
    "Python Programming": ["python", "pandas", "numpy", "polars", "uv", "pip", "decorator", "asyncio", "notebook", "jupyter"],
    "Data Visualization": [
        "visualization",
        "visualisation",
        "chart",
        "plot",
        "dashboard",
        "matplotlib",
        "viz",
        "pie",
        "map",
        "color",
    ],
    "Machine Learning": [
        "machine learning",
        "model",
        "training",
        "classifier",
        "regression",
        "xgboost",
        "neural",
        "feature engineering",
        "ml",
    ],
    "Causality, Experimentation & Causal Inference": [
        "causal",
        "experiment",
        "a/b",
        "ab test",
        "uplift",
        "counterfactual",
        "treatment effect",
        "randomized",
        "diff-in-diff",
        "synthetic control",
    ],
    "Leading Analytics & Data Science Teams": [
        "team",
        "leader",
        "leadership",
        "manager",
        "hiring",
        "stakeholder",
        "career",
        "mentor",
        "org",
    ],
    "Advanced Analytics at Large Companies": ["enterprise", "at scale", "large company", "fortune", "governance", "operating model"],
    "AI, LLMs & Agents": ["llm", "agent", "agents", "gpt", "claude", "prompt", "rag", "embedding", "genai", "generative ai", "ai"],
    "AI/ML Platforms (AWS, Snowflake)": ["aws", "sagemaker", "snowflake", "cortex", "bedrock", "databricks", "cloud", "platform"],
    "Building with Agentic Coding Tools": [
        "claude code",
        "cursor",
        "antigravity",
        "anti-gravity",
        "copilot",
        "agentic coding",
        "vibe coding",
        "coding agent",
    ],
}

HUMOR_GUIDE = {
    range(0, 3): "Serious and precise; at most one light touch in the whole post.",
    range(3, 6): "Mostly substantive with a few well-placed jokes or wry asides.",
    range(6, 9): "Playful throughout: frequent asides, witty headings, a running gag if it fits.",
    range(9, 11): "Maximum fun while still teaching: jokes in most sections, absurd examples, memorable callbacks.",
}

EDUCATION_GUIDE = {
    "beginner": "Assume no prior knowledge: define every term, use analogies, build up step by step, keep math optional.",
    "intermediate": "Assume working familiarity: define niche terms briefly, focus on practical how and why, include one deeper dive.",
    "expert": "Assume deep expertise: skip basics, go into trade-offs, edge cases, math or implementation details, and cite sources.",
}


# 0-10 style dials. They are relative to the author: 4-6 means "as the author naturally writes",
# so the voice profile stays in charge unless the user deliberately pushes a dial.
STYLE_DIALS: dict[str, tuple[str, dict[range, str]]] = {
    "storytelling": (
        "Storytelling",
        {
            range(0, 2): "Straight explainer: no narrative arc, at most a one-line example of lived experience.",
            range(2, 4): "Lighter on story than the author usually is: a brief anecdote at most, then get to the point.",
            range(4, 7): "Match the author's usual balance of story and explanation.",
            range(7, 9): "More story than usual: open with a concrete personal anecdote and return to it as a thread.",
            range(9, 11): "Story-driven: a personal narrative arc (setup, tension, payoff) carries the whole post.",
        },
    ),
    "opinion": (
        "Opinion strength",
        {
            range(0, 2): "Neutral and balanced: present options and trade-offs, avoid taking sides.",
            range(2, 4): "Measured: share a view but give the other side real airtime.",
            range(4, 7): "Match how strongly the author usually states opinions.",
            range(7, 9): "Opinionated: take a clear stance early and defend it with evidence.",
            range(9, 11): "Bold hot take: a contrarian thesis stated plainly and defended confidently (still fair and accurate).",
        },
    ),
    "formality": (
        "Formality",
        {
            range(0, 2): "Very casual: chatty and loose, like talking to a friend over coffee.",
            range(2, 4): "More relaxed and conversational than the author's usual register.",
            range(4, 7): "Match the author's usual register.",
            range(7, 9): "More polished than usual: tighter sentences, fewer asides, professional tone.",
            range(9, 11): "Formal and authoritative: executive-ready, precise, minimal slang.",
        },
    ),
    "technical_depth": (
        "Technical depth",
        {
            range(0, 2): "Conceptual only: no math, minimal jargon, ideas and implications.",
            range(2, 4): "Light technical detail: name the methods, skip derivations.",
            range(4, 7): "Match the author's usual technical depth.",
            range(7, 9): "Deep: implementation details, parameters, pitfalls and a worked example.",
            range(9, 11): "Very deep: math, benchmarks, edge cases and production-grade detail.",
        },
    ),
    "skimmability": (
        "Skimmability",
        {
            range(0, 2): "Flowing essay: few headings, prose over lists.",
            range(2, 4): "Mostly prose with occasional headings and lists.",
            range(4, 7): "Match the author's usual heading, list and paragraph cadence.",
            range(7, 9): "Highly scannable: frequent descriptive headings, short paragraphs, bolded key takeaways.",
            range(9, 11): "Built for skimmers: a TL;DR up top, headings every few paragraphs, bullets, bold takeaways, a recap.",
        },
    ),
}

PLATFORM_GUIDE: dict[str, str] = {
    "medium": "Medium story: a strong title and subtitle, a hero image, two heading levels, and a satisfying close.",
    "substack": "Substack newsletter: a personal, direct-to-reader opening and a sign-off that fits a newsletter.",
    "linkedin": (
        "LinkedIn article: the first two lines must hook (they show in the feed preview); keep paragraphs to one to three "
        "sentences; use descriptive `##` headings only (LinkedIn articles have two heading levels and drop tables, so use lists "
        "instead of tables); bold one key takeaway per section; speak to practitioners and leaders; end with a question that "
        "invites comments."
    ),
    "x": (
        "X Article (long-form post on X): the first line must hook, because it is all the timeline shows; keep paragraphs to "
        "one to three sentences; use descriptive `##` headings; bold sparingly; X Articles have no tables or code blocks, so use "
        "lists instead of tables and keep code to a few short lines; end with a line that invites replies."
    ),
    "gumroad": "Gumroad: a polished, self-contained piece that reads well as a PDF.",
    "markdown": "Developer blogs (dev.to, Hashnode, Ghost): practical, code-friendly, with clear headings.",
}


class Dials(FormulaParts):
    """What the user can set. Every field is optional and falls back to the persona's defaults.

    The formula fields (article type, opener, body, closer and the author's notes on them) come from ``FormulaParts``.
    """

    target_words: int | None = Field(None, ge=300, le=6000)
    image_count: int | None = Field(None, ge=2, le=22)
    # External references worked into the post (0 = none); the kinds the mix may draw from (empty = all).
    reference_count: int | None = Field(None, ge=0, le=MAX_REFERENCES)
    reference_kinds: list[ReferenceKind] | None = None
    # Who to quote in this post, in the author's words ("practitioners, not academics"); empty = the usual rotation.
    reference_note: str | None = Field(None, max_length=300)
    humor: int | None = Field(None, ge=0, le=10)
    education: Education | None = None
    storytelling: int | None = Field(None, ge=0, le=10)
    opinion: int | None = Field(None, ge=0, le=10)
    formality: int | None = Field(None, ge=0, le=10)
    technical_depth: int | None = Field(None, ge=0, le=10)
    skimmability: int | None = Field(None, ge=0, le=10)
    topic: str | None = None
    # Who the post is for, in the author's words ("data science managers at big companies"); empty = their usual readers.
    audience: str | None = Field(None, max_length=200)
    platform: Platform | None = None
    include_code: IncludeCode | None = None
    # Hands-on charts: images made by running the example code above them. "auto" decides from the article type.
    hands_on_charts: HandsOnCharts | None = None
    revision_passes: int | None = Field(None, ge=0, le=2)
    # How the post opens (see images.opening.styles): a style id or "auto" (the panel picks), plus the author's own direction.
    opening_style: str | None = Field(None, max_length=40)
    opening_note: str | None = Field(None, max_length=400)


class ResolvedDials(BaseModel):
    target_words: int
    image_count: int
    reference_count: int
    reference_kinds: list[ReferenceKind]
    reference_note: str = ""
    humor: int
    humor_guide: str
    education: Education
    education_guide: str
    storytelling: int
    opinion: int
    formality: int
    technical_depth: int
    skimmability: int
    style_guide: str
    # The formula: catalog ids ("auto" = the author's usual way), the author's notes, and the prompt text.
    article_type: str
    opener: str
    body: str
    closer: str
    opener_note: str
    body_note: str
    closer_note: str
    # True when nobody chose the article type and it was read from the brief.
    article_type_detected: bool
    formula_label: str
    formula_guide: str
    topic: str
    audience: str
    platform: Platform
    platform_guide: str
    include_code: IncludeCode
    revision_passes: int
    # Hands-on charts as the post will use them (lots | few | none; "auto" is already decided) and the dial as chosen.
    hands_on_charts: str = "none"
    hands_on_choice: str = "auto"
    # Why (one plain sentence), and whether real data was wanted but "Run example code" is off.
    hands_on_reason: str = ""
    hands_on_blocked: bool = False
    # A visual roundup ("Top 10 data visualizations"): how many examples the brief promises (0 = not a roundup), what
    # they are ("charts", "diagrams", "visuals"), whether the author chose the image count for this post (a roundup then
    # never raises it) and why the automatic count is what it is.
    visual_examples: int = 0
    visual_subject: str = ""
    visual_items: list[str] = Field(default_factory=list)
    image_count_chosen: bool = False
    image_count_reason: str = ""
    # The opening image: the chosen style ("auto" = the panel picks), its label, the author's note, the styles that suit
    # this post best (shown as the hint) and every style the panel may consider on Auto.
    opening_style: str = AUTO
    opening_label: str = ""
    opening_note: str = ""
    opening_suggested: list[str] = Field(default_factory=list)
    opening_eligible: list[str] = Field(default_factory=list)


def classify_topic(text: str) -> str:
    lowered = f" {text.lower()} "
    scores = {
        topic: sum(len(re.findall(rf"(?<![a-z]){re.escape(word)}(?![a-z])", lowered)) * (2 if " " in word else 1) for word in words)
        for topic, words in TOPICS.items()
    }
    best = max(scores, key=lambda t: scores[t])
    return best if scores[best] > 0 else "Data Science"


DEFAULT_WORDS_PER_IMAGE = 350
MIN_WORDS_PER_IMAGE = 150


def auto_image_count(target_words: int, words_per_image: float | None = None) -> int:
    """About as many images as the author uses (their measured words per image), else one per ~350 words."""
    rate = max(MIN_WORDS_PER_IMAGE, words_per_image) if words_per_image else DEFAULT_WORDS_PER_IMAGE
    return max(2, min(12, round(target_words / rate)))


def auto_reference_count(target_words: int) -> int:
    """About one per 150 words: at least eight, at most thirty."""
    return max(8, min(MAX_REFERENCES, round(target_words / 150)))


def _guide(guides: dict[range, str], value: int) -> str:
    return next(text for span, text in guides.items() if value in span)


def style_guide(values: dict[str, int]) -> str:
    """One bullet per style dial, for the plan, draft and critique prompts."""
    return "\n".join(f"- {label} {values[key]}/10: {_guide(guides, values[key])}" for key, (label, guides) in STYLE_DIALS.items())


# Article types that are done alongside the reader (hands-on charts run all through them), and the ones that only
# sometimes show a chart-drawing example, when the subject is data work.
HANDS_ON_TYPES = frozenset({"how_to", "tutorial", "hands_on"})
SOMETIMES_HANDS_ON_TYPES = frozenset({"case_study", "tool_review", "comparison", "explainer"})
HANDS_ON_TOPICS = frozenset({"Data Visualization", "Data Science", "Python Programming"})


# The brief says the post works on a real dataset ("use a real dataset", "public data", "vega_datasets", "analyze the
# Titanic data"). Charts then come from running code on that data; every other post gets illustrative (synthetic) charts.
_REAL_DATA = re.compile(
    r"\breal(?:[- ]world)?\s+(?:data\s?sets?|data)\b"
    r"|\b(?:public|open|built-?in|sample|actual)\s+data\s?sets?\b"
    r"|\bdata\s?sets?\s+(?:via|from|using|in|with)\s+(?:a\s+|the\s+)?(?:python\s+)?(?:package|librar|vega|seaborn|sklearn|scikit|plotly|statsmodels)"
    r"|\bvega[_ ]datasets\b|\bpalmerpenguins\b|\bseaborn\s+(?:data\s?sets?|sample)"
    r"|\b(?:analy[sz]e|explore|walk\s+through|work\s+(?:through|with|on))\s+(?:a|an|the|this|that|some)?\s*(?:real\s+|public\s+)?data\s?set\b",
    re.IGNORECASE,
)


def wants_real_data(brief: str) -> bool:
    """True when the brief itself says the post analyzes a real dataset."""
    return bool(_REAL_DATA.search(brief or ""))


def hands_on_decision(
    choice: str,
    article_type: str,
    topic: str,
    brief: str = "",
    *,
    code_runs: bool,
    include_code: str,
    chart_roundup: bool = False,
) -> tuple[str, str, bool]:
    """``(level, reason, blocked)``: how many charts are drawn from real data by running code, and why.

    ``lots`` for hands-on posts and posts that say they analyze a real dataset, ``few`` where it only sometimes fits, else
    ``none`` (illustrative charts, which are the right default everywhere else). ``blocked`` means real data was asked for
    but the author has not allowed example code to run. ``chart_roundup``: the post walks through example charts
    (``writer/roundup.py``), so each example's code draws its chart on real data when code may run."""
    real = wants_real_data(brief)
    if choice == "none":
        return "none", "Illustrative charts only, as you chose.", False
    if include_code == "no":
        return "none", "Illustrative charts: this post has no code.", False
    wanted = choice in ("lots", "few") or real or article_type in HANDS_ON_TYPES or chart_roundup
    if wanted and not code_runs:
        return "none", "Real-dataset charts need “Run example code” in Settings; illustrative charts are used until then.", True
    if choice in ("lots", "few"):
        return choice, "Real-dataset charts, as you chose.", False
    if real:
        return "lots", "Your brief asks for a real dataset, so charts are drawn by running code on it.", False
    if article_type in HANDS_ON_TYPES:
        return "lots", "A hands-on post: charts are drawn by running the example code.", False
    if chart_roundup:
        return "lots", "A roundup of example charts: each one is drawn by running its code on real data.", False
    if article_type in SOMETIMES_HANDS_ON_TYPES and topic in HANDS_ON_TOPICS:
        return "few", "A few charts may come from real data; the rest are illustrative.", False
    return "none", "Illustrative charts: built from made-up data that shows the idea exactly.", False


def hands_on_level(choice: str, article_type: str, topic: str, brief: str = "", *, code_runs: bool, include_code: str) -> str:
    """The level of ``hands_on_decision`` (``lots`` | ``few`` | ``none``)."""
    return hands_on_decision(choice, article_type, topic, brief, code_runs=code_runs, include_code=include_code)[0]


def resolve(
    dials: Dials,
    persona: Persona,
    prompt: str,
    *,
    default_revisions: int,
    words_per_image: float | None = None,
    code_runs: bool = False,
) -> ResolvedDials:
    """``words_per_image`` is the author's measured image cadence (the voice profile's baseline), for the automatic image count.

    ``code_runs`` is whether the author allowed example code to run on this computer (hands-on charts need it)."""
    humor = dials.humor if dials.humor is not None else persona.default_humor
    education: Education = dials.education or persona.default_education  # type: ignore[assignment]
    if education not in EDUCATION_GUIDE:
        education = "intermediate"
    target_words = dials.target_words or persona.default_target_words or 1500
    platform: Platform = dials.platform or persona.default_platform  # type: ignore[assignment]
    if platform not in PLATFORM_GUIDE:
        platform = "medium"
    include_code: IncludeCode = dials.include_code or persona.default_include_code  # type: ignore[assignment]
    if include_code not in ("auto", "yes", "no"):
        include_code = "auto"
    styles: dict[str, int] = {}
    for key in STYLE_DIALS:
        value = getattr(dials, key)
        styles[key] = max(0, min(10, value if value is not None else getattr(persona, f"default_{key}", 5)))
    chosen = {field: getattr(dials, field) for field in (*PART_FIELDS, *NOTE_FIELDS)}
    formula = resolve_formula(chosen, persona.default_formula)
    # Smart default: with no article type chosen, read it from the brief (nothing found = the author's usual shape).
    detected = formula.article_type == AUTO and detect_article_type(prompt) != AUTO
    if detected:
        formula = formula.model_copy(update={"article_type": detect_article_type(prompt)})
    topic = dials.topic or classify_topic(prompt)
    hands_on_choice = dials.hands_on_charts or getattr(persona, "default_hands_on_charts", "auto") or "auto"
    if hands_on_choice not in ("auto", "lots", "few", "none"):
        hands_on_choice = "auto"
    found = roundup.detect(prompt)
    hands_on, hands_on_reason, hands_on_blocked = hands_on_decision(
        hands_on_choice,
        formula.article_type,
        topic,
        prompt,
        code_runs=code_runs,
        include_code=include_code,
        chart_roundup=found is not None and found.charts,
    )
    # A count the author chose for this post wins; otherwise the persona's default or the author's cadence, raised so a
    # roundup has room for every example plus the opening and closing images.
    count_chosen = dials.image_count is not None
    image_count = dials.image_count or roundup.image_count(
        persona.default_image_count or auto_image_count(target_words, words_per_image), found
    )
    # The post's choice wins; an explicit "auto" on the post overrides the persona's default style.
    opening = clean_style(dials.opening_style if dials.opening_style else getattr(persona, "default_opening_style", AUTO))
    return ResolvedDials(
        opening_style=opening,
        opening_label=opening_label(opening),
        opening_note=(dials.opening_note or "").strip(),
        opening_suggested=suggested(formula.article_type, formula.opener, humor),
        opening_eligible=eligible(formula.article_type, formula.opener, humor),
        **formula.model_dump(),
        article_type_detected=detected,
        formula_label=formula_label(formula),
        formula_guide=formula_guide(formula),
        target_words=target_words,
        image_count=image_count,
        image_count_chosen=count_chosen,
        image_count_reason="" if count_chosen else roundup.reason(found, image_count),
        visual_examples=found.count if found else 0,
        visual_subject=found.subject if found else "",
        visual_items=list(found.items) if found else [],
        reference_count=next(
            n for n in (dials.reference_count, persona.default_reference_count, auto_reference_count(target_words)) if n is not None
        ),
        reference_kinds=[k for k in REFERENCE_KINDS if k in (dials.reference_kinds or REFERENCE_KINDS)],
        reference_note=" ".join((dials.reference_note or "").split()),
        humor=humor,
        humor_guide=_guide(HUMOR_GUIDE, humor),
        education=education,
        education_guide=EDUCATION_GUIDE[education],
        **styles,
        style_guide=style_guide(styles),
        topic=topic,
        hands_on_charts=hands_on,
        hands_on_choice=hands_on_choice,
        hands_on_reason=hands_on_reason,
        hands_on_blocked=hands_on_blocked,
        audience=(dials.audience or "").strip(),
        platform=platform,
        platform_guide=PLATFORM_GUIDE[platform],
        include_code=include_code,
        revision_passes=dials.revision_passes if dials.revision_passes is not None else default_revisions,
    )
