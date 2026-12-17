"""In-body images designed as one presentation slide: Claude lays it out, code checks it, draws it and builds a .pptx.

See ``spec.py`` (what Claude fills), ``archetypes.py`` (named layouts: Claude fills the words, code places the boxes),
``render.py`` (the picture), ``slop.py`` (the free anti-slop check), ``deck.py`` (the PowerPoint file) and ``icons.py``
(the icon set). ``docs/images.md#slides`` explains the whole path.
"""

from __future__ import annotations

from inferno_ghostwriter.images.slides.archetypes import LAYOUTS, SlideFill, SlideFillDesign, to_spec
from inferno_ghostwriter.images.slides.archetypes import menu as layout_menu
from inferno_ghostwriter.images.slides.deck import slide_pptx
from inferno_ghostwriter.images.slides.icons import ICONS
from inferno_ghostwriter.images.slides.icons import menu as icon_menu
from inferno_ghostwriter.images.slides.render import Laid, layout, render_slide_png, render_slide_svg
from inferno_ghostwriter.images.slides.slop import clean, problems
from inferno_ghostwriter.images.slides.spec import CANVASES, SlideDesign, SlideElement, SlideSpec

PROVIDER = "claude-slide"
# The ``template`` an idea names to be designed as a slide, and the body kinds that may be.
TEMPLATE = "slide"
KINDS = ("diagram", "icon", "chart")

__all__ = [
    "CANVASES",
    "ICONS",
    "KINDS",
    "LAYOUTS",
    "PROVIDER",
    "TEMPLATE",
    "Laid",
    "SlideDesign",
    "SlideElement",
    "SlideFill",
    "SlideFillDesign",
    "SlideSpec",
    "clean",
    "icon_menu",
    "layout",
    "layout_menu",
    "problems",
    "render_slide_png",
    "render_slide_svg",
    "slide_pptx",
    "to_spec",
]
