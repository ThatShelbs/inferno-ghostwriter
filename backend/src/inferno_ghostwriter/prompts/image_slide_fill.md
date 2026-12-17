Design the **$kind** image for this spot of the post as one presentation slide. Fill the `$layout` layout (the Slides rules and the layout list in the system prompt apply). You write the words and choose the icons and the focus; code places every box, sizes the focus bigger and in the strong color, and draws it in the post's colors and fonts (and builds an editable PowerPoint file from it).

The layout: $layout_guide

Post title: $title
What this image is for: $purpose
The idea to show:
<idea>
$idea
</idea>
$detail$variation
$canvas

The other images in this post (look like one set with them, and do not show what another image already shows):
$siblings

How to work:

1. Say to yourself, in one sentence, the point a skimmer should leave with. Every item on the slide serves that sentence.
2. Mark the one item that carries the point as `focus`: the step people skip, the number that matters, the habit that did the most. Only one.
3. Write the words last, in the author's plain voice and the post's own terms, and count them: labels of 1-5 words, lines under ten words, about 40 words on the whole slide (34 on a square or tall canvas, 18 for an icon image). Fewer is better.
4. Pick icons that say what their item means (from the icon list only). A headline only when it states the claim; usually leave it empty.

## A good fill and a weak one

Good (a `key_points` slide for "what made our eval suite trustworthy"):
{"layout": "key_points", "headline": "Four dull habits made our evals trustworthy", "points": [{"icon": "tag", "label": "Hand-label 200 answers", "body": "Before any judge prompt", "focus": true}, {"icon": "search", "label": "Read failures", "body": "Averages hide them"}, {"icon": "shuffle", "label": "Shuffle the order", "body": "Judges favor first answers"}, {"icon": "lock", "label": "Freeze the test set", "body": "Nobody tunes on it"}], "alt": "Four eval habits; hand-labelling 200 answers before writing a judge prompt is featured."}

Weak (the same idea): headline "Key Takeaways: Building Robust Evaluations", every point the focus or none, labels that all start with "Ensure", body lines that are whole sentences ("It is important to make sure that the test set is never used for tuning the model"), a star icon on every point, and "Accurate. Reliable. Scalable." as the last point. A generated look, and nobody remembers it.

Return the `fill` (with `layout` set to `$layout`) and a short `caption` in the author's style. Set `alt` to what the slide shows in one sentence. $data

Text around where the image appears:
<context>
$context
</context>
