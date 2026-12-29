# Voice pipeline

Inferno Ghostwriter succeeds only if posts sound like their author. This page explains each step and how to measure the result.

![A generated voice profile with the measured style baseline](screenshots/voice-profile.png)

## 1. Ingestion

`ingest/parsers.py` turns each sample into a sequence of blocks (headings, paragraphs, list items, code, quotes, images, captions).

Medium exports need special care (`ingest/cleanup.py`):

- UI chrome is removed: "Press enter or click to view image in full size", clap counts, *Follow*, *min read*, and similar lines.
- Title and subtitle are taken from the first lines.
- **Headings are recovered.** Exported posts have no heading styles, so short standalone lines that introduce body text are promoted to `##` headings. Questions that set up an image, and runs of short questions, are not.
- **Captions are detected**: a short line right after an image that looks like a credit (*Source:*, *Author:*, *Made with*, ...) is tagged as a caption. Caption wording is part of an author's style.

The cleaned post is stored as Markdown with `[IMAGE]` and `[CAPTION]` markers so the model sees where images sat.

## 2. Measurement

`ingest/stylometrics.py` computes deterministic numbers per post: sentence and paragraph length, share of one-sentence paragraphs, reading ease, question and exclamation rates, first-person and second-person rates, contractions, em dashes, parentheticals, words per heading, words per image, opening style, and recurring phrases. They are averaged into the persona's **baseline**.

These numbers ground the voice profile in fact and power the **style score** on every draft.

## 3. Analysis

Each sample gets a structured analysis (`voice/schemas.py: SampleAnalysis`): hook, title pattern, structure, voice traits with verbatim evidence, tone, rhythm, relationship with the reader, humor devices, storytelling, teaching and credibility moves, image and caption habits, closing, signature phrases, and the passages that sound most like the author. Analyses are cached on the sample, so regenerating a voice profile only analyzes new samples.

Influence samples are analyzed for **techniques to borrow**, never identity.

**Voice profile settings** (Personas → Settings & defaults) control this step and the next one:

| Setting | What it does | Default |
| --- | --- | --- |
| Voice profile length | Target length of `voice_profile.md`; every section scales to fit | about 2,000 words |
| Words read from each sample | The analysis reads only the first N words of each sample (changing it re-analyzes) | the whole sample |
| Skip samples shorter than | Samples under N words are left out of the analysis and the baseline | use every sample |
| Influence samples (0-10) | How much influence samples shape technique: 0 leaves them out, 5 borrows what fits, 10 leans on them. Identity always comes from your own writing | 5 |

## 4. Research (optional)

When a persona has web research turned on, Claude searches for current guidance on titles, storytelling, skimmable structure, humor, insight, credibility and teaching, and writes a cited best-practices guide. It is reused for 30 days.

## 5. Voice profile

`prompts/voice_synthesize.md` turns the baseline, analyses and research into `voice_profile.md` with fixed sections: Soul · Voice & Tone · Signature Moves · Structure Blueprint · Titles & Subtitles · Humor · Teaching Style · Credibility & Trust · Images & Captions (including a one-line **visual style** for generated images) · Lexicon (including a *never use* list of generic AI-writing tells) · Do / Don't · Voice Anchors (verbatim passages).

Every version is kept. Editing it in the app saves a new version. The synthesis also sees what Inferno Ghostwriter has learned from your edits (below), so the next version's Lexicon and Do / Don't reflect it.

### Learning from your edits

`voice/lessons.py` keeps a per-persona list of what you change in generated posts (`Persona.edit_lessons`, most frequent first, at most 40):

- **Manual edits**: when you save an edited post, the old and new text are diffed word by word. Short removals and replacements (up to eight words) become lessons, such as *cuts "Honestly,"* or *changes "leverage" to "use"*. Longer rewrites are content, not habits, and are ignored.
- **Feedback**: each *Tweak with feedback* instruction is kept verbatim.

Repeats are counted. The top 15 go into the writer's system prompt for every later post ("Edits the author keeps making"), so you stop making the same fix twice. You can review and forget them in Personas → Settings & defaults → *Learned from your edits*.

### Learning from published posts

Lessons are word-level habits. [Persona evolution](evolution.md) looks at whole posts. When you publish a post, your final text is compared with the generated baseline, and Claude proposes a few taste-level changes. When a post does well, its secret sauce goes into the persona's playbook. Approved profile changes become a new voice profile version. The playbook feeds every writer call ("What has landed with this author's readers"). Both feed the next synthesis (`$approved_changes`, `$playbook`), so regenerating the profile keeps what the persona learned.

### The Insights digest

The last step of generation sums the new profile up for the persona's Insights tab: tone, signature phrases, what to avoid, image habits and a voice mix counted from sampled sentences. It is one low-effort call, saved on the version, and a failure never fails the profile. See [insights](insights.md).

## 6. Writing a post

1. **Exemplars**: the two or three of the author's own posts most similar to the brief (TF-IDF) are included in full, within a word budget, never truncated.
2. **Interview (optional)**: with *Interview me first* on, Claude asks 3-5 questions about this post first; the answered ones go to the plan and the draft as the author's own material, kept close to verbatim. Off by default.
3. **Plan**: five title options in the author's style, subtitle, hook, sections, closing, joke, image slots (hero first, meme last), and one to three **callbacks**: key concepts and running jokes the post sets up, revisits with something new, and pays off. Running jokes are planned only at humor 3 or higher.
4. **Draft**: streamed to the UI, with `{{image:slot}}` placeholders, following the planned callbacks. Each part of the plan comes with two real paragraphs of the author's that do the same job (openings for the hook, the closest body paragraphs per section, closings for the ending), and the writer fills the blanks the way the author would: vivid, plausible anecdotes, examples and illustrative numbers in their storytelling style (never invented facts, quotes or sources). Placeholders stand alone: the writer is told not to add caption or credit lines, and `strip_image_captions` removes any it adds anyway ("Photo by ... on Unsplash", "Visualization: ..."), because each image gets its own caption and credit. The post must be ready to publish: the writer never leaves TODOs or notes to the author, and `strip_todos` removes any that slip through (outside code blocks). It also mentions specific tools only when the brief calls for them, not because the author's samples credit one. Every lead-in ("Here is the file:") is followed by what it introduces; the editor is shown any that are not, and anything still missing after editing becomes a drawn image (see [Images](images.md#examples-the-post-introduces)).
5. **Critique**: an editor scores voice, tone, structure, humor match, education match, skimmability, image placement and callbacks (each planned thread set up, revisited and paid off), with the measured style comparison, the AI tells the scan found and the texture gaps against the author's posts, and lists concrete fixes.
6. **Revise**: the draft is rewritten to address the critique (0-2 passes; default 1). A revision that comes back as typed-out tool calls (after one more try) or with less than half of the draft's words is dropped, and the draft is kept.
7. **Humanize**: the detector models (when set up), the twin test and texture flag what still reads as machine-made; Claude rewrites only those passages next to the author's paragraphs, and the result is kept only if it reads more like the author (see [AI-generation detection and humanizing](ai-detection.md)).

After writing, the **Title** card lets the author edit the title text, pin options they like, and ask for **New options**: Claude replaces every option except the selected and pinned ones (`regenerate_titles`, `prompts/titles.md`). Pinned titles also survive *Regenerate post*.

## 7. Revising a post

The **Revise** card offers three ways to change a written post:

- **Tweak with feedback** (`writer/tweak.py`, `prompts/tweak.md`). The author writes what to change. Claude returns a `PostEdits` object: a one-line summary, surgical `find`/`replace` edits copied from the post, and, only when the feedback is about a specific image, a new brief for that image. Edits are applied in order (exact match, then a whitespace-tolerant match); edits that cannot be placed are skipped and reported. Untouched text stays byte-for-byte the same, missing image placeholders are restored, the style score and reads-as-human report are refreshed, and only the named images are redrawn. The prompt tells Claude to change nothing the feedback does not ask for.
- **Edit brief & settings** shows the brief or outline the post was written from, the outline Claude planned (with *Use as my outline* to copy it into the brief for editing), the persona, the platform and every dial. *Regenerate with these settings* saves them and writes the post again (`POST /api/projects/{id}/generate` with a body). Nothing is saved until then, so *Settings used* always describes the current post.
- **Regenerate post** writes it again with the same brief and settings.

![The Brief & settings dialog](screenshots/post-settings.png)

### Edit in the preview

Click any text in the Preview and type. What opens is everything between two images; clicking elsewhere, Esc or Ctrl/Cmd+S saves it as one change, and **Discard** drops it. Bold, italic and links are in the small bar at the bottom (Ctrl/Cmd+B, I and K), and Markdown you type works too. Code blocks, tables and anything else that could not be written back exactly open as Markdown in place. *Edit Markdown* is still there for the whole post at once.

`components/EditableArticle.tsx` runs the editing and `lib/richText.ts` turns the page back into Markdown. Its rule: a block that was not touched keeps its exact Markdown, and a changed one is written the way it was written before (same bullets, emphasis marks and indents). `openText` checks this up front: a block whose Markdown it cannot reproduce to the letter is never edited as rich text. If something else changed the same passage meanwhile (an image matching its text), the editor stays open and says so instead of overwriting it.

### Undo and redo

Every change to a post is one step: an edit, a new title, a tweak, a section, a reference, an added, moved or removed image, a full regeneration. **Undo** and **Redo** (`POST /api/projects/{id}/undo`, `/redo`; Ctrl/Cmd+Z, Ctrl/Cmd+Shift+Z) walk through the last 30, and **Restore** jumps straight to an earlier version, which is a step of its own. A new change ends the redo line.

`writer/undo.py` is the only place this happens. `Project.revisions` is the undo stack and `Project.undone` the redo stack. A step holds the text; one that touched images also names a file in the post's `undo/` folder with the image rows (and, for a regeneration, the references, plan and scores). Picture files are never deleted while the post exists, so whatever comes back finds its picture. Redrawing one image is not a step of the post: it is undone on the image's card.

### Stop

Everything that works on a post can be stopped: the button beside its progress calls `POST /api/jobs/{id}/stop` (`api/jobs.STOPPABLE`), which cancels the model calls and lets the job tidy up. A stopped job ends as `failed` with `result: {"stopped": true}`. What is left behind:

| Stopped | The post afterwards |
| --- | --- |
| A regeneration, before its text is finished | As it was before, images and references included |
| A generation while its images are drawn | The new text and the images that are ready; the rest offer **Redraw** |
| A first draft | The draft if there is one, otherwise the brief, ready to start again |
| A tweak, references, an added image, a chart switch | As it was, or with the part that was already finished (one Undo away) |
| An image | The picture that was there |
| A highlighted section (rewrite, expand, add source) | As it was; the page drops the request and the server cancels the call (`api/deps.while_connected`) |
| An A/B test | The post you had; try the test again or discard it |

## Measuring voice fidelity

`backend/evals/voice_fidelity.py` answers "can a careful reader tell?":

1. Hold out some of the author's real posts.
2. Extract the brief each one might have started from.
3. Generate a post from that brief **without** showing the writer the held-out post.
4. A blind judge sees excerpts of the real and generated posts (in both orders, to cancel position bias) and picks the author's.
5. Both posts get a style score against the baseline.

Judge accuracy near **50%** means the generated posts are indistinguishable; near 100% means they are easy to spot. Results are written to `data/evals/`.

It uses the real Claude API and costs roughly $1-2 per held-out post (measured with Claude Opus 5.5; Opus 5.6 has the same prices):

```bash
cd backend
uv run python evals/voice_fidelity.py --persona "Your persona" --holdout 3 --yes
```

Check the wiring without API calls:

```bash
uv run python evals/voice_fidelity.py --demo --yes
```

The report also lists each post's scan score from the [AI-detection](ai-detection.md) check, so you can see whether generated posts read as human as the real ones.

Note: the voice profile's *Voice Anchors* may quote a held-out post. For the strictest test, regenerate the voice profile without the held-out posts first.
