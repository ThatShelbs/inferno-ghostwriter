The author wants to change this meme:
<instruction>
$instruction
</instruction>

The format (drawn by code from our cast and scene kit; you change the words, who plays each role, how a role is staged in each beat, and comic panels; you never draw):
<format>
$spec
</format>

Its beats, in order, with each role's staged pose and expression:
<beats>
$beats
</beats>

The meme now:
<current>
$current
</current>

The kit:
<kit>
$kit
</kit>

Apply the change and keep everything else exactly as it is. Return every text slot (unchanged ones as they are), the full cast, and for comics every panel.

How to restage a role (the famous formats, not comics):
- The cast has one entry per role with `beat` 0: who plays it (`kind`), plus an `accessory` or `prop` it should have in every beat ("give the dog glasses", "no hat" is accessory `none`).
- To change what a role does in one beat, add another entry for the same role and kind with that beat's number and only what changes: its `pose`, `expression`, `accessory` or `prop` ("in the last panel she should look shocked" is `expression` `shocked` with `beat` 4; "he should hold a mug in the first row" is `prop` `mug` with `beat` 1).
- A pose or expression given with `beat` 0 changes that role in every beat. Each beat's staged pose and expression is the joke of the format, so change one only when the author (or the fix) asks for it, and keep the beat recognizable: the turned-away palm, the blank stare, the frozen smile.
- Keep earlier beat entries that still apply; drop one to put that beat back to its staging.

Use only kinds, expressions, poses, accessories, props and backdrops from the kit. If the request needs something the kit cannot draw (a specific object, a real person, a different camera angle), get as close as the kit allows and say what you did in `note`.
