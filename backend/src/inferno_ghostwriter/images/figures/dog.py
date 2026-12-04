"""The ``dog`` style: a friendly four-legged cartoon dog, flat like the ``bean`` (no outlines), seen from the side with
a round head, a long snout and dark nose, a floppy ear, a collar (``shirt``), four legs on the ground and a raised tail.

Poses about moving (standing, walking, pointing, looking back) stand the dog on all four legs; poses that need a paw
(a flashlight, a laptop, a shrug, a wave) sit it on its haunches with the front legs free, so every pose and
expression still works. The fur is a natural dog color picked from the figure's colors, so a character keeps its coat
from panel to panel while differently colored dogs differ.
Faces right in a 120 x 90 box.
"""

from __future__ import annotations

import zlib

from inferno_ghostwriter.images.figures.base import (
    LENS,
    Arm,
    FigureColors,
    Point,
    angle,
    desk_laptop,
    flashlight,
    fmt,
    ik,
    limb,
    local_to_world,
    place,
    reach,
    shadow,
    towel,
)
from inferno_ghostwriter.images.figures.faces import face
from inferno_ghostwriter.images.palettes import mix

VIEW_BOX = (-60.0, -90.0, 120.0, 90.0)
FUR_TONES = ("#c98b3c", "#7a4a2a", "#e8c77e", "#3a2c2a", "#a3a3ad", "#f1e7d6", "#b5652b")
LEG_W = 7.0
UPPER, FORE = 14.0, 14.0
HEAD_R = 11.0

# Which poses stand on four legs; the rest sit with the front legs free.
STANDING = {"standing", "walking", "pointing", "looking_back"}
# The near front leg (None = resting on the ground) and the far one, for the sitting poses.
SIT_ARMS: dict[str, tuple[Arm | None, Arm | None]] = {
    "nervous": (None, Arm((3, -71), 1, "towel")),
    "flashlight": (None, Arm((30, -46), 1, "flashlight")),
    "laptop": (None, Arm((0, 0), 1)),  # the target is the keyboard
    "shrug": (Arm((-20, -56), 1, "palm"), Arm((26, -56), -1, "palm")),
    "arms_crossed": (Arm((12, -40), -1), Arm((4, -38), 1)),
    "nope": (None, Arm((28, -62), 1, "palm")),
    "yep": (None, Arm((28, -72), 1, "point", -50)),
}
DEFAULTS = {
    "standing": "happy",
    "walking": "happy",
    "pointing": "focused",
    "looking_back": "impressed",
    "nervous": "nervous",
    "flashlight": "focused",
    "laptop": "focused",
    "shrug": "calm",
    "arms_crossed": "smug",
    "nope": "disgusted",
    "yep": "happy",
}


def fur_for(c: FigureColors) -> str:
    """A natural fur color, stable for a set of figure colors."""
    return FUR_TONES[zlib.crc32(f"{c.shirt}{c.accent}".encode()) % len(FUR_TONES)]


def _light(color: str) -> bool:
    r, g, b = (int(color[i : i + 2], 16) for i in (1, 3, 5))
    return 0.299 * r + 0.587 * g + 0.114 * b > 120


def _paw(at: Point, color: str) -> str:
    return f'<ellipse cx="{fmt(at[0] + 2)}" cy="{fmt(at[1])}" rx="5" ry="3" fill="{color}"/>'


def _leg(points: list[Point], color: str) -> str:
    return limb(points, LEG_W, color, None, 0, radius=5) + _paw((points[-1][0], points[-1][1] - 1.5), color)


def _arm(shoulder: Point, arm: Arm, c: FigureColors, color: str) -> tuple[str, Point, Point]:
    """A front leg used as an arm (a raised paw, maybe holding something)."""
    hand = reach(shoulder, arm.to, UPPER, FORE)
    elbow = ik(shoulder, hand, UPPER, FORE, arm.bend)
    rot = arm.hand_rot if arm.hand_rot is not None else angle(elbow, hand)
    parts = []
    if arm.hand == "flashlight":
        parts.append(place(hand, -8, flashlight(c, 0), 0.62))
    parts.append(limb([shoulder, elbow, hand], LEG_W, color, None, 0, radius=4))
    if arm.hand == "point":
        parts.append(place(hand, rot, f'<rect x="0" y="-2.4" width="7" height="4.8" rx="2.4" fill="{color}"/>'))
    else:
        parts.append(place(hand, rot, f'<ellipse cx="2.5" cy="0" rx="4.8" ry="4" fill="{color}"/>'))
    if arm.hand == "towel":
        parts.append(place(hand, rot, towel(c, 1.6), 0.4))
    lens = local_to_world(hand, -8, LENS, 0.62) if arm.hand == "flashlight" else hand
    return "".join(parts), hand, lens


def _head(at: Point, f: int, fur: str, c: FigureColors, expression: str) -> str:
    hx, hy = at
    ear = mix(fur, "#000000", 0.3)
    snout = mix(fur, "#ffffff", 0.55)
    ex, ey = hx - f * 6, hy - 3
    eye_ink = c.ink if _light(fur) else "#ffffff"
    feats = face(
        expression, cx=hx + f * 2, cy=hy - 4.5, s=0.5, f=f, ink=eye_ink, white=fur, spread=6.5, mouth=False, brows=False, simple=True
    )
    return (
        f'<circle cx="{fmt(hx)}" cy="{fmt(hy)}" r="{fmt(HEAD_R)}" fill="{fur}"/>'
        # A long snout with a dark nose, a mouth line under it.
        f'<path d="M{fmt(hx + f * 4)} {fmt(hy - 2)} L{fmt(hx + f * 17)} {fmt(hy - 0.5)} Q{fmt(hx + f * 22)} {fmt(hy + 1)} '
        f"{fmt(hx + f * 21)} {fmt(hy + 5)} Q{fmt(hx + f * 19)} {fmt(hy + 9)} {fmt(hx + f * 12)} {fmt(hy + 9)} L{fmt(hx + f * 4)} "
        f'{fmt(hy + 8)} Z" fill="{snout}"/>'
        f'<ellipse cx="{fmt(hx + f * 20.5)}" cy="{fmt(hy + 0.8)}" rx="3.2" ry="2.5" fill="{c.ink}"/>'
        f'<path d="M{fmt(hx + f * 19)} {fmt(hy + 6.5)} Q{fmt(hx + f * 14)} {fmt(hy + 8)} {fmt(hx + f * 10)} {fmt(hy + 6)}" fill="none" '
        f'stroke="{c.ink}" stroke-width="1.3" stroke-linecap="round" stroke-opacity="0.7"/>'
        + feats
        # A floppy ear over the back of the head.
        + f'<path d="M{fmt(ex + f * 3)} {fmt(ey - 7)} Q{fmt(ex - f * 7)} {fmt(ey - 6)} {fmt(ex - f * 7)} {fmt(ey + 6)} '
        f"Q{fmt(ex - f * 6)} {fmt(ey + 13)} {fmt(ex - f * 1)} {fmt(ey + 11)} "
        f'Q{fmt(ex + f * 3)} {fmt(ey + 2)} {fmt(ex + f * 3)} {fmt(ey - 7)} Z" fill="{ear}"/>'
    )


def _collar(a: Point, b: Point, c: FigureColors) -> str:
    return (
        f'<path d="M{fmt(a[0])} {fmt(a[1])} L{fmt(b[0])} {fmt(b[1])}" stroke="{c.shirt}" stroke-width="4" stroke-linecap="round"/>'
        f'<circle cx="{fmt((a[0] + b[0]) / 2 + 1)}" cy="{fmt((a[1] + b[1]) / 2 + 3)}" r="2.2" fill="{c.accent}"/>'
    )


def _standing(pose: str, c: FigureColors, fur: str, far: str, expression: str, f_head: int) -> tuple[str, dict[str, Point]]:
    anchors: dict[str, Point] = {}
    walking = pose == "walking"
    # Hip / knee / paw for each leg: far legs first, then the body, then near legs.
    far_back = [(-20.0, -34.0), (-24.0, -18.0), (-14.0 if walking else -20.0, -1.5)]
    far_front = [(10.0, -34.0), (9.0, -18.0), (3.0 if walking else 10.0, -1.5)]
    near_back = [(-25.0, -34.0), (-31.0, -17.0), (-31.0 if walking else -26.0, -1.5)]
    near_front = [(15.0, -34.0), (17.0, -18.0), (21.0 if walking else 15.0, -1.5)]
    parts = [_leg(far_back, far), _leg(far_front, far)]
    # The tail, up and wagging.
    parts.append(f'<path d="M-29 -42 Q-40 -46 -41 -62" fill="none" stroke="{fur}" stroke-width="5.5" stroke-linecap="round"/>')
    # Body, chest and neck.
    parts.append(f'<rect x="-32" y="-49" width="50" height="20" rx="10" fill="{fur}"/>')
    parts.append(f'<ellipse cx="12" cy="-40" rx="11" ry="10" fill="{fur}"/>')
    parts.append(f'<path d="M12 -42 L21 -58" stroke="{fur}" stroke-width="14" stroke-linecap="round"/>')
    parts.append(
        f'<path d="M-24 -31 Q-4 -27 14 -31" fill="none" stroke="{mix(fur, "#ffffff", 0.35)}" stroke-width="3" '
        'stroke-linecap="round" stroke-opacity="0.8"/>'
    )
    parts.append(_collar((10.0, -52.0), (21.0, -47.0), c))
    if pose == "pointing":
        leg, hand, _ = _arm((15.0, -36.0), Arm((36, -38), 1, "point"), c, fur)
        parts.append(leg)
        anchors["hand"] = hand
    else:
        parts.append(_leg(near_front, fur))
        anchors["hand"] = near_front[-1]
    parts.append(_leg(near_back, fur))
    anchors["back_hand"] = far_front[-1]
    head: Point = (23.0, -62.0)
    parts.append(_head(head, f_head, fur, c, expression))
    anchors["head"] = head
    anchors["top"] = (23.0, -75.0)
    trail = ""
    if walking:
        trail = (
            '<path d="M-56 -40 H-44 M-58 -26 H-46 M-54 -54 H-46" stroke="#9a96a6" stroke-width="2.2" '
            'stroke-linecap="round" stroke-opacity="0.6"/>'
        )
    return trail + "".join(parts), anchors


def _sitting(pose: str, c: FigureColors, fur: str, far: str, expression: str, f_head: int) -> tuple[str, dict[str, Point]]:
    far_arm, near_arm = SIT_ARMS[pose]
    anchors: dict[str, Point] = {}
    prop = ""
    if pose == "laptop":
        prop, kb = desk_laptop(c, 22, -30, 30, 1.6, lid=18)
        near_arm = Arm(kb, 1)
        anchors["screen"] = (44.0, -42.0)
    far_sh: Point = (-1.0, -44.0)
    near_sh: Point = (4.0, -43.0)
    parts: list[str] = []
    # Far front leg first (behind everything).
    if far_arm is None:
        parts.append(_leg([far_sh, (2.0, -22.0), (3.0, -1.5)], far))
        anchors["back_hand"] = (3.0, -1.5)
    elif pose != "arms_crossed":
        m, bh, _ = _arm(far_sh, far_arm, c, far)
        parts.append(m)
        anchors["back_hand"] = bh
    # The tail curls along the ground and up.
    parts.append(f'<path d="M-24 -6 Q-38 -4 -42 -16" fill="none" stroke="{fur}" stroke-width="5.5" stroke-linecap="round"/>')
    # Haunch, hind paw, upright chest and neck.
    parts.append(f'<ellipse cx="-12" cy="-15" rx="15" ry="14" fill="{fur}"/>')
    parts.append(f'<ellipse cx="-2" cy="-3.5" rx="9" ry="3.5" fill="{fur}"/>')
    parts.append(f'<ellipse cx="-3" cy="-34" rx="11" ry="21" fill="{fur}" transform="rotate(14 -3 -34)"/>')
    parts.append(f'<path d="M2 -50 L9 -64" stroke="{fur}" stroke-width="14" stroke-linecap="round"/>')
    parts.append(
        f'<path d="M5 -48 Q9 -34 6 -22" fill="none" stroke="{mix(fur, "#ffffff", 0.35)}" stroke-width="3" '
        'stroke-linecap="round" stroke-opacity="0.8"/>'
    )
    parts.append(_collar((-1.0, -57.0), (11.0, -53.0), c))
    head: Point = (10.0, -68.0)
    parts.append(_head(head, f_head, fur, c, expression))
    anchors["head"] = head
    anchors["top"] = (10.0, -81.0)
    if pose == "arms_crossed" and far_arm is not None:
        m, bh, _ = _arm(far_sh, far_arm, c, mix(fur, "#000000", 0.08))
        parts.append(m)
        anchors["back_hand"] = bh
    if near_arm is None:
        parts.append(_leg([near_sh, (7.0, -22.0), (8.0, -1.5)], fur))
        anchors["hand"] = (8.0, -1.5)
    else:
        m, hand, lens = _arm(near_sh, near_arm, c, fur)
        parts.append(m)
        anchors["hand"] = hand
        if near_arm.hand == "flashlight":
            anchors["lens"] = lens
    return prop + "".join(parts), anchors


def draw(pose: str, c: FigureColors, expression: str, sid: str, *, f_head: int = 1) -> tuple[str, dict[str, Point]]:
    fur = fur_for(c)
    far = mix(fur, "#000000", 0.22)
    if pose in STANDING:
        body, anchors = _standing(pose, c, fur, far, expression, f_head)
        rx = 34.0
    else:
        body, anchors = _sitting(pose, c, fur, far, expression, f_head)
        rx = 24.0
    return shadow(rx, c.ink) + body, anchors
