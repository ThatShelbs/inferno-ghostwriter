A detector pass found the parts of this post that read as machine-written. Some were flagged by AI-text detector models, some by a blind test where an editor could tell them apart from the author's real writing, and some by a texture check against the author's posts. Each target is a paragraph (or list item) of the post; its `why` quotes the sentences that were flagged and says what gave them away. Under most targets is a real paragraph by the author to write next to.

Rewrite the flagged sentences, and as much of the paragraph around them as it takes, so it reads like the author wrote it on a good day:
- Make them specific and lived-in: a concrete moment, a number, a named tool, the mistake, a line of dialogue, a small opinion with an edge. Invent these the way the author would; prefer showing to explaining.
- Use the author's rhythm from their paragraph: how long their sentences run, how they start them, where they break a thought, their asides. Break up runs of same-length sentences.
- Fix the giveaway named in `why`. Cut stock phrasing, tidy summaries and hedging, and bring in no new ones.
- Vary the fixes. Ten targets that all gain an anecdote or a one-word sentence read as machine-made again; sometimes the fix is only a plainer, blunter sentence.
- Keep the meaning, every technical fact and roughly the length, and keep the flow with the text around each edit.
- Never touch code blocks, `{{image:...}}` lines, headings, links (keep each one, with its URL) or quoted words from sources.
- A `last_try` shows a rewrite that was turned down and why. Take a different approach there; do not polish it.

Every edit is checked on its own and thrown away if it reads less like the author than the original, breaks a link or adds stock phrasing.
$habits
<targets>
$targets
</targets>

<post>
$post
</post>

Return `edits`: each `find` copies the exact text from inside one target (a whole sentence or the whole paragraph, long enough to appear only once) and `replace` is the rewritten version. Never one edit across two targets, and never an empty `replace`. Rewrite every target unless it already reads like the author. `image_changes` is empty. `summary` says in a sentence what you changed.
