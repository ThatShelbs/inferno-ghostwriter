# LOOP.md: Image Generation Excellence

A persistent record of a 10-round improvement loop on Inferno Ghostwriter's image generation.
Each round: investigate, brainstorm 10 ideas, prioritize, implement the top 3, validate, critique, document.
This file is the memory of the loop: read it first after any context reset.

## Ground rules

- Only image generation (rooms, judge, routing, prompts, image UI, image cost/speed). No unrelated changes.
- Never fabricate numbers. Every metric below comes from a command named next to it.
- Free measurement only (demo FakeLLM). Real-model evals cost money and were **not** run; say so where it matters.
- Rejected ideas stay rejected unless new evidence appears (see *Rejected / parked*).
- Each round commits on branch `claude/inferno-image-generation-abb9d0` with message `Loop round N: ...`.

## Environment

- Worktree: `.claude/worktrees/agent-improvement-loop-9fa8ff`
- Python env: `UV_PROJECT_ENVIRONMENT=C:/gw-venv-loop` (deep path), uv from WinGet packages folder.
- Measurement commands (run in `backend/`):
  - `uv run python scripts/usage_report.py` (calls and prompt kB per task for one demo post)
  - `uv run python scripts/usage_report.py --actions` (calls per image-card action)
  - `uv run python evals/image_quality.py --demo --only body --mix` (body-set wiring; demo answers are canned)
  - `uv run pytest` (full suite, ~3+ min, run in background)

## Baseline (before round 1, commit 1d53c2b)

From `scripts/usage_report.py` (demo post):

| area | calls | system kB | prompt kB |
|---|---|---|---|
| images | 20 | 327.8 | 123.8 |
| text | 19 | 91.2 | 60.8 |
| setup | 5 | 5.4 | 23.2 |

- Image calls in a row (sequential depth, approx.): **7**
- Image card actions (`--actions`): Redraw 2 calls, Ideas pick 2, Ideas new round 6, Edit 2, Finalist pick 2, Replace upload 3.
- Observation: several picture-only actions (meme idea pick, another format, finalist pick, Replace, Edit an upload) also spend a **twin test** call (AI-detection) after the text sync.
- Demo eval body mix: 16 body images, all `diagram:pipeline` (demo FakeLLM answers are canned, so the mix eval is a wiring check only, not a quality signal).

## Scoreboard

Scores are my judgement (1-10) after each round, grounded in the evidence listed in the round.

| round | quality/relevance | UX simplicity | speed | cost | reliability | notes |
|---|---|---|---|---|---|---|
| 0 (baseline) | 7 | 5 | 6 | 6 | 7 | rich but heavy; many controls |
| 1 | 7 | 5.5 | 6.5 | 7 | 7 | twin test reused on picture actions; opener starts before briefs; click to enlarge |
| 2 | 7.5 | 6 | 6.5 | 7 | 7 | recasting edits stick; quoted words lettered exactly; Next idea only on the Ideas board |

## Rejected / parked ideas

- Fewer opener candidates to cut cost (R2): rejected, fit not cost drives the 4.5 actions per opener.
- `story.condense` caching (R1): rejected, already memoized.
- Silent persona cast learning (R2): parked, `cast:` priorities exist.

## Rounds

(each round appends a section below)

### Round 1: stop paying twice for picture-only actions; start the opener sooner; a calmer More menu

**Evidence**
- `usage_report.py --actions`: Replace (upload), Edit an upload, Redraw an upload, finalist pick, another format and meme pick each ran a full **twin test** (blind AI-detection call over 4 passages) after their one-or-two-sentence text sync. The twin test judged passages the sync never touched.
- `writer/pipeline.py`: the `image briefs` call ran before `draw_images`, so the opening image and closing meme (which read no briefs, `briefs.wants_detail`) waited for it. Image sequential depth 7.
- `ImageCard.tsx`: the picture was not clickable; *View full size* was one of up to 17 items in More.

**Ideas (10)**
1. Reuse the last twin test / Claude judge when an image's text sync leaves the judged passages intact. **Chosen**
2. Start opener + closing meme while `image briefs` runs; only in-body images wait. **Chosen**
3. Click the picture to view it full size; drop the More item. **Chosen**
4. Fold *Next idea* (More) into the Ideas board only (it duplicates *Draw next idea*). Parked: needs evidence of confusion; it is the one-click path.
5. Group the four Download items into one *Download…* entry. Parked: PNG is the common case; a sub-dialog adds a click.
6. Skip the sheet judge for single-candidate body draws in lean mode. Parked: the judge also writes alt text (`reads_as`).
7. Cache `story.condense` across a post's rooms (already memoized; no gain). Rejected after reading code.
8. Lower `image_body_candidates` to 1 for slots with a value diagram template. Parked: no quality evidence (demo only).
9. Make the demo FakeLLM vary diagram templates so the `--mix` eval measures something. Parked for a later round (tooling).
10. Show "Text updated to match" with an inline undo of just the text change. Parked: Undo already restores both.

**Implemented**
- `authenticity/twin.still_holds` + `analyze(previous=)`: a twin test is reused when every judged passage is still a whole, unchanged paragraph; the no-own-posts Claude judge is reused when the post moved by at most 3% of its words (min 5) and every passage it flagged is still there (`detector._judge_still_holds`). Only `writer/image_text.save_text_change` passes `previous` (image-driven text changes: text sync, *Add image*, chart-data switch); rewrites, tweaks and humanize still re-judge.
- `writer/pipeline`: briefs + visual mix run as a task; `hero`/`meme` jobs (`BRIEFLESS`) start at once, in-body jobs `await asyncio.shield(body_ready)`; the task is always awaited before the post is marked ready.
- `ImageCard.tsx`: the picture is a button (`cursor-zoom-in`, accessible name "View full size: <alt>") that opens the lightbox; the More item is gone. Docs: `docs/images.md`, `docs/ai-detection.md`, `CLAUDE.md`.

**Validation**
- `usage_report.py --actions` after: Replace 3→2, Replace again 3→2, Edit an upload 3→2, Redraw an upload 3→2, Finalist pick 2→1, Another format 3→2 calls. Meme pick still 2 (its demo sync edits a paragraph the twin test judged, so the test re-runs; not verified line by line).
- `usage_report.py`: image sequential depth 7→6; image calls 20→20 (no calls added).
- New unit tests: `test_a_small_edit_keeps_the_last_blind_test`, `test_the_claude_judge_is_reused_only_for_a_near_identical_post`; `ImageCard.test.tsx` updated (menu no longer lists it, picture button exists).
- Full backend suite: 1844 passed, 4 skipped (`uv run pytest`, 17m49s while the demo server also ran). mypy clean after narrowing `project.id` for the closure. Frontend: `ImageCard.test.tsx` 26 passed, typecheck and oxlint clean.
- UI: demo app (`--demo --port 8791`), post 1: every picture exposes a button "View full size: <alt>"; clicking the second image opened the lightbox (screenshot checked).

**Critique**
- The judge reuse only checks flagged passages and length; a judge's overall impression could shift with a reworded sentence. Kept narrow (3%, only image-driven saves) to bound that.
- Starting the opener early raises peak concurrency slightly (hero + up to two body jobs hold semaphore slots while waiting for briefs). No call is added; the waiting body jobs would have waited anyway.
- The demo eval still cannot judge quality: quality claims this round are none; the round was cost, speed and UX.

**Scores after round 1**: quality 7, UX 5.5, speed 6.5, cost 7, reliability 7.

**Next round priorities**: quality and relevance of in-body pictures (prompt/judge logic grounded in code reading), and the More menu's overlap (*Next idea* vs the Ideas board).

### Round 2: edits that stick (cast and lettering); one place for the next idea

**Evidence (real generation history)**
A read-only copy of the author's own database (`data/inferno_ghostwriter.db` in the main checkout: 263 images, 29 posts; kept local, nothing sent anywhere) was analysed with a short script (history timestamps clustered at 20 s, so finalists saved together count as one action):

| kind | images | author actions, mean | images with ≥4 actions | ended as the author's upload after ≥3 actions |
|---|---|---|---|---|
| opening (`hero`) | 29 | 4.5 | 10 | 4 |
| closing meme | 29 | 4.0 | 12 | 1 |
| diagram | 53 | 1.9 | 4 | 0 |
| chart | 116 | 1.8 | 12 | 1 (34 of 46 chart uploads are repo figures, not rejections) |

84 distinct Edit instructions: 6 recast the characters ("Turn this into a human character", "Can we do a dog character", "make it a human" ×3, "turn the editor into a robot character"); 7 fight over exact lettering ("Do NOT alter in any way", "Fix the punctuation. It should be Bar Charts not Bar Chart's", "text a little bit smaller so they fit"). Errors: 3 of 5 failed images were Claude plan usage limits; 2 diagrams "None of the ideas for this image could be drawn".

Code reading: `casting.requested_kind` read the pin and the redraw note but **not** `ArtDirection.edits`, so the next Redraw re-rolled the cast (painted: 20% non-person; drawn: 25% dog) and undid "make it a human". It also matched any kind word anywhere ("people who like pie charts", "Remove the human").

**Ideas (10)**
1. Standing edits keep their cast on redraw, with negation and a cast cue. **Chosen**
2. Letter an edit's double-quoted words exactly in paintings. **Chosen**
3. Remove *Next idea* from More (the Ideas board's *Draw next idea* is the same action; 2 uses in ~600 labelled versions). **Chosen**
4. Update a painted meme's stored words from an edit's quotes so *Words* shows them. Parked: which slot a quote belongs to is ambiguous.
5. On a Claude usage limit, finish images on ChatGPT when signed in. Parked: needs the router's limit path read first (round 3 candidate).
6. "None of the ideas could be drawn": fall back to a designed slide instead of an error. Round 3 candidate.
7. A persona-level cast preference learned from repeated recasts. Parked: `cast:` priorities already exist; learning silently could surprise.
8. Judge text check after a painted Edit (not only fresh runs). Parked: adds a vision call per edit; revisit with evidence that edits misspell.
9. Fewer opener candidates in lean mode to cut the 4.5 actions' cost. Rejected: cost per action is not the problem, fit is.
10. Show the opener's three finalists more prominently (the author already redraws 4.5×). Parked for a UX round.

**Implemented**
- `casting.asked_in` (last non-negated kind in a sentence; `cue=True` needs "character", "into", "turn", "make it a", "do a"… in the sentence) and `requested_kind(edits=)` (pin > note > newest edit > priority). Wired into `memes/generate.cast_for`, `paint_cast`, `stored_painting` (a painted meme recast by an edit is briefed again for the new cast), `opening/room` painting, and `BodyContext.edits` for body paintings.
- `raster.quoted_words` / `lettering_rule` in `change_request`: an Edit's quoted strings are lettered exactly; a redraw from an edited painting repeats the newest quoting edit's rule; quotes after "like," / "something like" / "such as" are examples and skipped.
- `ImageCard.tsx`: *Next idea* gone from More (Ideas board keeps *Draw next idea*). Docs: `docs/images.md`, `CLAUDE.md`.

**Validation**
- On all 84 real distinct edits: 6 cast asks detected, all six genuine on review; "Remove the human completely, including the human hand…" asks nothing; quoted picture words ("People who like pie charts (50%)…", "Have a human score something…") ask nothing. Quote extraction on the real edits: 4 edits yield exact words, both example quotes ("a tagline like, "No pies here." but funnier", "something like: … "just because."") are skipped.
- New tests in `tests/unit/test_casting.py` (both behaviours, from the real edit texts). ruff, mypy clean; frontend 84 tests in `pages/project` pass, typecheck and oxlint clean.
- Not validated: whether GPT actually letters quotes better with the rule (needs paid runs).
- Full backend suite: 1846 passed, 4 skipped (18m29s).

**Critique**
- The cue/negation rules are hand-written regexes over English; they are tuned on 84 real edits and covered by tests, but a phrasing like "she should be a person, not a cartoon dog" (negated dog, person wins) works while "swap the dog" (kind to remove, no target) would wrongly ask for a dog. Accepted: a wrong ask only changes who is cast and the author's Edit text still goes to the painter.
- Removing *Next idea* from More adds one click (open Ideas, then Draw next idea) for the rare author who used it. The history says that is rare.
- The 4.5-actions problem on openers is only touched indirectly (edits now stick). Its causes (fit, thumbnail punch, words) need more evidence.

**Scores after round 2**: quality 7.5, UX 6, speed 6.5, cost 7, reliability 7.

**Next round priorities**: the two failure modes in the history: Claude usage limits failing images, and "None of the ideas for this image could be drawn".
