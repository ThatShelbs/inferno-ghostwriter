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

Image slot rules (every image is drawn by Claude as SVG or a Vega-Lite chart, or, for "hands_on_viz", made by running the post's own Python example, so plan images that vector art can do brilliantly):
- The first slot is the hero (`slot_id` "hero", kind "hero", `section_index` -1): it is also the thumbnail.
- The last slot is the closing meme (`slot_id` "meme", kind "meme", placed in the last section): a funny, relevant joke that lands the ending. The best ones pay off a running joke or key concept from this post; say which in `joke`, and the kind of meme that fits (a famous format, a chart joke, a short comic, a fake chat or terminal, a Nutrition Facts label, an alignment chart).
- Every other slot must add real value for the reader. Choose the kind that serves the text best:
  - "diagram" for workflows, architectures, pipelines, comparisons, decision trees and concept maps;
  - "chart" for anything quantitative (a data visualization with realistic or real numbers);
  - "illustration" for a conceptual editorial image or visual metaphor that sets up a section;
  - "icon" for a set of 2-4 concept icons that anchors a list of steps, principles or options;
  - "hands_on_viz" for a chart that a Python example in the post draws (see the hands-on data viz rule below);
  - "screenshot" when the post shows what a screen looks like (an app page, a settings or console page, a chat, an editor or terminal): it is drawn as a faithful mock of that screen, and the author can swap in a real capture.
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
