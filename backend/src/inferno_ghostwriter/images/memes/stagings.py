"""Code-staged meme formats: the famous layouts drawn faithfully, every time, with our own cast.

A staging fixes what makes a format recognizable: the panels, the camera framing (a wide shot, a waist-up two-shot, a
head-and-shoulders close-up), who stands where, each beat's pose and expression, what each role wears and holds, and
the place it happens with its set dressing. Claude casts the roles (which of our characters plays each one) and writes
the words. So "Right? Right?" is always the two-shot by the lake, then the hopeful close-up, then the blank stare, then
the frozen smile, and This is fine is always the dog in a bowler in an armchair by a mug in a burning room.

A fix or an edit may restage a role beat by beat (``Cast`` keys such as ``expression@2``, see :func:`ch` and
:data:`BEATS`): its pose, expression, accessory and prop.

Comics use the same machinery from Claude's per-panel choices (``PanelPick``): characters, expressions, poses and a
backdrop from the kit's catalog, never freehand art.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

from inferno_ghostwriter.images.figures import FigureColors
from inferno_ghostwriter.images.figures.base import fmt as num
from inferno_ghostwriter.images.figures.base import limb
from inferno_ghostwriter.images.figures.line import W as LINE_W
from inferno_ghostwriter.images.kit import props as kp
from inferno_ghostwriter.images.kit.props import Stage
from inferno_ghostwriter.images.memes.cast import ACCESSORIES, EXPRESSIONS, POSES, PROPS, Character, Placed, colors_for, draw, kind_of
from inferno_ghostwriter.images.memes.formats import Box, MemeFormat
from inferno_ghostwriter.images.palettes import mix

DOG_PAW = "#c98b3c"  # the reaching paw when a dog plays the Two Buttons chooser

# One cast pick per role: kind plus optional overrides (validated): ``expression``, ``accessory``, ``pose``, ``prop``
# for the whole meme, and the same keys with ``@N`` for beat N only (``expression@2``).
Cast = dict[str, dict[str, str]]
BEAT_KEYS = ("expression", "pose", "accessory", "prop")
_ALLOWED: dict[str, Any] = {"expression": EXPRESSIONS, "pose": POSES, "accessory": ACCESSORIES, "prop": PROPS}


@dataclass(frozen=True)
class CastRole:
    name: str
    default: str  # kind
    hint: str
    accessory: str = "none"


def _pick(cast: Cast, role: str, default: str) -> dict[str, str]:
    """The validated pick for a role: its kind and whatever overrides it carries (unknown values are dropped)."""
    raw = cast.get(role) or {}
    # People or a dog play every role; any retired kind (ghost, robot, cat) reads as a person. A role nobody cast
    # keeps the format's own default (the dog of This is Fine).
    kind = kind_of(raw.get("kind")) if raw.get("kind") else kind_of(default)
    out: dict[str, str] = {"kind": kind}
    for key, value in raw.items():
        base = key.split("@", 1)[0]
        if base in _ALLOWED and isinstance(value, str) and value in _ALLOWED[base]:
            out[key] = value
    return out


def ch(
    cast: Cast,
    role: str,
    default: str,
    expression: str,
    pose: str = "stand",
    facing: str = "right",
    accessory: str = "none",
    prop: str = "none",
    variant: int = 0,
    *,
    fixed_expression: bool = True,
    beat: int = 1,
    gaze: str = "ahead",
    crop: str = "",
    view: str = "front",
    bare: bool = False,
) -> Character:
    """A cast member for one beat of a staging.

    The beat's expression and pose are the joke, so a pick's plain ``expression`` only counts where the role's
    expression is open (``fixed_expression`` False); a restage changes a beat with ``expression@N`` / ``pose@N``. An
    accessory or prop the author or Claude picked replaces the staging's default, for the whole meme or one beat."""
    pick = _pick(cast, role, default)

    def chosen(key: str, fallback: str, *, whole: bool = True) -> str:
        at = pick.get(f"{key}@{beat}")
        if at is not None:
            return at
        return pick.get(key, fallback) if whole else fallback

    posed = chosen("pose", pose, whole=False)
    if crop and posed == "stand" and kind_of(pick["kind"]) == "dog":
        posed = "sit"  # a dog in a close-up sits up, so its head and chest are framed like a person's
    return Character(
        pick["kind"],
        chosen("expression", expression, whole=not fixed_expression),
        posed,
        facing,
        chosen("accessory", accessory),
        chosen("prop", prop),
        variant,
        label=role,
        gaze=gaze,
        crop=crop,
        view=view,
        bare=bare,
    )


def put(st: Stage, c: Character, x: float, y: float, height: float) -> Placed:
    """Place a cast member in the scene's scheme and look (see ``cast.draw`` for what x, y and height mean)."""
    return draw(c, x, y, height, sch=st.sch, look=st.look)


def is_dog(c: Character) -> bool:
    return kind_of(c.kind) == "dog"


def close_up(st: Stage, c: Character, x: float, bottom: float, height: float) -> Placed:
    """A close-up (``c.crop``) whose frame is ``height`` tall with its bottom edge on ``bottom``. A dog's head-and-
    shoulders frame is wider than a person's, so it is drawn a little smaller to sit in the same space."""
    return put(st, c, x, bottom, height * (0.8 if is_dog(c) and c.crop == "bust" else 1.0))


# Figure units from a seated person's feet up to the seat, and from the seat up to the top of the head.
SEAT_UNITS, SITTING_UNITS, FIGURE_UNITS = 41.0, 127.0, 205.0


def seat(st: Stage, c: Character, x: float, seat_y: float, above: float) -> Placed:
    """Sit a cast member on a seat whose top is at ``seat_y``, rising ``above`` pixels over it (the scene draws the
    chair). A person's legs hang below the seat; a dog sits on it."""
    if is_dog(c):
        return put(st, c, x, seat_y, above * 90.0 / 81.0)
    scale = above / SITTING_UNITS
    return put(st, c, x, seat_y + SEAT_UNITS * scale, FIGURE_UNITS * scale)


def clip(box: Box, body: str, cid: str) -> str:
    x, y, w, h = box
    return f'<clipPath id="{cid}"><rect x="{x}" y="{y}" width="{w}" height="{h}"/></clipPath><g clip-path="url(#{cid})">{body}</g>'


def _panels_of(fmt: MemeFormat) -> list[Box]:
    from inferno_ghostwriter.images.memes.formats import _panels

    w, h = fmt.size
    if fmt.id in ("right_right", "comic_grid_4"):
        return _panels(w, h, 2, 2, 18)
    if fmt.id in ("comic_strip_3", "shocked_strip"):
        return _panels(w, h, 3, 1, 18)
    if fmt.id == "this_is_fine_2":
        return _panels(w, h, 2, 1, 18)
    return [(0, 0, w, h)]


# -- the classics ------------------------------------------------------------------------------------------------------


def right_right(fmt: MemeFormat, words: dict[str, str], cast: Cast, st: Stage) -> str:
    p1, p2, p3, p4 = _panels_of(fmt)
    out = []
    # Panel 1: the waist-up two-shot by the lake, the confident one (left) and the hopeful one (right) face to face.
    x, y, w, h = p1
    body = [kp.lakeside(st, p1, horizon=0.62)]
    a = ch(cast, "confident", "person", "smug", "stand", "right", beat=1, crop="waist", view="three_quarter")
    # The hopeful one wears her hair up with a bow, so the two read as two people at a glance in every panel.
    b = ch(cast, "hopeful", "person", "beaming", "stand", "left", accessory="bow", variant=1, beat=1, crop="waist", view="three_quarter")
    body.append(close_up(st, a, x + w * 0.27, y + h, h * 0.62).svg)
    body.append(close_up(st, b, x + w * 0.73, y + h, h * 0.62).svg)
    out.append(clip(p1, "".join(body), f"{st.prefix}-rr0"))
    # Panels 2-4: head-and-shoulders close-ups, three-quarter on. The words stay the same; only the faces change.
    for i, (box, role, expr, facing) in enumerate(
        (
            (p2, "hopeful", "hopeful", "left"),
            (p3, "confident", "blank", "right"),
            # The punchline: still smiling, but the eyes have understood.
            (p4, "hopeful", "frozen_smile", "left"),
        ),
        start=1,
    ):
        x, y, w, h = box
        c = ch(
            cast,
            role,
            "person",
            expr,
            "stand",
            facing,
            accessory="bow" if role == "hopeful" else "none",
            variant=1 if role == "hopeful" else 0,
            beat=i + 1,
            crop="bust",
            view="three_quarter",
        )
        body = [kp.lakeside(st, (x - w * 0.5, y - h * 0.35, w * 2, h * 1.6), horizon=0.6)]
        body.append(close_up(st, c, x + w * 0.5, y + h, h * 0.66).svg)
        out.append(clip(box, "".join(body), f"{st.prefix}-rr{i}"))
    return "".join(out)


def _fine_room(st: Stage, box: kp.Box, *, intensity: float = 1.0) -> str:
    """The burning room with the armchair on the right and the side table with its mug on the left. The kit's painted
    room has its own furniture (mirrored so the chair is where the character sits); the code room gets ours."""
    x, y, w, h = box
    if "burning_room" in st.settings:
        from inferno_ghostwriter.images.memes.settings import image_svg

        return image_svg(st.settings["burning_room"], box, flip=True)
    out = [kp.burning_room(st, box, intensity)]
    out.append(kp.armchair(st, x + w * 0.62, y + h * 0.82, h * 0.5))
    out.append(kp.round_table(st, x + w * 0.2, y + h * 0.68, h * 0.42, h * 0.3))
    out.append(kp.mug(st, x + w * 0.2, y + h * 0.69, h / 520, "#f4f1ea"))
    return "".join(out)


def this_is_fine(fmt: MemeFormat, words: dict[str, str], cast: Cast, st: Stage) -> str:
    w, h = fmt.size
    box = (0, 0, w, h)
    body = [_fine_room(st, box)]
    # The dog in the bowler sits in the armchair, wide-eyed and smiling, while the room burns.
    dog = ch(cast, "calm_one", "dog", "unbothered", "sit", "left", accessory="bowler", variant=1, beat=1, bare=True)
    body.append(seat(st, dog, w * 0.62, h * 0.84, h * 0.58).svg)
    if "burning_room" not in st.settings:
        body.append(kp.flame(w * 0.42, h * 1.02, 110, 190, "#ed6925") + kp.flame(w * 0.9, h * 1.02, 120, 220, "#fb9b06"))
    return clip(box, "".join(body), f"{st.prefix}-tif")


def this_is_fine_2(fmt: MemeFormat, words: dict[str, str], cast: Cast, st: Stage) -> str:
    a, b = _panels_of(fmt)
    out = []
    x, y, w, h = a
    # Panel 1, the wide shot: the dog in its armchair, the mug on the table, fire everywhere.
    wide = (x - w * 0.22, y, w * 1.44, h)
    body = [_fine_room(st, wide)]
    dog = ch(cast, "calm_one", "dog", "unbothered", "sit", "left", accessory="bowler", variant=1, beat=1, bare=True)
    body.append(seat(st, dog, wide[0] + wide[2] * 0.62, y + h * 0.84, h * 0.58).svg)
    out.append(clip(a, "".join(body), f"{st.prefix}-tf1"))
    # Panel 2, the close-up: the same dog, mug in paw, saying it.
    x, y, w, h = b
    near = (x - w * 0.9, y - h * 0.55, w * 2.2, h * 1.7)
    body = [kp.burning_room(st, near, intensity=1.25) if "burning_room" not in st.settings else _fine_room(st, near)]
    dog = ch(
        cast, "calm_one", "dog", "happy", "sit_hold", "left", accessory="bowler", prop="mug", variant=1, beat=2, crop="bust", bare=True
    )
    body.append(close_up(st, dog, x + w * 0.56, y + h * 0.84, h * 0.6).svg)
    out.append(clip(b, "".join(body), f"{st.prefix}-tf2"))
    return "".join(out)


def expanding_brain(fmt: MemeFormat, words: dict[str, str], cast: Cast, st: Stage) -> str:
    return "".join(kp.head_profile(st, (540, i * 330, 540, 330), i + 1) for i in range(4))


def nope_yep(fmt: MemeFormat, words: dict[str, str], cast: Cast, st: Stage) -> str:
    yellow = "#fbd34a"
    out = []
    # Waist up on yellow, in the puffer jacket. Top: head turned away, palm up against the thing on the right.
    # Bottom: facing it, the pleased point.
    for i, (expr, pose) in enumerate((("nope", "block_back"), ("smug", "approve"))):
        box = (0, i * 540, 540, 540)
        body = [kp.wash(st, box, kp.gradient_rect(st, box, mix(yellow, "#ffffff", 0.25), mix(yellow, "#f08a24", 0.12)))]
        c = ch(cast, "chooser", "person", expr, pose, "right", accessory="beard", beat=i + 1, crop="waist")
        body.append(close_up(st, c, 238, i * 540 + 556, 560).svg)
        out.append(clip(box, "".join(body), f"{st.prefix}-ny{i}"))
    return "".join(out)


def mix_hex(a: str, b: str, t: float) -> str:
    return mix(a, b, t)


def pointing_twins(fmt: MemeFormat, words: dict[str, str], cast: Cast, st: Stage) -> str:
    w, h = fmt.size
    box = (0, 0, w, h)
    body = [kp.warehouse(st, box)]
    # Two identical figures, mirror images, each pointing at the other across the loading dock.
    for fx, facing in ((0.31, "right"), (0.69, "left")):
        c = ch(cast, "twin", "person", "shocked", "point", facing, accessory="hood", beat=1)
        body.append(put(st, c, w * fx, h * 0.95, h * 0.72).svg)
    return clip(box, "".join(body), f"{st.prefix}-pt")


def distracted(fmt: MemeFormat, words: dict[str, str], cast: Cast, st: Stage) -> str:
    w, h = fmt.size
    box = (0, 0, w, h)
    body = [kp.street(st, box)]
    # Seen from the thighs up, walking toward the camera. The passer-by in the red dress walks off to the left; the
    # partner on the right glares at him, a hand out for his arm; he walks with her but looks back over his shoulder.
    shiny = ch(cast, "shiny", "person", "happy", "walk", "left", variant=2, beat=1)
    partner = ch(cast, "partner", "person", "grumpy", "hold", "left", variant=1, beat=1)
    man = ch(cast, "distracted", "person", "mind_blown", "look_back", "right", beat=1)
    for c, fx, size in ((shiny, 0.2, 1.0), (partner, 0.82, 0.97), (man, 0.53, 1.03)):
        # A dog is as long as it is tall, so three of them stand whole on the pavement instead.
        big, feet = (h * 0.5, h * 0.93) if is_dog(c) else (h * 1.12, h * 1.13)
        body.append(put(st, c, w * fx, feet, big * size).svg)
    return clip(box, "".join(body), f"{st.prefix}-ds")


def two_buttons(fmt: MemeFormat, words: dict[str, str], cast: Cast, st: Stage) -> str:
    top = (0, 0, 1080, 700)
    panel = "#6f7d93"
    out = [kp.wash(st, top, kp.gradient_rect(st, top, "#8a97ab", panel))]
    out.append(kp.big_button(st, 300, 305))
    out.append(kp.big_button(st, 780, 275))
    c = ch(cast, "chooser", "person", "sweating", "wipe", "left", beat=1)
    # The man in blue is his own look (a person cast as the chooser); a dog keeps its own colors.
    man = Character(
        c.kind, c.expression, c.pose, "left", c.accessory, c.prop, c.variant, "sweater" if kind_of(c.kind) == "person" else c.label
    )
    out.append(clip(top, _reaching_hand(colors_for(man, st.sch, st.look), kind_of(c.kind)), f"{st.prefix}-tbh"))
    bottom = (0, 700, 1080, 600)
    body = [kp.wash(st, bottom, kp.gradient_rect(st, bottom, "#fde2b8", "#f7c98a"))]
    # Chest up, a little off centre, facing left so the cloth hand is on the far side and his worried face reads.
    body.append(put(st, man, 560, 700 + 1080, 1060).svg)
    out.append(clip(bottom, "".join(body), f"{st.prefix}-tbs"))
    return "".join(out)


def _reaching_hand(colors: FigureColors, kind: str) -> str:
    """The Two Buttons hand reaching up from the bottom edge, finger hovering between the buttons, drawn in figure
    units at the same scale and in the same colors as the sweating man below, so the arm is visibly his."""
    s = 1060 / 205  # the bottom panel's figure scale
    ink, w = colors.ink, LINE_W
    skin = colors.skin if kind == "person" else DOG_PAW
    sleeve = colors.shirt if kind == "person" else skin
    # Local units: x = 0 at the hand, y up is negative; the arm enters from the bottom edge (y ~ +44 at 700 px).
    arm = [(10.0, 50.0), (6.0, 24.0), (0.0, 0.0)]
    parts = [limb(arm, 10.5, skin, ink, w)]
    if kind == "person":
        parts.append(limb([(10.0, 50.0), (8.6, 40.0)], 14, sleeve, ink, w))  # the blue cuff at the frame edge
    st_ = f'stroke="{ink}" stroke-width="{num(w)}" stroke-linejoin="round"'
    parts.append(f'<rect x="-3.2" y="-22" width="6.4" height="18" rx="3.2" fill="{skin}" {st_}/>')  # the finger
    parts.append(f'<ellipse cx="0" cy="-2" rx="7.8" ry="8.4" fill="{skin}" {st_}/>')  # the fist
    parts.append(f'<path d="M-6 -4 Q-1 -1 5 -4" fill="none" stroke="{ink}" stroke-width="1.2" stroke-opacity="0.5"/>')
    hand = f'<g transform="translate(548 470) scale({num(s)})">{"".join(parts)}</g>'
    drops = "".join(
        f'<path d="M{dx},{dy} c8,12 9,22 0,25 c-9,-3 -8,-13 0,-25 z" fill="#9bd8ff" stroke="#3a86c8" stroke-width="2"/>'
        for dx, dy in ((470, 430), (626, 420), (500, 520))
    )
    return hand + drops


def _portrait(st: Stage, c: Character, cx: float, cy: float, r: float, cid: str, fill: str = "#ffffff") -> str:
    """A head-and-shoulders portrait in a round frame (the faces on the bell curve)."""
    ink = st.p.line if st.p.line != "none" else "#1d1726"
    figure = close_up(st, c, cx, cy + r, r * 2.0).svg
    return (
        f'<circle cx="{num(cx)}" cy="{num(cy)}" r="{num(r)}" fill="{fill}"/>'
        f'<clipPath id="{cid}"><circle cx="{num(cx)}" cy="{num(cy)}" r="{num(r)}"/></clipPath><g clip-path="url(#{cid})">{figure}</g>'
        f'<circle cx="{num(cx)}" cy="{num(cy)}" r="{num(r)}" fill="none" stroke="{ink}" stroke-width="6"/>'
    )


def midwit(fmt: MemeFormat, words: dict[str, str], cast: Cast, st: Stage) -> str:
    out = []
    # Three faces on the curve: the grinning simple one, the crying overthinker in glasses at the peak, the hooded sage.
    for i, (role, expr, pose, acc, (cx, cy, r), variant, facing) in enumerate(
        (
            ("beginner", "beaming", "stand", "none", (200, 560, 150), 0, "right"),
            ("midwit", "sad", "stand", "glasses", (700, 400, 150), 1, "right"),
            ("expert", "calm", "stand", "hood", (1200, 560, 150), 2, "left"),
        )
    ):
        c = ch(cast, role, "person", expr, pose, facing, accessory=acc, variant=variant, beat=1, crop="bust", gaze="front")
        tint = mix("#ffffff", st.sch.accent(i), 0.18)
        out.append(_portrait(st, c, cx, cy, r, f"{st.prefix}-mw{i}", tint))
    return "".join(out)


def gru_plan(fmt: MemeFormat, words: dict[str, str], cast: Cast, st: Stage) -> str:
    from inferno_ghostwriter.images.memes.formats import _panels

    out = []
    pw = 1200 // 2 - 18
    # Waist up beside the flipchart: three confident beats to the audience, then the double-take at his own board.
    beats = (
        ("determined", "present", "front"),
        ("beaming", "present", "front"),
        ("smug", "present", "front"),
        ("puzzled", "chin", "ahead"),
    )
    for i, (x, y, _w, h) in enumerate(_panels(1200, 900, 2, 2, 12)):
        expr, pose, gaze = beats[i]
        box = (x, y, pw, h)
        c = ch(cast, "planner", "person", expr, pose, "right", accessory="scarf", beat=i + 1, crop="waist", gaze=gaze)
        body = [kp.lair(st, box), kp.flipchart(st, (x + 304, y + 46, 262, h - 60))]
        body.append(close_up(st, c, x + 150, y + h, h * 0.8).svg)
        out.append(clip(box, "".join(body), f"{st.prefix}-gp{i}"))
    return "".join(out)


def always_has_been(fmt: MemeFormat, words: dict[str, str], cast: Cast, st: Stage) -> str:
    w, h = fmt.size
    box = (0, 0, w, h)
    body = [kp.space(st, box)]
    body.append(kp.earth(st, 250, h * 0.78, 400))
    # Two astronauts adrift over the Earth: the one in front has just seen it, the one behind already knew.
    front = ch(cast, "realizer", "person", "shocked", "float", "left", accessory="space_suit", beat=1, bare=True)
    behind = ch(cast, "knower", "person", "deadpan", "point", "left", accessory="space_suit", variant=1, beat=1, bare=True)
    body.append(put(st, front, w * 0.56, h * 0.98, h * 0.7).svg)
    body.append(put(st, behind, w * 0.86, h * 1.1, h * 0.62).svg)
    return clip(box, "".join(body), f"{st.prefix}-ahb")


def change_my_mind(fmt: MemeFormat, words: dict[str, str], cast: Cast, st: Stage) -> str:
    w, h = fmt.size
    box = (0, 0, w, h)
    body = [kp.campus(st, box, horizon=0.56)]
    # The debater sits behind a folding table on the lawn, mug in hand, the sign hanging off the table's front.
    c = ch(cast, "debater", "person", "smug", "sit_hold", "right", prop="mug", beat=1, gaze="front", bare=True)
    table_top, scale = 470.0, 2.75
    seat_y = table_top + (70.0 - SEAT_UNITS) * scale  # the figure's own table height puts its forearms on ours
    body.append(seat(st, c, 520, seat_y, SITTING_UNITS * scale).svg)
    body.append(kp.folding_table(st, 610, table_top, 660))
    body.append(kp.sign_board(st, (340, table_top + 16, 540, 215)))
    return clip(box, "".join(body), f"{st.prefix}-cmm")


def is_this_a(fmt: MemeFormat, words: dict[str, str], cast: Cast, st: Stage) -> str:
    w, h = fmt.size
    box = (0, 0, w, h)
    body = [kp.garden(st, box)]
    # Waist up, in glasses, an open palm lifted toward the glowing butterfly it is about to misname.
    c = ch(cast, "misjudger", "person", "mind_blown", "present", "right", accessory="glasses", beat=1, crop="waist")
    # The frame's bottom edge (the waist) sits above the caption; the hips run on behind it, so the label has a chest.
    placed = close_up(st, c, 250, h * 0.83, h * 0.8)
    body.append(placed.svg)
    hx, hy = placed.anchors.get("hand", (640.0, 420.0))
    body.append(kp.butterfly(st, max(hx + 190, 780), min(hy - 150, 360), 105))
    return clip(box, "".join(body), f"{st.prefix}-ita")


def shocked_strip(fmt: MemeFormat, words: dict[str, str], cast: Cast, st: Stage) -> str:
    a, b, c3 = _panels_of(fmt)
    out = []
    x, y, w, h = a
    # Panel 1: the proud choice, waist up, arms folded.
    proud = ch(cast, "decider", "person", "beaming", "proud", "right", beat=1, crop="waist", gaze="front")
    body = [kp.office(st, a), close_up(st, proud, x + w * 0.5, y + h, h * 0.62).svg]
    out.append(clip(a, "".join(body), f"{st.prefix}-ss1"))
    # Panel 2: the consequence, ignored: the chart falls and something burns while they type on.
    x, y, w, h = b
    body = [
        kp.office(st, b),
        kp.screen(st, (x + w * 0.06, y + h * 0.44, w * 0.36, h * 0.27), "down"),
        kp.object_(st, "fire", (x + w * 0.1, y + h * 0.78, 90, 80)),
    ]
    typing = ch(cast, "decider", "person", "happy", "sit_type", "left", beat=2)
    body.append(put(st, typing, x + w * 0.74, y + h * 0.98, h * 0.6).svg)
    out.append(clip(b, "".join(body), f"{st.prefix}-ss2"))
    # Panel 3: the shocked close-up, staring out at us.
    x, y, w, h = c3
    shocked = ch(cast, "decider", "person", "shocked", "stand", "right", beat=3, crop="bust", gaze="front")
    body = [kp.plain(st, c3, tone=0.35), close_up(st, shocked, x + w * 0.5, y + h, h * 0.66).svg]
    out.append(clip(c3, "".join(body), f"{st.prefix}-ss3"))
    return "".join(out)


def classic_caption(fmt: MemeFormat, words: dict[str, str], cast: Cast, st: Stage) -> str:
    w, h = fmt.size
    box = (0, 0, w, h)
    # One big reaction, waist up, looking straight at us (its expression, pose, accessory and prop are open).
    star = _pick(cast, "star", "person")
    pose = star.get("pose@1", star.get("pose", "stand"))
    c = Character(
        star["kind"],
        star.get("expression@1", star.get("expression", "deadpan")),
        "sit" if pose == "stand" and kind_of(star["kind"]) == "dog" else pose,  # a dog sits up for its close-up
        "right",
        star.get("accessory@1", star.get("accessory", "none")),
        star.get("prop@1", star.get("prop", "none")),
        gaze="front",
        crop="waist",
    )
    body = [kp.plain(st, box, tone=0.25), close_up(st, c, w / 2, h * 0.96, h * 0.76).svg]
    return clip(box, "".join(body), f"{st.prefix}-cc")


def panik_kalm_panik(fmt: MemeFormat, words: dict[str, str], cast: Cast, st: Stage) -> str:
    out = []
    # Three head-and-shoulders close-ups of the same bald head: panic (cold), calm (plain), panic again (red).
    tints = ("#b9d4f2", "#f4f1ea", "#f2a39b")
    for i, (expr, pose) in enumerate((("panic", "arms_up"), ("calm", "stand"), ("panic", "arms_up"))):
        box = (540, i * 360, 540, 360)
        x, y, w, h = box
        body = [kp.wash(st, box, kp.gradient_rect(st, box, mix(tints[i], "#ffffff", 0.35), tints[i]))]
        c = ch(cast, "reactor", "person", expr, pose, "right", beat=i + 1, crop="bust", gaze="front")
        body.append(close_up(st, c, x + w / 2, y + h * 1.04, h * 0.98).svg)
        out.append(clip(box, "".join(body), f"{st.prefix}-pkp{i}"))
    return "".join(out)


def running_away_balloon(fmt: MemeFormat, words: dict[str, str], cast: Cast, st: Stage) -> str:
    w, h = fmt.size
    a = (0, 0, w // 2 - 9, h)
    b = (w // 2 + 9, 0, w // 2 - 9, h)
    out = []
    # Panel 1: up on the toes, reaching for the balloon.
    x, y, pw, ph = a
    body = [kp.meadow(st, a, horizon=0.72), kp.object_(st, "balloon", (x + pw * 0.66, y + ph * 0.04, 150, 320))]
    chaser = ch(cast, "chaser", "person", "hopeful", "reach", "right", beat=1)
    body.append(put(st, chaser, x + pw * 0.36, y + ph * 0.82, ph * 0.62).svg)
    out.append(clip(a, "".join(body), f"{st.prefix}-rb1"))
    # Panel 2: still reaching, in tears, held back from behind while the balloon drifts off.
    x, y, pw, ph = b
    body = [kp.meadow(st, b, horizon=0.72), kp.object_(st, "balloon", (x + pw * 0.78, y - ph * 0.08, 120, 260))]
    holder = ch(cast, "holder", "person", "determined", "hold_both", "right", variant=1, beat=2)
    body.append(put(st, holder, x + pw * 0.3, y + ph * 0.82, ph * 0.62).svg)
    chaser = ch(cast, "chaser", "person", "sad", "reach", "right", beat=2)
    body.append(put(st, chaser, x + pw * 0.47, y + ph * 0.82, ph * 0.62).svg)
    out.append(clip(b, "".join(body), f"{st.prefix}-rb2"))
    return "".join(out)


# -- comics: drawn from Claude's per-panel picks -------------------------------------------------------------------------

POSITIONS = {"left": 0.26, "center": 0.5, "right": 0.74, "far_left": 0.16, "far_right": 0.84}


def _id(value: object, allowed: object, default: str) -> str:
    """A catalog id from Claude's pick, or the default when it is not one."""
    return value if isinstance(value, str) and value in allowed else default  # type: ignore[operator]


def comic(fmt: MemeFormat, words: dict[str, str], cast: Cast, st: Stage, panels: list[dict] | None = None) -> str:
    out = []
    picks = panels or []
    for i, box in enumerate(_panels_of(fmt)):
        x, y, w, h = box
        pick = picks[i] if i < len(picks) and isinstance(picks[i], dict) else {}
        backdrop = _id(pick.get("backdrop"), kp.BACKDROPS, "office")
        fn = kp.BACKDROPS[backdrop]
        body = [fn(st, box)]
        for prop in (pick.get("props") or [])[:2]:
            name = prop.get("name", "") if isinstance(prop, dict) else ""
            if name in kp.PROP_HINTS:
                px = POSITIONS.get(prop.get("position", "center"), 0.5)
                body.append(kp.object_(st, name, (x + w * px - w * 0.14, y + h * 0.6, w * 0.28, h * 0.32)))
        chars = [c for c in (pick.get("characters") or []) if isinstance(c, dict)][:3] or [{"kind": "person", "expression": "happy"}]
        close = pick.get("shot") == "close_up" and len(chars) == 1
        for k, c in enumerate(chars):
            kind = kind_of(c.get("kind"), "person")
            role = c.get("role") or kind
            # The same role keeps the same variant in every panel, so a character looks the same throughout.
            variant = int(c.get("variant", 0)) if str(c.get("variant", "0")).isdigit() else 0
            default_pos = ("left", "right", "center")[k] if len(chars) > 1 else "center"
            pos = POSITIONS.get(c.get("position", default_pos), 0.5)
            facing = _id(c.get("facing"), ("left", "right"), "right" if pos < 0.5 else "left")
            character = Character(
                kind,
                _id(c.get("expression"), EXPRESSIONS, "happy"),
                _id(c.get("pose"), POSES, "stand"),
                facing,
                _id(c.get("accessory"), ACCESSORIES, "none"),
                _id(c.get("prop"), PROPS, "none"),
                variant,
                str(role),
                crop="bust" if close else "",
            )
            if close:  # a real close-up: the head and shoulders fill the panel under the bubble
                body.append(close_up(st, character, x + w * 0.5, y + h, h * 0.66).svg)
            else:
                body.append(put(st, character, x + w * pos, y + h * 0.97, h * (0.6 if len(chars) > 1 else 0.64)).svg)
        out.append(clip(box, "".join(body), f"{st.prefix}-cm{i}"))
    return "".join(out)


Staging = Callable[[MemeFormat, dict[str, str], Cast, Stage], str]

STAGINGS: dict[str, Staging] = {
    "right_right": right_right,
    "this_is_fine": this_is_fine,
    "this_is_fine_2": this_is_fine_2,
    "expanding_brain": expanding_brain,
    "nope_yep": nope_yep,
    "pointing_twins": pointing_twins,
    "distracted": distracted,
    "two_buttons": two_buttons,
    "midwit_bell_curve": midwit,
    "gru_plan": gru_plan,
    "always_has_been": always_has_been,
    "change_my_mind": change_my_mind,
    "is_this_a": is_this_a,
    "shocked_strip": shocked_strip,
    "classic_caption": classic_caption,
    "panik_kalm_panik": panik_kalm_panik,
    "running_away_balloon": running_away_balloon,
}
COMICS = ("comic_strip_3", "comic_grid_4")

# Who can be cast in each format (role -> default kind, hint). Formats not listed have one role, "star".
ROLES: dict[str, tuple[CastRole, ...]] = {
    "right_right": (
        CastRole("confident", "person", "makes the grand claim (left)"),
        CastRole("hopeful", "person", "asks 'right?' (right)", "bow"),
    ),
    "this_is_fine": (CastRole("calm_one", "dog", "sits calmly in the fire (the original is a dog)", "bowler"),),
    "this_is_fine_2": (CastRole("calm_one", "dog", "sits calmly in the fire (the original is a dog)", "bowler"),),
    "nope_yep": (CastRole("chooser", "person", "rejects, then approves", "beard"),),
    "pointing_twins": (CastRole("twin", "person", "both identical twins, in the same red hood and blue trousers", "hood"),),
    "distracted": (
        CastRole("distracted", "person", "the one turning to look"),
        CastRole("shiny", "person", "the shiny passer-by"),
        CastRole("partner", "person", "the outraged partner"),
    ),
    "two_buttons": (CastRole("chooser", "person", "sweats over the choice"),),
    "midwit_bell_curve": (
        CastRole("beginner", "person", "left tail"),
        CastRole("midwit", "person", "the overthinker at the peak", "glasses"),
        CastRole("expert", "person", "the serene expert", "hood"),
    ),
    "gru_plan": (CastRole("planner", "person", "presents the plan", "scarf"),),
    "always_has_been": (
        CastRole("realizer", "person", "the shocked astronaut", "space_suit"),
        CastRole("knower", "person", "the calm astronaut behind", "space_suit"),
    ),
    "change_my_mind": (CastRole("debater", "person", "sits behind the sign"),),
    "is_this_a": (CastRole("misjudger", "person", "mislabels the butterfly", "glasses"),),
    "shocked_strip": (CastRole("decider", "person", "makes the choice, then is shocked"),),
    "classic_caption": (CastRole("star", "person", "the reaction (pick an expression)"),),
    "panik_kalm_panik": (CastRole("reactor", "person", "panics, calms, panics"),),
    "running_away_balloon": (CastRole("chaser", "person", "reaches for the balloon"), CastRole("holder", "person", "holds them back")),
}

# The beats of each staged classic, in order (beat 1 first): what a restage may change beat by beat. Each line names
# the role in the beat with its staged pose and expression.
BEATS: dict[str, tuple[str, ...]] = {
    "right_right": (
        "panel 1, the two-shot: `confident` (stand, smug) and `hopeful` (stand, beaming)",
        "panel 2, close-up: `hopeful` (stand, hopeful)",
        "panel 3, close-up: `confident` (stand, blank)",
        "panel 4, close-up: `hopeful` (stand, frozen_smile)",
    ),
    "this_is_fine": ("the room: `calm_one` (sit, unbothered)",),
    "this_is_fine_2": (
        "panel 1, the wide shot: `calm_one` (sit, unbothered)",
        "panel 2, the close-up: `calm_one` (sit_hold, happy, a mug)",
    ),
    "nope_yep": ("top row: `chooser` (block_back, nope)", "bottom row: `chooser` (approve, smug)"),
    "pointing_twins": ("the stand-off: both `twin`s (point, shocked)",),
    "distracted": ("the street: `shiny` (walk, happy), `distracted` (look_back, mind_blown), `partner` (hold, grumpy)",),
    "two_buttons": ("the close-up under the buttons: `chooser` (wipe, sweating)",),
    "midwit_bell_curve": ("the curve: `beginner` (beaming), `midwit` (sad), `expert` (calm); portraits, so poses do not show",),
    "gru_plan": (
        "panel 1: `planner` (present, determined)",
        "panel 2: `planner` (present, beaming)",
        "panel 3: `planner` (present, smug)",
        "panel 4, the double-take at the board: `planner` (chin, puzzled)",
    ),
    "always_has_been": ("orbit: `realizer` (float, shocked) and `knower` (point, deadpan)",),
    "change_my_mind": ("the lawn: `debater` (sit_hold, smug, a mug)",),
    "is_this_a": ("the garden: `misjudger` (present, mind_blown)",),
    "shocked_strip": (
        "panel 1: `decider` (proud, beaming)",
        "panel 2: `decider` (sit_type, happy)",
        "panel 3, the close-up: `decider` (stand, shocked)",
    ),
    "classic_caption": ("the one shot: `star` (stand; its expression is open)",),
    "panik_kalm_panik": ("row 1: `reactor` (arms_up, panic)", "row 2: `reactor` (stand, calm)", "row 3: `reactor` (arms_up, panic)"),
    "running_away_balloon": (
        "panel 1: `chaser` (reach, hopeful)",
        "panel 2: `chaser` (reach, sad) and `holder` (hold_both, determined)",
    ),
}


def is_staged(format_id: str) -> bool:
    return format_id in STAGINGS or format_id in COMICS


def stage_art(fmt: MemeFormat, words: dict[str, str], cast: Cast, st: Stage, panels: list[dict] | None = None) -> str:
    """The art layer for a staged format, with its defs; '' for formats with no staging."""
    if fmt.id in COMICS:
        art = comic(fmt, words, cast, st, panels)
    elif fmt.id in STAGINGS:
        art = STAGINGS[fmt.id](fmt, words, cast, st)
    else:
        return ""
    return st.defs() + art


def roles_menu(format_id: str) -> str:
    roles = ROLES.get(format_id)
    if not roles:
        return ""
    return "; ".join(
        f"`{r.name}` ({r.hint}, default {r.default}" + (f", wears `{r.accessory}`" if r.accessory != "none" else "") + ")" for r in roles
    )


def beats_menu(format_id: str) -> str:
    """The format's beats as a restage prompt reads them ('' for comics and formats without a staging)."""
    beats = BEATS.get(format_id, ())
    return "\n".join(f"{i}. {beat}" for i, beat in enumerate(beats, start=1))


def cast_overrides(picks: Sequence[Any]) -> Cast:
    """Cast picks (``CastPick``-shaped: role, kind, expression, accessory, pose, prop, beat) as the dict the stagings
    read: a pick with ``beat`` 0 sets the role for the whole meme, a pick with ``beat`` N only that beat."""
    out: Cast = {}
    for pick in picks:
        role = getattr(pick, "role", "")
        if not role:
            continue
        entry = out.setdefault(role, {})
        beat = int(getattr(pick, "beat", 0) or 0)
        if beat <= 0 or "kind" not in entry:
            entry["kind"] = getattr(pick, "kind", "") or entry.get("kind", "")
        for key in BEAT_KEYS:
            value = getattr(pick, key, "") or ""
            if value:
                entry[f"{key}@{beat}" if beat > 0 else key] = value
    return out


def pin_beats(format_id: str, edited: Sequence[Any], before: Sequence[Any]) -> list[Any]:
    """A restage's cast with whole-meme changes of expression or pose pinned to every beat.

    A staged role's expression and pose belong to each beat, so a pick that changes them with ``beat`` 0 ("make the
    dog look worried") would be ignored; here it becomes one pick per beat. Picks that only repeat what the meme
    already had are left as they are, so a stray expression from the pitch never rewrites the joke."""
    beats = len(BEATS.get(format_id, ()))
    if not beats or format_id == "classic_caption":
        return list(edited)
    was = {(getattr(p, "role", ""), int(getattr(p, "beat", 0) or 0)): p for p in before}
    out: list[Any] = []
    for pick in edited:
        beat = int(getattr(pick, "beat", 0) or 0)
        old = was.get((pick.role, 0))
        changed = {
            key: getattr(pick, key, "")
            for key in ("expression", "pose")
            if getattr(pick, key, "") and getattr(pick, key, "") != (getattr(old, key, "") if old is not None else "")
        }
        if beat > 0 or not changed:
            out.append(pick)
            continue
        out.append(pick.model_copy(update=dict.fromkeys(changed, "")))
        blank = {"accessory": "", "prop": "", "expression": "", "pose": ""}
        out.extend(pick.model_copy(update={**blank, "beat": n, **changed}) for n in range(1, beats + 1))
    return out
