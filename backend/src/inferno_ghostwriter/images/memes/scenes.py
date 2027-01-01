"""The scene bible: what makes each meme format read as its original, written down once and used by everyone.

A meme is recognized by its composition long before its words: the setting, the camera, who stands where, which way
each body and gaze points, what they wear and the face each beat needs. One sentence per format lost all of that, so
the writers improvised the joke, the painter improvised the scene and the judge had nothing to check against. A
``FormatScene`` records it per format:

- ``internet_name``: the name the internet knows the meme by (the painter is told it; the catalog keeps its own name);
- ``source``: what the original picture is (a stock photo, two film frames, a webcomic panel), so its medium is clear;
- ``setting`` and ``light``: the place, its set dressing and how it is lit;
- ``players``: who is in it, by wardrobe, hair and build (never by a real name), and what they hold;
- ``beats``: panel by panel, the camera (shot, angle, crop) and each role's position, body angle, gaze, pose and face;
- ``why_it_works``, ``may_change``, ``must_keep``: the joke's logic and how far a remix may go;
- ``common_failures``: the ways a recreation stops reading as the original;
- ``lead``: who plays it when the format fixes its cast (``person``, ``dog``, ``creature`` for any other animal the scene
  describes, ``nobody`` for a picture of things only), "" when code rolls the cast.

One source feeds the writers' room (``writers``: why it works and the remix rules, in the format menu), the painter
(``brief``: the whole scene, in the painting brief), the build and edit calls (``staging``) and the picture judge
(``checklist``: what to check a candidate against, with or without a reference picture). Chart jokes, fake artifacts
and free comics have no original scene, so they carry only the joke logic and the remix rules.

Everything here is prose for a model to read: GPT paints these scenes, code never draws them.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Player:
    """Someone (or something) in the original, described by what a viewer sees: never by name."""

    role: str
    who: str
    props: str = ""


@dataclass(frozen=True)
class Beat:
    """One panel or frame: the camera, then what each role does in it."""

    name: str
    camera: str
    action: tuple[tuple[str, str], ...] = ()
    # Where this beat's words sit ("" when the format's slots say it all).
    words: str = ""


@dataclass(frozen=True)
class FormatScene:
    internet_name: str
    why_it_works: str
    may_change: str
    must_keep: str
    source: str = ""
    setting: str = ""
    light: str = ""
    players: tuple[Player, ...] = ()
    beats: tuple[Beat, ...] = ()
    common_failures: tuple[str, ...] = ()
    lead: str = ""

    @property
    def staged(self) -> bool:
        """Whether this is a real scene (a setting and beats) and not only joke logic."""
        return bool(self.beats)


def _name(role: str) -> str:
    return role.replace("_", " ")


SCENES: dict[str, FormatScene] = {
    # -- the famous formats code can stage ------------------------------------------------------------------------
    "nope_yep": FormatScene(
        internet_name="Drake Hotline Bling",
        source="two stills from a 2015 music video, stacked",
        setting=(
            "A bare studio wall glowing a flat, saturated warm yellow-orange in both rows; no furniture, no props, "
            "nothing behind him but colour."
        ),
        light="Soft, even, warm glow from the wall itself; almost no shadow.",
        players=(
            Player(
                "chooser",
                "a man with a short dark fade haircut and a full, neatly trimmed beard, in a puffy quilted orange-red "
                "bomber jacket zipped over a dark top",
            ),
        ),
        beats=(
            Beat(
                "Top row, left half",
                "medium shot from the chest up, eye level, the figure filling the left half",
                (
                    (
                        "chooser",
                        "leans back and away from the words, head turned over his far shoulder to the picture's left, eyes "
                        "shut tight, brow creased, mouth pulled into a grimace of distaste, the near hand raised flat, palm "
                        "out toward the words, as if to block them",
                    ),
                ),
                "the rejected thing, black on plain white, in the right half of the top row",
            ),
            Beat(
                "Bottom row, left half",
                "the same framing and wall",
                (
                    (
                        "chooser",
                        "now turned toward the words, chin lifted, a wide, pleased, slightly smug closed-mouth smile, eyes "
                        "half-lidded in approval, the near hand up with one finger pointing at the words",
                    ),
                ),
                "the approved thing (the punchline), black on plain white, in the right half of the bottom row",
            ),
        ),
        why_it_works=(
            "One person visibly rejects the first line and approves the second, so the reader compares the two lines; the "
            "laugh is that the approved one is the lazier, sillier or more honest choice."
        ),
        may_change="the jacket's trim or one small prop in his raised hand, themed to the post; the wall's colour toward the palette",
        must_keep=(
            "two stacked rows, the figure on the left and the words on the right; the same person in both rows; top = "
            "recoil with a blocking palm, bottom = pleased point; the puffy jacket on a plain warm wall"
        ),
        common_failures=(
            "the same pose in both rows",
            "the figure facing the camera with a neutral face",
            "no raised hand in the top row",
            "the words on the left or laid over the figure",
        ),
        lead="person",
    ),
    "pointing_twins": FormatScene(
        internet_name="Spider-Man Pointing at Spider-Man",
        source="one frame of a 1960s animated TV cartoon, flat limited animation",
        setting=(
            "A plain dockside warehouse drawn in a few flat colours: a pale wall, a stack of wooden crates, the back of a "
            "boxy blue van at one side, a bare floor."
        ),
        light="Flat cartoon daylight, no shading beyond thick black outlines.",
        players=(
            Player(
                "twin",
                "two identical masked heroes in the same head-to-toe red-and-blue bodysuit with big white eye shapes on "
                "the mask; drawn as an homage costume with no chest emblem or logo",
            ),
        ),
        beats=(
            Beat(
                "The scene",
                "wide shot at eye level, both figures full length in profile, mirror images of each other",
                (
                    (
                        "twin",
                        "one stands on the left third and one on the right third, facing each other, knees a little bent in "
                        "a startled half-crouch, each with one arm thrust straight out, index finger pointing at the "
                        "other's face",
                    ),
                ),
                "one label over each twin; an optional caption along the bottom",
            ),
        ),
        why_it_works=(
            "Two things that insist they are different are visibly the same thing, each accusing the other; the reader "
            "sees the sameness before reading either label."
        ),
        may_change="the costume's colours or the setting, themed to the post; a third identical twin joining the stand-off",
        must_keep="identical figures, symmetric poses, arms straight out pointing at each other, both equally startled",
        common_failures=(
            "twins that do not match",
            "pointing at the viewer instead of at each other",
            "a friendly or relaxed pose",
        ),
        lead="person",
    ),
    "distracted": FormatScene(
        internet_name="Distracted Boyfriend",
        source="a staged stock photograph",
        setting=(
            "A sunny European city street: pale stone buildings, shop fronts and a few strolling pedestrians, all soft and "
            "out of focus behind the three figures."
        ),
        light="Bright, soft daylight; shallow depth of field keeps the background and the foreground passer-by a little soft.",
        players=(
            Player("distracted", "a young man with short dark hair and light stubble in a blue-and-grey checked shirt, sleeves rolled"),
            Player("shiny", "a young woman with long brown hair in a bright red sleeveless dress"),
            Player("partner", "a young woman with long light-brown hair in a pale blue sleeveless top, holding the man's hand"),
        ),
        beats=(
            Beat(
                "The scene",
                "medium-wide three-shot at eye level, cropped at the thighs; the couple walk away up the street while the "
                "passer-by has just walked past them toward the camera",
                (
                    (
                        "shiny",
                        "left foreground, walking toward the camera and out of frame, a small self-assured smile, looking "
                        "ahead: she has not noticed him",
                    ),
                    (
                        "distracted",
                        "centre, body still heading up the street but head and shoulders twisted back over his shoulder to "
                        "stare after her, eyebrows up, lips pursed in an impressed whistle",
                    ),
                    (
                        "partner",
                        "right, hand in his, turned toward him and staring at his face, mouth open, brows knit in outraged disbelief",
                    ),
                ),
                "one short label on each of the three figures, across the torso",
            ),
        ),
        why_it_works=(
            "The three labels read as one sentence: the one in the middle abandons the one on the right for the one on "
            "the left. The eye follows his gaze, then hers, and the outrage is the punchline."
        ),
        may_change="what each of the three wears or carries, themed to its label; the street's signs or shop fronts",
        must_keep=(
            "three figures in a triangle of looks (he looks back at her, the partner looks at him, the passer-by looks at "
            "nobody); the red dress, the checked shirt, the appalled partner"
        ),
        common_failures=(
            "all three facing the camera in a row",
            "the man not turning to look back",
            "the partner smiling or looking at the passer-by",
            "the passer-by looking back at him",
        ),
        lead="person",
    ),
    "expanding_brain": FormatScene(
        internet_name="Expanding Brain",
        source="four stacked rows of ever more radiant brain renders",
        setting=(
            "Four equal rows. In each, the right half is a head-and-brain picture on a dark ground and the left half is "
            "plain white with the row's words."
        ),
        light="It escalates row by row: dull blue, then a bright glow, then bursting beams, then blinding white-gold cosmic light.",
        beats=(
            Beat(
                "Row 1",
                "a head in profile like an X-ray",
                (("brain", "small, dim and still inside the skull"),),
                "the plain idea, left half",
            ),
            Beat(
                "Row 2",
                "the same head, closer",
                (("brain", "lit up and glowing, a few sparks of energy along its folds"),),
                "the smarter idea, left half",
            ),
            Beat(
                "Row 3",
                "the same head, light spilling out of frame",
                (("brain", "blazing, beams of light bursting through the skull in every direction"),),
                "the over-clever idea, left half",
            ),
            Beat(
                "Row 4",
                "a wide cosmic image",
                (
                    (
                        "brain",
                        "a transcendent being of pure light, galaxies and rays streaming from its head, far beyond a mere brain",
                    ),
                ),
                "the absurd punchline, left half",
            ),
        ),
        why_it_works=(
            "The pictures promise ever greater enlightenment while the words get ever more absurd (or ironically "
            "simple); the gap between the cosmic glow and the last line is the joke."
        ),
        may_change="what glows (a themed object in place of the brain) and how the last row transcends",
        must_keep="words on the left, picture on the right; the glow strictly growing row by row; the last row the most cosmic by far",
        common_failures=(
            "every row equally bright",
            "the glow shrinking",
            "words laid over the pictures",
        ),
    ),
    "this_is_fine": FormatScene(
        internet_name="This Is Fine",
        source="the opening panel of a 2013 webcomic strip, thick wobbly ink lines and flat colours",
        setting=(
            "A small room entirely on fire: orange and yellow flames climbing every wall and licking across the floor, "
            "grey smoke rolling under the ceiling, a door frame and a framed picture on the wall behind, a small round "
            "wooden table."
        ),
        light="Hot orange firelight from every side; flat cartoon colour with no realistic shading.",
        players=(
            Player(
                "calm_one",
                "a cartoon dog with tan-orange fur sitting upright on a chair like a person, big round white eyes with dot "
                "pupils, a tiny black bowler hat",
                "a white coffee mug on the table in front of it",
            ),
        ),
        beats=(
            Beat(
                "The scene",
                "wide shot at eye level, the whole burning room in view",
                (
                    (
                        "calm_one",
                        "seated at the table right of centre, body turned three-quarters to the left, paws resting by the "
                        "mug, eyes wide and glassy, a small pleasant smile: perfectly, absurdly calm",
                    ),
                ),
                "its line in a speech bubble in the smoke at the upper left; an optional label on the flames",
            ),
        ),
        why_it_works=(
            "Total calm in an obvious disaster: the bigger the fire and the smaller the reaction, the funnier. The line "
            "is denial said pleasantly."
        ),
        may_change="what burns (label the flames, or let themed things from the post burn) and what sits on the table",
        must_keep="the character seated calmly at a table with a hat and a mug, the room engulfed in flames, a small content smile",
        common_failures=(
            "the character looks scared or runs",
            "a small fire in one corner",
            "no table or mug",
            "the character standing",
        ),
        lead="dog",
    ),
    "this_is_fine_2": FormatScene(
        internet_name="This Is Fine (two panels)",
        source="the first two panels of a 2013 webcomic strip, thick wobbly ink lines and flat colours",
        setting=(
            "A small room entirely on fire in both panels: flames up every wall and across the floor, grey smoke under "
            "the ceiling, a framed picture behind, a small round wooden table."
        ),
        light="Hot orange firelight from every side; flat cartoon colour.",
        players=(
            Player(
                "calm_one",
                "a cartoon dog with tan-orange fur sitting upright on a chair like a person, big round white eyes with dot "
                "pupils, a tiny black bowler hat",
                "a white coffee mug on the table in front of it",
            ),
        ),
        beats=(
            Beat(
                "Panel 1",
                "wide shot at eye level, the whole burning room",
                (("calm_one", "seated at the table, turned three-quarters to the left, eyes wide and glassy, a small pleasant smile"),),
                "an optional label on the flames",
            ),
            Beat(
                "Panel 2",
                "close-up on the head and shoulders, flames filling the frame behind",
                (("calm_one", "the same small smile, eyes a little more glazed, entirely unbothered"),),
                "its line in a speech bubble above its head",
            ),
        ),
        why_it_works=(
            "The wide shot shows how bad it is; the close-up shows the character choosing not to see it. Denial, said pleasantly."
        ),
        may_change="what burns and what sits on the table, themed to the post",
        must_keep="wide shot then close-up of the same calm character with its hat and mug, the room on fire in both",
        common_failures=("panic in either panel", "the fire gone in the close-up", "two unrelated panels"),
        lead="dog",
    ),
    "two_buttons": FormatScene(
        internet_name="Two Buttons (Daily Struggle)",
        source="a two-panel webcomic, clean ink lines and flat colours",
        setting=(
            "Top panel: a grey-blue control console with two big red dome buttons side by side, each under its own white "
            "label plate. Bottom panel: a plain flat-colour background behind the sweating character."
        ),
        light="Flat comic-book colour; beads of sweat drawn as bright drops.",
        players=(
            Player(
                "chooser",
                "a square-jawed man with short brown hair in a blue hero-style top",
                "a white cloth pressed to his forehead in the bottom panel",
            ),
        ),
        beats=(
            Beat(
                "Top panel",
                "close-up looking down on the console, a little from the right",
                (
                    (
                        "chooser",
                        "only his hand, reaching in from the bottom edge, index finger out, hovering undecided exactly "
                        "between the two buttons",
                    ),
                ),
                "one option on the label plate above each button",
            ),
            Beat(
                "Bottom panel",
                "medium close-up at eye level, head and shoulders",
                (
                    (
                        "chooser",
                        "turned three-quarters to the left, teeth gritted, eyes wide and darting down toward the buttons, "
                        "sweat pouring off his face, one hand mopping his brow with the cloth",
                    ),
                ),
                "an optional label naming who is sweating",
            ),
        ),
        why_it_works=(
            "Both options pull equally (or contradict each other), so the agony of choosing is the joke; the sweat says "
            "what the labels cannot."
        ),
        may_change="the character's outfit, themed to who is choosing; the console's styling",
        must_keep="two labelled red buttons with a finger hovering between them above, the sweating brow-wipe close-up below",
        common_failures=(
            "the finger already pressing a button",
            "a calm character",
            "unlabelled buttons",
            "the panels side by side instead of stacked",
        ),
        lead="person",
    ),
    "midwit_bell_curve": FormatScene(
        internet_name="IQ Bell Curve (Midwit)",
        source="a crude hand-drawn internet diagram with three cartoon faces",
        setting=(
            "A plain white page with a black bell curve over a horizontal axis, the curve's middle shaded, small tick "
            "labels along the axis."
        ),
        light="None: flat black line art on white, a little colour on the faces.",
        players=(
            Player("beginner", "a round-headed simpleton with a heavy brow, a slack, happy grin and a dab of drool"),
            Player("midwit", "a red-faced worrier in glasses, tears streaming, mouth open mid-rant"),
            Player("expert", "a serene figure in a dark hooded robe, face half in shadow, eyes calm"),
        ),
        beats=(
            Beat(
                "The diagram",
                "flat front view of the whole curve",
                (
                    ("beginner", "at the foot of the left tail, grinning straight out"),
                    ("midwit", "above the peak of the curve, leaning forward, shouting"),
                    ("expert", "at the foot of the right tail, still and composed"),
                ),
                "each one's line above its head: left and right say the same short thing, the middle a long anxious paragraph",
            ),
        ),
        why_it_works=(
            "The beginner and the master agree, and only the middle of the curve overthinks; the reader is flattered into "
            "siding with the hooded expert, whose line is the beginner's line."
        ),
        may_change="what each of the three wears or holds, themed to the post",
        must_keep=(
            "the bell curve, three figures at left tail, peak and right tail; left and right lines the same, the middle long and frantic"
        ),
        common_failures=(
            "a calm middle figure",
            "left and right saying different things",
            "no curve",
        ),
        lead="person",
    ),
    "gru_plan": FormatScene(
        internet_name="Gru's Plan",
        source="four frames of a 2010 animated family film",
        setting=(
            "A dim presentation room in a villain's lair, soft purple-grey walls; a flipchart easel with a big white pad "
            "stands on the right of every panel."
        ),
        light="Soft indoor light on the presenter, the white pad the brightest thing in each panel.",
        players=(
            Player(
                "planner",
                "a tall, hunched, bald presenter with a long pointed nose, a barrel chest on thin legs, a dark zip-up "
                "jacket and a grey striped scarf",
            ),
        ),
        beats=(
            Beat(
                "Panels 1-3",
                "medium shot at eye level, presenter on the left, the flipchart on the right, a 2x2 grid read left to right",
                (
                    (
                        "planner",
                        "faces the audience three-quarters on with a showman's confident grin, one arm swept back toward the "
                        "pad, presenting the step with relish",
                    ),
                ),
                "each step written on the pad of its panel",
            ),
            Beat(
                "Panel 4",
                "the same framing",
                (
                    (
                        "planner",
                        "has turned to look at the pad himself, head tilted, brow furrowed, mouth turned down: he has just "
                        "read his own step three again and seen the flaw",
                    ),
                ),
                "the pad repeats panel 3's words exactly",
            ),
        ),
        why_it_works=(
            "The plan sounds fine until step three is read twice: the fourth panel repeats it, and the presenter's "
            "double-take is the audience's own."
        ),
        may_change="the presenter's outfit and what the room holds, themed to the post",
        must_keep=(
            "a 2x2 grid with the flipchart in every panel; panels 3 and 4 show the same words; in panel 4 he looks back "
            "at the pad, dismayed"
        ),
        common_failures=(
            "new words in panel 4",
            "the presenter still grinning at the audience in panel 4",
            "no flipchart",
        ),
        lead="person",
    ),
    "right_right": FormatScene(
        internet_name="For the Better, Right? (Anakin and Padmé)",
        source="four close-ups from a picnic scene in a 2002 space-opera film",
        setting=(
            "A sunlit alpine meadow in every panel: tall green grass and wildflowers, a lake and soft blue mountains far "
            "behind, everything behind the faces out of focus."
        ),
        light="Warm golden afternoon sun, soft on the faces.",
        players=(
            Player(
                "confident",
                "a young man with short cropped light-brown hair and one thin braid behind the ear, in dark brown layered robes",
            ),
            Player(
                "hopeful",
                "a young woman with dark brown hair pinned up in an ornate style, in a pale yellow dress with flowers "
                "embroidered at the shoulders",
            ),
        ),
        beats=(
            Beat(
                "Panel 1 (top left)",
                "medium close-up, eye level",
                (("confident", "three-quarters toward her, a faint self-satisfied smile, making his grand claim"),),
                "his claim",
            ),
            Beat(
                "Panel 2 (top right)",
                "medium close-up, eye level, matching panel 1",
                (("hopeful", "three-quarters toward him, a warm, bright, trusting smile, eyes shining"),),
                "her hopeful question",
            ),
            Beat(
                "Panel 3 (bottom left)",
                "the same framing as panel 1",
                (("confident", "says nothing: a flat, unblinking stare straight at her, mouth closed, the smile gone"),),
                "no words (or a bare ellipsis)",
            ),
            Beat(
                "Panel 4 (bottom right)",
                "the same framing as panel 2",
                (("hopeful", "the smile has drained away, brows lifted and pinched, eyes worried, asking again more quietly"),),
                "her question again, shorter",
            ),
        ),
        why_it_works=(
            "His silence is the punchline: she asks twice, and the only thing that changes is her face. The reader hears "
            "the answer nobody says."
        ),
        may_change="their costumes or the meadow's details, themed to the post",
        must_keep=(
            "a 2x2 grid of alternating close-ups in one meadow; panel 3 wordless with a blank stare; her face going from "
            "bright trust to worry between panels 2 and 4"
        ),
        common_failures=(
            "a line of dialogue in panel 3",
            "her expression the same in panels 2 and 4",
            "different backgrounds per panel",
        ),
        lead="person",
    ),
    "always_has_been": FormatScene(
        internet_name="Always Has Been (Wait, It's All Ohio?)",
        source="a digital collage of two astronauts in orbit",
        setting=(
            "Open space: one whole round planet fills the left third of the picture, against black sky with a few faint "
            "stars. The planet's face shows what everything turns out to be."
        ),
        light="Hard, flat sunlight on white space suits; deep black shadow.",
        players=(
            Player(
                "realizer",
                "an astronaut in a white space suit and a round white helmet, its dark open visor hiding the face, a white air "
                "tank on the back joined to the helmet by a hose",
            ),
            Player("knower", "a second astronaut in the same white suit, helmet and tank, much nearer the camera and about twice as big"),
        ),
        beats=(
            Beat(
                "The scene",
                "wide shot, the planet on the left, the small astronaut low in the centre, the big one filling the right edge",
                (
                    (
                        "realizer",
                        "low in the centre and small, seen from the side and slightly behind, facing left, staring at the planet, "
                        "arms slack with shock, his back to the second astronaut",
                    ),
                    (
                        "knower",
                        "right foreground, cut off at the thighs, in profile facing left, one arm stretched straight out toward the "
                        "back of the first astronaut, entirely calm, a silver pistol level in the gloved hand",
                    ),
                ),
                "the shocked question in the black sky above the first astronaut, the calm answer higher up beside the second's "
                "helmet, a label on the planet",
            ),
        ),
        why_it_works=(
            "A horrified discovery met with total calm: it was never otherwise. The planet shows the 'all of it' at a "
            "glance and the second astronaut's two words close the trap."
        ),
        may_change="what covers the planet and one themed detail on the suits",
        must_keep=(
            "space, a whole planet on the left, two astronauts one behind the other and both facing it, the front one small, the "
            "one behind much bigger and holding a pistol on him, question then answer"
        ),
        common_failures=(
            "astronauts side by side facing the camera",
            "both the same size",
            "no planet",
            "the one behind empty-handed or only pointing",
            "flags on the suits",
        ),
        lead="person",
    ),
    "always_has_been_double": FormatScene(
        internet_name="Always Has Been, Extended (Three Astronauts)",
        source="an extended edit of a digital collage of astronauts in orbit, with one more astronaut behind",
        setting=(
            "Open space: one whole round planet on the left, against black sky with a few faint stars. The planet's face shows "
            "what everything turns out to be."
        ),
        light="Hard, flat sunlight on white space suits; deep black shadow.",
        players=(
            Player(
                "realizer",
                "an astronaut in a white space suit and a round white helmet, its dark open visor hiding the face, a white air "
                "tank on the back joined to the helmet by a hose",
            ),
            Player("knower", "a second astronaut in the same white suit, helmet and tank, about twice as big as the first"),
            Player("last_word", "a third astronaut in the same white suit, helmet and tank, as big as the second and a little higher"),
        ),
        beats=(
            Beat(
                "The scene",
                "extra-wide shot, everyone in one line from left to right: planet, small astronaut, big astronaut, big astronaut",
                (
                    (
                        "realizer",
                        "small and low beside the planet, seen from the side, facing left, staring at the planet, arms slack with shock",
                    ),
                    (
                        "knower",
                        "in the middle, in profile facing left, one arm stretched straight out toward the back of the first "
                        "astronaut, calm, unaware of the one behind, a silver pistol level in the gloved hand",
                    ),
                    (
                        "last_word",
                        "at the right, in the very same pose as the second astronaut, facing left, one arm stretched straight out "
                        "toward the second astronaut's back, another silver pistol in hand, just as calm",
                    ),
                ),
                "one line in the black sky above each astronaut, read from left to right, and a label on the planet",
            ),
        ),
        why_it_works=(
            "The one who thought they had the last word turns out to be in the middle of the queue: the same trap closes twice, "
            "and the third line tops the second."
        ),
        may_change="what covers the planet and one themed detail on the suits",
        must_keep=(
            "space, a whole planet on the left, three astronauts in one line all facing it, the first small, the second and third "
            "big and in the same pose, each holding a pistol on the one ahead, three lines read from left to right"
        ),
        common_failures=(
            "only two astronauts",
            "the third one facing the other way",
            "the second one looking back",
            "either one behind empty-handed or only pointing",
            "flags on the suits",
        ),
        lead="person",
    ),
    "change_my_mind": FormatScene(
        internet_name="Change My Mind",
        source="a photograph of a man at a table on a university campus",
        setting=(
            "A sunny campus plaza: lawn, trees and a brick building behind. A folding table stands in the foreground with "
            "a big white banner hanging down its front, a coffee mug and a few papers on top, an empty chair beside it."
        ),
        light="Bright midday sun, crisp shadows under the table.",
        players=(
            Player(
                "debater",
                "a man in his thirties with short dark hair and light stubble, in a dark long-sleeved sweater and jeans",
                "a coffee mug held loosely in one hand",
            ),
        ),
        beats=(
            Beat(
                "The scene",
                "wide shot from a few steps in front of the table, slightly low, the banner filling the lower middle of the frame",
                (
                    (
                        "debater",
                        "seated behind the table, leaning back with one leg crossed, looking straight at the camera with a "
                        "relaxed, self-satisfied closed-mouth smirk",
                    ),
                ),
                "the hot take in big black letters on the white banner, with the challenge under it",
            ),
        ),
        why_it_works=(
            "A provocative opinion set out as an open invitation: the smug calm dares the reader to argue, and the take "
            "is funnier for being stated as settled fact."
        ),
        may_change="the mug and the table's clutter, themed to the post; the campus behind",
        must_keep="seated behind a table outdoors, the white banner on the table's front carrying the words, the unbothered smirk",
        common_failures=(
            "the character standing or holding the sign",
            "an angry face",
            "no table",
        ),
        lead="person",
    ),
    "shocked_strip": FormatScene(
        internet_name="Surprised Pikachu (as a three-panel strip)",
        source="the reaction face of a late-1990s anime screenshot, told as a short strip",
        setting="A plain office in the first two panels; a flat single-colour ground behind the face in the last.",
        light="Flat comic colour.",
        players=(
            Player(
                "decider",
                "one office worker in a plain shirt with a lanyard, the same person, hair and clothes in all three panels",
            ),
        ),
        beats=(
            Beat(
                "Panel 1",
                "medium shot at eye level",
                (("decider", "makes the choice with breezy pride, chin up, a thumb raised"),),
                "the choice, in a bubble at the top",
            ),
            Beat(
                "Panel 2",
                "the same framing, the room starting to go wrong behind",
                (("decider", "carries on cheerfully, back half-turned to the trouble, noticing nothing"),),
                "the consequence, stated flatly",
            ),
            Beat(
                "Panel 3",
                "tight close-up on the face, three-quarters to the left",
                (
                    (
                        "decider",
                        "frozen: eyes wide and blank, eyebrows up, mouth dropped open in a small stunned oval, body rigid",
                    ),
                ),
                "no words, or one stunned word",
            ),
        ),
        why_it_works=(
            "Feigned shock at a consequence everybody saw coming; the smaller and blanker the stunned face, the harder it lands."
        ),
        may_change="the office and what goes wrong in panel 2, themed to the post",
        must_keep="choice, obvious consequence, then a silent stunned close-up of the same character",
        common_failures=(
            "a screaming or angry last panel",
            "a different character in the close-up",
            "the consequence explained at length",
        ),
        lead="person",
    ),
    "is_this_a": FormatScene(
        internet_name="Is This a Pigeon?",
        source="one frame of a 1990s anime TV series with a subtitle",
        setting="A sunny garden: green trees and hedges, a blue sky, a few flowers; soft painted anime backgrounds.",
        light="Bright, even afternoon light; cel shading with crisp shadows.",
        players=(
            Player(
                "misjudger",
                "a slim young man with neat dark hair and round glasses in a collared shirt and a dark jacket",
                "a closed book held against his chest with one arm",
            ),
            Player("butterfly", "a small yellow butterfly fluttering at head height"),
        ),
        beats=(
            Beat(
                "The scene",
                "medium shot from the waist up at eye level, the man left of centre, the butterfly at the upper right",
                (
                    (
                        "misjudger",
                        "three-quarters to the right, one open hand lifted palm-up toward the butterfly, head tilted, an "
                        "earnest, mild, completely sincere look of curiosity",
                    ),
                    ("butterfly", "small, hovering just beyond his fingertips"),
                ),
                "a label on him, a label on the butterfly, and the question as a subtitle along the bottom",
            ),
        ),
        why_it_works=(
            "A confident, innocent misidentification: he looks straight at one thing and sincerely asks whether it is "
            "another. The three labels read as one sentence."
        ),
        may_change="what the small fluttering thing is, themed to the post, as long as it stays small and airborne",
        must_keep="the open-handed gesture toward a small flying thing, the sincere face, the question as a subtitle at the bottom",
        common_failures=(
            "an accusing pointed finger",
            "no butterfly",
            "the question at the top",
            "the character looking at the camera",
        ),
        lead="person",
    ),
    "panik_kalm_panik": FormatScene(
        internet_name="Panik Kalm Panik",
        source="three stacked rows of a smooth 3D-rendered head, surreal and low-budget on purpose",
        setting="Three equal rows: words on white on the left, the head on a tinted ground on the right.",
        light="Row 1 an alarmed red tint, row 2 a cool calm blue, row 3 a harsher, hotter red.",
        players=(
            Player("reactor", "a smooth, bald, grey mannequin-like head and shoulders with glossy plastic skin, the same one in every row"),
        ),
        beats=(
            Beat("Row 1", "head and shoulders, front on", (("reactor", "eyes wide, mouth tight, visibly alarmed"),), "the worry, left"),
            Beat(
                "Row 2",
                "the same framing",
                (("reactor", "serene, eyes soft, chin slightly lifted, relieved"),),
                "the reassuring fact, left",
            ),
            Beat(
                "Row 3",
                "the same framing, pushed in a little",
                (("reactor", "far worse than row 1: eyes bulging, face distorted with dread"),),
                "the twist, left",
            ),
        ),
        why_it_works="False relief: a worry, a comforting fact, then a detail that makes the worry worse than before.",
        may_change="the head's styling or a themed detail on it; the tints toward the palette",
        must_keep="three rows of the same head: alarmed, calm, more alarmed than the first; words on the left",
        common_failures=(
            "the same face in all three rows",
            "a calm row that is not clearly calm",
            "a last row milder than the first",
        ),
        lead="person",
    ),
    "running_away_balloon": FormatScene(
        internet_name="Running Away Balloon",
        source="a two-panel digital comic of simple blob figures",
        setting="A pale open ground and sky in both panels; nothing but the figures and the balloon.",
        light="Flat, soft colour with no shadows.",
        players=(
            Player("chaser", "a small, plain, pale rounded blob figure with stubby arms and legs and a simple dot-eyed face"),
            Player("holder", "a much bigger pink blob figure of the same simple design, twice the chaser's size"),
            Player("balloon", "a round, glossy, bright yellow balloon on a thin string"),
        ),
        beats=(
            Beat(
                "Panel 1",
                "wide shot, side view",
                (
                    ("chaser", "runs to the right with both arms stretched up toward the balloon, hopeful"),
                    ("balloon", "floats up and away at the upper right, just out of reach"),
                ),
                "labels on the chaser and the balloon",
            ),
            Beat(
                "Panel 2",
                "the same view",
                (
                    ("chaser", "still straining toward the balloon, now going nowhere"),
                    ("holder", "has wrapped both arms around the chaser from behind, holding it back without effort"),
                    ("balloon", "smaller and further away"),
                ),
                "the same labels, and the punchline label on the holder",
            ),
        ),
        why_it_works=(
            "What you want drifts off while something bigger holds you back; the label on the holder, seen only in the "
            "second panel, is the punchline."
        ),
        may_change="the figures' colours and small themed details",
        must_keep="the reach and the balloon in both panels, the holder only in the second panel and clearly bigger",
        common_failures=(
            "the chaser catching the balloon",
            "the holder in both panels",
            "no balloon in panel 2",
        ),
        lead="person",
    ),
    "classic_caption": FormatScene(
        internet_name="Image macro (top text, bottom text)",
        source="the classic captioned reaction picture",
        setting="One subject on a simple background, nothing competing with the face.",
        light="Clear, direct light on the face.",
        players=(Player("star", "one character whose face carries the reaction"),),
        beats=(
            Beat(
                "The picture",
                "tight medium close-up, the face large and centred, the top and bottom fifths left quiet",
                (("star", "one strong, readable reaction held for the camera"),),
                "white capital letters with a black outline: the setup across the top, the punchline across the bottom",
            ),
        ),
        why_it_works="Setup on top, punchline below, and a face that reacts the way the reader does.",
        may_change="who the star is, the reaction and the background",
        must_keep="one subject, bold outlined captions top and bottom, the punchline at the bottom",
        common_failures=("a busy scene with several subjects", "small or unoutlined caption text"),
    ),
    # -- formats only GPT paints ----------------------------------------------------------------------------------
    "blinking": FormatScene(
        internet_name="Blinking White Guy",
        source="three consecutive frames of a 2010s gaming livestream",
        setting="A dim studio room behind him, shelves and equipment out of focus; the same room in all three frames.",
        light="Soft, cool indoor video light on the face.",
        players=(Player("blinker", "a man in his late twenties with short light-brown hair and pale skin in a dark blue shirt"),),
        beats=(
            Beat(
                "Frame 1",
                "close-up on the face, head and shoulders, eye level",
                (("blinker", "looks off to one side at something he has just heard, face neutral"),),
            ),
            Beat(
                "Frame 2",
                "the same close-up",
                (("blinker", "eyes shut in a slow blink, eyebrows raised, head pulled back a touch"),),
            ),
            Beat(
                "Frame 3",
                "the same close-up",
                (("blinker", "eyes open again and wider, brows still up, head tilted, a puzzled, disbelieving stare"),),
                "one caption in a white band above the three frames",
            ),
        ),
        why_it_works="A wordless double take: the blink says 'did I hear that right?' better than any reply.",
        may_change="his shirt and the room behind, themed to the post",
        must_keep="three close-ups of the same face side by side, the middle one mid-blink, a small recoil, the mouth closed",
        common_failures=(
            "a gasping open mouth",
            "three different people",
            "a single frame",
        ),
        lead="person",
    ),
    "clown_makeup": FormatScene(
        internet_name="Clown Applying Makeup",
        source="four frames of a face-painting tutorial video",
        setting="Four rows: words on white on the left, the same face in close-up against a plain backdrop on the right.",
        light="Even, bright tutorial lighting.",
        players=(Player("clown", "one person with their hair pulled back, the same face in every row"),),
        beats=(
            Beat("Row 1", "close-up on the face", (("clown", "dabbing white base paint on with a sponge"),), "the first small step"),
            Beat(
                "Row 2",
                "the same close-up",
                (("clown", "face now white, colour painted around the eyes, drawing on a big red smile"),),
                "committing a bit more",
            ),
            Beat("Row 3", "the same close-up", (("clown", "pulling on a curly rainbow wig over the makeup"),), "all in"),
            Beat(
                "Row 4",
                "the same close-up",
                (("clown", "the finished clown: wig, red nose, full makeup, looking flatly at the camera"),),
                "the punchline",
            ),
        ),
        why_it_works="Each step of the reasoning adds a layer of clown makeup; by the last line the speaker has made a fool of themself.",
        may_change="the wig's colours and the backdrop",
        must_keep="four rows of the same face with one more layer of clown each time, words on the left, the full clown last",
        common_failures=(
            "a full clown in every row",
            "the steps out of order",
            "a different face per row",
        ),
        lead="person",
    ),
    "they_dont_know": FormatScene(
        internet_name="They Don't Know",
        source="a crude line drawing made in a paint program",
        setting=(
            "A house party drawn in thin wobbly black lines with flat fills: couples dancing in the middle of the room, "
            "people laughing with cups, a string of lights along the wall."
        ),
        light="Flat colour; the corner where the loner stands a shade darker than the dance floor.",
        players=(
            Player(
                "loner",
                "a plain, pale line-drawn figure with a blank, slightly smug face",
                "a cone party hat on his head and a cup in his hand",
            ),
            Player("crowd", "a dozen simply drawn party guests"),
        ),
        beats=(
            Beat(
                "The scene",
                "wide shot of the whole room at eye level",
                (
                    ("loner", "stands alone against the wall at the far left, arms at his sides, watching the room"),
                    ("crowd", "dance and laugh in pairs across the centre and right, backs half-turned, nobody looking at him"),
                ),
                "his thought floating beside his head",
            ),
        ),
        why_it_works=(
            "Private smugness about something nobody in the room cares about; the bigger the fun he is missing, the pettier the thought."
        ),
        may_change="what the guests do and the room's decorations, themed to the post",
        must_keep="one figure alone in the corner in a party hat, a crowd having fun without him, his thought beside him",
        common_failures=(
            "the loner in the middle of the room",
            "guests looking at him",
            "a polished, detailed drawing",
        ),
        lead="person",
    ),
    "hide_the_pain": FormatScene(
        internet_name="Hide the Pain Harold",
        source="a stock photograph of a man at a desk",
        setting="A bright, tidy home office: a desk with an open laptop, a window with daylight behind, a plant or a shelf.",
        light="Soft, clean window light, a stock-photo glow.",
        players=(
            Player(
                "harold",
                "a man of about seventy with neat white-grey hair and a trimmed white beard, in a casual collared shirt",
                "a white mug raised in one hand, a laptop open in front of him",
            ),
        ),
        beats=(
            Beat(
                "The picture",
                "medium shot at eye level, seated, facing the camera a little off square",
                (
                    (
                        "harold",
                        "smiles broadly and politely for the camera while his eyes do the opposite: inner brows lifted, a "
                        "faint wince, quiet suffering behind the smile",
                    ),
                ),
                "bold captions across the top and the bottom",
            ),
        ),
        why_it_works="The mouth says fine and the eyes say help: a polite smile held over a painful truth.",
        may_change="what is on the desk and the screen, themed to the post",
        must_keep="an older bearded man smiling at the camera with pained eyes, the mug and the laptop",
        common_failures=(
            "a genuinely happy face",
            "open sadness or tears",
            "a young character",
        ),
        lead="person",
    ),
    "waiting_alone": FormatScene(
        internet_name="Sad Pablo Escobar",
        source="three frames of a 2010s crime drama series",
        setting=(
            "Three empty, quiet places at a large house: a child's swing in a garden, a bare patio table, the edge of an "
            "empty swimming pool. Nobody else anywhere."
        ),
        light="Flat, grey, overcast daylight; muted colour.",
        players=(
            Player(
                "waiter",
                "a heavyset man with dark wavy hair and a thick moustache in a pale patterned knit sweater and slacks",
            ),
        ),
        beats=(
            Beat(
                "Panel 1 (wide, on top)",
                "wide shot, the figure small in the frame",
                (("waiter", "sits on the swing, hands on the chains, staring at the ground"),),
            ),
            Beat(
                "Panel 2 (lower left)",
                "medium shot",
                (("waiter", "sits alone at the patio table, slumped, gazing at nothing"),),
            ),
            Beat(
                "Panel 3 (lower right)",
                "wide shot from behind and to one side",
                (("waiter", "stands at the edge of the empty pool, arms hanging, looking into the distance"),),
                "one caption in a band above the panels",
            ),
        ),
        why_it_works="Nothing happens three times: the boredom and loneliness of waiting for something that is not coming.",
        may_change="the three empty places, themed to what is being waited for",
        must_keep="the same lone man in three still, empty frames, a blank far-away stare, nobody else",
        common_failures=(
            "other people in frame",
            "any smile or action",
            "three different characters",
        ),
        lead="person",
    ),
    "surprised_face": FormatScene(
        internet_name="Surprised Pikachu",
        source="a low-resolution screenshot of a late-1990s anime",
        setting="Lines of setup text on white above; below, the screenshot: a flat olive-brown ground behind the creature.",
        light="Flat anime cel colour, a little soft like an enlarged screenshot.",
        players=(
            Player(
                "critter",
                "a small, plump yellow cartoon creature with long black-tipped ears and round red cheeks, redrawn as our "
                "own homage of the original",
            ),
        ),
        beats=(
            Beat(
                "The face",
                "close-up on the head and shoulders, three-quarters to the left",
                (
                    (
                        "critter",
                        "eyes wide, round and blank, mouth dropped open in a small stunned oval, perfectly still",
                    ),
                ),
                "the choice and its obvious consequence as short lines of text above the picture",
            ),
        ),
        why_it_works="Feigned shock at a result everybody saw coming; the tiny, blank open mouth undersells it perfectly.",
        may_change="one small themed detail on the creature",
        must_keep="setup lines above, one stunned face below with a small open mouth and blank wide eyes",
        common_failures=(
            "a screaming or furious face",
            "the text laid over the face",
            "a realistic animal",
        ),
        lead="person",
    ),
    "yelling_at_cat": FormatScene(
        internet_name="Woman Yelling at a Cat",
        source="two unrelated pictures side by side: a reality-TV still and a photo of a cat at dinner",
        setting=(
            "Left panel: an evening party, warm blurred lights behind two women. Right panel: a dinner table, a white "
            "plate of salad in front of a cat on a chair, other diners cropped at the edges."
        ),
        light="Warm, low evening light on the left; plain indoor room light on the right.",
        players=(
            Player("accuser", "a woman with long wavy blonde hair in a dark evening top, cheeks flushed, eyes wet"),
            Player("friend", "a dark-haired woman close behind the accuser, worried, holding her back"),
            Player("cat", "a white cat with a flat, puzzled, faintly disgusted face and ears set back, sitting upright like a diner"),
        ),
        beats=(
            Beat(
                "Left panel",
                "medium two-shot at eye level",
                (
                    (
                        "accuser",
                        "leans in toward the right panel, tearful and furious, mouth wide open mid-shout, one arm thrust out "
                        "with a finger pointing across at the cat",
                    ),
                    ("friend", "holds her back by the shoulders, worried, trying to calm her"),
                ),
                "her accusation as a caption over the panel",
            ),
            Beat(
                "Right panel",
                "medium close-up across the table",
                (
                    (
                        "cat",
                        "sits upright behind the plate, facing left toward the shouting, ears a little back, squinting with "
                        "a baffled 'what did I do?' sneer",
                    ),
                ),
                "the cat's calm, confused reply as a caption over the panel",
            ),
        ),
        why_it_works="Rage meets total incomprehension: the cat's flat little reply lets all the air out of the accusation.",
        may_change="what is on the cat's plate and one themed detail per panel",
        must_keep="left: the shouting, pointing woman held back by a friend; right: a white cat at a dinner table, facing her, unbothered",
        common_failures=(
            "an angry or hissing cat",
            "a calm accuser",
            "the cat not at a table",
            "one merged panel",
        ),
        lead="person",
    ),
    "clown_mask": FormatScene(
        internet_name="Putting On the Clown Mask (Mister Rogers)",
        source="three stills of a gentle children's TV host on his living-room set",
        setting="A cosy television living-room set in every panel: a wooden door, a closet, soft furnishings in warm colours.",
        light="Warm, soft studio light, like 1970s television.",
        players=(
            Player(
                "host",
                "a slim, kindly older man with neatly combed grey hair in a red zip cardigan over a shirt and tie",
                "a rubber clown mask on an elastic strap",
            ),
        ),
        beats=(
            Beat("Panel 1", "medium shot at eye level", (("host", "holds the mask up in both hands, smiling gently at it"),), "the setup"),
            Beat("Panel 2", "the same framing", (("host", "calmly pulls the mask on by its elastic, unhurried"),), "getting ready"),
            Beat(
                "Panel 3",
                "the same framing",
                (("host", "wears the mask and looks straight out at the viewer, hands folded, perfectly composed"),),
                "the foolish result",
            ),
        ),
        why_it_works="Doing the foolish thing knowingly and serenely: he sees it coming and puts the mask on anyway.",
        may_change="the set's props and the mask's colours",
        must_keep="three panels of the same calm cardigan-wearing man: mask held, mask going on, mask worn facing the viewer",
        common_failures=(
            "a frantic or sad character",
            "the mask already on in panel 1",
            "a scary clown",
        ),
        lead="person",
    ),
    # -- office and LinkedIn favorites ------------------------------------------------------------------------------
    "dinosaur_comet": FormatScene(
        internet_name="Oh No! The Economy! (Dinosaurs and the Asteroid)",
        source="a single-panel internet cartoon, simple outlines and flat colours",
        setting=(
            "A prehistoric plain with ferns, a few palms and a smoking volcano far off. The sky takes up more than half the "
            "picture, and a huge comet with a long burning tail fills one upper corner of it, seconds from the ground."
        ),
        light="A warm orange glare from the comet over everything, long shadows pointing away from it.",
        players=(
            Player("speaker", "a green T. rex with a big head, tiny arms and small round eyes, the largest dinosaur in the group"),
            Player("herd", "two or three other dinosaurs: a long-necked one, a three-horned one, a small one"),
        ),
        beats=(
            Beat(
                "The scene",
                "wide shot from low on the plain, the dinosaurs across the lower third, the comet high on the other side",
                (
                    (
                        "speaker",
                        "stands in front of the herd, head tipped up toward the comet, tiny arms raised, mouth open in "
                        "dismay about entirely the wrong thing",
                    ),
                    ("herd", "all stare up at the comet beside the speaker, mildly worried, nobody running"),
                ),
                "the petty worry in a speech bubble from the T. rex; an optional label on the comet and one on the herd",
            ),
        ),
        why_it_works=(
            "Extinction is seconds away and the dinosaur frets about something small and human: the size of the comet "
            "against the pettiness of the line is the whole joke."
        ),
        may_change="what the comet is made of or labelled with, and one small office prop on a dinosaur, themed to the post",
        must_keep="dinosaurs on the ground looking up, one enormous burning comet about to hit, one speech bubble that misses the point",
        common_failures=(
            "the comet small or already landed",
            "dinosaurs running or screaming in terror",
            "dinosaurs looking at the viewer instead of the sky",
            "a line that is about the comet itself",
        ),
        lead="creature",
    ),
    "olympic_shooter": FormatScene(
        internet_name="Turkish Olympic Shooter (Full Gear vs. No Gear)",
        source="two press photographs from the shooting events at the 2024 Olympics, side by side",
        setting=(
            "An indoor Olympic shooting hall in both panels: a deep blue wall with large, soft abstract shapes in lighter "
            "blues. Right panel: a couple of press photographers out of focus in the stands above the wall. The target is far "
            "out of frame."
        ),
        light="Bright, even sports-hall light.",
        players=(
            Player(
                "geared",
                "a young competitor with short dark hair in a stiff, padded black, red and grey shooting suit with straps and "
                "buckles, a red headband holding a black blinder over one eye, a big round sight in front of the other, a "
                "thick padded glove",
                "a long, high-tech Olympic target rifle full of knobs and adjusters",
            ),
            Player(
                "casual",
                "a lean man of about fifty with short, tousled silver-grey hair, in ordinary everyday glasses, a loose white "
                "sports T-shirt and dark trousers; no visor, no lens, no ear defenders",
                "a small sports air pistol",
            ),
        ),
        beats=(
            Beat(
                "Left panel",
                "medium shot from the waist up, three-quarters from the front",
                (
                    (
                        "geared",
                        "leans back with the rifle at the shoulder and an elbow braced on the hip, aiming past the camera at the "
                        "far target outside the frame, body locked and tense, face half hidden behind all the equipment",
                    ),
                ),
                "the over-equipped way as a caption under or over the panel",
            ),
            Beat(
                "Right panel",
                "medium shot from the thighs up, the man the same size as the left shooter",
                (
                    (
                        "casual",
                        "stands upright and loose, one arm straight out to the left toward the far target outside the frame, the "
                        "other hand resting in his trouser pocket, both eyes open, face perfectly relaxed",
                    ),
                ),
                "the plain way as a caption under or over the panel",
            ),
        ),
        why_it_works=(
            "Same games, same kind of medal: one needs every gadget made, the other turned up in a T-shirt. The hand "
            "in the pocket says the plain way is the expert's way."
        ),
        may_change="what the left one's gadgets are and what each one holds (a laptop, a pencil, a pointer), themed to the post",
        must_keep=(
            "two shooters side by side, each aiming at a target out of frame; the left covered in equipment; the "
            "right in a T-shirt and ordinary glasses with one hand in his pocket"
        ),
        common_failures=(
            "aiming at the viewer or at each other",
            "the right one wearing any gear",
            "no hand in the pocket",
            "flags, rings, sponsor names or lettering on the clothes or the wall",
        ),
        lead="person",
    ),
    "same_picture": FormatScene(
        internet_name="They're the Same Picture (The Office)",
        source="two stills of a 2000s mockumentary sitcom set in an office, stacked",
        setting="A plain paper-company office: beige walls, a desk, blinds and filing cabinets out of focus behind.",
        light="Flat fluorescent office light.",
        players=(
            Player(
                "worker",
                "a woman in her late twenties with shoulder-length wavy light-brown hair, in a pale button-up blouse and a soft cardigan",
            ),
            Player("sheets", "two printed sheets of paper of the same size"),
        ),
        beats=(
            Beat(
                "Top panel",
                "close-up on a desk from above, the two sheets side by side filling the frame",
                (("sheets", "held up next to each other by two hands at the edges, one label printed large on each"),),
                "a label on each sheet; an optional subtitle along the bottom",
            ),
            Beat(
                "Bottom panel",
                "medium close-up at eye level, head and shoulders",
                (
                    (
                        "worker",
                        "looks straight at the viewer with a small, patient, closed-mouth smile and slightly raised brows: "
                        "she has checked, and there is no difference",
                    ),
                ),
                "her verdict as a subtitle along the bottom",
            ),
        ),
        why_it_works="Somebody insists there is a difference; her polite little smile settles that there is none.",
        may_change="what is on her desk and what the sheets look like, themed to the post",
        must_keep="two sheets side by side above, the calmly smiling office worker below, her flat verdict as the last words",
        common_failures=(
            "an angry or confused worker",
            "only one sheet",
            "the verdict placed above the sheets",
        ),
        lead="person",
    ),
    "boardroom_suggestion": FormatScene(
        internet_name="Boardroom Meeting Suggestion",
        source="a webcomic page, clean ink lines and flat colours",
        setting=(
            "A corporate boardroom high in a glass skyscraper: a long table, a chart on an easel, big windows with sky "
            "behind. The last panel is outside, along the building's glass front."
        ),
        light="Flat comic daylight.",
        players=(
            Player("boss", "a stocky middle-aged man with slicked dark hair in a dark suit and red tie"),
            Player("pleaser_one", "a woman with a neat bob in a grey suit jacket"),
            Player("pleaser_two", "a man with glasses, a shirt and a tie"),
            Player("honest_one", "a relaxed young man with messy brown hair in a casual shirt, no tie"),
        ),
        beats=(
            Beat(
                "Panel 1 (wide, on top)",
                "wide shot of the table from its foot",
                (("boss", "stands at the head of the table, one arm out, asking the room"),),
                "the boss's question in a speech bubble",
            ),
            Beat(
                "Panel 2 (a row of three)",
                "three equal medium close-ups side by side",
                (
                    ("pleaser_one", "answers brightly, one finger up"),
                    ("pleaser_two", "answers eagerly, leaning in"),
                    ("honest_one", "leans back in his chair and says the obvious thing with a shrug"),
                ),
                "one short speech bubble each, in reading order",
            ),
            Beat(
                "Panel 3 (lower left)",
                "tight close-up",
                (("boss", "glares at the honest one, brows down, jaw set, face darkening"),),
            ),
            Beat(
                "Panel 4 (lower right)",
                "wide shot outside the skyscraper",
                (("honest_one", "flies backwards out of a smashed window high up, arms and legs flailing, bits of glass around him"),),
            ),
        ),
        why_it_works="Two safe answers build the rhythm, the true one breaks it, and the punishment proves nobody wanted the truth.",
        may_change="what is on the easel and what the room holds, themed to the post",
        must_keep="the question, three answers in a row, the boss's glare, the third person thrown out of the window",
        common_failures=(
            "the wrong person thrown out",
            "words in the last two panels",
            "the answers out of order",
        ),
        lead="person",
    ),
    "trade_offer": FormatScene(
        internet_name="Trade Offer",
        source="a still from a short vertical video with bold text laid over it",
        setting="A plain indoor wall behind him, softly lit; a wide red banner across the top of the picture.",
        light="Soft indoor light on the face.",
        players=(Player("dealer", "a young man with short dark hair in a dark suit, white shirt and dark tie, very serious"),),
        beats=(
            Beat(
                "The picture",
                "medium shot at eye level, dead centre, facing the viewer",
                (
                    (
                        "dealer",
                        "stands square to the viewer below the banner, fingertips pressed together in front of his chest, "
                        "chin a little down, a sly, businesslike look from under his brows",
                    ),
                ),
                "the banner's words between two small warning triangles; under it, what he receives in a column on the left "
                "and what you receive in a column on the right; an optional label on his chest",
            ),
        ),
        why_it_works="The solemn banner and the businesslike pose frame a robbery as a fair deal; the right column gives it away.",
        may_change="one prop on the dealer or his tie's pattern, themed to the post",
        must_keep=(
            "the red banner on top, two columns under it (what he receives on the left, what you receive on the right), "
            "the suited man in the middle with his fingertips together"
        ),
        common_failures=(
            "the columns swapped",
            "a friendly handshake pose",
            "no banner",
        ),
        lead="person",
    ),
    "iceberg": FormatScene(
        internet_name="The Iceberg",
        source="a photo composite of an iceberg seen above and below the waterline",
        setting=(
            "Open sea cut in half by the waterline about a quarter of the way down: pale sky above, water below that "
            "darkens from turquoise to near-black at the bottom."
        ),
        light="Cold, bright daylight on the tip; the light fades with depth until the bottom is almost lost.",
        beats=(
            Beat(
                "The scene",
                "straight-on cross-section, the whole iceberg in the frame, centred",
                (
                    ("tip", "a small, clean, sunlit peak above the water"),
                    ("mass", "a jagged body many times larger under the water, filling most of the picture"),
                ),
                "one label on the tip, the rest going down the underwater mass in order, the last at the very bottom",
            ),
        ),
        why_it_works="Everybody argues about the tip; each label deeper is truer and worse, and the last one is the punchline.",
        may_change="small things frozen into the ice, themed to the post",
        must_keep="a small tip above the waterline, a far bigger mass below, labels in order from the surface to the dark bottom",
        common_failures=(
            "the tip as big as the part below",
            "labels out of order",
            "labels too dim to read at the bottom",
        ),
        lead="nobody",
    ),
    "one_digging": FormatScene(
        internet_name="One Guy Digging While Everyone Watches",
        source="a press-style photograph of a road-works crew, often redrawn as a cartoon",
        setting="A street with the asphalt cut open: a waist-deep hole, a mound of earth, traffic cones, barriers and a parked van.",
        light="Plain overcast daylight.",
        players=(
            Player(
                "digger",
                "a sweating worker in a muddy orange high-visibility vest, a hard hat and heavy boots",
                "a shovel full of earth",
            ),
            Player(
                "watchers",
                "a row of four people in spotless high-visibility vests and hard hats, shirts and ties under them",
                "clipboards, a phone and a coffee cup between them",
            ),
        ),
        beats=(
            Beat(
                "The scene",
                "wide shot at eye level, the hole in the centre foreground",
                (
                    ("digger", "alone in the hole up to the waist, bent over the shovel mid-swing, straining"),
                    (
                        "watchers",
                        "stand in a loose half-circle around the edge, hands on hips or arms folded, looking down at the "
                        "digger, thoroughly at ease",
                    ),
                ),
                "one short label on each person, on the vest or just above the hat",
            ),
        ),
        why_it_works="Counting the people who watch is the joke: every label is a role, and only one of them holds a shovel.",
        may_change="what is being dug up and what the watchers hold, themed to the post",
        must_keep="exactly one person working in the hole, everyone else standing around it watching, a label on each",
        common_failures=(
            "a watcher who helps",
            "more than one shovel in use",
            "watchers looking away from the hole",
        ),
        lead="person",
    ),
    "dependency_tower": FormatScene(
        internet_name="Dependency (xkcd 2347)",
        source="a black-and-white stick-figure webcomic panel, thin hand-drawn lines on white",
        setting="A plain white page; the tower stands on a single ground line in the middle.",
        light="None: thin black line art on white, at most one accent colour on the tiny block.",
        beats=(
            Beat(
                "The scene",
                "straight-on front view, the whole tower in the frame",
                (
                    (
                        "tower",
                        "dozens of plain rectangular blocks of every size stacked high, wide slabs balanced on small ones, "
                        "leaning a little, improbably still standing",
                    ),
                    (
                        "tiny_block",
                        "one thin, short block low on the right side, visibly the only thing keeping the whole stack from toppling",
                    ),
                ),
                "a bracket or label for the whole tower at the top; an arrow with the second label, pointing at the tiny block",
            ),
        ),
        why_it_works="The eye follows the arrow from something enormous to something tiny, and every engineer has met that block.",
        may_change="what the blocks look like (servers, tables, notebooks), themed to the post",
        must_keep="a tall teetering stack, one tiny block near the bottom holding it all up, an arrow and a label pointing at that block",
        common_failures=(
            "the tiny block at the top",
            "a neat, stable tower",
            "every block labelled",
        ),
        lead="nobody",
    ),
    "square_wheels": FormatScene(
        internet_name="Too Busy to Improve (Square Wheels)",
        source="a single-panel business cartoon, simple figures and flat colours",
        setting="A bare dirt track with a few stones, an empty pale sky.",
        light="Flat cartoon daylight.",
        players=(
            Player("haulers", "two exhausted people in simple work tunics, one pulling at the front and one pushing at the back"),
            Player("helper", "a cheerful person in a plain tunic", "a perfectly round wheel under each arm"),
            Player("wagon", "a wooden cart piled with rocks on wheels that are plainly square"),
        ),
        beats=(
            Beat(
                "The scene",
                "wide shot from the side, the cart in the middle",
                (
                    (
                        "haulers",
                        "strain against the cart, bent double and sweating; the front one holds up a flat hand toward the helper to say no",
                    ),
                    ("helper", "stands to the left, facing them, holding a round wheel out with a hopeful smile"),
                    ("wagon", "tilts on a corner of a square wheel, barely moving"),
                ),
                "the helper's offer in one speech bubble, the refusal in another; an optional label on the cart",
            ),
        ),
        why_it_works="The fix is being handed to them and costs a minute; being too busy with the problem is exactly the problem.",
        may_change="what is piled on the cart and what the round wheel is labelled or made of, themed to the post",
        must_keep="square wheels on the loaded cart, two people struggling, a third offering a round wheel, a raised hand refusing it",
        common_failures=(
            "round wheels on the cart",
            "the haulers taking the wheel",
            "the haulers at ease",
        ),
        lead="person",
    ),
    "tree_swing": FormatScene(
        internet_name="What the Customer Really Wanted (Tree Swing)",
        source="an anonymous office cartoon passed around since the 1970s, a grid of simple drawings",
        setting="The same round, leafy tree on a small green hill in all six panels, on a plain pale background.",
        light="Flat cartoon colour.",
        beats=(
            Beat(
                "Panels 1 to 3 (top row)",
                "the same straight-on view of the tree in each",
                (
                    ("swing_one", "a swing with three planks stacked on the ropes, far too much of everything"),
                    ("swing_two", "a plank hung by ropes on both sides of the trunk, so it cannot move"),
                    ("swing_three", "the trunk cut through and propped up on poles so that the swing can pass"),
                ),
                "one short caption under each panel",
            ),
            Beat(
                "Panels 4 to 6 (bottom row)",
                "the same straight-on view",
                (
                    ("swing_four", "ropes tied around the trunk, the plank flat on the ground"),
                    ("swing_five", "a roller coaster, or a plush armchair, hanging from the branch"),
                    ("swing_six", "one old tyre on one rope, simple and perfect"),
                ),
                "one short caption under each panel, the real need last",
            ),
        ),
        why_it_works="Every handoff bends the request a little further, and the last panel shows how small it was all along.",
        may_change="what the absurd middle swings are made of, themed to the post",
        must_keep="six panels of one identical tree, a different wrong swing in each of the first five, a plain tyre swing in the last",
        common_failures=(
            "different trees",
            "a working swing before the last panel",
            "the tyre anywhere but last",
        ),
        lead="nobody",
    ),
    "bus_seats": FormatScene(
        internet_name="Two Guys on a Bus",
        source="a single-panel cartoon, soft colours and simple figures",
        setting=(
            "The back of a bus on a mountain road, seen from behind the seats. Through the left windows, a dark rock wall "
            "close by; through the right windows, a wide sunlit valley with a low golden sun."
        ),
        light="Cold blue shade on the left half, warm golden light on the right half.",
        players=(
            Player("gloomy", "a slumped man with dark hair in a dull blue sweater"),
            Player("happy", "a man of the same build with light hair in a warm yellow sweater"),
        ),
        beats=(
            Beat(
                "The scene",
                "wide shot down the bus, one passenger at each side window, an empty aisle between them",
                (
                    ("gloomy", "leans on the left window staring at the rock wall, mouth down, shoulders low"),
                    ("happy", "sits up at the right window gazing at the valley, a wide contented smile"),
                ),
                "one line above each passenger",
            ),
        ),
        why_it_works="One bus, one trip, two moods: only the window differs, so the reader compares the two lines.",
        may_change="what each window shows, themed to the post",
        must_keep="both on the same bus, the gloomy one on the dark side on the left, the happy one on the sunny side on the right",
        common_failures=(
            "two different buses",
            "both looking at the same view",
            "the same mood on both faces",
        ),
        lead="person",
    ),
    "boss_vs_leader": FormatScene(
        internet_name="Boss vs. Leader (Pulling the Block)",
        source="a motivational business graphic, flat silhouettes in two panels",
        setting="Bare ground and an empty pale background in both panels; the same huge stone block on ropes.",
        light="Flat colour, no shadows to speak of.",
        players=(
            Player(
                "boss", "a heavy-jawed middle-aged man with slicked-back hair in a dark suit and tie", "a desk chair on top of the block"
            ),
            Player("leader", "a woman in a shirt with rolled-up sleeves"),
            Player("team", "three people in plain work clothes on a thick rope"),
        ),
        beats=(
            Beat(
                "Top panel",
                "wide shot from the side",
                (
                    ("boss", "sits high on the block, leaning back, one arm thrust forward, ordering them on"),
                    ("team", "drag block and boss together, bent double and sweating"),
                ),
                "the first label beside the boss; an optional label on the block",
            ),
            Beat(
                "Bottom panel",
                "the same view",
                (
                    ("leader", "at the very front of the rope, pulling hardest and pointing the way ahead"),
                    ("team", "pull behind her, upright and moving"),
                ),
                "the second label beside the leader",
            ),
        ),
        why_it_works=(
            "Everyone has scrolled past the solemn version, so an honest or absurd pair of labels turns the poster's own "
            "seriousness into the joke."
        ),
        may_change="what the block is, themed to the post",
        must_keep="the same block and team in both panels; the boss riding on it above, the leader pulling in front below",
        common_failures=(
            "the leader riding the block",
            "two different loads",
            "the team missing",
        ),
        lead="person",
    ),
    "epic_handshake": FormatScene(
        internet_name="Epic Handshake",
        source="a painted recreation of an arm-wrestling-style handshake from a 1987 action film",
        setting="A plain, blurred warm background; nothing but the two arms.",
        light="Hard, warm side light that carves every muscle, with drops of sweat catching it.",
        players=(
            Player("left_arm", "a hugely muscular bare forearm and biceps, darker-skinned, a rolled white shirt sleeve at the edge"),
            Player("right_arm", "an equally muscular bare arm, lighter-skinned, a tight short sleeve at the edge"),
        ),
        beats=(
            Beat(
                "The scene",
                "tight close-up on the arms, no faces, the grip exactly in the centre",
                (
                    ("left_arm", "comes in from the left edge, elbow low, hand clasping the other at chest height"),
                    ("right_arm", "comes in from the right edge as its mirror, muscles straining"),
                ),
                "one label along each arm, the shared thing over the clasped hands",
            ),
        ),
        why_it_works="Two camps that never agree, joined with ridiculous intensity by one petty thing they share.",
        may_change="the sleeves or a small thing on each wrist, themed to the two groups",
        must_keep="two muscular arms from opposite sides, a clasp in the centre, a label on each arm and one over the hands",
        common_failures=(
            "whole people instead of arms",
            "an ordinary office handshake",
            "the middle label missing",
        ),
        lead="person",
    ),
    "exit_ramp": FormatScene(
        internet_name="Left Exit 12 Off Ramp",
        source="a still from a car-stunt video with a highway sign added",
        setting=(
            "A wide grey highway that forks: straight on, and an exit ramp to the right. A big green overhead sign with two "
            "halves, an arrow straight up on the left half and an arrow to the exit on the right half."
        ),
        light="Plain daylight.",
        beats=(
            Beat(
                "The scene",
                "wide shot from behind the car, the sign across the top half of the picture",
                (
                    ("sedan", "drifts sideways across the lane markings onto the exit ramp, front wheels turned hard, tyre smoke behind"),
                    ("other_lanes", "empty and perfectly fine, leading straight on"),
                ),
                "one destination on each half of the sign, a label on the car",
            ),
        ),
        why_it_works="The sensible road is wide open; the violence of the swerve shows how badly the driver wants the other one.",
        may_change="the kind of car or what is strapped to its roof, themed to the post",
        must_keep="an overhead sign with two destinations, a car skidding hard onto the exit, a label on the car",
        common_failures=(
            "the car driving calmly",
            "the car going straight on",
            "a sign with only one direction",
        ),
        lead="nobody",
    ),
    "unmasking": FormatScene(
        internet_name="Let's See Who This Really Is (Scooby-Doo Mask Reveal)",
        source="two frames of a 1969 mystery cartoon for children",
        setting="A gloomy old hallway with stone walls and a cobweb or two, the same in both panels.",
        light="Dim blue-green cartoon night, the figures a little brighter.",
        players=(
            Player(
                "unmasker",
                "a tall young man with neat blond hair in a white sweater over a blue-collared shirt, an orange neckerchief",
            ),
            Player("villain", "someone in a shapeless dark costume and a full-head monster mask, tied to a chair with thick rope"),
        ),
        beats=(
            Beat(
                "Top panel",
                "medium two-shot at eye level",
                (
                    ("unmasker", "stands beside the chair, one hand gripping the top of the mask, pleased with himself"),
                    ("villain", "sits tied up, mask still on, facing the viewer"),
                ),
                "the grand name on the mask; an optional speech bubble from the unmasker",
            ),
            Beat(
                "Bottom panel",
                "the same framing",
                (
                    ("unmasker", "holds the empty mask up in his hand, looking down at the face in surprise"),
                    ("villain", "the same body with an ordinary, sheepish face now showing"),
                ),
                "what it really is, on the villain",
            ),
        ),
        why_it_works="The big reveal is that the frightening, grand thing was something ordinary in a costume all along.",
        may_change="what the mask looks like, themed to the grand name",
        must_keep="the same tied-up figure in both panels, mask on above and off below, the grand name first and the plain truth last",
        common_failures=(
            "a different body in the second panel",
            "the reveal still masked",
            "both labels in one panel",
        ),
        lead="person",
    ),
    "conspiracy_board": FormatScene(
        internet_name="Pepe Silvia (Charlie's Conspiracy Board)",
        source="a still from a 2000s sitcom set in a mail room",
        setting=(
            "A cramped, windowless mail room; the whole wall behind him is covered in overlapping papers joined by a web of "
            "red string and pins."
        ),
        light="Harsh, sickly overhead light.",
        players=(
            Player("theorist", "a short, dishevelled man with messy dark hair and a scruffy beard, in a white shirt with a loose dark tie"),
        ),
        beats=(
            Beat(
                "The scene",
                "medium shot at eye level, slightly tilted, the board filling the background",
                (
                    (
                        "theorist",
                        "half turned from the board to the viewer, one hand slapped on a paper, the other arm flung out mid-"
                        "explanation, eyes huge and bloodshot, hair on end, mouth open",
                    ),
                ),
                "a caption across the top, an optional one across the bottom",
            ),
        ),
        why_it_works="Total conviction about something nobody can follow: the string makes sense only to him.",
        may_change="what kind of papers hang on the board (table diagrams, invoices), without readable words on them",
        must_keep="a wall of papers and red string, one wild-eyed man gesturing at it with both arms",
        common_failures=(
            "a calm presenter",
            "a neat, tidy board",
            "readable text on the papers",
        ),
        lead="person",
    ),
    "bike_fall": FormatScene(
        internet_name="Bike Fall (Stick in the Wheel)",
        source="a three-panel webcomic, simple figures and flat colours",
        setting="A plain path with a strip of grass and an empty pale sky, the same in all three panels.",
        light="Flat cartoon colour.",
        players=(
            Player("cyclist", "a simply drawn person with short dark hair in a plain T-shirt and shorts", "a bicycle and a long stick"),
        ),
        beats=(
            Beat("Panel 1 (top)", "wide side view", (("cyclist", "rides to the right at ease, holding a long stick in one hand"),)),
            Beat(
                "Panel 2 (middle)",
                "the same side view",
                (("cyclist", "leans forward and pushes the stick between the spokes of their own front wheel, face calm"),),
                "what they do to themselves",
            ),
            Beat(
                "Panel 3 (bottom)",
                "the same side view",
                (("cyclist", "lies on the ground beside the fallen bicycle, clutching one knee, teeth clenched, glaring off to the side"),),
                "whom they blame, in a speech bubble",
            ),
        ),
        why_it_works="We watched them do it: the blame in the last panel is funny because the stick is still in the wheel.",
        may_change="what the stick is, themed to the post",
        must_keep="the same rider in three stacked panels: riding, the rider's own hand putting the stick in, then on the ground blaming",
        common_failures=(
            "someone else putting the stick in",
            "the panels out of order",
            "the last panel without blame",
        ),
        lead="person",
    ),
    "unfinished_horse": FormatScene(
        internet_name="Unfinished Horse Drawing",
        source="a pencil drawing of a horse whose quality collapses from back to front",
        setting="A blank sheet of off-white drawing paper.",
        light="None: graphite pencil on paper.",
        players=(Player("horse", "one horse standing in profile, facing right, drawn at three very different levels of skill"),),
        beats=(
            Beat(
                "The drawing",
                "flat side view, the horse filling the width of the sheet",
                (
                    (
                        "horse",
                        "the rear and hind legs in superb, realistic shading down to every hair; the belly and back in plain "
                        "clean outlines; the front legs, neck and head a wobbly child's scribble with a dot eye and a silly smile",
                    ),
                ),
                "one label over each part, from left to right",
            ),
        ),
        why_it_works="One line of ink shows the whole story of a project: the care, the slide and the panic before the deadline.",
        may_change="a saddle or blanket themed to the post, drawn at the skill level of the part it sits on",
        must_keep="one single horse whose drawing gets worse from the superb rear on the left to the scribbled head on the right",
        common_failures=(
            "the head drawn well",
            "three separate horses",
            "an even level of skill throughout",
        ),
        lead="creature",
    ),
    "pool_kid": FormatScene(
        internet_name="Mother Ignoring Kid Drowning in a Pool",
        source="two stacked photographs: a family in a swimming pool, and a skeleton seated under water",
        setting="A bright blue backyard pool seen at the waterline on top; below, the clear blue-green bottom of the same pool.",
        light="Sunny and sparkling on top, dim and greenish at the bottom.",
        players=(
            Player("mother", "a smiling woman with wet dark hair in a plain one-piece swimsuit with a high neckline"),
            Player("favorite", "a small laughing kid in a swim shirt and arm floats"),
            Player("ignored", "a slightly older kid in a swim shirt and arm floats"),
            Player("forgotten", "a clean cartoon skeleton on a kitchen chair, a little seaweed on it"),
        ),
        beats=(
            Beat(
                "Top panel",
                "medium shot just above the water",
                (
                    ("mother", "holds the favorite up with both hands and beams at them, her back to the other kid"),
                    ("favorite", "laughs in her arms, lifted clear of the water"),
                    ("ignored", "splashes and waves an arm behind her, head above the water, comically annoyed that nobody looks"),
                ),
                "one label on each of the three",
            ),
            Beat(
                "Bottom panel",
                "wide shot of the pool floor",
                (("forgotten", "sits upright on the chair at the bottom, patient, hands on its knees"),),
                "the last label on the skeleton",
            ),
        ),
        why_it_works="It goes from favourite to ignored to long forgotten, and the skeleton at the bottom is the one everybody winces at.",
        may_change="what the favourite is holding or what lies on the pool floor, themed to the post",
        must_keep="mother and favourite together, a second kid ignored behind her, the skeleton on its chair at the bottom, four labels",
        common_failures=(
            "the mother looking at the ignored kid",
            "real distress instead of comic annoyance",
            "no skeleton panel",
        ),
        lead="person",
    ),
    "goose_chase": FormatScene(
        internet_name="Goose Chasing (Peace Was Never an Option)",
        source="a two-panel webcomic, loose ink lines and flat colours",
        setting="An empty park path and a strip of grass, almost no background.",
        light="Flat cartoon colour.",
        players=(
            Player("goose", "a white goose with an orange beak and feet, a long neck and one hard black eye"),
            Player("runner", "a plainly drawn person in a shirt and trousers"),
        ),
        beats=(
            Beat(
                "Panel 1 (left)",
                "wide side view",
                (
                    ("goose", "stands still on the path, neck stretched up at the person, asking its question"),
                    ("runner", "has stopped walking and looks down at it with a nervous half-smile"),
                ),
                "an optional claim from the person, then the goose's question in a speech bubble",
            ),
            Beat(
                "Panel 2 (right)",
                "wide side view, motion lines",
                (
                    ("goose", "charges after the person, wings spread, neck low, beak wide open, shouting"),
                    ("runner", "flees at full speed out of the frame, looking back in fear, arms up"),
                ),
                "the same question again, bigger, from the goose",
            ),
        ),
        why_it_works="It is a fair question, and running from it is the answer; the goose will not let it go.",
        may_change="what the person carries or wears, themed to the post",
        must_keep="the goose asking calmly, then chasing with wings out while the person runs; the same question, louder",
        common_failures=(
            "the person chasing the goose",
            "a cute, friendly goose in the second panel",
            "an answer from the person",
        ),
        lead="creature",
    ),
    "side_eye_puppet": FormatScene(
        internet_name="Awkward Look Monkey Puppet",
        source="two stills of a hand puppet from an old children's TV programme",
        setting="A plain, slightly blurred studio backdrop in both frames; a white caption band on top.",
        light="Flat old-television light.",
        players=(Player("puppet", "a brown monkey hand puppet with a tan felt face, big round white eyes and a small red shirt"),),
        beats=(
            Beat(
                "Frame 1 (left)",
                "close-up on the head and shoulders",
                (("puppet", "faces a little to the left, both pupils turned toward the viewer, mouth shut in a flat line"),),
            ),
            Beat(
                "Frame 2 (right)",
                "exactly the same close-up",
                (("puppet", "the head has not moved, but both pupils have slid away to the far side, avoiding the viewer"),),
                "one caption in the band above both frames",
            ),
        ),
        why_it_works="Only the eyes move, and that is a full confession.",
        may_change="the puppet's shirt or one small prop, themed to the post",
        must_keep="two nearly identical close-ups of one puppet: eyes on the viewer first, eyes sliding away second, a blank face in both",
        common_failures=(
            "a real, living monkey",
            "an open or smiling mouth",
            "the head turning instead of the eyes",
        ),
        lead="creature",
    ),
    "strong_dog_weak_dog": FormatScene(
        internet_name="Swole Doge vs. Cheems",
        source="two cut-out dog pictures pasted on a white page",
        setting="A plain white page with nothing on it but the two dogs and the words.",
        light="Even light with no background; soft shading on the dogs.",
        players=(
            Player("strong", "a cream-and-tan Shiba Inu head on a hugely muscular, upright, human-shaped dog body"),
            Player("weak", "a small, round, ordinary cream-and-tan Shiba Inu"),
        ),
        beats=(
            Beat(
                "The scene",
                "flat front view, the strong dog about twice as tall as the weak one",
                (
                    ("strong", "stands on the left, chest out, arms slightly away from the body, calm and superior"),
                    ("weak", "sits on the right on its haunches, shoulders down, looking up with watery eyes"),
                ),
                "each dog's name above it and its line below it",
            ),
        ),
        why_it_works="The size of the muscles sets the scale of the old heroics; the tiny complaint on the right collapses it.",
        may_change="one prop or garment on each dog, themed to who it is",
        must_keep="the muscular dog on the left, the small sad sitting dog on the right, white ground, a name and a line for each",
        common_failures=(
            "two dogs of the same size",
            "the weak dog on the left",
            "people instead of dogs",
        ),
        lead="dog",
    ),
    "confused_math": FormatScene(
        internet_name="Math Lady (Confused Lady)",
        source="four stills from a Brazilian television soap opera with formulas laid over them",
        setting="A dim, warm living room out of focus behind her in every frame; faint white formulas and geometry float in front.",
        light="Warm, low evening light on the face.",
        players=(Player("thinker", "a woman in her forties with shoulder-length wavy blonde hair, light make-up and a dark top"),),
        beats=(
            Beat(
                "Frames 1 and 2 (top row)",
                "close-ups of the face at eye level",
                (("thinker", "looks up and to one side, brow knitted, lips parted, trying to follow"),),
                "one caption in a white band above the four frames",
            ),
            Beat(
                "Frames 3 and 4 (bottom row)",
                "the same close-ups, a little tighter",
                (
                    (
                        "thinker",
                        "eyes dart the other way, then narrow at nothing, more lost than before",
                    ),
                ),
            ),
        ),
        why_it_works="The harder she thinks the less it adds up; the floating formulas make a small question look like physics.",
        may_change="what floats over her face (axes, curves, currency signs), themed to the post",
        must_keep="four frames of the same puzzled woman, eyes in a different direction each time, faint formulas over the picture",
        common_failures=(
            "a happy or confident face",
            "formulas so bright they hide the face",
            "four different people",
        ),
        lead="person",
    ),
    "one_does_not_simply": FormatScene(
        internet_name="One Does Not Simply Walk into Mordor",
        source="a still from a 2001 fantasy film",
        setting="An open stone council terrace in autumn, blurred trees and carved pillars behind him.",
        light="Soft, grey-gold daylight.",
        players=(
            Player(
                "warrior",
                "a man in his forties with shoulder-length light-brown hair and a short beard, in a dark leather-and-cloth "
                "medieval coat with a fur collar",
            ),
        ),
        beats=(
            Beat(
                "The picture",
                "medium close-up at eye level, seated, turned slightly to the right",
                (
                    (
                        "warrior",
                        "leans forward gravely, eyes lowered to one side, one hand raised in front of him with thumb and "
                        "forefinger joined in a ring, mid-sentence",
                    ),
                ),
                "bold captions across the top and the bottom",
            ),
        ),
        why_it_works="Epic gravity spent on a chore: the solemn gesture makes the everyday task sound like a doomed quest.",
        may_change="one small detail on the coat or behind him, themed to the post",
        must_keep="the bearded warrior in the fur collar, the ring of thumb and forefinger, a grave face, captions above and below",
        common_failures=(
            "a smile",
            "no hand gesture",
            "a battle scene",
        ),
        lead="person",
    ),
    "tuxedo_bear": FormatScene(
        internet_name="Tuxedo Winnie the Pooh",
        source="two edited frames of an old animated children's film, stacked",
        setting="The same cosy room in both rows: a red-brown armchair by a plain warm wall; the right half of each row is white.",
        light="Soft, warm lamp light.",
        players=(
            Player("bear", "a round, soft yellow cartoon bear with small ears and tiny eyes, redrawn as our own homage of the original"),
        ),
        beats=(
            Beat(
                "Top row, left half",
                "medium shot, the bear in the armchair",
                (("bear", "slouches in a plain red shirt, eyes half shut, mouth flat, chin on one paw, unimpressed"),),
                "the plain version in the white right half",
            ),
            Beat(
                "Bottom row, left half",
                "the same framing",
                (("bear", "sits upright in a black tuxedo and bow tie, eyebrows up, eyes half-lidded, a smug little smile"),),
                "the fancy version in the white right half",
            ),
        ),
        why_it_works="It is the same bear and the same thing; only the suit and the wording got more expensive.",
        may_change="what the bear holds in the second row, themed to the post",
        must_keep="two rows, bear left and words right, bored and plain above, tuxedo and smug below, the same chair",
        common_failures=(
            "a tuxedo in both rows",
            "a realistic bear",
            "the words over the bear",
        ),
        lead="creature",
    ),
    "sipping_tea": FormatScene(
        internet_name="But That's None of My Business (Kermit Sipping Tea)",
        source="a still from a tea commercial starring a famous puppet frog",
        setting="A bright cafe window seat: soft, blurred beige and grey daylight behind the frog, nothing else in focus.",
        light="Soft daylight from behind, a small warm sun glint shining through the tea.",
        players=(
            Player(
                "frog",
                "a green felt puppet frog with a wide, thin mouth, round white eyes on top of the head and a pointed felt "
                "collar, redrawn as our own homage of the original",
                "a clear glass cup of amber tea with a blank yellow tea-bag tag hanging over the rim",
            ),
        ),
        beats=(
            Beat(
                "The picture",
                "close-up in profile: the frog's head and shoulders fill the right half, the cup the left",
                (
                    (
                        "frog",
                        "faces left in full profile, one thin arm lifting the glass cup, lips on the rim mid-sip, eyes calmly "
                        "ahead, entirely unbothered",
                    ),
                ),
                "the pointed observation across the top, the closing line across the bottom",
            ),
        ),
        why_it_works=(
            "The frog says the rude, true thing everybody is avoiding, then hides behind a polite sip. The calm is what makes it sting."
        ),
        may_change="one themed detail: what the tag on the tea bag shows, or what is blurred in the window",
        must_keep="one green puppet frog in profile sipping amber tea from a clear glass cup, a caption above and one below",
        common_failures=(
            "the frog facing the viewer",
            "a mug instead of a clear glass cup",
            "an angry or laughing frog",
            "a realistic frog",
            "a brand name on the tag",
        ),
        lead="creature",
    ),
    "disaster_girl": FormatScene(
        internet_name="Disaster Girl",
        source="an amateur photograph from 2005",
        setting="A quiet suburban street; behind her a two-storey wooden house is on fire, with smoke and a fire engine.",
        light="Dull daylight, an orange glow from the fire behind.",
        players=(Player("girl", "a girl of about five with straight shoulder-length brown hair in a plain light-coloured top"),),
        beats=(
            Beat(
                "The picture",
                "close foreground, her head and shoulders low in one corner, the burning house sharp behind her",
                (("girl", "has turned her head back over her shoulder to the viewer, chin down, a small, sly, knowing half-smile"),),
                "a bold caption across the top, an optional one across the bottom",
            ),
        ),
        why_it_works="Everyone else is busy with the fire and she is looking at you: the smirk is the confession.",
        may_change="what is burning behind her, themed to the post",
        must_keep="the girl in the near foreground smirking back at the viewer, a big fire behind her, nobody near her",
        common_failures=(
            "a frightened or crying girl",
            "the girl watching the fire",
            "a small fire",
        ),
        lead="person",
    ),
    "draw_25": FormatScene(
        internet_name="UNO Draw 25 Cards",
        source="a two-panel webcomic about a card game",
        setting="Left panel: a hand holds one card up close. Right panel: a plain table edge and a flat-colour background.",
        light="Flat cartoon colour.",
        players=(
            Player(
                "player",
                "a plainly drawn man with short dark hair and tired eyes in a simple grey T-shirt",
                "an enormous fan of colourful playing cards",
            ),
        ),
        beats=(
            Beat(
                "Left panel",
                "close-up on a single white-bordered card",
                (("player", "only his fingers, holding the card by its lower edge"),),
                "the choice printed on the card, ending in 'or draw 25'",
            ),
            Beat(
                "Right panel",
                "medium shot across the table",
                (
                    (
                        "player",
                        "sits behind a huge fan of at least twenty-five cards that he can barely hold in both hands, looking "
                        "straight ahead, stubborn and at peace with it",
                    ),
                ),
                "who it is, as a label on his chest or above him",
            ),
        ),
        why_it_works="The task on the card is tiny and the penalty is absurd, and he did not hesitate.",
        may_change="the pattern on the cards, themed to the post, with no real game's logo",
        must_keep="the card with the choice on the left, the labelled player with a ridiculous armful of cards on the right",
        common_failures=(
            "only a few cards in his hands",
            "the card without 'or draw 25'",
            "a real game's logo",
        ),
        lead="person",
    ),
    "pointing_at_screen": FormatScene(
        internet_name="Leonardo DiCaprio Pointing at the TV",
        source="a still from a 2019 film set in 1969 Los Angeles",
        setting="A dim 1960s living room: wood panelling, a low lamp, a big armchair; the television is just out of frame.",
        light="Warm lamp light, with a cool flicker from the television on his face.",
        players=(
            Player(
                "viewer",
                "a man in his forties with combed-back dark-blond hair, in a mustard-yellow knit shirt",
                "a drink in one hand",
            ),
        ),
        beats=(
            Beat(
                "The picture",
                "medium shot at eye level, from the side of the television",
                (
                    (
                        "viewer",
                        "has jerked upright, half out of the chair, one arm straight out with a finger pointing at the "
                        "screen, brows up, mouth open mid-word, the drink forgotten in the other hand",
                    ),
                ),
                "one caption in a band above the picture",
            ),
        ),
        why_it_works="Pure, slightly silly delight at recognizing something, wildly out of proportion to what it is.",
        may_change="what the glow of the screen shows on the wall or what stands on the side table, themed to the post",
        must_keep="a man rising from an armchair and pointing hard at a screen, a drink in the other hand, a caption above",
        common_failures=(
            "pointing at the viewer",
            "a relaxed, seated man",
            "a bored face",
        ),
        lead="person",
    ),
    # -- chart jokes, artifacts and free comics: the joke's logic only --------------------------------------------
    "joke_pie_3d": FormatScene(
        internet_name="Terrible 3D pie chart",
        why_it_works="A chart every data person loves to hate, used with a straight face; the one huge slice is the punchline.",
        may_change="the slices and the fake source line",
        must_keep="a deadpan title, a glossy tilted exploded pie, the biggest slice absurd",
    ),
    "joke_pie": FormatScene(
        internet_name="Zombie-apocalypse pie chart",
        why_it_works="A solemn survey-style pie where one slice swallows the chart: the data admits what everyone really does.",
        may_change="the slices and the fake source line",
        must_keep="a plain chart-maker look, a deadpan title, one slice of 80% or more listed last",
    ),
    "joke_bar": FormatScene(
        internet_name="Deadpan bar chart",
        why_it_works="A serious chart of an unserious truth; realism sells it and the one towering bar is the punchline.",
        may_change="the categories, the axis unit and the fake source line",
        must_keep="a clean, credible chart with one bar ridiculously taller than the rest",
    ),
    "labeled_map": FormatScene(
        internet_name="Labeled map joke (North, Still North)",
        why_it_works="A map that labels everything the same or absurdly: confident cartography of total confusion.",
        may_change="the labels and the map's name",
        must_keep="a plain outline map, short all-caps labels scattered across it, the repetition or absurdity building",
    ),
    "spurious_correlation": FormatScene(
        internet_name="Spurious correlation chart",
        why_it_works="Two unrelated things track each other perfectly, presented with full statistical solemnity.",
        may_change="the two series and the deadpan note",
        must_keep="a serious dual-axis line chart, two absurdly matched series, a straight-faced correlation line",
    ),
    "venn": FormatScene(
        internet_name="Venn diagram joke",
        why_it_works="Two or three sensible circles whose tiny overlap is the devastating part.",
        may_change="the circles and whether there are two or three",
        must_keep="overlapping translucent circles, short labels, the punchline in the intersection",
    ),
    "comic_strip_3": FormatScene(
        internet_name="Three-panel comic strip",
        why_it_works="Setup, a literal-minded or punny misreading, then a deadpan last word.",
        may_change="the characters, the setting and the staging of each panel",
        must_keep="three panels read left to right, the same characters throughout, the shortest line last",
    ),
    "comic_grid_4": FormatScene(
        internet_name="Four-panel comic",
        why_it_works="Three beats of build and one of collapse: the fourth panel turns the first three over.",
        may_change="the characters, the setting and the staging of each panel",
        must_keep="four panels in reading order, the same characters throughout, the turn in the last panel",
    ),
    "chat_thread": FormatScene(
        internet_name="Team chat screenshot",
        why_it_works="It reads like a real screenshot of a painfully familiar exchange; the last message does the damage.",
        may_change="the channel, the names and the messages",
        must_keep="a believable chat window, short messages, the punchline as the final message",
    ),
    "terminal": FormatScene(
        internet_name="Terminal session joke",
        why_it_works="A command and its brutally honest output: the machine says what the team will not.",
        may_change="the commands and the window title",
        must_keep="a real-looking terminal, plausible commands, the punchline as the last output",
    ),
    "nutrition_label": FormatScene(
        internet_name="Nutrition Facts label parody",
        why_it_works="A familiar, authoritative label listing the true ingredients of something that is not food.",
        may_change="the product, the rows and their percentages",
        must_keep="the black-and-white label look with heavy rules, absurd values stated soberly, a last laugh in the footnote",
    ),
    "alignment_chart": FormatScene(
        internet_name="Alignment chart",
        why_it_works="Nine recognisable behaviours sorted from saintly to unhinged; readers hunt for themselves in the grid.",
        may_change="the subject and all nine entries",
        must_keep="a 3x3 grid, lawful to chaotic across and good to evil down, the chaotic-evil cell the wildest",
    ),
}


# How a brief that names its original starts the scene (``look``): only such a brief is shown the original's picture.
NAMED_MARK = "The original picture:"
# The house look lights and dresses every painting the same way; a famous meme's own light and background come first.
SCENE_WINS = "Where the Look below and this scene disagree about the light, the background or the drawing's finish, the scene wins."


def names_original(brief: str) -> bool:
    """Whether a painting brief describes its original by source (so the original may be shown with it)."""
    return NAMED_MARK in (brief or "")


def scene_for(format_id: str) -> FormatScene | None:
    return SCENES.get((format_id or "").strip())


def writers(format_id: str) -> str:
    """What the writers' room is told with the format's menu entry: why the joke works and how far a remix may go."""
    scene = scene_for(format_id)
    if scene is None:
        return ""
    return f" Why it works: {scene.why_it_works} Remix: you may change {scene.may_change}; always keep {scene.must_keep}."


def staging(scene: FormatScene) -> list[str]:
    """The scene beat by beat, one line each: the camera, what every role does and where the words sit."""
    lines = []
    for beat in scene.beats:
        roles = "; ".join(f"{_name(role)}: {what}" for role, what in beat.action)
        words = f" Words: {beat.words}." if beat.words else ""
        lines.append(f"- {beat.name} ({beat.camera}): {roles}.{words}")
    return lines


def look(format_id: str, *, named: bool = True) -> str:
    """How the original looks before anyone moves: what the picture is, its setting, its light and who is in it.

    ``named=False`` leaves the picture's source out (a description-only brief names no meme and no origin)."""
    scene = scene_for(format_id)
    if scene is None or not scene.staged:
        return ""
    lines = []
    if named and scene.source:
        lines.append(f"{NAMED_MARK} {scene.source}.")
    if scene.setting:
        lines.append(f"Setting: {scene.setting}")
    if scene.light:
        lines.append(f"Light: {scene.light}")
    if scene.players:
        lines.append("Who is in it:")
        lines += [f"- {_name(p.role)}: {p.who}" + (f"; {p.props}" if p.props else "") + "." for p in scene.players]
    return "\n".join(lines)


def guard(format_id: str) -> str:
    """What a recreation must keep and the ways it usually stops reading as the original."""
    scene = scene_for(format_id)
    if scene is None or not scene.staged:
        return ""
    lines = [f"What must stay exactly as in the original: {scene.must_keep}."]
    if scene.common_failures:
        lines.append(f"Ways a recreation fails (avoid every one): {'; '.join(scene.common_failures)}.")
    return "\n".join(lines)


def brief(format_id: str, *, named: bool = True) -> str:
    """The original's whole scene for whoever draws or changes it: ``look``, every beat (``staging``) and ``guard``."""
    scene = scene_for(format_id)
    if scene is None or not scene.staged:
        return ""
    return "\n".join([look(format_id, named=named), "Beat by beat:", *staging(scene), guard(format_id)])


def checklist(format_ids: list[str], names: dict[str, str] | None = None) -> str:
    """The fidelity checklist for the picture judge: what each format on the sheet must show to read as its original.

    ``names`` maps a format id to the catalog name the candidates are labelled with."""
    blocks = []
    for fid in dict.fromkeys(format_ids):
        scene = scene_for(fid)
        if scene is None or not scene.staged:
            continue
        label = (names or {}).get(fid) or fid
        lines = [f"[{label}] is the '{scene.internet_name}' meme. It must show: {scene.must_keep}."]
        if scene.setting:
            lines.append(f"  Setting: {scene.setting}")
        lines += [f"  {line[2:]}" for line in staging(scene)]
        if scene.common_failures:
            lines.append(f"  It fails when: {'; '.join(scene.common_failures)}.")
        blocks.append("\n".join(lines))
    return "\n".join(blocks)


# Formats whose original fixes who plays the lead (most classics: people; This is fine: its dog; the comet: its
# dinosaurs; the iceberg: nobody). Everything else
# (free comics, the caption meme) is cast by the roll in ``images/casting.py``.
PINNED_CAST: dict[str, str] = {fid: scene.lead for fid, scene in SCENES.items() if scene.lead}
