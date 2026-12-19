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

_To be filled in round 1 from the commands above and the history (kept-first-draft rate per kind, actions per image, provider mix)._

## Scoreboard

Scores 1-10, my judgement after each round, grounded in that round's evidence.

| round | first-attempt | quality/relevance | provider intelligence | judging | UX simplicity | speed | cost | reliability | notes |
|---|---|---|---|---|---|---|---|---|---|
| 0 (baseline) | | | | | | | | | |

## Rejected / parked ideas (loop 2)

(none yet)

## Rounds

(each round appends a section here)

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

