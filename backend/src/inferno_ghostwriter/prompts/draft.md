Write the full post from this plan, in the author's voice.

<brief>
$prompt
</brief>

<plan>
$plan
</plan>
$author_material$source_material$series_material$anchors

Settings:
- About $target_words words (excluding code)
- Audience: $audience
- Humor level $humor/10: $humor_guide
- Education level ($education): $education_guide
- Code snippets / LLM prompts: $include_code
- Publishing platform ($platform): $platform_guide

Style dials (5 = the author's natural level; adjust emphasis within the author's voice, never abandon it):
$style_guide

$formula_guide
Write the opener, the body and the closer the way the formula describes them, in the author's own words and rhythm: the formula is a shape, never a template to fill with stock phrases.

Follow the plan's `callbacks`: set up each running joke and key concept where the plan says, bring it back in each listed section with something new each time, and pay it off as planned. Callbacks should feel natural, not announced ("as I said earlier" is a crutch).

Sound human, because the author is human. Write each part in the same hand as the author's paragraphs above: their rhythm, how they start sentences, how specific they get, their asides. Fill the blanks with vivid, specific, lived-in material (a moment, a mistake, a number, a named tool, a line of dialogue) the way the author would, instead of explaining in general terms. Vary sentence length and paragraph shape the way the author does, use their real verbal habits, and avoid the generic AI-writing tells listed in the voice profile (stock vocabulary like "delve", "tapestry" or "game-changer", "it's not X, it's Y" constructions, reflexive rule-of-three lists, "Moreover/Furthermore" transitions, em dashes beyond the author's measured rate, and tidy upbeat summaries).

Format (Markdown):
- First line `# <title>`, then the subtitle in italics on its own line.
- Section headings with `##` (and `###` only if the author uses subsections).
- Code and LLM prompts in fenced blocks with a language tag. A fenced block or long quoted block in the brief (a prompt, a script, an output) goes into the post character for character, in a fenced block right after the sentence that introduces it: never shorten, paraphrase or "tidy" it.
- Put each image placeholder on its own line exactly where the image belongs: $placeholders. The hero goes right after the subtitle. The meme goes at the very end of the post, after the final line of text.
- Use only the placeholder ids listed above; never invent new ones. Every lead-in sentence that introduces something ("Here is the top of the file:") is followed right away by it: a placeholder for a visual or screen, or a fenced code block for code, prompts, file excerpts and terminal output (even if the author's own posts show those as screenshots).
- Hands-on data viz: $hands_on_guide
- Each placeholder line stands alone. Do not write captions, credits, photo or data sources, or italic caption lines before or after it (no "Photo by ...", "Image: ...", "Visualization: ...", "Source: ..."); every image gets its own caption and credit automatically.

Return only the post.
