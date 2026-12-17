"""Visual roundups: posts that walk through N visual examples ("Top 10 data visualizations", "7 bar chart types").

A roundup needs one picture per example, each the exact chart or diagram the text names, plus the opening and closing
images. ``detect`` reads the brief with no model call (a number next to a visual noun, "N ways to plot", or an outline
with three or more bullets that name chart or diagram types) and ``dials.resolve`` raises the automatic image count
from it. The planner then names the examples (``ArticlePlan.visual_examples``) and gives each slot its ``form``; the
pipeline raises the count again when the planner found more examples than the brief said (``count_for_plan``).
An image count the author chose for the post always wins.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

MIN_EXAMPLES = 3
MAX_EXAMPLES = 20
MAX_IMAGES = 22

_WORDS = {
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
    "eleven": 11,
    "twelve": 12,
    "thirteen": 13,
    "fourteen": 14,
    "fifteen": 15,
    "sixteen": 16,
    "seventeen": 17,
    "eighteen": 18,
    "nineteen": 19,
    "twenty": 20,
}
_NUM = r"(\d{1,2}|" + "|".join(_WORDS) + r")"
_CHARTISH = r"(?:data[- ]?)?(?:visuali[sz]ations?|viz|charts?|graphs?|plots?|dashboards?|infographics?|maps?|visuals?)"
_DIAGRAMISH = r"diagrams?"
_VISUAL = rf"(?:{_CHARTISH}|{_DIAGRAMISH})"

# "top 10 data visualizations", "10 bar chart types", "7 diagrams every architect", "twelve charts that ..."
# A number of years, people or percent is not a count of examples ("3 years building dashboards").
_NOT_EXAMPLES = (
    r"(?!\s+(?:years?|months?|weeks?|days?|hours?|minutes?|seconds?|times|percent|people|engineers|analysts|teams?|"
    r"companies|customers|users|million|billion|thousand|hundred|k|m)\b)(?!\s*%)"
)
_COUNTED = re.compile(rf"\b(?:top\s+)?{_NUM}{_NOT_EXAMPLES}\s+(?:[a-z][\w'/-]*\s+){{0,4}}?({_VISUAL})\b", re.IGNORECASE)
# "5 ways to plot a distribution", "6 types of bar charts", "8 kinds of architecture diagram"
_WAYS = re.compile(
    rf"\b{_NUM}\s+(?:ways|types|kinds|styles|flavou?rs|varieties)\s+(?:of|to)\s+(?:[a-z][\w'/-]*\s+){{0,3}}?"
    rf"({_VISUAL}|plot|chart|graph|visuali[sz]e|diagram|draw|map)\b",
    re.IGNORECASE,
)

# Names of chart and diagram types, for outline bullets that list them.
FORMS = (
    "bar chart",
    "stacked bar",
    "grouped bar",
    "diverging bar",
    "lollipop",
    "dot plot",
    "dumbbell",
    "slope chart",
    "slopegraph",
    "line chart",
    "area chart",
    "streamgraph",
    "sparkline",
    "scatter",
    "bubble chart",
    "hexbin",
    "histogram",
    "density",
    "ridgeline",
    "box plot",
    "boxplot",
    "violin",
    "heatmap",
    "heat map",
    "treemap",
    "sunburst",
    "waffle",
    "pie chart",
    "donut",
    "doughnut",
    "waterfall",
    "funnel",
    "sankey",
    "alluvial",
    "chord",
    "network graph",
    "radar",
    "spider chart",
    "parallel coordinates",
    "choropleth",
    "gantt",
    "candlestick",
    "bullet chart",
    "small multiples",
    "marimekko",
    "mosaic",
    "tornado",
    "upset",
    "venn",
    "flowchart",
    "flow chart",
    "decision tree",
    "sequence diagram",
    "architecture diagram",
    "swimlane",
    "timeline",
    "mind map",
    "org chart",
    "matrix",
    "pareto",
    "calendar heatmap",
    "kpi card",
)
_FORM_RE = re.compile(r"\b(?:" + "|".join(re.escape(f) for f in FORMS) + r")s?\b", re.IGNORECASE)
_BULLET = re.compile(r"^\s*(?:[-*•]|\d{1,2}[.)])\s+(.+?)\s*$")
_VISUAL_RE = re.compile(r"\b(?:chart|diagram|visuali[sz]ation|infographic|dashboard)s?\b", re.IGNORECASE)


@dataclass(frozen=True)
class Roundup:
    """A post that walks through ``count`` visual examples of one ``subject`` (``items`` when the brief lists them)."""

    count: int
    subject: str  # "charts", "diagrams" or "visuals"
    items: tuple[str, ...] = field(default_factory=tuple)

    @property
    def charts(self) -> bool:
        return self.subject == "charts"


def _number(text: str) -> int:
    return int(text) if text.isdigit() else _WORDS.get(text.lower(), 0)


def _subject(noun: str) -> str:
    noun = noun.lower()
    if "diagram" in noun:
        return "diagrams"
    if noun == "draw" or (noun.startswith("visual") and not noun.startswith("visuali")):
        return "visuals"
    return "charts"


def _bullets(brief: str) -> list[str]:
    """Outline bullets that each name a chart or diagram type ("- Lollipop chart: when bars feel heavy")."""
    found = []
    for line in brief.splitlines():
        m = _BULLET.match(line)
        if m and (_FORM_RE.search(m.group(1)) or _VISUAL_RE.search(m.group(1))):
            name = re.split(r"\s*[:–—]\s+|\s+-\s+|\.\s", m.group(1), maxsplit=1)[0].strip(" *_`")
            found.append(name[:60])
    return found


def detect(brief: str) -> Roundup | None:
    """The roundup this brief describes, or None. A listed outline wins over a number in the text."""
    text = brief or ""
    items = _bullets(text)
    if len(items) >= MIN_EXAMPLES:
        subjects = {_subject(m.group(0)) for i in items if (m := _FORM_RE.search(i) or _VISUAL_RE.search(i))}
        subject = "diagrams" if subjects == {"diagrams"} else "charts" if "charts" in subjects else "visuals"
        return Roundup(min(len(items), MAX_EXAMPLES), subject, tuple(items[:MAX_EXAMPLES]))
    for pattern in (_WAYS, _COUNTED):
        for m in pattern.finditer(text):
            n = _number(m.group(1))
            if MIN_EXAMPLES <= n <= MAX_EXAMPLES:
                return Roundup(n, _subject(m.group(2)))
    return None


def from_dials(count: int, subject: str, items: list[str] | tuple[str, ...] = ()) -> Roundup | None:
    """The roundup stored on resolved dials (``visual_examples``, ``visual_subject``, ``visual_items``)."""
    return Roundup(count, subject or "visuals", tuple(items)) if count else None


def image_count(auto: int, roundup: Roundup | None) -> int:
    """The automatic image count for a post: room for every example plus the opening and closing images."""
    if roundup is None:
        return auto
    return min(MAX_IMAGES, max(auto, roundup.count + 2))


def count_for_plan(count: int, examples: list[str], *, chosen: bool) -> int:
    """The image count once the planner named the examples (it may find more than the brief said); ``chosen`` = the
    author set the count for this post, which always wins."""
    if chosen or not examples:
        return count
    return min(MAX_IMAGES, max(count, len(examples) + 2))


def reason(roundup: Roundup | None, count: int) -> str:
    """Why the automatic image count is what it is ('' when it is the usual cadence)."""
    if roundup is None:
        return ""
    shown = min(roundup.count, count - 2)
    return f"{count} images: one for each of the {shown} example {roundup.subject}, plus the opening and closing images."


def guide(roundup: Roundup | None) -> str:
    """What the planner is told about example visuals and the ``form`` of a slot."""
    rule = (
        'Set a slot\'s `form` only when the text names the exact visual it must be ("Sankey diagram", "decision tree", '
        "\"lollipop chart\"); the picture is then that form and nothing else. Leave it '' otherwise."
    )
    if roundup is None:
        return (
            "If the post walks through several visual examples (chart types, diagram styles, dashboards), list each one, in "
            "order, in `visual_examples` and give each its own slot right after that example's text, with `form` set to its "
            "name; otherwise leave `visual_examples` empty. " + rule
        )
    listed = f" (the brief lists: {'; '.join(roundup.items)})" if roundup.items else ""
    noun = roundup.subject[:-1] if roundup.subject.endswith("s") else roundup.subject
    return (
        f"This post walks through about {roundup.count} example {roundup.subject}{listed}. List every example, in order, in "
        f'`visual_examples` (its name, e.g. "Lollipop chart"), and give each one its own image slot placed right after that '
        f"example's text, with `form` set to that name and a brief that shows that exact {noun} on data or content that suits "
        "the post. These slots come first in your count; any slots left over serve the rest of the post. " + rule
    )
