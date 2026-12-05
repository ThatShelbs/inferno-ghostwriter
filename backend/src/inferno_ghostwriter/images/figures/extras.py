"""What a figure wears and holds: accessories (a bowler, glasses, a scarf, a hood, a space suit...) and hand props
(a mug, a sign, a phone, a cloth), drawn once for every style.

An accessory is drawn in *head units*: the origin is the centre of the head, the head is 24 units in radius and looks
toward +x. Each style says where its head, eyes and neck are (:class:`HeadFrame`) and gets back three layers: one
behind the head, one over the skin but under the face (a beard), one in front of everything. A prop is drawn in
*hand units*: the origin is the hand, +x is the way the figure faces, and the prop stays upright whatever the arm does.

These are what make a famous meme read at a glance: the dog's little bowler and mug, the astronauts' suits, the
overthinker's glasses, the planner's striped scarf.
"""

from __future__ import annotations

from dataclasses import dataclass

from inferno_ghostwriter.images.figures.base import FigureColors, Point, fmt

ACCESSORIES: dict[str, str] = {
    "sunglasses": "dark wraparound sunglasses",
    "glasses": "round clear glasses",
    "bowler": "a small dark bowler hat",
    "party_hat": "a striped paper party hat",
    "crown": "a small gold crown",
    "bow": "a bow in the hair",
    "scarf": "a striped scarf with one end hanging down the chest",
    "hood": "a hood pulled up over the head",
    "beard": "a short full beard",
    "space_suit": "a white space suit with a glass bubble helmet",
}
PROPS: dict[str, str] = {
    "mug": "a steaming coffee mug",
    "sign": "a blank placard on a stick (words go on it from a label)",
    "phone": "a phone",
    "cloth": "a crumpled white cloth",
}

HAT = "#3a2c2a"
GLASS = "#cfe9ff"
SUIT = "#f1f3f8"
SUIT_SHADE = "#c9cfdc"
GOLD = "#ffd34d"
WOOD = "#8a6a48"
BOW = "#ff5d8f"


@dataclass(frozen=True)
class HeadFrame:
    """Where one style's head is, in the figure's own units."""

    at: Point  # the centre of the head
    r: float  # the head's radius (a line-art head is 24)
    f: int = 1  # +1 looks the way the figure faces, -1 looks back
    eyes: Point = (5.0, 3.5)  # the point between the eyes, in head units
    spread: float = 8.2  # half the distance between the eyes, in head units
    neck: Point = (1.0, 24.0)  # where the neck meets the body, in head units
    snout: float = 0.0  # how far a snout sticks out past the head, in head units (a dog)
    outline: float = 2.8  # the ink outline in figure units (0 = a flat style with no outlines)

    @property
    def k(self) -> float:
        return self.r / 24.0


def _stroke(c: FigureColors, head: HeadFrame, weight: float = 1.0) -> str:
    if not head.outline:
        return ""
    return f' stroke="{c.ink}" stroke-width="{fmt(head.outline * weight / head.k)}" stroke-linejoin="round" stroke-linecap="round"'


def _wrap(head: HeadFrame, body: str) -> str:
    if not body:
        return ""
    flip = " scale(-1 1)" if head.f < 0 else ""
    return f'<g transform="translate({fmt(head.at[0])} {fmt(head.at[1])}) scale({fmt(head.k)}){flip}">{body}</g>'


def _mix(a: str, b: str, t: float) -> str:
    from inferno_ghostwriter.images.palettes import mix

    return mix(a, b, t)


def _shades(head: HeadFrame, c: FigureColors) -> str:
    ex, ey = head.eyes
    s = head.spread / 9.0
    lens_w, lens_h = 10.5 * s, 7.2 * s
    out = [
        f'<path d="M{fmt(ex - head.spread + lens_w * 0.7)} {fmt(ey - 2 * s)} H{fmt(ex + head.spread - lens_w * 0.7)}" '
        f'stroke="{c.ink}" stroke-width="{fmt(2.6 * s)}" stroke-linecap="round"/>'
    ]
    for side in (-1, 1):
        x = ex + side * head.spread
        out.append(
            f'<rect x="{fmt(x - lens_w)}" y="{fmt(ey - lens_h)}" width="{fmt(2 * lens_w)}" height="{fmt(1.7 * lens_h)}" '
            f'rx="{fmt(4.5 * s)}" fill="#14101f" stroke="{c.ink}" stroke-width="{fmt(1.6 * s)}"/>'
            f'<path d="M{fmt(x - lens_w * 0.55)} {fmt(ey - lens_h * 0.45)} L{fmt(x - lens_w * 0.1)} {fmt(ey - lens_h * 0.45)}" '
            f'stroke="#ffffff" stroke-opacity="0.75" stroke-width="{fmt(1.8 * s)}" stroke-linecap="round"/>'
        )
    return "".join(out)


def _glasses(head: HeadFrame, c: FigureColors) -> str:
    ex, ey = head.eyes
    r = head.spread * 0.86
    left, right = ex - head.spread, ex + head.spread
    frame = f'fill="#ffffff" fill-opacity="0.32" stroke="{c.ink}" stroke-width="{fmt(2.3)}"'
    return (
        f'<path d="M{fmt(left - r)} {fmt(ey - 1)} L{fmt(min(left - r - 4, -19))} {fmt(ey - 3)}" stroke="{c.ink}" stroke-width="2" '
        'stroke-linecap="round"/>'
        f'<circle cx="{fmt(left)}" cy="{fmt(ey)}" r="{fmt(r)}" {frame}/><circle cx="{fmt(right)}" cy="{fmt(ey)}" r="{fmt(r)}" {frame}/>'
        f'<path d="M{fmt(left + r)} {fmt(ey - 1)} Q{fmt(ex)} {fmt(ey - 3.5)} {fmt(right - r)} {fmt(ey - 1)}" fill="none" stroke="{c.ink}" '
        'stroke-width="2.2" stroke-linecap="round"/>'
        f'<path d="M{fmt(left - r * 0.45)} {fmt(ey - r * 0.45)} l{fmt(r * 0.4)} {fmt(-r * 0.3)}" stroke="#ffffff" stroke-opacity="0.9" '
        'stroke-width="1.6" stroke-linecap="round"/>'
    )


def _scarf(head: HeadFrame, c: FigureColors) -> str:
    nx, ny = head.neck
    st = _stroke(c, head)
    stripe = _mix(c.accent, "#ffffff", 0.7)
    band = (
        f'<path d="M{fmt(nx - 17)} {fmt(ny - 6)} Q{fmt(nx)} {fmt(ny + 3)} {fmt(nx + 17)} {fmt(ny - 6)} L{fmt(nx + 18)} {fmt(ny + 5)} '
        f'Q{fmt(nx)} {fmt(ny + 14)} {fmt(nx - 18)} {fmt(ny + 5)} Z" fill="{c.accent}"{st}/>'
    )
    tail = (
        f'<path d="M{fmt(nx + 2)} {fmt(ny + 7)} L{fmt(nx + 14)} {fmt(ny + 5)} L{fmt(nx + 17)} {fmt(ny + 36)} L{fmt(nx + 5)} {fmt(ny + 38)} Z" '  # noqa: E501
        f'fill="{c.accent}"{st}/>'
    )
    stripes = "".join(
        f'<path d="M{fmt(nx + 3.4 + i * 0.3)} {fmt(ny + 12 + i * 7)} L{fmt(nx + 15 + i * 0.3)} {fmt(ny + 10.5 + i * 7)}" stroke="{stripe}" '
        'stroke-width="2.6" stroke-linecap="round"/>'
        for i in range(4)
    )
    wrap = "".join(
        f'<path d="M{fmt(nx + dx)} {fmt(ny + (1.5 if abs(dx) < 8 else -1.5))} l1 8" stroke="{stripe}" stroke-width="2.6" stroke-linecap="round"/>'  # noqa: E501
        for dx in (-12, -5, 9)
    )
    return tail + stripes + band + wrap


def _helmet(head: HeadFrame) -> tuple[float, float]:
    """The bubble helmet's centre x and radius, wide enough for a snout."""
    if head.snout:
        return (head.snout - 24) / 2 + 3, (head.snout + 24) / 2 + 9
    return 2.0, 33.0


def wear(accessory: str | None, head: HeadFrame, c: FigureColors) -> tuple[str, str, str]:
    """The accessory as three layers: behind the head, over the skin but under the face, in front of everything."""
    if not accessory or accessory not in ACCESSORIES:
        return "", "", ""
    st = _stroke(c, head)
    back = mid = front = ""
    if accessory == "sunglasses":
        front = _shades(head, c)
    elif accessory == "glasses":
        front = _glasses(head, c)
    elif accessory == "bowler":
        front = (
            f'<path d="M-14 -19 C-15 -38 17 -38 16 -19 Z" fill="{HAT}"{st}/>'
            f'<path d="M-14.2 -23 Q1 -19.4 16.2 -23" fill="none" stroke="{c.accent}" stroke-width="3.6"/>'
            f'<ellipse cx="1" cy="-18.5" rx="23.5" ry="4.8" fill="{HAT}"{st}/>'
        )
    elif accessory == "party_hat":
        pale = _mix(c.accent, "#ffffff", 0.75)
        front = (
            f'<path d="M-12 -19 L3 -38 L15 -21 Q1 -15.5 -12 -19 Z" fill="{c.accent}"{st}/>'
            f'<path d="M-6.5 -25.8 L9 -28.6 M-1.8 -31.8 L6 -33.4" stroke="{pale}" stroke-width="2.6" stroke-linecap="round"/>'
            f'<circle cx="3" cy="-38" r="3.1" fill="{pale}"{st}/>'
        )
    elif accessory == "crown":
        front = (
            f'<path d="M-14 -20 L-16 -35 L-7 -28 L1 -38.5 L8 -28 L17 -35 L15 -20 Q0.5 -16 -14 -20 Z" fill="{GOLD}"{st}/>'
            f'<circle cx="1" cy="-25" r="2.2" fill="#e8345a"/>'
        )
    elif accessory == "bow":
        front = (
            f'<path d="M-11 -24 L-21 -31 L-20 -17 Z" fill="{BOW}"{st}/><path d="M-11 -24 L-1 -32 L-2 -18 Z" fill="{BOW}"{st}/>'
            f'<circle cx="-11" cy="-24" r="3.2" fill="{_mix(BOW, "#000000", 0.15)}"{st}/>'
        )
    elif accessory == "scarf":
        front = _scarf(head, c)
    elif accessory == "hood":
        back = f'<path d="M-30 28 C-38 -10 -22 -37 2 -36 C24 -35 34 -16 30 12 L24 28 Z" fill="{c.shirt}"{st}/>'
        front = (
            '<path d="M-28 24 C-33 -10 -16 -34 4 -33 C23 -32 30 -18 28 0 C25 -14 14 -21 0 -21 C-14 -20 -21 -8 -20 10 '
            f'C-20 16 -22 21 -28 24 Z" fill="{c.shirt}"{st}/>'
        )
    elif accessory == "beard":
        fill = _mix(c.hair, c.skin, 0.28) if head.outline else c.hair
        opacity = "" if head.outline else ' fill-opacity="0.55"'
        mid = (
            '<path d="M-21.6 1 C-21.5 16 -12 25.2 1 25.2 C13 25.2 21.6 16 22 2 C18 8.5 13.5 10.5 6 10.5 C-3 10.5 -14 9.5 -21.6 1 Z" '
            f'fill="{fill}"{opacity}/>'
        )
    elif accessory == "space_suit":
        hx, hr = _helmet(head)
        nx, ny = head.neck
        back = f'<circle cx="{fmt(hx)}" cy="-2" r="{fmt(hr)}" fill="{SUIT}" fill-opacity="0.9"{st}/>'
        front = (
            f'<circle cx="{fmt(hx)}" cy="-2" r="{fmt(hr)}" fill="{GLASS}" fill-opacity="0.22"{st}/>'
            f'<path d="M{fmt(hx - hr * 0.62)} {fmt(-2 - hr * 0.45)} Q{fmt(hx - hr * 0.2)} {fmt(-2 - hr * 0.86)} {fmt(hx + hr * 0.25)} '
            f'{fmt(-2 - hr * 0.8)}" fill="none" stroke="#ffffff" stroke-opacity="0.85" stroke-width="3.2" stroke-linecap="round"/>'
            f'<ellipse cx="{fmt(nx)}" cy="{fmt(ny + 4)}" rx="{fmt(min(hr * 0.66, 23))}" ry="6.5" fill="{SUIT_SHADE}"{st}/>'
        )
    return _wrap(head, back), _wrap(head, mid), _wrap(head, front)


def hides_hair(accessory: str | None) -> bool:
    """Accessories that cover the whole head, so hair behind the head is not drawn."""
    return accessory in ("hood",)


def held(prop: str | None, c: FigureColors, outline: float = 2.8) -> tuple[str, str]:
    """A hand prop as (under the hand, over the hand), in hand units."""
    if not prop or prop not in PROPS:
        return "", ""
    st = f' stroke="{c.ink}" stroke-width="{fmt(outline)}" stroke-linejoin="round" stroke-linecap="round"' if outline else ""
    if prop == "mug":
        body = _mix(c.pale, "#ffffff", 0.4)
        return (
            f'<path d="M3 -9 C-9 -10 -9 5 3 4" fill="none" stroke="{c.ink if outline else body}" stroke-width="{fmt(4.6 + outline)}" '
            'stroke-linecap="round"/>'
            f'<path d="M3 -9 C-9 -10 -9 5 3 4" fill="none" stroke="{body}" stroke-width="4.2" stroke-linecap="round"/>'
            f'<path d="M2 -15 L22 -15 L20.5 7 Q20 10 17 10 L7 10 Q4 10 3.5 7 Z" fill="{body}"{st}/>'
            f'<path d="M3.4 -5.5 H20.8" stroke="{c.accent}" stroke-width="4.2"/>'
            '<path d="M8 -19 q-3.4 -4.6 0 -9.2 M15 -19 q-3.4 -4.6 0 -9.2" fill="none" stroke="#b9b3c6" stroke-width="2" '
            'stroke-linecap="round" stroke-opacity="0.85"/>',
            "",
        )
    if prop == "sign":
        return (
            f'<rect x="-2.2" y="-36" width="4.4" height="48" rx="2" fill="{WOOD}"{st}/>'
            f'<rect x="-27" y="-68" width="54" height="34" rx="3" fill="{c.pale}"{st}/>',
            "",
        )
    if prop == "phone":
        screen = _mix(c.accent, "#ffffff", 0.55)
        return (
            f'<g transform="rotate(-12)"><rect x="-3" y="-23" width="13" height="27" rx="2.6" fill="#2a2433"{st}/>'
            f'<rect x="-0.8" y="-20.4" width="8.6" height="19" rx="1.2" fill="{screen}"/></g>',
            "",
        )
    # cloth
    return (
        "",
        f'<path d="M-6 -9 Q4 -14 14 -8 Q19 -1 13 6 Q16 13 6 15 Q-3 17 -6 9 Q-11 0 -6 -9 Z" fill="#ffffff"{st}/>'
        f'<path d="M0 -6 Q5 0 2 8 M8 -7 Q12 0 9 9" fill="none" stroke="{c.ink}" stroke-width="1.3" stroke-opacity="0.45" '
        'stroke-linecap="round"/>',
    )


# Where a sign's board is, in hand units (a staging can letter it).
SIGN_BOARD = (-27.0, -68.0, 54.0, 34.0)
