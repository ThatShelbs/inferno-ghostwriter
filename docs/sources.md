# Sources: write about something real

A brief says what the post should argue. **Sources** say what it is *about*. Point a post at a GitHub repo, a folder on your computer, a web page, a tweet, pasted text or a screenshot, and the app reads it, boils it down to a grounded digest, and writes the post (and the code, prompts and images in it) from what is actually there.

Sources are optional and per post. To write a whole post or series *about* a repository (an introduction, a course from your notebooks with their figures, a package course, a build story), use **Start from a repo** instead: see [repos.md](repos.md). They are not references: **references** are things the app finds on the web to back up a post (see [references.md](references.md)); **sources** are material *you* give it.

## When to use them

| You are... | Add |
| --- | --- |
| Writing about something you built (this app, a library, a pipeline) | the repo URL, or the project folder |
| Turning a hands-on notebook into an article | the notebook, its folder or its repo |
| Explaining a public package or method | its GitHub repo and docs page |
| Working in a very relevant article | its URL (or the PDF, or pasted text) |
| Reacting to a viral tweet or something you saw | the link, the pasted text, or a screenshot |

Each source gets a role: **Let the writer decide** (the default, inferred from your brief), **I made this** (first person: "I built"), **I am writing about it** (explain someone else's work, credit it), or **I am reacting to it** (respond to it). An optional note says what to focus on.

A post can use up to 6 sources.

## What happens

1. **Check (no model call).** The moment you add a source, the app looks at it and shows what it found: for a folder or repo, how many files will be read and how many are skipped and why; for a page, how much text. A source it cannot read is flagged right away, before you write anything.
2. **Read.** Each time a post is generated or regenerated, the sources are read again (cheap, no model call).
3. **Digest once.** A large source is condensed by one model call into a structured digest: what it is, how it works, key points, code snippets quoted **verbatim**, quotes, caveats and angles. A source under 8,000 characters (a tweet, a pasted note) skips the call and is passed to the writer as written. The digest is cached against a fingerprint of the material, your role and your note, so regenerating a post does not pay for it again unless something changed.
4. **Write.** The plan, the draft and the editor's critique all see the digest. The writer states facts about the source accurately and never invents them; code from the source is quoted exactly (the digest drops any snippet or quote that is not literally in the material). Your anecdotes and illustrative numbers around the source are still written in your voice, as usual. Tweak requests see the digest too, so an edit cannot contradict the source.

If a source cannot be read when you generate, the job stops **before any writing** and tells you which source and why. If a digest from an earlier read exists, it is used instead, with a warning on the source. A post is never silently written without a source you asked for.

## What is read, by kind

### GitHub repo

Public repos only, over plain `git clone --depth 1`. The app never uses `gh`, tokens or your credentials, so a private repo is reported as "not public or not found". Only `github.com` addresses are accepted (`github.com/owner/repo`, optionally `/tree/<ref>/<path>`). The clone runs with no hooks, no credential helper, no symlinks, a scrubbed environment and a time limit, and is deleted as soon as it has been read.

### Folder or file on this computer

Paste the path (a browser cannot browse your disk, so there is no picker; "Copy as path" in Explorer works, quotes and all). Reading is read-only and guarded:

- Skips dependency and build folders (`.git`, `node_modules`, `.venv`, `__pycache__`, `dist`, `build`, ...), lockfiles, binaries, and files that look like secrets (`.env*`, `*.pem`, `*.key`, `id_rsa*`, `credentials*`, ...).
- In a git work tree it reads what git knows (`git ls-files`), so your `.gitignore` is honoured.
- Never follows symlinks, and every file must resolve inside the folder you named.
- Caps: 60 files, 12,000 characters per file, 60,000 characters per source (see [configuration.md](configuration.md#sources)).
- Anything shaped like a key (`sk-...`, `AKIA...`, `ghp_...`, `xox...`, private-key blocks) is blanked before the text goes anywhere.
- It reads the README and docs first, then manifests (`pyproject.toml`, `package.json`), notebooks, and then the files most similar to your brief.
- Notebooks (`.ipynb`) become Markdown and code cells; images are dropped and long outputs are clipped. (A repo source made by **Start from a repo** marks where each figure sits instead, and can place them in the post: see [repos.md](repos.md).)

After writing, the **What this post is about** card on the post page lists exactly which files were read, what was skipped and how many key-like values were blanked.

### Web page, PDF or tweet

Public pages are read through the same guarded reader the references use (public `http(s)` only; private and internal addresses are refused). PDFs are supported. A tweet is read through X's public oEmbed endpoint. There is no scraping, no login and no paid key, so if a page is behind a login or is built entirely in JavaScript, the app says so and suggests the two reliable fallbacks:

- **Paste its text** with *Paste text*, or
- **Attach a screenshot** (or paste one with Ctrl/Cmd + V).

### Screenshot

One vision call reads the picture (transcript, who said it, what it shows, notable details). It needs a connection that can show images; if yours cannot, you are asked to paste the text instead. Uploads are normalized to PNG (max 1600 px) and kept in the post's folder.

## A/B tests

Both variants are written from the same sources. A source's digest is cached on the host post, so the second variant onwards reuses it; the first time through a large source may be digested once per variant.

## Privacy

Everything is read on your machine. What leaves it is the digest (and, for a small source, its text) sent to the model you already use for writing, just like your brief. Secret-shaped files and values are removed first. Cloned repos are deleted after reading, and uploaded screenshots that never get attached to a post are pruned after 7 days.

## For developers

- Code: `backend/src/inferno_ghostwriter/sources/` (`guard.py`, `folder.py`, `github.py`, `web.py`, `image.py`, `digest.py`, `format.py`, `service.py`); routes in `api/sources.py`; stored in `Project.sources` (JSON).
- Prompts: `prompts/source_digest.md`, `source_screenshot.md`, `source_system.md`; the block reaches `plan.md` and `draft.md` as `$source_material`, `critique.md` as `$source_material_check`, and `tweak.md` as `$source_material`.
- The fakes (`NoRepoCloner`, `NoPageReader`) keep tests and demo mode offline. Tests must never clone or fetch for real.
- Frontend: `components/SourcesField.tsx`, `lib/sources.ts`, `pages/project/SourcesCard.tsx`, and the *Reading your sources* step in `GenerationView.tsx`.
