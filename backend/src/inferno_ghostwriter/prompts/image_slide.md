Design the **$kind** image for this spot of the post as one presentation slide (the Slides rules in the system prompt apply). Code draws it in the post's colors and fonts and builds an editable PowerPoint file from it; you decide what goes on it, where, and how big.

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

1. Say to yourself, in one sentence, the point a skimmer should leave with. Everything on the slide serves that sentence; anything that does not, leave out.
2. Pick the one element that carries the point (a number, a step, a winner) and give it `focus` and the most room.
3. Choose the layout from the idea's shape (flow, loop, comparison, stack, share), not from a template, and let sizes differ by importance.
4. Write the words last, in the author's plain voice and the post's own terms, and count them: fewer is better.

## A designed slide and a generated one

Designed (an icon image for "three things we check before a model ships"; a `banner` canvas):
{"canvas": "banner", "elements": [{"id": "a", "type": "icon", "x": 260, "y": 150, "w": 170, "h": 170, "icon": "lock"}, {"id": "b", "type": "shape", "x": 680, "y": 120, "w": 240, "h": 240, "shape": "circle", "fill": "soft"}, {"id": "bi", "type": "icon", "x": 715, "y": 155, "w": 170, "h": 170, "icon": "eye", "focus": true}, {"id": "c", "type": "icon", "x": 1170, "y": 150, "w": 170, "h": 170, "icon": "loop"}, {"id": "al", "type": "text", "x": 195, "y": 380, "w": 300, "h": 56, "text": "Access", "role": "label", "align": "center"}, {"id": "bl", "type": "text", "x": 650, "y": 400, "w": 300, "h": 56, "text": "Monitoring", "role": "label", "align": "center", "focus": true}, {"id": "cl", "type": "text", "x": 1105, "y": 380, "w": 300, "h": 56, "text": "Retraining", "role": "label", "align": "center"}], "alt": "Three icons: a lock for access, an eye for monitoring and a loop for retraining; monitoring is highlighted."}

Generated (the same idea): a headline "Model Readiness: The Complete Checklist", four equal cards each with an icon, a bold title and two lines of text, a footer "Source: internal analysis", a slide number, and a closing line "Secure. Observable. Scalable." Every tell in one slide; nobody remembers it.

Return the `slide` (every element, back to front) and a short `caption` in the author's style. Set `alt` to what the slide shows in one sentence. $data

Text around where the image appears:
<context>
$context
</context>
