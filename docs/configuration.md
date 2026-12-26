# Configuration

Inferno Ghostwriter works with zero configuration. Most settings live in the app (**Settings**); a few can be set with environment variables or a `.env` file at the repository root (copy `.env.example`).

## In the app

| Setting | Where | Default |
| --- | --- | --- |
| Claude connection: Anthropic API or your Claude subscription | Settings → Claude | Anthropic API |
| Claude sign-in or API key | Settings → Claude | none |
| Optional subscription connections and routing | Settings → Optional models | Claude for every stage, additional uses off |
| Model | Settings → Advanced | `claude-opus-5-6` |
| Voice editing passes | Settings → Advanced | 1 |
| Refusal fallback | Settings → Advanced | on |
| Run example code (draw Real-data charts by running the Python example above them) | Settings → Advanced | off |
| AI-detection judge (twin test) | Settings → Advanced | on (the free scan always runs) |
| Humanize rounds | Settings → Humanizing | 1 |
| AI detectors | Settings → Humanizing | the built-in light check; trained models are optional (one-time ~1.3 GB download) |
| Theme | Settings → Appearance, or the sidebar toggle | match system |
| Persona name, byline, credit format, visual style, web research | Personas → (persona) → Settings & defaults | from the voice profile |
| Voice profile settings: profile length, words read per sample, minimum sample length, influence weight | Personas → (persona) → Settings & defaults | about 2,000 words, whole samples, every sample, influence 5/10 |
| Edits learned from your changes and feedback (review or forget) | Personas → (persona) → Settings & defaults | learned automatically |
| Image brand kit for one post: style, palette, font, motif | New post → Customize, or the post's **Image brand kit** card | the persona's visual style |
| Default dials for new posts: length, images, references, humor, storytelling, opinion strength, formality, technical depth, skimmability, education level, code, platform | Personas → (persona) → Settings & defaults | 1,500 words, automatic images, humor 5, style dials 5 ("as I write"), intermediate, code where it helps, Medium |
| Formula: article type, opener, body, closer, your own instructions for each, saved formulas ([formulas.md](formulas.md)) | New post → Formula; **Edit brief & settings**; Personas → (persona) → Settings & defaults → Default formula | automatic: the shape your voice profile describes |
| Per-post brief, persona, platform, audience and every dial | New post → Customize; on a written post, **Edit brief & settings** (regenerates the post) | the persona's defaults; audience = your usual readers |
| Voice profile version in use | Sidebar persona switcher, or the Voice profile tab | always the latest |

## Environment variables

| Variable | Purpose | Default |
| --- | --- | --- |
| `INFERNO_GHOSTWRITER_DATA_DIR` | Where the database, samples, voice profiles, images and exports live | `./data` |
| `INFERNO_GHOSTWRITER_PORT` | Port for the local app | `8732` |
| `INFERNO_GHOSTWRITER_SEED_SAMPLES_DIR` | Folder offered for one-click import of your writing | `./my_writing_examples` |
| `INFERNO_GHOSTWRITER_CLAUDE_CONNECTION` | `api` (Console credits) or `subscription` (your Pro/Max plan through Claude Code) | `api` |
| `INFERNO_GHOSTWRITER_MODEL` | Claude model | `claude-opus-5-6` |
| `INFERNO_GHOSTWRITER_USE_FALLBACKS` | Server-side refusal fallback | `true` |
| `INFERNO_GHOSTWRITER_REVISION_PASSES` | Editing passes per post | `1` |
| `INFERNO_GHOSTWRITER_EFFORT_*` | Effort per task: `ANALYZE`, `RESEARCH`, `SYNTHESIZE`, `PLAN`, `DRAFT`, `CRITIQUE`, `IMAGES`, `MEME_IDEAS`, `OPENING_IDEAS`, `IMAGE_IMPROVE`, `DETECT`, `INSIGHTS`, `REFERENCES`, `EVOLVE`, `IDEA_RESEARCH`, `IDEA_IDEAS`, `IDEA_RANK` | see `config.py` |
| `INFERNO_GHOSTWRITER_IMAGE_JUDGE` | The image judge that ranks pitches and looks at the drawn candidates, `model:effort` (model `opus`, `sonnet`, `haiku` or an id); see [images.md](images.md#one-room-for-every-image) | `opus:medium` |
| `INFERNO_GHOSTWRITER_IMAGE_CANDIDATES` | How many pitches a fresh opening image or meme gets (a meme draws all of them by code) | `6` |
| `INFERNO_GHOSTWRITER_IMAGE_BUILDS` | How many of the opening pitches are built for the judge (the best of different styles) | `3` |
| `INFERNO_GHOSTWRITER_IMAGE_REFINE` / `_IMAGE_REFINE_BELOW` | How many of the judge's best are rebuilt with its fix, and only when they score below this (1-10) | `1` / `8` |
| `INFERNO_GHOSTWRITER_IMAGE_BODY_CANDIDATES` | The same for an in-body image (diagram, chart, illustration, screenshot, icon); `1` draws straight from the brief | `3` |
| `INFERNO_GHOSTWRITER_IMAGE_FINALISTS` | How many judged candidates are kept for you to swap between | `3` |
| `INFERNO_GHOSTWRITER_IMAGE_REFERENCE_DIR` | Your local reference library of example images the judge compares against (git-ignored; optional); see [images.md](images.md#the-reference-library) | `examples/` at the repository root (`references` in the app folder for the installed app) |
| `INFERNO_GHOSTWRITER_REFERENCE_MAX_SEARCHES` | Web searches per reference | `3` |
| `INFERNO_GHOSTWRITER_REFERENCE_PARALLEL` | References researched at the same time | `4` |
| `INFERNO_GHOSTWRITER_OPENING_MAX_SEARCHES` | Web searches for the numbers behind a data opener (chart or big number) | `4` |
| `INFERNO_GHOSTWRITER_IDEA_MAX_SEARCHES` | Idea Lab: web searches per research scout at standard depth | `8` |
| `INFERNO_GHOSTWRITER_IDEA_WINDOW_DAYS` | Idea Lab: how many days back the feeds and scouts look | `14` |
| `INFERNO_GHOSTWRITER_CHECK_REFERENCE_LINKS` | Fetch each reference URL once and drop the ones that are gone | `true` |
| `INFERNO_GHOSTWRITER_DEMO` | Demo mode (canned responses) | `false` |
| `INFERNO_GHOSTWRITER_DEMO_SEED` | In demo mode, start an empty database with the example persona and post | `true` |
| `INFERNO_GHOSTWRITER_NO_BROWSER` | Do not open a browser on start | unset |
| `ANTHROPIC_API_KEY` | Claude API key (overrides *Sign in with Claude*) | unset |
| `INFERNO_GHOSTWRITER_AI_DETECTION` | Twin test (or Claude judge) in the AI-detection report | `true` |
| `INFERNO_GHOSTWRITER_HUMANIZE_ROUNDS` | Humanize rounds after the editor's pass (0-2) | `1` |
| `INFERNO_GHOSTWRITER_DETECTOR_MODELS` | Detectors to use, any mix of `light`, `curvature`, `classifier` (JSON list; `[]` turns them off) | `["light"]` |
| `INFERNO_GHOSTWRITER_DETECTOR_ZERO_SHOT_MODEL` | Fast-DetectGPT language model (Hugging Face id) | `openai-community/gpt2` |
| `INFERNO_GHOSTWRITER_DETECTOR_CLASSIFIER_MODEL` | AI-text classifier (Hugging Face id) | `fakespot-ai/roberta-base-ai-text-detection-v1` |
| `INFERNO_GHOSTWRITER_TWIN_PAIRS` | Passages in the twin test | `4` |

Values saved in the app (connection, model, passes, fallback, AI-detection judge, humanize rounds, detector models, image candidates) take precedence over environment defaults. **Settings → Image candidates** sets the four room numbers above at once: *Lean* (default, the values shown) or *Max quality* (every opening pitch built, three in-body candidates, every finalist refined; several times the model calls).

Every job records who did the work in its `usage.by_model` (calls and tokens per provider and task). `backend/scripts/usage_report.py` prints the same per-task breakdown for the demo post for free, so a prompt or room change can be measured before a real run.

## Claude credentials, in order

1. An API key saved in Inferno Ghostwriter (OS keychain).
2. `ANTHROPIC_API_KEY` or `ANTHROPIC_AUTH_TOKEN` in the environment.
3. The active Anthropic CLI profile from *Sign in with Claude* (`ant auth login`).

An environment API key silently overrides a signed-in profile; the Settings page warns you when that happens.

These apply to the **Anthropic API** connection only.

## Using your Claude subscription (Pro or Max)

Choose **Settings → Claude → Claude subscription** to have Inferno Ghostwriter use your Claude plan instead of API credits.

How it works: Anthropic does not let third-party apps sign in with a Claude.ai account or use subscription credentials themselves ([Anthropic's policy](https://code.claude.com/docs/en/legal-and-compliance)). It does allow you to use your own subscription in the unmodified Claude Code CLI. So Inferno Ghostwriter runs *your* Claude Code in headless mode (`claude -p`) for every model call. Inferno Ghostwriter never sees your Claude credentials.

Setup:

1. [Install Claude Code](https://code.claude.com/docs/en/setup) and keep it current (`claude update`). New models need recent versions; for example, Anthropic asks for Claude Code 2.1.354 or newer with Claude Opus 5.6 and Sonnet 5.6.
2. In Settings, choose **Claude subscription**, then **Sign in with Claude** if you are not signed in. This runs Claude Code's own `claude auth login` in your browser. Pick your Claude account, not Console.
3. Click **Test connection**. It shows your plan (for example "Claude Pro plan") without using any of your limits.

What to expect:

- Usage counts toward your plan's 5-hour and weekly limits. A full post with images is many calls. When you hit a limit, the error says when it resets, and you can switch to the API meanwhile.
- Each call is isolated. Inferno Ghostwriter's prompt replaces Claude Code's own system prompt, and the call runs with no tools (web search only for research), no MCP servers, no settings, hooks or CLAUDE.md, no saved session, and an empty working folder. Claude Code still adds a little context of its own, such as today's date.
- `ANTHROPIC_API_KEY` and `ANTHROPIC_AUTH_TOKEN` are removed from Claude Code's environment, because Claude Code would otherwise bill the API instead of your plan.
- The refusal fallback and Inferno Ghostwriter's prompt-cache hints do not apply. Claude Code handles caching, retries and thinking itself.
- Inferno Ghostwriter runs at most three Claude Code processes at once.

## Optional subscription models

Open **Settings → Optional models** after connecting Claude. The app offers two optional connections.

| Connection | Model | Sign-in |
| --- | --- | --- |
| ChatGPT via Codex | GPT-6.2 Sol (Medium) | Install the [Codex CLI](https://developers.openai.com/codex/cli) and choose **Sign in with ChatGPT**. The app can reuse your existing Codex ChatGPT session. |
| Google Gemini via Antigravity | Gemini 4 Argon (Medium) | Install the [Antigravity CLI](https://antigravity.google/docs/cli-getting-started) and choose **Sign in with Google**. In the terminal, complete Google's authorization flow. On macOS and Linux, run `agy acp --login` in your terminal. |

Choose **Test connection** to run a small structured request. This uses a little of the connected account's model quota. Model access and limits depend on the account and plan. Google moved consumer subscription access from Gemini CLI to Antigravity. [Google's migration announcement](https://developers.googleblog.com/an-important-update-transitioning-gemini-cli-to-antigravity-cli/)

Writing stages start on Claude and the additional uses below are off. **Image work** is different: it is on **Auto** by default, so once a model is signed in it takes the image work that suits it and Claude is the fallback (see below). Ways to use the controls:

- **Keep writing at the Claude limit.** Enable one or both quota fallbacks. The order you enable them is the order the app tries them. The fallback covers eligible text stages such as planning, drafting, revising and tweaking. A successful handoff replaces any partial text in the live preview.
- **Images keep drawing at the Claude limit.** No setting needed: when Claude hits its usage limit during image work (pitches, designs, the judge, hand-drawn SVG, image briefs, reading an uploaded picture; the sentences that follow a changed picture are your post's writing and stay with Claude), a signed-in ChatGPT, then Gemini, finishes it (`RoutingLLM._image_fallback`; a model already tried first is not asked again). Image work you routed to Claude, in Settings or in one job's *Who makes it*, never moves. Without another model signed in, the image says that the limit was reached and when it resets.
- **Split the editing work.** Keep Claude on the first draft, use Gemini for editorial critique, and use GPT-6.2 Sol for voice revision or a later tweak. The pipeline still uses your selected persona, voice material and the existing article checks.
- **Get more perspectives before committing.** Add guest pitches to Idea Lab, opening images, memes and in-body images. The app checks for duplicates and runs the existing ranking or panel. Optional judges add a text vote on pitches, and Codex can also review the rendered candidates. Claude designs the artwork and leads judging when it can review the candidates.

**Image work (Auto).** Each kind of image work goes to the signed-in model that fits it, and to Claude when none is signed in or a call fails:

| Image work | Auto sends it to | Why |
| --- | --- | --- |
| Ideas (opening, meme and in-body pitches; a redraw's critique) | ChatGPT, else Gemini | Text-only creative work |
| Charts, diagram and template fills, data-art settings, joke edits | ChatGPT, else Gemini | Small structured specs that code draws |
| Hand-drawn SVG (visual metaphors, illustrations, icons, screenshots) | Claude | Claude's SVG is the reference for vector quality |
| Picture judge | ChatGPT | It can see the candidates; Claude Code cannot |

Each choice can be pinned to Claude or one model. With **ChatGPT's own image generation** on (the default, `images.raster`, set in the same card), ChatGPT paints first: it generates a share of each kind of image instead of code drawing it, `images.native_share` of illustrations, icons and visual-metaphor openers, `images.meme_share` of memes in famous, comic and caption formats (which code never draws), `images.art_share` of data art openers and `images.cheat_share` of cheat-sheet openers, all 1.0 (*Always*) by default. Icons have their own share, `images.icon_share` (0.5), so about half are code-drawn labelled icons, and `images.infographic_share` (0.35) is the share of in-body diagrams that also get one painted infographic, judged beside the drawn candidates (see [Painted infographics and icons](images.md#painted-infographics-and-icons)). Each redraw rolls again. Settings saved with an earlier default (0.6, 0.8 or 0.9) move to the new ones when the app starts (`ImageRouting.upgrade`); a share you chose yourself stays. **Style sheets from your reference library** (`images.style_refs`, on by default) also shows GPT the matching picture from your [reference library](images.md#the-reference-library), if you have one: your character kit for scenes and memes, your favourite data art, your cheat sheet's layout. See [Painting with ChatGPT](images.md#painting-with-chatgpt). It is one or the other per image, never an extra rival, and code draws the image if generation fails (a meme becomes a chart or artifact joke, never a drawn figure), with the reason on the card. A generated meme or cheat sheet is painted whole with its words (the judge checks the spelling, *Words* paints it again, and a cheat sheet with misspelled words falls back to the code-drawn one); any other generated image has no words in it (captions and credits stay on the page). A generated image is credited to *GPT image generation (ChatGPT)*, and can be redrawn, remixed, edited by instruction (GPT is shown the current picture) or replaced like any other image. Credits name the model that designed each image. For one image, *Ideas*, *Redraw options*, *Edit* and Image studio offer a **Who makes it** choice that lists every way to make the picture (unavailable ones are greyed out until their model is signed in): who pitches and designs it (`RedrawIn.model` / `ImageEditIn.model`) and how it is made (`medium`: painted by ChatGPT, drawn by code, or Auto), set for the job with `llm/router.image_model`. The judge keeps its seat; with no medium chosen, Claude or Gemini turn GPT generation off and ChatGPT forces it (the edit of a generated image always goes to GPT). **Compare models** in Redraw options draws the same idea once per ticked choice and shows the results side by side. See [Choosing who makes a picture](images.md#choosing-who-makes-a-picture). A typical post with ChatGPT signed in uses a handful of Claude calls for images instead of several dozen.

Claude handles web research. When Claude's quota is exhausted, eligible text can finish while images that need a new Claude call may fail separately. Optional providers receive the context needed for their selected tasks, which can include the private brief, voice excerpts, article text, image references or candidate thumbnails. The app keeps routing preferences locally and leaves credentials with the CLI that owns the session. Disable all uses of a provider in Settings whenever you want to stop sending it work.

## Run example code

Real-data charts ([images.md](images.md#real-data-charts-hands-on-data-viz)) are made by running the Python example above them. This is off by default: turn on **Settings → Run example code** (`allow_code_execution`) to allow it. Each block is checked first (allowed libraries only, no shelling out, no `eval`) and then runs on this computer in an empty scratch folder through `uv run --no-project --with <libraries>`, with an environment that has none of your keys, tokens or the app's secrets, a time limit, and its process tree stopped on timeout. It is a guarded local process, not a hard sandbox, so leave it off if you do not want the app to run code on your computer. It needs uv, and Bokeh or Plotly charts also need Edge or Chrome to be saved as pictures. While it is off, the **Real-data or Illustrative charts** dial resolves to *none* (Illustrative charts), the post page says Real-data charts need this setting, and *Use real data* on a chart card is disabled with a link here. The kit never runs code.

## GitHub (hands-on kits)

Pushing a [hands-on kit](exporting.md#hands-on-kit-github) uses the GitHub CLI and git already on your machine. Install the CLI from [cli.github.com](https://cli.github.com) (Windows: `winget install GitHub.cli`), then sign in once:

```bash
gh auth login --web --git-protocol https
```

The app runs `gh` and `git` as separate programs with prompts turned off and without its own API keys in their environment; it never reads or stores a GitHub token. The export dialog shows who is signed in. Without the CLI you can still build and download kits.

## Sources

[Sources](sources.md) (a repo, folder, page, tweet, pasted text or screenshot a post is written about) need no setup: GitHub repos are public-only and cloned with your own `git`, and nothing uses a token. These are tuning knobs, set as environment variables (prefix `INFERNO_GHOSTWRITER_`) like the other settings in `config.py`:

| Setting | Default | What it does |
| --- | --- | --- |
| `effort_sources` | `low` | Thinking effort of the one call that digests a large source (and the one that reads a screenshot) |
| `source_max_files` | `60` | Most files read from one folder or repo |
| `source_max_file_chars` | `12000` | Most characters read from one file |
| `source_max_chars` | `60000` | Most characters read from one source in total |

A post can use up to 6 sources. A source under 8,000 characters is passed to the writer as written, with no digest call.

## Command line

```bash
uv run --project backend inferno-ghostwriter --help
```

```text
--host HOST   --port PORT   --open (browser)   --reload (development)   --demo
```
