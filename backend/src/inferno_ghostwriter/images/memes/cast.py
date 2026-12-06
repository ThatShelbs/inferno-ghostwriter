"""The cast of the staged memes: the casting vocabulary Claude picks from, drawn with the figure library.

Each role has a kind (``person`` or ``dog``, rolled by ``images/casting.py``), an expression, a pose, something worn and
something held; this module is the only place that vocabulary is defined (``Character``, ``KINDS``, ``EXPRESSIONS``,
``POSES``, ``ACCESSORIES``, ``PROPS``, ``menu``) and turns each pick into a figure (``images/figures``): people in clean
line art by default, dressed the way the original meme dresses that role (the plaid shirt and the red dress of
Distracted Boyfriend, the orange puffer jacket of Drake, the sweating man in blue of Two Buttons), and a four-legged
dog when cast. A dog keeps the role's color (a knitted coat) and wears the same accessory.

Every expression and pose is its own drawing: a blank stare is not a neutral face, a frozen smile is not a smirk and a
seat is a seat. A character can be framed as a close-up (``Character.crop``: ``bust`` or ``waist``), look at the camera
(``gaze`` ``front``) or stand three-quarter on (``view``).

Older meme states may name kinds, accessories or hand props the earlier rigged kit drew; they still load: a ghost,
robot, cat or any other retired kind becomes a person, and anything the figures cannot draw is ignored.
"""

from __future__ import annotations

import itertools
import zlib
from dataclasses import dataclass, field
from typing import Any

from inferno_ghostwriter.images import figures as fig
from inferno_ghostwriter.images.figures import SKIN_TONES, FigureColors, SvgSymbol, figure
from inferno_ghostwriter.images.figures.base import HAIR_TONES
from inferno_ghostwriter.images.figures.base import fmt as num
from inferno_ghostwriter.images.kit.style import DEFAULT_STYLE, kit_style
from inferno_ghostwriter.images.palettes import Scheme, mix

KINDS = ("person", "dog")
KIND_HINTS = {
    "person": "a line-art person: a cartoon homage of the original meme's character (its outfit, hair and accessory; not a portrait)",
    "dog": "a friendly four-legged cartoon dog (it keeps the role's color and accessory)",
}
LEGACY_KINDS = {"cat": "person", "ghost": "person", "robot": "person"}  # retired kinds older meme states may name
# What a character may wear and hold (one of each); anything else an older state names is ignored.
ACCESSORIES = ("none", *fig.ACCESSORIES)
PROPS = ("none", *fig.PROPS)
# Names older stagings and states used for things the figures now draw.
ACCESSORY_ALIASES = {"astronaut": "space_suit", "helmet": "space_suit", "hat": "bowler", "shades": "sunglasses"}
GAZES = ("ahead", "front")
CROPS = ("", *fig.CROPS)


def kind_of(kind: object, default: str = "person") -> str:
    """A cast kind from a pick, mapping the retired kinds (ghost, robot, cat, anything else) to a person."""
    k = str(kind or "")
    k = LEGACY_KINDS.get(k, k)
    return k if k in KINDS else default


@dataclass(frozen=True)
class Character:
    """One cast member in one beat: who, how they look, what they wear and hold, and how the camera sees them."""

    kind: str = "person"
    expression: str = "happy"
    pose: str = "stand"
    facing: str = "right"
    accessory: str = "none"
    prop: str = "none"
    variant: int = 0
    label: str = ""  # the role (picks the original meme's look, names it in alt text)
    gaze: str = "ahead"  # "front" looks at the camera
    crop: str = ""  # "bust" (head and shoulders) or "waist" (waist up): a close-up
    view: str = "front"  # "three_quarter" turns a person's body toward the side they face
    bare: bool = False  # a seated figure without its own stool and table (the scene has furniture)


# The poses and expressions Claude may pick: name -> (the figure library's name, what a prompt reads).
POSES: dict[str, tuple[str, str]] = {
    "stand": ("standing", "standing, arms relaxed"),
    "wave": ("yep", "a cheerful hand up"),
    "point": ("pointing", "pointing ahead (toward what it faces)"),
    "point_up": ("yep", "pointing up, 'aha'"),
    "approve": ("yep", "the smug approving point (the 'yep' panel)"),
    "arms_up": ("arms_up", "both arms thrown up: celebrating or panicking"),
    "shrug": ("shrug", "shrugging, palms up"),
    "hold": ("holding", "one hand held out, gripping its prop"),
    "hold_both": ("holding", "holding on to something in front"),
    "typing": ("laptop", "typing on a laptop at a small desk"),
    "facepalm": ("facepalm", "a hand clapped over the face"),
    "chin": ("arms_crossed", "arms folded, weighing it up"),
    "wipe": ("nervous", "wiping sweat off the brow with a cloth"),
    "block": ("nope", "turned away, palm raised: 'no thanks'"),
    "block_back": ("nope", "turned away with a palm up (the 'nope' panel)"),
    "reach": ("reaching", "up on the toes, stretching after something out of reach"),
    "present": ("presenting", "an open palm held out toward something: 'is this a...?'"),
    "proud": ("arms_crossed", "arms folded, chest out"),
    "look_back": ("looking_back", "walking one way, head turned back over the shoulder"),
    "walk": ("walking", "mid-stride"),
    "sit": ("sitting", "sitting on a stool, hands on the knees"),
    "sit_hold": ("sitting_at_table", "sitting at a small table, holding its prop on it"),
    "sit_table": ("sitting_at_table", "sitting at a small table, forearms on it"),
    "sit_type": ("laptop", "working at a laptop"),
    "float": ("floating", "weightless, drifting (space)"),
}
EXPRESSIONS: dict[str, tuple[str, str]] = {
    "happy": ("glad", "an open, friendly smile"),
    "beaming": ("happy", "overjoyed, eyes squeezed happy, big grin"),
    "smug": ("smug", "half-lidded, lopsided smirk"),
    "blank": ("blank_stare", "an expressionless stare: round eyes, flat mouth"),
    "hopeful": ("hopeful", "bright open eyes, a hopeful open smile"),
    "nervous": ("nervous", "forced wobbly smile, sweat drop"),
    "worried": ("worried", "brows up, eyes darting, a frown"),
    "shocked": ("shocked", "wide eyes, O mouth"),
    "panic": ("panicked", "wide eyes, screaming, sweating"),
    "calm": ("calm", "eyes closed, serene smile"),
    "thinking": ("thinking", "eyes up and to the side, working it out"),
    "mind_blown": ("impressed", "brows up, an amazed 'ooh'"),
    "deadpan": ("deadpan", "half-lidded, flat, unimpressed"),
    "sad": ("crying", "tears streaming"),
    "nope": ("disgusted", "eyes squeezed shut in disgust"),
    "grumpy": ("glare", "an open-eyed glare under angry brows"),
    "determined": ("focused", "focused brows, flat mouth"),
    "sweating": ("nervous", "worried, sweating"),
    "love": ("love", "heart eyes, smitten"),
    "sleepy": ("calm", "eyes closed"),
    "content": ("calm", "eyes closed, content smile"),
    "frozen_smile": ("frozen_smile", "still smiling with all its teeth, but the eyes have realized something (the 'right?' panel)"),
    "cool": ("cool", "dark sunglasses and a confident grin"),
    "puzzled": ("puzzled", "a double-take: eyes fixed on it, one brow up, mouth pulled flat"),
    "unbothered": ("unbothered", "wide unblinking eyes and a small fixed smile (the 'this is fine' face)"),
}
POSE = {k: v[0] for k, v in POSES.items()}
EXPRESSION = {k: v[0] for k, v in EXPRESSIONS.items()}


def menu() -> str:
    """The cast, expressions, poses, accessories and props, as a prompt reads them."""
    kinds = "; ".join(f"`{k}` ({h})" for k, h in KIND_HINTS.items())
    exprs = ", ".join(f"`{k}` ({h})" for k, (_, h) in EXPRESSIONS.items())
    poses = ", ".join(f"`{k}` ({h})" for k, (_, h) in POSES.items())
    worn = ", ".join(f"`{k}` ({h})" for k, h in fig.ACCESSORIES.items())
    props = ", ".join(f"`{k}` ({h})" for k, h in fig.PROPS.items())
    return (
        f"Characters: {kinds}.\nExpressions: {exprs}.\nPoses: {poses}.\n"
        f"Accessories (one, worn; `none` for nothing): {worn}.\n"
        f"Props (one, in the front hand; `none` for nothing): {props}."
    )


@dataclass(frozen=True)
class RoleLook:
    outfit: str = "tee"
    hair: str = "short"
    shirt: str = ""
    skin: int = 1
    hair_tone: int = 0
    pants: str = ""  # trousers in their own color (the red-and-blue of the pointing twins); "" keeps the default


# How the original meme dresses each role (by role name; the same name means the same look in every format).
ROLE_LOOKS: dict[str, RoleLook] = {
    "distracted": RoleLook("plaid", "messy", "#3b6ea8", skin=1, hair_tone=1),
    "shiny": RoleLook("dress", "long", "#d6232a", skin=0, hair_tone=2),
    "partner": RoleLook("tee", "long", "#5b8fc9", skin=1, hair_tone=2),
    "chooser": RoleLook("jacket", "short", "#f08a24", skin=3, hair_tone=0),
    # Two Buttons: the man in a blue suit wiping his brow (his own look; Claude still casts the role `chooser`).
    "sweater": RoleLook("tee", "short", "#3d6db5", skin=1, hair_tone=0),
    "twin": RoleLook("hoodie", "short", "#c8282e", skin=1, hair_tone=0, pants="#2c4f9e"),
    "midwit": RoleLook("tee", "messy", "#6d6d78", skin=1, hair_tone=0),
    "beginner": RoleLook("tee", "bald", "#e8e2d6", skin=1),
    "expert": RoleLook("hoodie", "short", "#7a4a2a", skin=1, hair_tone=0),
    "calm_one": RoleLook("tee", "bald", "#f2c14e", skin=2),
    "planner": RoleLook("jacket", "bald", "#3a3a46", skin=1),
    "debater": RoleLook("tee", "short", "#4a6f8a", skin=2, hair_tone=1),
    "realizer": RoleLook("tee", "short", "#f4f4f4", skin=1),
    "knower": RoleLook("tee", "short", "#f4f4f4", skin=1),
    "misjudger": RoleLook("jacket", "short", "#4a5568", skin=4),
    "confident": RoleLook("jacket", "short", "#3a3a46", skin=1, hair_tone=1),
    "hopeful": RoleLook("dress", "bun", "#7a5aa8", skin=0, hair_tone=1),
    "reactor": RoleLook("tee", "bald", "#e8e2d6", skin=1),
    "decider": RoleLook("tee", "short", "#3d6db5", skin=2, hair_tone=1),
    "chaser": RoleLook("tee", "messy", "#e0527a", skin=1, hair_tone=2),
    "holder": RoleLook("hoodie", "short", "#4a5568", skin=3, hair_tone=0),
}
VARIANTS = (RoleLook("tee", "short"), RoleLook("dress", "long", skin=0, hair_tone=2), RoleLook("hoodie", "messy", skin=3, hair_tone=1))
# A dog's coat for a role dressed in each outfit (a plain tee is no coat, unless the role has its own color).
DOG_COATS = {"plaid": "plaid", "jacket": "jacket", "hoodie": "hoodie", "dress": "dress"}
# Roles whose original is an animal or a plain figure: a dog cast in them goes without a coat.
PLAIN_DOG_ROLES = ("calm_one", "beginner", "reactor", "realizer", "knower")
# The fur a dog wears in a role whose original is a dog (the golden pup of This is Fine); other roles get a natural
# color from the figure library.
ROLE_FUR = {"calm_one": "#eaa83a"}
_counter = itertools.count()


@dataclass
class Placed:
    """A figure placed in a scene (what a staging adds to its SVG). ``anchors`` are the figure's named points (hand,
    head, table, sign...) in scene coordinates, so a staging can put a mug on the table or a label by a hand."""

    svg: str
    anchors: dict[str, tuple[float, float]] = field(default_factory=dict)


def role_look(ch: Character) -> RoleLook:
    """How a person in this role is dressed (the original meme's look, else a variant)."""
    return ROLE_LOOKS.get(ch.label) or VARIANTS[ch.variant % len(VARIANTS)]


def accessory_of(name: object) -> str | None:
    """What the figures can put on a character for an accessory pick, or None."""
    a = ACCESSORY_ALIASES.get(str(name or ""), str(name or ""))
    return a if a in fig.ACCESSORIES else None


def prop_of(name: object) -> str | None:
    p = str(name or "")
    return p if p in fig.PROPS else None


def _ink(look: str | None, default: str) -> str:
    """The outline color of a meme look (a comic look inks in black); the default look keeps the figures' own ink."""
    style = kit_style(look)
    return style.ink if style is not DEFAULT_STYLE and style.ink else default


def colors_for(ch: Character, sch: Scheme | None = None, look: str | None = None) -> FigureColors:
    """The colors ``ch`` is drawn in, so a staging can draw a matching arm or hand of its own."""
    if kind_of(ch.kind) == "dog":
        # A dog in a dressed role wears that role's color; otherwise roles in one scene get different collars (a
        # dog's fur is a natural color picked by the figure library).
        index = zlib.crc32(ch.label.encode()) % 4 if ch.label else 0
        base = FigureColors.from_scheme(sch, index) if sch is not None else FigureColors()
        role = ROLE_LOOKS.get(ch.label)
        if role is not None and role.shirt:
            base = base.with_(shirt=role.shirt, plaid=mix(role.shirt, "#000000", 0.55))
        return base.with_(ink=_ink(look, base.ink), fur=ROLE_FUR.get(ch.label, ""))
    rl = role_look(ch)
    shirt = rl.shirt or (sch.ramp[len(sch.ramp) // 2] if sch is not None else "#cf4446")
    colors = FigureColors(skin=SKIN_TONES[rl.skin % len(SKIN_TONES)], hair=HAIR_TONES[rl.hair_tone % len(HAIR_TONES)], shirt=shirt)
    if rl.pants:
        colors = colors.with_(pants=rl.pants)
    if rl.outfit == "plaid":
        colors = colors.with_(plaid=mix(shirt, "#000000", 0.55))
    return colors.with_(ink=_ink(look, colors.ink))


def symbol_for(ch: Character, *, sch: Scheme | None = None, look: str | None = None) -> SvgSymbol:
    """The figure for one cast member: every part of the pick is drawn (expression, pose, accessory, prop, framing)."""
    kind = kind_of(ch.kind)
    pose = POSE.get(ch.pose, "standing")
    expression = EXPRESSION.get(ch.expression, "neutral")
    facing = "left" if ch.facing == "left" else "right"
    accessory = accessory_of(ch.accessory)
    prop = prop_of(ch.prop)
    crop = ch.crop if ch.crop in fig.CROPS else None
    gaze = ch.gaze if ch.gaze in GAZES else "ahead"
    colors = colors_for(ch, sch, look)
    if kind == "dog":
        role = ROLE_LOOKS.get(ch.label)
        coat = DOG_COATS.get(role.outfit, "jacket" if role.shirt and ch.label not in PLAIN_DOG_ROLES else None) if role else None
        plain = sch is None and role is None and ch.label not in ROLE_FUR and _ink(look, "") == ""
        return figure(
            "dog",
            pose,
            colors=None if plain else colors,
            expression=expression,
            facing=facing,
            outfit=coat,
            accessory=accessory,
            prop=prop,
            crop=crop,
            bare=ch.bare,
            tag=f"g{next(_counter)}",
        )
    rl = role_look(ch)
    return figure(
        "line",
        pose,
        colors=colors,
        expression=expression,
        facing=facing,
        outfit=rl.outfit,
        hair=rl.hair,
        accessory=accessory,
        prop=prop,
        crop=crop,
        bare=ch.bare,
        gaze=gaze,
        view=ch.view if ch.view in ("front", "three_quarter") else "front",
        tag=f"p{next(_counter)}",
    )


def draw(ch: Character, x: float, y: float, height: float, *, sch: Scheme | None = None, look: str | None = None, **_: Any) -> Placed:
    """Draw cast member ``ch`` with its feet at (x, y), ``height`` tall. A close-up (``ch.crop``) is placed by its frame
    instead: the bust or waist-up box is centred on ``x``, its bottom edge on ``y`` and ``height`` tall, and the rest
    of the body hangs below for the panel to clip."""
    sym = symbol_for(ch, sch=sch, look=look)
    vx, vy, vw, vh = sym.view_box
    scale = height / vh
    # A full figure stands with its centre line on x; a close-up centres its frame there.
    left = x - vw * scale / 2 if ch.crop in fig.CROPS else x + vx * scale
    top = y - height
    use = f'<use href="#{sym.id}" x="{num(left)}" y="{num(top)}" width="{num(vw * scale)}" height="{num(height)}"/>'
    anchors = {k: (left + (ax - vx) * scale, top + (ay - vy) * scale) for k, (ax, ay) in sym.anchors.items()}
    return Placed(f"<defs>{sym.svg}</defs>{use}", anchors)
