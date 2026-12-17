Plan a new post from the author's brief.

<brief>
$prompt
</brief>
$author_material$source_material$series_material
Settings:
- Topic area: $topic
- Audience: $audience
- Target length: about $target_words words
- Humor level $humor/10: $humor_guide
- Education level ($education): $education_guide
- Code snippets / LLM prompts: $include_code
- Publishing platform ($platform): $platform_guide
- Images: exactly $image_count image slots

Style dials (5 = the author's natural level; adjust emphasis within the author's voice, never abandon it):
$style_guide

$formula_guide
Plan to the formula: `hook` is the opener, `sections` follow the body structure, and `closing` is the closer. Where a part is left to the author's usual way, plan it as the voice profile describes. Titles should suit the article type and still follow the author's title formulas.

Image slot rules (each image is made by whatever does it best: code-drawn diagrams, charts and slides, a drawing or painting, a card of the post's own code, or, for "hands_on_viz", the post's own Python example run on real data):
- The first slot is the hero (`slot_id` "hero", kind "hero", `section_index` -1): it is also the thumbnail.
- The last slot is the closing meme (`slot_id` "meme", kind "meme", placed in the last section): a funny, relevant joke that lands the ending. The best ones pay off a running joke or key concept from this post; say which in `joke`, and the kind of meme that fits (a famous format, a chart joke, a short comic, a fake chat or terminal, a Nutrition Facts label, an alignment chart).
- Every other slot must add real value for the reader. Choose the kind that serves the text best:
  - "diagram" for how things connect or flow: an architecture, a flowchart or pipeline, a sequence of calls between services or agents, a decision tree, a cycle, layers, a comparison table, a before/after, what a total is made of (a treemap) or how a population narrows (subsets), volumes moving between stages (a Sankey), or a summary slide of 3-4 key points;
  - "chart" for anything quantitative, in the form the point needs (ranked bars, a slope, a dumbbell, a waterfall, small multiples, a heatmap, a waffle, a big number...), with realistic or real numbers;
  - "illustration" for a conceptual editorial image or visual metaphor that sets up a section (use sparingly: it teaches less than a diagram or chart);
  - "icon" for a set of 2-4 labelled concept icons that anchors a list of steps, principles or options;
  - "hands_on_viz" for a chart that a Python example in the post draws (see the hands-on data viz rule below);
  - "screenshot" when the post shows what a screen looks like (an app page, a settings or console page, a chat), or when a few lines of the post's own code, terminal session or LLM prompt deserve a picture with callouts (drawn as a code or prompt card from the post's own block; the author can swap in a real capture).
  Vary them: a post whose images are all the same kind of picture is dull. Unless the post is a roundup of one kind of visual, mix diagrams, charts, slides and cards, and never plan two images that make the same point.
  When a later image extends an earlier one (a chart followed by the same chart with the groups split out, a diagram followed by the same diagram with one more layer, a before then an after), set `builds_on` to the earlier slot's id so the two share data, colors and shapes. Plan the earlier slot so it can carry the second: its data should already contain what the second one needs. Leave `builds_on` empty otherwise.
  Hands-on data viz: $hands_on_guide
  Example visuals and exact forms: $visual_examples_guide
  Spread them through the post where they serve the text. Plan a slot for every visual example the post will show ("here is what it looks like"); code, prompts and file excerpts go in the text as code blocks instead. Give them ids "img2", "img3", and so on.
$repo_figures
Callbacks (threads the post comes back to, so it feels written by a person with a point rather than a list of sections):
- Plan one to three. A **key concept** is the idea the reader should leave with; set it up early, bring it back in later sections where it does new work (applied, extended, or tested), and land it in the closing.
- A **running joke** is a gag specific to this post, set up once and called back with a twist. Plan one only at humor level 3 or higher, and only in the author's kind of humor; at humor 0-2 plan key concepts only.
- Each revisit must add something (a new angle, an escalation, a payoff); never repeat the same line.

When a `<series>` block is given, plan this part's job and nothing more: give every callback and setup it lists a place (and list each in `callbacks`), and leave what belongs to other parts to them.

Title options must follow the author's title formulas from the voice profile. Choose the strongest as `chosen_title`.
