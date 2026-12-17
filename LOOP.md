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
| 3 | 7.5 | 6 | 6.5 | 7 | 8 | images survive a Claude limit; body room rescues failed draws; truthful limit errors |
| 4 | 7.5 | 6.5 | 6.5 | 7 | 8 | clean finalist/version labels; outcome-true version labels; opener/meme actions measured |
| 5 | 7.5 | 7 | 6.5 | 7 | 8 | Redraw options: 4 up front, the rest under More options; quieter card |
| 6 | 7.5 | 7 | 7.5 | 7 | 8 | 5 images at once; slow paintings cut after a 120 s grace |
| 7 | 8 | 7 | 7.5 | 7 | 8 | meme room learns the author's kept vs passed-over formats, says so on the card |
| 8 | 8 | 7 | 7.5 | 7 | 8 | free line-through-label chart check with one targeted repair; per-action size report |
| 9 | 8 | 7 | 7.5 | 7 | 8.5 | exact chart check (Pareto now caught), leader lines exempt, round 8 claim corrected |
| 10 | 8 | 7 | 7.5 | 7 | 8.5 | five review fixes; pre-existing e2e failure confirmed on the base commit |

## Rejected / parked ideas

- Fewer opener candidates to cut cost (R2): rejected, fit not cost drives the 4.5 actions per opener.
- `story.condense` caching (R1): rejected, already memoized.
- Silent persona cast learning (R2): parked, `cast:` priorities exist.
- Draw from the slot brief after all ideas fail (R3): rejected, mislabels the board.
- Auto-retry after a limit reset (R3): rejected, jobs are in-memory.
- Strengthen re-sent edits (R4): rejected, 0 of 45 consecutive edit pairs are re-sends.
- Hide Who makes it without other models (R5): rejected, deliberate discoverability decision.
- Raise image concurrency (R5): rejected then; **reversed in R6** with new evidence (real image-phase timings, per-backend caps already in place).
- Points-over-label chart check (R9): rejected, 1 of 27.
- Per-persona colour ramp learning (R9): rejected, pins were a series look.
- Label-on-label overlap check (R8): rejected, 0 of 27 real charts.
- Code-enforced "no dual axes" (R8): rejected, Pareto briefs need them.
- Give the image judge the author's format taste (R7): rejected, keep the judge independent.
- Straggler grace in the mixed-candidate opener (R6): rejected, it would cut every painting.
- Group runner-ups in Versions (R4): rejected, the "Shown on the post only" filter exists.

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

### Round 3: images survive a Claude usage limit and a failed design

**Evidence**
- History: 5 of 263 images ended in `error`. 3 were Claude plan usage limits (an opener, a meme, a diagram); 2 (one post, Dec 13) said "None of the ideas for this image could be drawn".
- `llm/router.py`: on `LLMLimitError` only `FALLBACK_TASKS` (writing stages, `opening ideas`, `meme ideas`) could move, and only to the opt-in `settings.secondary.fallback` list (empty by default). Hand-drawn SVG, `image briefs`, `image text sync` and `image description` are Claude-only paths under Auto, so a limit there failed the picture even with ChatGPT signed in for images.
- `images/body.py`: `_safe_draw` swallowed every `LLMError`, a usage limit included, so a limit read as "None of the ideas could be drawn"; and `run` gave up after its 2 picks although the room pitches 4 (the opener falls back up to 3 concepts, the meme to its next pitch then a caption meme: the body room lacked that parity).

**Ideas (10)**
1. Image work falls back to signed-in models on a Claude limit, no setting needed, unless routed to Claude. **Chosen**
2. Body room tries its untried ideas before failing. **Chosen**
3. Report a usage limit or lost sign-in as itself, not as a drawing failure. **Chosen**
4. Fall back to drawing from the slot's brief after all ideas fail. Rejected during implementation: the board would mark idea 0 as on show for a picture it did not make.
5. A "Try with ChatGPT" button on a limit error. Rejected: idea 1 does it without a click.
6. Retry a limit after its reset time automatically. Rejected: jobs are in-memory; hours-long waits do not belong in a job.
7. Pre-flight: warn before *Redraw all* when the plan is near its limit. Parked: no reliable remaining-quota signal from Claude Code.
8. Keep partial results when a bulk redraw hits a limit midway (already true per image: each image fails alone). No change needed.
9. Show which model made each candidate on the finalist strip. Parked for a UX round.
10. Log why a design failed (error text) on the image's `remix` for later diagnosis. Parked: small, but no reader for it yet.

**Implemented**
- `llm/router.py`: `RoutingLLM._image_fallback` (every image category incl. `svg`, plus `IMAGE_TEXT_TASKS` = image briefs, image text sync, image description), signed-in models in `LIMIT_FALLBACK` order (ChatGPT, then Gemini; images only to ChatGPT), skipped when the category is routed to `claude` in Settings or the job's *Who makes it* is Claude; a model tried first is not asked again.
- `images/body.py`: `_safe_draw(blocked=)` collects limit/sign-in errors; `_next_that_draws` tries up to `RESCUE_TRIES` (2) more untried ideas; when nothing drew and a limit was seen, that error is raised (the card shows "usage limit … resets at …").
- Docs: `docs/configuration.md` (Images keep drawing at the Claude limit), `docs/images.md`, `CLAUDE.md`.

**Self-correction during the round**: I first excluded hand-drawn SVG from the limit fallback (an existing test protects "no Claude rendering in the writing fallback"). The new test showed that under Auto, pitch/design/judge already try ChatGPT first, so the fallback would only have covered the small text tasks. SVG is the main Claude-only image path, so it is included for the limit case (same sanitizer, lint, palette snap and judge apply); pinned-to-Claude routing still never moves.

**Validation**
- `tests/unit/test_secondary.py::test_image_work_finishes_on_a_signed_in_model_when_claude_hits_its_limit` (no fallback list set; text tasks and SVG move; Claude-pinned design, Claude-pinned SVG and a job with *Who makes it* = Claude do not; signed out raises the limit).
- `tests/unit/test_image_room.py::test_a_body_image_tries_its_other_ideas_before_failing_and_names_a_usage_limit` (2 picks fail → idea 3 drawn; all limited → `LLMLimitError` "usage limit", not "none could be drawn").
- Not validated against a real limit (cannot be triggered for free); the router path is unit-tested with mocks.
- Full backend suite: 1848 passed, 4 skipped (17m53s); ruff and mypy clean.

**Critique**
- Under a limit, ChatGPT-authored SVG may look less like the house style than Claude's; the judge still scores it, and the alternative was no picture.
- Rescue tries cost up to 2 more design calls only when both candidates already failed: no cost on the happy path (`usage_report` unchanged).
- The two historical "none could be drawn" errors may have been limits (now named correctly) or real render failures (now rescued); the history cannot tell which.

**Scores after round 3**: quality 7.5, UX 6, speed 6.5, cost 7, reliability 8.

**Next round priorities**: the opener (4.5 author actions on average): what the first draft gets wrong. Then the full suite time (17-18 min per round here) as a developer-speed concern only if it blocks.

### Round 4: the opening image, measured; labels that say what the author got

**Evidence**
- History split at the day GPT painting became the default for openers (Nov 28): author actions per image fell from 6.0 to **3.5** for openers (n=12 → 17), 5.4 to **3.1** for memes, 2.3 to 1.6 for diagrams, 2.2 to 1.6 for charts. Openers are improving already; the remaining actions are mostly edits about the cast, exact words and fit (handled in round 2).
- First drafts by style (29 openers): almost all start as `editorial`. Of the 8 openers with ≥8 versions, 5 ended in another style or the author's upload (older, Claude-SVG era); recent painted editorials are mostly kept.
- Project 30's meme has a version labelled "Redraw · ChatGPT · painted by ChatGPT" whose picture is `claude-meme` (code-drawn): `version_label` described the request, not the outcome.
- Opener finalists and runner-up versions are labelled with the **judge's** label: "[Generated by GPT] Center one upright roadmap sheet…", and a painted cheat sheet's judge label carries the spell-check instruction plus its quoted words. 11 such labels in the stored finalists.
- `usage_report.py --actions` measured no opener or meme action, though they take most author actions.

**Hypothesis checked and dropped**: "authors re-send edits that did not land". The edit lists repeat across versions, but 0 of 45 consecutive edit pairs are re-sends (difflib ratio > 0.85 on normalized text). The repeats are sticky edits carried by later Redraws, working as designed.

**Ideas (10)**
1. Clean user-facing finalist/version labels, shared by all rooms (`raster.shown_label`). **Chosen**
2. Version label reports the outcome (a failed painting says it was drawn by code). **Chosen**
3. Measure opener and meme actions in `usage_report --actions`. **Chosen** (tooling: the loop needs it)
4. Strengthen a repeated edit. Rejected: the evidence above.
5. Start every opener with two styles (editorial + data art) as finalists. Already true (Auto pitches ≥2 editorial + 1 data art; `room.pick_builds`).
6. Richer painted data-art palette. Rejected for now: the glow brief already carries ramp + partner + accent; the complaints predate that; needs paid runs to judge.
7. Default opener redraw to a new style after 2 redraws of the same style. Parked: no evidence that style (rather than execution) is the issue in recent posts.
8. Group runner-ups under their run in Versions. Rejected: Versions already filters "Shown on the post only".
9. Feed-strip (300 px) preview on the card for the opener. Parked: judge already checks the feed strip.
10. Thumbnail CTR hint ("this needs to be the thumbnail people click on" edit). Parked: one occurrence.

**Implemented**
- `raster.shown_label(what, provider)`: the idea (style label + hook for openers, hook + layout for body images, format + premise for memes), clipped to 140 characters, plus "· painted by ChatGPT" when painted. Used by `OpeningRoom`, `BodyRoom.run`, `MemeMaker`; the judge keeps its own labels.
- `service.version_label(provider=)`: "drawn by code (ChatGPT could not paint it)" when painting was asked for but code drew; "painted by ChatGPT" when painted with no medium chosen.
- `scripts/usage_report.py --actions`: Redraw/Edit for the opener and meme, and a new round of opener ideas.

**Validation**
- `usage_report --actions` (new rows): Redraw (opening) 2 calls (critique + drawing), Edit (opening) 1, Redraw (meme) 2, Edit (meme) 1, New round (opening) 6 (pitch, rank, 3 builds, sheet judge). Cost per opener action is modest; fit, not cost, drives the 3.5 actions.
- `tests/unit/test_casting.py::test_labels_say_what_the_author_got`. ruff, mypy clean.
- Full backend suite: 1849 passed, 4 skipped (17m04s).

**Critique**
- Two of three changes are honesty/clarity fixes rather than picture quality. That is what the evidence supported this round: recent openers already need ~3.5 actions, and the remaining quality questions (painted data art, thumbnail punch) need paid runs to judge, which this loop does not spend.
- `shown_label` clips at 140 characters: long opener concepts lose their tail in the tooltip; the full idea is still on the Ideas board.

**Scores after round 4**: quality 7.5, UX 6.5, speed 6.5, cost 7, reliability 8.

**Next round priorities**: UX of the image card and dialogs in the running app (look at it, count controls, find overlap); speed of a post's images (sequential depth 6).

### Round 5: the card and Redraw options, simplified from usage

**Evidence**
- Demo app walk-through (post 1, 800x600 pane): *Redraw options* stacks nine groups (steer chips, own words, Experiment with…, Shape, Style reference, Freeform, Colors, Who makes it, Compare models, Critique first). Every picture carries two helper lines around its finalist strip ("The judge's top 3: pick the one you like." and "On show: reads as …"). The lightbox title repeated the credit that its footer also shows.
- History (263 images): `aspect` set on **0**, style `reference` on **0**, own `palette` on **0**, `kept_colors` on 0, `freeform` on **6**. Versions labels show steers ("Redraw: More technical; New layout"), model choices and formats in use. Remix `recent` twists: palette 54, cast 20, staging 17, medium 4 (random twists; pins are not stored separately).

**Ideas (10)**
1. Redraw options: steer, Who makes it, Critique first and Redraw up front; pins, Shape, Style reference, Freeform, Colors, Compare models under one **More options**, open by itself when any is set, its header naming what is set. **Chosen**
2. Move "On show: reads as …" into *About this image* (it is the alt text; a check, not an action). **Chosen**
3. Lightbox title = caption only (the footer carries size and credit). **Chosen** (small)
4. Hide *Who makes it* when no optional model is signed in. Rejected: a deliberate decision (CLAUDE.md: always listed, greyed with a sign-in hint) for discoverability.
5. Compact the action row so it never wraps at narrow widths. Parked: wraps only in a narrow pane; desktop width fits.
6. Drop the "Experiment with…" pins entirely. Rejected: random twists use these dimensions and the pins are the only way to fix one; no data on pin use.
7. Remove Compare models. Rejected: it is the only side-by-side model test; moved, not removed.
8. Ideas board: collapse "Who makes it" hint text. Parked: minor.
9. Raise draw concurrency from 3 to 4 for speed. Rejected: no evidence on rate limits; subscription users hit limits (round 3).
10. Show the finalist label under each thumbnail. Rejected: labels are long; they are in the tooltip and accessible name.

**Implemented**
- `RedrawDialog.tsx`: new order and the **More options** disclosure (`more` starts open when `aspect`, `freeform`, own `palette` or a reference is set; `moreSummary` lists what is set: shape, style reference, Freeform, own colors, comparing, N pinned). Experiment pins sit inside it with no nested disclosure.
- `FinalistStrip.tsx` drops the "On show" line; `ImageCard.tsx` adds "Reads as: …" to *About this image*; lightbox title is the caption.
- Tests: `RedrawDialog.test.tsx` (open More options; closed header names "shape 1:1"; opens itself for an image with Freeform and own colors), `ImageCard.test.tsx` (no "On show:" line; Reads as in About), `e2e/smoke.spec.ts` opens More options before checking Freeform. Docs: `docs/images.md`.

**Validation**
- `vitest src/pages/project`: 84 passed; typecheck, oxlint, prettier clean.
- Full frontend unit suite: 41 files, 233 tests passed.
- Playwright (`PW_CHANNEL=msedge`): 6 passed, 1 failed. The Redraw options step (now opening More options, then Freeform and Colors) passed; the failure is later, in References: the page showed "9 of 9 in the post" where the test expects "5 of 5". That count comes from the text pipeline's references step, which this loop has not touched; recorded as unrelated and likely pre-existing (not verified against the base commit, which would need a second build). Backend untouched this round (docs only), so the backend suite was not re-run.

**Critique**
- Hiding controls costs discoverability: an author who wants Shape now opens a section first. The header summary and auto-open on set values keep state visible; the history says these were unused.
- "Reads as" moved behind a disclosure: an author checking alt text now opens *About this image*. Acceptable: export also warns about missing alt.

**Scores after round 5**: quality 7.5, UX 7, speed 6.5, cost 7, reliability 8.

**Next round priorities**: speed (image sequential depth 6) and in-body relevance (briefs → pitches), checked with the demo `--mix` eval wiring and code reading.

### Round 6: a post's images, faster

**Evidence (real timings)**
From first-draft timestamps per image in posts made since Dec 6 (history, same local copy):

| post | images | image phase (first to last first draft) | notes |
|---|---|---|---|
| 30 | 15 | 1,385 s (23 min) | 4 painted illustrations finished at 142-511 s, drawn charts trickled in to 1,384 s |
| 21 | 13 | 558 s | 11 charts |
| 31 | 13 | 713 s | painted opener done at 693 s |
| 24 | 9 | 322 s | |

Painted openers took 189-693 s. `images/schedule.CONCURRENCY` = 3 held a slot through a whole painting, while each backend already caps itself (`ClaudeCodeLLM` 3 processes, `SecondaryCLI` 3 slots, the API retries 429s with 2/6/15 s backoff and the SDK's own retries, then round 3's fallback). A room waited for its slowest candidate (a painting may run to `PAINT_TIMEOUT` = 480 s).
Simple makespan model of post 30's real slot order (estimated durations: painting 240 s, drawing 120 s, opener 300 s; a model, not a measurement): concurrency 3 → 840 s, 4 → 600 s, 5 → 480 s; ordering paintings first made no difference in the model.
Relevance check: only 4 of 742 stored pitches quote an anchor that is not in the post, and 0 of 146 chosen ideas. No change needed there.

**Ideas (10)**
1. Scheduler concurrency 3 → 5 (backends keep their own caps). **Chosen**
2. Straggler grace: once one candidate is drawn, others get 120 s more, then are cancelled (process killed). **Chosen**
3. Paintings-first ordering. Rejected: no gain in the model.
4. Lower Codex art-direction effort (`PAINT_EFFORT` high → medium) for faster paintings. Parked: untestable for quality without paid runs.
5. Raise ChatGPT's own 3-slot cap. Parked: no knowledge of ChatGPT's rate limits.
6. Global cap on concurrent Claude API calls. Rejected for now: 429s are retried and fall back; a cap would also slow the text pipeline's research fan-out.
7. Show expected time per image on the card. Parked (UX polish).
8. Skip the opener's refine step when the winner already scores ≥ 8 (lean). Already true (`image_refine_below`).
9. Start the meme before the opener decides when the opener cannot be a meme. Already true (`opening_may_be_meme`).
10. Draw hands-on charts outside the semaphore (they run code, no model). Parked: they are quick (0-13 s in post 31's log) and already finish first.

**Implemented**
- `images/schedule.CONCURRENCY = 5`.
- `images/base.gather_with_grace` + `STRAGGLER_GRACE` (120 s), used for the body room's painted candidates and the meme's painted candidates. A cancelled straggler counts as not drawn.
- **Caught in self-review before commit**: I first used it in the opener too. Its candidates mix code builds (under a minute) with paintings (minutes): a code build would start the clock and cut every painting. Removed there, with a comment and a docstring warning.
- Docs: `docs/images.md`, `CLAUDE.md`.

**Validation**
- `tests/unit/test_image_schedule.py`: a 30 s straggler is cancelled 0.2 s after the first result, results keep their order; nothing drawn yet means no clock; the scheduler runs exactly 5 at once with 8 jobs.
- `usage_report.py`: calls and prompt sizes unchanged; sequential depth 6 (depth counts rounds of calls, not slots).
- Not validated with real timings (needs paid runs and real paintings); the gain is a model estimate.
- Full backend suite: 1851 passed, 4 skipped (18m17s, before the opener revert); after the revert, the image room, schedule, opening, meme and image-action tests: 200 passed. ruff, mypy clean.

**Critique**
- Concurrency 5 raises peak Claude API load by up to ~67% for posts with many images. The protection is retries and the round-3 fallback, not a hard cap; if API users report rate-limit errors, add a cap on concurrent API image calls.
- The grace cuts a slow painting that might have won. With two painted candidates, the room may judge one: still a picture, minutes sooner.
- The timings are from one author's posts (n ≈ 10 recent posts); the model estimate is not a measurement.

**Scores after round 6**: quality 7.5, UX 7, speed 7.5, cost 7, reliability 8.

**Next round priorities**: the Ideas board and Image studio (the other two big surfaces), and closing-meme quality signals in the history (memes average 3.1 actions).

### Round 7: the meme room learns which formats this author keeps

**Evidence (history, 28 memes of persona 1)**
Formats shown to the author per meme (first draft, finalists, every version) versus the format kept on show:

| format | shown in | kept |
|---|---|---|
| Three-panel comic strip | 12 | 1 |
| Gru's plan | 9 | 2 |
| Classic caption | 9 | 1 |
| Nope / Yep | 8 | 3 |
| Team chat thread | 6 | 1 |
| Expanding brain | 6 | 3 |
| Right? Right? | 6 | 3 |
| Panik / Kalm / Panik | 4 | 3 |
| Is this a…? | 4 | 2 |
| Two buttons | 2 | 2 |

Generic families (comic strips, caption, chat thread) are shown a lot and rarely kept; famous formats are kept in half or more. The room had no memory of this: `MemeContext.recent_formats` only avoids repeats, and the judge (which ranks comics well) does not know the author's taste. Earlier memes average 3.1 author actions (round 4).

**Ideas (10)**
1. Per-persona format taste from history (shown vs kept), model-free. **Chosen**
2. Tell the writers' room; nudge the ranking (−3 / +1 on a 3-30 total), never filter. **Chosen** (with 1)
3. Say it on the card (*About this image*) so the learning is never silent (round 2's concern). **Chosen**
4. Lower the comic family's house share for everyone. Rejected: one author's data; per-persona learning covers it.
5. Give the judge the taste too. Rejected: the judge should stay an independent reader; the nudge already acts on the ranking.
6. Decay old memes in the record. Parked: little history yet (28 memes); revisit when a persona has 100+.
7. Same learning for opener styles. Parked: first drafts are almost all `editorial` and recent ones are kept (round 4), so there is no contrast to learn from yet.
8. Show the record as chips in Priorities (`meme:` prefer/avoid). Parked: would duplicate the automatic nudge; maybe as a "make it explicit" button later.
9. Re-pitch automatically when every pitch is a passed-over format. Rejected: costs a call; the note steers the first round.
10. Body-image kind taste (which kinds get replaced). Parked: body images average 1.6 actions; little signal.

**Implemented**
- `images/memes/taste.py`: `read` (shown vs kept per format; an upload counts as nothing kept), `FormatTaste.nudge`, `note` (the pitch-room line), `shown_note` (the card line). Thresholds `SHOWN_MIN` 3, `PASSED_SHARE` 0.25, `LIKED_SHARE` 0.5 (and kept ≥2).
- `ImageService._meme_taste` (persona's memes in other posts, A/B variants excluded) → `MemeContext.taste`; `MemeMaker._ideate` adds the note and stores `state["taste"]`; `_scores` adds the nudge.
- `ImageRoomOut.taste` (`api/image_room`), `types.gen.ts`, card *About this image* line. Docs: `docs/images.md` (Memes), `CLAUDE.md`.

**Validation**
- On the real history the module concludes: likes Expanding brain, Right? Right?, Is this a…?, Panik / Kalm / Panik, Two buttons; passes over Three-panel comic strip, Classic caption, Gru's plan, Team chat thread, Distracted boyfriend, Pointing twins (matches the table; Distracted and Pointing twins count more appearances persona-wide than the per-meme table above because uploads and older versions are included).
- Tests: `test_memes.py::test_the_room_learns_which_formats_this_author_keeps`, `::test_the_pitch_room_hears_the_authors_taste_and_ranks_with_it` (prompt carries the note; every score moves by exactly the nudge); `ImageCard.test.tsx` (the About line). `usage_report`: meme ideas prompt 26.0 → 26.1 kB on the demo post (cause of the 0.1 kB not isolated; the note itself is about 400 characters for a persona with history). Calls unchanged.
- Not validated: whether kept-rates improve after the change (needs new posts by the author).
- Full backend suite: 1853 passed, 4 skipped (17m10s); ruff, mypy clean; frontend `ImageCard.test.tsx` 27 passed, typecheck and oxlint clean.

**Critique**
- A self-reinforcing loop is possible: a passed-over format is pitched less, so it is shown less and its record freezes. The nudge is small and the note still allows it "when clearly the funniest fit"; decay is parked until there is more history.
- "Kept" means "on show when the author stopped", which includes giving up. An upload counts as nothing kept, which is the honest reading.
- The thresholds are tuned on one author (28 memes). They are constants in one module, easy to revisit.

**Scores after round 7**: quality 8, UX 7, speed 7.5, cost 7, reliability 8.

**Next round priorities**: Image studio / bulk flows (Redraw all) and cost: the critique call on every Redraw, and the sheet judge's image count.

### Round 8: what each action costs, and charts whose lines run through their labels

**Evidence**
- `usage_report --actions` now also prints prompt kB, system kB and pictures per action (new columns). In-body Redraw: 2 calls, 8.6 kB prompt, 37.9 kB system (cached), 1 picture. Opener Redraw: 8.0 kB / 11.8 kB / 1. A new round of ideas: 6 calls, 27-34 kB prompt.
- The no-call first Redraw (`pending_fix`) works in real use: 46 images in the history store one (demo judges return no fix, so the demo cannot show it).
- Judge vs author since labels began (Dec 6): the judge's first pick is still on show for 42 of 67 images (63%), a runner-up was picked for 4 (6%), 24 (36%) were changed later.
- Charts carry most labelled Redraws (13 of 15). Authors' words: "more professional, crisp, and consistent", "no collisions", "make the labels cleaner so they are easier to read", "Remove the orange dot on the pareto line. Also the labels on the line".
- Scenegraph checks on the author's 27 freehand first-draft charts: label-on-label overlaps **0**; a line through a label **4** (15%: a network chart, a horizon chart, a quantile dot plot, a raincloud). The Pareto chart the author complained about also has its line through "25%", which the detector misses (it errs toward missing). Pies and dual axes in the history are forms the briefs asked for (sunbursts, radial bars, Pareto), not rule breaks.

**Ideas (10)**
1. Free check: a line through a chart's own label → one targeted repair of the spec. **Chosen**
2. Chart rules: a line gets one label, at its end; no label where a line passes. **Chosen** (prevention side of 1)
3. `usage_report --actions` prompt/system kB and pictures per action. **Chosen** (measurement)
4. Label-on-label overlap check. Rejected: 0 of 27 charts.
5. Enforce "no dual axes" in code. Rejected: the dual-axis charts were Pareto briefs that need them.
6. House axis/legend theme in `prepare_vega_spec`. Parked: the model already sets its own axis config; a house theme would fight it; needs a visual A/B on many charts.
7. Hide the finalist strip (6% use). Rejected: it is the free alternative to a paid Redraw; low use is not harm.
8. Skip the critique call on repeat Redraws. Rejected: the critique is what makes "every redraw improves" true; first Redraw already free when the judge left a fix.
9. Run the chart check on chart Edits too. Parked for round 9 (edits go through `edit_chart`).
10. Detect line-through-label for the Pareto layout (nested layer groups). Parked: needs scenegraph group handling beyond this round.

**Implemented**
- `images/chart_lint.py` (`crossed_labels`, `problems`), wired into `BodyRoom.design`'s `draw_chart` on the first try, with a chart `repair_note` (the spec, problems, alt, caption). A check that cannot run never stops a chart.
- `prompts/image_system.md` chart rule. `scripts/usage_report.py` size columns. Docs: `docs/images.md`, `CLAUDE.md`.

**Validation**
- `tests/unit/test_chart_lint.py`: a label on the line is found and one off it is not; no line or an unreadable spec is never flagged; a flagged first chart makes exactly one more `chart image design` call whose prompt starts "Repair this design" and quotes the label.
- On the real history: 4 of 27 flagged (same as the hand check), 0.14 s per chart.
- Not validated: whether the repair actually moves the label well (needs paid runs).
- Full backend suite: 1856 passed, 4 skipped (17m09s); ruff, mypy clean.

**Critique**
- The check misses some layouts (the Pareto's nested layer groups), so it under-reports; it never invents a crossing on the 27 real charts (all 4 hits checked by eye). **Corrected in round 9:** only 2 of the 4 had been checked by eye; the Pareto miss was a sampling gap, not layering (see round 9).
- A repair is an extra call on ~15% of freely designed charts. That is the price of fixing what authors complained about; recipe charts and code templates are untouched.
- Character-width estimate (0.56 em) is approximate; wide glyphs or emoji could be mis-boxed.

**Scores after round 8**: quality 8, UX 7, speed 7.5, cost 7, reliability 8.

**Next round priorities**: chart Edits through the same check; Image studio (bulk) flow review; then the final consolidation round.

### Round 9: a sharper chart check, and checking my own claims

**Evidence**
- Round 8's LOOP entry said all 4 flagged charts were checked by eye; only 2 had been. Checked now: the raincloud chart's violin outline runs into "half violin (the cloud)" (real); the 3-D ZIP chart's "19 in Week 7" is crossed by a faint floor line of the 3-D grid (borderline).
- The Pareto chart the author complained about was missed because its line clips the "25%" label over only ~6 px while the detector sampled each segment every ~7 px (scenegraph: segment (70,162)→(205,94.5), label box x 192-218, y 98-114). Not a layering problem, as round 8 guessed.
- Freehand chart Edits already go through `BodyRoom.design` (`service.py:1904`), so they get the check; recipe edits are code-built. No change needed.
- Points covering a label (≥2 symbols inside a label box): 1 of 27 charts. Too rare to check.
- Image studio: `Project.image_priorities` set on 0 of 29 posts, `Persona.default_image_priorities` empty for both personas. The 6 posts with a pinned ramp are one series' shared look (series 1, viridis on white), not individual taste.

**Ideas (10)**
1. Exact segment-rectangle clipping (Liang-Barsky) instead of sampling. **Chosen**
2. Exempt callout leaders (a one-segment line mark ending at its label). **Chosen** (first tried "any short segment": it also excused curves, which are many short segments, dropping real hits 5 → 1; narrowed to one-segment marks)
3. Correct the record (round 8's "checked by eye"). **Chosen**
4. Run the chart check on Edits. Not needed: already covered.
5. Points-over-label check. Rejected: 1 of 27.
6. Hide or remove the Studio's Priorities tab (unused). Parked: one author's history; the round 7 meme learning covers the commonest need automatically; a removal deserves a decision by the owner.
7. Learn the colour ramp per persona. Rejected: the only pins are a series look.
8. Faint gridlines under labels count as crossings. Accepted as is (borderline), noted.
9. A house axis theme. Still parked (round 8).
10. Check recipe charts too. Rejected: code lays them out.

**Implemented**
- `images/chart_lint.py`: `_crosses` uses Liang-Barsky clipping; `LineSegment` carries whether its mark is one segment; `_leader` exempts a one-segment mark with an end within `LEADER_REACH` (6 px) of the label and length ≤ `LEADER_MAX` (60 px). Docs updated.

**Validation**
- On the 27 real freehand charts: 5 flagged (Pareto "25%" now caught; network, horizon, raincloud as before; the ZIP chart borderline). By eye: 4 clear, 1 borderline, 0 false.
- `tests/unit/test_chart_lint.py::test_a_line_that_clips_a_label_corner_counts_but_a_callout_leader_does_not` (the real Pareto segment and label box; a one-segment leader ending at the label is not flagged, the same segment as part of a curve is).
- Full backend suite: 1857 passed, 4 skipped (18m18s); ruff, mypy clean.

**Critique**
- This round was mostly about the honesty and precision of round 8's check, not new user-facing features. That was the right call: an imprecise check that fires a paid repair on false hits costs money and trust.
- The leader exemption is a heuristic (one-segment mark, ≤60 px, end within 6 px).

**Scores after round 9**: quality 8, UX 7, speed 7.5, cost 7, reliability 8.5.

**Next round (10, final)**: consolidate. Re-measure the baseline numbers end to end, review the whole diff for regressions and leftover complexity, then the final report.

### Round 10: independent review, fixes, and the open question settled

**Evidence**
- An independent reviewer (a separate agent given the diff `1d53c2b..HEAD`, not my reasoning) reported five issues; each was reproduced or read before fixing:
  1. `casting.asked_in` did not know "don't", "never" or "avoid", and the asking verb after it ("Don't **make** it a dog") lifted the negation: reproduced, "Don't make it a dog" → `dog`, "Never turn it into a robot" → `robot`, "Avoid a dog character" → `dog`. Since edits now stick (round 2), that would have forced the unwanted cast on every redraw. **The most serious bug of the loop, introduced in round 2.**
  2. `image text sync` was in the round-3 limit fallback, so a Claude limit could send the author's own sentences to ChatGPT/Gemini, against "writing stays on Claude".
  3. The reused AI-detection judge (round 1) checked only the judge flags that survived the report's dedupe and 20-flag cap.
  4. When the image phase failed or was cancelled, the post still waited for the `image briefs` call (round 1).
  5. `gather_with_grace` (round 6) left other failed tasks' exceptions unread and let a candidate cancelled from inside cancel the room.
- The round-5 e2e failure ("5 of 5 in the post" References check): the same Playwright test was run on the base commit `1d53c2b` in a temporary worktree with its own environment. **It fails there at the same assertion** (`smoke.spec.ts:175`), so it was there before this loop and is unrelated to image work.
- Re-measured (same commands as the baseline): see the final report.

**Ideas (10)**: 1-5 are the review findings above (**all chosen**). 6. Settle the e2e question on the base commit (**done**). 7. Remove the Studio's unused Priorities tab: left for the owner (round 9). 8. A house chart axis theme: still parked. 9. Decay in the meme taste record: parked until a persona has more memes. 10. Lower `PAINT_EFFORT` for faster paintings: parked, needs paid quality runs.

**Implemented**
- `casting`: `_NEGATION` adds never, avoid, don't/do not/doesn't/shouldn't, stop; a negation is lifted only by an asking verb in a **new clause** (`_CLAUSE`: comma, semicolon, but, instead, just). Tests: the three reviewer phrasings ask for nothing; "No robots, make it a human" and "Make it a human instead of a robot" still ask for a person.
- `router.IMAGE_TEXT_TASKS` = image briefs, image description only; the text sync stays with Claude (test asserts it raises the limit). Docs updated.
- `detector.report` stores `judge_flagged` (the judge's whole list); `_judge_still_holds` requires every one still in the post and never reuses a report without the field (tests: a hidden-and-rewritten judge flag, and an old report, both mean judging again).
- `pipeline`: cancel `body_ready` when `draw_images` raises or is cancelled, then await it.
- `gather_with_grace`: reads every finished task's exception; a candidate cancelled from inside is None (test).

**Validation**: full backend suite 1858 passed, 4 skipped (16m37s); ruff, mypy clean; frontend 41 files, 234 tests passed, typecheck and oxlint clean. Playwright on the base commit: the References check fails there too (pre-existing).

---

## Final report

### What changed, round by round

| round | change | kind |
|---|---|---|
| 1 | Reuse the last AI-detection blind test (and the no-own-posts judge) when an image's text sync leaves the judged passages intact | cost, speed |
| 1 | Opening image and closing meme start drawing while `image briefs` runs | speed |
| 1 | Clicking a picture opens it full size; *View full size* left the More menu | UX, removal |
| 2 | An edit that recasts ("make it a human") keeps its cast on later redraws (with negation and a cast cue; fixed further in round 10) | quality |
| 2 | Words in double quotes in an Edit of a painting are lettered exactly (examples skipped) | quality |
| 2 | *Next idea* left the More menu (the Ideas board has it) | UX, removal |
| 3 | At a Claude usage limit, image work finishes on a signed-in ChatGPT/Gemini (never what you routed to Claude; never your prose, round 10) | reliability |
| 3 | A body image whose candidates fail tries its other ideas before erroring; a limit is reported as a limit | reliability |
| 4 | Finalist/version labels say what you got ("· painted by ChatGPT"; "drawn by code (ChatGPT could not paint it)"), never the judge's internal tags | UX, honesty |
| 4 | `usage_report --actions` measures opener and meme actions | measurement |
| 5 | Redraw options: steer, Who makes it, Critique first up front; Experiment pins, Shape, Style reference, Freeform, Colors, Compare under one **More options** that opens itself when something is set | UX, simplification |
| 5 | "Reads as" moved into *About this image*; lightbox title is just the caption | UX, simplification |
| 6 | Five images drawn at once (was three) | speed |
| 6 | A room of painted candidates waits only 120 s for stragglers once one is drawn | speed |
| 7 | The meme room learns which formats each author keeps or passes over (pitch note, ±ranking nudge, said on the card) | quality, relevance |
| 8 | Free check for a chart line running through its own labels, with one targeted repair; chart rule "label a line once, at its end" | quality |
| 8 | `usage_report --actions` prints prompt kB, system kB and pictures per action | measurement |
| 9 | Exact segment clipping (catches the author's Pareto chart), callout leaders exempt | quality, precision |
| 10 | Five review fixes (cast negation, prose stays on Claude, judge reuse, briefs cancel, grace edge cases) | reliability |

Backend tests grew from 1,844 to 1,858 passing (4 skipped, unchanged), frontend from 233 to 234, with a new or updated test for every behaviour above. Final state: backend 1858 passed, ruff and mypy clean; frontend 234 passed, typecheck and oxlint clean.

### Measured before and after (free demo measurements unless noted)

| measure | before (1d53c2b) | after | source |
|---|---|---|---|
| Image calls in a row for one post (sequential depth) | 7 | 6 | `usage_report.py` |
| Image calls per demo post | 20 | 20 | `usage_report.py` (no calls added) |
| Replace (upload) | 3 calls | 2 | `--actions` |
| Edit an upload / Redraw an upload / Replace again | 3 / 3 / 3 | 2 / 2 / 2 | `--actions` |
| Finalist pick | 2 calls | 1 | `--actions` |
| Another format | 3 calls | 2 | `--actions` |
| Images drawn at once | 3 | 5 | code; modelled image phase for a real 15-image post: 840 s → 480 s (a model, not a measurement) |
| Freehand charts with a line through a label (author's 27) | 5 found, never checked | caught and repaired once | `chart_lint` on the history |
| More menu items (most) | up to 17 | up to 15 | `ImageCard.tsx` |
| Redraw options control groups shown by default | 9 (one of them a closed disclosure) | 3 (steer, Who makes it, Critique first) + one closed *More options* | `RedrawDialog.tsx` |

Evidence used throughout came from a read-only local copy of the author's own database (263 images, 29 posts; nothing sent anywhere): openers needed 6.0 author actions before GPT painting and 3.5 after; memes 5.4 → 3.1; Shape, style reference and own colours were never used; a three-panel comic meme was shown in 12 memes and kept in 1.

### Removed or simplified
- *View full size* and *Next idea* out of the More menu (the picture and the Ideas board do them).
- Redraw options: six rarely used controls folded into one section; "On show: reads as" and the duplicated lightbox credit moved or removed.
- Judge-facing labels no longer leak into the author's version list.
- No settings added; the limit fallback needs none.

### Remaining weaknesses and technical debt
- **No paid validation.** Picture quality changes (lettering rule, chart repairs, meme taste, straggler cut) are unit-tested and checked on real history, but their effect on real pictures needs a paid `evals/image_quality.py --yes` run.
- The cast and quote parsers are English regexes tuned on 84 real edits; unusual phrasings will slip.
- Concurrency 5 raises peak Claude API load; protection is retries and the fallback, not a hard cap.
- The meme taste record can freeze (passed-over formats are shown less); no decay yet.
- The chart check estimates text width (0.56 em) and misses marks it cannot place; it errs toward missing.
- The e2e References check fails on the base commit too: a pre-existing text-pipeline issue outside this loop.
- Image studio's Priorities were never used in this history; whether to keep the tab is the owner's call.
- The demo FakeLLM cannot measure picture quality or variety (`--mix` draws the same template every time).

### Greatest user impact
1. Recasting edits that stick (and, after the round-10 fix, "don't" edits that do not backfire): the most common repeated edit in the history.
2. The meme room learning each author's kept formats: memes were the second most iterated image.
3. Images that survive a Claude usage limit: 3 of the 5 failed images in the history.
4. Five images at once plus the straggler grace: posts with many images took 9-23 minutes for their pictures.
5. A calmer Redraw options and card.

### Recommended next steps
1. Run `uv run python evals/image_quality.py --yes` (paid) before and after this branch on a few posts to measure the quality changes for real.
2. Watch the author's next posts: kept-first-draft rates for memes and charts (the history scripts in this loop can be rerun).
3. Decide on Image studio's Priorities (keep, fold, or remove).
4. Fix the pre-existing References e2e failure ("9 of 9" vs "5 of 5").
5. Consider a per-connection cap on concurrent Claude API image calls if API users report rate limits.
