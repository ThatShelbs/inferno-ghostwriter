"""The poses every style draws, with what each is for (the prompt catalog reads these)."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class PoseInfo:
    label: str
    use: str
    expression: str  # the default expression
    looks_back: bool = False  # body faces forward, head turned back


POSES: dict[str, PoseInfo] = {
    "standing": PoseInfo("standing", "a relaxed stand, arms down; the default cast member", "neutral"),
    "pointing": PoseInfo("pointing", "arm straight out pointing ahead (at a chart, a label, another figure)", "focused"),
    "looking_back": PoseInfo(
        "looking back over the shoulder",
        "walking one way, head turned back admiring something behind (the distracted boyfriend)",
        "impressed",
        looks_back=True,
    ),
    "nervous": PoseInfo("sweating", "wiping a sweaty brow with a cloth, under pressure (the two-buttons sweat)", "nervous"),
    "flashlight": PoseInfo("holding a flashlight", "shining a flashlight ahead; the beam starts at the `lens` anchor", "focused"),
    "laptop": PoseInfo("at a laptop", "typing at a laptop on a small standing desk in front", "focused"),
    "shrug": PoseInfo("shrugging", "both palms up, who knows", "smug"),
    "arms_crossed": PoseInfo("arms crossed", "arms folded, unimpressed or confident", "smug"),
    "nope": PoseInfo(
        "gesturing away",
        "head turned away, palm raised to block (Drake 'nope', the top panel)",
        "disgusted",
        looks_back=True,
    ),
    "yep": PoseInfo("approving point", "pointing up and forward with a pleased smile (Drake 'yep', the bottom panel)", "smug"),
    "walking": PoseInfo("walking", "mid-stride, arms swinging", "neutral"),
    "sitting": PoseInfo("sitting", "sitting on a stool, hands on the knees (a seat is drawn under the figure)", "neutral"),
    "sitting_at_table": PoseInfo(
        "sitting at a table",
        "sitting at a small table with the forearms resting on it; the `table` anchor is the table top (the 'this is fine' seat)",
        "calm",
    ),
    "floating": PoseInfo("floating", "weightless: the body tipped back, arms and legs drifting, off the ground (space)", "shocked"),
    "reaching": PoseInfo("reaching", "up on the toes, one arm stretched up and forward after something out of reach", "hopeful"),
    "facepalm": PoseInfo("facepalm", "a hand clapped over the face, head bowed", "disgusted"),
    "holding": PoseInfo("holding", "the forearm held out in front, gripping something (a mug, a sign, a phone, another figure)", "neutral"),
    "presenting": PoseInfo("presenting", "an open palm held out toward something, 'is this a...?'", "hopeful"),
    "arms_up": PoseInfo("arms up", "both arms thrown up: celebrating or panicking", "panicked"),
}

# Poses that sit: the upper body is lower than a standing figure's, on a seat the figure brings with it.
SEATED = ("sitting", "sitting_at_table")
# Head-and-shoulders and waist-up framings (``figure(crop=...)``): the symbol's viewBox is that part of the figure.
CROPS = ("bust", "waist")
