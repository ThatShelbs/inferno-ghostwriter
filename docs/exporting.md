# Exporting

Open a post and click **Export**. **Download the article** gives you the whole post as [one file](#one-file-pdf-word-or-html) (PDF, Word or HTML); **Publish on a platform** shapes it for where it is going. Each platform gives you a zip bundle; Medium, Substack, LinkedIn and X also offer **Copy**, which puts the post on your clipboard as rich HTML, ready to paste into the platform's editor. Substack, LinkedIn and X get the images embedded; Medium gets a marker line where each image goes, and the [paste helper](#medium-copy-then-paste-the-images) hands you the images one by one.

`thumbnail.png` is cut from the post's opening image at each platform's size: a centre crop, which every opening style is laid out to survive (everything that matters sits in the middle 5:2 band). An opening meme is padded instead of cropped, with the meme's own edge colour, so no caption is cut off. See [Opening images](images.md#opening-images).

| Platform | Bundle contents | Notes |
| --- | --- | --- |
| **Medium** | `post.html`, `post.md`, `images/`, `thumbnail.png` (1400×560, 5:2), `README.txt` | See [Medium](#medium-copy-then-paste-the-images). The opening image becomes the story preview; Medium crops it to about 2.2:1, so an opening that must stay whole (a meme, a painting) is padded to 5:2 in the paste helper and `images/`. |
| **Substack** | `post.html`, `post.md`, `images/`, `thumbnail.png` (1200×630), `README.txt` | The copied body excludes the title and subtitle; paste those into Substack's fields (they are listed in the README). Use the thumbnail as the social preview. |
| **LinkedIn** | `post.html`, `post.md`, `images/`, `thumbnail.png` (1920×1080 cover), `feed-post.txt`, `carousel.pdf`, `carousel.pptx`, `README.txt` | See below. |
| **X** | `post.html`, `post.md`, `images/`, `thumbnail.png` (1500×600 header), `teaser-post.txt`, `README.txt` | See below. |
| **Gumroad** | `post.pdf`, `post.html`, `post.md`, `images/`, `thumbnail.png` | Print-ready PDF for a product or post attachment. |
| **Markdown** | `post.md` with front matter (`title`, `description`, `tags`, `cover_image`, `published: false`), `post.docx`, `images/` | For dev.to, Hashnode, Ghost, static sites, or editors who prefer Word / Google Docs. |

Captions follow the "caption; credit" style under every image in all formats.

Images in the clipboard copy are shrunk to at most 1400 px wide (PNG or JPEG, whichever is smaller), because editors re-upload every pasted image and fail on large ones. The zip keeps the full-size originals. If a pasted image still does not come through, use **Images one by one** (the paste helper) or drag it in from the bundle's `images/` folder.

## One file: PDF, Word or HTML

The three buttons at the top of the export dialog work for every post, whatever its platform. Each file has the title, subtitle, every image with its caption and credit, and working links.

| File | What you get |
| --- | --- |
| **PDF** | US Letter pages with page numbers, bookmarks for the sections and clickable links. Headings stay with the text they introduce, and images are never cut by a page break. |
| **Word** (`.docx`) | Real Word headings, lists, tables, quotes, captions and links, so the navigation pane and styles work, and images carry their alt text. For **Google Docs**, upload it to Drive and open it with Docs. |
| **HTML** | One self-contained web page with the images inside it, which opens in any browser and prints cleanly. |

Images are shrunk to at most 1400 px wide to keep the files easy to send; a platform bundle has the full-size originals. The code is in `export/documents.py` (`GET /api/projects/{id}/download/{pdf|docx|html}`), and the Gumroad PDF and the Markdown bundle's Word file come from the same writers.

## Medium: copy, then paste the images

Medium drops images pasted inside an article, and a caption whose image was dropped is left behind as an ordinary paragraph. So the Medium copy is built for how Medium's editor works:

- **Copy article** puts the title first and the subtitle right under it as a small heading, which Medium turns into its own title and subtitle. Sections become Medium's large heading and subsections its small heading.
- Each image is a single marker line such as **[Image 2 of 6: paste it here]**, with no caption under it.
- **Paste images** opens the paste helper. In Chrome and Edge it is a small window that stays on top of the Medium tab (Document Picture-in-Picture); elsewhere it opens inside the export dialog. Its **Copy next** button copies image 1, then caption 1, then image 2, and so on, and says where each one goes: triple-click the marker line and paste the image over it, then click *Type caption for image* under it and paste the caption. Every image also has its own *Copy image* and *Copy caption* buttons.

Images are copied as PNG (the only image type the browser clipboard takes), at most 1400 px wide. Captions are copied as published: the caption, the chart's data note and the credit.

## Sync from published

Polished a post on Medium after pasting it (wording, a caption, a swapped image)? **Sync from published** brings that version back into the app. It is next to the post's stage (once the post is Ready or Published) and in the export dialog's Medium panel.

1. Give the story's address, or paste the story. For an address, the app reads your public **RSS feed** (`medium.com/feed/@you` or the publication's feed), which has the full text of your latest stories; if the story is not there it reads the page itself. A draft, a member-only story or a site that refuses the app needs a paste instead. To paste, open the story (or its editor) on Medium, press Ctrl+A and Ctrl+C, then paste into the dialog.
2. **Preview changes** lists every changed paragraph (before and after), the title and subtitle, captions, and what happens to each image. Nothing is saved yet. Images are matched by a small picture fingerprint (a 64-bit difference hash), so a re-encoded copy on Medium's CDN still counts as the same picture:
   - **Same picture**: kept.
   - **An earlier version comes back**: you published a version you had replaced in the app, so that version is back on show.
   - **New picture**: the image you swapped in on Medium becomes this image's newest version (an upload, credited to you), and its alt text comes from Medium or one quick read of the picture.
   - **Added** or **Removed** on the platform: an extra image gets its own slot; a missing in-body image leaves the post (the opening image and closing meme always stay).
   - A marker line you never pasted over keeps its image.
3. **Sync the post** makes it so, as one undo point in the text history: restoring the newest version brings back the old text, takes out images the sync added and returns ones it removed. Each image's own Versions keep the pictures it had.

A paragraph that reads the same keeps the app's own Markdown, so only real edits show as changes (a code block keeps its language that way too). By default the sync also **learns from your edits** (short wording fixes go into the persona's lessons, as a manual save does) and **marks the post published**, which starts the [persona evolution](evolution.md) analysis of what you changed from the generated text. The story's address is kept for next time.

The reader (`published/`) never signs in and only reads public http(s) addresses with the app's own generic client. No model call is made except reading a new picture that has no alt text.

## LinkedIn

Choose **LinkedIn** as the platform when you create the post (or make it the persona's default) and the writer follows LinkedIn's conventions: a two-line hook that survives the feed preview, one-to-three-sentence paragraphs, `##` headings only (LinkedIn articles have two heading levels and drop tables), a bolded takeaway per section, and a closing question that invites comments.

The export gives you three ways to publish:

- **Article.** *Copy article for LinkedIn* and paste into **Write article**; upload `thumbnail.png` (1920×1080) as the cover and paste the title into the title field.
- **Feed post.** The export dialog shows a feed post with a live character count (LinkedIn's limit is 3,000; only the first ~210 characters show before "…see more"). It starts as a template built from the article; **Write with Claude** replaces it with one written in the persona's voice, which is saved with the post and included as `feed-post.txt`. Markdown is stripped because LinkedIn shows it literally.
- **Document carousel.** `carousel.pdf` is a swipeable 4:5 (1080×1350) deck for a document post: a cover with the opening image, one slide per section with its key sentences, the section's diagram or chart, and a closing slide. `carousel.pptx` is the same deck, editable in PowerPoint, Keynote or Google Slides.

## X

Choose **X (Article)** as the platform and the writer follows X Article conventions: a first line that hooks (it is all the timeline shows), one-to-three-sentence paragraphs, `##` headings, bold used sparingly, lists instead of tables, short code snippets only (X Articles have no code blocks), and a close that invites replies.

- **Article.** Start an X Article, upload `thumbnail.png` (1500×600, the 5:2 header), paste the title into the title field, then *Copy for X* and paste the body. Check any code: paste long snippets as images or links.
- **Teaser post.** `teaser-post.txt` announces the article in 280 characters or fewer: the post's opening sentences that fit, then the title. Publish the article first, then share it with this text.

## Hands-on kit (GitHub)

Tutorials, how-tos, data analysis, data-viz and prompt posts are better when readers can follow along. Choose **GitHub kit** in the export dialog to turn the post into its own companion repository. The tile says *Recommended* when the post calls for one (code examples, charts, prompts, a hands-on article type, data language); it works for any post.

**Build kit** makes one Claude call (plus one retry if its code fails the checks) and lays out the files in code:

```
<post-slug>/
  notebook.ipynb              the whole article, images inline, runnable cells after the passages they serve
  article.md                  the post in Markdown, images from assets/
  data/chart_<slot>.csv       the exact numbers behind each chart in the post (from the chart's own spec)
  make_data.py                seeded synthetic data (or a library's built-in sample dataset) for everything else
  code/01_*.py                the post's main examples as standalone scripts
  code/NN_<library>_<slot>.py the code above each hands-on data viz image, exactly as the article shows it
  prompts/starter_prompts.md  the post's prompts plus starters to adapt, with [BRACKETED] blanks
  prompts/NN_<scenario>.md    (library experiments) one file per prompt that was run, one copyable block each
  prompts/README.md           (library experiments) an index of those prompt files
  assets/                     every image in the post, with credits.md
  requirements.txt            the packages the code imports
  README.md, LICENSE (MIT), .gitignore
```

- **Beginner code, polished charts.** Cells are short, top to bottom, with almost no functions and comments that say why. Charts have takeaway titles, labelled axes, source notes and the inferno colours (`COLORS`, defined in the setup cell). The chart library is the one the post teaches, else Altair (Vega-Lite) and Plotly Express; pick another under **Charts**.
- **Hands-on data viz images ship their own code.** For every image made by running the code above it, the kit takes that article block byte for byte (`code/NN_<library>_<slot>.py`) and puts it in a notebook cell right after the image. Claude is not asked to recreate those charts, and `requirements.txt` lists the union of the libraries those blocks import (Bokeh, Altair, Matplotlib, Plotly, Seaborn and so on).
- **Library experiments** get one prompt file per scenario (`prompts/NN_<scenario>.md`): the exact text that was sent to the model, in a single fenced block, so GitHub's copy button copies precisely what was run; the app shows the same prompts with copy buttons. The README adds a table of lines of code and characters per scenario (measured from the saved code), and the model-written starter prompts are not added.
- **The kit never runs code.** (Only the images made by running the post's example code do, in the app and only if you allow it; see `docs/experiments.md`.) Every block the model writes for the kit is parsed, may import only the standard library and a beginner data stack, and may not shell out; a block that still fails after the retry is left out and listed. The post's own images sit next to the chart cells, so readers see the expected result.
- **Optional:** the article's live link (shown in the README and notebook) and a note for the kit ("use the public penguins dataset").
- **Download kit (.zip)** any time.

**Push to GitHub** uses your own [GitHub CLI](https://cli.github.com) sign-in; the app never sees a GitHub token. Run `gh auth login --web --git-protocol https` once in a terminal, then **Create repo & push** with a name (default: the post's slug) and **Private** (default) or **Public**. The kit's folder keeps its git history in the app's data folder, so **Push update** after a rebuild adds a commit to the same repository.

A **public** kit gets an *Open in Colab* badge: the notebook's first cell clones the repository and installs `requirements.txt` when it runs in Colab, and its images link to the repository so they show on GitHub and in Colab. Colab cannot open private repositories, so make the repository public when the post goes live (then push an update so the notebook switches to the public links).

**Add link to post** puts a short *Follow along* line with the repository (and Colab) link before the post's first section. It is a normal text revision, so *Undo* removes it.
