"""The ``dog`` style: a friendly four-legged cartoon dog, flat like the ``bean`` (no outlines), seen from the side with
a round head, a long snout and dark nose, a floppy ear, a collar (``shirt``), four legs on the ground and a raised tail.

Poses about moving (standing, walking, pointing, looking back, floating) stand the dog on all four legs; every other
pose sits it up on its haunches with the front legs free (a flashlight, a laptop, a shrug, a wave, a mug at a table),
so every pose and expression still works. The fur is a natural dog color picked from the figure's colors, so a
character keeps its coat from panel to panel while differently colored dogs differ. A dog can wear what a person wears
(a bowler, glasses, a scarf, a space helmet) and a knitted coat in ``shirt`` when it plays a dressed role.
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
from inferno_ghostwriter.images.figures.extras import SUIT, HeadFrame, held, wear
from inferno_ghostwriter.images.figures.faces import _DOT_WHEN_SIMPLE, EXPRESSIONS, MOUTH, face
from inferno_ghostwriter.images.palettes import mix

VIEW_BOX = (-60.0, -90.0, 120.0, 90.0)
FUR_TONES = ("#c98b3c", "#7a4a2a", "#e8c77e", "#3a2c2a", "#a3a3ad", "#f1e7d6", "#b5652b")
LEG_W = 7.0
UPPER, FORE = 14.0, 14.0
HEAD_R = 11.0
WOOD = "#8a6a48"

# Which poses stand on four legs; the rest sit with the front legs free.
STANDING = {"standing", "walking", "pointing", "looking_back", "floating"}
# The far front leg (None = resting on the ground) and the near one, for the sitting poses.
SIT_ARMS: dict[str, tuple[Arm | None, Arm | None]] = {
    "nervous": (None, Arm((3, -71), 1, "towel")),
    "flashlight": (None, Arm((30, -46), 1, "flashlight")),
    "laptop": (None, Arm((0, 0), 1)),  # the target is the keyboard
    "shrug": (Arm((-20, -56), 1, "palm"), Arm((26, -56), -1, "palm")),
    "arms_crossed": (Arm((12, -40), -1), Arm((4, -38), 1)),
    "nope": (None, Arm((28, -62), 1, "palm")),
    "yep": (None, Arm((28, -72), 1, "point", -50)),
    "sitting": (None, None),
    "sitting_at_table": (None, Arm((27, -37), 1)),
    "reaching": (None, Arm((24, -78), 1, "palm")),
    "facepalm": (None, Arm((15, -70), -1, "palm")),
    "holding": (None, Arm((29, -45), 1)),
    "presenting": (None, Arm((31, -50), 1, "palm")),
    "arms_up": (Arm((-17, -64), 1, "palm"), Arm((25, -68), -1, "palm")),
}
HOLD = Arm((29, -45), 1)  # a sitting dog's paw when it is handed a prop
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
    "sitting": "happy",
    "sitting_at_table": "calm",
    "floating": "shocked",
    "reaching": "hopeful",
    "facepalm": "disgusted",
    "holding": "happy",
    "presenting": "hopeful",
    "arms_up": "panicked",
}
TABLE: Point = (33.0, -30.0)
FLOAT_LIFT, FLOAT_TILT = -9.0, -9.0
HEAD_STANDING: Point = (23.0, -62.0)
HEAD_SITTING: Point = (10.0, -68.0)
CROP_BOXES = {"bust": (-21.0, -90.0, 62.0, 46.0), "waist": (-34.0, -90.0, 78.0, 78.0)}


def crop_box(pose: str, crop: str) -> tuple[float, float, float, float]:
    x, y, w, h = CROP_BOXES[crop]
    if pose in STANDING:  # a standing dog's head is further forward and a little lower
        return (x + 13.0, y + 5.0, w, h)
    return (x, y, w, h)


def fur_for(c: FigureColors) -> str:
    """A natural fur color, stable for a set of figure colors."""
    return c.fur or FUR_TONES[zlib.crc32(f"{c.shirt}{c.accent}".encode()) % len(FUR_TONES)]


def _light(color: str) -> bool:
    r, g, b = (int(color[i : i + 2], 16) for i in (1, 3, 5))
    return 0.299 * r + 0.587 * g + 0.114 * b > 120


def _paw(at: Point, color: str) -> str:
    return f'<ellipse cx="{fmt(at[0] + 2)}" cy="{fmt(at[1])}" rx="5" ry="3" fill="{color}"/>'


def _leg(points: list[Point], color: str) -> str:
    return limb(points, LEG_W, color, None, 0, radius=5) + _paw((points[-1][0], points[-1][1] - 1.5), color)


def _arm(shoulder: Point, arm: Arm, c: FigureColors, color: str, prop: str | None = None) -> tuple[str, Point, Point]:
    """A front leg used as an arm (a raised paw, maybe holding something)."""
    hand = reach(shoulder, arm.to, UPPER, FORE)
    elbow = ik(shoulder, hand, UPPER, FORE, arm.bend)
    rot = arm.hand_rot if arm.hand_rot is not None else angle(elbow, hand)
    under, over = held(prop, c, 0) if prop and arm.hand not in ("flashlight", "towel") else ("", "")
    parts = []
    if arm.hand == "flashlight":
        parts.append(place(hand, -8, flashlight(c, 0), 0.62))
    if under:
        parts.append(place(hand, 0, under, 0.5))
    parts.append(limb([shoulder, elbow, hand], LEG_W, color, None, 0, radius=4))
    if arm.hand == "point":
        parts.append(place(hand, rot, f'<rect x="0" y="-2.4" width="7" height="4.8" rx="2.4" fill="{color}"/>'))
    else:
        parts.append(place(hand, rot, f'<ellipse cx="2.5" cy="0" rx="4.8" ry="4" fill="{color}"/>'))
    if arm.hand == "towel":
        parts.append(place(hand, rot, towel(c, 1.6), 0.4))
    if over:
        parts.append(place(hand, rot, over, 0.4))
    lens = local_to_world(hand, -8, LENS, 0.62) if arm.hand == "flashlight" else hand
    return "".join(parts), hand, lens


_OPEN_MOUTHS = ("grin", "open_smile", "teeth_smile", "scream", "o")
_DOWN_MOUTHS = ("frown", "grimace", "wobble")


def _mouth(hx: float, hy: float, f: int, kind: str, ink: str) -> str:
    """The mouth under the snout: a smile line by default, flat, turned down, or open, so a dog's mood reads too."""
    line = f'fill="none" stroke="{ink}" stroke-width="1.3" stroke-linecap="round" stroke-opacity="0.7"'
    if kind in _OPEN_MOUTHS:
        # An open jaw hanging under the snout (a pant for a grin, a gasp for a scream), with a tongue when it smiles.
        deep = {"scream": 8.0, "o": 5.5}.get(kind, 6.5)
        back, front = (12.5, 17.5) if kind == "o" else (9.5, 18.5)
        jaw = (
            f'<path d="M{fmt(hx + f * front)} {fmt(hy + 6.6)} Q{fmt(hx + f * (back + front) / 2)} {fmt(hy + 6.6 + deep * 1.5)} '
            f'{fmt(hx + f * back)} {fmt(hy + 6.2)} Z" fill="{MOUTH}" stroke="{ink}" stroke-width="1" stroke-linejoin="round"/>'
        )
        if kind == "teeth_smile":
            jaw += (
                f'<path d="M{fmt(hx + f * 17.6)} {fmt(hy + 7.4)} L{fmt(hx + f * 10.6)} {fmt(hy + 7)}" stroke="#ffffff" stroke-width="1.8"/>'
            )
        elif kind in ("grin", "open_smile"):
            jaw += f'<ellipse cx="{fmt(hx + f * 14)}" cy="{fmt(hy + 10.2)}" rx="2.4" ry="1.7" fill="#ff8fa3"/>'
        return jaw
    if kind in _DOWN_MOUTHS:
        return (
            f'<path d="M{fmt(hx + f * 19)} {fmt(hy + 8)} Q{fmt(hx + f * 14.5)} {fmt(hy + 5)} {fmt(hx + f * 10)} {fmt(hy + 7.8)}" {line}/>'
        )
    if kind in ("flat", "none"):
        return f'<path d="M{fmt(hx + f * 19)} {fmt(hy + 6.8)} L{fmt(hx + f * 10.5)} {fmt(hy + 6.8)}" {line}/>'
    return f'<path d="M{fmt(hx + f * 19)} {fmt(hy + 6.5)} Q{fmt(hx + f * 14)} {fmt(hy + 8)} {fmt(hx + f * 10)} {fmt(hy + 6)}" {line}/>'


def _head(at: Point, f: int, fur: str, c: FigureColors, expression: str, neck: Point, accessory: str | None = None) -> tuple[str, str]:
    """The head and what it wears, as (behind the head, the head and everything in front of it)."""
    hx, hy = at
    ear = mix(fur, "#000000", 0.3)
    snout = mix(fur, "#ffffff", 0.55)
    ex, ey = hx - f * 6, hy - 3
    eye_ink = c.ink if _light(fur) else "#ffffff"
    # Eyes with a white and a pupil (open, wide, glaring, staring...) read on any fur; line eyes take the contrast ink.
    kind = EXPRESSIONS.get(expression, EXPRESSIONS["neutral"]).eyes
    rich = kind in _DOT_WHEN_SIMPLE or kind == "heart"
    feats = face(
        expression,
        cx=hx + f * 2,
        cy=hy - 4.5,
        s=0.56 if rich else 0.5,
        f=f,
        ink=c.ink if rich else eye_ink,
        white="#ffffff" if rich else fur,
        spread=5.8 if rich else 6.5,
        mouth=False,
        brows=False,
        simple=True,
        simple_eyes=not rich,
    )
    k = HEAD_R / 24.0
    frame = HeadFrame(
        at, HEAD_R, f, eyes=(2 / k, -4.5 / k), spread=3.25 / k, neck=((neck[0] - hx) * f / k, (neck[1] - hy) / k), snout=22 / k, outline=0.0
    )
    under, mid, over = wear(accessory, frame, c)
    head = (
        f'<circle cx="{fmt(hx)}" cy="{fmt(hy)}" r="{fmt(HEAD_R)}" fill="{fur}"/>'
        # A long snout with a dark nose, a mouth line under it.
        f'<path d="M{fmt(hx + f * 4)} {fmt(hy - 2)} L{fmt(hx + f * 17)} {fmt(hy - 0.5)} Q{fmt(hx + f * 22)} {fmt(hy + 1)} '
        f"{fmt(hx + f * 21)} {fmt(hy + 5)} Q{fmt(hx + f * 19)} {fmt(hy + 9)} {fmt(hx + f * 12)} {fmt(hy + 9)} L{fmt(hx + f * 4)} "
        f'{fmt(hy + 8)} Z" fill="{snout}"/>'
        f'<ellipse cx="{fmt(hx + f * 20.5)}" cy="{fmt(hy + 0.8)}" rx="3.2" ry="2.5" fill="{c.ink}"/>'
        + _mouth(hx, hy, f, EXPRESSIONS.get(expression, EXPRESSIONS["neutral"]).mouth, c.ink)
        + mid
        + feats
        # A floppy ear over the back of the head.
        + f'<path d="M{fmt(ex + f * 3)} {fmt(ey - 7)} Q{fmt(ex - f * 7)} {fmt(ey - 6)} {fmt(ex - f * 7)} {fmt(ey + 6)} '
        f"Q{fmt(ex - f * 6)} {fmt(ey + 13)} {fmt(ex - f * 1)} {fmt(ey + 11)} "
        f'Q{fmt(ex + f * 3)} {fmt(ey + 2)} {fmt(ex + f * 3)} {fmt(ey - 7)} Z" fill="{ear}"/>'
    )
    return under, head + over


def _collar(a: Point, b: Point, c: FigureColors) -> str:
    return (
        f'<path d="M{fmt(a[0])} {fmt(a[1])} L{fmt(b[0])} {fmt(b[1])}" stroke="{c.shirt}" stroke-width="4" stroke-linecap="round"/>'
        f'<circle cx="{fmt((a[0] + b[0]) / 2 + 1)}" cy="{fmt((a[1] + b[1]) / 2 + 3)}" r="2.2" fill="{c.accent}"/>'
    )


def _knit(coat: str, color: str, lines: str) -> str:
    """The knit of a coat: plaid crossing stripes, else a couple of rib lines."""
    shade = mix(color, "#000000", 0.28) if coat != "plaid" else mix(color, "#ffffff", 0.5)
    return f'<path d="{lines}" fill="none" stroke="{shade}" stroke-width="1.6" stroke-linecap="round" stroke-opacity="0.75"/>'


def _standing(
    pose: str, c: FigureColors, fur: str, far: str, expression: str, f_head: int, accessory: str | None, prop: str | None, coat: str | None
) -> tuple[str, dict[str, Point]]:
    anchors: dict[str, Point] = {}
    walking = pose in ("walking", "floating")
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
    if coat:
        color = SUIT if accessory == "space_suit" else c.shirt
        parts.append(f'<rect x="-24" y="-50" width="40" height="21.5" rx="9" fill="{color}"/>')
        parts.append(_knit(coat, color, "M-14 -49 V-30 M-2 -49.5 V-29.5 M9 -49 V-30" + (" M-23 -40 H15" if coat == "plaid" else "")))
    neck: Point = (15.5, -49.5)
    if accessory not in ("scarf", "space_suit"):
        parts.append(_collar((10.0, -52.0), (21.0, -47.0), c))
    head = HEAD_STANDING
    under, top = _head(head, f_head, fur, c, expression, neck, accessory)
    if pose == "pointing":
        leg, hand, _ = _arm((15.0, -36.0), Arm((36, -38), 1, "point"), c, fur, prop)
        parts.append(leg)
        anchors["hand"] = hand
    else:
        parts.append(_leg(near_front, fur))
        anchors["hand"] = near_front[-1]
        if prop:  # set down by the front paw
            below, above = held(prop, c, 0)
            parts.append(place((near_front[-1][0] + 5.0, -5.0), 0, below + above, 0.5))
    parts.append(_leg(near_back, fur))
    anchors["back_hand"] = far_front[-1]
    anchors["head"] = head
    anchors["top"] = (head[0], head[1] - 13.0)
    trail = ""
    if pose == "walking":
        trail = (
            '<path d="M-56 -40 H-44 M-58 -26 H-46 M-54 -54 H-46" stroke="#9a96a6" stroke-width="2.2" '
            'stroke-linecap="round" stroke-opacity="0.6"/>'
        )
    body = under + "".join(parts) + top
    if pose == "floating":
        body = f'<g transform="translate(0 {fmt(FLOAT_LIFT)}) rotate({fmt(FLOAT_TILT)} 0 -40)">{body}</g>'
        turned = {k: local_to_world((0.0, -40.0), FLOAT_TILT, (x, y + 40.0)) for k, (x, y) in anchors.items()}
        anchors = {k: (x, y + FLOAT_LIFT) for k, (x, y) in turned.items()}
    return trail + body, anchors


def _sitting(
    pose: str,
    c: FigureColors,
    fur: str,
    far: str,
    expression: str,
    f_head: int,
    accessory: str | None,
    prop: str | None,
    coat: str | None,
    bare: bool = False,
) -> tuple[str, dict[str, Point]]:
    far_arm, near_arm = SIT_ARMS[pose]
    anchors: dict[str, Point] = {}
    desk = ""
    if pose == "laptop":
        desk, kb = desk_laptop(c, 22, -30, 30, 1.6, lid=18)
        near_arm = Arm(kb, 1)
        anchors["screen"] = (44.0, -42.0)
    elif pose == "sitting_at_table":
        tx, ty = TABLE
        desk = (
            f'<rect x="{fmt(tx - 2)}" y="{fmt(ty)}" width="4" height="{fmt(-ty)}" fill="{WOOD}"/>'
            f'<rect x="{fmt(tx - 9)}" y="-3" width="18" height="3" rx="1.5" fill="{WOOD}"/>'
            f'<rect x="{fmt(tx - 17)}" y="{fmt(ty)}" width="34" height="4.5" rx="2" fill="#a97b4f"/>'
        )
        anchors["table"] = (tx + 7.0, ty)
        if bare:
            desk = ""
    if prop and near_arm is None:
        near_arm = HOLD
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
    if coat:
        color = SUIT if accessory == "space_suit" else c.shirt
        parts.append(f'<ellipse cx="-3.5" cy="-36" rx="11.5" ry="16" fill="{color}" transform="rotate(14 -3.5 -36)"/>')
        parts.append(_knit(coat, color, "M-9 -48 L-12 -24 M-1 -50 L-4.5 -22" + (" M-13 -36 L8 -34" if coat == "plaid" else "")))
    neck: Point = (5.0, -55.0)
    if accessory not in ("scarf", "space_suit"):
        parts.append(_collar((-1.0, -57.0), (11.0, -53.0), c))
    head = HEAD_SITTING
    under, top = _head(head, f_head, fur, c, expression, neck, accessory)
    parts.append(top)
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
        m, hand, lens = _arm(near_sh, near_arm, c, fur, prop)
        parts.append(m)
        anchors["hand"] = hand
        if near_arm.hand == "flashlight":
            anchors["lens"] = lens
    return desk + under + "".join(parts), anchors


def draw(
    pose: str,
    c: FigureColors,
    expression: str,
    sid: str,
    *,
    f_head: int = 1,
    accessory: str | None = None,
    prop: str | None = None,
    coat: str | None = None,
    bare: bool = False,
) -> tuple[str, dict[str, Point]]:
    """One dog. ``coat`` (an outfit name) dresses it in a knitted coat in ``shirt``, so a dog cast in a dressed role
    keeps that role's color; a space suit is a white coat under the helmet."""
    fur = fur_for(c)
    far = mix(fur, "#000000", 0.22)
    if accessory == "space_suit":
        coat = coat or "jacket"
    if pose in STANDING:
        body, anchors = _standing(pose, c, fur, far, expression, f_head, accessory, prop, coat)
        rx = 34.0
    else:
        body, anchors = _sitting(pose, c, fur, far, expression, f_head, accessory, prop, coat, bare)
        rx = 24.0
    return ("" if bare else shadow(rx, c.ink)) + body, anchors
