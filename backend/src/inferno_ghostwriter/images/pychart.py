"""Python chart maker: an Illustrative chart drawn by Python code Claude writes, for forms Vega-Lite does badly.

Vega-Lite draws most charts. A Sankey, treemap, ridgeline, UpSet plot, chord or network, violin, sunburst or calendar
heatmap is far easier in Python plotting code, so when the author has turned on *Run example code*
(``Settings.allow_code_execution``) an **illustrative** chart may be drawn by code instead:

- Claude writes a short script (``ChartCode``, ``prompts/image_chart_code.md``) with synthetic, realistic data made
  inline from a fixed seed. It never loads files, URLs or real datasets (``data_problems`` refuses them), so the
  picture's ``data_origin`` is always ``illustrative``.
- The script is checked (``codecheck.problems`` plus ``data_problems``) and run through the same guarded sandbox as a
  hands-on chart (``sandbox.py``). Unlike a hands-on chart the code is **not** put in the post: it only makes the picture.
- A script that fails the check gets one repair round quoting the problems; a script that fails to run gets one more
  quoting the error. Still failing raises :class:`ImageProviderError`.

**The house look is code.** The stored script is exactly what Claude wrote; at run time a short preamble
(:func:`preamble`) is put in front of it naming the canvas, the scheme's colours and the output file (``OUTPUT_PATH``,
``WIDTH_PX``, ``HEIGHT_PX``, ``DPI``, ``FIGSIZE``, ``COLORS``, ``FOCUS``, ``MUTED``, ``SURFACE``, ``INK``, ``GRID``,
``FONT_FAMILY``) and, for Matplotlib and seaborn, registering the bundled Inter font and the house rcParams. So a
:meth:`PythonChart.rerun` with another scheme or canvas recolours and resizes the same code with no model call.

**Output.** The script saves its one figure to ``OUTPUT_PATH`` (``chart.png`` in the sandbox's scratch folder); the
sandbox keeps a picture the code saved itself over one its shim caught from ``plt.show()``/``fig.show()``. The PNG is
then fitted to the exact canvas (scaled down if needed and padded with the surface colour), see :func:`fit_canvas`.
"""

from __future__ import annotations

import ast
import hashlib
import io
import json
import logging
from collections.abc import Callable
from pathlib import Path
from typing import Any, Literal

from PIL import Image
from pydantic import BaseModel, Field

from inferno_ghostwriter.codecheck import imports, problems
from inferno_ghostwriter.config import Settings
from inferno_ghostwriter.images.base import Drawn, ImageProviderError
from inferno_ghostwriter.images.palettes import Scheme
from inferno_ghostwriter.llm import LLM, LLMError, SystemBlock
from inferno_ghostwriter.llm.base import UsageSink
from inferno_ghostwriter.prompts import render
from inferno_ghostwriter.sandbox import RunResult, Sandbox

log = logging.getLogger(__name__)

PROVIDER = "python-chart"
TASK = "chart code"
FIX_TASK = "chart code fix"
EDIT_TASK = "chart code edit"
OUTPUT_FILE = "chart.png"
DPI = 200
DEFAULT_CANVAS = (1600, 900)
MAX_TOKENS = 16000
FONT_DIR = Path(__file__).resolve().parent / "memes" / "fonts"
FONT_FILES = ("Inter-Regular.ttf", "Inter-Bold.ttf")
LIBRARIES = ("matplotlib", "seaborn", "plotly")
LABELS = {"matplotlib": "Matplotlib", "seaborn": "seaborn", "plotly": "Plotly"}
# Calls that read data from somewhere: an illustrative chart makes its numbers inline instead.
LOADING_CALLS = {
    "open", "read_csv", "read_excel", "read_json", "read_parquet", "read_sql", "read_html", "read_table", "read_feather",
    "read_pickle", "read_clipboard", "load_dataset", "get_dataset_names", "urlopen", "urlretrieve", "loadtxt", "genfromtxt",
    "fromfile", "load",
}  # fmt: skip
LOADING_PREFIXES = ("fetch_",)  # scikit-learn's downloaders
LOADING_IMPORTS = {"requests", "urllib", "http", "vega_datasets", "ftplib", "webbrowser"}

SYSTEM = [
    SystemBlock(
        "You write short, correct Python plotting scripts that draw one clean, editorial chart for a technical blog, "
        "from synthetic data you make inline. You follow the house style exactly."
    )
]

# What the Source dialog can tell the author about the names the code may use (they are set before it runs).
SOURCE_HINT = (
    "Python that draws this illustrative chart. Before it runs, the app sets OUTPUT_PATH, WIDTH_PX, HEIGHT_PX, DPI, "
    "FIGSIZE, COLORS (strongest first), FOCUS, MUTED, SURFACE, INK, GRID and FONT_FAMILY from the post's colours; "
    "save the figure to OUTPUT_PATH. Only synthetic data made in the code: no files, URLs or datasets."
)


class ChartCode(BaseModel):
    """A Python script that draws one illustrative chart (see ``images/pychart.py``)."""

    code: str = Field(
        description="The complete Python script, no Markdown fences. Uses the preset names (OUTPUT_PATH, FIGSIZE, DPI, COLORS, "
        "FOCUS, MUTED, SURFACE, INK, GRID, FONT_FAMILY, WIDTH_PX, HEIGHT_PX) without defining them, makes its data inline "
        "from a fixed seed, and ends by saving the one figure to OUTPUT_PATH."
    )
    library: Literal["matplotlib", "seaborn", "plotly"] = Field(description="The plotting library the script draws with.")
    form: str = Field(description="The chart form in a few words, for example 'sankey', 'treemap', 'ridgeline', 'upset plot'.")
    data_is_illustrative: bool = Field(True, description="Always true: the values are made up to show the idea.")
    alt: str = Field(description="Alt text: what the chart shows, for a reader who cannot see it.")
    caption: str = Field(description="Caption in the author's style, without the credit; never name a dataset or source.")


def available(settings: Settings) -> bool:
    """Whether the Python chart maker may be offered: only while the author lets example code run."""
    return bool(settings.allow_code_execution)


def code_hash(code: str) -> str:
    return hashlib.sha256(code.strip().encode()).hexdigest()[:16]


def strip_fences(code: str) -> str:
    code = code.strip("\n")
    if code.lstrip().startswith("```"):
        code = "\n".join(line for line in code.splitlines() if not line.strip().startswith("```"))
    return code.strip("\n")


def library_of(code: str, fallback: str = "matplotlib") -> str:
    found = imports(code)
    return next((name for name in ("plotly", "seaborn", "matplotlib") if name in found), fallback)


def data_problems(code: str) -> list[str]:
    """Why a script is not an illustrative chart: it reads data from a file, a URL or a dataset ([] when it makes its own)."""
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return []  # codecheck.problems reports it
    out: list[str] = []
    for name in sorted(imports(code) & LOADING_IMPORTS):
        out.append(f"`{name}` loads data from outside; make the numbers in the code instead")
    seen: set[str] = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        name = node.func.id if isinstance(node.func, ast.Name) else node.func.attr if isinstance(node.func, ast.Attribute) else ""
        if (name in LOADING_CALLS or name.startswith(LOADING_PREFIXES)) and name not in seen:
            seen.add(name)
            out.append(f"`{name}()` reads data from a file or the internet; make synthetic data inline instead")
    return out


def check(code: str) -> list[str]:
    """Every problem that stops a script from being run (codecheck's rules plus the illustrative-data rule)."""
    found = problems(code)
    return found + [p for p in data_problems(code) if p not in found]


def palette_for(scheme: Scheme) -> tuple[list[str], str]:
    """The chart colours strongest first, and a muted colour for context marks."""
    colors = list(dict.fromkeys(scheme.chart_colors)) or list(scheme.ramp)
    return colors, scheme.muted


def preamble(code: str, scheme: Scheme, canvas: tuple[int, int]) -> str:
    """The lines run before the model's code: the canvas, the colours, the output file and (for Matplotlib) the house style."""
    width, height = canvas
    colors, muted = palette_for(scheme)
    lines = [
        "# Set by Inferno Ghostwriter before the chart code runs.",
        f"OUTPUT_PATH = {OUTPUT_FILE!r}",
        f"WIDTH_PX, HEIGHT_PX, DPI = {width}, {height}, {DPI}",
        "FIGSIZE = (WIDTH_PX / DPI, HEIGHT_PX / DPI)",
        f"COLORS = {colors!r}",
        "FOCUS = COLORS[0]",
        f"MUTED = {muted!r}",
        f"SURFACE = {scheme.bg!r}",
        f"INK = {scheme.ink!r}",
        f"GRID = {scheme.line!r}",
        "FONT_FAMILY = 'Inter'",
    ]
    found = imports(code)
    if "matplotlib" in found or "seaborn" in found:
        fonts = [str(FONT_DIR / name).replace("\\", "/") for name in FONT_FILES if (FONT_DIR / name).exists()]
        lines += [
            "import matplotlib as _mpl",
            "_mpl.use('Agg')",
            "from matplotlib import font_manager as _fm",
            f"for _font in {fonts!r}:",
            "    try:",
            "        _fm.fontManager.addfont(_font)",
            "    except Exception:",
            "        pass",
            "_mpl.rcParams.update({",
            "    'figure.figsize': FIGSIZE, 'figure.dpi': DPI, 'savefig.dpi': DPI,",
            "    'figure.facecolor': SURFACE, 'axes.facecolor': SURFACE, 'savefig.facecolor': SURFACE,",
            "    'font.family': 'sans-serif', 'font.sans-serif': [FONT_FAMILY, 'DejaVu Sans'],",
            "    'font.size': 9, 'axes.titlesize': 11, 'axes.titleweight': 'bold', 'axes.titlelocation': 'left',",
            "    'axes.labelsize': 9, 'xtick.labelsize': 8.5, 'ytick.labelsize': 8.5, 'legend.fontsize': 8.5,",
            "    'text.color': INK, 'axes.labelcolor': INK, 'xtick.color': INK, 'ytick.color': INK,",
            "    'axes.edgecolor': GRID, 'grid.color': GRID, 'grid.linewidth': 0.6, 'axes.grid': False,",
            "    'axes.spines.top': False, 'axes.spines.right': False, 'legend.frameon': False,",
            "    'axes.prop_cycle': _mpl.cycler(color=COLORS),",
            "})",
        ]
    return "\n".join(lines) + "\n\n"


def runnable(code: str, scheme: Scheme, canvas: tuple[int, int]) -> str:
    """The script the sandbox runs: the preamble, then the model's code exactly as written."""
    return preamble(code, scheme, canvas) + code.strip("\n") + "\n"


def fit_canvas(png: bytes, canvas: tuple[int, int], surface: str) -> tuple[bytes, int, int]:
    """Make the picture exactly the canvas: scaled down to fit when larger, centred on the surface colour when smaller."""
    width, height = canvas
    with Image.open(io.BytesIO(png)) as opened:
        opened.load()
        if opened.size == (width, height):
            return png, width, height
        image = opened.convert("RGB")
    scale = min(width / image.width, height / image.height)
    if scale < 1 or (image.width < width * 0.9 and image.height < height * 0.9):
        image = image.resize((max(1, round(image.width * scale)), max(1, round(image.height * scale))), Image.Resampling.LANCZOS)
    board = Image.new("RGB", (width, height), surface)
    board.paste(image, ((width - image.width) // 2, (height - image.height) // 2))
    out = io.BytesIO()
    board.save(out, format="PNG")
    return out.getvalue(), width, height


def load_spec(spec: str | dict[str, Any] | None) -> dict[str, Any]:
    if isinstance(spec, dict):
        return dict(spec)
    try:
        data = json.loads(spec or "")
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def dump_spec(code: str, *, library: str, form: str, alt: str = "", caption: str = "", versions: dict[str, str] | None = None) -> str:
    return json.dumps(
        {
            "code": code,
            "library": library,
            "form": form,
            "code_hash": code_hash(code),
            "alt": alt,
            "caption": caption,
            "versions": versions or {},
        },
        separators=(",", ":"),
    )


def with_code(spec: str | dict[str, Any], code: str) -> str:
    """The same chart with the author's hand-edited code (for the Source dialog; run it with :meth:`PythonChart.rerun`)."""
    data = load_spec(spec)
    code = strip_fences(code)
    return dump_spec(
        code,
        library=library_of(code, data.get("library") or "matplotlib"),
        form=data.get("form", ""),
        alt=data.get("alt", ""),
        caption=data.get("caption", ""),
        versions=data.get("versions"),
    )


def illustrative_caption(caption: str) -> str:
    """The caption with the Illustrative-data label, never naming a source (the same rule as every illustrative chart)."""
    from inferno_ghostwriter.images.body import clean_chart_caption  # lazy: body wires this module in

    return clean_chart_caption(caption, True)


def _last_line(error: str) -> str:
    return (error.strip().splitlines() or ["it did not finish"])[-1][:300]


class PythonChart:
    """Draws an illustrative chart from Python code Claude writes; ``sandbox`` is read each call (the author may switch
    *Run example code* on later), so ``None`` means code may not run."""

    def __init__(self, llm: LLM, settings: Settings, sandbox: Callable[[], Sandbox | None]) -> None:
        self.llm = llm
        self.settings = settings
        self._sandbox = sandbox

    def can_run(self) -> bool:
        return available(self.settings) and self._sandbox() is not None

    def _require(self) -> Sandbox:
        sandbox = self._sandbox() if available(self.settings) else None
        if sandbox is None:
            raise ImageProviderError(
                "Drawing a chart with Python needs “Run example code”, which is off. Turn it on in Settings, or draw it "
                "as a Vega-Lite chart."
            )
        return sandbox

    async def draw(
        self,
        *,
        title: str,
        purpose: str,
        idea: str,
        scheme: Scheme,
        canvas: tuple[int, int] = DEFAULT_CANVAS,
        detail: str = "",
        form: str = "",
        context: str = "",
        note: str = "",
        system: list[SystemBlock] | None = None,
        usage: UsageSink | None = None,
    ) -> Drawn:
        """Ask Claude for the script, check it, run it and return the chart (one repair for a refused script, one for a
        failed run)."""
        sandbox = self._require()
        colors, muted = palette_for(scheme)
        prompt = render(
            "image_chart_code",
            title=title or "(untitled post)",
            purpose=purpose or "a chart that makes the point of this passage",
            idea=idea.strip() or "(none: choose the chart that makes the point)",
            detail=detail.strip() or "(none)",
            form=form.strip() or "the form that makes the point clearest (Vega-Lite was not a good fit)",
            palette=", ".join(colors),
            muted=muted,
            surface=scheme.bg,
            ink=scheme.ink,
            tone="dark" if scheme.dark else "light",
            width=canvas[0],
            height=canvas[1],
            dpi=DPI,
            context=context.strip() or "(none)",
            note=f"\nThe author's direction for this chart: {note.strip()}\n" if note.strip() else "",
        )
        blocks = system or SYSTEM
        made = await self._ask(TASK, blocks, prompt, usage)
        return await self._check_and_run(made, sandbox, scheme, canvas, blocks, usage)

    async def edit(
        self,
        spec: str | dict[str, Any],
        instruction: str,
        *,
        scheme: Scheme,
        canvas: tuple[int, int] = DEFAULT_CANVAS,
        system: list[SystemBlock] | None = None,
        usage: UsageSink | None = None,
    ) -> Drawn:
        """Change the stored script as the author asks and run it (the same checks and repairs as a new chart)."""
        sandbox = self._require()
        current = self._stored(spec)
        blocks = system or SYSTEM
        made = await self._ask(
            EDIT_TASK, blocks, self._fix_prompt(current, problem="(it ran; the author wants a change)", instruction=instruction), usage
        )
        return await self._check_and_run(made, sandbox, scheme, canvas, blocks, usage)

    async def rerun(self, spec: str | dict[str, Any], scheme: Scheme, canvas: tuple[int, int] = DEFAULT_CANVAS) -> Drawn:
        """Run the stored (or hand-edited) script again with no model call: a new scheme or canvas recolours and resizes it."""
        sandbox = self._require()
        made = self._stored(spec)
        issues = check(made.code)
        if issues:
            raise ImageProviderError("This chart code cannot run: " + "; ".join(issues))
        result = await sandbox.run(runnable(made.code, scheme, canvas))
        if not (result.ok and result.png):
            raise ImageProviderError("The chart code did not draw a chart: " + _last_line(result.error))
        return self._drawn(made, result, scheme, canvas)

    def _stored(self, spec: str | dict[str, Any]) -> ChartCode:
        data = load_spec(spec)
        code = strip_fences(str(data.get("code") or ""))
        if not code.strip():
            raise ImageProviderError("This chart has no Python code to run.")
        library = library_of(code, str(data.get("library") or "matplotlib"))
        return ChartCode(
            code=code,
            library=library if library in LIBRARIES else "matplotlib",  # type: ignore[arg-type]
            form=str(data.get("form") or ""),
            alt=str(data.get("alt") or ""),
            caption=str(data.get("caption") or ""),
        )

    async def _ask(self, task: str, system: list[SystemBlock], prompt: str, usage: UsageSink | None) -> ChartCode:
        try:
            made = await self.llm.structured(
                task=task, system=system, prompt=prompt, schema=ChartCode, effort=self.settings.effort_images,
                max_tokens=MAX_TOKENS, usage=usage,
            )  # fmt: skip
        except LLMError as exc:
            raise ImageProviderError(f"Claude could not write the chart code: {exc}") from exc
        made.code = strip_fences(made.code)
        if not made.code.strip():
            raise ImageProviderError("Claude returned no chart code.")
        return made

    def _fix_prompt(self, made: ChartCode, *, problem: str, instruction: str = "") -> str:
        return render(
            "image_chart_code_fix",
            code=made.code,
            form=made.form or "(not named)",
            problem=problem.strip()[-1800:],
            instruction=instruction.strip() or "Fix every problem. Keep everything else the same.",
            alt=made.alt,
            caption=made.caption,
        )

    async def _check_and_run(
        self, made: ChartCode, sandbox: Sandbox, scheme: Scheme, canvas: tuple[int, int], system: list[SystemBlock], usage: UsageSink | None
    ) -> Drawn:
        issues = check(made.code)
        if issues:
            made = await self._ask(
                FIX_TASK,
                system,
                self._fix_prompt(made, problem="The code was refused before it ran:\n" + "\n".join(f"- {i}" for i in issues)),
                usage,
            )
            issues = check(made.code)
            if issues:
                raise ImageProviderError("The chart code was refused: " + "; ".join(issues))
        result = await sandbox.run(runnable(made.code, scheme, canvas))
        if not (result.ok and result.png):
            log.info("Python chart failed, asking for one repair: %s", _last_line(result.error))
            made = await self._ask(FIX_TASK, system, self._fix_prompt(made, problem="The code failed when it ran:\n" + result.error), usage)
            issues = check(made.code)
            if issues:
                raise ImageProviderError("The chart code was refused: " + "; ".join(issues))
            result = await sandbox.run(runnable(made.code, scheme, canvas))
            if not (result.ok and result.png):
                raise ImageProviderError("The chart code did not draw a chart: " + _last_line(result.error))
        return self._drawn(made, result, scheme, canvas)

    def _drawn(self, made: ChartCode, result: RunResult, scheme: Scheme, canvas: tuple[int, int]) -> Drawn:
        assert result.png is not None
        png, width, height = fit_canvas(result.png, canvas, scheme.bg)
        library = library_of(made.code, made.library)
        caption = illustrative_caption(made.caption)
        spec = dump_spec(made.code, library=library, form=made.form, alt=made.alt, caption=caption, versions=result.versions)
        return Drawn(
            png, width, height, PROVIDER, spec,
            alt=made.alt or "An illustrative chart", caption=caption, data_origin="illustrative",
        )  # fmt: skip
