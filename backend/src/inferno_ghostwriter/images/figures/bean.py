"""The ``bean`` style: flat, outline-free rounded figures (a soft bell-shaped body, a round head, two white dot
eyes), for explainers and editorial scenes where the figure is a role, not a person. Faces right in a 120 x 100 box.
The body takes ``shirt``; held props take ``accent``."""

from __future__ import annotations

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
from inferno_ghostwriter.images.figures.faces import face
from inferno_ghostwriter.images.figures.poses import SEATED
from inferno_ghostwriter.images.palettes import mix

VIEW_BOX = (-60.0, -100.0, 120.0, 100.0)
SHOULDER: Point = (10.0, -42.0)
UPPER, FORE = 10.0, 10.0
ARM_W = 8.5
HEAD: Point = (0.0, -76.0)
HEAD_R = 16.0

ARMS: dict[str, tuple[Arm | None, Arm]] = {
    "standing": (Arm((-20, -26), 1), Arm((20, -26), -1)),
    "pointing": (Arm((-20, -26), 1), Arm((40, -46), 1, "point")),
    "looking_back": (Arm((-20, -26), 1), Arm((19, -25), -1)),
    "nervous": (Arm((-20, -26), 1), Arm((14, -86), -1, "towel")),
    "flashlight": (Arm((-20, -26), 1), Arm((33, -46), 1, "flashlight")),
    "laptop": (Arm((-20, -26), 1), Arm((32, -38), 1)),
    "shrug": (Arm((-27, -56), 1), Arm((27, -56), -1)),
    "arms_crossed": (Arm((8, -34), -1), Arm((-7, -33), 1)),
    "nope": (Arm((-20, -26), 1), Arm((24, -74), 1, "palm")),
    "yep": (Arm((-20, -26), 1), Arm((36, -62), 1, "point", -40)),
    "walking": (Arm((-24, -32), 1), Arm((24, -34), -1)),
    "sitting": (Arm((-17, -26), 1), Arm((18, -27), -1)),
    "sitting_at_table": (Arm((-17, -26), 1), Arm((29, -41), 1)),
    "floating": (Arm((-28, -50), 1, "palm"), Arm((28, -58), -1, "palm")),
    "reaching": (Arm((-20, -30), 1), Arm((28, -68), 1, "palm")),
    "facepalm": (Arm((-20, -26), 1), Arm((8, -70), -1, "palm")),
    "holding": (Arm((-20, -26), 1), Arm((30, -44), 1)),
    "presenting": (Arm((-20, -26), 1), Arm((32, -50), 1, "palm")),
    "arms_up": (Arm((-24, -64), 1, "palm"), Arm((24, -64), -1, "palm")),
}

CROSSED = {"arms_crossed"}
# Bean faces stay quiet: two dots unless the pose is about a feeling.
DEFAULTS = {p: "neutral" for p in ARMS} | {
    "nervous": "nervous",
    "looking_back": "impressed",
    "nope": "disgusted",
    "yep": "happy",
    "shrug": "calm",
    "floating": "shocked",
    "facepalm": "disgusted",
    "arms_up": "panicked",
}
_BODY = "M-13 -58 C-6 -62 6 -62 13 -58 C19 -44 21 -20 20 -8 Q19 -1 11 -1 L-11 -1 Q-19 -1 -20 -8 C-21 -20 -19 -44 -13 -58 Z"
SEAT = "translate(0 -9) scale(1 0.9)"  # a seated bean: a little shorter, up on its stool
SEAT_Y = -9.0
FLOAT_LIFT, FLOAT_TILT = -5.0, -8.0
WOOD = "#8a6a48"
TABLE: Point = (38.0, -34.0)
CROP_BOXES = {"bust": (-28.0, -100.0, 56.0, 56.0), "waist": (-36.0, -100.0, 72.0, 72.0)}
OWN_PROP = ("flashlight", "towel")


def crop_box(pose: str, crop: str) -> tuple[float, float, float, float]:
    return CROP_BOXES[crop]


def _arm(shoulder: Point, arm: Arm, c: FigureColors, color: str, prop: str | None = None) -> tuple[str, Point, Point]:
    hand = reach(shoulder, arm.to, UPPER, FORE)
    elbow = ik(shoulder, hand, UPPER, FORE, arm.bend)
    rot = arm.hand_rot if arm.hand_rot is not None else angle(elbow, hand)
    under, over = held(prop, c, 0) if prop and arm.hand not in OWN_PROP else ("", "")
    parts = []
    if arm.hand == "flashlight":
        parts.append(place(hand, -8, flashlight(c, 0), 0.62))
    if under:
        parts.append(place(hand, 0, under, 0.55))
    parts.append(limb([shoulder, elbow, hand], ARM_W, color, None, 0, radius=4))
    if arm.hand == "point":
        parts.append(place(hand, rot, f'<rect x="0" y="-2.2" width="9" height="4.4" rx="2.2" fill="{color}"/>'))
    elif arm.hand == "palm" and not (under or over):
        parts.append(place(hand, rot, f'<ellipse cx="3" cy="0" rx="6" ry="5.2" fill="{color}"/>'))
    elif arm.hand == "towel":
        parts.append(place(hand, rot, towel(c, 1.6), 0.55))
    if over:
        parts.append(place(hand, rot, over, 0.55))
    lens = local_to_world(hand, -8, LENS, 0.62) if arm.hand == "flashlight" else hand
    return "".join(parts), hand, lens


def draw(
    pose: str,
    c: FigureColors,
    expression: str,
    sid: str,
    *,
    f_head: int = 1,
    accessory: str | None = None,
    prop: str | None = None,
    gaze: str = "ahead",
    bare: bool = False,
) -> tuple[str, dict[str, Point]]:
    back_arm, front_arm = ARMS[pose]
    anchors: dict[str, Point] = {"head": HEAD, "top": (0.0, -92.0)}
    body_c = SUIT if accessory == "space_suit" else c.shirt
    arm_c = mix(body_c, "#000000", 0.16)
    desk = ""
    if pose == "laptop":
        desk, kb = desk_laptop(c, 20, -38, 32, 1.6, lid=22)
        front_arm = Arm(kb, front_arm.bend, front_arm.hand)
        anchors["screen"] = (44.0, -50.0)
    back_m = ""
    if back_arm is not None:
        back_m, bh, _ = _arm((-SHOULDER[0], SHOULDER[1]), back_arm, c, arm_c)
        anchors["back_hand"] = bh
    front_m, fh, lens = _arm(SHOULDER, front_arm, c, arm_c, prop)
    anchors["hand"] = fh
    if front_arm.hand == "flashlight":
        anchors["lens"] = lens
    walking = pose == "walking"
    seated = pose in SEATED
    floating = pose == "floating"
    body = f'<path d="{_BODY}" fill="{body_c}"/>'
    head = f'<circle cx="{fmt(HEAD[0])}" cy="{fmt(HEAD[1])}" r="{fmt(HEAD_R)}" fill="{body_c}"/>'
    f = f_head
    front = gaze == "front"
    off = 0.0 if front else 4.5
    feats = face(
        expression,
        cx=f * off,
        cy=-77.0,
        s=0.62,
        f=f,
        ink="#ffffff",
        white=body_c,
        spread=8.0,
        mouth=False,
        brows=False,
        simple=True,
        look=0 if front else None,
    )
    frame = HeadFrame(HEAD, HEAD_R, f, eyes=(off / 0.667, -1.5), spread=7.4, neck=(0.0, 26.0), outline=0.0)
    under, mid, over = wear(accessory, frame, c)
    trail = ""
    if walking:
        trail = (
            '<path d="M-44 -40 H-30 M-48 -26 H-32 M-42 -54 H-32" stroke="#9a96a6" stroke-width="2.2" '
            'stroke-linecap="round" stroke-opacity="0.6"/>'
        )
    figure = [under, back_m if pose not in CROSSED else "", body, head, mid, feats, over, back_m if pose in CROSSED else "", front_m]
    markup = "".join(figure)
    furniture = ""
    if walking:
        markup = f'<g transform="rotate(6 0 0)">{markup}</g>'
        anchors = {k: local_to_world((0.0, 0.0), 6, v) for k, v in anchors.items()}
    elif seated:
        markup = f'<g transform="{SEAT}">{markup}</g>'
        anchors = {k: (x, y * 0.9 + SEAT_Y) for k, (x, y) in anchors.items()}
        furniture = (
            f'<rect x="-15" y="-9" width="4" height="9" fill="{WOOD}"/><rect x="11" y="-9" width="4" height="9" fill="{WOOD}"/>'
            f'<rect x="-19" y="-12" width="38" height="5" rx="2.5" fill="{WOOD}"/>'
        )
        if pose == "sitting_at_table":
            tx, ty = TABLE
            furniture += (
                f'<rect x="{fmt(tx - 2)}" y="{fmt(ty)}" width="4" height="{fmt(-ty)}" fill="{WOOD}"/>'
                f'<rect x="{fmt(tx - 9)}" y="-3" width="18" height="3" rx="1.5" fill="{WOOD}"/>'
                f'<rect x="{fmt(tx - 17)}" y="{fmt(ty)}" width="34" height="4.5" rx="2" fill="#a97b4f"/>'
            )
            anchors["table"] = (tx + 6.0, ty)
    elif floating:
        markup = f'<g transform="translate(0 {fmt(FLOAT_LIFT)}) rotate({fmt(FLOAT_TILT)} 0 -50)">{markup}</g>'
        turned = {k: local_to_world((0.0, -50.0), FLOAT_TILT, (x, y + 50.0)) for k, (x, y) in anchors.items()}
        anchors = {k: (x, y + FLOAT_LIFT) for k, (x, y) in turned.items()}
    if bare:  # the scene has its own furniture
        return trail + desk + markup, anchors
    return shadow(24, c.ink) + trail + desk + furniture + markup, anchors
