# From a repo: posts and series about a repository

**Start from a repo** turns a GitHub repository, or a folder on your computer, into a post or a whole series. It reads the repository first, at no cost, and shows what it found: the notebooks in course order, the figures they made, the data they use and the facts GitHub keeps. Then it writes from that material and places the repository's own figures in the post.

Open it from **New post → Start from a GitHub repo**, **New series → From a repo or course notebooks**, or from a GitHub or folder source on New post (*Make a repo post or series instead*).

![Start from a repo](screenshots/repo-start.png)

## Four ways to write about a repo

| Style | Makes | Reads | Order |
| --- | --- | --- | --- |
| **Introduce the repo** | one post (article type *Tool review*) | README, docs, manifests and entry points, the repo's facts and a checked comparison with similar projects | n/a |
| **A course on a package** | a series of 2-10 parts (*Progression*) | each part its own slice of the docs and code, picked by the outline from the repository's file tree | 101 → advanced, planned by the outline |
| **A series from my course notebooks** | a series: an optional Part 0, then one part per notebook | each part its notebook in full, its figures and its data | the notebooks' order, fixed by code |
| **How I built it** | one post (article type *Lessons learned*) | agent instructions (`CLAUDE.md`, `AGENTS.md`, ...), README, commit history, screenshots, key modules | chronological |

The scan suggests one style: two or more notebooks suggest a course, agent instruction files a build story, and a big library a package course. Anything else gets an introduction. You can pick any style.

Each style sets sensible defaults: the article type, code on, and for a course *no new Real-data charts*, because the notebook's own figures are already real. It also tells the writer and the editor how to treat the repository. A package course and an introduction credit the makers and never invent a function or argument. A course part follows its notebook's path and keeps its code exact. A build story takes its timeline from the commit history. Anything you set in the side panel wins.

## The scan (free)

Paste `https://github.com/owner/name` or a folder path, then click **Scan**. No model is called. You see:

- **Facts**: title and description, licence, languages, file count. For GitHub you also see stars, the owner and the dates, read from GitHub's public API with one unauthenticated request.
- **Notebooks**, in course order. File names that start with a number sort as numbers: `01_`, `2_`, `lesson3`, `10_`, `101-`. Unnumbered notebooks come last. For a series, tick the ones to include (at most 10) and move them up or down.
- **Figures**:
  - Pictures drawn inside notebooks, extracted from their outputs.
  - Image files in folders such as `images/`, `figures/`, `img/`, `assets/` or `docs/screenshots`.

  Each figure is matched to the notebook that saved it (`savefig("images/x.png")`, `write_image`), shows it (`![](images/x.png)`), or shares its number. Click a figure to leave it out.
- **Data**: where each notebook's data comes from:
  - a package's loader (`sns.load_dataset`, `sklearn.datasets.fetch_*`, `px.data.*`, ...)
  - a generator (`np.random.default_rng`, `make_classification`, ...)
  - flat files in `datasets/` or `data/`, with their size, columns and a few sample rows

  The posts say where the data comes from, as the code shows it.

## Course series: one part per notebook

For **A series from my course notebooks**, code builds the list of parts: **Part 0** if it is on, then one part per included notebook, in your order. The outline call fills each part's title, brief, what it covers and leaves out, and its callbacks, but it cannot add, drop or reorder parts. Levels follow the position: Part 0 is `000`, then `101`, `102`, `103`, `201`, and so on.

Each part's source is the course repository focused on that part:

- **Part 0**: the README, the notebook list and the data. It introduces the course and, if *Compare with similar projects* is on, how it differs from others.
- **Every other part**: its notebook in full, its figures and its data. A notebook under 30,000 characters reaches the writer word for word, so code cells can be copied exactly.

Everything else is the usual [series](series.md) machinery: the outline you edit, **Write all**, digests of earlier parts, the matching look.

**Rescan the repo** (on the series page) reads the repository again. A new notebook gets a planned part, and a notebook that is gone is reported. Written parts are never changed. A repository series holds up to 11 parts (Part 0 plus 10 notebooks).

A **package course** is planned the other way round. The outline sees the repository's file tree and the README, and gives each part a `focus`: up to four real paths, such as a docs page or a module. Paths the repository does not have are dropped. A part with no real path left falls back to the README. For big repositories the app starts with a sparse clone and fetches a part's folders when the part is written.

## The repository's figures in the post

When a post's repository has figures, the planner gets a menu of them. Each entry gives the figure, the notebook it came from and the code that drew it. The planner puts a figure into a **body** slot where it shows what the text says, and asks for new drawings only for what the repository lacks. The opening image and the closing meme are always made by the app, so every post keeps its own thumbnail.

A placed figure is copied into the post as it is. It is credited "Figure by *you*, from *owner/name* (*notebook*)", and its alt text is read once from the picture. When the figure came from a notebook cell and the post shows code, the writer puts that cell's code directly above the figure, so the picture and the code match. A figure that has gone missing is drawn like any other image instead.

A repository figure is an uploaded picture to the image tools: Edit, Redraw, Versions, Undo and build-on all work. **More → Swap repo figure** shows the repository's other figures, this part's own first, and puts the one you pick in its place. The text around it is matched to what it shows, and Undo brings the old picture back.

## Facts and comparison

Every post made from a GitHub repository gets its facts as the writer reads them: who made it, stars and forks, licence, dates, topics and top contributors. A build story also gets recent commit messages. A folder gets the same facts when its git remote is a GitHub address. The editor checks the draft against them, so a wrong star count or an invented maintainer is flagged.

**Compare with similar projects** (on by default for an introduction) runs one web search for alternatives, then one call that writes 2-4 of them. Each alternative says what it does better and where this repository is the better choice. **Only alternatives whose link is one of the search's citations are kept**, so a made-up project cannot slip in. Facts and comparison are cached on the source for 7 days.

## Privacy and safety

- **GitHub: public repositories only**, through a guarded `git clone` with no hooks, no credential helper, no symlinks and a scrubbed environment. Your GitHub sign-in and tokens are never used. The facts come from a few unauthenticated requests to GitHub's public API, about that repository only: the address you gave, or a folder's own GitHub remote. They carry a generic client name and none of your details.
- **Private repositories: use the folder.** A folder is read in place and is never written to. The usual source guard applies: dependency folders, lockfiles, binaries, git-ignored files and secret-looking files are skipped, and key-shaped strings are blanked. Pictures drawn inside notebooks are extracted into the app's own data folder, never into yours.
- A cloned repository is kept in `data/repos/` so series parts and figure swaps do not clone it again. It is checked against GitHub's latest commit at most every 15 minutes. Repositories unused for 30 days are deleted, oldest first, and the store is capped at 1 GB.
- Notebook code is read, never run.
- Demo mode and the tests never go online: any GitHub address opens a small built-in course repository.

## For developers

`repos/` holds the feature:

- `snapshot.py`: `RepoStore`, the kept checkouts and cached scans.
- `scan.py`: `RepoMap`, `suggest_style`.
- `styles.py`: the only place a style is defined.
- `facts.py`: `GitHubFacts`, `RepoComparison`, `checked`.
- `reader.py`: a focused repository source, the figure menu, `figure_data`.
- `series.py`: fixed course parts, `fit_parts`, `repo_source`.
- `canned.py`: the demo and test repository.

The API lives in `api/repos.py`: `GET /api/repo-styles`, `POST /api/repos/scan`, `GET /api/repos/{key}/figure`, `POST /api/repos/start`, `GET /api/projects/{id}/repo-figures`, `POST /api/images/{id}/repo-figure` and `POST /api/series/{id}/repo/rescan`.

A repository source is an ordinary `github`/`folder` source with a `style` (plus `focus`, `figures_off`, `compare`), so the usual digest, fingerprint and checks apply. `ImageSlot.asset` and `ProjectImage.asset` name a figure, `Series.repo` holds the series' repository, and the frontend is `pages/repos/RepoStartPage.tsx` and `lib/repos.ts`.
