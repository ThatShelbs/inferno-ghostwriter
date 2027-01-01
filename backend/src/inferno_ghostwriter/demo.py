"""Demo mode: a deterministic stand-in for Claude.

Used by the test suite and by ``inferno-ghostwriter --demo``, which lets you click
through the whole app with canned responses: no API keys, no cost.
"""

from __future__ import annotations

import asyncio
import io
import itertools
import json
import random
import re
from collections.abc import Iterable
from functools import lru_cache
from typing import Any

from PIL import Image
from pydantic import BaseModel

from inferno_ghostwriter import demo_showcase as showcase
from inferno_ghostwriter.llm.base import Citation, OnDelta, OnReset, ResearchResult, SystemBlock, UsageSink
from inferno_ghostwriter.llm.router import painting_refused

VOICE_PROFILE = """# Voice Profile: Test Persona

## Soul
Curious data person who explains things with a grin.

## Voice & Tone
- Wry and direct: "Shocking!"

## Images & Captions
Captions read "Source: X; Author: Name; Made with Tool".
**Visual style:** warm flat illustrations in inferno purples and oranges

## Lexicon
Never use: delve
"""

DRAFT = """# Pie Charts Are Lame

*A friendly roast of everyone's favorite circle.*

{{image:hero}}

Pie charts have a fan club. I am not in it. You probably have strong feelings too.

## Why People Love Pies

They look friendly. They are round. Nobody ever got fired for a pie chart, apparently.

{{image:img2}}

## What To Use Instead

Bar charts. Seriously, bar charts. They let you compare values without squinting.

{{image:img3}}

So the next time you reach for a pie, reach for a bar instead. Your readers will thank you.

{{image:meme}}
"""


PASSAGES = {
    "rewrite": "Bar charts win. Every. Single. Time.",
    "compact": "Bar charts win.",
    "expand": (
        "Bar charts win. Every. Single. Time. The eye compares lengths faster than angles, "
        "so the answer is on the page before the reader has finished the sentence."
    ),
    "add_source": "Bar charts win. Every. Single. Time. [The guide](https://example.com/guide) says the same.",
    "add_quote": (
        'Bar charts win. Every. Single. Time. As [the saying goes](https://example.com/guide), "Simplicity is the ultimate sophistication."'
    ),
}

# Canned research for each reference kind: (exact words, who said them). Quotes and posts must appear in the research.
# Invented demo voices only: demo mode never puts words in a real person's mouth. Research rotates through them,
# skipping anyone the prompt says not to use, so a post never quotes the same demo voice twice.
REFERENCE_WORDS: dict[str, list[tuple[str, str]]] = {
    "quote": [
        ("Simple charts are a kindness to the reader.", "Demo Statistician"),
        ("If you need a legend to read it, redraw it.", "Demo Designer"),
        ("Compare lengths, not angles.", "Demo Researcher"),
        ("A chart is an argument with axes.", "Demo Data Lead"),
    ],
    "social_post": [
        ("Sort your bars. That is the whole post.", "Demo Analyst (@demo.analyst)"),
        ("Every pie chart is a bar chart waiting to happen.", "Demo Engineer (@demo.engineer)"),
        ("Label the bars and delete the legend.", "Demo Educator (@demo.educator)"),
    ],
}


def demo_voice(kind: str, prompt: str, pool: dict[str, list[tuple[str, str]]]) -> tuple[str, str]:
    """The first demo voice for ``kind`` that the research prompt doesn't rule out (the last one if all are)."""
    choices = pool.get(kind, [])
    if not choices:
        return "", ""
    # The planner names a demo voice per slot (as the real one names a person): use the voice in that position.
    if hint := re.search(r"^(?:Look first for|Only) something (.+?) said", prompt, re.MULTILINE):
        names = [who for _, who in REFERENCE_WORDS.get(kind, [])]
        if hint.group(1) in names:
            return choices[names.index(hint.group(1)) % len(choices)]
    avoid = m.group(1) if (m := re.search(r"^Do not use anything by: (.+)$", prompt, re.MULTILINE)) else ""
    return next((c for c in choices if c[1].split(" (")[0] not in avoid), choices[-1])


# The hands-on kit's design for the demo post: beginner code, a synthetic dataset, one prompt.
KIT_DESIGN: dict[str, Any] = {
    "description": "Hands-on companion: swap pie charts for sorted bar charts in a few lines of Python.",
    "library": "altair",
    "learn": ["Load a small dataset with pandas", "Turn a pie chart into a sorted bar chart", "Label bars directly"],
    "datasets": [
        {
            "file": "survey.csv",
            "description": "Made-up survey answers: one row per favourite chart type, with a count.",
            "source": "synthetic",
            "code": (
                "import numpy as np\n"
                "import pandas as pd\n\n"
                "rng = np.random.default_rng(42)  # a fixed seed, so everyone gets the same numbers\n"
                'df = pd.DataFrame({"chart": ["Bar", "Line", "Pie", "Scatter"], "votes": rng.integers(10, 60, 4)})\n'
                'df.to_csv("data/survey.csv", index=False)'
            ),
        }
    ],
    "cells": [
        {
            "anchor": "Bar charts. Seriously, bar charts. They let you compare values without squinting.",
            "lead_in": "Here is the same survey as a sorted bar chart.",
            "code": (
                "import altair as alt\n"
                "import pandas as pd\n\n"
                'survey = pd.read_csv("data/survey.csv")\n\n'
                'alt.Chart(survey, title="Bars make the winner obvious").mark_bar(color=COLORS[3]).encode(\n'
                '    x=alt.X("votes:Q", title="Votes"),\n'
                '    y=alt.Y("chart:N", sort="-x", title=None),\n'
                ")"
            ),
        }
    ],
    "charts": [],
    "scripts": [
        {
            "file": "01_sorted_bars.py",
            "title": "A sorted bar chart",
            "code": 'import pandas as pd\n\nsurvey = pd.read_csv("data/survey.csv")\nprint(survey.sort_values("votes", ascending=False))',
        }
    ],
    "prompts": [
        {
            "title": "Pick the right chart",
            "when": "Before you reach for a pie.",
            "prompt": "I have [DESCRIBE YOUR DATA]. Which chart compares these values most clearly, and why?",
        }
    ],
}


class FakeLLM:
    def __init__(self, delay: float = 0.0, *, showcase: bool = False) -> None:
        # showcase: the polished first-impression post (demo_showcase.py) instead of the small test fixtures.
        self.showcase = showcase
        self.calls: list[dict[str, Any]] = []
        self._reference_numbers = itertools.count(1)
        # Tests turn this on to stand in for GPT image generation (painted candidates); off, nothing is painted.
        self.painter = False
        # Seconds between streamed chunks; demo mode uses a small delay so streaming is visible.
        self.delay = delay

    async def structured(
        self,
        *,
        task: str,
        system: list[SystemBlock],
        prompt: str,
        schema: type[BaseModel],
        effort: str,
        max_tokens: int = 16000,
        usage: UsageSink | None = None,
        images: list[bytes] | None = None,
        model: str | None = None,
    ) -> Any:
        self.calls.append(
            {
                "kind": "structured",
                "task": task,
                "schema": schema.__name__,
                "prompt": prompt,
                "system": system,
                "images": len(images or []),
                "model": model,
                "effort": effort,
            }
        )
        if self.delay:
            await asyncio.sleep(self.delay * 20)
        if usage:
            usage({"input_tokens": 100, "output_tokens": 50, "requests": 1})
        payload = _structured_payload(schema.__name__, prompt, self.showcase)
        if schema.__name__ == "ArticlePlan":
            payload = with_repo_figures(payload, prompt)
        return schema.model_validate(payload)

    async def text(
        self,
        *,
        task: str,
        system: list[SystemBlock],
        prompt: str,
        effort: str,
        max_tokens: int = 64000,
        on_delta: OnDelta | None = None,
        usage: UsageSink | None = None,
        on_reset: OnReset | None = None,
        model: str | None = None,
    ) -> str:
        self.calls.append({"kind": "text", "task": task, "prompt": prompt, "system": system, "model": model})
        if task.startswith("experiment "):
            text = experiment_reply(prompt)
        elif task == "voice profile synthesis":
            text = VOICE_PROFILE
        elif task.startswith("passage "):
            passages = showcase.PASSAGES if self.showcase else PASSAGES
            text = passages.get(task.removeprefix("passage "), passages["rewrite"])
        else:
            text = showcase.DRAFT if self.showcase else DRAFT
        if on_delta:
            step = 24 if self.delay else max(1, len(text) // 2)
            for start in range(0, len(text), step):
                if self.delay:
                    await asyncio.sleep(self.delay)
                await on_delta(text[start : start + step])
        if usage:
            usage({"input_tokens": 1000, "output_tokens": 500, "requests": 1})
        return text

    async def can_paint(self) -> bool:
        # The author's per-job choice ("drawn by code") rules painting out here too, as in the real router.
        return self.painter and not painting_refused()

    async def paint(self, prompt: str, *, images: list[bytes] | None = None, usage: UsageSink | None = None) -> bytes:
        """A flat stand-in picture in the first colour the prompt names."""
        self.calls.append({"kind": "paint", "task": "raster image", "prompt": prompt, "images": len(images or [])})
        found = re.search(r"#[0-9a-fA-F]{6}", prompt)
        # Like the real thing, it paints only 3:2, square or 2:3, whichever the prompt asks for.
        size = (1024, 1024) if "1:1 square" in prompt else (1024, 1536) if "2:3 portrait" in prompt else (1536, 1024)
        out = io.BytesIO()
        Image.new("RGB", size, found.group(0) if found else "#f98e09").save(out, format="PNG")
        if usage:
            usage({"input_tokens": 200, "output_tokens": 20, "requests": 1})
        return out.getvalue()

    async def research(
        self,
        *,
        system: list[SystemBlock],
        prompt: str,
        effort: str,
        max_searches: int = 8,
        usage: UsageSink | None = None,
    ) -> ResearchResult:
        self.calls.append({"kind": "research", "task": "research", "prompt": prompt})
        kind = re.search(r"^Reference kind: (\w+)", prompt, re.MULTILINE)
        if kind:
            # A new example URL every time, and never one the prompt says was tried (the counter restarts with the app),
            # so a redraw visibly finds something else.
            tried = prompt.split("already tried:", 1)[-1].split("\n", 1)[0] if "already tried:" in prompt else ""
            name = kind.group(1)
            number = next(n for n in self._reference_numbers if f"/{name.replace('_', '-')}/{n}," not in f"{tried},")
            url, title = f"https://example.com/{name.replace('_', '-')}/{number}", f"Example {name.replace('_', ' ')} {number}"
            words, who = demo_voice(name, prompt, showcase.REFERENCE_WORDS if self.showcase else REFERENCE_WORDS)
            text = f"Found [{title}]({url})." + (f' {who} said "{words}"' if words else "")
            return ResearchResult(text=text, citations=[Citation(url=url, title=title, cited_text=words)])
        if "\n# Your beat: " in prompt:
            from inferno_ghostwriter.idealab.demo_data import demo_scout

            if self.delay:
                await asyncio.sleep(self.delay * 20)
            if usage:
                usage({"input_tokens": 500, "output_tokens": 300, "requests": 1})
            text, pages = demo_scout()
            return ResearchResult(text=text, citations=[Citation(url=url, title=title) for url, title in pages])
        if prompt.startswith("Style research:"):
            names = re.findall(r"^- (.+?) \[\d+\]$", prompt, re.MULTILINE)
            text = (
                "## Per-writer style notes\n"
                + "\n".join(
                    f"### {n}\n- Short, direct sentences with one vivid example per section.\n- Opens on a concrete moment." for n in names
                )
                + "\n\n## The blend\nTake the clarity of the first writer and the candor of the rest.\n\n## Pitfalls\nDo not imitate; stay fresh."
            )
            return ResearchResult(text=text, citations=[Citation(url="https://example.com/style-notes", title="Style notes")])
        if prompt.startswith("Find projects similar to"):
            pages = [
                ("https://example.com/alternative-a", "Example alternative A"),
                ("https://example.com/alternative-b", "Example alternative B"),
            ]
            text = "Two similar projects: Example alternative A is broader; Example alternative B is faster to start with."
            return ResearchResult(text=text, citations=[Citation(url=url, title=title) for url, title in pages])
        if prompt.startswith("Find the real numbers for the opening chart"):
            text, url = (showcase.OPENING_RESEARCH, showcase.SOURCE_URL) if self.showcase else (DEMO_OPENING_RESEARCH, DEMO_SOURCE_URL)
            return ResearchResult(text=text, citations=[Citation(url=url, title="Example study", cited_text=text)])
        return ResearchResult(
            text="# Best practices for technical blogging\n\n## Titles\n- Be specific.\n\n"
            'As the saying goes, "Simplicity is the ultimate sophistication."',
            citations=[Citation(url="https://example.com/guide", title="Guide")],
        )

    def tasks(self) -> list[str]:
        return [c.get("task", c["kind"]) for c in self.calls]


DIAGRAM_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 675"><rect width="1200" height="675" fill="#fff"/>'
    '<rect x="100" y="250" width="300" height="160" rx="20" fill="#781c6d"/>'
    '<text x="250" y="340" fill="#fcffa4" font-size="28" text-anchor="middle">Data</text></svg>'
)

# A balance scale: a heap of bars outweighs one pie. (Canned drawings follow the app's own rule: objects, never characters.)
HERO_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1600 900"><defs>'
    '<linearGradient id="sky" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#1b0c41"/><stop offset="1" stop-color="#4a0c6b"/>'
    '</linearGradient><radialGradient id="glow" cx=".5" cy=".5" r=".5"><stop offset="0" stop-color="#a52c60" stop-opacity=".75"/>'
    '<stop offset="1" stop-color="#a52c60" stop-opacity="0"/></radialGradient></defs>'
    '<rect width="1600" height="900" fill="url(#sky)"/><ellipse cx="800" cy="470" rx="760" ry="430" fill="url(#glow)"/>'
    '<rect x="0" y="780" width="1600" height="120" fill="#000004" opacity=".45"/>'
    '<g stroke="#fcffa4" stroke-width="5" fill="none"><path d="M380 230 L240 440 M380 230 L520 440"/>'
    '<path d="M1220 370 L1060 600 M1220 370 L1380 600"/></g>'
    '<path d="M380 230 L1220 370" stroke="#fb9b06" stroke-width="22" stroke-linecap="round"/>'
    '<path d="M784 300 L816 300 L830 740 L770 740 Z" fill="#fb9b06"/><rect x="640" y="736" width="320" height="44" rx="18" fill="#fb9b06"/>'
    '<circle cx="800" cy="300" r="34" fill="#fcffa4"/>'
    '<g transform="translate(380 350)"><circle r="86" fill="#cf4446"/><path d="M0 0 L0 -86 A86 86 0 0 1 82 27 Z" fill="#fcffa4"/>'
    '<path d="M0 0 L82 27 A86 86 0 0 1 20 84 Z" fill="#fb9b06"/></g>'
    '<path d="M220 440 H540 Q510 500 380 500 Q250 500 220 440 Z" fill="#f7d13d"/>'
    '<g><rect x="1090" y="520" width="52" height="80" fill="#cf4446"/><rect x="1156" y="460" width="52" height="140" fill="#ed6925"/>'
    '<rect x="1222" y="390" width="52" height="210" fill="#fb9b06"/><rect x="1288" y="300" width="52" height="300" fill="#fcffa4"/></g>'
    '<path d="M1040 600 H1400 Q1368 668 1220 668 Q1072 668 1040 600 Z" fill="#f7d13d"/></svg>'
)

CHART_SPEC = json.dumps(
    {
        "title": "Pie vs bar accuracy",
        "data": {"values": [{"chart": "Pie", "accuracy": 62}, {"chart": "Bar", "accuracy": 91}]},
        "mark": "bar",
        "encoding": {"x": {"field": "chart", "type": "nominal"}, "y": {"field": "accuracy", "type": "quantitative"}},
    }
)


DEMO_TITLES = [
    "Put the Pie Down",
    "Your Pie Chart Is Lying to You",
    "Bar Charts, Every Time",
    "I Tried to Love Pie Charts",
    "Pie Charts: A Polite Takedown",
    "Nobody Can Read Your Pie Chart",
    "The Case Against Slices",
    "Stop Making Me Compare Angles",
]


# A believable voice mix for the waffle chart: categories repeat in this order over the sampled sentences.
_DEMO_MIX = ["Chatty", "Data", "Chatty", "Jokes", "Chatty", "How-to", "Data", "Chatty", "Jokes", "Data"]


def _voice_insights_payload(prompt: str) -> dict[str, Any]:
    section = prompt.split("Numbered sentences", 1)[-1].split("## Output", 1)[0]
    count = len(re.findall(r"^\d+\. ", section, flags=re.MULTILINE))
    return {
        "headline": "Mostly chatty, backed up by data.",
        "tone": [
            "Casual, self-deprecating, a little nerdy",
            "Short punchy sentences, then a quip",
            "Talks straight to you, the reader",
            "Owns mistakes out loud, then moves on",
        ],
        "signature_phrases": ["Here is a confession", "Everyone peeks", "the smallest", "quietly", "Not a real phrase"],
        "steer_clear": ["Hype words: leverage, unlock, game-changer", "Long throat-clearing intros"],
        "mix_categories": [
            {"name": "Chatty", "description": "Talks to the reader like a peer"},
            {"name": "Data", "description": "Numbers, results and evidence"},
            {"name": "Jokes", "description": "Asides and punchlines"},
            {"name": "How-to", "description": "Steps the reader can follow"},
        ],
        "sentence_categories": [{"index": i, "category": _DEMO_MIX[(i - 1) % len(_DEMO_MIX)]} for i in range(1, count + 1)],
        "image_habits": [
            "About one image every few hundred words",
            "Charts right after a colon lead-in",
            "Close with one joke image",
        ],
        "caption_example": "Source: X; Author: Name; Made with Tool",
    }


def _showcase_payload(name: str, prompt: str) -> dict[str, Any] | None:
    """The showcase post's version of a payload, or None to use the shared fixture."""
    if name == "ArticlePlan":
        return showcase.PLAN
    if name == "PostBrief":
        return {"brief": showcase.BRIEF}
    if name == "LinkedInPost":
        return showcase.LINKEDIN
    if name == "TitleOptions":
        return {"title_options": random.sample(showcase.TITLES, 5)}
    if name == "InterviewQuestions":
        return {"questions": showcase.INTERVIEW}
    if name == "SvgSpec":
        if "**hero**" in prompt or "**illustration**" in prompt or "Draw the opening image" in prompt:
            return {
                "svg": showcase.HERO_SVG,
                "alt": "A monitor on a dark desk shows a line falling below its alert mark while a phone lights up",
                "caption": "On call",
            }
        return {
            "svg": showcase.DIAGRAM_SVG,
            "alt": "Four steps before a model ships: eval, guardrails, monitor, rollback",
            "caption": "The pre-launch loop",
        }
    if name == "ChartSpec":
        return {
            "vega_lite_json": showcase.CHART_SPEC,
            "alt": "Line chart of model accuracy falling from 94% to 63% over eight weeks",
            "caption": "Accuracy after launch",
            "data_is_illustrative": True,
        }
    if name == "OpeningIdeas":
        return opening_ideas_payload(
            prompt,
            showcase.OPENING_CONCEPTS,
            "Plain labels; one clear takeaway",
            "Teams' monitoring practices, from a model-operations survey",
        )
    if name == "OpeningBuild":
        match = re.search(r"Template `([a-z0-9_]+)`", prompt)
        return opening_build_payload(match.group(1) if match else "cheat_grid", showcase.OPENING_BUILDS, "Shipping models, measured.")
    if name == "ReferenceEdits":
        return _reference_edits(prompt)
    if name == "MemeIdeas":
        return meme_ideas_payload(prompt, True)
    if name == "MemeBuild":
        match = re.search(r"Format `([a-z0-9_]+)`", prompt)
        return meme_build_payload(match.group(1) if match else "terminal", True)
    return None


_EXPERIMENT_CODE = {
    "matplotlib": 'import matplotlib.pyplot as plt\nfrom vega_datasets import data\n\ndf = data.movies().dropna(subset=["Major_Genre", "MPAA_Rating"])\n'
    'table = df.groupby(["Major_Genre", "MPAA_Rating"]).size().unstack(fill_value=0)\ntable.plot.barh(stacked=True, colormap="viridis")\nplt.show()',
    "plotly": 'import plotly.express as px\nfrom vega_datasets import data\n\ndf = data.movies().dropna(subset=["Major_Genre", "MPAA_Rating"])\n'
    'fig = px.histogram(df, y="Major_Genre", color="MPAA_Rating", color_discrete_sequence=px.colors.sequential.Viridis)\nfig.show()',
    "seaborn": 'import seaborn as sns\nfrom vega_datasets import data\n\ndf = data.movies().dropna(subset=["Major_Genre", "MPAA_Rating"])\n'
    'sns.histplot(df, y="Major_Genre", hue="MPAA_Rating", multiple="stack", palette="viridis")',
    "altair": 'import altair as alt\nfrom vega_datasets import data\n\ndf = data.movies().dropna(subset=["Major_Genre", "MPAA_Rating"])\n'
    'alt.Chart(df).mark_bar().encode(y="Major_Genre:N", x="count()", color="MPAA_Rating:N").show()',
    "bokeh": 'from bokeh.plotting import figure, show\nfrom vega_datasets import data\n\ndf = data.movies().dropna(subset=["Major_Genre"])\n'
    'counts = df["Major_Genre"].value_counts()\np = figure(y_range=list(counts.index))\np.hbar(y=list(counts.index), right=list(counts.values), height=0.8)\nshow(p)',
}


def experiment_code(library: str) -> str:
    """Canned example code for a library (any unknown one gets the matplotlib version)."""
    return _EXPERIMENT_CODE.get(library, _EXPERIMENT_CODE["matplotlib"])


def experiment_reply(prompt: str) -> str:
    """What the fake model answers to an experiment prompt: the library the prompt names, as a chat answer with one code block."""
    named = re.search(r"Use the Python library ([A-Za-z]+)", prompt)
    library = named.group(1).lower() if named else "matplotlib"
    code = experiment_code(library)
    return f"Here is a stacked bar chart of films per genre by rating.\n\n```python\n{code}\n```\n\nThe code is about {len(code.splitlines())} lines."


# An illustrative Python chart (images/pychart.py): the names in capitals are set by the app before it runs.
CHART_CODE = """import matplotlib.pyplot as plt

steps = ["Collect", "Clean", "Model", "Ship"]
hours = [3, 11, 4, 2]
fig, ax = plt.subplots(figsize=FIGSIZE, dpi=DPI)
ax.bar(steps, hours, color=[FOCUS if h == max(hours) else MUTED for h in hours])
for i, h in enumerate(hours):
    ax.text(i, h + 0.2, f"{h} h", ha="center", color=INK)
ax.set_yticks([])
ax.spines["left"].set_visible(False)
fig.tight_layout()
fig.savefig(OUTPUT_PATH, dpi=DPI, facecolor=SURFACE)"""
DEMO_CHART_ALT = "Bar chart of hours per step: cleaning takes 11 hours, far more than collecting, modeling or shipping."


def _structured_payload(name: str, prompt: str = "", is_showcase: bool = False) -> dict[str, Any]:
    # A roundup brief gets its own plan even in the showcase demo, so the demo shows one image per example.
    if name == "ArticlePlan" and (roundup := _roundup_plan(prompt)) is not None:
        return roundup
    if is_showcase and (payload := _showcase_payload(name, prompt)) is not None:
        return payload
    if name == "SampleAnalysis":
        return {
            "summary": "A roast of word clouds.",
            "topic": "Data Visualization",
            "title_pattern": "Blunt opinion as title",
            "hook": "Opens with a trend statistic.",
            "structure": "Problem, story, limitations, alternatives.",
            "voice_traits": ["Wry: 'Shocking!'"],
            "tone": "Playful but informed",
            "sentence_rhythm": "Medium sentences with short punchlines.",
            "reader_relationship": "Talks to the reader as a peer.",
            "humor_devices": ["Sarcastic one-liners"],
            "storytelling": "Personal discovery arc.",
            "teaching_moves": ["Shows bad example then better one"],
            "credibility_moves": ["Cites sources"],
            "image_usage": "Every section has a chart; captions credit source and tool.",
            "closing": "Ends with a call to action.",
            "signature_phrases": ["So you're telling me"],
            "notable_quotes": ["Shocking!"],
            "techniques_to_borrow": ["Use a running joke"],
        }
    if name == "ArticlePlan":
        return {
            "title_options": ["Pie Charts Are Lame", "Stop Baking Pies", "The Pie Chart Problem", "Bars > Pies", "Slice of Truth"],
            "chosen_title": "Pie Charts Are Lame",
            "subtitle": "A friendly roast of everyone's favorite circle.",
            "hook": "Admit to hating pie charts.",
            "sections": [
                {"heading": "Why People Love Pies", "key_points": ["they look friendly"], "approx_words": 300, "include_code": False},
                {"heading": "What To Use Instead", "key_points": ["bar charts"], "approx_words": 300, "include_code": False},
            ],
            "closing": "Reach for a bar.",
            "joke": "A pie chart of things pie charts are good for.",
            "callbacks": [
                {
                    "kind": "key_concept",
                    "idea": "Humans compare lengths far better than angles.",
                    "introduce_in": 0,
                    "revisit_in": [1],
                    "payoff": "The closing advice is just this idea, applied.",
                },
                {
                    "kind": "running_joke",
                    "idea": "The author's ongoing feud with the office pie chart.",
                    "introduce_in": -1,
                    "revisit_in": [0, 1],
                    "payoff": "The meme declares a winner.",
                },
            ],
            "image_slots": [
                {"slot_id": "hero", "kind": "hero", "section_index": -1, "purpose": "Thumbnail", "brief": "A sad pie"},
                {"slot_id": "x1", "kind": "diagram", "section_index": 0, "purpose": "Show why pies mislead", "brief": "Flow diagram"},
                {"slot_id": "x2", "kind": "chart", "section_index": 1, "purpose": "Compare accuracy", "brief": "Bar chart"},
                {"slot_id": "meme", "kind": "meme", "section_index": 1, "purpose": "Closing laugh", "brief": "Pie meme"},
            ],
            "tags": ["Data Visualization", "Charts"],
        }
    if name == "PostEdits":
        return _humanize_edits(prompt) if "<targets>" in prompt else _post_edits(prompt)
    if name == "CloserVerdicts":
        return {"verdicts": [{"number": i + 1, "closer": "same", "reason": ""} for i in range(prompt.count("<passage number="))]}
    if name == "TwinVerdicts":
        return _twin_verdicts(prompt)
    if name == "InterviewQuestions":
        return {"questions": DEMO_INTERVIEW}
    if name == "SourceDigest":
        found = re.search(r"^Source: (.+) \((\w+)\)$", prompt, re.MULTILINE)
        label, kind = (found.group(1), found.group(2)) if found else ("the source", "source")
        return {
            "what_it_is": f"{label} is a {kind} source: a small, well-organized project with a clear purpose.",
            "how_it_works": "It has a short README, a main module and a few helpers that fit together in a straight line.",
            "key_points": [
                f"{label} does one thing well",
                "It ships with a README that explains the first run",
                "Its main module is under 200 lines",
            ],
            "code_snippets": [],
            "quotes": [],
            "caveats": ["It has no tests yet"],
            "angles": ["Why small tools beat big ones", "What building it taught the author"],
        }
    if name == "ScreenshotReading":
        return {
            "transcript": "Shipping a data tool is easy. Getting anyone to read the README is the hard part.",
            "author": "A developer (@dev)",
            "what_it_shows": "A post on a social network with a few thousand likes.",
            "details": ["About 4,200 likes", "Posted this week"],
        }
    if name == "HandsOnFix":
        return {"code": experiment_code("matplotlib"), "what_changed": "Loaded the data from the packaged copy."}
    if name == "ChartCode":
        return {
            "code": CHART_CODE,
            "library": "matplotlib",
            "form": "bar chart",
            "alt": DEMO_CHART_ALT,
            "caption": "Most of the time goes to one step.",
        }
    if name == "ExampleCode":
        return {
            "code": experiment_code("matplotlib"),
            "lead_in": "Here is the same idea on a real dataset, the movies that ship with vega_datasets.",
            "summary": "Uses the Vega movies dataset with matplotlib.",
        }
    if name == "ImageTextEdits":
        return _image_text_edits(prompt)
    if name == "ImageDescription":
        return {"shows": DEMO_UPLOAD_SHOWS, "alt": "The author's own picture for this part of the post."}
    if name == "ImagePlacement":
        return _image_placement(prompt)
    if name == "ReferencePlan":
        return _reference_plan(prompt)
    if name == "UrlPlacement":
        return _url_placement(prompt)
    if name == "ReferenceEdits":
        return _reference_edits(prompt)
    if name == "TitleOptions":
        # Shuffled so "New options" visibly changes the list in demo mode.
        return {"title_options": random.sample(DEMO_TITLES, 5)}
    if name == "Critique":
        return {
            "voice": 8,
            "tone": 8,
            "structure": 8,
            "humor_match": 7,
            "education_match": 8,
            "skimmability": 9,
            "image_placement": 8,
            "callbacks": 7,
            "overall": 8,
            "strengths": ["Punchy"],
            "issues": ["Opening is generic"],
            "revision_instructions": ["Open with a personal confession"],
        }
    if name == "OpeningIdeas":
        return opening_ideas_payload(prompt)
    if name == "OpeningBuild":
        match = re.search(r"Template `([a-z0-9_]+)`", prompt)
        return opening_build_payload(match.group(1) if match else "cheat_grid")
    if name == "SvgSpec":
        if "**hero**" in prompt or "**illustration**" in prompt or "Draw the opening image" in prompt:
            return {
                "svg": HERO_SVG,
                "alt": "A balance scale where a set of bars outweighs a pie chart",
                "caption": "Bars carry more weight",
            }
        return {"svg": DIAGRAM_SVG, "alt": "A diagram", "caption": "How pies mislead"}
    if name == "SvgMemeSpec":
        # Edits of memes made before the meme catalog existed.
        return {
            "svg": HERO_SVG,
            "alt": "A scale where bars outweigh a pie",
            "caption": "Pie logic",
            "top_text": "Pie chart",
            "bottom_text": "Bar chart",
        }
    if name == "MemeIdeas":
        return meme_ideas_payload(prompt)
    if name == "MemeBuild":
        match = re.search(r"Format `([a-z0-9_]+)`", prompt)
        return meme_build_payload(match.group(1) if match else "terminal")
    if name == "DataArtSpec":
        pitched = re.search(r"The pitch named the engine `([a-z_]+)`", prompt)
        return {
            "engine": pitched.group(1) if pitched else "fan_streams",
            "shape": "",
            "colour": "auto",
            "seed": 7,
            "density": 0.6,
            "focus": 0.5,
            "energy": 0.4,
            "inputs": 3,
            "outputs": 4,
            "accent": 0.6,
            "contrast": 0.6,
        }
    if name == "PitchRanking":
        return pitch_ranking_payload(prompt)
    if name == "SheetVerdict":
        return sheet_verdict_payload(prompt)
    if name == "ImageBriefs":
        return image_briefs_payload(prompt)
    if name == "DiagramDesign":
        asked = re.search(r"(?:Fill the|Edit this) `([a-z0-9_]+)` diagram", prompt)
        if asked and asked.group(1) != "pipeline":
            from inferno_ghostwriter.images.diagrams.samples import SAMPLES

            if asked.group(1) in SAMPLES:
                return {"diagram": SAMPLES[asked.group(1)], "caption": "The idea at a glance"}
        return {
            "diagram": {
                "template": "pipeline",
                "alt": "Four steps before a model ships: eval, guardrails, monitor, rollback.",
                "steps": [
                    {"label": "Eval", "note": "Score it on held-out data"},
                    {"label": "Guardrails", "note": "Block the worst outputs"},
                    {"label": "Monitor", "note": "Watch drift every day"},
                    {"label": "Rollback", "note": "One click back"},
                ],
                "highlight": 2,
                "edge_labels": ["scores", "safe outputs", "alerts"],
                "takeaway": "Monitoring is the step that catches what evals missed.",
            },
            "caption": "The pre-launch loop",
        }
    if name == "BodyIdeas":
        return body_ideas_payload(prompt)
    if name == "SlideDesign":
        return slide_design_payload(prompt)
    if name == "SlideFillDesign":
        return slide_fill_payload(prompt)
    if name == "CardDesign":
        from inferno_ghostwriter.images.cards.design import demo_payload as card_payload

        return card_payload(prompt)
    if name == "ChartSpec":
        return {"vega_lite_json": CHART_SPEC, "alt": "Bar chart", "caption": "Accuracy by chart type", "data_is_illustrative": True}
    if name == "ChartRecipeDesign":
        from inferno_ghostwriter.images.charts.samples import design_payload

        return design_payload(prompt)
    if name == "PostBrief":
        return {"brief": "Why pie charts mislead\n- angles are hard to compare\n- use sorted bars\n- a tiny matplotlib example"}
    if name == "AIDetectionJudgement":
        return {
            "human_score": 82,
            "verdict": "Reads like the author: specific, opinionated and a little sarcastic.",
            "human_signals": ["Wry one-liners", "A concrete recommendation"],
            "ai_signals": ["The closing line is a tidy summary"],
            "flagged_passages": [
                {
                    "quote": "Your readers will thank you.",
                    "reason": "Stock closing line",
                    "suggestion": "End on a specific, slightly cheeky instruction instead.",
                }
            ],
        }
    if name == "KitDesign":
        return KIT_DESIGN
    if name == "LinkedInPost":
        return {
            "hook": "I stopped making pie charts in 2019. My dashboards got better overnight.",
            "body": "Humans compare lengths far better than angles.\n\nSo the next time you reach for a pie, reach for a sorted bar.\n\n"
            "What chart do you wish would disappear from slide decks?\n\nFull article in the comments.",
            "hashtags": ["DataVisualization", "Analytics", "data viz"],
        }
    if name == "VoiceInsights":
        return _voice_insights_payload(prompt)
    if name == "Judgement":
        return {"reasoning": "Passage A has the author's wry asides.", "authentic": "A", "confidence": 3, "similarity": 7}
    if name == "EvolutionPlan":
        return {
            "summary": "You trimmed the throat-clearing and swapped abstract lines for a concrete example.",
            "items": [
                {
                    "area": "Voice & Tone",
                    "change": "Open each section with the concrete example, then name the rule.",
                    "evidence": "You moved the bar-chart example above the explanation.",
                    "target": "profile",
                },
                {
                    "area": "Lexicon",
                    "change": "Cut hedges like 'it is worth noting'; say the thing.",
                    "evidence": "Removed: 'It is worth noting that'.",
                    "target": "profile",
                },
                {
                    "area": "Humor",
                    "change": "End a section on a one-line aside when the point is already made.",
                    "evidence": "Added: 'Honestly, it only misbehaved because nobody stopped them.'",
                    "target": "playbook",
                },
            ],
        }
    if name == "SecretSauce":
        return {
            "summary": "The title promised a fight and the post delivered one, with a fix readers could use the same day.",
            "items": [
                {
                    "area": "Titles",
                    "change": "Pick a side in the title and defend it in the first paragraph.",
                    "evidence": "'Pie Charts Are Lame' then 'I am not in it.'",
                    "target": "playbook",
                },
                {
                    "area": "Structure Blueprint",
                    "change": "Pair every complaint with a replacement the reader can use today.",
                    "evidence": "'What To Use Instead' follows the roast.",
                    "target": "playbook",
                },
            ],
        }
    if name == "ProfileEdits":
        # The Lexicon heading is in every demo and sample profile; the second change is left for the fallback rule.
        return {
            "summary": "Added a rule to the Lexicon.",
            "edits": [{"item": "c1", "find": "## Lexicon", "replace": "## Lexicon\n\n- Lead with the concrete example, then the rule."}],
        }
    if name == "ImprovementPlan":
        return {
            "weakness": "The focal point competes with the background.",
            "improvements": ["Enlarge the focal element and calm the background", "Cut any text that repeats the caption"],
            "keep": ["The central metaphor"],
            "fresh_angle": "Show the same idea from a surprising viewpoint.",
        }
    if name == "SeriesOutline":
        return _series_outline(prompt)
    if name == "RepoComparison":
        return _repo_comparison(prompt)
    if name == "NextPart":
        position = int(m.group(1)) if (m := re.search(r"part (\d+)\.", prompt)) else 2
        return {**_series_part(position, "The idea, taken further"), "why": "It picks up where the last part left off."}
    if name == "PartDigest":
        return _part_digest(prompt)
    if name in ("TrendDigest", "IdeaBatch", "IdeaRanking"):
        from inferno_ghostwriter.idealab import demo_data

        return {"TrendDigest": demo_data.demo_digest, "IdeaBatch": demo_data.demo_batch, "IdeaRanking": demo_data.demo_ranking}[name](
            prompt
        )
    raise AssertionError(f"FakeLLM has no payload for {name}")


LEVELS = ("101", "102", "103", "201", "202", "203", "301", "302", "303", "401")
_FIGURE_RE = re.compile(r"^- `([^`]+)` \(", re.MULTILINE)


def with_repo_figures(plan: dict[str, Any], prompt: str) -> dict[str, Any]:
    """A plan that shows the repository's figures where the planner was offered some (one per in-body slot, in order)."""
    if "Figures from the repository" not in prompt:
        return plan
    figures = _FIGURE_RE.findall(prompt.split("Figures from the repository", 1)[1])
    if not figures:
        return plan
    slots = []
    for slot in plan.get("image_slots", []):
        if slot.get("kind") not in ("hero", "meme") and figures:
            slot = {**slot, "kind": "chart", "asset": figures.pop(0)}
        slots.append(slot)
    return {**plan, "image_slots": slots}


def _repo_comparison(prompt: str) -> dict[str, Any]:
    """Generic alternatives, each linked to a source the research cited."""
    urls = re.findall(r"^- [^\n]*?: (https?://\S+)$", prompt, re.MULTILINE)
    return {
        "alternatives": [
            {
                "name": f"Example alternative {chr(65 + i)}",
                "url": url,
                "does_better": "It covers more ground out of the box.",
                "does_worse": "It takes longer to get a first result.",
            }
            for i, url in enumerate(urls[:3])
        ],
        "unique": "It teaches with one running dataset from the first notebook to the last.",
    }


def _series_part(position: int, subject: str, kind: str = "progression") -> dict[str, Any]:
    """One planned part of a demo series (generic: no product names)."""
    level = LEVELS[(position - 1) % len(LEVELS)] if kind == "progression" else ""
    education = ("beginner", "intermediate", "expert")[min(2, (position - 1) // 2)] if kind == "progression" else None
    return {
        "title": f"{subject}: part {position}" + (f" ({level})" if level else ""),
        "level": level,
        "subject": f"Subject {position}" if kind == "recurring" else "",
        "brief": f"Part {position} of the series takes the reader one step further into {subject.lower()}.",
        "covers": [f"Step {position} of the method", f"A worked example only part {position} uses"],
        "avoids": [f"The basics (part {position - 1})"] if position > 1 else [],
        "key_concepts": [f"Key idea {position}"],
        "callbacks": [f"The first example from part {position - 1}, revisited"] if position > 1 else [],
        "setups": [f"A question part {position + 1} answers"],
        "examples": [f"Example dataset {position}"],
        "article_type": "auto",
        "education": education,
    }


def _series_outline(prompt: str) -> dict[str, Any]:
    count = int(m.group(1)) if (m := re.search(r"exactly (\d+) parts", prompt)) else 3
    brief = prompt.split("<brief>", 1)[-1].split("</brief>", 1)[0].strip().splitlines()
    subject = (brief[0] if brief else "The series").strip().rstrip(".")[:60] or "The series"
    kind = m.group(1).lower() if (m := re.search(r"Kind of series: \*\*(\w+)\*\*", prompt)) else "progression"
    start = 1 + len(re.findall(r'(?m)^\d+\. "', prompt.split("already written", 1)[-1])) if "already written" in prompt else 1
    return {
        "title": f"{subject}: the series",
        "description": f"A {count}-part series that takes the reader from the first step to doing it on their own.",
        "bible": {
            "journey": "The reader starts curious and finishes able to do it themselves.",
            "shared_terms": [{"term": "the baseline", "meaning": "the simplest version that works"}],
            "running_jokes": [{"joke": "The chart nobody asked for", "introduce_in": 1, "callbacks_in": [2]}],
            "conventions": ["Every part opens with the question it answers", "Every part ends with one thing to try"],
            "recurring_structure": (
                [{"heading": "The setup", "role": "What we build"}, {"heading": "The build", "role": "Step by step"}]
                if kind == "recurring"
                else []
            ),
        },
        "parts": [_series_part(i, subject, kind) for i in range(start, start + count)],
    }


def _part_digest(prompt: str) -> dict[str, Any]:
    """A digest of the post in the prompt (its first sentence is the quote, so it survives the check)."""
    post = prompt.split("<post", 1)[-1].split(">", 1)[-1].split("</post>", 1)[0] if "<post" in prompt else ""
    paragraph = next(
        (
            line.strip()
            for line in post.splitlines()
            if line.strip() and not line.lstrip().startswith(("#", "{{", "```", "-", ">", "|", "*"))
        ),
        "",
    )
    sentence = re.split(r"(?<=[.!?])\s", paragraph, maxsplit=1)[0] if paragraph else ""
    headings = [line[3:].strip() for line in post.splitlines() if line.startswith("## ")]
    return {
        "summary": "The post makes its case with one worked example and a clear takeaway.",
        "taught": headings[:4] or ["The main idea of the post"],
        "key_terms": ["the baseline: the simplest version that works"],
        "examples": ["The worked example in the post"],
        "running_jokes": ["The chart nobody asked for"],
        "quotes": [sentence] if len(sentence) >= 20 else [],
        "promises": ["A deeper look in the next part"],
    }


DEMO_TWEAK = " Honestly, it only misbehaved because nobody stopped them."


def _post_edits(prompt: str) -> dict[str, Any]:
    """One small edit to the post in the prompt: append a sentence to its first body paragraph."""
    feedback = prompt.split("<feedback>", 1)[-1].split("</feedback>", 1)[0].lower()
    post = prompt.split("<post>", 1)[-1].split("</post>", 1)[0]
    paragraph = next(
        (
            line.strip()
            for line in post.splitlines()
            if line.strip() and not line.lstrip().startswith(("#", "*", "{{", "```", "-", ">", "|"))
        ),
        "",
    )
    image_changes = []
    if "image" in feedback or "diagram" in feedback:
        image_changes = [{"slot_id": "img2", "brief": "A flow diagram of how a pie chart hides the difference between slices"}]
    new_images = []
    if "more images" in feedback or "add an image" in feedback:
        new_images = [
            {
                "kind": "diagram",
                "purpose": "Shows the idea at a glance",
                "brief": "A simple diagram of the idea in this paragraph",
                "anchor_text": paragraph,
            }
        ]
    return {
        "summary": "Added a wry aside to the opening." + (" Redrew the diagram with a new idea." if image_changes else ""),
        "edits": [{"find": paragraph, "replace": paragraph + DEMO_TWEAK}] if paragraph and not new_images else [],
        "image_changes": image_changes,
        "new_images": new_images,
    }


DEMO_HUMANIZE = " Ask me how I know: one Tuesday, one dashboard, one very confused VP."
# One aside per rewritten passage, so a demo sweep does not repeat itself.
DEMO_HUMANIZE_LINES = (
    DEMO_HUMANIZE,
    " I have the calendar invite to prove it.",
    " We argued about it for 40 minutes. The bar chart won.",
    " My first version was wrong, by the way.",
    " Nobody told me that in 2019.",
)
DEMO_INTERVIEW = [
    "What is the worst pie chart you have ever had to defend in a meeting?",
    "What finally made you switch to bar charts?",
    "Who is this post really for: analysts, or the people who ask them for charts?",
    "What is the one rule you would tape to every analyst's monitor?",
]


def _humanize_edits(prompt: str) -> dict[str, Any]:
    """Give each target that appears in the post a specific, lived-in aside."""
    post = prompt.split("<post>", 1)[-1].split("</post>", 1)[0]
    targets = re.findall(r"<target number=\"\d+\"[^>]*>\n(.*?)\n</target>", prompt, flags=re.S)
    quotes = [t.strip() for t in targets if t.strip() and t.strip() in post]
    return {
        "summary": "Gave the most machine-like passages a concrete moment.",
        "edits": [{"find": q, "replace": q + DEMO_HUMANIZE_LINES[i % len(DEMO_HUMANIZE_LINES)]} for i, q in enumerate(quotes)],
        "image_changes": [],
    }


def _twin_verdicts(prompt: str) -> dict[str, Any]:
    """Alternate the pick; fairly sure each time, so a demo post shows one caught passage and one that passed."""
    count = int(m.group(1)) if (m := re.search(r"Here are (\d+) pairs", prompt)) else 0
    return {
        "verdicts": [
            {
                "pair": i,
                "human": "A" if i % 2 else "B",
                "confidence": 75,
                "giveaway": "Every sentence lands with the same tidy rhythm" if i % 2 else "",
            }
            for i in range(1, count + 1)
        ]
    }


DEMO_IMAGE_SYNC = " The picture changed, so this line did too."
DEMO_UPLOAD_SHOWS = "A photo of a whiteboard sketch with three boxes labeled Ingest, Train and Serve."
DEMO_PLACEMENT_EDIT = " The diagram below shows it."


def _paragraphs(post: str) -> list[str]:
    return [p.strip() for p in post.split("\n\n") if p.strip()]


# The lines of an image's description that say what it shows (the editor ignores reworded alt text and captions).
_SHOWN = ("Format:", "Style:", "Shows:", "Drawn as:", "Data:", "Words:")


def _image_text_edits(prompt: str) -> dict[str, Any]:
    """Like a careful editor: touch the text only when a changed image's format or style really changed."""
    changes = prompt.split("<post>", 1)[0].split("### `")[1:]
    post = prompt.split("<post>", 1)[-1].split("</post>", 1)[0]
    paragraphs = _paragraphs(post)
    edits = []
    for block in changes:
        slot = block.split("`", 1)[0]
        was, _, now = block.partition("Now:")
        key = lambda text: [line for line in text.splitlines() if line.startswith(_SHOWN) or " image `" in line]  # noqa: E731
        if key(was) == key(now):
            continue
        tag = "{{image:" + slot + "}}"
        at = next((i for i, p in enumerate(paragraphs) if p == tag), None)
        before = next((p for p in reversed(paragraphs[: at or 0]) if not p.startswith(("#", "{", "```", "|", ">", "-"))), "")
        if before:
            edits.append({"find": before, "replace": before + DEMO_IMAGE_SYNC})
    return {"summary": "Matched the text to the new image." if edits else "", "edits": edits}


def _image_placement(prompt: str) -> dict[str, Any]:
    """A diagram right after the paragraph that holds the highlight, with one sentence pointing at it."""
    selection = prompt.split("<highlight>", 1)[-1].split("</highlight>", 1)[0].strip()
    post = prompt.split("<post>", 1)[-1].split("</post>", 1)[0]
    paragraph = next((p for p in _paragraphs(post) if selection and selection in p), selection)
    return {
        "kind": "diagram",
        "purpose": "Show the idea the highlighted passage describes",
        "brief": "A flow diagram of: " + selection[:200],
        "claim": "The highlighted passage is a sequence of steps, and the order matters.",
        "parts": ["First step", "Second step", "Third step"],
        "relation": "sequence",
        "anchor_text": paragraph,
        "edits": [{"find": paragraph, "replace": paragraph + DEMO_PLACEMENT_EDIT}] if paragraph else [],
        "summary": "Added a diagram after that paragraph and pointed to it.",
    }


_REFERENCE_PLACEMENT = {
    "source": "inline",
    "quote": "blockquote",
    "social_post": "blockquote",
    "resource": "go_deeper",
    "related_article": "go_deeper",
    "book": "go_deeper",
    "own_post": "go_deeper",
}


def _reference_plan(prompt: str) -> dict[str, Any]:
    """Anchor references in the first sentence of each plain paragraph that has no link yet."""
    count = int(m.group(1)) if (m := re.search(r"Plan exactly (\d+)", prompt)) else 5
    kinds_line = m.group(1) if (m := re.search(r"Kinds you may use: (.+)", prompt)) else ""
    kinds = [k.strip() for k in kinds_line.split(",") if k.strip()] or list(_REFERENCE_PLACEMENT)
    post = prompt.split("<post>", 1)[-1].split("</post>", 1)[0]
    paragraphs = [
        block.strip()
        for block in post.split("\n\n")
        if block.strip() and not block.lstrip().startswith(("#", "*", "{{", "```", "-", ">", "|")) and "](http" not in block
    ]
    anchors = iter(re.split(r"(?<=[.!?])\s", p, maxsplit=1)[0] for p in paragraphs)
    slots: list[dict[str, Any]] = []
    # A different (invented) demo voice for every quote and social post, as the real planner picks a different person.
    voices = {kind: itertools.cycle([who for _, who in pool]) for kind, pool in REFERENCE_WORDS.items()}
    for kind in itertools.islice(itertools.cycle(kinds), count * 2):
        if len(slots) >= count:
            break
        placement = _REFERENCE_PLACEMENT.get(kind, "inline")
        anchor = "" if placement == "go_deeper" else next(anchors, None)
        if anchor is None:
            continue
        speaker = next(voices[kind]) if kind in voices else ""
        slots.append(
            {
                "kind": kind,
                "placement": placement,
                "anchor": anchor,
                "purpose": f"A {kind} for the reader",
                "query": kind,
                "speaker": speaker,
            }
        )
    return {"slots": slots}


def _url_placement(prompt: str) -> dict[str, Any]:
    """A pasted link goes in the "Go deeper" list, or after the first plain sentence when the author says it is a source."""
    if "link is a source" in prompt:
        post = prompt.split("<post>", 1)[-1].split("</post>", 1)[0]
        paragraphs = [
            b.strip()
            for b in post.split("\n\n")
            if b.strip() and not b.lstrip().startswith(("#", "*", "{{", "```", "-", ">", "|")) and "](http" not in b
        ]
        if paragraphs:
            anchor = re.split(r"(?<=[.!?])\s", paragraphs[0], maxsplit=1)[0]
            return {"kind": "source", "placement": "inline", "anchor": anchor, "purpose": "Backs up the opening claim"}
    return {"kind": "resource", "placement": "go_deeper", "anchor": "", "purpose": "Something to read next"}


_SLOT_RE = re.compile(
    r'<slot id="(?P<id>[^"]+)" kind="(?P<kind>[^"]+)" placement="(?P<placement>[^"]+)">\nAnchor: (?P<anchor>.*?)\nPurpose:'
    r".*?Sources:\n- \[(?P<title>[^\]]*)\]\((?P<url>[^)]+)\)",
    re.DOTALL,
)


_SAID_RE = re.compile(r'\. (?P<who>[^"\n]+?) said "(?P<words>[^"]+)"')


def _reference_edits(prompt: str) -> dict[str, Any]:
    """Work each slot's first source into its anchor: a link, a blockquote, or a "Go deeper" line."""
    edits = []
    for m in _SLOT_RE.finditer(prompt):
        kind, placement, anchor, title, url = m["kind"], m["placement"], m["anchor"], m["title"], m["url"]
        said = _SAID_RE.search(m.group(0)) if kind in ("quote", "social_post") else None
        words, who = (said["words"], said["who"]) if said else ("", "")
        if placement == "go_deeper":
            find, replace = "", f"- [{title}]({url}) — worth a look if you want more."
        elif placement == "blockquote" and words:
            find, replace = anchor, f'{anchor}\n\n> "{words}" — [{who}]({url})'
        elif words:
            find, replace = anchor, f'{anchor} As [{who}]({url}) put it, "{words}"'
        else:
            find, replace = anchor, f"{anchor} [{title}]({url}) says the same."
        edits.append(
            {
                "slot": m["id"],
                "find": find,
                "replace": replace,
                "url": url,
                "title": title,
                "speaker": who,
                "quote": words,
                "book_link": kind == "book",
            }
        )
    return {"go_deeper_heading": "Go deeper", "edits": edits}


def png_bytes(width: int = 64, height: int = 48, color: str = "#ed6925") -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (width, height), color).save(buffer, format="PNG")
    return buffer.getvalue()


# -- Memes ---------------------------------------------------------------------------
# One canned build per format: demo mode cycles through them, tests render every one,
# and scripts/meme_gallery.py lays them out for a visual review.

DEMO_MEME_TEXTS: dict[str, dict[str, str]] = {
    "nope_yep": {"nope": "A pie chart with 14 slices", "yep": "A sorted bar chart nobody can argue with"},
    "pointing_twins": {"left": "Our pie chart", "right": "Our donut chart", "bottom": "Same crime, different pastry"},
    "distracted": {"left": "3D exploding pie", "center": "Me building the dashboard", "right": "A sorted bar chart"},
    "expanding_brain": {
        "level1": "Pie chart",
        "level2": "Bar chart",
        "level3": "Sorted bar chart with direct labels",
        "level4": "Just say the number out loud",
    },
    "this_is_fine": {"bubble": "This is fine.", "fire": "14-slice pie in the board deck", "character": "Me, presenting"},
    "two_buttons": {"left_button": "Make the chart readable", "right_button": "Keep the CEO's favorite pie", "character": "Data analyst"},
    "midwit_bell_curve": {
        "left_says": "Use a bar chart",
        "middle_says": "Well, with a donut, a sunburst and an angle-preserving palette, a pie can work if the slices are...",
        "right_says": "Use a bar chart",
    },
    "gru_plan": {
        "step1": "Make a pie chart",
        "step2": "Add every category",
        "step3": "Nobody can compare the slices",
        "step4": "Nobody can compare the slices",
    },
    "joke_pie_3d": {"title": "What pie charts are good for", "footnote": "Source: every dashboard review, ever"},
    "joke_pie": {"title": "Things the average analyst does with a pie chart", "footnote": "Source: vibes"},
    "joke_bar": {"title": "Where the dashboard hours go", "axis": "Hours per week", "footnote": "Source: my calendar"},
    "labeled_map": {"title": "THE DATA LAKE", "subtitle": "the confusing continent"},
    "spurious_correlation": {
        "title": "Pie charts in board decks vs. questionable decisions",
        "series_a": "Pie charts per deck",
        "series_b": "Decisions later reversed",
        "note": "r = 0.98. Correlation: strong. Causation: probably not. Probably.",
    },
    "venn": {"title": "Things that are round", "a": "Pizza", "b": "Pie charts", "c": "Good ideas", "center": "Pizza"},
    "comic_strip_3": {"p1": "Can you add a pie chart to the report?", "p2": "Apple or cherry?", "p3": "...Bar chart it is."},
    "comic_grid_4": {
        "p1": "We need one dashboard everyone trusts.",
        "p2": "One pie chart to rule them all?",
        "p3": "No.",
        "p4": "...Two pie charts?",
    },
    "chat_thread": {
        "channel": "data-viz",
        "m1_name": "Dana Exec",
        "m1": "Love the dashboard! Can we make the bar chart a pie?",
        "m2_name": "Sam Analyst",
        "m2": "It has 14 categories.",
        "m3_name": "Dana Exec",
        "m3": "Perfect, so it'll be colorful.",
        "m4_name": "Sam Analyst",
        "m4": "I'll start the 3D effects. Please tell my family I loved them.",
    },
    "terminal": {
        "title": "zsh - dashboards",
        "cmd1": "python make_chart.py --type pie",
        "out1": "Rendering 14 slices... done.\nWarning: humans cannot compare angles.",
        "cmd2": "python make_chart.py --type pie --force",
        "out2": "Rendering 14 slices... done. Warnings suppressed.",
        "cmd3": "git blame dashboard.png",
        "out3": "fatal: everyone was in that meeting",
    },
    "nutrition_label": {
        "product": "Per 1 Pie Chart",
        "serving": "Serving size: 1 slide (14 slices)",
        "calories": "0",
        "r1_name": "Angles nobody can compare",
        "r1_value": "92%",
        "r2_name": "Legend lookups",
        "r2_value": "140%",
        "r3_name": "Rainbow palette",
        "r3_value": "300%",
        "r4_name": "3D effects",
        "r4_value": "87%",
        "r5_name": "Board approval",
        "r5_value": "100%",
        "r6_name": "Actual insight",
        "r6_value": "2%",
        "footnote": "* Percent Daily Values are based on a 2,000-pixel dashboard. Your stakeholder's values may be higher.",
    },
    "alignment_chart": {
        "title": "Chart alignment chart",
        "lg": "Sorted bar chart, labeled axes",
        "ng": "Small multiples",
        "cg": "A table, honestly",
        "ln": "Line chart with 40 lines",
        "tn": "Default Excel column chart",
        "cn": "Dual-axis chart",
        "le": "Truncated y-axis",
        "ne": "Pie chart with 14 slices",
        "ce": "3D exploding pie in a board deck",
    },
    "right_right": {
        "p1": "We can use this dataset to answer everything.",
        "p2": "For the better, right?",
        "p3": "",
        "p4": "Right?",
    },
    "always_has_been": {"planet": "Pie charts", "question": "Wait, it's all pie charts?", "answer": "Always has been."},
    "change_my_mind": {"sign": "Sorted bar charts beat pies", "caption": "Change my mind."},
    "shocked_strip": {"p1": "We skipped the axis labels.", "p2": "Nobody knows what the chart says.", "p3": "?!"},
    "is_this_a": {"person": "Me, building the dashboard", "thing": "A pie chart", "question": "Is this a bar chart?"},
    "classic_caption": {"top": "When the stakeholder asks for a pie chart", "bottom": "with 14 slices"},
    # Formats only GPT paints (images/memes/formats.PAINT_ONLY).
    "blinking": {"top": "When the 3D pie chart has a 14th slice labeled 'Other'"},
    "clown_makeup": {
        "row1": "One pie chart won't hurt",
        "row2": "Add a few more slices",
        "row3": "Make it 3D for impact",
        "row4": "Present it to the board",
    },
    "they_dont_know": {"thought": "They don't know a sorted bar chart says it better"},
    "hide_the_pain": {"top": "The stakeholder loves the pie chart", "bottom": "Me, who built the bar chart"},
    "waiting_alone": {"top": "Me waiting for someone to read a 14-slice pie chart"},
    "surprised_face": {"setup": "Uses 14 slices in one pie chart", "consequence": "Nobody can tell which slice is biggest"},
    "yelling_at_cat": {"left": "Bars are easier to compare!", "right": "But the pie is round"},
    "clown_mask": {"p1": "Ignore the chart advice", "p2": "Pick a pie chart anyway", "p3": "Add a 3D tilt"},
    "dinosaur_comet": {"comet": "The CEO saw a demo", "line": "Oh no! The pie chart colors!", "dinosaurs": "The dashboard team"},
    "olympic_shooter": {"left": "12 charting tools and a design system", "right": "One sorted bar chart"},
    "same_picture": {
        "ask": "Corporate needs you to find the differences.",
        "left": "Pie chart",
        "right": "Donut chart",
        "answer": "They're the same picture.",
    },
    "boardroom_suggestion": {
        "ask": "How do we make the dashboard clearer?",
        "idea1": "More slices!",
        "idea2": "3D effects!",
        "idea3": "A sorted bar chart?",
    },
    "trade_offer": {
        "banner": "TRADE OFFER",
        "receive": "I receive: one readable chart",
        "give": "You receive: 14 slices and a legend",
        "who": "Your BI tool",
    },
    "iceberg": {
        "tip": "The pie chart",
        "under1": "Fourteen categories",
        "under2": "Three definitions of revenue",
        "under3": "A join nobody understands",
        "bottom": "final_v7_REAL.xlsx",
    },
    "one_digging": {
        "digger": "The analyst",
        "watcher1": "Pie sponsor",
        "watcher2": "Slice owner",
        "watcher3": "Legend lead",
        "watcher4": "VP of Donuts",
    },
    "dependency_tower": {"tower": "The company dashboard", "block": "A pie chart an intern made in 2019"},
    "square_wheels": {"offer": "Try a bar chart?", "refusal": "No thanks, too busy labeling slices", "cart": "Pie chart"},
    "tree_swing": {
        "p1": "What the VP asked for",
        "p2": "What the PM heard",
        "p3": "How design drew it",
        "p4": "What engineering built",
        "p5": "What the deck promised",
        "p6": "What they needed: one bar chart",
    },
    "bus_seats": {"left": "They want another pie chart", "right": "It only has two slices"},
    "boss_vs_leader": {"boss": "Wants a pie chart", "leader": "Sorts the bars", "load": "Q3 dashboard"},
    "epic_handshake": {"left": "Statisticians", "right": "Designers", "middle": "Hating 3D pie charts"},
    "exit_ramp": {"straight": "Sorted bar chart", "exit": "3D exploding pie", "car": "The board deck"},
    "unmasking": {"mask": "Donut chart", "line": "Let's see who this really is.", "reveal": "A pie chart with a hole"},
    "conspiracy_board": {"top": "Me explaining the 14-slice pie chart", "bottom": "to someone who asked for one number"},
    "bike_fall": {"p1": "Building a dashboard", "p2": "Uses 14 slices", "p3": "Why can't users read charts?"},
    "unfinished_horse": {"back": "The first chart", "middle": "The second chart", "front": "The pie on slide 40"},
    "pool_kid": {"mother": "The BI team", "favorite": "Pie charts", "ignored": "Bar charts", "forgotten": "Axis labels"},
    "goose_chase": {"claim": "The pie chart is clear.", "question": "Which slice is bigger?", "shout": "WHICH SLICE IS BIGGER?"},
    "side_eye_puppet": {"top": "When someone asks who approved the 3D pie chart"},
    "strong_dog_weak_dog": {
        "left_label": "Analysts in 1995",
        "left_line": "Drew bar charts by hand, sorted",
        "right_label": "Analysts today",
        "right_line": "The pie tool changed its default colors",
    },
    "confused_math": {"top": "When the pie chart's slices add up to 104%"},
    "one_does_not_simply": {"top": "One does not simply", "bottom": "compare fourteen slices"},
    "tuxedo_bear": {"plain": "Pie chart", "fancy": "Radial proportional storytelling"},
    "sipping_tea": {"top": "The pie chart needed a legend, a table and a footnote", "bottom": "But that's none of my business."},
    "disaster_girl": {"top": "Made the board deck's pie chart 3D", "bottom": ""},
    "draw_25": {"card": "Sort your bars or draw 25", "player": "The dashboard team"},
    "pointing_at_screen": {"top": "Data people when a sorted bar chart shows up in a movie"},
    # The later classics (added last, so the demo's format rotation keeps its order).
    "always_has_been_double": {
        "planet": "Sorted bars",
        "question": "Wait, it's all sorted bars?",
        "answer": "Always has been.",
        "topper": "It was a table first.",
    },
    "this_is_fine_2": {"fire": "A 14-slice pie chart", "bubble": "This is fine."},
    "panik_kalm_panik": {
        "row1": "The board wants a pie chart",
        "row2": "It only has two slices",
        "row3": "They want it in 3D",
    },
    "running_away_balloon": {"balloon": "A sorted bar chart", "chaser": "Me", "holder": "The 2019 slide template"},
}

DEMO_MEME_DATA: dict[str, list[dict[str, Any]]] = {
    "joke_pie": [
        {"label": "Compare the slices", "value": 3, "series": ""},
        {"label": "Read the labels", "value": 4, "series": ""},
        {"label": "Squint", "value": 93, "series": ""},
    ],
    "joke_bar": [
        {"label": "Building it", "value": 4, "series": ""},
        {"label": "Using it", "value": 1, "series": ""},
        {"label": "Meetings about it", "value": 31, "series": ""},
    ],
    "labeled_map": [
        {"label": label, "value": 0, "series": ""}
        for label in ("Raw", "Also raw", "Raw again", "Raw-ish", "Still raw", "Raw too", "Curated (lie)")
    ],
    "joke_pie_3d": [
        {"label": "Showing two slices", "value": 6, "series": ""},
        {"label": "Diagramming pizza", "value": 9, "series": ""},
        {"label": "Making bar charts look good", "value": 85, "series": ""},
    ],
    "spurious_correlation": [
        {"label": str(year), "value": value, "series": series}
        for series, values in (("a", (2.1, 2.6, 3.0, 3.9, 4.4, 5.1, 5.8, 6.6)), ("b", (11, 13, 14, 19, 21, 24, 28, 31)))
        for year, value in zip(range(2018, 2026), values, strict=True)
    ],
}


def _meme_cycle(formats: Iterable[str], *, painted: bool) -> itertools.cycle[str]:
    """The canned formats a demo meme can really show: painted ones only when the (fake) painter is on."""
    from inferno_ghostwriter.images.memes.formats import BY_ID

    return itertools.cycle([f for f in formats if BY_ID[f].paint_only == painted])


@lru_cache(maxsize=1)
def _meme_cycles() -> dict[tuple[bool, bool], itertools.cycle[str]]:
    """(showcase, painted) -> the rotation of formats, one per process so each demo post shows a different one."""
    return {
        (is_showcase, painted): _meme_cycle(showcase.MEME_FORMATS if is_showcase else DEMO_MEME_TEXTS, painted=painted)
        for is_showcase in (True, False)
        for painted in (True, False)
    }


DEMO_COMIC_STAGING = [
    "Wide shot: the analyst points at a screen, beaming; a teammate looks on, hopeful.",
    "Close-up: the teammate, chin in hand, thinking hard.",
    "Wide shot: the analyst, deadpan; the teammate throws both arms up.",
    "Close-up: the teammate, smug.",
]


def meme_ideas_payload(prompt: str, is_showcase: bool = False) -> dict[str, Any]:
    """Five concepts; demo mode cycles the chosen format so each post shows a different one."""
    only = re.search(r"Only use the format `([a-z0-9_]+)`", prompt)
    texts_by_format = {**DEMO_MEME_TEXTS, **showcase.MEME_TEXTS} if is_showcase else DEMO_MEME_TEXTS
    painted = "will be painted whole" in prompt
    first = only.group(1) if only else next(_meme_cycles()[is_showcase, painted])
    count_match = re.search(r"Pitch (\d+) distinct concepts", prompt)
    count = int(count_match.group(1)) if count_match else 6
    pool = (
        ("nope_yep", "terminal", "comic_strip_3", "venn", "two_buttons", "distracted")
        if painted
        else ("terminal", "venn", "chat_thread", "joke_bar", "nutrition_label")
    )
    others = [f for f in pool if f != first]
    formats = [first] * count if only else [first, *(others * 2)[: count - 1]]
    concepts = [
        {
            "format": fmt,
            "premise": f"{'Friday deploys' if is_showcase else 'Pie charts'}, roasted as {fmt.replace('_', ' ')} #{i + 1}.",
            "callback": "The post's running joke about shipping on a Friday."
            if is_showcase
            else "The post's claim that people compare lengths better than angles.",
            "texts": [{"slot": slot, "text": text, "speaker": ""} for slot, text in texts_by_format.get(fmt, {}).items()],
            "data": DEMO_MEME_DATA.get(fmt, []),
            "caption": "Friday logic" if is_showcase else "Pie logic",
            "anchor": "",
            "staging": DEMO_COMIC_STAGING[: 4 if fmt == "comic_grid_4" else 3] if fmt.startswith("comic_") else [],
            "remix": "A tiny bar chart is stitched on the jacket." if fmt in ("nope_yep", "distracted", "two_buttons") else "",
            "scores": {"relevance": 5, "recognizability": 4, "surprise": 4, "clarity": 5, "voice_fit": 4, "standalone": 4 - i % 2},
        }
        for i, fmt in enumerate(formats)
    ]
    return {
        "angles": ["Pie charts and angles", "The 14-slice board deck"],
        "concepts": concepts,
        "chosen": 0,
        "why": "It pays off the post's main argument in one glance.",
    }


def _candidate_count(prompt: str) -> int:
    block = re.search(r"<candidates>\s*(.*?)\s*</candidates>", prompt, flags=re.DOTALL)
    return len(re.findall(r"^\d+\. ", block.group(1), flags=re.MULTILINE)) if block else 1


def pitch_ranking_payload(prompt: str) -> dict[str, Any]:
    """The pitch judge: every pitch scores the same, so the room's own order decides. The real judges see pitches
    shuffled (``judge.shown_order``); a fake that liked whatever it read first would be a position-biased judge."""
    return {
        "scores": [
            {
                "candidate": i,
                "story_fit": 8,
                "clarity": 8,
                "surprise": 7,
                "veto": False,
                "note": "Clear at a glance; the risk is that it is familiar.",
            }
            for i in range(max(1, _candidate_count(prompt)))
        ],
        "punch_up": [],
        "punch_for": -1,
    }


def sheet_verdict_payload(prompt: str) -> dict[str, Any]:
    """The picture judge: every candidate scores the same (ties fall back to the room's order, so its first candidate
    wins whatever order the sheet was shown in), every one reads as its idea, and none needs a fix."""
    return {
        "scores": [
            {
                "candidate": i,
                "reads_as": "A clear, friendly picture of the post's point.",
                "score": 8,
                "fidelity": 0,
                # Asked only when the sheet has a claim; the same for every candidate, so the order stays by score.
                "concept_fit": 8 if "`concept_fit` 1-10" in prompt else 0,
                "teaches": 8 if "`teaches` 1-10" in prompt else 0,
                "fix": "",
            }
            for i in range(max(1, _candidate_count(prompt)))
        ],
        "why": "The clearest picture at a glance.",
    }


# Example chart types a demo roundup walks through when the brief does not list them.
ROUNDUP_FORMS = (
    "Ranked bar chart",
    "Lollipop chart",
    "Dumbbell chart",
    "Slope chart",
    "Stacked 100% bar chart",
    "Diverging bar chart",
    "Waterfall chart",
    "Small multiples",
    "Heatmap",
    "Bullet chart",
    "Waffle chart",
    "Line chart with annotations",
)


def _roundup_plan(prompt: str) -> dict[str, Any] | None:
    """A demo plan for a visual roundup ("Top 10 data visualizations"): one section and one exact-form slot per example."""
    found = re.search(r"This post walks through about (\d+) example (\w+)(?: \(the brief lists: ([^)]*)\))?", prompt)
    if not found:
        return None
    count = int(found.group(1))
    names = [n.strip() for n in (found.group(3) or "").split(";") if n.strip()] or list(ROUNDUP_FORMS)
    names = (names * (count // len(names) + 1))[:count]
    kind = "diagram" if found.group(2) == "diagrams" else "chart"
    return {
        "title_options": [
            f"{count} {found.group(2).title()} Worth Knowing",
            "The Roundup",
            "Pick the Right One",
            "A Field Guide",
            "Know Your Charts",
        ],
        "chosen_title": f"{count} {found.group(2).title()} Worth Knowing",
        "subtitle": "One example of each, and when it earns its place.",
        "hook": "Admit to defaulting to the same chart every time.",
        "sections": [
            {"heading": name, "key_points": [f"when a {name.lower()} earns its place"], "approx_words": 150, "include_code": False}
            for name in names
        ],
        "closing": "Pick by the question, not by habit.",
        "joke": "A pie chart of charts people actually need.",
        "callbacks": [
            {
                "kind": "key_concept",
                "idea": "The question picks the chart.",
                "introduce_in": -1,
                "revisit_in": [0],
                "payoff": "The closing advice is this idea, applied.",
            }
        ],
        "visual_examples": names,
        "image_slots": [
            {"slot_id": "hero", "kind": "hero", "section_index": -1, "purpose": "Thumbnail", "brief": "A wall of charts"},
            *[
                {
                    "slot_id": f"img{i + 2}",
                    "kind": kind,
                    "section_index": i,
                    "purpose": f"Show a {name.lower()}",
                    "brief": f"An example {name.lower()} on data that suits the post",
                    "form": name,
                }
                for i, name in enumerate(names)
            ],
            {"slot_id": "meme", "kind": "meme", "section_index": count - 1, "purpose": "Closing laugh", "brief": "Chart meme"},
        ],
        "tags": ["Data Visualization", "Charts"],
    }


_BRIEF_RELATIONS = {"diagram": "sequence", "chart": "quantity"}


def image_briefs_payload(prompt: str) -> dict[str, Any]:
    """What each in-body image must deliver: one entry per listed slot, a sequence for a diagram, quantities for a
    chart, parts of a whole otherwise. The anchor is left empty (the fake does not quote the post)."""
    return {
        "briefs": [
            {
                "slot_id": slot,
                "claim": "The steps only work in this order, and the middle one carries the most weight.",
                "parts": ["Frame it", "Build it", "Check it", "Ship it"],
                "relation": _BRIEF_RELATIONS.get(kind, "composition"),
                "anchor": "",
                "form": form,
            }
            for slot, kind, form in re.findall(
                r"^### `([^`]+)` \(([a-z_]+)\)\n(?:Planned purpose: .*\n)?(?:Planned brief: .*\n)?(?:Planned form: (.*)\n)?",
                prompt,
                flags=re.MULTILINE,
            )
        ]
    }


def body_ideas_payload(prompt: str) -> dict[str, Any]:
    """In-body image ideas: as many as asked, in the first kind the slot allows."""
    count = re.search(r"Pitch exactly (\d+) distinct ideas", prompt)
    kind = re.search(r"The kinds you may draw it as: `([a-z]+)`", prompt)
    return {
        "concepts": [
            {
                "kind": kind.group(1) if kind else "diagram",
                "hook": f"Idea {i + 1}: the point at a glance.",
                "concept": (
                    "A four-step loop with labelled boxes and arrows.",
                    "Nested rings, the focus in the middle.",
                    "A before/after split.",
                    "A 2x2 matrix.",
                )[i % 4],
                "reader_takeaway": "At a glance a reader sees the steps and understands the order.",
                "anchor": "",
                # The first diagram idea uses a code template, the rest are drawn freehand.
                "template": "pipeline" if i == 0 and (kind.group(1) if kind else "diagram") == "diagram" else "",
            }
            for i in range(int(count.group(1)) if count else 4)
        ]
    }


def slide_design_payload(prompt: str) -> dict[str, Any]:
    """A slide: an edit or repair returns the slide it was shown; a new one is a hand-made sample for the kind, moved
    onto the canvas the author chose."""
    from inferno_ghostwriter.images.slides.samples import sample

    current = re.search(r"<current>\s*(\{.*?\})\s*</current>", prompt, flags=re.DOTALL)
    if current:
        return {"slide": json.loads(current.group(1)), "caption": "The idea at a glance"}
    kind = re.search(r"Design the \*\*([a-z_]+)\*\* image", prompt)
    canvas = re.search(r"Canvas: `([0-9a-z:]+)` \(", prompt)
    name = {"icon": "icons", "chart": "number"}.get(kind.group(1) if kind else "", "flow")
    slide = sample(name, canvas.group(1) if canvas else "")
    return {"slide": slide.model_dump(), "caption": "The idea at a glance"}


def slide_fill_payload(prompt: str) -> dict[str, Any]:
    """A slide from a named layout: the sample fill of the layout the prompt names ("Fill the `roadmap` layout"),
    else the key-points sample."""
    from inferno_ghostwriter.images.slides.samples import LAYOUT_SAMPLES

    named = re.search(r"Fill the `([a-z_]+)` layout", prompt)
    layout = named.group(1) if named and named.group(1) in LAYOUT_SAMPLES else "key_points"
    return {"fill": LAYOUT_SAMPLES[layout], "caption": "The idea at a glance"}


def meme_build_payload(format_id: str, is_showcase: bool = False) -> dict[str, Any]:
    from inferno_ghostwriter.images.memes.formats import BY_ID

    fmt = BY_ID.get(format_id) or BY_ID["terminal"]
    words = ({**DEMO_MEME_TEXTS, **showcase.MEME_TEXTS} if is_showcase else DEMO_MEME_TEXTS).get(fmt.id, {})
    texts = [{"slot": s.name, "text": words.get(s.name, ""), "speaker": ""} for s in fmt.slots]
    return {
        "texts": texts,
        "data": DEMO_MEME_DATA.get(fmt.id, []),
        "alt": f"A {fmt.name} meme about {'shipping models on a Friday' if is_showcase else 'pie charts'}. Text: "
        + " / ".join(t["text"] for t in texts if t["text"]),
        "caption": "Friday logic" if is_showcase else "Pie logic",
    }


# -- Opening images ------------------------------------------------------------------
# One canned build per template: tests render every one, demo mode draws the chosen one, and
# scripts/opening_gallery.py lays them out for a visual review. Every number is in DEMO_OPENING_RESEARCH,
# so the fact check passes the way it would with real research.

DEMO_SOURCE_URL = "https://example.com/chart-reading-study"
DEMO_OPENING_RESEARCH = (
    "A 2024 chart-reading study ([Example chart study](https://example.com/chart-reading-study)) asked 1,200 analysts to "
    "compare values. Accuracy was 62% with pie charts and 91% with sorted bar charts; donuts scored 58%, stacked bars 74% "
    "and tables 88%. Median time to answer fell from 14 seconds to 6 seconds. Pie chart use in dashboards fell from 38% in "
    "2019 to 31% in 2021, 24% in 2023 and 17% in 2025, while sorted bar charts rose from 41% to 63% and tables from 22% to "
    "25%. Readers who saw 3 slices or fewer scored 84%; with 8 or more slices, 41%. On a 10-point reader rating, pie charts "
    "scored 4 for clarity, 3 for precision, 9 for familiarity and 6 for looks; sorted bars scored 9, 8, 8 and 6."
)
_SOURCE = [{"title": "Example chart study, 2024", "url": DEMO_SOURCE_URL}]


def _items(*rows: tuple[str, str]) -> list[dict[str, str]]:
    return [{"label": label, "detail": detail} for label, detail in rows]


def _rows(*rows: tuple[str, float, str]) -> list[dict[str, Any]]:
    return [{"label": label, "value": value, "series": series} for label, value, series in rows]


DEMO_OPENING_BUILDS: dict[str, dict[str, Any]] = {
    "cheat_grid": {
        "headline": "Pick the right chart in 10 seconds",
        "subhead": "Six rules that retire the pie chart for good",
        "items": _items(
            ("Compare values", "Sorted bars, largest first"),
            ("Show a trend", "One line per series, labelled at the end"),
            ("Parts of a whole", "Stacked bar, three parts at most"),
            ("Before and after", "Dumbbell: two dots and a bar"),
            ("Many categories", "Small multiples, shared axis"),
            ("Exact numbers", "A table. Honestly."),
        ),
    },
    "versus": {
        "headline": "Stop slicing. Start sorting.",
        "subhead": "The same data, two ways to show it",
        "left_label": "Pie chart",
        "right_label": "Sorted bar chart",
        "items": _items(
            ("Compare angles by eye", "Compare lengths on one baseline"),
            ("Legend lookups for every slice", "Labels sit right on the bars"),
            ("Breaks past five categories", "Handles twenty without trouble"),
        ),
    },
    "big_number": {
        "headline": "Your readers are guessing",
        "subhead": "of analysts compared two pie slices correctly",
        "number": "62%",
        "items": _items(("With sorted bars: 91%", "")),
        "data": _rows(("Pie chart accuracy", 62, ""), ("Sorted bar accuracy", 91, "")),
        "sources": _SOURCE,
    },
    "flow": {
        "headline": "From pie to bar in four moves",
        "subhead": "",
        "items": _items(
            ("List the slices", "Every category and its value"),
            ("Sort them", "Largest first, always"),
            ("Draw bars", "One baseline, no 3D"),
            ("Label directly", "Values on the bars, no legend"),
        ),
    },
    "matrix_2x2": {
        "headline": "Where your chart belongs",
        "subhead": "Accuracy against effort for the usual suspects",
        "left_label": "Effort to read",
        "right_label": "Accuracy",
        "items": _items(
            ("Tables", "Precise but slow to scan"),
            ("Sorted bars", "Fast and accurate"),
            ("3D pies", "Slow and wrong"),
            ("Pie charts", "Fast to make, easy to misread"),
        ),
    },
    "stack": {
        "headline": "Anatomy of a readable chart",
        "subhead": "",
        "items": _items(
            ("Message", "A title that states the finding"),
            ("Encoding", "Length on a shared baseline beats angle"),
            ("Labels", "Direct labels instead of a legend"),
            ("Data", "Sorted, deduplicated, honest"),
        ),
    },
    "cycle": {
        "headline": "The dashboard review loop",
        "subhead": "",
        "items": _items(
            ("Ask", "What decision does it serve?"),
            ("Draw", "Pick the plainest chart"),
            ("Test", "Can a stranger read it?"),
            ("Trim", "Cut what nobody used"),
        ),
    },
    "funnel": {
        "headline": "Where chart readers drop off",
        "subhead": "",
        "items": _items(
            ("Glance", "Every reader looks at the chart"),
            ("Decode", "Fewer work out the encoding"),
            ("Compare", "Fewer still compare values"),
            ("Act", "Only a clear chart gets a decision"),
        ),
    },
    "timeline": {
        "headline": "The slow decline of the pie chart",
        "subhead": "",
        "items": _items(
            ("1801", "Playfair draws the first pie"),
            ("1984", "Spreadsheets make pies one click away"),
            ("2010s", "Dashboards fill with 3D slices"),
            ("Today", "Sorted bars win the argument"),
        ),
    },
    "line_annotated": {
        "headline": "Pie charts are quietly disappearing",
        "subhead": "Share of dashboards with at least one pie chart",
        "unit": "%",
        "annotation": "Down by more than half in six years",
        "data": _rows(("2019", 38, ""), ("2021", 31, ""), ("2023", 24, ""), ("2025", 17, "")),
        "sources": _SOURCE,
    },
    "slope": {
        "headline": "Dashboards are trading pies for bars",
        "subhead": "Share of dashboards using each chart, 2019 and 2025",
        "unit": "%",
        "data": _rows(
            ("Pie charts", 38, "2019"),
            ("Pie charts", 17, "2025"),
            ("Sorted bars", 41, "2019"),
            ("Sorted bars", 63, "2025"),
            ("Tables", 22, "2019"),
            ("Tables", 25, "2025"),
        ),
        "sources": _SOURCE,
    },
    "dumbbell": {
        "headline": "Same data, very different accuracy",
        "subhead": "Share of readers who compared values correctly",
        "unit": "%",
        "data": _rows(
            ("All readers", 62, "Pie chart"),
            ("All readers", 91, "Sorted bars"),
            ("8+ slices", 41, "Pie chart"),
            ("8+ slices", 88, "Sorted bars"),
        ),
        "sources": _SOURCE,
    },
    "waterfall": {
        "headline": "Where the pie chart lost its readers",
        "subhead": "Accuracy, from sorted bars down to the pie",
        "unit": "%",
        "data": _rows(
            ("Sorted bars", 91, "total"),
            ("Tables", -3, ""),
            ("Stacked bars", -14, ""),
            ("Pie charts", -12, ""),
            ("Pie result", 62, "total"),
        ),
        "sources": _SOURCE,
    },
    "tornado": {
        "headline": "Slice count makes or breaks a pie",
        "subhead": "Accuracy with few slices and with many",
        "unit": "%",
        "data": _rows(
            ("Pie charts", 84, "3 slices or fewer"),
            ("Pie charts", 41, "8 slices or more"),
            ("Donuts", 58, "3 slices or fewer"),
            ("Donuts", 41, "8 slices or more"),
        ),
        "sources": _SOURCE,
    },
    "ranked_bar": {
        "headline": "Pie charts finish second to last",
        "subhead": "Share of readers who compared values correctly",
        "unit": "%",
        "data": _rows(("Sorted bars", 91, ""), ("Tables", 88, ""), ("Stacked bars", 74, ""), ("Pie charts", 62, ""), ("Donuts", 58, "")),
        "sources": _SOURCE,
    },
    "heatmap": {
        "headline": "Accuracy falls as slices pile up",
        "subhead": "Share of correct comparisons",
        "unit": "%",
        "data": _rows(
            ("3 or fewer", 84, "Pie charts"),
            ("8 or more", 41, "Pie charts"),
            ("3 or fewer", 91, "Sorted bars"),
            ("8 or more", 88, "Sorted bars"),
        ),
        "sources": _SOURCE,
    },
    "spider": {
        "headline": "Familiar is not the same as clear",
        "subhead": "Reader ratings out of 10",
        "data": _rows(
            *((axis, value, "Pie charts") for axis, value in (("Clarity", 4), ("Precision", 3), ("Familiarity", 9), ("Looks", 6))),
            *((axis, value, "Sorted bars") for axis, value in (("Clarity", 9), ("Precision", 8), ("Familiarity", 8), ("Looks", 6))),
        ),
        "sources": _SOURCE,
    },
}


_DEMO_OPENING_CONCEPTS: dict[str, dict[str, str]] = {
    "editorial": {
        "hook": "Everyone has squinted at a pie chart; here is why.",
        "concept": "A baker's scale weighing pie slices against neat bar-shaped loaves; the scale tips toward the bars.",
    },
    "data_art": {
        "hook": "Messy slices sorting themselves into clean bars is oddly satisfying.",
        "concept": "A wheel of coloured slices breaks apart and its slivers settle into a skyline of sorted, glowing bars.",
        "engine": "bar_city",
    },
    "meme": {"hook": "Every analyst has been asked for this chart.", "concept": "A stakeholder asking for a 14-slice pie chart."},
    "cheat_sheet": {"hook": "Save this before your next dashboard review.", "concept": "Six rules for picking the right chart."},
    "data_chart": {"hook": "The numbers settle the argument.", "concept": "Pie chart use in dashboards falling year after year."},
    "big_number": {"hook": "One number every chart maker should know.", "concept": "How often readers compare pie slices correctly."},
    "versus": {"hook": "The same data, two very different reads.", "concept": "Pie chart against sorted bar chart, point by point."},
    "framework": {"hook": "The four moves from pie to bar.", "concept": "A four-step flow from a pie chart to a sorted bar chart."},
    "receipt": {"hook": "The one line of code that fixes it.", "concept": "A code editor changing kind='pie' to kind='barh' after a sort."},
}


def opening_ideas_payload(
    prompt: str,
    words_by_style: dict[str, dict[str, str]] = _DEMO_OPENING_CONCEPTS,
    content: str = "Sorted bars; direct labels; no 3D",
    data_claim: str = "Pie chart accuracy against sorted bars, from a chart-reading study",
) -> dict[str, Any]:
    """Concepts in the styles the prompt allows: the post's best-fit style first, then the open styles."""
    from inferno_ghostwriter.images.opening.styles import BY_ID

    count = int(m.group(1)) if (m := re.search(r"Pitch exactly (\d+)", prompt)) else 6
    section = prompt.split("<styles>", 1)[-1].split("</styles>", 1)[0]
    allowed = re.findall(r"^- `([a-z_]+)`", section, flags=re.MULTILINE)
    fits = re.findall(r"`([a-z_]+)`", m.group(1)) if (m := re.search(r"best fits for this post first: (.+)", prompt)) else []
    if len(allowed) == 1:
        styles = allowed * count
    else:
        lead = [s for s in fits if s in allowed and s not in ("editorial", "data_art")][:1]
        styles = [*lead, "editorial", "editorial", "data_art"]
        styles += [s for s in allowed if s not in styles]
        styles = (styles * count)[:count]
    concepts = []
    for i, style in enumerate(styles):
        words = words_by_style.get(style, words_by_style["editorial"])
        templates = BY_ID[style].templates if style in BY_ID else []
        concepts.append(
            {
                "style": style,
                "template": templates[i % len(templates)] if templates else "",
                "hook": words["hook"],
                "concept": f"{words['concept']} (idea {i + 1})",
                "content": content,
                "data_claim": data_claim if BY_ID.get(style) and BY_ID[style].needs_data else "",
                "engine": words.get("engine", "") if style == "data_art" else "",
            }
        )
    return {"concepts": concepts}


def opening_build_payload(
    template_id: str, builds: dict[str, dict[str, Any]] = DEMO_OPENING_BUILDS, caption: str = "Pie charts, measured."
) -> dict[str, Any]:
    build = builds.get(template_id) or builds.get("cheat_grid") or DEMO_OPENING_BUILDS["cheat_grid"]
    return {
        "subhead": "",
        "items": [],
        "data": [],
        "number": "",
        "unit": "",
        "left_label": "",
        "right_label": "",
        "annotation": "",
        "sources": [],
        "alt": f"Opening image: {build['headline']}.",
        "caption": caption,
        **build,
    }
