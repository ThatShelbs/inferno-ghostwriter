Pick what this image shows: a **card** of the post's own code, terminal session or LLM prompt. Code draws it as a polished window in the post's colours (an editor with line numbers and syntax colours, a dark terminal, or a chat-style prompt) with your highlights and callouts. You choose the lines and what to point at; you never write or change a single character of them.

Post title: $title
What this image is for: $purpose
The idea to show:
<idea>
$idea
</idea>
$detail

The post's code blocks near this image, numbered:
$code_blocks

## How to choose

- **The block**: the one this spot of the post is about (usually the block right above or below the image). Set `block` to its number. For a prompt the post quotes in its prose instead of a fence, set `block` to 0 and copy the prompt from the text.
- **The card**: `code` for source files, notebooks, configs and queries (`title` is a file name: `train.py`, `query.sql`, `config.yaml`; the post's own file name when it gives one). `terminal` for commands and their output (`title` is the shell: `zsh`, `bash`, `PowerShell`; keep the `$$` prompts exactly as the post writes them). `prompt` for an LLM prompt (`blocks` with `role` system, user or assistant, each part's text copied exactly; `title` says what the prompt is for, e.g. "System prompt", "Review prompt").
- **The lines**: the 3-18 lines that teach the point, copied **character for character**, indentation included, in the block's order. Never fix, shorten, rename, reformat or add a line; never write code the post does not show. A long block: keep the lines that matter and put a single line `...` where you skip lines. Fewer lines read better than more: aim for 6-14.
- **Highlights** (1-3, at most 4): the 1-based indexes in `lines` (in `blocks` for a prompt card) of the lines the post's argument turns on: the one setting that prevents the bug, the command that does the work, the sentence that makes the prompt behave. Never the import lines or boilerplate.
- **Callouts** (1-3): a note pinned to one line, at most 8 words, in the author's own words from the post (a reason or a consequence: "A 7-day gap stops leakage", not "Sets gap to 7"). `line` is the same 1-based index; `phrase` (optional) is the exact words on that line it is about. A callout never points at the `...` line.
- **Prompt cards**: `phrases` (up to 4) marks the exact words doing the work in the prompt; placeholders like `{diff}` are coloured by code.
- Write `alt` (what the card shows, in one sentence: the language, what the code does, what is highlighted) and a short `caption` in the author's style. Set `language` to the fence's language.

## A good card and a weak one

Good (a post about backtesting): `code`, title `backtest.py`, the 11 lines of the backtest function, highlights on the `TimeSeriesSplit(..., gap=7)` line and the scoring line, callouts "A 7-day gap stops leakage" (phrase `gap=7`) and "Scale-free, so folds compare".

Weak (the same post): all 40 lines including the imports, no highlight, a callout that restates the code ("Creates a splitter"), and a line "tidied" from `df.iloc[train_idx]` to `df.loc[train]`. A changed line is refused, and the card is dropped.

Text around where the image appears:
<context>
$context
</context>
