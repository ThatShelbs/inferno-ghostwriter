# References

Every post includes real references that back it up and give the reader something to explore next. By default there are about one per 150 words (at least 8, at most 30), chosen from seven kinds. (References are what the app *finds* on the web. Material you *give* it, such as a repo, a folder or a tweet to write about, is a [source](sources.md).)

| Kind | What it is | Where it goes |
| --- | --- | --- |
| **Source** | Evidence for a claim or key concept: a paper, official docs, a well-known report, book or benchmark | A link worked into the sentence it supports |
| **Quote** | A famous quote, preferably from someone known in statistics, causal inference, AI/ML research or tech, credited to who said it | A blockquote after the paragraph it sharpens, or inline |
| **Social post** | A widely shared post on X, Bluesky, Threads, LinkedIn or Mastodon from an AI/ML voice | A blockquote with the author, handle and a link to the post |
| **Resource** | A tutorial, Python package or YouTube video | Inline if the post mentions it, otherwise the short *Go deeper* list before the closing meme |
| **Related article** | A closely related article or post | Same as a resource |
| **Book** | A book the post quotes, or *the* book on its subject (never a loosely related one); at most two | Inline if the post mentions it, otherwise the list. Linked to the publisher's page, Amazon only as a fallback, and always labelled *(affiliate link)* or *(non-affiliate link)* |
| **Your post** | One of your own earlier posts | Inline where this post touches its subject, otherwise the list |

The default count is `max(8, min(30, round(words / 150)))`: ten for a 1,500-word post, twenty for 3,000 words, thirty from 4,500. Change it (up to 30), or pick which kinds may be used, per post (New post → Customize, or **Edit brief & settings**) or per persona (Personas → Settings & defaults). Set it to 0 for no references. Every reference is its own web search, so more references take longer and cost more; `INFERNO_GHOSTWRITER_REFERENCE_PARALLEL` sets how many are researched at once.

## How they are added

References are a later pass, like the images, so they never get in the way of the voice edit. After the draft is critiqued and revised, `writer/references.py`:

1. **Plans** where references would strengthen the finished post (`prompts/reference_plan.md`, structured output `ReferencePlan`). Each slot has a kind, a placement, an *anchor* sentence copied from the post, and a search query. Code keeps only slots that can really be placed: allowed kinds, a varied mix (two books at most), at most two references per paragraph on sentences that never overlap (one blockquote at most), never in the title, a heading, a code block or an image placeholder, and at most six items in the closing list. Code also decides how the post ends (see below) and adds list slots itself when the planner came up short.
2. **Researches** each slot with web search (`llm.research`, `prompts/reference_research.md`), three at a time, up to `reference_max_searches` searches each. URLs already tried are excluded. With `check_reference_links` on, every URL is fetched once: a 404, 410 or a host that does not resolve counts as dead, and the slot searches again once without it. Sites that block bots (403, 429, timeouts) are kept.
3. **Weaves** them in with structured calls (`prompts/reference_weave.md`, `ReferenceEdits`) of at most ten slots each, run in parallel over the same text, that return a small find/replace edit per slot, written in the author's voice with the same cached system prompt as the rest of the post.
4. **Checks** every edit in code before applying it (`check_edit`):
   - every new link must be one of that slot's search citations;
   - a quote (or the words of a social post) must appear in the research, ignoring case, curly quotes and spacing, and the post must quote the same words;
   - the edit must not rewrite much more than its anchor.

   - a page the post already links is not linked again.

   An edit that fails stays out of the post, and that one reference shows an error with **Redraw**. Nothing is invented (every link comes from the search, or is one you pasted), and a failed reference never fails the post.

Then the AI-detection report and the images run on the final text.

## How a post ends

Left to itself, the planner used to end a post with a *Go deeper* heading and one link. Code now decides the ending before planning (`writer/closing.py`, no model call), seeded on the title and text, so a regenerated post can roll differently:

- About nine posts in ten end with a list of **three to five** things to explore next, placed before the closing meme. Each post is dealt a mix to cover ("one thing to read, one to watch, one to try", "a classic everyone cites, a recent piece and something practical", and others), and the weave writes a heading in the author's voice. The rest keep every reference in the text.
- If the planner plans fewer list items than wanted, code adds search-only items (an in-depth article, a hands-on tutorial, a talk, a case study, a tool). A list that would end up with one or two links is left out instead; list items that fail get one more search and weave.

## Your own posts

On the persona page, **Your blog or profile pages** lists where your posts live (a Medium profile, a Substack, your blog; up to ten). Writing samples you imported by URL count too, and are used as they are with no search. About 85% of posts (`OWN_CHANCE` in `writer/closing.py`) link one of your earlier posts, and posts with 16 or more references sometimes link two: worked into a sentence that already touches the subject, or at the top of the closing list. The search is kept to your sites, and code keeps only results under one of them (`writer/own_posts.py`, `on_own_site`), so a *Your post* link can never point anywhere else. Without any addresses the kind is simply not used.

## Books and affiliate links

A **Book** is planned only when the post (or a planned quote) quotes it, or it is the book on the post's main subject, and at most two per post. Research looks for the publisher's own page first and the Amazon page only when the publisher has none; a quote taken from a book links the book the same way.

Every link to a book's page (a book reference, a quote's book, or any Amazon product page) says whether it is an affiliate link, decided by code from the final address (`writer/books.py`):

- Links the search finds never keep anyone else's affiliate or tracking codes; an Amazon link is reduced to its `/dp/<ASIN>` page.
- With an **Amazon Associates tag** on the persona page, Amazon links get your tag and read *(affiliate link)*. Publisher pages never get a tag and read *(non-affiliate link)*, as do all book links when no tag is set.
- A link you paste yourself is kept exactly as pasted; it reads *(affiliate link)* when it carries an affiliate code.

**Virality cannot be verified.** The prompt asks for widely shared posts by recognized voices, and the checks prove the post exists and the words are real, but a search cannot prove how far a post spread.

## The post stays plain Markdown

References are ordinary links, blockquotes and a list, so exports, word counts and the section toolbar need nothing special. Each one is a `ProjectReference` row (`db/models.py`) that remembers:

- `original`: the text it replaced;
- `inserted`: the exact text it put in the post;
- `tried_urls`: links already tried;
- `history`: every version, oldest first.

The API reports `in_post: false` when the author has edited a reference's text away; the card shows "Edited out".

## Redraw, versions, remove

In the editor, every reference link has a small chip; click it for **Redraw**, **Switch to…** another kind, and **Remove**. The **References** card in the sidebar lists them all with the same actions plus **Versions**, **Show in post**, and **Find references / Add another**.

| Action | Route | Notes |
| --- | --- | --- |
| Redraw (optionally as another kind, or by person) | `POST /api/references/{id}/redraw` `{kind?, speaker?, other_speaker?}` | Job `redraw_reference`. Searches again without the tried URLs, writes the new reference into the same spot, adds a version and an undo entry. |
| Swap a version back | `POST /api/references/{id}/revert` `{index}` | |
| Remove | `DELETE /api/references/{id}` | The sentence goes back to how it read; an empty *Go deeper* list loses its heading. |
| Add a link you paste | `POST /api/projects/{id}/references/url` `{url, kind?, note?}` | Job `add_reference_url`. See below. |
| Add references to an existing post | `POST /api/projects/{id}/references` `{count?, kinds?}` | Job `enrich_post`; for older posts or posts written with references off. |

Both jobs are text jobs (`TEXT_JOBS`), so they never run alongside a tweak or another rewrite. *Undo last change* reverses any of them. A full regeneration replaces all references; undoing it brings them back.

*Add source* and *Add quote* from the section toolbar use the same checks, and what they add appears in the References card with **Redraw** too.

## Who gets quoted

Left to itself, a model reaches for the same two or three famous lines in every post. So code (no model call) deals each post a **bench of voices** for its quotes and social posts (`writer/voices.py`):

- **The catalog** is `writer/voices.json`: about 200 people across the app's topics (researchers, practitioners, executives, authors and educators: AI lab leaders and tech CEOs, ML and causal-inference researchers, Python and data tooling builders, data visualization authors, analytics and data leaders, agentic coding practitioners), each tagged with topics, a role and where they post publicly. It is the only place a quotable person is named in code. People the model over-uses are marked `overused` and come up rarely.
- **The bench** (10 people per kind) is a seeded, weighted pick: the post's topic counts most, a second topic read from the text counts half, and no role takes more than a third of the seats. Social posts only draw on people who post publicly.
- **Rotation**: people quoted in the persona's last 3 posts are rested; posts 4 to 10 make them less likely. A post never quotes the same person twice (a second one fails with a Redraw button).
- **Your lists**: on the persona page, *Voices you like to quote* are always on the bench, and *Never quote* are never used (`Persona.favorite_voices`, `blocked_voices`, up to 40 each, any name, not only catalog ones).
- **Per post**: *Who to quote* in the post's settings (`reference_note` dial) takes a direction or names ("practitioners, not academics", "Hadley Wickham if possible").

The planner names a person per slot (`ReferenceSlot.speaker`); research looks for that person first, then the bench, never the avoid list. A name is only a lead: the words must still be found by the search (`check_edit`), and a reference whose speaker is on the avoid list is left out.

On a quote or social post, **Someone else** redraws it by anyone but the people it has quoted so far, and **Quote…** picks a person (the post's bench is suggested; any name can be typed). A named person's words only: when none can be verified, the job fails and the reference stays as it was. Routes: `POST /api/references/{id}/redraw` `{speaker?, other_speaker?}`, `GET /api/projects/{id}/reference-voices` (the post's bench first, then the catalog) and `GET /api/reference-voices?topic=&q=`.

To add a voice, add a line to `voices.json` (topic codes are listed in its `_about`); `tests/unit/test_voices.py` checks every entry.

## Adding your own link

Paste a URL under **Add your own link** in the References card (optionally say what kind of link it is and where it should go). The app reads that page itself (`writer/pages.py`: public http(s) pages only, private and local addresses are refused, text capped), asks Claude for the best spot (`UrlPlacement`: a sentence the post already makes, or the *Go deeper* list), and runs the usual weave and `check_edit`, with the pasted address as the only allowed link. A page that cannot be read, a link already in the post, or a spot that cannot be found fails the job with a plain message and leaves the post alone. The row is marked `user_supplied`: **Redraw** re-reads the same page and rewrites the sentence instead of searching for another link. Tests and demo mode use `NoPageReader` (canned page, no network).

## Settings

| Setting | Default | Where |
| --- | --- | --- |
| References per post | automatic (about 1 per 150 words, 8-30) | Per post or persona, up to 30; `reference_count` dial, `Persona.default_reference_count` (null = automatic, 0 = none) |
| Kinds allowed | all seven | Per post; `reference_kinds` dial |
| Your blog or profile pages | none | Persona; `Persona.own_sites` |
| Amazon Associates tag | none | Persona; `Persona.amazon_affiliate_tag` |
| Who to quote | the rotation | Per post `reference_note`; persona *Voices you like to quote* / *Never quote* |
| `INFERNO_GHOSTWRITER_EFFORT_REFERENCES` | `medium` | Effort for planning, research and weaving |
| `INFERNO_GHOSTWRITER_REFERENCE_MAX_SEARCHES` | `3` | Web searches per reference |
| `INFERNO_GHOSTWRITER_REFERENCE_PARALLEL` | `4` | References researched at the same time |
| `INFERNO_GHOSTWRITER_CHECK_REFERENCE_LINKS` | `true` | Fetch each URL once and drop dead ones |

Tests and demo mode never go online: they use `NoLinkChecker`, and `demo.FakeLLM` returns example.com links and canned quotes from invented demo voices (never words put in a real person's mouth).
