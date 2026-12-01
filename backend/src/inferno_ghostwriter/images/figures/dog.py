"""The ``dog`` style: a friendly upright cartoon dog. It is the ``bean`` figure (same poses, arms and props) in a fur
color (``shirt``) with floppy ears, a snout, a nose and a wagging tail, so every pose and expression works. Faces right
in the bean's 120 x 100 box."""

from __future__ import annotations

from inferno_ghostwriter.images.figures import bean
from inferno_ghostwriter.images.figures.base import FigureColors, Point, fmt
from inferno_ghostwriter.images.palettes import mix

VIEW_BOX = bean.VIEW_BOX
DEFAULTS = bean.DEFAULTS


def _features(c: FigureColors, f: int) -> str:
    fur = c.shirt
    ear = mix(fur, "#000000", 0.32)
    snout = mix(fur, "#ffffff", 0.55)
    hx, hy = bean.HEAD
    ex, ey = fmt(hx - f * 11), fmt(hy - 2)
    return (
        # A floppy ear hanging down the back of the head, a lighter snout and a dark nose.
        f'<ellipse cx="{ex}" cy="{ey}" rx="5.5" ry="10" fill="{ear}" transform="rotate({fmt(f * 14)} {ex} {ey})"/>'
        f'<ellipse cx="{fmt(hx + f * 14)}" cy="{fmt(hy + 4)}" rx="9" ry="6.5" fill="{snout}"/>'
        f'<ellipse cx="{fmt(hx + f * 21)}" cy="{fmt(hy + 1.5)}" rx="3.2" ry="2.5" fill="{c.ink}"/>'
        # The tail curls up behind the body.
        f'<path d="M{fmt(-f * 18)} -14 C{fmt(-f * 32)} -16 {fmt(-f * 34)} -34 {fmt(-f * 28)} -38" fill="none" stroke="{fur}" '
        'stroke-width="6" stroke-linecap="round"/>'
    )


def draw(pose: str, c: FigureColors, expression: str, sid: str, *, f_head: int = 1) -> tuple[str, dict[str, Point]]:
    body, anchors = bean.draw(pose, c, expression, sid, f_head=f_head)
    tilt = ' transform="rotate(6 0 0)"' if pose == "walking" else ""
    return body + f"<g{tilt}>{_features(c, f_head)}</g>", anchors
