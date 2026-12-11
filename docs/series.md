# Series: posts that build on each other

A **series** is a set of 2 to 10 posts meant to be read together: a 101 → 102 → 201 course, the same recipe tried on a new subject each time, or a short book in chapters. The **Series** section (next to Posts, Idea Lab and Personas) keeps them together, and every part is written knowing what the others teach, which jokes it should bring back, and what it must leave alone.

Each part is an ordinary post: it has its own page, images, references, tweaks, A/B tests and exports. A post belongs to one series at most.

## Three ways in

| You have... | Do this |
| --- | --- |
| A post, and you want the next one | On the post, open the **Series** rail group and click **Start a series from this post** (or **Write the next post in this series** on the last part). The post becomes part 1, one model call plans part 2 from what part 1 covered, and you look at the plan before anything is written. |
| Two or more posts that belong together | On **Posts**, click **Group into a series**, tick the posts in reading order, name the series and pick its kind. Nothing is rewritten. |
| An idea for a whole series | **Series → New series**: describe it, pick the kind and the number of parts (default 5), and **Plan the series**. You get an editable outline first; writing starts only when you say so. |
| A repository: your course notebooks, or a package to teach | **New series → From a repo or course notebooks**: a course gets one part per notebook in the notebooks' order (plus an optional Part 0), a package course gets parts that each read their own slice of the docs and code. See [From a repo](repos.md). |

## Kinds

| Kind | What it is | Default build |
| --- | --- | --- |
| **Progression** | Each part builds on the last and gets more advanced (101, 102, 201). The education level ramps across the parts; each part assumes the earlier ones and never re-teaches them. | One after another |
| **Recurring** | The same recipe on a new subject each time (one visualization built with a different package per part). Each part stands alone, with the same sections in the same order. | Several at once |
| **Chapters** | One story or argument told in order, like a mini book. Chapters end on a hook into the next one and carry a thread throughout. | One after another |

## The outline and the series bible

Planning is one model call (task `series outline`, effort `effort_series_outline`, medium). It returns:

- **Parts**: for each, a title, a level (101, 102...) or subject, a brief, what it **covers**, what it **leaves to other parts** (naming the part), key concepts, **callbacks** (earlier jokes, examples or ideas it brings back on purpose), **setups** (what it plants for later), examples and datasets reserved for it, and an article type.
- **The bible**: the journey across the parts, shared terms (so part 4 uses the word part 1 defined), running jokes (where each is introduced and where it comes back), conventions every part follows, and, for a Recurring series, the recurring structure.

Every part in the outline is a real post that has not been written yet: edit its plan, reorder it, delete it, or write it alone. Planned parts are hidden from the Posts page until they are written. **Re-plan unwritten parts** plans again around the parts already written (it reads what they actually covered) and replaces only the planned ones. **Plan one more part** adds a part after the last.

## Writing: one after another, or several at once

**Write all N unwritten parts** writes every part that is planned or failed. Each part is a normal post generation (its own progress, its own images), so you can open any part while the series is being written. Before writing three or more, the app says how much it will cost: about one full post per part.

| | One after another (linear) | Several at once (parallel) |
| --- | --- | --- |
| Order | Each part waits for the one before | Up to 3 parts at a time (2 on a Claude subscription) |
| What the writer sees of earlier parts | The finished text: a digest of every earlier part plus most of the previous post | Their plan from the outline (they are not written yet) |
| Callbacks and repeats | Jokes, quotes and examples come back on purpose; the editor flags anything repeated by accident | The bible divides the ground up front; callbacks follow the plan |
| Speed | Slowest | Fastest |
| When something fails | It pauses at that part; **Resume** writes the rest | The other parts carry on; a usage limit or a missing connection stops parts that have not started |

**Stop after this part** finishes the parts in progress and starts nothing more. A run that stopped or paused keeps everything it wrote. A part that is busy with something else (a tweak, for example) is skipped, not failed.

## What the writer of a part is told

Whenever a part is written (Write all, **Write this part**, Regenerate, or an A/B test), the plan, draft and editor get a `<series>` block:

- where the part sits ("part 2 of 5 in *Charts from zero* (progression)") and the arc;
- the kind's rules, the bible's conventions and shared terms;
- this part's job: what it covers, what it leaves to other parts, the callbacks it must land and the setups it must plant, its reserved examples;
- for each earlier part, a short **digest** if it is written (what it taught, its key terms and examples, the jokes it told, its memorable lines, what it promised), or its plan if not;
- the previous part's text, cut by code to about 12,000 characters (headings, first and last paragraphs, shortened code; no images);
- the later parts' titles and what they cover, so this part leaves them alone (it may tease the next one);
- for a Recurring series with the template on, the section skeleton, plus part 1's real headings once it is written.

The editor (critique) checks the draft against the same block: re-teaching, quotes, examples or jokes reused without being a planned callback (a free code check also finds lines copied word for word from an earlier part), missed callbacks and setups, topics that belong to another part, and drift from the template.

**Digests.** Each written part is digested once per version of its text (one low-effort call, task `series digest`, effort `effort_series_digest`), cached on the post and redone only when the text changes. Quotes in a digest are kept only if they appear word for word in the post.

## Matching look

**Matching look** (on by default for a planned series) gives every part's images the same colour scheme (an inferno, magma or viridis ramp on one background) and, optionally, the same opening style. With no scheme chosen, the series picks one so it differs from your recent posts.

- Parts not written yet take a change at once.
- **Apply to all N parts** gives it to written parts too: their images take it at their next redraw.
- The look is copied onto each part (into its brand kit and opening style), so a post that leaves the series keeps its look.

Any single post can also pin a colour scheme and background now: **Brand kit → Colour scheme**.

## Recurring template

With **Recurring template** on, every part uses the same sections in the same order. Edit the sections on the series page ("Heading: what it does", one per line); when empty, they come from the outline, then from part 1's headings once it is written. If the series has a fixed article type, the formula (opener, body, closer) is pinned for every part too, so the existing formula checks enforce it.

## Limits and good to know

- 2 to 10 parts. A post is in one series at most; a series is written in one persona's voice.
- Taking a written post out of a series keeps it as a post of its own; deleting a planned part deletes it. Deleting a series keeps every written post.
- While the series is being planned or written, it cannot be re-planned, reordered or deleted, and a part Claude is working on cannot be edited or removed.
- If the app is closed mid-run, the series is marked interrupted on the next start; write it again to carry on.

## For developers

- Code: `backend/src/inferno_ghostwriter/series/` (`kinds.py` is the only place a kind is described; `context.py` builds the `<series>` block; `digest.py`, `outline.py`, `look.py`, `service.py`), routes in `api/series.py`, prompts `series_*.md`.
- Every part is a `Project` with `series_id`, `series_position`, `series_part` (its outline entry) and `series_digest`; `Series` holds the brief, dials, look, template and bible.
- Jobs: `series_plan`, `series_write` (starts real `generate_post` jobs and relays them as `part` events), `series_next` (in `TEXT_JOBS`).
- Frontend: `pages/series/`, `pages/project/SeriesCard.tsx`, `pages/GroupSeriesDialog.tsx`, `lib/series.ts`.
