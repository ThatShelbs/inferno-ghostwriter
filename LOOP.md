# LOOP.md: Image Generation Excellence, loop 2

A persistent record of the second 10-round improvement loop on Inferno Ghostwriter's image generation.
This file is the memory of the loop: **read it first after any context reset**, then continue with the next unfinished round.

## Mission (loop 2)

Make Inferno exceptionally good at generating **the right image, at the right moment, on the first attempt**.
Upstream reasoning, visual selection and prompt quality beat drawing many mediocre candidates and picking a winner.

Dimensions, balanced (never maximize one alone): image quality, relevance and first-attempt success; contextual awareness and visual storytelling; provider selection and generation intelligence; writing room collaboration and evaluation quality; UX and workflow simplicity; speed and parallelism; flexibility and maintainability; cost.

Focus areas new to loop 2 (loop 1 did not address them):
- **First-attempt success** as the headline metric: how often the author keeps the first picture (history: kept-first-draft rate per kind).
- **Multi-provider intelligence:** Claude/Claude Code for programmatic pictures (SVG, slides, code charts, real Python data viz); ChatGPT/Codex for direct image generation plus programmatic/analytical work; **Gemini/Antigravity for direct image generation** too (today Gemini only pitches/designs). All three may take part in ideation, jokes, visual planning, prompt refinement and judging; choose method and provider per article, not by default.
- **Writing room:** does it make better concepts, or only more? 
- **Judging bias:** position, verbosity, self-preference, inconsistent scores, confusing a well-described idea with a good picture. Candidate tools: anchored rubrics, blind and randomized order, independent judgments, pairwise comparison, a standard candidate format, human feedback (the author's keeps/passes). Reward originality, relevance, clarity, humor and execution potential, not word count. **Validate that a judging change improves the pictures**, not just the scores.

## Each round

1. Investigate (code, data, history, workflows, earlier findings; evidence first).
2. Brainstorm 10 distinct, actionable ideas (intelligence, quality, simplification, efficiency, experience).
3. Prioritize: score each on impact, evidence, effort, feasibility, complexity, regression risk (1-5 each; risk and effort inverted).
4. Implement the **three** best complementary ones; do not force changes.
5. Validate: tests, UI behaviour, representative articles vs baseline, first-attempt success.
6. Critique: challenge assumptions, fix regressions, reverse weak decisions.
7. Document here: findings, scores, changes, validation, limitations, next-round priorities. Commit `Loop2 round N: ...`.

## Ground rules

- Image generation only (rooms, judge, routing, prompts, image UI, image cost/speed). No unrelated changes.
- **Never fabricate** metrics, test results or evidence. Every number names the command or script that produced it. Say plainly what was not validated.
- Free measurement by default (demo FakeLLM, the author's local history read-only). Paid evals (`evals/image_quality.py --yes`) cost money: not run without the owner's OK; say so where it matters.
- Rejected ideas stay rejected unless new evidence appears (see *Rejected / parked*, both loops).
- Product principles: three distinct buttons beat ten overlapping ones; every control justifies itself; smart defaults; removing complexity counts as much as adding; more attempts, agents or features are not automatically better.
- Exactly 10 rounds, then stop with the final report at the end of this file.
- Keep CLAUDE.md and `docs/images.md` in step with behaviour changes.

## Environment

- Worktree: `.claude/worktrees/inferno-image-generation-f078b7`, branch `claude/inferno-image-generation-f078b7` (base `2c229af`, PR #72 merged = loop 1).
- Python env: set `UV_PROJECT_ENVIRONMENT` to a short path (e.g. `C:/gw-venv-loop2`); uv lives under `%LOCALAPPDATA%\Microsoft\WinGet\Packages\astral-sh.uv_*`.
- Author history (read-only, never sent anywhere, never committed): `data/inferno_ghostwriter.db` in the main checkout (`../../../data/` from this worktree). Copy it to the scratchpad before reading.
- Measurement commands (in `backend/`):
  - `uv run python scripts/usage_report.py` (calls and prompt kB per task, one demo post)
  - `uv run python scripts/usage_report.py --actions` (calls per image-card action)
  - `uv run python evals/image_quality.py --demo` (wiring only: demo answers are canned)
  - galleries in `scripts/*_gallery.py` (free pictures to look at)
  - `uv run pytest` (full suite, slow: run in the background, never next to vitest)

## Baseline (loop 2, commit 2c229af)

Free demo measurement (`scripts/usage_report.py`): images 20 calls (328.4 system kB, 124.1 prompt kB), text 19, setup 5; image calls in a row: 6. Per action (`--actions`): Redraw 2, Ideas pick 2, new round 6, Edit 2, finalist pick 1, Replace 2.

**First-attempt success** from the author's history (read-only copy of `data/inferno_ghostwriter.db`, 289 ready images in 32 posts; scripts kept in the session scratchpad: `first.py`, `openers.py`, `judge.py`, `scores.py`). "Kept first" = the picture on show is still the first draft.

| kind | all posts: images / kept first | last 12 posts: images / kept first |
|---|---|---|
| chart (incl. real-data, repo figures) | 145 / 66% | 76 / 80% |
| diagram | 54 / 76% | 16 / 88% |
| closing meme | 31 / 29% | 12 / 50% |
| opening image | 30 / 30% | 11 / **36%** |
| screenshot, illustration, icon | 22 / 95% | 5 / 100% |

By first maker, last 12 posts: real-data charts 62% kept (26), Vega-Lite 77% (13), code diagrams 85% (13); openers: GPT painting 50% (6), Claude SVG 25% (4); memes: GPT painting 56% (9), code-drawn 33% (3).

**Judge agreement with the author:** in openers whose finalists mix makers, the judge's #1 was Claude SVG 6 of 13 times and GPT 6 of 13; Claude SVG finalists averaged 7.0 vs GPT paintings 5.35 (mean finalist score by maker). Every opener runner-up the author swapped in over the judge's winner was a GPT painting (4 of 4); in memes 3 of 16 rooms with finalists ended on a runner-up. **Headline gap: the opener (36%) and the meme (50%) are where first attempts fail.**

## Scoreboard

Scores 1-10, my judgement after each round, grounded in that round's evidence.

| round | first-attempt | quality/relevance | provider intelligence | judging | UX simplicity | speed | cost | reliability | notes |
|---|---|---|---|---|---|---|---|---|---|
| 0 (baseline) | 5 | 7 | 6 | 5 | 7 | 7.5 | 7 | 8.5 | openers 36%, memes 50% kept first; judge reads maker labels |
| 1 | 5.5 | 7 | 6 | 6.5 | 7 | 7.5 | 7 | 8.5 | blind, shuffled judge; blind refine check (no paid validation yet) |
| 2 | 6 | 7 | 6 | 7 | 7 | 7.5 | 7 | 8.5 | opener learns kept styles; anchored score levels; `image_history.py` measures first attempts |
| 3 | 6.5 | 7 | 6 | 7.5 | 7 | 7.5 | 7 | 8.5 | vetoed body ideas never drawn while others remain; body board shows verdicts; bulk runs measured apart |
| 4 | 6.5 | 7 | 6 | 7.5 | 7 | 7.5 | 7.5 | 8.5 | meme menu cached (fresh prompt -17% per post); memes no longer varied away from kept formats; dead code out |
| 5 | 6.5 | 7 | 6 | 7.5 | 7.5 | 7.5 | 7.5 | 8.5 | Edit points word changes to Words (exact, no model for code-drawn); Words says truthfully what happens to a painting |
| 6 | 6.5 | 7 | 6 | 7.5 | 7.5 | 7.5 | 7.5 | 9 | a failed redraw/edit keeps the good picture ready; failures no longer trigger text syncs or vanish from kits |
| 7 | 6.5 | 7 | 6.5 | 8 | 7.5 | 7.5 | 7.5 | 9 | unjudged images say why (every room); Settings warns when no model can judge pictures |
| 8 | 6.5 | 7 | 6.5 | 8 | 7.5 | 7.5 | 7.5 | 9 | measurement: judged vs unjudged first drafts, a judge-consistency eval, the paid image eval's crash fixed |
| 9 | 6.5 | 7 | 6.5 | 8 | 7.5 | 7.5 | 7.5 | 9 | independent review: 7 of 9 findings fixed (compare, painted vetoes, warning cases, stale notes), 2 judged not bugs |
| 10 | 6.5 | 7 | 6.5 | 8 | 7.5 | 7.5 | 7.5 | 9 | final measurements and report; first-attempt column unchanged because no new posts exist to measure |

## Rejected / parked ideas (loop 2)

- Pairwise / tournament judging (R1): parked; costs extra vision calls and needs a paid eval to justify it. Revisit with a measured judge-agreement number.
- Gemini/Antigravity as a third painter (R2): blocked, not rejected: `agy` is not installed on this machine, so it can be neither built against a real CLI nor tested. Needs the owner to install it, and evidence its CLI can return a picture.
- Ask GPT for 16:9 openers instead of 3:2 (R2): parked; the history has painted openers at 1672x941 and 1600x900, so it may work, but proving it needs a real Codex call on the owner's account. Evidence of need: one author edit asking for a wider Medium thumbnail.
- Make `scripts/opening_gallery.py --real` work again (R8): not done; it calls `build_services()` without settings and passes a removed `opening_style` argument, and if fixed it would redraw (`rethink=True`) the openers of real posts in the author's own database. Owner's call: fix it against a copy, or remove the path.
- A maker-label pass in the judge-consistency eval (R8): not done; eval runs do not store which model made each finalist.
- Promote *Words* to the card's primary row (R5): rejected; a fifth button for every image, when the need shows up at one moment (typing new words into Edit), where the dialog now points to it.
- Remove features never seen in the labelled history (Source, Freeform, Builds on, Compare, own colours) (R5): not done; the labelled window is short (130 first drafts) and removal is the owner's product call.
- Spread painted meme candidates across formats (R4): rejected; 16 of 19 painted finalist sets already show three different formats, and the repeats came from format-restricted rounds the author asked for.
- Move the opener's menus into the cached block too (R4): not worth it; they are about 7.7 kB and depend on the post's eligible styles.
- Draw one in-body candidate instead of two (R3): rejected on evidence: among body images with two ideas drawn, the judge's winner was the lower-ranked idea in about 31 of 100, and the author overrode the body judge only 2 times in 85.
- More meme pitch steering away from passed-over formats (R3): parked; the posts where half the first pitches were passed-over formats (p34, p35) predate loop 1's meme taste, so there is no after-data yet.
- A "close call" hint when the top two finalists are near (R3): rejected; the author's runner-up swaps in openers and memes were mostly confident judge misses (gaps of 3+ points), not close calls.
- Learn from "Pitch only in these formats" requests (R2): rejected for now; the kept/passed counts already see the outcome of those requests.
- Fewer Claude SVG opener builds while GPT paints (R1): parked; loop 1 rejected cutting opener candidates, and the blind judge should be given a chance first. Revisit with kept-first rates after R1.

## Rounds

### Round 1: a blind, shuffled judge

**Evidence**
- History (see Baseline): openers are kept first 36% of the time, memes 50%, charts/diagrams 80-88%. The weak spot is the two images the judge chooses among mixed makers.
- Code: the opener labelled every painting `[Generated by GPT]` (others by style), the body room appended `(generated by GPT)`, the meme room `(generated by GPT: check every word...)`, and `KIND_CRITERIA["painted"]` began "Pictures generated by GPT: penalise ... hard". The judge always knew the maker and had a harsher rule for one maker. With image routing on Auto the vision judge runs on ChatGPT when signed in, so this is not simply Claude favouring Claude: it is an asymmetric rule applied by name.
- Candidates were always shown in pitch-rank order (the pitch judge's favourite as candidate 0) and the demo fake judge itself scored by position (`max(5, 8 - i)`): a position-biased judge built into the tests.
- `rejudge` told the judge "0 before and 1 after this change: <its own fix>" and kept the after-version on a tie: a judge grading its own advice.

**Ideas (scores: impact, evidence, effort, feasibility, complexity, risk; 1-5, effort/complexity/risk inverted so 5 = cheap/safe)**

| # | idea | I | E | Ef | F | C | R | total | decision |
|---|---|---|---|---|---|---|---|---|---|
| 1 | Blind judge: no maker labels; artifact rule worded for every candidate | 5 | 4 | 5 | 5 | 5 | 4 | 28 | **done** |
| 2 | Content-seeded shuffled order for pitch and sheet judges | 4 | 3 | 5 | 5 | 4 | 4 | 25 | **done** |
| 3 | Blind refine check (no "after your fix" label) | 3 | 3 | 5 | 5 | 5 | 4 | 25 | **done** |
| 4 | A repo script for first-attempt and judge-agreement rates from history | 4 | 4 | 4 | 5 | 4 | 5 | 26 | next round (measurement, not a product change) |
| 5 | Gemini/Antigravity as a third painter | 4 | 2 | 2 | 2 | 2 | 2 | 14 | investigate R2 (CLI capability unknown) |
| 6 | Pairwise/tournament judging for openers | 3 | 2 | 3 | 4 | 3 | 3 | 18 | parked (extra calls, needs paid eval) |
| 7 | Standard candidate format (equal fields and length) against verbosity bias | 3 | 2 | 3 | 4 | 4 | 4 | 20 | R2 candidate |
| 8 | Anchored score levels in the sheet rubric | 3 | 2 | 4 | 5 | 5 | 4 | 23 | R2 candidate |
| 9 | Fewer Claude SVG opener builds while GPT paints | 3 | 3 | 4 | 4 | 4 | 2 | 20 | parked |
| 10 | Learn from the author's finalist swaps (human feedback) | 4 | 3 | 3 | 3 | 3 | 3 | 19 | R2+ (keep the judge independent: use it to measure, not to steer) |

**Implemented**
- `judge.shown_order(count, *keys)`: a permutation seeded by SHA-256 of the candidates' text (and pictures for sheets), so a sheet is reproducible but the favourite lands anywhere. `rank_pitches` and `judge_sheet` number candidates in shown order and map verdicts (and the meme `punch_for`) back; ties still fall to pitch order (stable sort).
- Maker labels removed: opener lines use the style label for every candidate; body drops `(generated by GPT)` (keeps `(designed as a slide)`, which is a form, not a maker); meme `WORDS_CHECK` and opener `SPELL_CHECK` say only "check every word is spelled exactly as quoted"; `KIND_CRITERIA["painted"]` now reads "Every candidate, however it was made: penalise rendering artifacts hard...".
- `rejudge` is blind: both versions carry the same text, the context says only "versions of the same idea", and the shuffle decides which is read first. Tie still keeps the refined picture.
- Demo fake judges score every candidate the same (8), so the room's order decides and demo winners do not depend on the shuffle. Tests whose own judge picks by position use a new `judge_in_order` fixture (8 tests); two tests restated their intent (the refine prompt must *not* contain the fix; the meme winner is "the third drawn", read from `review.candidates`).
- Docs: `docs/images.md` (the blind judge paragraph with the evidence), CLAUDE.md judge entry.

**Validation**
- New `tests/unit/test_judge_blind.py` (6 tests): the order is a reproducible permutation that puts each of 4 candidates first across 40 sheets; verdicts come back in room order (a content-keyed judge always picks the right candidate); a purely position-biased judge no longer always crowns the room's first candidate; pitch rankings and the punch-up map back; the refine prompt hides the fix; no judge-facing text says "GPT".
- Full backend suite: **1864 passed, 4 skipped** (17m50s; was 1858). ruff, ruff format, mypy clean. Frontend untouched (no UI change this round).
- `usage_report.py`: image calls 20 → 20, prompt kB 124.1 → 123.7, depth 6 → 6. No cost added.

**Critique / limitations**
- **Not validated on real pictures.** Whether the blind judge's #1 now matches the author more often can only be seen on new posts (or a paid `evals/image_quality.py --yes` run, not run). The history shows a correlation between maker labels and the author's swaps, not proof that the label caused them; a painting may also have lost on real artifacts.
- The opener's `SPELL_CHECK` still appears only on painted cheat sheets (code-typed words cannot be misspelled), a weak hint at the medium. Accepted: the judge must check those words.
- The demo's tied pitch scores changed which meme pitches the demo draws (the room's own nudges now decide); harmless, but demo screenshots may differ.

**Next round priorities** (done in R2 unless noted): a repo script for first-attempt/judge-agreement rates (idea 4) so every later round measures the headline number the same way; check whether Gemini/Antigravity can paint (idea 5); anchored rubric and standard candidate format (ideas 7-8).

### Round 2: the opener learns what this author keeps; a judge rubric with anchored levels; first attempts measured in the repo

**Evidence**
- Opener styles, persona 1, counted the way the rooms count (shown in any version vs kept on show; 26 openers with a readable state): framework shown 9 / kept 0, data chart 5 / 0, versus 3 / 0, big number 10 / 1, receipt 7 / 1, opening meme 9 / 2, cheat sheet 8 / 2, visual metaphor 23 / 8, data art 17 / 8. The meme room has had this record since loop 1 (R7); the opener had none, though CLAUDE.md asks for parity between rooms. (A first scratch count said data art 10 of 17; it mixed two personas. The repo script's per-persona count is the one recorded.)
- Judge scores (finalists in the history, 278 scores): 241 (87%) between 5 and 8, only 5 nines; in 46 of 113 rooms (41%) the top two finalists are within 1 point. The system prompt said "most candidates are a 4 to 7" and the score field "Most are 4-7": an instruction to compress.
- Gemini painting: `agy` is not installed here (`%LOCALAPPDATA%\agy\bin\agy.exe` absent, not on PATH). Nothing to build against or test.
- Painting shapes in the history: 1536x1024 x190, 1254x1254 x74, 1600x900 x41, 1672x941 x9, 1500x560 x5, so the "GPT paints only 3:2, 1:1, 2:3" assumption is shaky; parked (needs a real call).
- Real-data charts are the weakest body kind (64% kept first, recent) but their later versions are plain reruns (Redraw 9, Next idea 6): no actionable signal yet.

**Ideas**

| # | idea | I | E | Ef | F | C | R | total | decision |
|---|---|---|---|---|---|---|---|---|---|
| 1 | Opener style taste (parity with the meme room): pitch note + nudge on Auto pitch totals | 4 | 4 | 4 | 5 | 4 | 4 | 25 | **done** |
| 2 | `scripts/image_history.py`: kept-first per kind and maker, judge agreement, taste per persona | 4 | 4 | 4 | 5 | 4 | 5 | 26 | **done** |
| 3 | Anchored score levels in the judge system block; drop "most are 4-7" | 3 | 3 | 5 | 5 | 5 | 3 | 24 | **done** (unvalidated on real pictures) |
| 4 | Gemini painter through `agy` | 4 | 1 | 2 | 1 | 2 | 2 | 12 | blocked (not installed) |
| 5 | Ask GPT for 16:9 openers | 3 | 2 | 4 | 3 | 4 | 3 | 19 | parked (needs a paid probe) |
| 6 | Learn from "Pitch only in these formats" requests | 2 | 2 | 3 | 4 | 4 | 4 | 19 | rejected (outcomes already counted) |
| 7 | Close-call rule: when the top two are within 0.5, keep pitch order | 2 | 2 | 5 | 5 | 5 | 3 | 22 | not done: ties already fall to pitch order; anchors should widen gaps first |
| 8 | Standard candidate format across rooms (verbosity bias) | 3 | 2 | 3 | 4 | 3 | 4 | 19 | partly covered: the rubric says a longer description earns nothing |
| 9 | Remove the "vary the look" pull away from styles the author keeps | 3 | 3 | 5 | 5 | 5 | 4 | 25 | **done as part of 1** |
| 10 | Real-data chart first-attempt investigation | 3 | 2 | 3 | 3 | 3 | 4 | 18 | later round |

**Implemented**
- `images/opening/taste.py`: reuses `memes/taste.read` (same thresholds), `nudge` (-1.0 for a passed style, +0.4 for a liked one, on the 1-10 pitch total), `note` for the pitch room, `shown_note` for the card. `ImageService._opening_taste` reads the persona's openers in other posts (upload = nothing kept). `OpeningRoom`: Auto only; the nudge is stored as `panel["taste"]` and used by `total()` for order (the board still shows the judge's own score); state `taste` drives the card line; a liked style is dropped from the "vary the look" reminder; a fixed style is never nudged. API `_opening_room` fills `ImageRoomOut.taste`; the card label is now "How your earlier images steered it".
- `scripts/image_history.py`: copies the DB (+WAL) to a temp folder and reports kept-first (all and recent), by first maker, judge agreement (ended on a runner-up) and taste per persona. Documented in `docs/images.md` ("How often the first picture ships").
- `image_judge_system.md`: five anchored levels, "decide the level first", "two pictures whose quality visibly differs never get the same score", "a longer description earns nothing", and "you are never told who or what made a picture". `SheetScore.score` description matches.
- Test hygiene: two more position-keyed test judges found by a flaky full run (`test_data_art_is_drawn_in_three_takes...` failed once, `_WeakJudge` latent) now use `judge_in_order`.

**Validation**
- New tests: `tests/unit/test_opening_taste.py` (5: counting/nudge/notes; Auto reorders and notes while a fixed style never does; a liked style is not "varied away from"; the service reads the database with uploads and the current post left out), `test_judge_blind.py` +1 (rubric levels present, compression gone).
- Full backend suite: 1869 passed, 1 failed, 4 skipped (20m08s): the one failure was a position-keyed test judge exposed by the shuffle (round 1), fixed; the image test files (161 tests) were then run twice, all passing. ruff, ruff format, mypy clean.
- Frontend: `ImageCard.test.tsx` 27 passed; typecheck and oxlint clean (after `npm ci` in this worktree).
- `usage_report.py`: image calls 20 -> 20, depth 6 -> 6, prompt kB 123.7 -> 123.7; judge system block 15.9 -> 19.2 kB per call (cached 1h).
- `image_history.py` on the author's database: the numbers in Evidence; no new posts yet, so no after-measurement of first attempts is possible.

**Critique / limitations**
- The opener taste for this author is all "passes over" (nothing reached the 50% liked bar); it narrows choices, which could reduce variety. Mitigated: a passed style is down 1 point, not removed; a fixed style ignores taste; Studio priorities still win in the menu.
- The anchored rubric is the riskiest change: it may shift the score distribution and therefore how often `image_refine_below` (8) refines and `escalate_below` (6.5) swaps. Not measurable without real judge calls. If scores drop, refines and escalations (calls) go up. Watch `usage.by_model` on the next real posts.
- The full suite was not rerun after the two test-only fixes (the affected files were, twice).

**Next round priorities**: the meme first attempt (50% kept) with the history script; whether body rooms waste candidates (two drawn when one usually wins by a wide margin); real-data chart first attempts; offer the owner a paid before/after judge check (blind + anchored) on a few posts.

### Round 3: vetoed ideas stay undrawn, the body board shows the judge's verdict, and bulk redraws stop skewing the numbers

**Evidence**
- Meme first drafts, last 16 posts: 8 kept. Of the 8 misses, 4 went to a "Pitch only in these formats" round (they don't know, is this a, distracted, right? right? twice), 2 ended on a runner-up, 2 were steered by edits. Expanding brain led 5 times overall and was never kept as first drawn. In p34 four of six first pitches were formats this author passes over, but those posts predate loop 1's meme taste (no after-data).
- Body rooms: among images with two ideas drawn, `chosen` (concepts are stored in rank order) was the top-ranked drawn idea about 69 times and a lower one about 31; the author ended on a body runner-up only 2 of 85 times. The second candidate earns its cost.
- Body pitch verdicts were thrown away: `BodyRoom.pitch` used the ranking to order ideas and dropped the scores, notes and vetoes, so the board showed no score or *Ruled out*, and `spread` (one of each kind before a second) drew from every untried idea, including a vetoed one whose shape was new; *Draw next idea* and the weak-winner swap ignored vetoes too. The opener has never built a ruled-out pitch while others remain (`pick_builds`).
- Real-data charts looked like the weakest body kind (64% kept first, round 2), but all 9 replaced ones are in post 32, redrawn together at 04:06-04:07 and moved to the next idea together at 04:12-04:13: one *Redraw all*, not nine misses.

**Ideas**

| # | idea | I | E | Ef | F | C | R | total | decision |
|---|---|---|---|---|---|---|---|---|---|
| 1 | Body ideas keep the judge's verdict; a vetoed idea is never drawn while another remains; board shows score, note, *Ruled out* | 4 | 4 | 4 | 5 | 4 | 4 | 25 | **done** |
| 2 | History report: bulk runs aside, `--since` | 4 | 5 | 4 | 5 | 4 | 5 | 27 | **done** |
| 3 | Draw one body candidate instead of two | 3 | 4 | 5 | 5 | 5 | 2 | 24 | rejected (second wins ~31%) |
| 4 | Meme taste counts first tries (a format that leads but is rarely kept as drawn) | 2 | 2 | 3 | 4 | 3 | 3 | 17 | not done (one format affected) |
| 5 | Steer meme first rounds harder away from passed-over formats | 3 | 2 | 4 | 4 | 4 | 3 | 20 | parked (pre-taste evidence) |
| 6 | "Close call" hint on the card | 2 | 1 | 4 | 5 | 4 | 4 | 20 | rejected (misses were confident) |
| 7 | Bound `spread` by pitch score (no far weaker idea for variety) | 3 | 1 | 4 | 4 | 4 | 3 | 19 | later, once stored body scores exist |
| 8 | Store body pitch scores to measure ranking vs winner | 3 | 3 | 5 | 5 | 5 | 5 | 26 | **done as part of 1** |
| 9 | Real-data chart quality work | 2 | 1 | 2 | 3 | 3 | 3 | 14 | rejected (97% kept first, bulk aside) |
| 10 | Paid before/after judge check | 4 | 3 | 3 | 3 | 4 | 5 | 22 | needs the owner's OK (asked in round 2) |

Only two changes were warranted; a third was not forced.

**Implemented**
- `images/body.py`: `ruled_out`, `usable_first`, `candidates` (spread over the ideas the judge did not rule out; a ruled-out idea only when nothing else is left); `BodyRoom.pitch` stores `ranking.entry(i)` as each concept's `panel`; `run` draws `candidates(...)` and rescues usable ideas before vetoed ones; the weak-winner swap skips vetoed ideas. `ImageService` *Draw next idea* takes ruled-out ideas last. `api/image_room._body_room` fills `score`, `note`, `ruled_out`, and `ideas_left` no longer counts vetoed ideas (as the other rooms). No frontend change: the board already renders these fields for every room.
- `scripts/image_history.py`: `bulk_times` (versions of 3 or more images of one post within 120 s, first drafts excluded), a "bulk redraws aside" table, `--since YYYY-MM-DD`.

**Validation**
- New: `tests/unit/test_body_verdicts.py` (3: the pure case where `spread` over every idea picked the vetoed one (`[0, 2]`) and `candidates` picks `[0, 1]`, a vetoed idea still drawn when it is the only one left; a full pitch + run never draws the vetoed idea and stores every verdict; the board shows score, note, *Ruled out* and counts ideas left without vetoed or unjudged-older confusion), `tests/unit/test_image_history.py` (3: kept-first, bulk detection, a report on a real database with a *Redraw all* set aside and `--since`).
- Full backend suite: **1876 passed, 4 skipped** (17m11s). ruff, ruff format, mypy clean.
- `usage_report.py`: image calls 20, depth 6, prompt kB 123.8: no cost change.
- `image_history.py` on the author's live database (counts moved slightly since round 2: the author is using the app): kept first with bulk runs aside: real-data charts **97%** (28/29, was shown as 70%), charts 79%, diagrams 80%, opening **43%**, meme **36%**.

**Critique / limitations**
- Older body images have no stored verdicts, so their boards show no scores (correct, but uneven until redrawn).
- Vetoes were rare in the history (no stored data to count them), so how often a vetoed idea was actually drawn before is unknown; the fix is cheap and matches the other rooms.
- The bulk heuristic (3 images within 120 s) could also swallow an author quickly editing three images by hand; with first drafts excluded this seems rare, and both tables are printed.

**Next round priorities**: memes and openers are the clear weak spots (36% / 43% kept first even with bulk aside). Look at what the meme room shows the judge and the writers (format menu, first-round mix) on the code side, since new real posts are needed to see the effect of rounds 1-2's judge changes.

### Round 4: the meme menu moves into the cached block, and memes stop being steered away from formats the author keeps

**Evidence**
- `usage_report.py`: the meme pitch call sent the largest fresh prompt of any image task, 26.0 kB per call; 21.5 kB of it (26.5 kB when painting) is the format menu (`formats.menu`), which is the same for every post and every call of a medium. CLAUDE.md's caching rule says static menus belong in the cached 1-hour block; the meme room cached only its kit.
- The meme pitch prompt said "This author's last memes used X. Readers notice a repeated format, so prefer other formats", which also covers formats the author keeps (persona 1 keeps *Is this a...?* and *Two buttons*): the same conflict fixed for the opener in round 2.
- The writers score their own pitches (1-5 on six criteria); `MemeMaker._scores` uses them only when the judge did not answer, and `ranking` only to break ties: no self-preference in the order. `memes.generate.pick` has no caller anywhere (dead code).
- Painted meme finalists: 16 of 19 sets show three different formats; the 3 repeats came from rounds restricted to the formats the author asked for. No variety problem to fix.

**Ideas**

| # | idea | I | E | Ef | F | C | R | total | decision |
|---|---|---|---|---|---|---|---|---|---|
| 1 | Meme format menu in the cached system block, one per medium | 3 | 5 | 4 | 5 | 4 | 4 | 25 | **done** |
| 2 | Don't tell the meme room to vary away from formats the author keeps | 3 | 3 | 5 | 5 | 5 | 4 | 25 | **done** |
| 3 | Remove the dead `memes.generate.pick` | 1 | 5 | 5 | 5 | 5 | 5 | 26 | **done** |
| 4 | Spread painted meme candidates across formats | 2 | 1 | 4 | 5 | 4 | 4 | 20 | rejected (16/19 already distinct) |
| 5 | Cache the opener's menus | 1 | 3 | 4 | 3 | 3 | 4 | 18 | not worth it (7.7 kB, post-dependent) |
| 6 | Drop the writers' self-scores from the meme pitch | 2 | 2 | 4 | 4 | 4 | 3 | 19 | not done: they only break ties and stand in for an absent judge |
| 7 | Meme first rounds: fewer passed-over formats | 3 | 2 | 4 | 4 | 4 | 3 | 20 | parked (needs post-taste data, R3) |
| 8 | Shorter meme pitch prompt (fewer rules) | 2 | 1 | 3 | 4 | 3 | 2 | 15 | rejected without a paid eval: wording changes risk joke quality |
| 9 | Paid meme eval before/after rounds 1-4 | 4 | 3 | 3 | 3 | 4 | 5 | 22 | needs the owner's OK |
| 10 | Gemini as meme guest pitcher by default | 2 | 1 | 4 | 2 | 4 | 3 | 16 | not done (agy not installed here; guests already supported) |

**Implemented**
- `MemeMaker._pitch_systems[painted]`: the room system + kit + `## The meme formats` + `menu(None, painted=painted)`, cached 1 h; `_ideate` sends it (with the post block) and the prompt's `$menu` is `MENU_IN_SYSTEM`. A one-format round keeps its constraint line; the paint-only formats still appear only in the painted block, and paint-only pitches are still dropped when not painting. Judge and restage calls keep the smaller `self.system`.
- `_ideate`: formats in the author's `taste.liked` are left out of the "last memes used" variety line.
- `memes.generate.pick` removed.
- Docs: the caching paragraph in `docs/images.md`.

**Validation**
- New tests in `tests/unit/test_memes.py`: the menu is cached once per medium (paint-only formats only in the painted block), identical across posts, and absent from the pitch prompt; a liked format is not named in the variety line while another recent one is. `test_meme_scenes.py` now checks "Why it works" in the system block, not the prompt.
- Full backend suite: **1878 passed, 4 skipped** (16m28s). ruff, ruff format, mypy clean. No frontend change.
- `usage_report.py`: meme ideas fresh prompt **26.0 -> 4.4 kB** per call, its cached system 14.8 -> 36.3 kB; a post's fresh image prompt **123.8 -> 102.3 kB (-17%)**; calls 20 and depth 6 unchanged.

**Critique / limitations**
- Moving the menu from the prompt to the system block could change how the writers weigh it (position effects). The words are identical; joke quality is not measurable without paid runs.
- Two cached blocks per medium means two cache writes when an author's posts mix painted and drawn memes within an hour; still cheaper than re-sending 21-27 kB fresh each call.
- Guest pitchers (Codex/Gemini CLIs) get the joined system text, which is now longer; they have no prompt cache, so for them the cost is unchanged (same text, different place).

**Next round priorities**: no paid runs and no new posts yet, so the judge changes remain unmeasured. Look at speed (the sequential depth of 6 image calls; where a post waits on images) and the image card's flows for simplification, since UX simplicity has not moved since round 1.

### Round 5: an edit that only changes the words goes to the tool that sets them exactly

**Evidence**
- Author actions by version label (labelled era, read from a copy of the live database): first drafts 130, Upload/Replace 56, **Edit 21**, Redraw 18, Next idea 9, New round 7, Format 6, Idea 1, Code edit 1 (523 older versions have no label). Edit is the author's most used way to fix a picture.
- Every distinct edit instruction (66) read by hand: **about 13 meme edits only change the words**: p13's code-drawn Venn took five edits in a row ("Do these exact words in venn diagram do not alter in any way", "Fix the punctuation. It should be Bar Charts not Bar Chart's", "DO NOT ALTER OR CHANGE ANYTHING ELSE!"), p32 four ("Update distracted boyfriend to have text like this. Me charting parts-to-whole / Pie chart / ..."), p20 three, p14 and p11 one each. An Edit asks a model, which can reword what it is given; *Words* sets the words exactly, with no model call for a code-drawn image, but it sits in **More** and the author reached for Edit.
- Other edit clusters were already addressed: chart label collisions (p21, loop 1 round 8), cast changes (loop 1 round 2), a wider Medium thumbnail (parked R2).
- *Words* described itself as "the picture stays and Claude is not asked" in the More menu and "Nothing is sent to Claude" in its dialog, which is wrong for a painted meme (ChatGPT repaints it).
- Speed: the image phase's sequential depth is 6 (pitch, rank, draw, judge, refine, rejudge); every step is a different decision, and merging the rank into the pitch would make the writers grade their own pitches (the bias round 1 removed). No speed change this round.

**Ideas**

| # | idea | I | E | Ef | F | C | R | total | decision |
|---|---|---|---|---|---|---|---|---|---|
| 1 | Edit dialog points a words-only instruction to *Words* (detector + *Open Words*) | 4 | 4 | 4 | 5 | 4 | 5 | 26 | **done** |
| 2 | *Words* tells the truth about paintings (menu hint and dialog) | 2 | 4 | 5 | 5 | 5 | 5 | 26 | **done** |
| 3 | Check it in the running app, not only in component tests | 3 | 3 | 4 | 5 | 5 | 5 | 25 | **done** (demo app on its own port and data folder) |
| 4 | *Words* on the primary row | 3 | 3 | 5 | 5 | 4 | 3 | 23 | rejected (a fifth button everywhere) |
| 5 | Route word edits to *Words* automatically on submit | 3 | 3 | 3 | 3 | 3 | 2 | 17 | rejected: an instruction can mix words and picture changes; the author decides |
| 6 | Merge pitch ranking into the pitch call (one fewer round trip) | 3 | 2 | 3 | 4 | 3 | 1 | 16 | rejected (self-grading) |
| 7 | Remove never-seen features | 2 | 2 | 3 | 3 | 3 | 1 | 14 | not done (owner's call, short window) |
| 8 | Meme text cut off at the bottom (p14, p16) | 2 | 2 | 3 | 3 | 3 | 3 | 16 | not done (older posts, code-drawn layouts since rewritten) |
| 9 | Chart palette consistency edits (p13) | 2 | 2 | 3 | 3 | 3 | 3 | 16 | already covered by one scheme per post |
| 10 | Painted figure artifact edits (p21, p34: arms, heights) | 3 | 3 | 2 | 2 | 2 | 3 | 15 | judge already penalises artifacts; not fixable without paid runs |

**Implemented**
- `frontend/src/lib/imageRoom.looksLikeNewWords`: quoted text, three or more non-empty lines, or words about the text ("should say", "text", "caption", "punctuation", "spelling", ...).
- `EditDialog` takes `onWords`; when the image has word slots and the instruction looks like new words, an info notice says "Only changing the words? Words sets them exactly as you type them" (with "ChatGPT repaints the picture with them" for a painting) and an *Open Words* button. `ImageCard` passes it for images with word slots (not Real-data charts).
- *Words* menu hint and `WordsDialog` intro depend on `painted`: a painting is "painted again by ChatGPT with exactly these words"; a code-drawn image "stays as it is... No model is asked".
- Docs: `docs/images.md` Words bullet.

**Validation**
- `lib/imageRoom.test.ts`: the detector on the author's real edit instructions (5 word edits detected, 5 picture edits left alone). `ImageCard.test.tsx`: a picture edit shows no pointer; a quoted-words edit shows it, and *Open Words* opens the Words dialog.
- Frontend: **41 files, 237 tests passed** (was 234); typecheck, oxlint, prettier clean. No backend change this round (last full backend run: 1878 passed, round 4).
- In the running demo app (built frontend, `--demo` on port 8741, this worktree's own data folder): typed 'The top panel should say "Pie charts"' into the closing meme's Edit; the notice and *Open Words* appeared; clicking it opened *Edit the words* with the meme's three slots. Screenshots taken in the browser pane.

**Critique / limitations**
- The detector is English and phrase-based; "text" also matches picture requests like "make the text bigger" (a layout change): the notice then is a harmless suggestion, never a redirect.
- It cannot help a painted meme's words come out exactly: *Words* repaints, and GPT's lettering can still slip (the judge's `text_ok` and the code-drawn fallback remain the safety net).
- Usage evidence is one author's history; the labelled window is short.

**Next round priorities**: openers (43% kept first) are the weakest; look at what the opener room asks of painted openers vs drawn ones and at the opener's pitch count; consider the first-try record per style/format (parked R3) once new posts exist; keep checking for anything measurable for free.

### Round 6: a failed change no longer breaks a good picture

**Evidence**
- Images not ready in the author's live database (copied read-only): 3 of 290. Post 15's diagram: a Claude usage limit (loop 1 round 3 added the fallback since). Post 32's real-data chart: "`__import__()` is not allowed" (the code was since rewritten and redrawn; nothing left to fix). **Post 35's opener: status `error` with a good picture on show** (`hero-72cc09b3.png`, the painted runner-up the author had picked): a later change asked ChatGPT to paint and it was unavailable ("Sign in to Codex in Settings, or Redraw to let Claude draw it").
- Code: `ImageService.create` set `status="error"` on any failure, even for an image that already showed a picture. Consequences traced in code: `api/image_room.data_origin` drops the data badge for an errored image; `writer/image_text.describe_image` returns "" for it, so `_changes` saw a failed redraw as "the image changed" and started a text sync; `kit/build.py` leaves non-ready charts out of a GitHub kit; the card shows a red error under the good picture until the next success. The job already reports the failure to the card on its own.

**Ideas**

| # | idea | I | E | Ef | F | C | R | total | decision |
|---|---|---|---|---|---|---|---|---|---|
| 1 | A failed redraw/edit keeps the picture ready, with the failure as a note (`failed_updates`, `draw_failed`) | 4 | 4 | 4 | 5 | 4 | 4 | 25 | **done** |
| 2 | Calm card note for a kept picture ("Your last change could not be made") | 3 | 3 | 5 | 5 | 5 | 5 | 26 | **done** |
| 3 | Clear the note whenever a new picture goes on show (pick, undo, upload, words) | 3 | 3 | 5 | 5 | 5 | 5 | 26 | **done** (in `_save`) |
| 4 | Real-data charts keep the picture too | 2 | 2 | 5 | 5 | 5 | 1 | 20 | rejected: the picture must match the code above it |
| 5 | Chart-data switch keeps the old picture on failure | 1 | 2 | 5 | 5 | 5 | 1 | 19 | rejected: the text already changed for the other kind (`keep_on_failure=False`) |
| 6 | When ChatGPT is unavailable for a painting's Edit, let Claude redraw it from the picture | 3 | 2 | 2 | 3 | 2 | 2 | 14 | not done: an edit of a painting is GPT's by design; the message already offers Redraw |
| 7 | Repair existing errored-with-picture rows at startup | 2 | 2 | 4 | 4 | 4 | 3 | 19 | not done: the next draw repairs them; no silent migration of the author's data |
| 8 | Ask before overwriting the author's chosen finalist | 2 | 1 | 3 | 3 | 3 | 3 | 15 | not needed: Versions and Undo keep every picture |
| 9 | `codecheck` allows `__import__` for known modules | 1 | 1 | 4 | 4 | 4 | 1 | 15 | rejected (safety rule) |
| 10 | Opener pitch count/quality work | 3 | 1 | 3 | 3 | 3 | 3 | 16 | no free evidence this round |

**Implemented**
- `images/service.failed_updates(image, message, keep=True)`: an image with a picture on show (a file, not pending, not a placeholder, not a Real-data chart) keeps `status="ready"` and gets `error=message`; otherwise `status="error"` as before. `draw_failed(image)` = error status or an error note. `create(..., keep_on_failure=True)`; the chart-data switch passes `False`.
- Callers use `draw_failed`: the redraw/edit job and the idea/compare job raise the failure; *Redraw all* counts failures and leaves failed images out of its text sync; *Compare models* no longer records a failed model as a result showing the old picture.
- `_save` clears `error` whenever a new picture goes on show without one.
- `ImageCard`: a ready image with an `error` shows a warn notice *Your last change could not be made* + reason + "The picture on show is unchanged" (not the red alert), hidden while busy or when the job error is already on screen.
- Docs: CLAUDE.md (failed images), `docs/images.md` (card bullet).

**Validation**
- New: `tests/api/test_flow.py::test_a_failed_redraw_keeps_the_picture_on_show` (a redraw whose design and critique fail: the job fails, the image stays ready with the same URL, data badge and versions, and an error note; the next successful redraw clears it) and `::test_a_failed_draw_with_nothing_on_show_is_an_error` (pending, Real-data chart, placeholder and `keep=False` still become errors); `ImageCard.test.tsx`: the calm note, the picture still shown, no alert.
- API suite alone: 269 passed. Full backend suite: **1880 passed, 4 skipped** (16m18s); ruff, ruff format, mypy clean. Frontend: **41 files, 238 tests passed**; typecheck, oxlint, prettier clean.

**Critique / limitations**
- Existing rows like post 35's opener stay `error` until the author's next successful draw (deliberately no migration).
- An author who never opens the card would not see the note; the job's own failure message still shows at the time of the action, as before.
- This is reliability and UX, not first-attempt quality; the first-attempt numbers cannot move without new posts.

**Next round priorities**: the remaining rounds should (a) look for other places where a failure or a fallback silently degrades a picture (painting fallbacks, judge errors), (b) revisit parked ideas only with new evidence, and (c) prepare the final measurement: `image_history.py --since 2026-12-19` for the owner's next posts, and a ready-to-run paid eval command list.

### Round 7: images that were never judged now say so, and why

**Evidence**
- Opener and meme states in the author's history (current plus every version) with `review.skipped`: **19 opener and 10 meme states** of about 480 (6%), in posts 7, 8, 29, 32 and 35; 4 in-body images with drawn ideas and no judge reading. The author's connection is `claude_connection = subscription` (Claude Code), which cannot be shown pictures, so every picture judgment goes through ChatGPT; post 35 is the post where ChatGPT was unavailable (round 6).
- When the judge gives no verdict the room ships the best-ranked pitch with no comparison, no refine and finalists in pitch order. Openers and memes stored "Ranked from the pitches (this connection cannot show Claude pictures)" whatever the cause (a ChatGPT timeout says the same); in-body rooms stored nothing. **The note never reached the author**: `ImageRoomOut.why` reads `review.why`, and a skipped review has only `note`.
- Nothing in Settings tells a subscription author without ChatGPT that their pictures are never judged.

**Ideas**

| # | idea | I | E | Ef | F | C | R | total | decision |
|---|---|---|---|---|---|---|---|---|---|
| 1 | The judge records why it gave no verdict (`skip_note`: no model can see / did not answer); all rooms store it | 4 | 4 | 4 | 5 | 4 | 4 | 25 | **done** |
| 2 | `ImageRoomOut.unjudged` shown first in *About this image* | 3 | 4 | 5 | 5 | 5 | 5 | 27 | **done** |
| 3 | Settings warning: subscription without a ChatGPT judge | 4 | 4 | 4 | 5 | 4 | 5 | 26 | **done** |
| 4 | A louder per-card warning | 2 | 2 | 5 | 5 | 5 | 2 | 21 | rejected: on the subscription without ChatGPT it would be on every card; the Settings warning names the cause once |
| 5 | Retry the judge once on a non-vision error | 3 | 2 | 4 | 4 | 4 | 3 | 20 | not done: the routing and fallbacks already retry; no evidence of transient-only failures |
| 6 | Fall back to a text-only judgment of the drawn specs | 2 | 1 | 2 | 3 | 2 | 2 | 12 | rejected: judging a description is what the mission warns against |
| 7 | Rewrite old stored notes in the database | 1 | 2 | 4 | 4 | 4 | 3 | 18 | not done: the card maps them to a neutral line instead |
| 8 | Count unjudged images in `image_history.py` | 2 | 3 | 4 | 5 | 4 | 5 | 23 | later (round 9/10 measurement work) |
| 9 | Ask the author for a pick when unjudged | 2 | 1 | 3 | 3 | 3 | 3 | 15 | rejected: finalists are already one click away |
| 10 | Gemini vision judge | 3 | 1 | 2 | 2 | 3 | 2 | 13 | blocked (agy not installed; R2) |

**Implemented**
- `images/judge.py`: `NO_EYES`, `NO_ANSWER`, a per-task `_skip` set by `_review` when no judge answered (all failures `LLMImagesUnsupportedError` = no eyes), `skip_note()`.
- Opener and meme rooms store `{"skipped": True, "note": skip_note()}`; `BodyRoom.run` now stores `ideas["review"]` the same way (and drops it when judged).
- `api/image_room._unjudged` fills `ImageRoomOut.unjudged` for all three rooms; notes stored before this round map to "These pictures were not compared by the judge. Redraw to have them judged." (their cause is unknown). Types regenerated.
- `ImageCard`: the reason is the first line of *About this image*. `lib/imageRoom.judgeCannotSee` + `SecondaryModelsCard`: *Your pictures are not being judged* under Image work when the connection is the subscription and ChatGPT is not signed in or the judge is routed to Claude.
- Docs: `docs/images.md` (judging paragraph).

**Validation**
- New: `test_judge_blind.py::test_a_skipped_judgment_says_why_and_reaches_the_card` (no-eyes vs no-answer reasons; the body room records and clears it; old notes map to the neutral line). Frontend: `judgeCannotSee` cases; `SecondaryModelsCard` shows the warning only for subscription without ChatGPT.
- Full backend suite: **1881 passed, 4 skipped** (16m10s); ruff, ruff format, mypy clean. Frontend: **41 files, 240 tests passed**; typecheck, oxlint, prettier clean.

**Critique / limitations**
- The warning reads the stored route and sign-in state; a ChatGPT sign-in that has expired but is still cached as signed in (`SIGNED_IN_TTL`) shows no warning until the check refreshes.
- `skip_note` is per task: a room that calls the judge twice reads the most recent reason, which is the one that matters.
- This makes a quality loss visible; it does not prevent it. The real fix for this author is signing in to ChatGPT (or using the API connection), which is the owner's choice.

**Next round priorities**: round 8: count unjudged and kept-first per maker in `image_history.py` and prepare the before/after measurement plan (free and paid commands); round 9: an independent review of the loop's diff; round 10: fixes and the final report.

### Round 8: measuring whether judging helps, a judge-consistency eval, and a paid eval that would have crashed

**Evidence**
- Kept first by whether the judge compared the first draft's candidates (openers and memes; `review` in the first draft's state): openers judged 7 of 24 (29%), unjudged 0 of 1; memes judged 8 of 23 (35%), unjudged 1 of 3 (33%). **Too few unjudged first drafts to say whether judging helps.** In-body images cannot be split honestly: they keep only their latest room record, so only never-replaced ones could be read, and those are kept first by definition (a first attempt at the split printed 100% for every body kind: survivorship, removed).
- `evals/image_quality.py --demo` (free): 8 posts, 24 images, all judged; the eval's wiring holds after rounds 1-7.
- **`evals/image_quality.py --yes` would crash before drawing**: it calls `build_services()` with no settings (the function requires them; mypy checks only the app package, not `evals/`). The paid run this loop keeps recommending could not have run. `scripts/opening_gallery.py` has the same call plus a removed argument, and its `--real` path would redraw openers in the author's live database (left as is, see Rejected / parked).

**Ideas**

| # | idea | I | E | Ef | F | C | R | total | decision |
|---|---|---|---|---|---|---|---|---|---|
| 1 | Judged vs unjudged first drafts in `image_history.py` | 3 | 3 | 4 | 5 | 4 | 5 | 24 | **done** (openers and memes only) |
| 2 | `evals/judge_consistency.py`: the same sheets judged in order and reversed | 4 | 3 | 4 | 5 | 4 | 5 | 25 | **done** (free demo wiring; real run needs the owner's OK) |
| 3 | Fix the paid image eval's `build_services()` crash | 4 | 5 | 5 | 5 | 5 | 5 | 29 | **done** |
| 4 | Fix `opening_gallery.py --real` | 2 | 4 | 4 | 3 | 4 | 1 | 18 | not done (would rewrite real posts; owner's call) |
| 5 | Put `evals/` and `scripts/` under mypy in CI | 3 | 4 | 3 | 3 | 3 | 3 | 19 | not done here: needs a cleanup of existing annotations (e.g. `image_quality.py:87`), outside image scope |
| 6 | Maker-label pass in the consistency eval | 3 | 2 | 3 | 3 | 3 | 4 | 18 | parked (runs do not store makers) |
| 7 | Body judged/unjudged split | 2 | 1 | 3 | 3 | 3 | 4 | 16 | rejected (survivorship) |
| 8 | Before/after plan in LOOP.md | 4 | 3 | 5 | 5 | 5 | 5 | 27 | **done** (below) |
| 9 | Run the paid evals now | 5 | 4 | 4 | 4 | 5 | 5 | 27 | needs the owner's OK (asked in round 2; no answer yet) |
| 10 | Remove the demo-only `--mix` eval path | 1 | 1 | 4 | 4 | 4 | 3 | 17 | no (it is the free variety check) |

**Implemented**
- `scripts/image_history.py`: `judging()` and a "Kept first, judged or not" table (openers and memes; the first draft's own state, or the state on show when it is still the first draft).
- `evals/judge_consistency.py`: reads the latest (or `--from`) `image_quality.py` run, judges each opener sheet with `judge.shown_order` pinned to the run's order and then reversed, and reports winner agreement, mean score change and first-read wins, with ties for first counted apart; writes `judge-consistency.json` next to the run. `--demo` is free; `--yes` is two vision calls per post.
- `evals/image_quality.py` and the new eval call `build_services(get_settings())`.
- Docs: `docs/images.md` eval section.

**Validation**
- `tests/unit/test_image_history.py` +1 (`judging`: judged, unjudged, a painting prompt, the state on show, in-body excluded). `test_judge_blind.py` still 8 passed. ruff, ruff format, mypy (app) clean.
- `judge_consistency.py --demo` on the demo run: 8 posts judged, 8 ties for first (the canned judge scores alike), so agreement and first-read wins are reported as null rather than invented.
- No app code changed this round; the full suite was not rerun (last full run: 1881 passed, round 7).

**Before/after plan (for the owner)**
1. Free, after the next 5-10 posts: `uv run python scripts/image_history.py --since 2026-12-19` and compare with the baseline: openers 43% and memes 36% kept first (every post, bulk runs aside), opener judge agreement 4 of 19 rooms ending on a runner-up, memes 3 of 23. Also look at "Kept first, judged or not".
2. Paid, about 16 images per side: check out the base commit `2c229af` in a second worktree; in each, `uv run python evals/image_quality.py --yes --posts 8 --only opening` then `--only meme`; open both `index.html` contact sheets side by side **without knowing which is which** and pick the better opener per post (a blind human comparison; scores from two judge versions are not comparable).
3. Paid, judge consistency: `uv run python evals/judge_consistency.py --yes --from <the branch's run>`; on the base worktree the same command measures the old judge (the old code always shows the top pitch first, so the reversed pass there shows the position effect the shuffle removes).

**Critique / limitations**
- The free numbers cannot validate the judge changes yet; the plan above can.
- The consistency eval measures order effects only, not whether the judge matches the author; the author's own picks (`image_history.py` judge agreement) remain the human ground truth.

**Next round priorities**: round 9: an independent review of the loop's whole diff (`2c229af..HEAD`) by a reviewer given the code, not my conclusions; round 10: fix what it finds and write the final report.

### Round 9: an independent review of the whole loop, and its fixes

**Evidence**: a separate reviewer agent was given the diff `2c229af..HEAD` and the intent of each change (not my conclusions), with instructions to look for index-mapping errors in the shuffle, leaking state, older data shapes, inconsistent failure fields and wrong frontend conditions. It ran the new tests and read the code. It found **no index-mapping error in the shuffle** (verdicts, notes, vetoes, `punch_for`, guests, fidelity, `text_ok`, `concept_fit` all map back) and reported nine findings. Each was checked against the code before fixing:

| # | finding | checked | outcome |
|---|---|---|---|
| 1 | *Compare models* where every model fails still marked the restored picture `error` (`service.py` compare) | read; reproduced by a new API test | **fixed**: `failed_updates(restored, ...)` |
| 2 | The "not judged" note says "Redraw to have it judged", but a plain Redraw, a picked idea and the next idea never judge | read (body `draw_one`, opener non-fresh path) | **fixed by wording**: past tense, and "Pitch new ideas" (the only path that judges); the note stays with the picture it describes |
| 3 | A painted in-body slot could still paint a vetoed idea as its second candidate (`first = untried[:count]`) | read; a new test fails on the old code (it painted both) | **fixed**: painted ideas come from the usable ones too |
| 4 | Settings warning: missed with the judge routed to Gemini (cannot see), false alarm with the route on Claude but ChatGPT as a guest judge | read against `router.image_route` and `_review` guests | **fixed**: `judgeCannotSee(..., guestJudges)` |
| 5 | Callers that ignore `draw_failed` (Tweak, A/B restyle, *Match dependents*) report success when the picture is kept | read | *Match dependents* now fails when every dependent fails (as *Redraw all*). Tweak and A/B never checked failures before this loop either (a failure used to leave the old picture with a red error); the card's note now covers them. Not a regression |
| 6 | The opener's stored `taste` outlives a later fixed-style round; the board's "why" may name a pitch the nudge moved down | read | The "why" now speaks for the pitch on top after the nudge (**fixed**). Keeping `taste` is correct: the earlier Auto pitches on the merged board still carry their nudge, which is what the card line says |
| 7 | `skip_note()` could report a stale reason from an earlier image in the same task | read; new test | **fixed**: reset at the start of every judging call and on an unsendable sheet |
| 8 | `looksLikeNewWords` fired on layout edits ("make the text bigger", "move the caption left", "in other words") | read | **fixed**: bare text/words/caption no longer count; "change the text to", "should read", "reword" do; tests for both |
| 9 | `judge_consistency.py` counted a tie in the reversed pass as a disagreement | read | **fixed**: a tie in either pass is set aside |

**Validation**
- New tests: `test_image_versions.py::test_a_comparison_where_every_model_fails_keeps_the_picture`, `test_body_verdicts.py::test_a_painted_slot_never_paints_a_vetoed_idea_while_another_remains`, `test_judge_blind.py::test_a_stale_reason_is_never_reported_for_another_image`; frontend cases for the Gemini/guest-judge warning and the tightened detector.
- Full backend suite: **1885 passed, 4 skipped** (16m16s); ruff, ruff format, mypy clean. Frontend: **41 files, 240 tests passed**; typecheck, oxlint, prettier clean.

**Critique**: two findings (5 for Tweak/A-B, 6 for the stored taste) were judged not to be bugs introduced by this loop, with the reasons above; the reviewer's report is model output and each claim was checked before acting. The review confirms the riskiest change (the shuffle) maps correctly, but it cannot confirm that the blind, anchored judge picks better pictures: only real runs can.

**Next round**: round 10, the final report.

### Round 10: final measurements and report

Re-ran the baseline commands (`usage_report.py`, `--actions`, `image_history.py --since 2026-12-19`), checked CLAUDE.md and `docs/images.md` against every change (added the judge's skip reasons and the cached meme menu to CLAUDE.md), and wrote the report below. No product code changed this round; the last full runs are round 9's (backend 1885 passed, 4 skipped; frontend 240 passed). `image_history.py --since 2026-12-19` finds **0 posts**: there is no after-data for first attempts yet.

---

## Final report (loop 2)

### What changed, round by round

| round | change | kind |
|---|---|---|
| 1 | The picture and pitch judges are blind (no maker labels; the artifact rule covers every candidate) and shuffled (content-seeded order, verdicts mapped back); the refine check is not told which version has its own fix | judging |
| 2 | The opener learns which styles each author keeps and passes over (Auto only, a nudge on pitch totals, said on the card) | first attempt, parity |
| 2 | Anchored score levels replace "most candidates are a 4 to 7"; a longer description earns nothing | judging |
| 2 | `scripts/image_history.py`: kept-first per kind and maker, judge agreement, taste per persona, from a copy of the database | measurement |
| 3 | In-body pitches keep the judge's verdict; a vetoed idea is never drawn while another remains (code-drawn round 3, painted round 9); the board shows scores, notes, *Ruled out* | first attempt, parity |
| 3 | The history report sets bulk runs (*Redraw all*) aside and takes `--since` | measurement |
| 4 | The meme format menu rides in the cached system block, one per medium | cost, speed |
| 4 | Memes are no longer told to vary away from formats the author keeps | first attempt |
| 4 | Dead `memes.generate.pick` removed | simplification |
| 5 | An Edit that only changes the words points to *Words* (exact words, no model call for code-drawn images); *Words* says truthfully what happens to a painting | UX, first-attempt edits |
| 6 | A failed redraw, edit or comparison keeps a good picture ready with a calm note instead of marking it broken (Real-data charts and the chart switch excepted) | reliability |
| 7 | Images the judge never compared say why (every room); Settings warns when no model can judge pictures (subscription without a ChatGPT judge) | honesty, provider intelligence |
| 8 | Kept-first split by judging; `evals/judge_consistency.py` (order effects); the paid image eval's `build_services()` crash fixed | measurement |
| 9 | Independent review: 7 of 9 findings fixed | reliability |

Commits: `07d80a7`, `5c45b50`, `a77f06f`, `c451a2e`, `56d2b45`, `8244707`, `b087284`, `ace00b1`, `87a25d5` (plus the setup `edb967b` and this report). 40 files changed against the base `2c229af`.

### Measured before and after (free measurements; no paid runs were made)

| measure | before (2c229af) | after | source |
|---|---|---|---|
| Image calls per demo post | 20 | 20 | `usage_report.py` |
| Image calls in a row (depth) | 6 | 6 | `usage_report.py` |
| Fresh (uncached) image prompt per post | 124.1 kB | **102.1 kB (-18%)** | `usage_report.py` |
| Meme pitch call, fresh prompt | 26.0 kB | **4.5 kB** | `usage_report.py` |
| Cached image system per post | 328.4 kB | 356.6 kB (cached 1 h) | `usage_report.py` |
| Calls per card action (Redraw, pick, new round, Edit, finalist, Replace) | 2, 2, 6, 2, 1, 2 | 2, 2, 6, 2, 1, 2 | `--actions` |
| Backend tests | 1858 passed | 1885 passed (4 skipped both) | `pytest` |
| Frontend tests | 234 passed | 240 passed | `vitest` |
| A good picture marked `error` by a failed redraw/edit/compare | yes (post 35's opener) | no | code + tests |
| In-body pitch verdicts kept | no | yes | code + tests |
| Paid image eval runnable | no (crashed on `build_services()`) | yes (demo wiring verified) | `evals/image_quality.py --demo` |

### First-attempt success

**Not yet measurable.** The baseline (author's history, every post, bulk runs aside): opening image **43%** kept first, closing meme **36%**, charts 79%, diagrams 80%, real-data charts 97% (the apparent 64% in round 2 was one post's *Redraw all*). In the last 12 posts: openers 36%, memes 50%. The changes aimed at these numbers (blind/shuffled/anchored judge, opener taste, meme variety line, vetoed ideas undrawn) take effect on new posts only, and `image_history.py --since 2026-12-19` finds none yet. The judged/unjudged split so far: openers judged 7/24 kept (29%), unjudged 0/1; memes judged 8/23 (35%), unjudged 1/3: too few unjudged to say whether judging helps.

### Removed or simplified
- Maker labels in every judge prompt, the paintings-only artifact rule and the "after your fix" label (round 1).
- The score instruction that compressed judgments ("most are 4-7") (round 2).
- `memes.generate.pick` (dead code) (round 4).
- No new buttons. Added: one hint inside Edit, one Settings warning, two lines in *About this image*, a calm note on failure; every one appears only when it applies.

### Remaining weaknesses and technical debt
- **No paid validation.** The judge changes are verified for correctness (tests, an independent review) but not for picture quality. The riskiest is the anchored rubric (round 2): if it shifts scores, `image_refine_below` and `escalate_below` fire more or less often (cost moves with them).
- **The author's setup cannot judge without ChatGPT** (Claude subscription = Claude Code, no pictures). Rounds 7 and 9 make that visible; only signing in fixes it.
- **Gemini/Antigravity painting and Gemini as a vision judge** were not built: `agy` is not installed on this machine and its picture abilities could not be checked.
- **16:9 openers** from GPT painting (parked, needs one paid probe).
- `scripts/opening_gallery.py --real` is broken and, fixed, would redraw openers in the live database (owner's call); `evals/` and `scripts/` are outside mypy, which is how the eval crash went unnoticed.
- The words detector and the edit-cast parsers are English phrase rules.
- Existing images already in `error` with a good picture (post 35's opener) stay so until the author's next successful draw.

### Greatest user impact (expected)
1. **The blind, shuffled, anchored judge** (rounds 1-2): the opener and meme are chosen among mixed makers, and the history showed the judge favouring code drawings the author then replaced with GPT paintings.
2. **Knowing when pictures went unjudged** (round 7) for an author on the Claude subscription: 29 opener/meme states in this history shipped unjudged, silently.
3. **Failures that no longer break good pictures** (rounds 6, 9).
4. **Edits that only change words going to Words** (round 5): about 13 meme edits in the history, five in a row on one meme.
5. **The opener's and meme room's taste** (rounds 2, 4) and **vetoed ideas never drawn** (rounds 3, 9).

### Recommended next steps
1. Keep ChatGPT signed in (or use the API connection) so pictures are judged; check Settings → *Optional models* for the new warning.
2. After 5-10 new posts: `uv run python scripts/image_history.py --since 2026-12-19`; compare openers (43%) and memes (36%) kept first.
3. With the owner's OK, the paid plan from round 8: `evals/image_quality.py --yes` on the base commit and this branch (blind human comparison of the two contact sheets), then `evals/judge_consistency.py --yes` on each.
4. Put `evals/` and `scripts/` under mypy in CI; decide on `opening_gallery.py --real`.
5. If Antigravity is installed later, check whether `agy` can return a picture before building a Gemini painter.

---

## Loop 1 summary (archived)

Loop 1 (rounds 1-10, commits `40df855`..`9ab5be8`, merged in PR #72) focused on cost, speed, reliability and a calmer UI. Its full record is `git show 9ab5be8:LOOP.md`. Highlights: twin-test reuse after image text syncs; opener and meme start before briefs; recasting edits stick (with negation); quoted edit words lettered exactly; image work survives a Claude limit on signed-in models; finalist/version labels say what the author got; Redraw options simplified to 3 groups + More options; five images at once with a 120 s straggler grace for painted rooms; meme taste per author; a free chart line-through-label check with one repair. Its evidence came from the author's history: openers needed 6.0 author actions before GPT painting and 3.5 after; memes 5.4 → 3.1; Shape, style reference and own colours were never used; a three-panel comic was shown in 12 memes and kept in 1.

### Loop 1 rejected / parked ideas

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


### Loop 1 remaining weaknesses (starting points for loop 2)

- **No paid validation.** Picture quality changes (lettering rule, chart repairs, meme taste, straggler cut) are unit-tested and checked on real history, but their effect on real pictures needs a paid `evals/image_quality.py --yes` run.
- The cast and quote parsers are English regexes tuned on 84 real edits; unusual phrasings will slip.
- Concurrency 5 raises peak Claude API load; protection is retries and the fallback, not a hard cap.
- The meme taste record can freeze (passed-over formats are shown less); no decay yet.
- The chart check estimates text width (0.56 em) and misses marks it cannot place; it errs toward missing.
- The e2e References check fails on the base commit too: a pre-existing text-pipeline issue outside this loop.
- Image studio's Priorities were never used in this history; whether to keep the tab is the owner's call.
- The demo FakeLLM cannot measure picture quality or variety (`--mix` draws the same template every time).

