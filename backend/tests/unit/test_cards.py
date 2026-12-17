from __future__ import annotations

import functools
import io

import pytest
from PIL import Image

from inferno_ghostwriter.images.cards import (
    SAMPLE_POST,
    SAMPLES,
    CardCallout,
    CardDesign,
    CardSpec,
    PromptBlock,
    blocks_menu,
    card_kind,
    card_prompt,
    demo_payload,
    from_block,
    layout_card,
    nearby_blocks,
    problems,
    render_card,
    sample,
)
from inferno_ghostwriter.images.cards.render import MIN_TEXT
from inferno_ghostwriter.images.codeblocks import CodeBlock, code_blocks
from inferno_ghostwriter.images.diagrams.board import Colors
from inferno_ghostwriter.images.palettes import _lab, colors_in, from_id, mix

SCHEMES = ["inferno:white", "viridis:light_gray", "magma:near_black"]
ASPECTS = {"16:9": (1600, 900), "3:2": (1500, 1000), "1:1": (1200, 1200), "4:5": (1200, 1500)}

LONG_LINE = "    result = pipeline.fit_transform(training_frame[feature_columns], training_frame[target_column], sample_weight=weights)"


def _scheme(scheme_id: str):  # type: ignore[no-untyped-def]
    sch = from_id(scheme_id)
    assert sch is not None
    return sch


def _inside(box: tuple[float, float, float, float], outer: tuple[float, float, float, float]) -> bool:
    x, y, w, h = box
    ox, oy, ow, oh = outer
    return x >= ox - 1 and y >= oy - 1 and x + w <= ox + ow + 1 and y + h <= oy + oh + 1


# -- drawing -----------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("aspect", sorted(ASPECTS))
@pytest.mark.parametrize("scheme_id", SCHEMES)
@pytest.mark.parametrize("kind", sorted(SAMPLES))
def test_every_card_renders_in_every_scheme_and_shape(kind: str, scheme_id: str, aspect: str) -> None:
    png, width, height = render_card(SAMPLES[kind], _scheme(scheme_id), aspect, credit="@author")
    assert (width, height) == ASPECTS[aspect]
    with Image.open(io.BytesIO(png)) as img:
        assert img.size == ASPECTS[aspect]


def _check_layout(spec: CardSpec, scheme_id: str, aspect: str) -> None:
    layout = layout_card(spec, _scheme(scheme_id), aspect, credit="@author")
    svg = layout.svg()
    width, height = ASPECTS[aspect]
    canvas = (0.0, 0.0, float(width), float(height))
    assert _inside(layout.window, canvas)
    wx, wy, ww, wh = layout.window
    body = (wx, wy, ww, wh)
    assert layout.rows
    for row in layout.rows:
        assert _inside(row.box, body), (spec.card, aspect, row.box, layout.window)
    for box in layout.callouts:
        assert _inside(box, canvas), (spec.card, aspect, box)
    for placed in layout.board.placed:
        _x, _y, w, h = placed.box
        assert placed.fitted.width <= w + 1 and placed.fitted.height <= h + 1, placed.text
        assert _inside(placed.box, canvas), placed.text
    # The code is never set below the floor (20 px at 1600 wide).
    assert layout.size >= MIN_TEXT * width / 1600 - 1
    assert svg.startswith("<svg") and "@author" in svg


@pytest.mark.parametrize("aspect", sorted(ASPECTS))
@pytest.mark.parametrize("scheme_id", SCHEMES)
@pytest.mark.parametrize("kind", sorted(SAMPLES))
def test_text_stays_inside_the_window_and_the_canvas(kind: str, scheme_id: str, aspect: str) -> None:
    _check_layout(SAMPLES[kind], scheme_id, aspect)


def _long_code() -> CardSpec:
    lines = [f"step_{i} = transform_{i}(frame, window={i}, min_periods={i + 1})" for i in range(1, 24)] + [LONG_LINE]
    return CardSpec(
        card="code",
        title="pipeline.py",
        language="python",
        lines=lines,
        highlights=[2, 24],
        callouts=[CardCallout(line=24, text="One call does the whole fit")],
    )


def _long_prompt() -> CardSpec:
    text = "\n".join(f"- Rule {i}: always explain the reasoning behind the answer in plain words before the code." for i in range(80))
    return CardSpec(
        card="prompt",
        title="System prompt",
        blocks=[PromptBlock(role="system", text=text)],
        callouts=[CardCallout(line=1, text="Eighty rules")],
    )


@pytest.mark.parametrize("aspect", sorted(ASPECTS))
def test_long_cards_wrap_or_leave_lines_out_instead_of_shrinking(aspect: str) -> None:
    for spec in (_long_code(), _long_prompt()):
        _check_layout(spec, "inferno:light_gray", aspect)
    layout = layout_card(_long_prompt(), _scheme("inferno:white"), aspect)
    assert layout.dropped > 0  # eighty long rules never fit: the rest is left out, not shrunk
    assert layout.size >= MIN_TEXT * ASPECTS[aspect][0] / 1600 - 1


def test_a_long_line_wraps_under_itself() -> None:
    spec = CardSpec(card="code", language="python", title="x.py", lines=["import pandas as pd", LONG_LINE * 2, "print(result)"])
    layout = layout_card(spec, _scheme("viridis:white"), "4:5")
    second = [r for r in layout.rows if r.line == 2]
    assert len(second) > 1 and second[0].first and not second[1].first
    assert second[1].box[0] == second[0].box[0]  # same text column; the continuation is indented by columns


@functools.cache
def _family(scheme_id: str) -> list[tuple[float, float, float]]:
    """Every colour a card may use: ramp stops and their mixes toward white, black, the surface, the ink and the card."""
    sch = _scheme(scheme_id)
    card = Colors(sch).card
    targets = ("#ffffff", "#000000", sch.bg, sch.ink, card, "#14101f")
    steps = [i / 20 for i in range(21)]
    anchors = [*sch.ramp, sch.bg, sch.ink, card, "#ffffff", "#000000", "#14101f", mix("#14101f", "#000000", 0.25)]
    family = {mix(a, b, t) for a in anchors for b in targets for t in steps}
    family |= {mix(sch.at(i / 40), b, t) for i in range(41) for b in targets for t in steps}
    return [_lab(f) for f in family]


@pytest.mark.parametrize("scheme_id", SCHEMES)
@pytest.mark.parametrize("kind", sorted(SAMPLES))
def test_only_scheme_colours_are_used(kind: str, scheme_id: str) -> None:
    labs = _family(scheme_id)
    for color in colors_in(layout_card(SAMPLES[kind], _scheme(scheme_id)).svg()):
        lab = _lab(color)
        nearest = min(sum((p - q) ** 2 for p, q in zip(lab, f, strict=True)) for f in labs) ** 0.5
        assert nearest < 4, (kind, scheme_id, color)


def test_another_ramp_recolours_the_code() -> None:
    inferno = colors_in(layout_card(SAMPLES["code"], _scheme("inferno:white")).svg())
    viridis = colors_in(layout_card(SAMPLES["code"], _scheme("viridis:white")).svg())
    assert inferno != viridis


def test_highlights_and_callouts_land_on_their_lines() -> None:
    spec = sample("code")
    layout = layout_card(spec, _scheme("inferno:white"), "16:9")
    svg = layout.svg()
    rows = {r.line: r for r in layout.rows if r.first}
    # Line 3 holds gap=7: its row's runs carry that text, and the band sits on that row.
    assert any("gap" in text for _x, text, _r in rows[3].runs)
    band_y = rows[3].box[1]
    assert f'y="{band_y:.1f}"' in svg
    assert len(layout.callouts) == len(spec.callouts)
    if layout.mode == "side":
        for box, callout in zip(layout.callouts, spec.callouts, strict=True):
            row = rows[callout.line]
            assert abs((box[1] + box[3] / 2) - (row.box[1] + row.box[3] / 2)) < 200
    # A highlight or callout that points past the lines is ignored, not drawn.
    stray = spec.model_copy(update={"highlights": [99], "callouts": [CardCallout(line=99, text="Nowhere")]})
    assert layout_card(stray, _scheme("inferno:white")).callouts == []


def test_terminal_prompts_and_output_are_styled_apart() -> None:
    layout = layout_card(SAMPLES["terminal"], _scheme("magma:near_black"))
    first = layout.rows[0]
    roles = [r for _x, _t, r in first.runs]
    assert roles[0] == "prompt" and "function" in roles
    assert all(r == "output" for _x, _t, r in layout.rows[3].runs)
    # No line numbers on a terminal.
    assert all(r.number == 0 for r in layout.rows)


def test_a_bash_block_without_prompts_gets_drawn_prompts() -> None:
    spec = from_block(CodeBlock("bash", "uv sync\n# then\nuv run pytest", 0, 0))
    layout = layout_card(spec, _scheme("inferno:white"))
    assert [r.runs[0][2] for r in layout.rows] == ["prompt", "comment", "prompt"]


# -- the check -----------------------------------------------------------------------------------------------------------


def test_the_samples_pass_the_check() -> None:
    for kind, spec in SAMPLES.items():
        assert problems(spec, SAMPLE_POST) == [], kind


def test_an_invented_or_edited_line_is_refused() -> None:
    spec = sample("code")
    spec.lines[5] = "        train, test = df.loc[train], df.loc[test]"
    found = problems(spec, SAMPLE_POST)
    assert found and "Line 6 is not in the post's code" in found[0]
    # Whitespace differences are not edits.
    ok = sample("code")
    ok.lines[0] = 'def  backtest(df, features, target="sales", folds=5):  '
    assert problems(ok, SAMPLE_POST) == []


def test_lines_must_come_from_one_block_in_order() -> None:
    spec = sample("code")
    spec.lines = [spec.lines[2], spec.lines[0], spec.lines[1]]
    assert any("one code block" in p for p in problems(spec, SAMPLE_POST))
    mixed = sample("code")
    mixed.lines = [*mixed.lines[:3], "$ uv run ruff check src tests"]
    assert any("one code block" in p for p in problems(mixed, SAMPLE_POST))


def test_an_elision_is_allowed_but_never_pointed_at() -> None:
    spec = sample("code")
    spec.lines = [*spec.lines[:3], "...", spec.lines[-1]]
    spec.highlights = [4]
    spec.callouts = [CardCallout(line=3, text="Fine"), CardCallout(line=4, text="Gap")]
    found = problems(spec, SAMPLE_POST)
    assert any("Highlight 4 points at the '...'" in p for p in found)
    assert any("'Gap' points at the '...'" in p for p in found)
    assert not any("Fine" in p for p in found)


def test_indexes_words_and_phrases_are_checked() -> None:
    spec = sample("code")
    spec.highlights = [0, 40]
    spec.callouts = [
        CardCallout(line=50, text="Past the end"),
        CardCallout(line=1, text="one two three four five six seven eight nine"),
        CardCallout(line=2, text="Wrong phrase", phrase="gap=7"),
    ]
    found = problems(spec, SAMPLE_POST)
    assert any("Highlight 0" in p for p in found) and any("Highlight 40" in p for p in found)
    assert any("Past the end" in p for p in found)
    assert any("more than 8 words" in p for p in found)
    assert any("'gap=7' is not on line 2" in p for p in found)


def test_prompt_text_must_be_in_the_post() -> None:
    spec = sample("prompt")
    assert problems(spec, SAMPLE_POST) == []
    spec.blocks[0].text = "You are a brilliant analyst. Be brief."
    assert any("Prompt block 1 is not in the post" in p for p in problems(spec, SAMPLE_POST))
    # A prompt quoted in a blockquote counts, and '...' may stand for a cut.
    post = "Here is mine:\n\n> You are a careful reviewer.\n> Quote the riskiest line.\n> Never guess."
    quoted = CardSpec(card="prompt", blocks=[PromptBlock(role="system", text="You are a careful reviewer.\n...\nNever guess.")])
    assert problems(quoted, post) == []
    marked = quoted.model_copy(update={"phrases": ["not in it"]})
    assert any("not in it" in p for p in problems(marked, post))


def test_limits_are_clipped_on_read() -> None:
    spec = CardSpec.model_validate(
        {
            "lines": [f"x = {i}" for i in range(40)],
            "highlights": [1, 2, 2, 3, 4, 5],
            "callouts": [{"line": 1, "text": "a"}] * 5,
            "phrases": ["a", "", "b", "c", "d", "e"],
        }
    )
    assert len(spec.lines) == 24 and spec.highlights == [1, 2, 3, 4] and len(spec.callouts) == 3 and len(spec.phrases) == 4
    design = CardDesign.model_validate({"card": spec.model_dump(), "caption": "x"})
    assert design.block == 0


# -- cards with no model call --------------------------------------------------------------------------------------------


def test_from_block_builds_sensible_cards() -> None:
    blocks = code_blocks(SAMPLE_POST)
    python, shell, prompt = (from_block(b) for b in blocks)
    assert python.card == "code" and python.language == "python" and python.title == "main.py"
    assert len(python.lines) == len(blocks[0].code.split("\n"))
    assert shell.card == "terminal" and shell.title == "bash" and shell.lines[0].startswith("$ uv run pytest")
    assert prompt.card == "prompt" and prompt.title == "System prompt" and prompt.blocks[0].role == "system"
    for spec in (python, shell, prompt):
        assert problems(spec, SAMPLE_POST) == [], spec.card


def test_from_block_cuts_long_blocks_and_reads_file_names_and_roles() -> None:
    code = "# etl/load.py\n" + "\n".join(f"value_{i} = {i}" for i in range(40))
    spec = from_block(CodeBlock("python", code, 0, 0))
    assert spec.title == "etl/load.py" and len(spec.lines) == 18 and spec.lines[-1] == "..."
    assert problems(spec, f"```python\n{code}\n```") == []
    chat = from_block(CodeBlock("text", "System: You are terse.\nUser: Summarize {doc}.\nAssistant: Sure.", 0, 0))
    assert chat.card == "prompt" and [b.role for b in chat.blocks] == ["system", "user", "assistant"]
    assert chat.blocks[1].text == "Summarize {doc}."
    assert card_kind(CodeBlock("text", "$ make build\nok", 0, 0)) == "terminal"
    assert card_kind(CodeBlock("text", "just some notes\nmore notes", 0, 0)) == "code"
    assert card_kind(CodeBlock("prompt", "Summarize this.", 0, 0)) == "prompt"
    assert card_kind(CodeBlock("powershell", "Get-ChildItem", 0, 0)) == "terminal"


# -- what Claude is shown ----------------------------------------------------------------------------------------------


def test_the_prompt_lists_nearby_blocks_and_the_demo_answers_from_the_first() -> None:
    near = nearby_blocks(SAMPLE_POST, "img1", limit=2)
    assert [b.language for b in near] == ["python", "bash"]
    menu = blocks_menu(near)
    assert '<block index="1" language="python"' in menu and "TimeSeriesSplit" in menu
    prompt = card_prompt(
        title="Backtests", purpose="show the code", idea="the backtest", detail="", blocks=near, context="Random folds leak."
    )
    assert "TimeSeriesSplit" in prompt and "$code_blocks" not in prompt and "$context" not in prompt
    answer = CardDesign.model_validate(demo_payload(prompt))
    assert answer.block == 1 and answer.card.card == "code"
    assert problems(answer.card, SAMPLE_POST) == []
    assert "no fenced code blocks" in blocks_menu([])
    fallback = CardDesign.model_validate(demo_payload("no blocks here"))
    assert fallback.card.card == "code"


def test_the_fake_llm_answers_card_designs() -> None:
    from inferno_ghostwriter.demo import _structured_payload

    payload = _structured_payload(
        "CardDesign", card_prompt(title="t", purpose="p", idea="i", detail="", blocks=code_blocks(SAMPLE_POST), context="")
    )
    assert CardDesign.model_validate(payload).card.lines
