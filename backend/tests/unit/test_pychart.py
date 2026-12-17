"""Python chart maker: an illustrative chart drawn by Python code Claude writes (only while example code may run)."""

from __future__ import annotations

import asyncio
import io
import os
from pathlib import Path
from typing import Any

import pytest
from PIL import Image
from pydantic import BaseModel

from inferno_ghostwriter.codecheck import PACKAGES
from inferno_ghostwriter.config import Settings
from inferno_ghostwriter.demo import CHART_CODE, FakeLLM
from inferno_ghostwriter.images import ImageProviderError
from inferno_ghostwriter.images.palettes import scheme
from inferno_ghostwriter.images.pychart import (
    FIX_TASK,
    PROVIDER,
    TASK,
    ChartCode,
    PythonChart,
    available,
    check,
    code_hash,
    data_problems,
    fit_canvas,
    load_spec,
    preamble,
    runnable,
    with_code,
)
from inferno_ghostwriter.sandbox import NoSandbox, Sandbox

SCHEME = scheme("inferno", "white")
CANVAS = (1600, 900)
BAD_IMPORT = "import pyecharts\n\nprint(1)"


def settings(allowed: bool = True) -> Settings:
    return Settings(_env_file=None, allow_code_execution=allowed)  # type: ignore[call-arg]


def maker(sandbox: Sandbox | None, llm: FakeLLM | None = None, *, allowed: bool = True) -> PythonChart:
    return PythonChart(llm or FakeLLM(), settings(allowed), lambda: sandbox)


def draw(chart: PythonChart) -> Any:
    return asyncio.run(
        chart.draw(title="Where the time goes", purpose="Cleaning dominates", idea="Bars per step", scheme=SCHEME, canvas=CANVAS)
    )


class ScriptedLLM(FakeLLM):
    """Returns the given scripts in order for ``ChartCode`` calls (the last one repeats)."""

    def __init__(self, *codes: str) -> None:
        super().__init__()
        self.codes = list(codes)

    async def structured(self, **kwargs: Any) -> Any:
        made: BaseModel = await super().structured(**kwargs)
        if isinstance(made, ChartCode):
            made.code = self.codes.pop(0) if len(self.codes) > 1 else self.codes[0]
        return made


def size(png: bytes) -> tuple[int, int]:
    with Image.open(io.BytesIO(png)) as image:
        return image.size


def test_the_chart_is_drawn_from_claudes_code_with_the_preamble_in_front() -> None:
    llm, sandbox = FakeLLM(), NoSandbox()
    drawn = draw(maker(sandbox, llm))
    assert [c["task"] for c in llm.calls] == [TASK] and llm.calls[0]["schema"] == "ChartCode"
    prompt = llm.calls[0]["prompt"]
    assert "Bars per step" in prompt and "1600" in prompt and SCHEME.bg in prompt and "$" not in prompt.replace("$dpi", "")
    assert sandbox.calls == [runnable(CHART_CODE, SCHEME, CANVAS)]
    assert sandbox.calls[0].startswith(preamble(CHART_CODE, SCHEME, CANVAS)) and sandbox.calls[0].rstrip().endswith(CHART_CODE.rstrip())
    assert drawn.provider == PROVIDER and drawn.data_origin == "illustrative"
    assert (drawn.width, drawn.height) == CANVAS == size(drawn.png)  # NoSandbox's 1200x720 stand-in is fitted to the canvas
    assert drawn.caption.endswith("(illustrative data)") and drawn.alt.startswith("Bar chart")
    spec = load_spec(drawn.spec)
    assert spec["code"] == CHART_CODE and spec["library"] == "matplotlib" and spec["form"] == "bar chart"
    assert spec["code_hash"] == code_hash(CHART_CODE)


def test_the_preamble_sets_the_canvas_colours_and_house_style() -> None:
    text = preamble(CHART_CODE, SCHEME, (1200, 1200))
    assert "WIDTH_PX, HEIGHT_PX, DPI = 1200, 1200, 200" in text and "OUTPUT_PATH = 'chart.png'" in text
    assert f"SURFACE = {SCHEME.bg!r}" in text and SCHEME.chart_colors[0] in text
    assert "Inter-Regular.ttf" in text and "rcParams" in text
    assert check(runnable(CHART_CODE, SCHEME, CANVAS)) == []
    plotly = "import plotly.graph_objects as go\nfig = go.Figure()\nfig.write_image(OUTPUT_PATH)"
    assert "rcParams" not in preamble(plotly, SCHEME, CANVAS)  # no Matplotlib install for a Plotly chart


def test_a_refused_script_gets_one_repair_round_and_then_errors() -> None:
    llm, sandbox = ScriptedLLM(BAD_IMPORT), NoSandbox()
    with pytest.raises(ImageProviderError, match="refused: `pyecharts` is not an allowed library"):
        draw(maker(sandbox, llm))
    assert [c["task"] for c in llm.calls] == [TASK, FIX_TASK]
    assert "pyecharts" in llm.calls[1]["prompt"] and "refused before it ran" in llm.calls[1]["prompt"]
    assert sandbox.calls == []  # nothing ran


def test_a_refused_script_that_is_repaired_is_drawn() -> None:
    llm, sandbox = ScriptedLLM(BAD_IMPORT, CHART_CODE), NoSandbox()
    drawn = draw(maker(sandbox, llm))
    assert [c["task"] for c in llm.calls] == [TASK, FIX_TASK] and load_spec(drawn.spec)["code"] == CHART_CODE


def test_a_failed_run_gets_one_repair_round() -> None:
    llm, sandbox = FakeLLM(), NoSandbox(fail_first=1)
    drawn = draw(maker(sandbox, llm))
    assert [c["task"] for c in llm.calls] == [TASK, FIX_TASK] and "NameError" in llm.calls[1]["prompt"]
    assert len(sandbox.calls) == 2 and drawn.provider == PROVIDER
    with pytest.raises(ImageProviderError, match="did not draw a chart: NameError"):
        draw(maker(NoSandbox(fail_first=2)))


def test_loading_data_is_refused_because_the_chart_is_illustrative() -> None:
    code = "import pandas as pd\nimport seaborn as sns\ndf = pd.read_csv('x.csv')\ntips = sns.load_dataset('tips')\nimport requests"
    found = data_problems(code)
    assert any("read_csv" in p for p in found) and any("load_dataset" in p for p in found) and any("requests" in p for p in found)
    assert data_problems(CHART_CODE) == []


def test_code_execution_off_is_a_clear_error_with_no_model_call() -> None:
    assert available(settings(True)) and not available(settings(False))
    for chart in (maker(NoSandbox(), allowed=False), maker(None)):
        llm = chart.llm
        assert isinstance(llm, FakeLLM)
        with pytest.raises(ImageProviderError, match="Run example code"):
            draw(chart)
        assert llm.calls == [] and not chart.can_run()


def test_rerun_runs_the_stored_code_with_no_model_call_in_new_colours_and_shape() -> None:
    llm, sandbox = FakeLLM(), NoSandbox()
    chart = maker(sandbox, llm)
    first = draw(chart)
    dark = scheme("viridis", "near_black")
    again = asyncio.run(chart.rerun(first.spec, dark, (1200, 1200)))
    assert len(llm.calls) == 1 and sandbox.calls[-1] == runnable(CHART_CODE, dark, (1200, 1200))
    assert (again.width, again.height) == (1200, 1200) and again.data_origin == "illustrative"
    assert load_spec(again.spec) | {"versions": {}} == load_spec(first.spec) | {"versions": {}}  # the caption is not doubled


def test_a_hand_edit_is_checked_before_it_runs() -> None:
    sandbox = NoSandbox()
    chart = maker(sandbox)
    spec = with_code(draw(chart).spec, "```python\n" + BAD_IMPORT + "\n```")
    assert load_spec(spec)["code"] == BAD_IMPORT and load_spec(spec)["code_hash"] == code_hash(BAD_IMPORT)
    runs = len(sandbox.calls)
    with pytest.raises(ImageProviderError, match="cannot run: `pyecharts`"):
        asyncio.run(chart.rerun(spec, SCHEME, CANVAS))
    assert len(sandbox.calls) == runs
    with pytest.raises(ImageProviderError, match="no Python code"):
        asyncio.run(chart.rerun("{}", SCHEME, CANVAS))


def test_edit_changes_the_stored_code_as_asked() -> None:
    llm = FakeLLM()
    chart = maker(NoSandbox(), llm)
    first = draw(chart)
    drawn = asyncio.run(chart.edit(first.spec, "Sort the bars", scheme=SCHEME, canvas=CANVAS))
    assert llm.calls[-1]["task"] == "chart code edit" and "Sort the bars" in llm.calls[-1]["prompt"]
    assert drawn.provider == PROVIDER


def test_fit_canvas_pads_and_shrinks_to_the_exact_canvas() -> None:
    for w, h in ((1200, 720), (3200, 1000), (1600, 900)):
        out = io.BytesIO()
        Image.new("RGB", (w, h), "#123456").save(out, format="PNG")
        png, width, height = fit_canvas(out.getvalue(), CANVAS, "#ffffff")
        assert (width, height) == CANVAS == size(png)


def test_the_plotting_add_ons_are_allowed() -> None:
    assert {"squarify", "upsetplot", "matplotlib_venn"} <= set(PACKAGES)
    assert check("import squarify\nimport upsetplot\nfrom matplotlib_venn import venn2") == []


@pytest.mark.skipif(not os.environ.get("GW_PYCHART_REAL"), reason="real uv run; set GW_PYCHART_REAL=1 (optionally =<output folder>)")
@pytest.mark.parametrize("name", ["pychart_sankey", "pychart_treemap"])  # Plotly + kaleido; Matplotlib + squarify + Inter
def test_a_real_chart_runs_end_to_end(name: str) -> None:
    import shutil

    from inferno_ghostwriter.sandbox import LocalSandbox

    uv = shutil.which("uv")
    assert uv, "uv is needed on PATH"
    code = (Path(__file__).parent.parent / "fixtures" / f"{name}.py").read_text(encoding="utf-8")
    drawn = draw(maker(LocalSandbox(uv), ScriptedLLM(code)))
    assert (drawn.width, drawn.height) == CANVAS and drawn.provider == PROVIDER
    folder = os.environ["GW_PYCHART_REAL"]
    if folder not in ("1", "true"):
        Path(folder, f"{name}.png").write_bytes(drawn.png)
