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

## Rejected / parked ideas (loop 2)

- Pairwise / tournament judging (R1): parked; costs extra vision calls and needs a paid eval to justify it. Revisit with a measured judge-agreement number.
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

**Next round priorities**: a repo script for first-attempt/judge-agreement rates (idea 4) so every later round measures the headline number the same way; check whether Gemini/Antigravity can paint (idea 5); anchored rubric and standard candidate format (ideas 7-8).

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

