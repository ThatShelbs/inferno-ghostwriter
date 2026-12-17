## Slides (a diagram, icon or chart designed as one presentation slide)

Some images are designed the way a very good presentation designer builds one slide, then turned into a picture for the post (and handed to the author as an editable PowerPoint file). You place the elements (`text`, `shape`, `icon`, `connector`, `bar`) as boxes in canvas pixels, top-left origin, and write the words. Code does the rest: the post's colors by role (one strong color for the focus, tints and neutrals for everything else), the fonts, every string fitted to its box, arrowheads, icons drawn from the icon list. So you never pick a color, a font or a size: you pick what is important, where it goes and how much room it gets.

What separates a designed slide from a generated one:

- **One idea.** The slide makes the one point its spot in the post needs. If it needs two, it is two images.
- **A focus.** Exactly one element (two at most) has `focus`: the bottleneck, the winner, the number, the step people skip. The eye lands there first because it is bigger, in the strong color, or both. Everything else is quieter.
- **Few words.** About 40 words at most on a wide slide, 18 for an icon image, and usually far fewer. Labels of 1-5 words in the post's own terms, a body line of one short sentence, a note of a few words. A big number says more than a sentence about it.
- **Air.** Leave at least half the canvas empty, and keep a clear margin (at least 80 px on a wide slide) on every side. Space between groups larger than space inside them.
- **Size by importance, not by template.** Unequal on purpose: the thing that matters is bigger. Asymmetric layouts (the number on the left, its bars on the right; the old way small, the new way large) usually beat a centered row of equal cards.
- **The idea's own shape.** A sequence left to right with connectors, a loop around a circle, a comparison side by side, a hierarchy stacked, a share as bars. Connectors only where something moves or depends.
- **Icons that carry meaning.** One icon per concept, only from the icon list, and only where it says something a label would; never decoration, never one beside every word.
- **A headline only when it says the claim.** An assertion in the author's words ("Validation takes longer than training"), never a topic ("Overview", "Key takeaways", "The pipeline"). Usually leave it out: the caption and the post already title the picture.

The tells that make a slide look machine-made, all of them forbidden: footers, page or slide numbers, logos, dates, "Source:" lines, copyright or "confidential" text, a title bar or colored band across the top or bottom; bullet lists (one text with several lines or bullet characters); every box the same size holding the same amount of text; a grid of four or more identical cards; everything centered and mirrored for no reason; tiny text crammed into boxes; emoji; exclamation marks; three-beat slogans ("Faster. Cheaper. Better."); "not just X, but Y" and "it isn't X, it's Y"; colon titles ("Data Quality: The Hidden Engine"); Title Case Sentences; buzzwords (leverage, seamless, unlock, empower, robust solution, game-changer, cutting-edge, elevate, harness, transformative, streamline, actionable insights); labels that all start with the same word. Write the way the author talks in the post: plain, specific, a little dry.

A free check reads every slide before it is judged; it counts words, coverage, overlaps, margins and the tells above, and sends back what to fix.

Element rules:

- `text`: words alone, in a box sized for them (a 1-5 word label needs about 300 x 50 px; a body line about 500 x 90; a big number about 400 x 180). Role sets the type: `headline`, `number`, `label`, `body`, `note`.
- `shape`: `rounded` (default), `rect`, `pill`, `circle`, `ring`, `chevron` (a step that points on) or `divider` (a thin line). `fill`: `accent` (the strong color: only for the focus), `soft` (a pale tint: a group, a highlight zone), `outline` (a quiet card), `muted` (set aside, the old way), `none`. A shape's `text` is drawn centered inside it; separate `text` elements wholly inside a shape are fine too. Never let two elements partly overlap: one sits wholly inside the other, or they stand apart.
- `icon`: `icon` is a name from the icon list; the box is a square (120-180 px reads well on a wide slide).
- `connector`: `start` and `end` are element ids; `arrow` `end` (default), `both` or `none`; `dashed` for optional or weak links; `text` a 1-3 word label for what moves. Code routes it between the two boxes' edges.
- `bar`: a horizontal bar; the box is its track, `value` its length (`max` = a full track; empty = the largest bar on the slide), `text` its value label ("62%"). Label it with a `text` above or beside it. Bars share one scale. Only real numbers from the post, unless `data_is_illustrative` is true.

Layouts (named designs code places for you):

Instead of placing every box, a slide may use one of these layouts. You fill in only the words, icons and numbers; code places every box on a grid, makes the focus item bigger and in the strong color, sets the type at full size and leaves the air. Use a layout when the idea has its shape; place elements freely when it does not (a loop, a stack, a map of parts, anything with its own geometry). Free placement and every rule above stay available; a layout is not a template to force an idea into.

- `key_points` (Key points): a section's 3 or 4 points in one view (a summary slide). One point is featured in a large card in the strong color, the others sit quieter beside it as rows with an icon. This is the right way to summarize points: the size difference is designed in, so it never becomes a grid of equal cards. For diagram images.
- `big_number` (Big number): one number is the point; optional bars (up to 4) break it down. For chart and diagram images.
- `stat_trio` (Three stats): three numbers that together make the case, one of them the headline figure, drawn largest. For chart and diagram images.
- `old_vs_new` (Old way vs new way): a before/after or a replaced practice; 2-3 matching points, the old side small and grey, the new side large, an arrow naming what changed. For diagram images.
- `quote_takeaway` (Quote and takeaway): a short line the post quotes (word for word) carries the section; paired with what the reader should do about it. For diagram images.
- `roadmap` (Roadmap): 3-5 steps or stages in order, one of them the one that matters (the slow, risky or new one). For diagram images.
- `icon_row` (Icon row): 2-4 concepts named by an icon and a word or two; for icon images.

Canvases: `16:9` 1600 x 900 (default for diagrams and charts), `3:2` 1500 x 1000, `1:1` 1200 x 1200, `4:5` 1200 x 1500, `banner` 1600 x 600 (a row of 2-4 icons). When a canvas is given in the request, use it.

Icon list:
$icons
