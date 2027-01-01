"""The meme format catalog: every meme Inferno Ghostwriter can make, its text slots and who makes it.

Two makers, one line between them: **a meme with people or creatures in it is painted by GPT** (``PAINT_ONLY``: the
famous formats, the office and LinkedIn favorites, comics and the caption meme, painted whole, words included), and
**code draws only what it draws well**
(``FORMATS``: joke charts and fake artifacts, where the type and the numbers are the joke). Code never draws a
character. The painted formats are offered only when the meme will be painted, and are recreated from the scene bible
(``scenes.py``: the original's setting, camera, wardrobe, poses and faces, why the joke works and how far a remix may
go) as a stylized cartoon homage (``images/likeness.py``), never a photoreal likeness.

The prompt's format menu is rendered from this catalog, so the prompt and the composer never drift.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, replace

from inferno_ghostwriter.images.memes import scenes

Box = tuple[int, int, int, int]  # x, y, width, height in canvas pixels

FAMILIES = {
    "classic": "Famous meme formats",
    "work": "Office and LinkedIn favorites",
    "chart": "Chart jokes drawn with real chart machinery",
    "comic": "Short comic strips",
    "artifact": "Fake artifacts: chat, terminal, labels, charts of types",
    "caption": "Classic top/bottom caption meme",
}

# The families code draws; everything else has someone in it and is painted.
CODE_FAMILIES = ("chart", "artifact")
# The families that recreate one famous picture each (their scene is in ``scenes.py``).
FAMOUS_FAMILIES = ("classic", "work")


@dataclass(frozen=True)
class TextSlot:
    name: str
    box: Box
    max_chars: int
    style: str
    hint: str
    align: str = "center"
    valign: str = "center"
    optional: bool = False
    bubble: bool = False
    fill: str | None = None


@dataclass(frozen=True)
class MemeFormat:
    id: str
    name: str
    family: str
    when_to_use: str
    recognizable: str
    size: tuple[int, int]
    slots: tuple[TextSlot, ...]
    data: str = ""
    background: str = "#ffffff"
    # Slots in one group share a font size, so parallel text (rows, cells, panels) looks even.
    groups: tuple[tuple[str, ...], ...] = ()
    # What must read for the format to be recognized (the review and the tests check these beats).
    signature: tuple[str, ...] = ()
    # The kinds of joke it serves, so the room pitches the classic that fits.
    fit_tags: tuple[str, ...] = ()
    # Painted whole by GPT; code never draws it.
    paint_only: bool = False

    def slot(self, name: str) -> TextSlot | None:
        return next((s for s in self.slots if s.name == name), None)


def _panels(width: int, height: int, cols: int, rows: int, gutter: int) -> list[Box]:
    w = (width - gutter * (cols + 1)) // cols
    h = (height - gutter * (rows + 1)) // rows
    return [(gutter + c * (w + gutter), gutter + r * (h + gutter), w, h) for r in range(rows) for c in range(cols)]


def _comic(fid: str, name: str, width: int, height: int, cols: int, rows: int, max_chars: int) -> MemeFormat:
    panels = _panels(width, height, cols, rows, 18)
    n = len(panels)
    return MemeFormat(
        id=fid,
        name=name,
        family="comic",
        when_to_use=(
            f"A {n}-beat gag: setup with real jargon from the post, a literal-minded or punny misreading, then a deadpan punchline "
            "(e.g. 'single source of truth' -> 'single source of FOODS?' -> 'it's a bachelor, it will always be single')."
        ),
        recognizable=f"{n} bordered panels read left to right, one speech bubble each, the same characters in every panel.",
        size=(width, height),
        background="#1b0c41",
        groups=(tuple(f"p{i + 1}" for i in range(n)),),
        slots=tuple(
            TextSlot(
                f"p{i + 1}",
                (x + 16, y + 14, w - 32, int(h * 0.36)),
                max_chars,
                "bubble",
                "The line spoken in this panel." + (" The punchline." if i == n - 1 else ""),
                bubble=True,
            )
            for i, (x, y, w, h) in enumerate(panels)
        ),
    )


def _retold(
    base: MemeFormat,
    name: str,
    when: str,
    recognizable: str,
    hints: tuple[str, ...],
    optional: tuple[str, ...] = (),
) -> MemeFormat:
    """A comic layout re-cast as a famous multi-panel format: same frames and bubbles, its own roles and staging."""
    return replace(
        base,
        name=name,
        family="classic",
        when_to_use=when,
        recognizable=recognizable,
        slots=tuple(replace(sl, hint=hints[i], optional=sl.name in optional) for i, sl in enumerate(base.slots)),
    )


def _grid4(fid: str, name: str, family: str, when: str, recognizable: str, hints: tuple[str, ...]) -> MemeFormat:
    """Gru's-plan style 2x2 grid: art on the left of each panel, a whiteboard the code draws on the right."""
    panels = _panels(1200, 900, 2, 2, 12)
    return MemeFormat(
        id=fid,
        name=name,
        family=family,
        when_to_use=when,
        recognizable=recognizable,
        size=(1200, 900),
        background="#1b0c41",
        groups=(("step1", "step2", "step3", "step4"),),
        slots=tuple(TextSlot(f"step{i + 1}", (x + 318, y + 62, 232, 286), 55, "dark", hints[i]) for i, (x, y, _w, _h) in enumerate(panels)),
    )


_CATALOG: tuple[MemeFormat, ...] = (
    MemeFormat(
        id="nope_yep",
        name="Nope / Yep (the Drake format)",
        family="classic",
        when_to_use="Rejecting the obvious or popular option and smugly preferring the clever, lazy or ironic one.",
        recognizable=(
            "Two rows. Left column: the character in an orange puffer jacket on a yellow background, recoiling with a hand up (top), "
            "then smiling and pointing (bottom). Right column: plain white with black text."
        ),
        size=(1080, 1080),
        groups=(("nope", "yep"),),
        slots=(
            TextSlot("nope", (560, 20, 500, 500), 70, "dark", "The thing being rejected."),
            TextSlot("yep", (560, 560, 500, 500), 70, "dark", "The thing being embraced (the punchline)."),
        ),
    ),
    MemeFormat(
        id="pointing_twins",
        name="Pointing twins (two identical figures accusing each other)",
        family="classic",
        when_to_use="Two things that claim to be different are actually the same (dev vs prod, two dashboards, two 'sources of truth').",
        recognizable="Two identical characters in identical outfits pointing at each other in a dim basement, mirrored poses.",
        size=(1200, 800),
        groups=(("left", "right"),),
        slots=(
            TextSlot("left", (40, 40, 520, 170), 40, "outline", "Label for the left twin."),
            TextSlot("right", (640, 40, 520, 170), 40, "outline", "Label for the right twin."),
            TextSlot("bottom", (100, 650, 1000, 130), 60, "outline", "Optional caption across the bottom.", optional=True),
        ),
    ),
    MemeFormat(
        id="distracted",
        name="Distracted boyfriend (the distracted boyfriend format)",
        family="classic",
        when_to_use="Someone committed to the sensible thing gets distracted by the shiny new thing.",
        recognizable=(
            "Street scene: the middle character walks with a partner (right) but turns to stare at a passer-by (left); "
            "the partner glares in disbelief. Labels sit on each figure."
        ),
        size=(1200, 800),
        groups=(("left", "center", "right"),),
        slots=(
            TextSlot("left", (40, 500, 380, 170), 32, "outline", "The shiny new thing (the passer-by)."),
            TextSlot("center", (420, 560, 360, 170), 32, "outline", "The distracted one (you, the team, the industry)."),
            TextSlot("right", (800, 500, 360, 170), 32, "outline", "The sensible thing they should stay committed to."),
        ),
    ),
    MemeFormat(
        id="expanding_brain",
        name="Expanding brain",
        family="classic",
        when_to_use="Four levels of rising 'sophistication' where the last level is absurd or circles back to something silly.",
        recognizable="Four rows: text on the left, a brain on the right that glows brighter each row until it is cosmic.",
        size=(1080, 1320),
        groups=(("level1", "level2", "level3", "level4"),),
        slots=tuple(
            TextSlot(f"level{i + 1}", (24, i * 330 + 20, 500, 290), 60, "dark", hint)
            for i, hint in enumerate(
                (
                    "The basic approach.",
                    "A smarter approach.",
                    "An over-engineered approach.",
                    "The galaxy-brain punchline (absurd, or ironically simple).",
                )
            )
        ),
    ),
    MemeFormat(
        id="this_is_fine",
        name="This is fine",
        family="classic",
        when_to_use="Calmly ignoring a disaster that is obviously happening (tech debt, broken pipelines, drifting models).",
        recognizable="The character sits at a small table with a coffee mug in a room full of flames, smiling: 'This is fine.'",
        size=(1200, 760),
        slots=(
            TextSlot("bubble", (40, 40, 520, 200), 40, "bubble", "What the character says (classic: 'This is fine.').", bubble=True),
            TextSlot("fire", (40, 560, 520, 160), 36, "outline", "Label on the flames: what is burning."),
            TextSlot(
                "character", (700, 600, 460, 130), 30, "outline", "Optional label on the character: who is ignoring it.", optional=True
            ),
        ),
    ),
    MemeFormat(
        id="two_buttons",
        name="Two buttons",
        family="classic",
        when_to_use="An impossible choice between two options that are both tempting (or both bad).",
        recognizable="Top: a hand hovering between two big red buttons. Bottom: the character sweating, wiping its brow.",
        size=(1080, 1300),
        groups=(("left_button", "right_button"),),
        slots=(
            TextSlot("left_button", (130, 225, 340, 160), 32, "light", "Option on the left button."),
            TextSlot("right_button", (610, 195, 340, 160), 32, "light", "Option on the right button."),
            TextSlot("character", (40, 1160, 1000, 120), 36, "outline", "Label for the sweating character.", optional=True),
        ),
    ),
    MemeFormat(
        id="midwit_bell_curve",
        name="Midwit bell curve",
        family="classic",
        when_to_use="The beginner and the true expert both say the same simple thing; the middle of the curve overthinks it.",
        recognizable=(
            "A bell curve of 'expertise' with three characters: simple left tail, anxious overthinker at the peak, serene right tail."
        ),
        size=(1400, 900),
        data="The bell curve, axis and percentages are drawn automatically.",
        groups=(("left_says", "right_says"),),
        slots=(
            TextSlot("left_says", (40, 140, 360, 230), 40, "bubble", "The beginner's simple take.", bubble=True),
            TextSlot("middle_says", (440, 18, 520, 230), 110, "bubble", "The middle's anxious, over-engineered paragraph.", bubble=True),
            TextSlot(
                "right_says", (1000, 140, 360, 230), 40, "bubble", "The expert's take: the same simple thing as the left.", bubble=True
            ),
        ),
    ),
    _grid4(
        "gru_plan",
        "The four-step plan (Gru's plan format)",
        "classic",
        "A confident plan whose third step hides the fatal flaw, discovered in step four.",
        "A 2x2 grid: the presenter points at a flipchart with steps 1-3; "
        "in panel 4 the board repeats step 3 and the presenter does a double-take.",
        (
            "Step one: sensible.",
            "Step two: sensible.",
            "Step three: the hidden flaw.",
            "Step four: repeat step three word for word.",
        ),
    ),
    MemeFormat(
        id="joke_pie_3d",
        name="Terrible 3D exploded pie chart",
        family="chart",
        when_to_use="A deadpan breakdown where the biggest slice is the punchline (e.g. zombie apocalypse: 80% 'yummy food').",
        recognizable="A shiny, tilted, exploded 3D pie with a legend, the kind of chart every data person loves to hate.",
        size=(1200, 900),
        background="#fffaf0",
        data="3-6 slices: label = slice name, value = percent (they are normalized to 100). The largest slice is the punchline.",
        slots=(
            TextSlot("title", (40, 26, 1120, 110), 70, "title", "A deadpan chart title."),
            TextSlot(
                "footnote", (40, 822, 1120, 60), 70, "ui", "Optional fake source line, e.g. 'Source: vibes'.", align="left", optional=True
            ),
        ),
    ),
    MemeFormat(
        id="joke_pie",
        name="Joke pie chart",
        family="chart",
        when_to_use="A deadpan 'what people actually do' breakdown where one slice swallows the chart (the zombie-apocalypse pie).",
        recognizable=(
            "A plain flat pie made in an online chart maker: a big title on top, the pie on the left, a legend of colored squares on "
            "the right; one slice takes almost all of it."
        ),
        size=(1200, 900),
        background="#ffffff",
        data="3-6 slices: label = slice name, value = share. Make the punchline slice huge (80-95%) and list it last.",
        slots=(
            TextSlot("title", (40, 24, 1120, 140), 80, "title", "The deadpan title: 'Things the average analyst does on a Monday'."),
            TextSlot(
                "footnote", (40, 836, 1120, 50), 70, "ui", "Optional fake source line, e.g. 'Source: vibes'.", align="left", optional=True
            ),
        ),
    ),
    MemeFormat(
        id="joke_bar",
        name="Deadpan bar chart",
        family="chart",
        when_to_use="Ranking a few things where the last or tallest bar is absurd (time spent: modeling 5, meetings about the model 95).",
        recognizable="A serious, clean bar chart with a title, labeled bars and one bar that is ridiculously taller than the rest.",
        size=(1200, 900),
        background="#ffffff",
        data="2-6 bars: label = category, value = number. One bar is the punchline (much taller), usually last.",
        slots=(
            TextSlot("title", (40, 24, 1120, 120), 80, "title", "The deadpan title."),
            TextSlot(
                "axis",
                (40, 150, 600, 44),
                40,
                "ui",
                "Optional y-axis label with units, e.g. 'Hours per week'.",
                align="left",
                optional=True,
            ),
            TextSlot(
                "footnote",
                (40, 836, 1120, 50),
                70,
                "ui",
                "Optional fake source line, e.g. 'Source: my calendar'.",
                align="left",
                optional=True,
            ),
        ),
    ),
    MemeFormat(
        id="labeled_map",
        name="Labeled map joke",
        family="chart",
        when_to_use="One place or system where every region gets the same or an absurd label ('north', 'also north', 'still north').",
        recognizable="A plain outline map of an unnamed landmass with small all-caps labels scattered across it and a title in the corner.",
        size=(1200, 900),
        background="#ffffff",
        data="5-8 labels: label = the text placed on the map (short, all caps reads best); value is ignored.",
        slots=(
            TextSlot("title", (40, 770, 640, 70), 40, "title", "The map's name, e.g. 'THE DATA LAKE'.", align="left"),
            TextSlot(
                "subtitle", (40, 838, 640, 44), 50, "ui", "A deadpan subtitle, e.g. 'the confusing continent'.", align="left", optional=True
            ),
        ),
    ),
    MemeFormat(
        id="spurious_correlation",
        name="Spurious correlation chart",
        family="chart",
        when_to_use="Two unrelated trends that track each other perfectly; a correlation-vs-causation joke tied to the post.",
        recognizable="A dual-axis line chart in a serious style with two absurdly matched series and a deadpan 'r = 0.98'.",
        size=(1800, 1000),
        data="Two series named exactly 'a' and 'b', 6-10 points each; label = the shared x value (e.g. a year), value = y.",
        slots=(
            TextSlot("title", (0, 0, 0, 0), 80, "title", "Deadpan title linking the two series."),
            TextSlot("series_a", (0, 0, 0, 0), 40, "ui", "Name of series a, with units."),
            TextSlot("series_b", (0, 0, 0, 0), 40, "ui", "Name of series b, with units."),
            TextSlot("note", (0, 0, 0, 0), 60, "ui", "Deadpan subtitle, e.g. 'r = 0.98. Correlation: strong. Causation: none.'"),
        ),
    ),
    MemeFormat(
        id="venn",
        name="Venn diagram",
        family="chart",
        when_to_use="Two or three overlapping ideas whose intersection is the punchline.",
        recognizable="Translucent overlapping circles with labels and a tiny, devastating label in the middle.",
        size=(1200, 1000),
        background="#fffaf0",
        data="Leave 'c' empty for a two-circle Venn.",
        groups=(("a", "b", "c"),),
        slots=(
            TextSlot("title", (40, 20, 1120, 100), 60, "title", "Optional title.", optional=True),
            TextSlot("a", (200, 280, 300, 150), 28, "outline", "Circle A."),
            TextSlot("b", (700, 280, 300, 150), 28, "outline", "Circle B."),
            TextSlot("c", (450, 720, 300, 150), 28, "outline", "Circle C (optional).", optional=True),
            TextSlot("center", (510, 470, 180, 120), 26, "outline", "The intersection: the punchline."),
        ),
    ),
    _comic("comic_strip_3", "Three-panel comic strip", 1500, 560, 3, 1, 80),
    _comic("comic_grid_4", "Four-panel comic (2x2)", 1080, 1080, 2, 2, 80),
    MemeFormat(
        id="chat_thread",
        name="Team chat thread",
        family="artifact",
        when_to_use="A painfully relatable exchange at work; the last message is the punchline.",
        recognizable="A generic team-chat window: channel name, avatars with initials, names, timestamps, messages.",
        size=(1080, 1080),
        groups=(("m1", "m2", "m3", "m4"), ("m1_name", "m2_name", "m3_name", "m4_name")),
        slots=(
            TextSlot("channel", (90, 30, 700, 60), 30, "light", "Channel name without '#', e.g. 'data-eng'.", align="left"),
            *(
                slot
                for i in range(4)
                for slot in (
                    TextSlot(f"m{i + 1}_name", (150, 150 + i * 225, 520, 44), 24, "ui_bold", f"Who sent message {i + 1}.", align="left"),
                    TextSlot(
                        f"m{i + 1}",
                        (150, 198 + i * 225, 880, 150),
                        140,
                        "ui",
                        "The punchline message." if i == 3 else f"Message {i + 1}.",
                        align="left",
                        valign="top",
                    ),
                )
            ),
        ),
    ),
    MemeFormat(
        id="terminal",
        name="Terminal session",
        family="artifact",
        when_to_use="A command and its brutally honest output; great for agents, pipelines, deploys, tests and training runs.",
        recognizable="A dark terminal window with traffic-light dots, '$' prompts and monospaced output.",
        size=(1200, 800),
        background="#120a24",
        groups=(("cmd1", "cmd2", "cmd3", "out1", "out2", "out3"),),
        slots=(
            TextSlot("title", (300, 18, 600, 40), 40, "ui", "Window title, e.g. 'zsh - prod'.", fill="#c9b8e8"),
            TextSlot("cmd1", (100, 92, 1060, 56), 70, "mono", "First command (without '$').", align="left"),
            TextSlot("out1", (60, 152, 1100, 140), 160, "mono", "Its output.", align="left", valign="top", fill="#e7def5"),
            TextSlot("cmd2", (100, 302, 1060, 56), 70, "mono", "Second command.", align="left"),
            TextSlot("out2", (60, 362, 1100, 140), 160, "mono", "Its output.", align="left", valign="top", fill="#e7def5"),
            TextSlot("cmd3", (100, 512, 1060, 56), 70, "mono", "Third command (optional).", align="left", optional=True),
            TextSlot("out3", (60, 572, 1100, 190), 200, "mono", "The punchline output.", align="left", valign="top", fill="#fb9b06"),
        ),
    ),
    MemeFormat(
        id="nutrition_label",
        name="Nutrition Facts label",
        family="artifact",
        when_to_use="Dissecting a tool, model, meeting or practice into its true 'ingredients'.",
        recognizable="A black-and-white Nutrition Facts panel with heavy rules, Calories, and % Daily Value rows.",
        size=(900, 1200),
        groups=(tuple(f"r{i}_name" for i in range(1, 7)) + tuple(f"r{i}_value" for i in range(1, 7)),),
        slots=(
            TextSlot("product", (70, 170, 760, 56), 40, "ui_bold", "What is being labeled, e.g. 'Per 1 AI Agent'.", align="left"),
            TextSlot("serving", (70, 232, 760, 50), 50, "ui", "Serving size line, e.g. 'Serving size: 1 hallucination'.", align="left"),
            TextSlot(
                "calories", (560, 316, 270, 100), 8, "title", "The Calories number (can be a joke like '∞').", align="right", fill="#000000"
            ),
            *(
                slot
                for i in range(6)
                for slot in (
                    TextSlot(f"r{i + 1}_name", (70, 480 + i * 78, 560, 64), 34, "ui_bold", f"Ingredient {i + 1}.", align="left"),
                    TextSlot(
                        f"r{i + 1}_value", (640, 480 + i * 78, 190, 64), 8, "ui_bold", "Its % Daily Value, e.g. '340%'.", align="right"
                    ),
                )
            ),
            TextSlot(
                "footnote",
                (70, 965, 760, 175),
                170,
                "ui",
                "The '* Percent Daily Values...' footnote, the last laugh.",
                align="left",
                valign="top",
            ),
        ),
    ),
    MemeFormat(
        id="alignment_chart",
        name="Alignment chart (lawful good to chaotic evil)",
        family="artifact",
        when_to_use="Classifying nine behaviors or practices around the post's topic, from by-the-book to unhinged.",
        recognizable="A 3x3 grid labeled Lawful/Neutral/Chaotic by Good/Neutral/Evil, one short entry per cell.",
        size=(1200, 1200),
        background="#1b0c41",
        groups=(("lg", "ng", "cg", "ln", "tn", "cn", "le", "ne", "ce"),),
        slots=(
            TextSlot("title", (40, 20, 1120, 90), 50, "light", "The chart's subject, e.g. 'Data science alignment chart'."),
            *(
                TextSlot(
                    code,
                    (24 + c * 388 + 16, 130 + r * 352 + 80, 340, 250),
                    60,
                    "dark",
                    f"{label} entry.",
                )
                for r, row in enumerate((("lg", "ng", "cg"), ("ln", "tn", "cn"), ("le", "ne", "ce")))
                for c, code in enumerate(row)
                for label in (
                    {
                        "lg": "Lawful good",
                        "ng": "Neutral good",
                        "cg": "Chaotic good",
                        "ln": "Lawful neutral",
                        "tn": "True neutral",
                        "cn": "Chaotic neutral",
                        "le": "Lawful evil",
                        "ne": "Neutral evil",
                        "ce": "Chaotic evil",
                    }[code],
                )
            ),
        ),
    ),
    _retold(
        _comic("right_right", "", 1080, 1080, 2, 2, 60),
        "Right? Right? (the 'For the better, right?' format)",
        "A grand, optimistic claim about data, a model, a tool or a plan ('this dataset answers everything'), where the hopeful "
        "listener's growing doubt is the joke. A classic for over-promised data sources, silver-bullet tools and 'it will scale' claims.",
        "Four panels (2x2) of two people in a sunlit meadow: a confident person makes a claim; the other smiles hopefully and asks for "
        "reassurance; the confident person just stares blankly; the hopeful person's smile fades into a nervous 'Right?'.",
        (
            "The confident person's grand claim, with real jargon from the post (e.g. 'We can use this dataset to answer everything').",
            "The hopeful person's smiling reply that seeks reassurance (e.g. 'For the better, right?').",
            "Optional: a silent beat. Leave blank for the classic, or one flat word such as '...'.",
            "The hopeful person again, now nervous, a single word or phrase: 'Right?' (or a sharper twist on it).",
        ),
        optional=("p3",),
    ),
    MemeFormat(
        id="always_has_been",
        name="Always has been (two astronauts in space)",
        family="classic",
        when_to_use="A sudden realization that everything is secretly one thing ('wait, it's all just correlations?').",
        recognizable="Deep space: a shocked astronaut gazes at a planet; a calmer one floats behind it: Wait, it's all X? Always has been.",
        size=(1200, 700),
        groups=(("question", "answer"),),
        slots=(
            TextSlot("planet", (70, 420, 440, 170), 40, "outline", "The planet's label: the thing the post says everything reduces to."),
            TextSlot("question", (520, 24, 640, 170), 60, "bubble", "The shocked astronaut: 'Wait, it's all ...?'", bubble=True),
            TextSlot(
                "answer", (700, 260, 460, 150), 40, "bubble", "The calm astronaut: 'Always has been.' (or a sharper twist).", bubble=True
            ),
        ),
    ),
    MemeFormat(
        id="change_my_mind",
        name="Change my mind (the table and the sign)",
        family="classic",
        when_to_use="A confident, slightly provocative opinion a practitioner would defend at a table (a hot take about the post's topic).",
        recognizable="A person sits calmly at a small table with a mug and a big sign on the front reading a hot take.",
        size=(1200, 800),
        slots=(
            TextSlot("sign", (360, 490, 500, 190), 80, "dark", "The hot take written on the sign."),
            TextSlot("caption", (40, 700, 1120, 80), 30, "outline", "Optional line under the table, e.g. 'Change my mind.'", optional=True),
        ),
    ),
    _retold(
        _comic("shocked_strip", "", 1500, 560, 3, 1, 70),
        "Shocked face strip (the 'surprised face' format)",
        "A predictable consequence of an obvious decision, followed by a shocked reaction ('we skipped the tests' ... 'bugs in prod?!').",
        "Three panels: the setup (what the team did), the obvious consequence, then a close-up of a person frozen in wide-eyed surprise.",
        (
            "The setup: the choice that was made, in real jargon from the post.",
            "The predictable consequence, stated flatly.",
            "Optional: the shocked person's one-word reaction. Leave blank for the classic silent stare.",
        ),
        optional=("p3",),
    ),
    MemeFormat(
        id="is_this_a",
        name="Is this a...? (the misidentification format)",
        family="classic",
        when_to_use="Someone confidently mislabels something (a vanity metric as insight, a chatbot as an agent).",
        recognizable="A person gestures at a glowing butterfly-like thing, a label on each and a bottom caption asking 'Is this ...?'.",
        size=(1200, 800),
        groups=(("person", "thing"),),
        slots=(
            TextSlot("person", (60, 380, 380, 160), 36, "outline", "Label on the person: who is misjudging (the team, the exec, me)."),
            TextSlot("thing", (760, 120, 380, 150), 36, "outline", "Label on the glowing thing: what it actually is."),
            TextSlot("question", (40, 640, 1120, 130), 60, "impact", "The bottom caption: 'Is this ...?' naming the wrong thing."),
        ),
    ),
    MemeFormat(
        id="classic_caption",
        name="Classic caption meme",
        family="caption",
        when_to_use="A reaction image with bold top/bottom captions; good for a single sharp observation.",
        recognizable="One expressive scene with white, black-outlined uppercase captions at the top and bottom.",
        size=(1080, 1080),
        slots=(
            TextSlot("top", (30, 20, 1020, 190), 60, "impact", "Top caption: the setup.", optional=True),
            TextSlot("bottom", (30, 830, 1020, 230), 70, "impact", "Bottom caption: the punchline."),
        ),
    ),
)

_LOOKS: dict[str, tuple[str, tuple[str, ...], tuple[str, ...]]] = {
    # id: (what it looks like, signature beats, fit tags)
    "right_right": (
        "Four panels (2x2) in a sunlit meadow: a two-shot of a confident character (left) and a beaming hopeful one (right); "
        "a close-up of the hopeful one smiling; a close-up of the confident one's blank stare; a close-up of the hopeful one, "
        "smile frozen, sweating.",
        ("2x2 grid", "panel 1 two-shot in a meadow", "panel 3 blank stare", "panel 4 frozen nervous smile"),
        ("over-promise", "silver bullet", "naive optimism", "it will scale"),
    ),
    "this_is_fine": (
        "Our cartoon dog in a little bowler hat sits at a small table with a coffee mug in a room engulfed in flames, "
        "smiling contentedly: 'This is fine.'",
        ("dog in a hat at a table", "coffee mug", "room on fire", "content smile"),
        ("denial", "ironic calm", "tech debt", "everything is broken"),
    ),
    "expanding_brain": (
        "Four rows: text on the left; on the right the same head in profile, its brain glowing brighter each row until it "
        "is cosmic (rays, then a galaxy).",
        ("four rows", "same head each row", "brain brightens", "galaxy at the bottom"),
        ("escalation", "over-engineering", "galaxy brain", "ironic simplicity"),
    ),
    "nope_yep": (
        "Two rows on yellow: the character in an orange puffer jacket turns away with a hand up (top), then smiles smugly "
        "and points at the text (bottom). Right column: plain white with black text.",
        ("puffer jacket on yellow", "top: turned away, hand up", "bottom: smug point"),
        ("preference", "lazy option", "ironic choice"),
    ),
    "pointing_twins": (
        "Two identical characters in matching scarves point at each other in a dim basement under one hanging light.",
        ("identical twins", "pointing at each other", "basement light"),
        ("same thing", "duplicates", "blame"),
    ),
    "distracted": (
        "A city street: the middle character turns to stare, starry-eyed, at a passer-by in sunglasses (left) while its "
        "partner glares (right).",
        ("three figures", "middle one turns to look", "partner glares"),
        ("shiny object", "temptation", "new tool"),
    ),
    "two_buttons": (
        "Top: a hand hovers between two big red buttons on a control panel. Bottom: close-up of the character sweating, "
        "wiping its brow with a cloth.",
        ("two red buttons", "hovering hand", "sweating close-up"),
        ("dilemma", "false choice", "both bad"),
    ),
    "midwit_bell_curve": (
        "A bell curve of 'expertise': a goofy beaming character on the left tail, a panicking overthinker with glasses at the "
        "peak, and a serene hooded expert on the right tail.",
        ("bell curve", "goofy left", "panicking middle", "hooded calm right"),
        ("overthinking", "simple is best", "beginner and expert agree"),
    ),
    "gru_plan": (
        "A 2x2 grid: a character points proudly at a flipchart with steps 1-3; in panel 4 the board repeats step 3 and it "
        "stares at it in shock.",
        ("flipchart", "four steps", "double-take in panel 4"),
        ("hidden flaw", "plan backfires"),
    ),
    "always_has_been": (
        "Deep space: two astronaut characters float by a big planet; the front one stares at it in shock, the one behind "
        "calmly holds a pistol on him: 'Always has been.'",
        ("space and planet", "two astronauts", "shocked front, calm behind"),
        ("realization", "it was always X"),
    ),
    "change_my_mind": (
        "A sunny lawn: a smug character sits behind a folding table with a mug and a big white sign reading a hot take.",
        ("folding table", "white sign", "mug", "smug sitter"),
        ("hot take", "unpopular opinion"),
    ),
    "is_this_a": (
        "A garden at dusk: a character in glasses gestures hopefully at a glowing butterfly; labels on both and a bottom "
        "caption 'Is this a ...?'.",
        ("gesturing character", "glowing butterfly", "'Is this...?' caption"),
        ("misidentification", "hype", "mislabeling"),
    ),
    "shocked_strip": (
        "Three panels: the character proudly makes a choice in an office; works on happily while a chart crashes and a fire "
        "starts; a huge close-up of its shocked face.",
        ("proud choice", "consequence ignored", "shocked close-up"),
        ("predictable consequence", "surprised by the obvious"),
    ),
    "classic_caption": (
        "One character with a strong reaction, big and centered, with bold top and bottom captions.",
        ("one big reaction", "top and bottom captions"),
        ("single observation",),
    ),
}


def _looks(f: MemeFormat) -> MemeFormat:
    if f.id not in _LOOKS:
        return f
    looks, signature, tags = _LOOKS[f.id]
    return replace(f, recognizable=looks, signature=signature, fit_tags=tags)


_LATER: tuple[MemeFormat, ...] = (
    MemeFormat(
        id="this_is_fine_2",
        name="This is fine (two panels)",
        family="classic",
        when_to_use="The two-panel version: a calm wide shot of the disaster, then a close-up where the character says it is fine.",
        recognizable="Two panels: our dog in a bowler hat with a mug at a table in a burning room, then a close-up: 'This is fine.'",
        size=(1400, 620),
        background="#1b0c41",
        slots=(
            TextSlot("fire", (40, 470, 620, 120), 36, "outline", "Label on the flames: what is burning.", optional=True),
            TextSlot("bubble", (740, 30, 620, 190), 40, "bubble", "What the dog says (classic: 'This is fine.').", bubble=True),
        ),
        signature=("wide shot then close-up", "dog in a hat", "room on fire"),
        fit_tags=("denial", "ironic calm", "everything is broken"),
    ),
    MemeFormat(
        id="panik_kalm_panik",
        name="Panik / Kalm / Panik",
        family="classic",
        when_to_use="A worry, a reassuring fact, then a twist that brings the worry back worse.",
        recognizable="Three rows: text on the left; on the right the same character panicking, then calm, then panicking again.",
        size=(1080, 1080),
        groups=(("row1", "row2", "row3"),),
        slots=tuple(
            TextSlot(f"row{i + 1}", (24, i * 360 + 20, 492, 320), 70, "dark", hint)
            for i, hint in enumerate(("The worry.", "The reassuring fact.", "The twist that makes it worse."))
        ),
        signature=("three rows", "panic, calm, panic"),
        fit_tags=("false relief", "twist", "worry returns"),
    ),
    MemeFormat(
        id="running_away_balloon",
        name="Running away balloon",
        family="classic",
        when_to_use="Someone reaching for what they want (the balloon) while something holds them back.",
        recognizable=(
            "Two panels in a meadow: a character reaches for a floating balloon; then another character holds it back as the "
            "balloon drifts off."
        ),
        size=(1400, 700),
        background="#1b0c41",
        groups=(("balloon", "chaser", "holder"),),
        slots=(
            TextSlot("balloon", (980, 30, 400, 120), 30, "outline", "Label on the balloon: what they want."),
            TextSlot("chaser", (170, 560, 420, 110), 30, "outline", "Label on the one reaching: who wants it."),
            TextSlot("holder", (720, 560, 420, 110), 30, "outline", "Label on the one holding them back: what stops them."),
        ),
        signature=("balloon drifting away", "reaching character", "held back in panel 2"),
        fit_tags=("held back", "competing priorities", "what we want vs what we have"),
    ),
)

_NO_BOX: Box = (0, 0, 0, 0)


def _painted(
    fid: str,
    name: str,
    when: str,
    looks: str,
    size: tuple[int, int],
    slots: tuple[tuple[str, int, str, bool], ...],
    signature: tuple[str, ...],
    tags: tuple[str, ...],
    *,
    family: str = "classic",
) -> MemeFormat:
    """A format only GPT paints: its looks describe the composition only (never the original's person or show)."""
    return MemeFormat(
        id=fid,
        name=name,
        family=family,
        when_to_use=when,
        recognizable=looks,
        size=size,
        slots=tuple(TextSlot(n, _NO_BOX, chars, "painted", hint, optional=opt) for n, chars, hint, opt in slots),
        signature=signature,
        fit_tags=tags,
        paint_only=True,
    )


WIDE, TALL, SQUARE = (1536, 1024), (1024, 1536), (1024, 1024)
_NEWEST = (
    _painted(
        "blinking",
        "The double-take blink",
        "Something so absurd the reader has to look twice: a claim, a config, a result that cannot be right.",
        "Three side-by-side close-up frames of the same person's face: they look at something off-screen, blink slowly in "
        "disbelief (eyes shut, head tipped back a little), then look again with a puzzled stare. The words sit in a white "
        "caption band above the frames.",
        WIDE,
        (("top", 90, "What made them blink.", False),),
        ("three close-ups of one face", "the middle frame mid-blink", "a caption band on top"),
        ("disbelief", "double take", "wait, what"),
    ),
    _painted(
        "clown_makeup",
        "Putting on the clown makeup",
        "Four steps of talking yourself into a bad decision, each one more committed, ending in looking like a clown.",
        "Four rows on white: text on the left, and on the right the same person in close-up putting on clown makeup one step "
        "at a time: white face paint, then colour around the eyes and a red smile, then a rainbow wig, and in the last row a "
        "full clown with a red nose.",
        TALL,
        (
            ("row1", 60, "The first small step of the bad idea.", False),
            ("row2", 60, "Committing a bit more.", False),
            ("row3", 60, "All in now.", False),
            ("row4", 60, "The punchline: now they look like a clown.", False),
        ),
        ("four rows", "the same face each row", "a full clown in the last row"),
        ("self-deception", "escalating bad decision", "sunk cost"),
    ),
    _painted(
        "they_dont_know",
        "They don't know",
        "A smug private thought at a party: the one person who knows something nobody else cares about.",
        "A crowded house party drawn as a simple, slightly crude cartoon: in the corner stands one lonely person with a "
        "party hat and a drink, lost in thought, while everyone else dances and laughs, not noticing. A thought bubble above "
        "the loner holds the words.",
        WIDE,
        (("thought", 90, "What the loner is thinking ('They don't know that ...').", False),),
        ("a loner in a party hat in the corner", "everyone else dancing", "a thought bubble"),
        ("secret knowledge", "niche pride", "nobody cares"),
    ),
    _painted(
        "hide_the_pain",
        "Smiling through the pain",
        "Pretending everything is fine while it clearly is not: a polite smile over a painful truth.",
        "One older person with grey hair and a neat beard at a desk by a bright window, a laptop and a coffee mug in front, "
        "smiling politely at the viewer while their eyes show quiet pain. Bold captions at the top and bottom.",
        SQUARE,
        (("top", 70, "The setup.", True), ("bottom", 80, "The painful truth, smiled through.", False)),
        ("a polite smile", "pained eyes", "top and bottom captions"),
        ("forced smile", "quiet suffering", "corporate optimism"),
    ),
    _painted(
        "waiting_alone",
        "Waiting alone",
        "Waiting forever for something that will never come (a reply, a merge, a fix, a budget).",
        "Three panels of the same person waiting alone and bored: slumped on a couch, sitting on a garden swing, then "
        "standing at a window at dusk, looking wistful. The words sit in a caption band on top.",
        WIDE,
        (("top", 90, "What they are waiting for.", False),),
        ("three panels", "the same lonely person", "a caption band on top"),
        ("waiting", "loneliness", "never coming"),
    ),
    _painted(
        "surprised_face",
        "Shocked by the obvious",
        "Someone makes a choice and is stunned by its completely predictable consequence.",
        "Two short lines of setup text on white, then a huge close-up of the character's face, mouth wide open and eyes wide "
        "in exaggerated, cartoonish shock.",
        SQUARE,
        (
            ("setup", 80, "The choice someone makes.", False),
            ("consequence", 80, "The obvious consequence.", False),
        ),
        ("setup lines on top", "a huge shocked face", "mouth wide open"),
        ("predictable consequence", "surprised by the obvious"),
    ),
    _painted(
        "always_has_been_double",
        "Always has been, extended (three astronauts)",
        "An 'it was always X' realization with one more twist: whoever explains it gets corrected by someone who knows even better.",
        "Deep space: a small astronaut stares at a planet, a big one behind, pistol level, says it "
        "always has been, and a third behind that one, armed too, tops it.",
        WIDE,
        (
            ("planet", 40, "The planet's label: the thing the post says everything reduces to.", False),
            ("question", 60, "The first astronaut, shocked: 'Wait, it's all ...?'", False),
            ("answer", 40, "The second astronaut, calm: 'Always has been.'", False),
            ("topper", 60, "The third astronaut's line that tops the answer (the punchline; classic: 'Always will be.').", False),
        ),
        ("space and planet", "three astronauts in a line", "the third line tops the second"),
        ("realization", "it was always X", "plot twist", "one level deeper"),
    ),
    _painted(
        "yelling_at_cat",
        "Yelling at the cat",
        "An emotional accusation met by a calm, smug, confused reply: two sides talking past each other.",
        "Two panels side by side: on the left a person points and yells, tearful and furious, while a friend holds them back; "
        "on the right a smug white cartoon cat sits at a dinner table behind a plate of salad, looking confused and "
        "unimpressed. Each panel's caption sits above it.",
        WIDE,
        (
            ("left", 70, "The angry, emotional accusation.", False),
            ("right", 70, "The cat's calm, confused reply.", False),
        ),
        ("a yelling person held back by a friend", "a smug cat at a dinner table", "captions over each side"),
        ("argument", "talking past each other", "calm vs furious"),
    ),
    _painted(
        "clown_mask",
        "Putting on the clown mask",
        "Calmly getting ready to do something foolish on purpose: the setup, the preparation, the foolish result.",
        "Three panels of the same calm, smiling person in a cosy knitted cardigan and tie: holding up a clown mask, pulling it "
        "on by its elastic, then wearing it and looking straight out, calm. Each panel has its caption.",
        WIDE,
        (
            ("p1", 50, "The setup.", False),
            ("p2", 50, "Getting ready.", False),
            ("p3", 50, "The foolish result, mask on.", False),
        ),
        ("three panels", "the same calm person", "the mask on in the last panel"),
        ("knowingly foolish", "here we go again", "self-aware mistake"),
    ),
)
# The memes that fill LinkedIn feeds: office life, tech hype and project management. All painted, like every famous format.
_WORK = (
    _painted(
        "dinosaur_comet",
        "Dinosaurs and the comet",
        "Worrying about the wrong thing while the big, obvious one is about to land (a new model, a migration, an audit).",
        "A prehistoric plain: a few cartoon dinosaurs look up at a huge flaming comet about to hit, and one of them says "
        "something absurdly beside the point.",
        WIDE,
        (
            ("comet", 32, "Label on the comet: the huge thing about to land.", True),
            ("line", 60, "What the dinosaur says: a petty worry (classic: 'Oh no! The economy!').", False),
            ("dinosaurs", 32, "Label on the dinosaurs: who is about to be hit.", True),
        ),
        ("dinosaurs looking up", "a flaming comet in the sky", "one petty speech bubble"),
        ("missing the point", "disruption", "wrong priorities", "looming deadline"),
        family="work",
    ),
    _painted(
        "olympic_shooter",
        "All the gear vs. no gear (the Olympic shooter format)",
        "An over-equipped approach beside someone who gets the same result with almost nothing (a 12-tool stack vs. one SQL query).",
        "Two panels of Olympic target shooters: on the left one in a padded suit with a rifle, a blinder and a big sight; on the "
        "right a grey-haired man in a T-shirt and ordinary glasses, one hand in his pocket, completely relaxed.",
        WIDE,
        (
            ("left", 60, "The over-equipped way: every tool, framework and gadget.", False),
            ("right", 50, "The plain way that works just as well (the punchline).", False),
        ),
        ("two shooters side by side", "left: every gadget", "right: T-shirt, hand in pocket"),
        ("over-engineering", "simple is best", "tool sprawl", "quiet expert"),
        family="work",
    ),
    _painted(
        "same_picture",
        "They're the same picture",
        "Two things sold as different are the same thing (a data lakehouse and a database, an agent and a while loop).",
        "Two stacked panels: two sheets of paper held up side by side for comparison, then an office worker smiling "
        "politely at the viewer: they see no difference.",
        SQUARE,
        (
            ("ask", 80, "The subtitle under the sheets (classic: 'Corporate needs you to find the differences').", True),
            ("left", 40, "What the first sheet shows.", False),
            ("right", 40, "What the second sheet shows.", False),
            ("answer", 40, "The worker's flat verdict (classic: 'They're the same picture.').", False),
        ),
        ("two sheets side by side", "a politely smiling office worker below", "the flat verdict"),
        ("same thing", "rebranding", "buzzwords"),
        family="work",
    ),
    _painted(
        "boardroom_suggestion",
        "The boardroom suggestion",
        "A meeting where the one honest or sensible idea gets its author thrown out of the window.",
        "A comic page: a boss asks a question at a boardroom table, three people answer in turn, the boss glares at the "
        "third, and the third flies out of the skyscraper's window.",
        SQUARE,
        (
            ("ask", 70, "The boss's question to the room.", False),
            ("idea1", 36, "The first crowd-pleasing answer.", False),
            ("idea2", 36, "The second crowd-pleasing answer.", False),
            ("idea3", 50, "The sensible answer that gets its author thrown out (the punchline).", False),
        ),
        ("a boss at the head of the table", "three answers", "the third person thrown out of the window"),
        ("ignored advice", "obvious solution", "bad meeting", "leadership"),
        family="work",
    ),
    _painted(
        "trade_offer",
        "Trade offer",
        "A hilariously lopsided exchange presented as a fair deal (I receive: your weekend. You receive: a pizza party).",
        "A man in a suit faces the viewer with his fingertips together under a red banner; two columns below it list what "
        "he receives and what you receive.",
        SQUARE,
        (
            ("banner", 24, "On the red banner: 'TRADE OFFER' (or a sharper twist on it).", False),
            ("receive", 70, "Left column, starting with 'I receive:': what the one offering gets.", False),
            ("give", 70, "Right column, starting with 'You receive:': the poor deal you get (the punchline).", False),
            ("who", 36, "Label on the man: who is making the offer.", True),
        ),
        ("a red trade offer banner", "two columns", "a man in a suit with his fingertips together"),
        ("bad deal", "vendor pitch", "lopsided exchange", "stakeholder request"),
        family="work",
    ),
    _painted(
        "iceberg",
        "Tip of the iceberg",
        "The small part everyone sees and the huge mass of work, cost or weirdness hidden under it.",
        "An iceberg cut by the waterline: a small bright tip above the sea and an enormous dark mass below it, labelled deeper and deeper.",
        TALL,
        (
            ("tip", 36, "On the tip: what everyone sees.", False),
            ("under1", 40, "Just under the water: the first hidden thing.", False),
            ("under2", 40, "Deeper: a bigger hidden thing.", False),
            ("under3", 40, "Deeper still.", True),
            ("bottom", 44, "At the very bottom, in the dark: the punchline.", False),
        ),
        ("a small tip above the waterline", "a huge mass below", "labels going deeper"),
        ("hidden work", "true cost", "demo vs production"),
        family="work",
    ),
    _painted(
        "one_digging",
        "One person digging, everyone watching",
        "One person does all the work while a crowd with titles supervises.",
        "A road-works site: one worker digs in a hole while a row of people in clean hard hats stand around the edge and watch.",
        WIDE,
        (
            ("digger", 32, "Label on the one digging: who really does the work.", False),
            ("watcher1", 28, "Label on the first onlooker.", False),
            ("watcher2", 28, "Label on the second onlooker.", False),
            ("watcher3", 28, "Label on the third onlooker.", False),
            ("watcher4", 28, "Label on the fourth onlooker: the most absurd title.", True),
        ),
        ("one worker in a hole", "a row of onlookers", "a label on each"),
        ("too many managers", "one engineer", "team structure"),
        family="work",
    ),
    _painted(
        "dependency_tower",
        "The tower on one tiny block",
        "Everything important rests on one small, forgotten thing (a cron job, a spreadsheet, one maintainer).",
        "A tall, teetering tower of blocks of every size; near the bottom one thin little block holds all of it up.",
        TALL,
        (
            ("tower", 44, "Label on the whole tower: the big impressive thing.", False),
            ("block", 80, "Label with an arrow to the tiny block that holds it up (the punchline).", False),
        ),
        ("a huge tower of blocks", "one tiny block near the bottom", "an arrow to it"),
        ("single point of failure", "hidden dependency", "legacy", "open source"),
        family="work",
    ),
    _painted(
        "square_wheels",
        "Too busy for round wheels",
        "A team too busy struggling with the bad way to accept the obvious better one.",
        "A cartoon: two people strain to move a loaded cart with square wheels while a third holds out a round wheel and is waved away.",
        WIDE,
        (
            ("offer", 44, "What the helper offers: the round wheel.", False),
            ("refusal", 50, "The team's answer (classic: 'No thanks, we are too busy').", False),
            ("cart", 32, "Label on the square-wheeled cart: the painful way they do it now.", True),
        ),
        ("a cart with square wheels", "a round wheel offered", "waved away"),
        ("too busy to improve", "tech debt", "resistance to change", "automation"),
        family="work",
    ),
    _painted(
        "tree_swing",
        "What the customer really wanted (the tree swing)",
        "One request, understood differently by everyone who touches it, ending with what was really needed.",
        "Six panels of the same tree, each with a more absurd swing, until the last shows a simple tyre on a rope.",
        WIDE,
        (
            ("p1", 36, "Caption 1: how the customer explained it.", False),
            ("p2", 36, "Caption 2: how someone else understood it.", False),
            ("p3", 36, "Caption 3: how it was designed.", False),
            ("p4", 36, "Caption 4: how it was built.", False),
            ("p5", 36, "Caption 5: how it was sold or billed.", False),
            ("p6", 36, "Caption 6: what was really needed (the punchline).", False),
        ),
        ("six panels of one tree", "a different absurd swing in each", "a simple tyre swing last"),
        ("requirements", "miscommunication", "handoffs", "project management"),
        family="work",
    ),
    _painted(
        "bus_seats",
        "Two seats on the same bus",
        "Two people in the same situation, one miserable and one delighted, because of where they look.",
        "Two passengers on one bus: the left one slumps, facing a dark rock wall; the right one smiles at a sunny valley.",
        SQUARE,
        (
            ("left", 50, "The gloomy passenger's view.", False),
            ("right", 50, "The happy passenger's view (the punchline).", False),
        ),
        ("one bus", "a gloomy passenger on the dark side", "a happy one on the sunny side"),
        ("mindset", "same facts, two views", "ignorance is bliss"),
        family="work",
    ),
    _painted(
        "boss_vs_leader",
        "Boss vs. leader",
        "The earnest leadership poster, played for laughs: who rides on the load and who pulls it.",
        "Two stacked panels: a boss sits on top of a heavy block and points while the team drags it; a leader pulls the "
        "same block at the front of the rope.",
        SQUARE,
        (
            ("boss", 40, "Label on the one riding the block.", False),
            ("leader", 40, "Label on the one pulling in front.", False),
            ("load", 32, "Label on the block: what is being dragged.", True),
        ),
        ("a boss riding the block", "a leader pulling in front", "the same block and team"),
        ("leadership", "management style", "who does the work"),
        family="work",
    ),
    _painted(
        "epic_handshake",
        "Epic handshake",
        "Two groups that never agree are united by one thing they share.",
        "Two muscular forearms clasp hands in the middle of the picture, each arm labelled, the shared thing over the grip.",
        WIDE,
        (
            ("left", 32, "Label on the left arm: the first group.", False),
            ("right", 32, "Label on the right arm: the second group.", False),
            ("middle", 50, "Over the clasped hands: what unites them (the punchline).", False),
        ),
        ("two muscular arms", "a firm clasp in the centre", "three labels"),
        ("common ground", "unlikely allies", "shared pain"),
        family="work",
    ),
    _painted(
        "exit_ramp",
        "The last-second exit",
        "Swerving away from the sensible road to a tempting shortcut at the last second.",
        "A highway with an overhead sign for two directions; a car skids hard across the lanes onto the exit ramp.",
        SQUARE,
        (
            ("straight", 36, "The sign for straight ahead: the sensible road.", False),
            ("exit", 36, "The sign for the exit: the temptation.", False),
            ("car", 32, "Label on the swerving car: who takes it.", False),
        ),
        ("an overhead sign with two directions", "a car skidding onto the exit", "a label on the car"),
        ("temptation", "ignoring the plan", "shiny object", "scope creep"),
        family="work",
    ),
    _painted(
        "unmasking",
        "The unmasking",
        "Pulling the mask off something with a grand name to show the ordinary thing underneath (AI: if statements).",
        "Two stacked panels: a young man in a neckerchief reaches for the mask of a tied-up villain; then the mask is off "
        "and everyone sees who it really was.",
        SQUARE,
        (
            ("mask", 32, "Label on the masked villain: the grand name.", False),
            ("line", 50, "What the unmasker says (classic: 'Let's see who this really is').", True),
            ("reveal", 40, "Label on the unmasked face: what it really is (the punchline).", False),
        ),
        ("a tied-up masked villain", "the mask pulled off", "the reveal below"),
        ("buzzwords", "it was always X", "hype", "rebranding"),
        family="work",
    ),
    _painted(
        "conspiracy_board",
        "The conspiracy board",
        "Explaining something needlessly tangled with wild-eyed conviction (a lineage graph, a legacy pipeline, attribution).",
        "A dishevelled man with wild eyes gestures at a wall covered in papers joined by red string.",
        WIDE,
        (
            ("top", 70, "The setup: who is explaining what, to whom.", False),
            ("bottom", 60, "A second line, if the joke needs one.", True),
        ),
        ("a wall of papers and red string", "wild eyes", "both arms gesturing"),
        ("over-complex", "explaining the pipeline", "obsession"),
        family="work",
    ),
    _painted(
        "bike_fall",
        "Stick in the bike wheel",
        "Someone causes their own disaster and blames something else for it.",
        "Three panels: a cyclist rides along, pushes a stick into their own front wheel, then lies on the ground "
        "clutching a knee and blaming someone.",
        TALL,
        (
            ("p1", 50, "Riding along: who it is, all going well.", True),
            ("p2", 50, "The stick: what they do to themselves.", False),
            ("p3", 60, "On the ground: who or what they blame (the punchline).", False),
        ),
        ("three panels", "the rider's own stick in the wheel", "on the ground, blaming"),
        ("self-inflicted", "blame", "skipped tests"),
        family="work",
    ),
    _painted(
        "unfinished_horse",
        "The unfinished horse drawing",
        "Something that starts with great care and ends in a rush (a project plan, a model, documentation).",
        "One drawing of a horse: superb shading at the back, plain outlines in the middle, a child's scribble for the head.",
        WIDE,
        (
            ("back", 40, "Over the superbly drawn back: the careful start.", False),
            ("middle", 40, "Over the plain middle: when it slips.", True),
            ("front", 44, "Over the scribbled head: the rushed end (the punchline).", False),
        ),
        ("a finely shaded rear", "a plainer middle", "a scribbled head"),
        ("deadline", "ran out of time", "quality drop"),
        family="work",
    ),
    _painted(
        "pool_kid",
        "The ignored kid in the pool",
        "Attention goes to the favourite while something else struggles, and a third thing was forgotten long ago.",
        "A swimming pool: a mother lifts one laughing kid while another splashes for attention behind her; below, a "
        "skeleton sits on a chair on the pool floor.",
        TALL,
        (
            ("mother", 28, "Label on the mother: who hands out the attention.", False),
            ("favorite", 28, "Label on the lifted kid: what gets all of it.", False),
            ("ignored", 32, "Label on the splashing kid: what is being ignored.", False),
            ("forgotten", 36, "Label on the skeleton: what was forgotten years ago (the punchline).", False),
        ),
        ("one kid held up", "one kid ignored", "a skeleton on the pool floor"),
        ("misplaced priorities", "neglected work", "documentation", "data quality"),
        family="work",
    ),
    _painted(
        "goose_chase",
        "The goose that keeps asking",
        "One awkward question somebody would rather run from (Where is the ROI? Trained on what data?).",
        "Two panels: a goose asks a person a question; then the goose chases the fleeing person, wings out, asking louder.",
        WIDE,
        (
            ("claim", 60, "What the person had just claimed.", True),
            ("question", 44, "The goose's calm question.", False),
            ("shout", 44, "The same question, shouted during the chase.", False),
        ),
        ("a goose asking", "a person running away", "the question louder"),
        ("awkward question", "no answer", "ROI", "evidence"),
        family="work",
    ),
    _painted(
        "side_eye_puppet",
        "The side-eye puppet",
        "Hearing something you are quietly guilty of and hoping nobody looks at you.",
        "Two frames of a monkey puppet with big round eyes: it stares at the viewer, then slides its eyes away.",
        WIDE,
        (("top", 90, "What was just said that makes it look away.", False),),
        ("two frames of one puppet", "eyes at the viewer, then away", "a caption band on top"),
        ("guilty", "awkward silence", "that was me"),
        family="work",
    ),
    _painted(
        "strong_dog_weak_dog",
        "Strong dog, weak dog",
        "Then versus now, or two groups: one heroically tough, one helpless over something tiny.",
        "On white: a hugely muscular dog standing proud on the left, a small, sad sitting dog on the right, each with a label and a line.",
        WIDE,
        (
            ("left_label", 36, "Who the strong dog is.", False),
            ("left_line", 70, "What the strong dog did without blinking.", False),
            ("right_label", 36, "Who the weak dog is.", False),
            ("right_line", 70, "What the weak dog cannot cope with (the punchline).", False),
        ),
        ("a muscular dog on the left", "a small sad dog on the right", "plain white ground"),
        ("then vs now", "nostalgia", "lost skills"),
        family="work",
    ),
    _painted(
        "confused_math",
        "Doing the math in your head",
        "Trying and failing to make sense of numbers or logic that do not add up (a bill, a metric, an estimate).",
        "Four frames of the same puzzled blonde woman, eyes darting, with formulas and geometry floating over her face.",
        WIDE,
        (("top", 90, "What does not add up.", False),),
        ("four frames of one puzzled face", "formulas floating over it", "a caption band on top"),
        ("does not add up", "cloud bill", "estimates", "metrics"),
        family="work",
    ),
    _painted(
        "one_does_not_simply",
        "One does not simply",
        "A solemn warning that something people think is easy is not.",
        "A bearded warrior in a fur-collared cloak speaks gravely, one hand raised with thumb and forefinger in a ring.",
        WIDE,
        (
            ("top", 40, "The opening (classic: 'One does not simply').", False),
            ("bottom", 60, "The thing that is not simple (the punchline).", False),
        ),
        ("a grave bearded warrior", "thumb and forefinger in a ring", "top and bottom captions"),
        ("harder than it looks", "warning", "migration", "deploy"),
        family="work",
    ),
    _painted(
        "tuxedo_bear",
        "The bear in a tuxedo",
        "The plain way to say or do something, then the same thing with an absurdly fancy name.",
        "Two rows: a round yellow bear in an armchair looks bored; below, the same bear in a tuxedo smiles smugly. The "
        "words sit on the right.",
        SQUARE,
        (
            ("plain", 60, "The plain version.", False),
            ("fancy", 80, "The same thing, dressed up (the punchline).", False),
        ),
        ("two rows", "the bored bear, then the bear in a tuxedo", "words on the right"),
        ("jargon", "job titles", "rebranding", "consultant speak"),
        family="work",
    ),
    _painted(
        "sipping_tea",
        "But that's none of my business (the tea-sipping frog)",
        "A pointed observation about what everyone else is doing wrong, followed by an innocent sip of tea.",
        "A green puppet frog in profile calmly sips tea from a clear glass cup, a caption above and one below.",
        WIDE,
        (
            ("top", 100, "The pointed, true observation, said politely.", False),
            ("bottom", 44, "The innocent closer (classic: 'But that's none of my business.').", False),
        ),
        ("a green puppet frog in profile", "a clear glass cup of tea at its lips", "the polite closer"),
        ("quiet judgment", "hypocrisy", "just saying", "passive aggressive"),
        family="work",
    ),
    _painted(
        "disaster_girl",
        "The girl and the burning house",
        "Quietly pleased with the chaos you just caused.",
        "A little girl in the foreground turns to the viewer with a knowing smirk while a house burns behind her.",
        WIDE,
        (
            ("top", 60, "The setup: what was just done.", False),
            ("bottom", 60, "The result, or who she is.", True),
        ),
        ("a smirking girl in front", "a burning house behind", "captions"),
        ("caused the outage", "chaos", "Friday deploy"),
        family="work",
    ),
    _painted(
        "draw_25",
        "Do it or draw 25",
        "Someone would take any penalty rather than do one small, reasonable thing.",
        "Two panels: a playing card that says to do something or draw 25; then a player holding an enormous fan of cards.",
        WIDE,
        (
            ("card", 50, "On the card: the small thing to do, followed by 'or draw 25'.", False),
            ("player", 32, "Label on the player who drew 25 (the punchline).", False),
        ),
        ("a card with a choice", "a player with a huge hand of cards", "a label on the player"),
        ("stubborn", "refuses to", "write the docs"),
        family="work",
    ),
    _painted(
        "pointing_at_screen",
        "Pointing at the screen",
        "Spotting the thing you know, with far too much excitement.",
        "A man in a 1960s living-room chair sits up and points at the television, a drink in his other hand.",
        WIDE,
        (("top", 90, "What was just recognized, and by whom.", False),),
        ("a man half out of his chair", "one arm pointing at the screen", "a caption"),
        ("recognition", "that is my tool", "name drop"),
        family="work",
    ),
)
_EVERY = (*(_looks(f) for f in _CATALOG), *_LATER, *_NEWEST, *_WORK)

# What code draws, and what only GPT paints (every format with someone in it).
FORMATS = tuple(f for f in _EVERY if f.family in CODE_FAMILIES)
PAINT_ONLY = tuple(replace(f, paint_only=True) for f in _EVERY if f.family not in CODE_FAMILIES)
ALL_FORMATS = (*FORMATS, *PAINT_ONLY)

BY_ID = {f.id: f for f in ALL_FORMATS}


def paint_name(fmt: MemeFormat, *, named: bool = True) -> str:
    """The format's name for a painting brief. ``named`` gives the name the internet knows the meme by (the scene
    bible's ``internet_name``), which is what lets the painter recognize it. Without it (a description-only brief) the
    catalog's own name is used, with its note naming the original meme and a leading "The" left out
    ("Nope / Yep (the Drake format)" -> "Nope / Yep")."""
    scene = scenes.scene_for(fmt.id)
    if named and scene is not None:
        return scene.internet_name
    name = re.sub(r"\s*\([^)]*\bformat\)", "", fmt.name).strip()
    return re.sub(r"^the\s+", "", name, flags=re.IGNORECASE)


def get_format(format_id: str) -> MemeFormat | None:
    return BY_ID.get(format_id.strip())


def menu(only: str | None = None, *, painted: bool = False) -> str:
    """The format menu for the ideation prompt (famous formats by name).

    ``painted`` (the meme will be painted by GPT) adds every format with people in it; without it the room only pitches
    what code draws: joke charts and artifacts."""
    lines = []
    pool = ALL_FORMATS if painted else FORMATS
    for family, label in FAMILIES.items():
        formats = [f for f in pool if f.family == family and (only is None or f.id == only)]
        if not formats:
            continue
        lines.append(f"### {label} (`{family}`)")
        for f in formats:
            slots = ", ".join(f"{s.name}{'?' if s.optional else ''} (<= {s.max_chars} chars)" for s in f.slots)
            data = f" Chart data: {f.data}" if f.data else ""
            fits = f" Fits: {', '.join(f.fit_tags)}." if f.fit_tags else ""
            made = " (painted)" if f.paint_only else ""
            craft = scenes.writers(f.id)
            lines.append(f"- `{f.id}`: **{f.name}**. Use for: {f.when_to_use}{fits} Text slots: {slots}.{data}{made}{craft}")
        lines.append("")
    return "\n".join(lines).strip()


def build_spec(fmt: MemeFormat) -> str:
    """Everything the edit call needs to change a code-drawn meme."""
    width, height = fmt.size
    lines = [f"Format `{fmt.id}`: {fmt.name}", f"Looks like: {fmt.recognizable}", f"Canvas: {width}x{height}."]
    scene = scenes.scene_for(fmt.id)
    if scene is not None:
        lines += [f"Why it works: {scene.why_it_works}", f"You may change {scene.may_change}; always keep {scene.must_keep}."]
    lines += ["", "Text slots:"]
    for s in fmt.slots:
        size = f", box {s.box[2]}x{s.box[3]}px" if s.box[2] else ""
        lines.append(f"- `{s.name}`{' (optional)' if s.optional else ''}: {s.hint} At most {s.max_chars} characters{size}.")
    lines += ["", f"Chart data: {fmt.data}" if fmt.data else "No chart data: return an empty `data` list."]
    return "\n".join(lines)
