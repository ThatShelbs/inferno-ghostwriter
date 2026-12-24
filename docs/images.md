# Images

Every post gets images that add value for the reader. The plan decides how many (by default as often as the author uses images in their own posts, measured in the voice profile's baseline, never more than one per 150 words; one per 350 words when there is no measurement; at least two, at most twelve; or the persona's default) and what each is for. Every example the post introduces ("Here is the file:") gets its image or code block; see [Examples the post introduces](#examples-the-post-introduces).

Claude designs every image itself and code draws it. Model-written code runs only when the author turns on *Run example code*, for a Real-data chart or an illustrative [Python chart](#charts-recipes-freehand-vega-lite-and-python). With ChatGPT signed in, GPT paints first: most illustrations, icons, metaphor, data-art and cheat-sheet openers and memes are painted by ChatGPT's own image generation from the same idea, in house looks modeled on the author's favourite ChatGPT pictures (see [Painting with ChatGPT](#painting-with-chatgpt)). Code draws everything else and is always the fallback.

| Kind | Purpose | Made by |
| --- | --- | --- |
| **hero** | Opening image and thumbnail, in one of nine [styles](#opening-images) | Claude SVG, a data-art engine, a code template with Claude's words and verified data, or the meme room (16:9) |
| **illustration** | A conceptual image or visual metaphor for a section | Claude SVG (16:9), with [library figures](#the-figure-library) where a person helps |
| **icon** | One concept icon, or a row of 2-4, anchoring a list of steps or principles | Claude SVG, an icon slide, or painted by ChatGPT (about half) |
| **diagram** | Concepts, workflows, architectures, comparisons, decision trees | One of twenty-one [code templates](#diagram-templates) Claude fills, a designed [slide](#slides-images-designed-like-a-presentation-slide), sometimes a [painted infographic](#painted-infographics-and-icons) beside them |
| **chart** | Data visualization (real numbers from the post, or labeled illustrative data) | A [chart recipe](#charts-recipes-freehand-vega-lite-and-python), freehand Vega-Lite, or Python plotting code when code may run |
| **screenshot** | The post shows what a screen looks like (an app page, settings, a chat, an editor, a terminal) | A [code, terminal or prompt card](#code-terminal-and-prompt-cards) of the post's own block, or Claude SVG: a faithful mock of that screen; **Replace** it with a real capture if you have one |
| **meme** | The closing joke | One of 29 [meme formats](#memes), drawn by code from Claude's pitch |

Each image is told what the post's other images show, so the set looks like one piece of work and no two images repeat each other. Platforms crop the thumbnail from the centre of the opening image (as wide as 5:2), so it keeps everything that matters in the middle band.

## One room for every image

The opening image, the closing meme and every image in between are made the same way (`images/service.py` hands each to its room: `OpeningRoom` in `images/opening/room.py`, `MemeMaker` in `images/memes/generate.py`, `BodyRoom` in `images/body.py`):

1. **Pitch.** Claude pitches several ideas for this spot of the post (six or more jokes for a meme, six openings across styles on Auto, four ways to show an in-body point: a diagram, a chart or an illustrated metaphor). Every pitch quotes the passage of the post it serves (`anchor`); code checks the quote is really in the post (`images/story.py`, `anchored`) and ranks a pitch with a made-up anchor last, so the picture always serves a real moment. Before pitching, code deals a few seeded **angle cards** into the prompt (`story.deal`: two moments sampled from the post, a family mix, a tone), so two runs on the same post pitch different ideas while staying on the story.
2. **Rank the pitches** (`judge.rank_pitches`, one text call). The judge scores every pitch for story fit, clarity at a glance and surprise, may veto one that is false, off-topic or cannot be drawn well, and for memes may punch up the winner's words (kept only within every slot's limit).
3. **Draw candidates.** A meme draws its best `image_candidates` (6) by code with no drawing call. The opener builds `image_builds` (3) of its pitches, one per style before a second of any (an opening meme only when it ranked first, since it is a whole writers' room); an in-body image draws `image_body_candidates` (2). With ChatGPT signed in, GPT paints most eligible slots instead (about nine in ten by default): illustrations, icons, visual-metaphor and data-art openers, cheat-sheet openers and memes in the classic, comic and caption families. A painted slot has the same number of candidates, made from the same pitches and judged the same way; a candidate is painted or drawn, never both, and code draws the same pitches when painting fails. See [Painting with ChatGPT](#painting-with-chatgpt).
4. **Judge the pictures** (`judge.judge_sheet`, one vision call). The judge sees every candidate at once, next to the author's own [reference images](#the-reference-library) when the library has a match (the original meme, the author's data-art or diagram examples), says in one sentence what each picture shows to a stranger, scores it (and its fidelity to the original format) and names one concrete fix. Its prompt adds what a strong picture of each kind on the sheet does (`judge.KIND_CRITERIA`): a diagram needs a clear hierarchy, its takeaway visible and the right density; data art must be striking at thumbnail size with the subject felt; charts, visual metaphors, illustrations and memes have their own line. A single picture is judged too (a one-candidate room, or an image that builds on another, `BodyRoom.score`), so nothing ships unscored. The opener's sheet adds one more picture, every candidate side by side at feed size (300 px wide, `base.feed_strip`), so an opener whose words or idea do not read as a thumbnail scores lower. What the judge says a picture shows becomes the **alt text** of the picture that ships (`judge.alt_from`; a meme keeps its exact words after it), written by looking at the picture rather than from the idea it was meant to be; without a judge the designer's alt stands.
5. **Refine and keep finalists.** Only the winner (`image_refine`, 1) is rebuilt with its fix, and only when it scored below `image_refine_below` (8); a picture that already works is shown as built. A refined picture is judged again against the one before its fix (`judge.rejudge`: one small vision call with the two versions, task `image refine judge`), the better one is kept with its own score, and a fix that made things worse is dropped (it stays the first Redraw's plan). The best `image_finalists` (3) are kept as **finalists** (`ProjectImage.finalists`). The card's finalist strip swaps between them with no model call (`POST /api/images/{id}/pick`); each finalist has its own file and source, so Edit, Words and Redraw work on whichever is showing. A Redraw, Remix, Edit or picked idea makes one new picture, which takes the place of the finalist on show (*Your latest version*); the other finalists stay (`ImageService._refreshed_finalists`). If the picture on show was no finalist, the strip goes.

**The judge is blind and shuffled.** No candidate is labelled with the model that made it (a painting is a "[Visual metaphor]" like a drawing, and the check on generated pictures' lettering and artifacts is worded for every candidate), candidates are shown in an order seeded from their own content (`judge.shown_order`: reproducible, but the pitch judge's favourite is no longer always read first; ties still fall back to pitch order), and the refine check (`rejudge`) is not told which version carries its own fix. Scores follow **anchored levels** (`image_judge_system.md`: 9-10 send it to a friend, 7-8 lands with one small fix, 5-6 the point must be worked out, 3-4 misses or a clear fault, 1-2 broken), replacing "most candidates are a 4 to 7", which had compressed 87% of the author's finalist scores into 5-8. Why: in the author's history the judge put a Claude drawing first in 6 of 13 mixed opener rooms while every opener runner-up the author swapped in was a GPT painting, and the judge read a maker label next to every painting.

The judge is one model setting (`image_judge`, `model:effort`, default `opus:medium`); with image routing on Auto and ChatGPT signed in, the judge runs on ChatGPT instead (see [configuration.md](configuration.md#optional-subscription-models)). Neither judge call ever fails an image: on an error, or with no judge that can see pictures (Claude Code alone), the pitch order stands. When that happens the room records why (`judge.skip_note`: no signed-in model could see the pictures, or the judge did not answer; every room, in-body images included), and the card's *About this image* says so (`ImageRoomOut.unjudged`). On the Claude subscription, Claude Code cannot be shown pictures at all, so Settings → *Optional models* warns *Your pictures are not being judged* until ChatGPT is signed in and the picture judge is not routed to Claude. *Settings → Image candidates → Max quality* restores the wide room (every pitch built, every finalist refined). Every room reads the post condensed by code (`story.condense`: every section, each paragraph's opening sentences, code blocks as one-line notes) instead of a cut-off prefix, and the meme menu names famous formats without describing their look (`build_spec` does that for a restage). Pitches are stored on the image (the opening and meme state in `ProjectImage.spec`, in-body ideas in `ProjectImage.ideas`), so the Ideas board, Redraw and *New idea* move between them without pitching again until every idea has been tried.

### On every card

Every image has the same calm action bar (`ImageCard.tsx`) and the same ideas board (`ImageRoomDialog.tsx`). The primary row is **Ideas**, **Redraw** (with the *Redraw options* caret), **Edit** and **Versions (N)** (once there is more than one picture); everything else lives in the **More** menu (`Menu` in `components/ui.tsx`: arrow keys, Home/End, Esc returns focus to the button, theme tokens only), so the row never wraps on a phone. Clicking the picture opens it full size (a lightbox). More holds *Words*, **Source** (see and edit what made the picture: [Source, Freeform and your own colours](#source-freeform-and-your-own-colours)), the chart-data switch, *Rerun code* (hands-on), *Replace*, *Builds on*, *Caption*, *Download PNG*, *Download SVG* (only when the image has an SVG source: Claude SVG, a diagram template, a slide, an SVG opener or an SVG you uploaded; `GET /api/images/{id}/svg`, `ImageOut.has_svg`), *Download PowerPoint* (a picture designed as a slide, `GET /api/images/{id}/pptx`, `ImageOut.has_pptx`), *Download chart spec* (a chart's Vega-Lite spec with its colours and fonts, `GET /api/images/{id}/source/file`), *Move up* / *Move down* and *Remove image*. Every item carries its hint as visible text, so nothing important is tooltip-only on touch screens. The notes under the picture (what the judge saw in it, which is also its alt text; why the judge picked it, what the last redraw tried, the style reference, the shape, Freeform, its own colours, the colours you asked to keep, sources) are folded into an **About this image** disclosure.

- **Remove image** (`DELETE /api/images/{id}`) takes the placeholder out of the text as an `image` revision and drops the slot; the revision keeps the image's row and slot (`removed_image`), and its files stay, so the card's Undo (or restoring that revision) brings it back exactly. The opening image and the closing meme cannot be removed. Later images that built on it stop building on it.
- **Move up / Move down** (`POST /api/images/{id}/move`, `{direction}`) moves the placeholder to the previous or next safe break (`writer/add_image.move_placeholder`: never right after a heading, another image, a lead-in or a code block that has its own picture, and never past the opening image or the meme) as an `image` revision, so Undo works. A hands-on data viz stays under its code.
- **Shape** (Redraw options, `RedrawIn.aspect`): 16:9 (default), 3:2, 1:1 or 4:5 for illustrations, diagrams, charts, screenshots and icons (`images/aspect.py`, `ProjectImage.aspect`, `ImageOut.aspects` lists the choices). The designer is told the exact canvas, a painting is asked for the closest shape, and a chart's single view is sized to it (faceted or concatenated charts keep their own layout). A diagram template is 16:9 only, so another shape draws the diagram freehand. The opening image, memes, uploads and hands-on charts keep their own shape.

- **Ideas** (the writers' room board) is the main place to steer an image. Every image but a hands-on data viz has one, even with no pitches yet. `ImageOut.room` carries `room` (opening, meme or body), `pitches`, text `slots`, `sources`, `why` and `suggested` formats. The board does two separate things, one per numbered half, and only a button that says *Draw* or *Pitch* starts a job:
  - **1. Pick an idea.** The idea **on show** first, then ideas **not drawn yet** (newest round first, best first), then ideas **drawn before** with the picture they made (click it to bring that version back, no model call). Ruled-out ideas are folded away. **Draw this idea** draws it exactly as written: no critique, no random twist (`concept`, plus `pitch_hook`; 409 when the board changed since it was opened; a picked meme is drawn by code with no model call). **Adjust** edits the idea's line, picture and (for a meme) words, then draws it (`concept_edit`; saved on the board as `edited`). **Draw next idea** draws the best idea not drawn yet without pitching (`rethink`).
  - **2. Ask for new ideas.** Everything here is something the writers' room should *consider* in one new round, and nothing runs until **Pitch new ideas**: *Ideas to riff on* (press **Riff on this** on any idea above; it only adds it here), *Directions* (Simpler, Bolder, Funnier, ...), *Formats to consider* (a "Suggested" group first; `GET /api/image-formats?room=&kind=`; the whole meme bank is open to the opening image) and *Anything else*. A line under the button says what the room will consider. `lib/imageRoom.roundRequest` turns it into one request: a single format is the round's `format` (the room pitches only in it), several are named in the `note` with the seeds and directions (`pitch: true`).
  - **Who makes it** sits on top of the board and applies to both halves (see *Choosing who makes a picture* below).
  - The board **stays open** while a round or a format runs: a spinner says what is running and the new pitches appear on the same board. Every pick and round says what it costs (a picked meme: no model call; a picked idea: one design call; a new round: a pitch call, the candidates and the judge).
  - New rounds are **added** to the board (`images/board.py`, `batch`), never swapped in, so an index you see keeps its idea. The board holds 18; when full, the oldest ideas nobody drew make room.
- **Finalists** swap the picture with no call to Claude.
- **Redraw** is one click: the same idea, drawn better ([Redraw that improves](#redraw-that-improves)). The caret beside it opens **Redraw options**: up front, quick steers and your own note, *Who makes it* and *Critique first*; under **More options** (closed unless something in it is already set, and its header names what is set) the *Experiment with…* pins (colours, cast, staging, medium), **Shape**, the **style reference** (*make it like this*: `POST`/`DELETE /api/images/{id}/reference`, `ProjectImage.reference`, `ImageOut.reference_url`; the designer and the judge see it on every later draw; it steers the look, never the content), **Freeform**, **Colors for this image** ([below](#source-freeform-and-your-own-colours)) and **Compare models**. Shape, a style reference and own colours were never set on any of 263 images in the history this was measured on, and Freeform on 6, so they wait one click away. Remix is folded into Redraw options. A steer or an edit instruction can be up to 2,000 characters.
- **Undo** appears after any new version (a redraw, edit, pick, finalist swap, restore, upload or words change) and brings back the version that was on show before (`revert`, no model call). There is one restore path: *Versions* marks the version on show (`ImageHistoryOut.current`) and every restore offers the same Undo.
- **Edit** changes the picture on show by instruction ("make the arrows orange"); the rest stays, and so do earlier edits (an edit of an edit never goes back to the original).
- **A failed change keeps your picture.** When a Redraw, Edit or idea pick fails (a usage limit, ChatGPT signed out, a design that cannot be drawn), the picture on show stays, ready to export, and the card says *Your last change could not be made* with the reason until the next draw succeeds. Only an image with nothing to show yet, or a Real-data chart (its picture must match the code above it), becomes an error.
- **Words** retypes the text of a code-drawn image (memes, opening templates; `PUT /api/images/{id}/words`) with no call to Claude. Numbers and sources cannot be changed this way. A painted meme or cheat sheet is painted again by ChatGPT with exactly the words typed. When what you type into **Edit** looks like new words (quoted text, several short lines, "should say", "punctuation": `lib/imageRoom.looksLikeNewWords`), the Edit dialog points to *Words* with an *Open Words* button: an edit asks a model, which can reword what it was given, and in one author's history about 13 meme edits only changed the words (five in a row on one meme saying "do not alter").
- **Builds on**, **Replace**, **Versions**, caption, credit and alt text: see [below](#redraw-new-idea-replace-versions).

Every action is disabled from the click on (no double jobs), says what it is doing ("Drawing: …", "Pitching new ideas…"), and shows a refused request on the card. The card also shows *Why the judge picked this one*, what the last redraw tried and whether a style reference is on.

## Opening images

The opening image sits right under the title and is also the post's thumbnail. In a feed it shows at about 300 pixels wide next to the title, so it decides whether anyone clicks. The goal is an image people assume a skilled designer made for this exact post: crisp, accurate, on-title and clickable, never generic AI filler. The code lives in `images/opening/`: `styles.py` (the only catalog), `room.py` (`OpeningRoom`), `templates.py`, `charts.py` and `canvas.py` (code templates), `facts.py` (the fact check), `specs.py` (`OpeningIdeas`, `OpeningBuild`).

| Style | What it is | Built by | Suits |
| --- | --- | --- | --- |
| **Visual metaphor** (`editorial`) | The post's core mechanism acted out as one physical scene: marketing spend as coins through a plinko board into channel buckets | Claude SVG (linted, snapped to the scheme), library figures where a person helps | every post (always in the running) |
| **Data art** (`data_art`) | Colourful art made only of data marks, shaped like the topic: a skyline whose buildings are bars, a pie chart as a wheel of colour, a time series as a sea of waves, sparkles gathering into a silhouette. Never a drawn object, a character or clip art, and it shows no numbers | A [data-art engine](#data-art-engines): Claude picks the engine and its dials, code draws three takes for the judge | every post, best for data science, ML, analytics and finance |
| **Opening meme** (`meme`) | A joke that sets up the tension the post resolves; with the closing meme it makes a *meme sandwich* | The meme room | opinion, lessons learned, listicles, joke openers; humor 3+ |
| **Cheat sheet** (`cheat_sheet`) | 4-9 numbered tiles: the steps, rules or commands a reader would save | Code template | how-to, tutorial, listicle |
| **Data story chart** (`data_chart`) | One factual chart that makes a big point | Code templates + verified data | case study, comparison, explainer, news peg, surprising number |
| **Big number** (`big_number`) | One huge sourced figure, what it means and its source | Code template + verified data | case study, opinion, lessons learned, surprising number |
| **Versus split** (`versus`) | Two columns: before and after, myth and reality, old way and new | Code template | comparison, tool review, myth-buster, contrarian |
| **Framework diagram** (`framework`) | The idea in one picture: flow, 2x2 matrix, layered stack, cycle, funnel or timeline | Code templates | explainer, how-to, tutorial |
| **The receipt** (`receipt`) | An oversized, crisp mock of the code, terminal output or prompt that proves the point | Claude SVG | hands-on, tutorial, tool review |

Choose a style per post (*Opening image* on the new-post form and in *Edit brief & settings*), or set a default per persona (*Default formula* card). **Auto** is the default. Which styles suit a post comes from the article type (chosen, or read from the brief) and the opener; `GET /api/opening-styles` returns the catalog and `suggested_by_type`. An optional note ("coins through a plinko board") goes to the room and the judge as the author's direction.

**How one is made.** On Auto, Claude pitches six concepts across at least three styles, **at least two open visual metaphors and one data art**, so imaginative ideas always compete with literal ones (a pitch that misses the mix is sent back once); with a style chosen it pitches four in that style. The room is told the styles of the author's last three openings. Data styles research the winning claim's numbers with web search (`opening_max_searches`, default 4). Code-drawn styles get their words and data from Claude (`OpeningBuild`) and are laid out in code. An opening meme goes to the meme room with the winning premise as its brief. A build that fails validation is retried once with the problems quoted. A concept that cannot be built (no verifiable numbers, a drawing that fails twice) gives way to the next best one, up to three; the last resort is a visual metaphor, and the card says which style was tried first (`fallback_from`).

**Data art is built only from data marks.** The rule: shapes are made of points, sparkles, bars, lines, waves and slices; a recognizable silhouette made of those marks is welcome (a skyline of bars, a face traced in sparkles); a drawn object, a character, an icon or clip art is not. It is kept in five places: the pitching prompt (`opening_ideas.md`, with a topic-to-engine table), a check on the pitch (`room.literal_objects`: an object is fine only when the same sentence builds it from marks, and icons, logos, clip art, cartoons, people and hands never are; a pitch that fails is sent back once), the engines themselves (they can draw nothing but marks), the painter's brief (the `glow` look) and the judge (`KIND_CRITERIA["data_art"]`, which also marks down a muddy or one-hue piece). A data-art pitch names its `engine` (`OpeningConcept.engine`), so the pitch and the build agree.

### Facts

A data opener prints only numbers it can stand behind (`facts.check`):

- Every number in the data, the big number and the words must appear in the research, a citation's quoted text or the post itself, allowing for rounding and forms like 1,234 / 1.2k / 12% / $3.4M. Years are dates, not claims.
- A waterfall's steps may be the difference between two found numbers; words never get that allowance.
- Every source URL must be one the research cited (or empty for "This post"). The source line is printed on the image and added to the caption.

If nothing verifiable is found, the next best idea is used: data openers are never "illustrative".

### Templates

Code-drawn opening styles share one 1600x900 canvas (`canvas.py`). Shapes are SVG written by code and rendered by resvg; every string is fitted to its box with Pillow in the bundled fonts (parallel texts share one size), so text is crisp and never overflows. Everything that matters stays inside the centre 1600x640 band, which every platform's thumbnail crop keeps (tested). A brand kit palette recolours the templates (`theme_for`).

| Style | Templates |
| --- | --- |
| Cheat sheet | `cheat_grid` (4-9 numbered tiles) |
| Versus split | `versus` (2-5 matched rows) |
| Big number | `big_number` |
| Framework diagram | `flow`, `matrix_2x2`, `stack`, `cycle`, `funnel`, `timeline` |
| Data story chart | `line_annotated`, `slope`, `dumbbell`, `waterfall`, `tornado`, `ranked_bar`, `heatmap`, `spider` |

Opening charts are drawn by code too (not Vega-Lite), so scales, labels and colours are consistent at thumbnail size.

### Data-art engines

`images/art/` holds deterministic generative engines that Claude only parameterizes: it picks one of `ENGINES` and fills a `DataArtSpec` (`prompts/opening_build_art.md`); `render_art` draws it as layered SVG (glows, depth of field, gradients). The same spec and scheme always give the same picture, the focal structure sits in the crop band, and the credit names provider `claude-art`. An edit changes the spec, not freehand SVG.

Six engines are **topic-shaped** (`art.TOPIC`): their marks are a kind of chart or a silhouette, so the piece hints at what the post is about. They come first in every menu.

| Engine | The picture | Suits |
| --- | --- | --- |
| `bar_city` | A skyline at night whose buildings are the bars of a bar chart, in three layers of depth, mirrored in water; the accent is one tower with a beacon | rankings, comparisons, benchmarks, growth |
| `color_wheel` | A pie chart as a wheel of every colour, each slice a fan of slivers; the accent pulls the biggest slice out | shares, segments, categories, cycles |
| `wave_field` | A time series as a sea of layered ridgelines, cool far away and hot in front; the accent is one rogue wave | trends, forecasting, seasonality, drift |
| `constellation` | Streams of sparkles gathering into a silhouette traced only in points and fine lines (`shape`) | AI, ideas, search, trade-offs, anything with a clear emblem |
| `scatter_bloom` | A scatter plot in bloom: clusters of points, each its own colour; the accent is one ringed outlier | clustering, embeddings, segmentation, anomalies |
| `flow_map` | One source branching again and again into many ends as ribbons of threads; the accent lights one route | pipelines, agents, decision paths, lineage |

The others draw structure with no topic shape: `fan_streams`, `fluid_ribbons`, `radial_digits`, `particle_wave`, `glow_candles`, and `network_mesh` (the weaker one, listed last). `rings` was reworked into `color_wheel`; a stored piece that names it still draws (`art.LEGACY_ENGINES`).

**Silhouettes** (`images/art/masks.py`): `robot_face`, `brain`, `rocket`, `magnifier`, `tree`, `balance`, `funnel`, `globe`, `lightbulb`, `heart`. A mask is geometry only (closed outlines, inner strokes, hot spots) inside a unit square. The `constellation` engine samples it into points (`edge_points`, `stroke_points`, `fill_points`) and draws only those marks, never the outline as an icon. A piece whose spec names no shape takes the one its concept's words name (`masks.for_text`). Add a mask as a function that returns a `Mask` and list it in `MASKS`.

**Colour** (`canvas.ArtPalette`): data art is rich in colour on purpose. A piece uses its scheme's whole ramp plus a partner ramp (`Scheme.partner`: viridis beside inferno or magma, inferno beside viridis) and an accent that is the partner colour furthest from everything the main ramp shows, so the focal element truly contrasts. `hue()` walks up one ramp and down the other, which makes a full colour wheel out of the house palettes. The `colour` dial picks the treatment: `auto`/`duo` (two families), `turbo` (a loud full spectrum), `plasma` (violet, pink and yellow beside green) or `ramp` (the post's one family). `plasma` and `turbo` are in `palettes.ART_RAMPS` and exist **only for data art**: they are not schemes, so the rotation, charts, diagrams and SVG snapping never use them (tested). A brand palette always stays alone (`ramp`).

The dials (`DataArtSpec`): `engine`, `shape` (a silhouette, `constellation` only), `colour`, `seed`, `density`, `energy`, `focus` (wide: 0 puts the focal structure near the left edge, 1 near the right), `inputs`/`outputs` (real counts from the post; each engine line says what it counts: slices, series, clusters, branches, bundles, vortices, arms, strands, hubs, rings), `background` (`dark` or `light`, both real options), and two that make a piece read at thumbnail size:

- `accent` (default 0.4): one element that breaks the pattern in the contrast colour at the focus. Every engine draws it its own way: a tower with a beacon (`bar_city`), a slice pulled out of the wheel (`color_wheel`), a rogue wave (`wave_field`), the silhouette's hot spots (`constellation`), a ringed outlier (`scatter_bloom`), one lit route (`flow_map`), one strand carried across the field (`fan_streams`), the ribbon nearest the main vortex (`fluid_ribbons`), a few whole rays (`radial_digits`), a spike in one wave (`particle_wave`), a breakout run of candles (`glow_candles`), a lit path (`network_mesh`).
- `contrast` (default 0.5): how hard the focus stands out; code lays a spotlight over the finished piece (`canvas.spotlight`) that lights the focus and lets the edges fall into the background.

**Three takes, one call.** When the opening room builds a data-art concept for the judge, the one model call sets the dials and code draws three takes of them (`art.variants`, `room.ART_VARIANTS`): the spec as given, another seed with the focus mirrored, and another seed in the other colour treatment (on the other surface when the spec named one). The picture judge sees all three as candidates and the best one stands; the finalists show each concept's best take first. A redraw, an edit and a judge's fix draw one take.

The prompt describes each engine's look, the dials that matter for it and a striking setting, has a topic-to-engine table, calibrates every dial and shows four worked specs. A judge's fix or a redraw critique ("too busy", "nothing stands out", "too dark") is turned into dial targets by code first (`art/tune.py`: `dial_changes`, worded into the prompt by `describe`, and `enforce` moves a dial the new spec left behind when the engine stayed). Alt text says what the piece is of (the concept's takeaway) and, once judged, what it reads as (`room.art_alt`).

### Meme sandwich

Choosing **Opening meme** (or Auto picking one) opens the post with a meme as well as closing with one. The opening meme is pitched as an opener (`MemeContext.position="opening"`): it sets up the tension, works for someone who has not read the post, and saves the payoff. The closing meme is told about it, so it uses a different format family, never repeats the joke, and ideally pays it off as a bookend. It does not wait for the finished opener: the opening room announces right after ranking its pitches whether its top pitch is a meme, and with what premise (`images/signals.py`, `OpeningDecision`), and the closer starts from there while the opener is still drawn, judged and refined. When the opening cannot be a meme (`ImageService.opening_may_be_meme`) the closer does not wait at all. The decision is always released when the opener ends (failure, upload, edit), and then the closer reads the saved opening image as before. If the opener's meme cannot be built and it falls back to another concept, the closer may still bookend a meme that never came; that rare mismatch is accepted for the time it saves. Memes are rarely 16:9, so an opening meme's thumbnail is padded instead of cropped (`thumbnail_fit: contain`).

## In-body images

`BodyRoom` (`images/body.py`, prompt `prompts/image_ideas.md`) pitches a few different ways to show a spot of the post. A slot's kind limits the options (`KIND_OPTIONS`: a diagram may become a chart or an illustrated metaphor; a screenshot stays a screenshot and an icon an icon). The best `image_body_candidates` are drawn, judged as pictures against the author's reference diagrams, the best is refined with its fix, and the finalists are kept. An image that builds on another, or a redraw of the idea on show, is drawn straight from its brief (a fresh builds-on image is still judged, for its score, fix and alt text).

For each draw Claude reads the text around the image, the author's *Images & Captions* guidance from the voice profile and the post's brand kit, then returns a structured design: SVG markup, a chart spec or a filled diagram template, plus alt text and a caption in the author's caption style (`prompts/image_system.md`).

A code-drawn **illustration** may carry up to four short teaching callouts (1-4 words each, on a pill or beside a leader line that touches what it names) when naming the parts makes the idea land; it never carries a headline or a sentence. A painted illustration still has no words in the picture.

### What the picture has to deliver

The planner writes each image's brief before the text exists, so the brief is a guess at what the section will say. Once the draft is written, one batched low-effort call (`images/briefs.py`, `ImageBriefs`, `prompts/image_briefs.md`, `Settings.effort_image_briefs`, task `image briefs`) reads every in-body slot where it sits in the finished post (the opening image and closing meme start drawing while it runs; only in-body images wait for it) and says:

| Field | What it is |
| --- | --- |
| `claim` | The one thing a reader should understand from the picture alone, as a full sentence that states a point |
| `parts` | The 2-8 named things the picture must show, in the post's own words and order |
| `relation` | How the parts relate: `sequence`, `hierarchy`, `comparison`, `cause`, `decision`, `cycle`, `tradeoff`, `composition`, `quantity`, `breakdown` (what one total is made of, or a population narrowing into subsets), `flow` (amounts moving from sources to destinations), `system` (components and how data or requests move between them) or `interaction` (who calls whom, in order) |
| `anchor` | The passage it serves, copied from the post (a made-up one is dropped, like a pitch's anchor) |

It is stored on `ProjectImage.brief_detail` with the brief it was read for, so a brief the author rewrites later is never contradicted by an old claim (`briefs.detail_for`). The call never fails a post: on an error the planned briefs stand, as before. *Add image* gets the same fields from its own placement call (no extra call). The opening image, the closing meme and Real-data charts have their own rooms and get none.

Every step of the room then works from it:

- **Pitch** (`image_ideas.md`): the room is told the claim, the parts and the relation, and which diagram templates were built for that relation.
- **The relation picks the template** (`briefs.RELATION_TEMPLATES`, `body.settle_templates`): a diagram idea that named no template takes the first one built for the relation that no other idea uses, and a slot drawn straight from its brief uses the relation's first template. With no relation, or none left, the idea is [designed as a slide](#slides-images-designed-like-a-presentation-slide) (drawn freehand only in Freeform).
- **Candidates differ** (`body.spread`): the ideas drawn are one of each kind and template before a second of any, so the judge compares a tree with a table or a diagram with a chart, not one diagram twice.
- **The judge's verdict stays with each idea** (`panel` on every in-body concept, like the opener and meme boards): the Ideas board shows each pitch's score and the judge's note, and a pitch the judge vetoed (false, off-topic, or not drawable well in its kind) is marked *Ruled out*. A ruled-out idea is never drawn while another remains: not as a second candidate for variety (`body.candidates`; spreading over every idea used to reach for a vetoed one just because its shape was new), not by *Draw next idea*, not as the weak winner's swap.
- **Two layouts from one fill** (`diagrams.variants`, `BodyRoom.with_layouts`): a filled pipeline or timeline is also drawn as a list, a funnel with numbers or a treemap of up to seven parts as radial bars, a subset as a funnel, a layer stack as nested rings. Code draws the second layout from the same fill with no model call, and both are judged; the finalist strip says which layout each is.
- **Judge** (`judge.py`): pitches for a diagram or chart are ranked on story fit 0.5, clarity 0.4, surprise 0.1 (every other pitch keeps 0.4 / 0.35 / 0.25). The picture judge scores `concept_fit` (does what the picture reads as deliver the claim?), which is 40% of the total for a diagram, illustration or chart. A winner whose `concept_fit` is below 7 is always rebuilt with the judge's fix, whatever its overall score, and the second look keeps the rebuilt picture only if it is better. A diagram is judged first on whether it is the right structure for the idea and whether a skim reader learns the point from the picture alone. An image with no stored claim is judged against its planned purpose.

### Diagram templates

`images/diagrams/` draws diagrams in code, in the clean style of the author's own diagrams. A diagram idea names a `template`; Claude fills a typed `DiagramDesign` (`prompts/image_diagram.md`) and code lays it out and fits the text, in the post's scheme (provider `claude-diagram`). An edit changes the filled spec. A diagram idea with no template is [designed as a slide](#slides-images-designed-like-a-presentation-slide); freehand Claude SVG remains for Freeform and for a diagram that builds on another image.

| Template | Shows (relation) | Holds |
| --- | --- | --- |
| `pipeline` | sequence, cause | 3-8 steps; 7-8 (or `layout: list`) are drawn as a numbered list |
| `timeline` | sequence | 3-8 events; 8 (or `layout: list`) are drawn as a dated list |
| `swimlane` | sequence, with who does each step | 2-4 lanes, 3-6 steps |
| `layer_stack` | hierarchy | 3-6 layers |
| `nested_rings` | hierarchy, composition | 2-6 rings |
| `hub_spoke` | composition | a hub and 3-8 spokes |
| `venn` | composition | 2-3 sets and their overlap |
| `comparison_table` | comparison | 2-4 options on 2-6 criteria, optional winner; `yes`/`no` cells become check and cross badges |
| `before_after` | comparison, cause, tradeoff | two sides of 2-5 matching points and what changed |
| `winner_card` | comparison | 3-5 options, one wins |
| `decision_tree` | decision | one question, 2-3 answers, each an outcome or one follow-up question (up to 6 outcomes) |
| `matrix_2x2` | tradeoff, decision | two axes, four quadrants, up to 8 points |
| `cycle` | cycle | 3-6 steps around a ring, what the loop is in the middle |
| `funnel` | quantity, sequence, breakdown, flow | 3-6 stages, with or without numbers (with numbers: the share kept at each stage, the biggest drop called out) |
| `radial_bars` | quantity | 3-7 values |
| `treemap` | breakdown, quantity, composition | 3-10 parts of one total; each cell's area is its share, small parts are numbered in a key under the map |
| `subset` | breakdown | 3-6 steps, each a subset of the last (nested squares; the share kept of the step before and of the start; the biggest cut called out) |
| `sankey` | flow | 3-12 nodes in 2-3 columns, 2-12 flows between neighbouring columns; bands as wide as their values, optional column headers |
| `architecture` | system | 2-4 zones left to right, 1-5 components each, up to 10 links; a `highlight_path` of component ids is drawn solid and numbered |
| `flowchart` | sequence, decision, cycle | 3-10 nodes (`step`, `decision`, `start`, `end`) and up to 14 edges; loops run around the outside; left to right up to five layers, else top down (the other direction is a free second layout) |
| `sequence_diagram` | interaction | 2-5 actors with lifelines, 3-10 numbered messages top to bottom (actors by index or label); replies dashed, a message to itself a small loop |

`decision_tree`, `before_after`, `cycle`, `comparison_table`, `funnel` and `swimlane` live in `images/diagrams/flows.py` with the list layouts; `architecture`, `flowchart` and `sequence_diagram` (laid out in code: zones and elbow connectors, longest-path layers with barycentre ordering, lifelines) live in `images/diagrams/systems.py`, whose `*_layout` functions are pure and tested; the value diagrams `treemap`, `subset` and `sankey` live in `images/diagrams/values.py` with their pure geometry (`treemap_cells`, `subset_sides`, `sankey_layout`, tested on their own: cells tile the map by value, squares nest and never grow, bands are as wide as their values); the first nine are in `templates.py`, which also holds the catalog. A board is 1400 px wide; a template whose height follows its content (a table's rows, a swimlane's lanes, a list's steps, a tree with a second question) says so through `Template.height_of`, read with `Template.height_for(spec)`. `Template.fits` names the relations a template shows, and the menu Claude reads prints them (`Shows: ...`).

Each template's catalog entry says when to use it and what it looks like (`Template.looks`), and the prompt asks for a rich fill: 4-6 items with parallel labels and a specific note each, a `highlight` always set, and a one-line `takeaway` (a full claim, not a label), with worked good and weak fills. Two optional fields draw more: `takeaway` grows the board by `TAKEAWAY_H` and sits under the drawing in a tinted band (`board.takeaway_band`), and `edge_labels` put words on a pipeline's arrows or a hub's spokes (what moves, how often). Everything is fitted with Pillow like the rest of the text.

**Icons.** Items, steps, spokes, layers, lane steps, events, components, flowchart nodes and actors take an optional `icon`: a name from the slide icon set (`images/slides/icons.py`, about 130 generic line icons on a 24 px grid; no brand marks, creatures or faces), drawn with `Board.icon(name, box, color)`. An unknown name is skipped, and an item with no icon is drawn exactly as before. Look at the set with `scripts/slide_gallery.py --icons`.

### Slides: images designed like a presentation slide

Claude designs a strong presentation slide, so a diagram, icon or chart can be **designed as one slide** and turned into the picture (`images/slides/`, provider `claude-slide`, prompts `image_slide_system.md` in the cached system block and `image_slide.md` per call). Claude places a handful of elements (`SlideSpec`: `text`, `shape`, `icon`, `connector`, `bar`) as boxes on a fixed canvas (`16:9`, `3:2`, `1:1`, `4:5`, or `banner` for a row of icons) and writes the words. Code owns everything else:

- **Color by role** (`slides/render.py`): the one `focus` element in the scheme's strong colour, everything else in tints and neutrals of the same scheme, so a slide never becomes a rainbow of boxes. Bars share one scale; words on the strong colour turn white.
- **Type** from the diagram board (`diagrams/board.Board`): every string fitted to its box in the bundled Inter, never overflowing.
- **Icons** from a hand-drawn line set (`slides/icons.py`, 62 icons on a 24 grid: data stack, people, outcomes, time, money; no creatures, mascots or brand marks). See them with `scripts/slide_gallery.py --icons`.
- **An editable PowerPoint file** of the same slide (`slides/deck.py`, python-pptx): real shapes, connectors with arrowheads and text boxes named after the element ids, text at the size it was fitted to, icons as pictures, the post's colours, and nothing else (no title placeholder, footer, slide number or notes). **More → Download PowerPoint** (`GET /api/images/{id}/pptx`, `ImageOut.has_pptx`); *Download SVG* works too.

**The anti-slop check** (`slides/slop.py`) runs for free before anything is judged. `clean` removes what code can remove on its own: footers, page and slide numbers (only in the header or footer strip, so a big number survives), `Source:` lines, copyright and "confidential" text, a title or footer band across the edge, emoji, unknown icons, dangling connectors, boxes off the canvas. `problems` names what the designer must fix, and each finding goes back as one targeted repair (`base.draw_with_retry`); the last attempt is drawn as it is:

| Tell | The check |
| --- | --- |
| Too much text | about 42 words on a wide slide (34 square, 24 banner, 18 for an icon image), at most 9 pieces of text, per-role word caps (label 6, body 16, headline 12) |
| Text crammed into boxes | a string that had to shrink below its role's floor (label 24 px, body 22 px at 1600 wide) |
| No whitespace | shapes and words cover more than 52% of the canvas, or anything within 4% of an edge |
| Template look | four or more identical cards full of text; four labels starting with the same word; more than six icons |
| No hierarchy | nothing marked `focus` on a slide of four or more elements, or more than two focus elements |
| Collisions | two elements partly overlapping (one wholly inside another is fine) |
| Engineered language | bullet lists, exclamation marks, three-beat slogans ("Faster. Cheaper. Better."), "not just X, but Y", "it isn't X, it's Y", stock phrases ("key takeaways", "the future of"), colon titles, a topic headline ("Overview"), Title Case sentences, buzzwords (leverage, seamless, unlock, empower, elevate, harness, transformative...; a word the post itself uses is the author's, not a buzzword) |

The judge adds the slide criteria (`judge.KIND_CRITERIA["slide"]`, via `body.slide_kinds`) to any sheet with a slide on it, and the finalist label says *designed as a slide*. An author's Edit (`BodyRoom.edit_slide`, task `slide edit`), a hand-edited Source (`slide`, JSON, no model call) and Freeform are checked only for collisions, so what the author asked for is drawn as asked.

**Named layouts** (`slides/archetypes.py`): free placement stays available, but a slide may instead use one of seven layouts a presentation designer reaches for: `key_points` (a summary of 3-4 points, one featured in a large strong-coloured card and the rest as quieter rows), `big_number` (one number, optional bars), `stat_trio` (three figures, the focus largest), `old_vs_new` (the old way small and grey against the new way large, 2-3 matching points and an arrow naming what changed), `quote_takeaway` (a quote from the post with what to do about it), `roadmap` (3-5 chevrons, a timeline on tall canvases, one focus step) and `icon_row` (2-4 icons, banner by default). Claude fills only the words, icons and numbers (`SlideFillDesign`: a `fill` discriminated on `layout`, prompt `image_slide_fill.md` with `$layout` and `$layout_guide` = `archetypes.guide(id)`); `archetypes.to_spec(fill, canvas)` places every box in code (pure; text boxes are sized by measuring the words, so type keeps its role's size, quieter items a step smaller) and returns an ordinary `SlideSpec`, so drawing, the slop check, the PowerPoint file, Edit and Source work unchanged. Element ids name what they hold (`p2_label`, `stat1_number`) so slop findings read against the fill. A layout keeps to nine pieces of text by rule (a roadmap keeps the notes nearest the focus, four bars write their values into their labels, `old_vs_new` drops the headline with three pairs and a change label). `slop.problems(..., archetype=id)` skips the identical-card and coverage checks only for `slop.SIZED_LAYOUTS` (`key_points`, `stat_trio`, `roadmap`, `icon_row`), whose placement guarantees size variety; every other check applies. See them with `uv run python scripts/slide_gallery.py --layouts --canvases 16:9 1:1 4:5`.

How a slide is chosen: a pitch sets `template: "slide"` (the pitch prompt offers it for `diagram`, `icon` and `chart` slots, `body.templates_line`), a diagram idea with no template left becomes one (`settle_templates`, `body.as_slide`), and **Redraw options → Ways to draw it → Designed slide** (`RedrawIn.format = "slide"`, `api/image_room.SLIDE_LABEL`) draws the idea on show as a slide with one call. A chart slide's numbers follow the usual rule: the post's own, or `data_is_illustrative` and the Illustrative-data caption. Look at the samples with `uv run python scripts/slide_gallery.py` (each also written as a `.pptx`).

### Roundup posts and the exact form

Some posts walk through a set of visuals: *Top 10 data visualizations*, *7 bar chart types every analyst should know*, *5 ways to plot a distribution*. Each example needs its own picture, and it must be the chart or diagram the text names.

- **Detected from the brief, for free** (`writer/roundup.py`, `detect`): a number from 3 to 20 (digits or words) next to a visual noun ("10 bar chart types", "seven diagrams"), "N ways to plot/chart/visualize", or an outline with three or more bullets that each name a chart, plot or diagram type. `dials.resolve` then raises the automatic image count to the number of examples plus the opening and closing images (`roundup.image_count`, at most 22) and says why (`ResolvedDials.image_count_reason`, shown on the post as *Images: …*). An image count the author chose always wins.
- **The planner names the examples** (`ArticlePlan.visual_examples`, `$visual_examples_guide` in `plan.md`) and gives each example its own slot right after its text, with `ImageSlot.form` set to the exact visual ("Lollipop chart", "Sankey diagram"). The pipeline raises the count again when the planner found more examples than the brief said (`roundup.count_for_plan`), and `normalize_slots` never drops a slot with a form.
- **Real or illustrative**: a roundup of chart types on a data topic counts as hands-on when *Run example code* is on, so each example gets its code and a Real-data chart (`hands_on_decision(chart_roundup=)`; the cap of extra real-data slots grows to the number of examples). Otherwise every example is an Illustrative chart.
- **The exact form wins everywhere.** `ProjectImage.form` (also read from the finished text by the briefs call, `SlotBrief.form`, for any slot whose text names a specific visual) tells the pitch room that every idea *is* that form and varies only the data, story and emphasis (`briefs.form_line`); a diagram template or chart recipe is used only when it *is* that form (`body.form_template`, `chart_template`), else the idea is drawn freely; the visual mix leaves the slot alone; and the judge is asked whether the picture is that form, drawn well.

### The visual mix across a post

After the briefs are read, `images/mix.py` gives each in-body slot without a form a **suggested shape** (`ProjectImage.planned_shape`: a family `diagram|chart|slide|illustration|icon|card`, optionally with a template, chart type or slide layout, such as `diagram:decision_tree` or `slide:key_points`). Code picks it with no model call (`pipeline.plan_visual_mix`, seeded): fit to the slot's relation first, then variety (no two neighbours of the same family, no template twice, not too many slides or word-free illustrations), a chart when the post has numbers, and the author's `shape:` priorities. It is a suggestion: the pitch prompt gets it as `$mix` with what the sibling images already are, and says to ignore it when the passage needs something else; `body.mixed_order` only moves a matching idea up to second place among the top three. The planner itself is shown the whole menu of what each kind can become (`plan.md`).

### Charts: recipes, freehand Vega-Lite and Python

A chart can be made three ways, and the idea says which (`BodyIdea.template`):

| Way | When | How |
| --- | --- | --- |
| **Chart recipe** (`images/charts/`) | The chart is one of twelve well-known forms: `ranked_bar`, `lollipop`, `line_annotated`, `slope`, `dumbbell`, `stacked_100`, `diverging`, `small_multiples`, `heatmap`, `bullet`, `waterfall`, `waffle` | Claude fills only the data, highlight and annotation (`ChartRecipe`, task `chart recipe`, prompt `image_chart_recipe.md`); code builds polished Vega-Lite with `usermeta.recipe` (`charts.build`). The provider stays `vega-lite`, so recolor, Source, the kit's CSVs, builds-on and the data switch all work. Edit refills the recipe (`chart recipe edit`); a hand edit in Source turns it into a freehand chart |
| **Freehand Vega-Lite** | Any other chart, and always the fallback | Claude writes the spec, guided by the craft notes in `image_system.md` (a muted layer plus a highlight layer, direct labels, a claim title, transforms for waterfalls and shares, no legend or dual axes) |
| **Python chart** (`images/pychart.py`, provider `python-chart`, `chart:python`) | Forms Vega-Lite does badly (Sankey, treemap, ridgeline, UpSet, chord, network, violin, sunburst, calendar heatmap), and only while *Run example code* is on | Claude writes a short script with synthetic data from a fixed seed (`prompts/image_chart_code.md`); it is checked (`codecheck.problems` plus `pychart.data_problems`: no files, URLs or datasets) and run through the same guarded sandbox as a Real-data chart, but it is **not** put in the post. It is always an Illustrative chart. Source shows the script; editing it reruns it with no model call, and a new scheme or canvas reruns the same code |

*Redraw options → Ways to draw it* lists every recipe as **Chart types** (`chart:<recipe>`, and `chart:python` when code may run), every diagram template as **Diagram templates** (`diagram:<id>`) and every slide layout as **Slide layouts** (`slide:<layout>`), next to the meme formats in Image studio.

Look at every recipe in every scheme with `uv run python scripts/chart_gallery.py`.

### Code, terminal and prompt cards

A `screenshot` slot whose text has a code block nearby can be drawn as a **card** (`images/cards/`, provider `claude-card`, `template` `code_card|terminal_card|prompt_card`): the post's own code, shell session or LLM prompt in a polished window, syntax-coloured in the post's scheme (Pygments), with highlighted lines and 1-3 numbered callouts. Claude picks the block, the lines and the callouts (`CardDesign`, `prompts/image_card.md`); `cards.problems` proves every line is the post's own, and a fill that invents lines gets one repair and then falls back to a plain card of the block (`cards.from_block`, no model call). Source edits the card's JSON (checked against the post the same way), Edit refills it, and recolor works for free. A screenshot with no nearby block is still a drawn mock of the screen. Look at the samples with `uv run python scripts/card_gallery.py`.

### Painted infographics and icons

With ChatGPT signed in, a share of in-body diagrams (`images.infographic_share`, 0.35) also get **one painted infographic** of their best idea, judged beside the code-drawn candidates: the parts and the claim are quoted as its only words, in the `infographic` house look (`raster.LOOKS`), and the judge checks the lettering. A painting whose words came out wrong never ranks above a drawing. Never for a diagram that prints numbers (a value diagram), a slot with an exact form, an image that builds on another, or a chart. Icons have their own share (`images.icon_share`, 0.5), so about half of a post's icons are code-drawn rows of labelled icons or icon slides, and the rest are painted.

### When the best picture is weak

The sheet judge also scores **`teaches`**: what a skimmer learns from the picture that the paragraph alone does not give them (blended in with polish and `concept_fit` for diagrams, illustrations and charts). When the best picture still scores below `escalate_below` (6.5 at lean quality, 7.5 at max), polishing it again rarely saves it, so the room draws the best untried idea of a **different kind of picture** once (another kind or template; `BodyRoom.escalate`) and keeps it only if the before/after judge prefers it. Never for an exact form or an image that builds on another.

**Steering.** Image studio's Priorities gain **Picture types** (`shape:diagram`, `shape:chart`, `shape:slide`, a template such as `shape:diagram:flowchart` or a layout such as `shape:slide:key_points`), weighed by the visual mix, and **Who makes it** (`maker:paint`, `maker:python`, `maker:recipe`): avoiding a maker rules it out for the post (an author's explicit *Who makes it* choice for one image still wins).

### The figure library

`images/figures/` is a small library of polished figures that Claude-authored SVG places with `<use href="#fig-...">`, so people in illustrations and visual metaphors are never freehand:

- Styles: `bean` (flat rounded people for editorial scenes), `line` (line-art people with expressive faces, outfits and hair, for memes) and `dog` (a four-legged cartoon dog in a natural fur colour with a floppy ear, snout, collar and tail; it stands on four legs for standing, walking, pointing and looking back, and sits up with its front paws free for the poses that need a paw). Older designs that name the retired `ghost` or `robot` styles still draw: those ids are read as the `bean` figure in the same pose (`figures.LEGACY_STYLES`).
- Nineteen poses (`figures/poses.py`): standing, pointing, looking back, sweating, flashlight, at a laptop, shrug, arms crossed, nope, yep, walking, and the ones a meme needs to be acted out: `sitting` (on a stool the figure brings with it), `sitting_at_table` (forearms on a small table; the `table` anchor is its top), `floating`, `reaching`, `facepalm`, `holding`, `presenting` and `arms_up`. The dog really sits up for the seated and paw poses.
- Twenty-three expressions (`figures/faces.py`), each its own drawing: besides the basics, `blank_stare`, `frozen_smile` (teeth, wide eyes, sweat), `glare`, `hopeful`, `deadpan`, `unbothered` (the "this is fine" face), `puzzled`, `worried`, `thinking`, `glad`, `love` and `cool` (sunglasses). The dog's eyes and mouth follow the expression too.
- **Worn and held** (`figures/extras.py`), on people and dogs alike. Accessories: `sunglasses`, `glasses`, `bowler`, `party_hat`, `crown`, `bow`, `scarf`, `hood`, `beard`, `space_suit` (suit and bubble helmet). Props in the front hand: `mug`, `sign`, `phone`, `cloth`. A dog wears an outfit as a knitted coat.
- **Framing**: `crop` `bust` (head and shoulders) or `waist` (waist up) makes the symbol's viewBox that part of the figure, so a panel can hold a close-up (the rest of the body hangs below for the panel to clip); `gaze` `front` looks at the camera; `view` `three_quarter` turns a line figure's body the way it faces; `bare` leaves out the figure's own stool, table and ground shadow so a scene can seat it on its own furniture.
- A figure id reads `fig-<style>-<pose>[-<expression>][-<outfit>][-<hair>][-<accessory>][-<prop>][-<crop>][-front][-turned][-bare][-left][-<tag>]`; `catalog_text` is the menu a drawing prompt reads, and `inject` adds the symbols after lint, so the figures keep their natural colours while the rest is snapped to the scheme.

**How memes act with it.** `memes/cast.py` maps the meme vocabulary one to one onto these figures: every cast expression and pose has its own drawing (they used to share a handful), and `cast.draw` draws all of a pick (expression, pose, accessory, prop, close-up, gaze). `ROLE_LOOKS` dresses a role like the original meme's character (outfit, hair, shirt, skin), each role's default accessory lives in `stagings.ROLES` (the bowler of *This is fine*, the beard of *Nope / Yep*, the scarf of the four-step plan, the glasses of *Is this a...?*, the space suits of *Always has been*), and a dog cast in a role keeps the role's colours as its coat and wears the same accessory. Each classic in `memes/stagings.py` copies the original's composition and camera: close-ups for *Right? Right?*, *Nope / Yep*, *Panik / Kalm* and the bell curve's portraits, a thigh-up trio for *Distracted*, a seated debater behind a folding table for *Change my mind*, the dog in its armchair beside the round table and mug for *This is fine*, two suited astronauts over the Earth for *Always has been*. Backdrops are code (`images/kit/props.py`: `lakeside`, `campus`, `warehouse`, `lair`, `earth`, the armchair and round table, next to the older ones) or, with the Cartoon Character Kit on the machine, its painted tiles.

**Restaging by beat.** A classic's beats are listed in `stagings.BEATS` (one per panel or moment, with who is in it and how they act). An *Edit* or a judge's fix (`MemeStagingEdit`, `prompts/meme_restage.md`) may change a role's `pose`, `expression`, `accessory` and `prop`: a `CastPick` with `beat` 0 recasts the role for the whole meme, one with `beat` N changes only that beat ("in the last panel she holds a phone"). `stagings.cast_overrides` turns the picks into what the stagings read, and `pin_beats` spreads a whole-meme change of expression or pose over every beat, so "make the dog look worried" works without naming one. Words, the layout and the camera stay the format's.

**Who plays the characters** (`images/casting.py`, code rolls, not the model): in code-drawn images, people about 75% of the time and dogs 25%, one kind per meme, re-rolled on each redraw. The figure library draws only people and dogs: no ghosts, robots, mascots or other creatures, even if a visual style or brand motif mentions one. Paintings have a wider house cast (mostly people, now and then a dog, cat or robot; see [Painting with ChatGPT](#painting-with-chatgpt)). The author can ask for people or dogs (a *Redraw options* cast pin, an image note that names them, or a `cast:` preference in Priorities); an older ghost or robot ask is ignored. A random redraw cast twist follows the same 75/25 split (`remix.RANDOM_CAST`). Real people's likenesses and other creators' characters are never drawn. `tests/unit/test_casting.py` checks that no prompt, figure menu, code-drawn meme format brief or cast tweak offers a ghost or robot, and that no painting look or paint-only format offers a ghost unasked.

## Real data or illustrative data

A chart in a post is one of two kinds, and every place in the app uses the same two names:

| | **Real-data chart** | **Illustrative chart** |
| --- | --- | --- |
| What it is | The picture a Python example in the post draws from a real public dataset | A chart drawn from made-up values that show the idea exactly |
| How it is made | The code block right above the image runs on this computer (`hands_on_viz`, `images/handson.py`); needs **Settings → Run example code** | Claude writes a Vega-Lite spec and code draws it (`chart`, `images/body.py`); no code runs |
| Why use it | Readers can run the code and get the same chart: best for how-tos, tutorials and posts that analyze a dataset | Shows the shape of an idea without a dataset: the right default everywhere else, never a fallback |
| Badge on the card | **Real data** | **Illustrative** (the picture also says so in its subtitle) |
| Caption in exports | "Drawn from real data by the code above" | "Illustrative data" |

An illustrative chart never names a dataset, library or source for its numbers (`images/body.clean_chart_caption` strips such claims; the prompt forbids them). Other images with numbers get their own badge: **Post’s numbers** (a chart of the numbers the post itself gives), **Sourced data** (an opening chart or big number whose researched numbers were checked), **Joke data** (a meme's chart) and **Illustrative** on a radial-bars diagram whose values are not in the post.

Where a chart's numbers come from is stored on the image (`ProjectImage.data_origin`: `real`, `illustrative` or `post_numbers`, set by the drawing code and backfilled for older charts from their captions), so editing a caption never drops the badge, Versions shows each version's badge, and a restore brings the right one back. `ImageOut.data_origin` also carries `sourced` and `joke`, worked out when the image is shown.

**New drafts: the app chooses** (`writer/dials.hands_on_decision`): Real-data charts when the post is hands-on (how-to, tutorial, hands-on) or when the brief says it analyzes a real dataset ("use a real dataset", "public data", `vega_datasets`, "analyze the dataset"; `wants_real_data`); a few for case study, tool review, comparison and explainer posts about data work; Illustrative charts everywhere else. `ResolvedDials.hands_on_reason` says why in one sentence (shown on the post page), and `hands_on_blocked` is set when real data was wanted but **Run example code** is off. The dial **Real-data or Illustrative charts** (New post, Edit brief & settings, persona defaults) overrides the choice **for new drafts only**; it never changes a chart that is already drawn.

**Existing charts: switch them** one at a time (*Use real data* / *Use illustrative data* on the card) or all together (*Make all real data* / *Make all illustrative* in Image studio, which counts each kind). While running code is off, *Use real data* is disabled with a link to Settings. Behind them is `POST /api/projects/{id}/chart-data` (`mode`, `image_ids`, job `chart_data`, a text job; `writer/chart_data.py`):

- **To real**: Claude writes a short example on a real dataset (`prompts/handson_convert.md`, checked by `codecheck`), it goes with a one-line lead-in right above the image, the slot becomes `hands_on_viz` and the code runs.
- **To illustrative**: the slot becomes a plain chart, and the code block above it leaves the post with the sentence that introduces it (`without_example`); prose that does more than introduce the code stays.
- Either way the sentences that described the old chart are then matched to the new one (`follow_image_change`), folded into the same undo point. **Undo** on the card (or in Image studio) restores that text version, and restoring it also brings back the chart's previous picture and kind and the plan slot's kind (`chart_data.undo_switch`, from the revision's `switched_image`). A chart whose first real-data run failed can still be switched.

## Real-data charts (hands-on data viz)

A **Real-data chart** (kind `hands_on_viz`, also called hands-on data viz in the code) is the chart a Python example in the post draws. It is made by running the code block **right above** the image, so the picture can never disagree with the code beside it. It is meant for how-to, tutorial and hands-on posts (including data-viz tutorials), where it is the main body image, and is used sparingly elsewhere, only where it fits.

**How it is made** (`images/handson.py`, `images/codeblocks.py`, provider `hands-on-code`):

1. The writer puts a complete, runnable example in the section (a real public dataset such as one from `vega_datasets`, one chart, a final `show()`), and the image's `{{image:ID}}` on its own line directly after the code block.
2. The app finds that block (`code_before`; any text between the block and the placeholder means there is no block), checks the code (`codecheck.py`: allowed libraries only, no shelling out, no `eval`) and runs it in an empty scratch folder with `uv run --no-project --with <libraries>` (`sandbox.py`). A small shim turns `plt.show()`, `fig.show()`, `chart.show()` and Bokeh's `show()` into files, so the code stays exactly as written. Bokeh and Plotly pages are saved as pictures with an installed Edge or Chrome.
3. The chart is stored with the code's hash, library, line count and character count; the card shows "Real-data chart: drawn by running the code above (N lines, M characters)".

**When the code fails**, Claude gets the code and the error once (`prompts/handson_fix.md`) and returns a corrected script. The post's code block is **replaced with it** (a text revision you can undo), so the article never shows code that does not make the picture. If the second run fails too, only that image shows the error; the post keeps its code and never claims a chart.

**Tools on the card:** *Redraw* runs the code again as it is now. *Edit* asks Claude to change the code ("make the bars horizontal"), rewrites the block and re-runs it. *Replace*, *Versions* and *Caption* work as everywhere. There are no Ideas, Remix or Words, because the picture is the code's output. If you edit the code in the post, the card shows **Code changed since this image** and *Rerun* brings them together again. Reverting an image restores the picture, not the code.

**Turning it on.** Running code is off until you allow it: **Settings → Run example code** (`Settings.allow_code_execution`). The code is checked first and runs without your keys or tokens, but it is real code on your computer, and it is a guarded local process rather than a hard sandbox. The first run of each library builds a throwaway environment with uv (about 10 to 20 seconds); later runs reuse it. On Windows the app uses a short uv cache folder (`C:\gw-uv`) because plotly's file names overflow the 260-character path limit.

**How much it is used in a new draft** is the dial **Real-data or Illustrative charts** (stored as `hands_on_charts`; New post → Customize, or a persona's defaults):

| Dial | What the post gets |
| --- | --- |
| `auto` | **Lots** for how-to, tutorial and hands-on posts and for briefs that ask for a real dataset; **a few** (at most two) for case study, tool review, comparison and explainer posts about data work; none otherwise |
| `lots` | Most middle images are Real-data charts, one for each chart-drawing example; a plotting example the writer left without a picture gets one |
| `few` | At most two, only where a code example draws a chart the reader should compare with the text |
| `none` | The kind is not used: every chart is an Illustrative chart |

It is always `none` while running code is off or the post has no code (`include_code` = no). `writer/handson_slots.py` keeps the post and the slots in agreement: a hands-on slot with no code above it becomes an ordinary chart, and in `lots` mode extra slots are added (at most 8, never past 22 images).

**What is verified.** `backend/scripts/experiment_smoke.py` draws a stacked bar chart with matplotlib, seaborn, plotly, altair and bokeh through the real sandbox (free, no model call). The unit tests cover finding and replacing the block, the repair round, the stale check, the slot backstop, the environment scrubbing and the code check; tests and demo mode replace the sandbox with `NoSandbox`.

## Memes

The meme is the last thing a reader sees and the thing they share. `images/memes/` holds the catalog (`formats.py`, 29 formats drawn by code plus 8 that only GPT paints), the [scene bible](#the-scene-bible-and-the-homage-rule) (`scenes.py`: what each original shows and why its joke works), the room (`generate.py`), the stagings, the cast and the composer. With ChatGPT signed in most memes are painted whole instead, words included; see [Painting with ChatGPT](#painting-with-chatgpt).

1. **Writers' room** (`prompts/meme_ideas.md`, effort `effort_meme_ideas`, default high). Claude reads the whole post (a very long post keeps its opening and its ending), the plan's closing joke, running jokes and key concepts, the humor dial and the voice profile's *Humor* section, then pitches six or more concepts across format families, each with the final words for every slot, chart data where the format needs it, a caption and its anchor. The room is told which formats the author's last memes used and the post's [formula](formulas.md#the-closing-meme), because the meme lands straight after the closer: it must add a beat, not repeat it. Every format in the menu says why its joke works and what a remix may change, and a famous-format pitch names its one `remix` (or none).
2. **Draw** (no drawing call). Every format is drawn by code from the pitch. The famous formats and comics are staged in `stagings.py` (`STAGINGS`, `ROLES`): the panels, framing, who stands where and each beat's pose and expression are fixed, so *Right? Right?* is always the two-shot, the hopeful close-up, the blank stare and the frozen smile. Claude only casts the roles (`MemeConcept.cast`) and, for comics, picks each panel (`PanelPick`). The cast is drawn with the figure library (`memes/cast.py`): people in clean line art, dressed the way the original meme dresses that role (the plaid shirt and the red dress of *Distracted*, the orange puffer jacket of *Nope / Yep*), or a four-legged dog. A famous format keeps its original's cast (`generate.FIXED_CAST`: people, and the dog of *This is fine*), so only comics and the caption meme roll people or a dog (25% dogs); the author can still ask for another cast. Older meme states that cast a ghost, robot or cat draw a person in that role. Backdrops come from the [Cartoon Character Kit](#the-cartoon-character-kit) when it is on the machine, else from code (`images/kit/props.py`).
3. **Compose** (`compose.py`). Code draws the layout, panel frames, speech bubbles, charts and chrome in the meme's scheme, and typesets every string with Pillow in the bundled fonts: each one sized to the largest font that fits its box, parallel slots sharing one size. Text cannot overflow.
4. **Judge and refine**: the shared [room](#one-room-for-every-image), with the original meme from the reference library beside each candidate and the original's written scene as a fidelity checklist (`scenes.checklist`), so a famous format is checked even when the library has no picture of it; the finalists' fixes are applied by restaging (`MemeStagingEdit`, `prompts/meme_restage.md`), and the before-and-after judge sees the same original and checklist, so a fix that looks nicer but reads less like the original is not kept.

**What you keep steers what is pitched** (`memes/taste.py`, no model call). Every meme you have had shows formats (first draft, finalists, every version) and ends with one on show (none when you replaced it with your own picture). A format shown in at least 3 of your memes and kept in at most a quarter of them counts as one you pass over; one kept at least twice and in half or more counts as one you like. The writers' room is told both, and the pitch ranking takes 3 points off (of the judge's 3-30) a pitch in a passed-over format and adds 1 for a liked one: a clearly funnier joke still wins. The card's *About this image* says when this happened. Measured on one author's 28 memes: a three-panel comic was shown in 12 and kept in 1, while famous formats such as *Panik / Kalm / Panik* were kept in 3 of the 4 memes they appeared in.

**The opening image learns the same way** (`opening/taste.py`, the same counting): in Auto mode the opener's pitch room is told which opening styles you keep and pass over, each pitch's 1-10 total moves 1 point down for a passed-over style (0.4 up for a liked one), so the three distinct styles it builds lean to what you keep, and a style you keep is left out of the "vary the look" reminder. A style you chose yourself is never nudged; the board still shows the judge's own scores, and *About this image* says when it happened. The picture judge is never told (it stays independent). Measured on one author's 26 openers: framework was shown in 9 and never kept, data chart 5 and 0, big number 10 and 1, receipt 7 and 1.

If a pitch still cannot be drawn, the meme becomes the best other pitch, and only then a classic top/bottom caption meme over a reacting person; the card says which format could not be drawn (`fallback_from`).

| Family | Formats |
| --- | --- |
| Famous formats, staged as their originals | Nope / Yep, pointing twins, distracted, expanding brain, This is fine (one or two panels), two buttons, midwit bell curve, four-step plan, **Right? Right?**, always has been, change my mind, shocked strip, is this a...?, Panik / Kalm / Panik, running-away balloon |
| Chart jokes | joke pie, terrible 3D exploded pie, deadpan bar chart, labeled map, spurious correlation, Venn diagram |
| Comics | three-panel strip, four-panel grid |
| Fake artifacts | team chat thread, terminal session, Nutrition Facts label, alignment chart |
| Caption | classic top/bottom caption meme (also the fallback) |
| Painted only (ChatGPT) | the double-take blink, putting on the clown makeup, they don't know, smiling through the pain, waiting alone, shocked by the obvious, yelling at the cat, putting on the clown mask |

Chart jokes are captioned *(data: entirely made up)*. The meme's state (`ProjectImage.spec`, version 2: concepts, chosen, tried, format, build, scheme) keeps every pitch, so Redraw draws the same joke again, *Words* retypes it with no model call, and *Edit* restages it.

### The scene bible and the homage rule

A famous meme only works when the reader knows the picture at a glance, so `images/memes/scenes.py` describes every original once (`SCENES`, one `FormatScene` per format) and everyone who touches a meme reads the same text:

| Part of the scene | What it holds |
| --- | --- |
| `internet_name`, `source` | the name the internet knows it by (*Drake Hotline Bling*, *Distracted Boyfriend*) and what kind of picture the original is |
| `setting`, `light` | the place, what is behind the cast, where the light comes from |
| `players` | each role's wardrobe, hair, build and props, in prose; role names match `stagings.ROLES` |
| `beats` | one per panel or moment: the camera (framing and angle), then where each role stands, which way the body turns, where the eyes go, the pose and the face, and where the words sit |
| `why_it_works` | the joke's logic, so a pitch that does not run on it picks another format |
| `may_change`, `must_keep` | what a remix may touch and what it never may |
| `common_failures` | how a recreation usually goes wrong |

Charts, fake artifacts and the free-form comics have no single original: they carry only `why_it_works` and the remix rule.

| Who | Gets | From |
| --- | --- | --- |
| Writers' room | why it works and the remix rule on every menu line; a pitch fills `MemeConcept.remix` | `scenes.writers`, `formats.menu` |
| Painter (GPT) | the meme's internet name, the original's setting, light and cast, every beat's camera and staging, what must stay and how it fails, then the joke, the remix and the quoted words | `generate.paint_prompt` (`scenes.look`, `scenes.staging`, `scenes.guard`) |
| Edit and restage calls | the same scene in the format's spec | `formats.build_spec` (`scenes.brief`) |
| Judge | the fidelity checklist, with or without a reference picture | `scenes.checklist` |

**The homage rule** (`images/likeness.py`). A famous format is painted as a clearly stylized cartoon homage of its original's cast: the same wardrobe, hair, build, pose and expression, never photoreal, never a traced copy, no logos. That one sentence (`likeness.HOMAGE`) is the *Rules* line of a famous meme's brief, part of the writers' room's system prompt and of the painted-medium note, and `casting.homage_cast_line` replaces the house-cast *Characters* line (the house roll of a dog, cat or robot would contradict the scene). Everything that is not a famous meme (comics, the caption meme, every illustration, opener and icon) keeps the old rule, `likeness.OWN_CAST`: our own cast, no real person's likeness and nobody else's character. Remixes stay small: one change, inside the format's `may_change`.

**When the painter says no.** A homage brief that is not painted (refused, or failed for any reason short of running out of time: `generate.RETRY_WITHIN`) is tried once more from the description alone (`paint_prompt(named=False)`): the same setting, staging and words, with no meme name, no source line, no original attached and our own cast. Only if that fails too does code draw the same pitch. The brief that worked is the one stored, so a redraw does not ask for the refused one again.

**Adding a format:** add a `MemeFormat` to `FORMATS` in `formats.py` (text slots with boxes and character limits, `groups` for slots that share a size) and its `FormatScene` to `scenes.SCENES` (a full scene for a famous format, with `lead` set to who the original stars; the tests fail without one). A famous format gets a staging function in `stagings.py` (`STAGINGS`, its roles in `ROLES`, `signature` beats and `fit_tags`), its role outfits in `cast.ROLE_LOOKS`, and its original's file-name prefix in `references.MEME_REFERENCES`. If the template draws anything (frames, charts, chrome), add a scene function to `SCENES` in `compose.py`. Add canned words to `DEMO_MEME_TEXTS` in `demo.py`; the tests render every format.

## Painting with ChatGPT

With ChatGPT signed in (Settings → Optional models) and *ChatGPT's own image generation* on, GPT paints first: the app
writes a brief, Codex's image tool paints it, and the same judge compares the paintings. Code still draws charts,
diagrams, screenshots, templates, chart and artifact memes and hands-on data viz, and draws anything GPT cannot make.
Everything lives in `images/raster.py` unless noted.

**Which slots are painted.** `raster.use_native` rolls a stable hash of the slot plus the redraw round
(`raster.paint_round`), so a first draw is repeatable, each redraw rolls again, and the roll is known **before
pitching**. Each kind has its own share (`ImageRouting`): `native_share` for illustrations, icons and visual-metaphor
openers, `art_share` for data art, `cheat_share` for cheat sheets and `meme_share` for memes, all 0.9 by default. The
opener decides per candidate by its style (`OpeningRoom.paint_plan`), so a painted metaphor can still lose to a
code-drawn chart opener. The author's per-job choice wins: *painted* forces painting (whoever pitched), *drawn by code* turns it off (ChatGPT included), and with no medium chosen ChatGPT paints while Claude or Gemini draw.

**Pitching for the medium** (`images/medium.py`). A room that will be painted is told so (`$medium` in
`opening_ideas.md`, `image_ideas.md` and `meme_ideas.md`): rich comic scenes where a character acts out the
mechanism, glowing data art whose marks take a shape that hints at the topic, cheat-sheet cards short enough to letter
exactly. Each pitch then fills `art_direction` (medium, composition, light, focal point, mood; clipped to 400
characters). A room that code draws keeps the drawing rules and leaves it empty.

**The brief** (`raster.prompt_for`). Labelled sections, in order: *Subject*, *Aspect ratio* (3:2, square or 2:3, the
closest to the slot: `raster.aspect`), *Look*, *Rules*, *Characters*, *Palette*, *Brand motif*, *The author's taste in
images* (the voice profile's *Images* section), *Art direction*. The look is one of six house looks (`raster.LOOKS`,
picked by `raster.look_for`), written from the author's favourite ChatGPT pictures in the reference library:

| Look | For | What it asks for |
| --- | --- | --- |
| `comic` | scenes with characters | bold, even ink outlines, cel shading, saturated colour, very expressive faces, warm key light and rim light |
| `editorial` | scenes without characters | a rich illustration with depth, directional light, texture and one focal point |
| `glow` | data art | rich colour, made only of data marks whose shape hints at the subject (a skyline of bars, a wheel of slices, a silhouette traced in sparkles), layered translucent planes, glow and bokeh, one luminous focal element in the accent colour; a silhouette made of marks is welcome, drawn objects, characters, clip art and text are not |
| `cheat_sheet` | cheat-sheet openers | a white page, a thin accent bar, a bold title and subtitle, numbered cards with hairline borders and tiny wordless icons; every quoted word lettered exactly |
| `meme` | memes | the comic render, the whole meme painted with its lettering, every word spelled exactly |
| `icon` | icons | one bold subject, chunky shapes, readable at 64 px |

The author's or brand kit's visual style replaces the comic, editorial and icon render; the glow, cheat-sheet and meme
looks keep theirs and add the style as a note. The house default style ("clean, polished flat-vector") is never sent to
GPT. Colours are the post's ramp from end to end (`_spread`, so the hottest colour is in the list) on its surface, cheat
sheets on white. Data art keeps the post's surface (dark or light) and is sent two colour families, the post's ramp and
its partner ramp, plus the same accent code-drawn data art uses; a brand palette wins, and a meme only takes accents
so a famous format keeps its own colours. A data-art brief also says which form the marks take (the pitch's engine).

**The art director** (`llm/secondary.paint_request`). Codex is asked to act as an art director first: expand the brief
into a 120-250 word image prompt (up to 400 words for a meme with several panels, so each panel's staging survives;
moment, composition and camera, focal point, light, medium, exact palette), copy every quoted text character for
character, follow the brief's likeness rule, and treat each attached picture by its role. It runs at reasoning effort `high`
(`PAINT_EFFORT`) with an 8-minute limit. It is still one Codex call per painting.

**Attached pictures** (`raster.Attachment`, `raster.change_request`). Each picture has a role the brief names: the
*current* picture (an edit, a judge's fix, new words), the author's *style reference*, a *house style sheet*, a meme
*setting*, a *layout* reference, and for a famous meme the *original meme* (role `composition`: match its composition,
camera, poses, expressions and where the words sit; never trace it or keep its words). At most three. A change shows
the current picture (and the author's reference) only; a new painting shows the author's reference, then the
library's pictures, the original first.

**Style sheets from the reference library** (`images/paint_refs.py`, `ImageRouting.style_refs`, on by default). When
the [reference library](#the-reference-library) is on the machine, GPT also sees the matching sheet, to match its look
and never its content: the `comic` and `meme` looks get the character kit's people panel (plus the dog, cat or robot
panel when one is cast), `glow` gets one of the author's ChatGPT data-art pictures (a stable pick per image), and
`cheat_sheet` gets the data-viz cheat sheet at 640 px (its layout, not its words). A painted meme also gets its
format's setting from the kit (`memes/settings.PAINT_SETTINGS`, a plain crop), and a famous meme whose brief names
its original is shown that original from the library's `Meme` folder as the `composition` picture
(`for_painting(composition=True)`). Never shown: the chart jokes, the kit's pose sheet (`paint_refs.NEVER`), and a
meme original to anything but that meme's own painting. Without the library, or with the setting off, paintings go
out with the brief alone: the written scene carries the original.

**Who is in it** (`images/casting.paint_kind`). Paintings use the house cast of the author's character kit, focused on
people: a person about 80% of the time, then a dog (8%), a cat (6%) or a robot (6%), rolled by code per image and
redraw. A ghost appears only when the author asks (a cast pin, a note, a `cast:` priority). The *Characters* line
describes the kind the way the kit draws it, and every character is original: no real person's likeness and nobody
else's character. The one exception is a famous meme, which keeps its original's cast under
[the homage rule](#the-scene-bible-and-the-homage-rule): no roll, a stylized cartoon of the original's people (or the
dog of *This is fine*), unless the author asks for another cast, who then wears the original's clothes and strikes
its poses. Code-drawn figures stay people and dogs.

**Words in the picture.** Illustrations, icons, metaphors and data art have none. A meme and a cheat sheet are painted
whole with every word quoted; the judge sees them larger, is told to check the spelling (`judge.KIND_CRITERIA`
`cheat_sheet` and `painted`) and sets `text_ok` false when the lettering differs. A painted cheat sheet whose words are
still wrong after its fix gives way to the code-drawn cheat sheet with the same words (built for free from the same
`OpeningBuild`); a painted meme does the same where its format can be drawn by code.

**Painted cheat sheets** (`OpeningRoom._paint_cheat`). The one `OpeningBuild` words call writes 4-6 cards with notes of
60 characters at most; code lays out the template (the fallback), and GPT letters the same title, subtitle and cards in
the grid `templates.cheat_columns` gives. *Words* retypes them and GPT paints again, shown the current picture.

**Paint-only memes** (`memes/formats.PAINT_ONLY`). Eight famous formats exist only as paintings, because code has no
staging for them: the double-take blink, putting on the clown makeup, they don't know, smiling through the pain, waiting
alone, shocked by the obvious, yelling at the cat and putting on the clown mask. The catalog's own names and
descriptions stay neutral (they are what the description-only brief uses); the painting brief names each by its
internet name from the scene bible. They are offered to the writers' room only when the meme will be
painted (marked "(painted)" in the menu), always painted when picked while ChatGPT is signed in, and refused up front
otherwise (`api/projects._require_painter`, 422). The image menus list them with `ImageFormatOut.paint_only` and show
them, marked *(ChatGPT)*, only while ChatGPT is signed in (`lib/imageRoom.forPainter`).

**Keeping it.** A painting is kept in the shape GPT made it (`raster.normalize` never crops); the editor shows it whole
and exports pad it (`thumbnail_fit` returns `contain` for a `gpt-image` opener). Its spec stores the brief (and the
look, cast and seed for a body painting, the build for a cheat sheet, `painted: {prompt, cast}` in a meme's state), so
Redraw, Edit and *Words* paint again from it.

**Checking prompts for free.** `uv run python scripts/paint_prompts.py [--refs ../examples] [--only opening|body|meme] [--format ID]`
runs each room against the demo model with every share at 100% and writes every brief, the request Codex receives and
the attached pictures to `data/paint-prompts/index.html`. The meme room prints one brief for every format GPT can
paint (27: the classics, the comics, the caption meme and the paint-only eight); `--format distracted` prints one. Use
it to review a prompt or scene change and to check the kit's crop boxes.

## Colours, rendering and lint

- **Schemes** (`images/palettes.py`, the only source of opener, meme, diagram and chart colours). A `Scheme` is one ramp (inferno, magma or viridis) on one surface (white, gray or near-black). The house favourites are **inferno and viridis** (`FAVORED`): a new image's scheme takes turns between them against the author's recent images, and magma joins only now and then (`MAGMA_CHANCE`, after both favourites were just used), so posts vary without locking in. In-body images and charts use the opener's ramp when it is a favourite, else a favourite chosen per post (`favored_ramp`); charts take their category and ramp colours from the scheme (`Scheme.chart_colors`, `render.prepare_vega_spec(scheme=)`). A brand kit palette wins, and a remix palette for an opener or meme offers only the house ramps (`remix.HOUSE`). `snap_svg`/`snap_tree` move every colour in model-drawn SVG to the nearest scheme colour. The scheme is stored in the image state as `scheme` (`"ramp:surface"`).
- **Lint** (`images/lint.py`; which kinds get it is in the kind table, `KindSpec.lint`: colour-snapped for illustrations, diagrams and icons, structure only for screenshot mocks, which keep their own greys) checks model SVG for free before any judge sees it: it removes shapes entirely off the canvas and lone stray marks, and repairs dead references (a missing paint becomes a scheme colour; a missing filter, clip or `<use>` is dropped). Too many shapes and text outside the crop band go back to the designer through `draw_with_retry` as a **targeted repair**: one call shows the SVG as drawn and its problems and asks for the smallest change that fixes them (`base.repair_note`, `REPAIR_MAX_TOKENS`), not a new design. One retry at most.
- **Labels no line runs through.** A freely designed chart is checked for free before it is judged (`images/chart_lint.py`): its scenegraph (`vl_convert.vegalite_to_scenegraph`) gives every label's box and every line's segments, and a line through one of the chart's own labels (a value label, a callout, a legend) earns one targeted repair of the spec (`repair_note`), not a new design. Crossings are found by exact segment clipping, so a line that only clips a label's corner counts, and a callout's leader (a one-segment line ending at its label) does not. On one author's 27 freehand charts it flags 5: 4 clear crossings and 1 borderline (a faint 3-D floor line under a label); it adds about 0.14 s per chart and a call only when it finds something. The chart rules also say a line gets one label, at its end.
- **When an idea cannot be drawn.** An in-body image whose candidates all fail to draw tries its other untried ideas one at a time (`BodyRoom._next_that_draws`, `RESCUE_TRIES` = 2) before it is an error, as the opening and meme rooms already fall back to their next pitch. A Claude usage limit or a lost sign-in is not a drawing failure: the image says so (with when the limit resets) instead of "none of the ideas could be drawn", and no further ideas are tried.
- **Rendering.** SVG is parsed with `lxml` and sanitized (no scripts, event handlers, `foreignObject` or external references), then rasterized locally by **resvg**. Charts are declarative Vega-Lite (remote data URLs are rejected), rendered by **vl-convert**; a brand palette of three or more colours becomes the chart's colour scheme, and a chart with made-up numbers says *Illustrative data* under its title. A design that cannot be drawn is sent back once with the error quoted (`images/base.draw_with_retry`); a bare `&` or an unclosed tag is repaired first (`render.parse_xml`).
- **Fonts** are bundled in `images/memes/fonts/` (Anton, Inter, Comic Neue and JetBrains Mono, all SIL Open Font License), so images look the same on every machine.

## Examples the post introduces

Authors lead into examples ("Here is the top of the file:", "This is what it looks like:"). A post must never point at something that is not there, so (`writer/examples.py`):

- The plan gives every visual example a slot, and the writer and reviser are told that the lead-in is followed right away by its example: a placeholder for a screen or visual, a fenced code block for code, prompts, file excerpts and terminal output (even when the author's own posts show those as screenshots, which the app cannot paste).
- The editor gets every lead-in with nothing after it (`find_dangling_leadins`) and tells the reviser to add what is missing.
- A placeholder the writer made up right after a lead-in becomes a real slot instead of being dropped.
- Whatever is still missing after editing becomes a new image slot right after its lead-in (`add_example_slots`; usually a drawn *screenshot*). The text is not changed. At most eight images are added this way.
- A post written before this check can get the same fix: `POST /api/projects/{id}/examples` (job `fill_examples`).

## Brand kit (per post)

Each post has its own image brand kit (`Project.brand_kit`): an image style, a palette of up to eight colours, a font for text in images, and a recurring motif. Set it under *Customize* when you start a post, or later in the **Image brand kit** card, where **Save and redraw images** gives every drawn image the new look (`POST /api/projects/{id}/images/redraw`; uploads stay). Empty fields fall back to the persona's visual style and the inferno palette. **Color scheme** and **Background** pin one house scheme (`BrandKit.ramp`, `BrandKit.surface`) for every image in the post: `palettes.pick(ramp=, surface=)` honours them over the rotation and `_post_scheme` uses the pinned ramp for in-body images and charts, so redraws and remixes keep it (a series' matching look is copied into each part this way, see [Series](series.md)).

### Prompt caching

The post and the static menus are sent once per post, not once per call. Each room's system prompt carries its menus (in-body: the diagram templates and the figure library; opener: the figure library; memes: the cast and scene kit, and in the pitch room the whole format menu, one cached block per medium since painting opens the paint-only formats, `MemeMaker._pitch_systems`) and is cached for an hour; after it comes one more cached block, the post itself (`story.post_block`: `clip_post` of the post, every section condensed and the ending word for word), the same text in every room and in every judge call. Prompts keep only per-call text (the slot's surroundings, the pitch, angle cards, notes) and say where the post is (`story.IN_SYSTEM`). So the 15 to 25 image calls of a post read the post from the prompt cache; `ClaudeLLM._warm` holds parallel calls over the same prefix until the first has written it. Claude Code (the subscription connection) joins the blocks into one system prompt file, and ChatGPT and Gemini join them into their instructions, so nothing changes there. `story.condense` and reference pictures (`references.load_png`) are memoized. `scripts/usage_report.py` shows the cached and fresh characters per task and the image calls' sequential depth.

## Credits

Each image gets a credit from the persona's template (default `Author: {name}; Made with {tool}`), where `{tool}` names the Claude model that designed it:

> The saddest pie; Author: Shelby Temple; Made with Claude Opus 5.6

Exports add where a chart's numbers come from between the caption and the credit ("Drawn from real data by the code above" or "Illustrative data", `export/render.with_data_note`), unless the caption already says so.

Credits name only the model, never the drawing tool (no "(SVG)" or "+ Vega-Lite"), so they cannot contradict the code a post shows. Captions never name another tool as the image's maker. You can edit any caption, credit or alt text (**Caption & alt text** on every card; the dialog warns when the alt text is empty). An export never fails on missing alt text, but the export dialog names the images without it and the bundle's `README.txt` lists them (`export.bundle.missing_alt`; the bundle then uses each image's purpose). Captions and credits live only on the image; caption lines the writer puts in the post body are removed.

## When an image fails

One failed image never fails the post: it shows its error and a **Redraw** button, and the rest of the post is saved as usual. Jobs run in memory, so an image still waiting when the app stopped is marked as failed at the next startup.

## Redraw, new idea, replace, versions

- **Edit**: the model gets the current design (SVG, chart spec, filled template, data-art settings or meme staging) and changes only what you describe (`POST /api/images/{id}/edit`, `prompts/image_edit.md`). Your edits are remembered (`ProjectImage.edits`) and **chain**: a second edit starts from the first one's picture, and a painting's edit tells GPT that the attached picture (not the original brief) is the starting point and lists the earlier changes that must stay (`raster.change_request(kept=)`, fed from `ProjectImage.edits` via `ArtDirection.edits`). A **Redraw steer** ("bolder") sticks the same way: it is added to `edits`, so the next redraw or edit builds on that picture instead of the original idea. A later **Redraw** builds on the edited picture and applies only the new look. Picking another idea, style or format, *Draw next idea*, a new round, or an upload starts over. An edit that recasts the picture ("make it a human", "can we do a dog character") keeps that cast on every later redraw until you start over (`casting.requested_kind(edits=)`; "remove the human" asks for nothing, and quoted picture words such as "people who like pie charts" never count). Words you put in double quotes in an Edit of a painting are lettered exactly as quoted (`raster.lettering_rule`), unless you offered them as an example ("a tagline like \"No pies here.\"").
  - **An edit keeps the image's colours.** The edit is designed in the scheme the picture was drawn in (`_edit` passes `scheme`), so an edited chart or diagram does not fall back to another ramp.
  - **Colours you ask for are kept.** A hex colour named in an edit ("make the arrows #ff7700"), or one the edit adds that is not in the palette, is stored in `ProjectImage.kept_colors` (`houserules.named_in`, `ImageService._kept_after_edit`, at most 24). The palette snap leaves those colours alone in every later redraw (`houserules.allowed`), and the designer is told they stay. During an edit nothing is snapped at all (`houserules.editing()`), so the colour you asked for is the colour you get. Rethinking the idea or picking another one clears them; the card lists them under *About this image*.
  - **Each finalist has its own edits.** Picking a finalist no longer wipes what you asked for: an edit is stored with the finalist it changed (`_refreshed_finalists`, `FINALIST_FIELDS` plus `edits` and `kept_colors`), and picking a finalist brings back that finalist's own chain.
  - **A painting you edited is redrawn from the picture.** A Redraw of an edited painting attaches the picture on show (`raster.starting_from`) and tells GPT it is the starting point and which changes stay, instead of painting the original brief again.
  - A redraw's steer reaches every drawing prompt, the opening image's drawn styles included.
- **Redraw**: makes the image better, not just different. See below.
- **Draw next idea**: the next untried pitch, or a new round once all are used.
- **Swap repo figure** (only in a post with figures from its repository, see [repos.md](repos.md)): put another of the repository's figures in this slot, as it is. A repo figure is stored like an upload (provider `upload`, `ProjectImage.asset` names the figure, credit names the repository and notebook), so every upload tool below works on it; the text follows and Undo brings the old picture back (`POST /api/images/{id}/repo-figure`).
- **Builds on**: draw this image from an earlier one (a drawn image or your upload) so both share data, colours and shapes. See *Images that build on each other*.
- **Replace**: upload your own image (PNG, JPEG, WebP, ...; converted to PNG). It is on show at once; a job then reads it (one vision call, `ImageService.describe_upload`, `prompts/image_describe.md`, `ImageDescription`) so its alt text fits and the text around it can follow (see *Text that follows the image*). The upload clears the old finalists and twist; the board keeps its pitches (none is "on show") and has no *Words*. Your picture stays fully usable (`ImageService._adopt`, one call):
  - **An SVG you upload stays an SVG.** Its sanitized source is kept beside the PNG (`ProjectImage.upload_svg`, in `HISTORY_FIELDS`), so *Source* shows and edits it, *Download SVG* gives it back, and **Edit** changes that SVG (one design call) instead of redrawing the picture from its pixels; the result is a normal `claude-svg` drawing.
  - **Edit** on any other upload changes the pixels when ChatGPT may paint (signed in, painting not ruled out): GPT is shown your picture and told this is an edit of it, not a new picture, whatever the image's kind. Without ChatGPT, Claude recreates it with the change as SVG, or a chart as Vega-Lite with the values read off the picture (`prompts/image_adopt.md`), in the post's colours.
  - **Redraw** recreates it from the picture itself in this post's style: GPT paints an illustration, icon, opening image or meme (shown the upload); otherwise Claude redraws it as above. From then on it is a normal drawn image.
  - **Builds on** may use it as the base: the later image is shown your picture.
- **Versions** (a button on the card): every picture the image has had, newest first, each saying how it was made (`ImageHistoryOut.how`, e.g. "Edit: bolder arrows · ChatGPT", "Idea: …", "Runner-up: …"). Labels say what you got, not what was asked: a version or finalist ChatGPT painted ends "· painted by ChatGPT" (`raster.shown_label`), a painting that fell back to code drawing says "drawn by code (ChatGPT could not paint it)" (`version_label(provider=)`), and the judge's own labels (style tags, spell-check notes) never reach the card. Nothing is ever lost: the finalists of a run that were not put on show are kept as **runner-ups** (`runner_up`; `ImageService._new_versions`, which also never stores one file twice), and when the post is written again each slot keeps the versions drawn for its earlier drafts (`earlier_draft`; `writer/pipeline._create_image_rows`, up to `MAX_EARLIER_VERSIONS`). Click one to put it back on show; *Undo* goes back.

### Choosing who makes a picture

Every image dialog (Ideas, Redraw options, Edit, Image studio) has the same **Who makes it** choice (`lib/makers.ts`), which lists every way to make the picture and greys out the ones that need a model you have not signed in to (with *Sign in under Settings → Optional models*): *Auto* (Settings → Image work decide), *Claude designs, code draws*, *ChatGPT paints it*, *ChatGPT designs, code draws*, *Gemini designs, code draws* and *Gemini pitches, ChatGPT paints*. Painting is only offered for kinds GPT can paint (opening image, meme, illustration, icon). Each choice is two fields on the request: `model` (who pitches and designs; `auto|claude|codex|gemini`) and `medium` (`auto|paint|draw`; `config.ImageMedium`, set with `llm.router.image_model(model, medium)`, read by `raster.use_native` and `router.painting_refused`). The judge stays as set in Settings, so no model grades its own work alone.

**Compare models** (Redraw options): tick two or more choices and the same idea is drawn once with each, from the same starting picture, with no critique and no twist (`RedrawIn.compare`, `ImageService.compare`). The results sit side by side under the image as finalists labelled by who made them (`choice_label`), and each is also a version.

## Source, Freeform and your own colours

Three tools for the moment the app's choices are not yours. They work on every image and each can be undone.

### Source: see and edit what made the picture

**More → Source** opens what the picture on show was made from, the brief, and what the judge said (`SourceDialog.tsx`, `lib/source.ts`, `GET /api/images/{id}/source` → `ImageSourceOut`; `ImageOut.source` says what kind it is, `service.source_of` is the only place that decides).

| The picture | Its source | What Apply does |
| --- | --- | --- |
| Claude drawing (illustration, icon, screenshot, visual-metaphor or receipt opener, freehand diagram), an SVG you uploaded | the SVG (`svg`) | sanitized and rendered exactly as written: no colour snap, no lint, words allowed |
| Chart | the Vega-Lite spec (`vega`) | the same preparation as a designed chart: inline data only, the post's colours and fonts, the Illustrative-data label |
| Diagram template | the filled `DiagramDesign` (`diagram`) | validated and laid out by code |
| Designed slide | the `SlideSpec` (`slide`) | validated and drawn by code; only what cannot be drawn is removed (no slop rules on a hand edit) |
| Data-art opener | the `DataArtSpec` dials (`art`) | validated and drawn by the engine |
| Template opener (big number, versus, framework, data chart, cheat sheet) | the `OpeningBuild` (`template`) | validated, laid out by code, numbers fact-checked as always |
| Code-drawn meme | words, cast and panel picks (`meme`) | validated against the format and drawn by code |
| GPT painting | the prompt it was painted from (`paint_prompt`) | painted from your words **verbatim**: no art direction pass, no style sheets (`llm.secondary.paint_verbatim`), in a job |

A Real-data chart has no Source: its source is the code in the post (*Edit code*, *Rerun code*).

- **No model call** for anything code draws: `PUT /api/images/{id}/source` (`ImageSourceIn`: `text`, `palette`) validates, draws and answers with the new image at once. A source that is not valid is a 422 whose message says where and why (*pipeline.steps: List should have at least 3 items*); it is shown beside the editor, what you typed stays, and nothing is changed. A chart with no inline rows, a missing `mark`, or data loaded from a URL is refused the same way.
- **A form for diagrams and charts.** The dialog opens on *Form* (every label, note and number of a diagram; a chart's titles and its data table) with *Source* beside it for the JSON; both edit the same text. Drawings, memes, layouts and prompts open on the text itself. A minified SVG is shown one element per line (`service._readable_svg` adds line breaks between tags, never inside text).
- **A version like any other.** The picture you had stays in *Versions* (the new one is labelled *Edited source*) and the card's **Undo** brings it back. When what the picture shows changed, the text around it follows ([Text that follows the image](#text-that-follows-the-image)). The request is refused (409) while the image is being drawn.
- **A hand edit sticks.** It joins the image's edits (`service.HAND_EDIT`), so a later Redraw builds on the design you edited, and colours you put into an SVG by hand are kept (`kept_colors`). A painting's new prompt replaces the brief, so earlier edits end there.
- **The brief** (`ImageOut.prompt`, `PATCH /api/images/{id}`) is editable in the same dialog with its own *Save brief*: new pitches are made from it, and saving it changes no picture. The **judge's score**, what it read the picture as, and the fix it asked for (which the next Redraw applies) sit on top.
- **Download** (`GET /api/images/{id}/source/file`): the SVG, the chart as a themed `.vl.json` that opens in any Vega editor, a diagram, layout or meme as JSON, a painting's prompt as text.

### Freeform: the house style rules off for one image

A switch in **Redraw options** and **Edit** (`FreeformSwitch` in `ImageRules.tsx`; `RedrawIn.freeform`, `ImageEditIn.freeform`, stored as `ProjectImage.freeform`, which stays on for that image until you turn it off). The rules live in one place, `images/houserules.py` (a context variable set per image in `ImageService.create`), and everything that enforces a house rule asks it:

| House rule | With Freeform |
| --- | --- |
| Model SVG is snapped to the palette (`snap_svg`) | no snap: any colour |
| A shape budget per kind (`lint`) | 1,500 shapes (`FREEFORM_SHAPES`) |
| No words in a drawing; text only in the centre band | words allowed, anywhere |
| Characters only from the figure library; people or dogs only | any character, drawn freehand |
| A diagram is one of the code templates | an Edit may redraw it freehand as SVG |
| The opening image is 16:9 | a drawn (SVG) opener may take 3:2, 1:1 or 4:5 (*Shape*) |
| The judge marks down what breaks the house style | the judge is told the rules are off (`FREEFORM_JUDGE`) and judges only whether the picture makes its point |
| A painting's brief carries the house look and rules | it carries `raster.FREEFORM_RULES` instead |

Every pitching room is told the same in one line (`FREEFORM_PITCH`). What Freeform never turns off, because it is not style: SVG sanitizing, never running model code, the fact check on a data opener's numbers, and the Illustrative-data label on a chart of made-up values. Freeform is kept with each version, so Undo brings back the rules the earlier picture was drawn under.

### Colors for this image

A field in **Redraw options** and in **Source**: three to eight hex colours (`RedrawIn.palette`, `ImageSourceIn.palette`, `ProjectImage.palette`, validated by `houserules.normalize`; a bad list is a 422). The image is drawn in them from then on, with or without Freeform, over the post's brand kit (`ImageService._kit`); an empty list goes back to the post's colours. Where code colours the picture (a chart, a diagram, data art, an opening layout, a code-drawn meme) *Source → Apply* redraws it in them at once with no model call (a version labelled *New colors*); a drawing or painting takes them at its next Redraw or Edit. The colours belong to the version: restoring an earlier version restores the colours it had.

## Image studio: steer every image in one place

**Image studio** (right rail, under *Image brand kit*) is one dialog for the whole set of images in a post; the cards keep their own tools for one image at a time. It has two tabs.

**Images** lists every image Claude drew (uploads and hands-on charts are left alone).

- **Start over** (the strip on top): *Pitch all-new ideas* (default) pitches a new round for every slot; turn it off to keep each slot's idea on show and only redraw it (optionally with the critique). A **feedback note** (with the same quick steers) goes to every pitching room, so "more like a subway map" shapes every new idea. The button reads *Start over: N images*.
- **Each slot has its own** *Idea*, *Colors* and *Model*, and under *More* the other looks (medium, cast, staging) and a note of its own. *Idea* is *a new one* / *keep the one on show* (following the run), *the next one* (no new pitching), or any style or format the slot can be drawn as. A middle slot may be drawn as **any of the 29 meme formats** (for example "slot 2 = Exploding brain, Inferno colors"): it keeps its place and `{{image:ID}}` placeholder and becomes a meme (`kind` = `meme`, drawn by the meme room with `MemeContext.position="body"`); the *Versions* list restores its earlier kind. A meme only takes the house colour ramps.
- **All images at once** sets a choice on every image (the same idea source, colours or model), but a format only where that image's own menu offers it; change any image afterwards to make it different.
- **Draw this image** runs only that image with exactly its choices and keeps the Studio open, with that row showing it is drawing. Unchecking a slot leaves it out of the big run.
- The server API is `POST /api/projects/{id}/images/redraw` with an optional `RedrawAllIn` (`fresh`, `note`, `model`, `improve`, `image_ids`, and `slots`: `SlotPlanIn` with `next`, `concept`, `pitch_hook`, `format`, `note`, `tweaks`, `model`). Everything is validated first (an unknown format or look, a stale pitch, or a model that is not signed in refuses the whole run with 422/409 before any image is touched). With no body it behaves as before: every drawn image is redrawn plainly. A picked idea or format is drawn as it is (no critique, no twist). `GET /api/image-formats?room=slot&kind=` is a middle slot's menu: its ways to draw it plus the whole meme bank.

*Redraw all images* on the brand kit card asks first and says how many images it will redraw.

**Priorities** is the chart of what to favor or avoid: opening styles, meme formats, image kinds, colours, medium, cast and staging as chips that cycle *neutral, prefer, avoid*. It lives on the post (`Project.image_priorities`) over the persona's defaults (`Persona.default_image_priorities`, set with *Make this my default for every post*), through `GET/PUT /api/projects/{id}/image-priorities`. `images/priorities.py` is the only place it is built and applied, with no model call: an avoided opening style leaves what Auto may pitch and a preferred one is pitched first; avoided looks leave a redraw's random experiments and preferred ones come up four times as often (`remix.choose_tweaks(priorities=)`); and every pitching room is told in one line what the author prefers and does not want. A pin on one image still wins, and nothing is ever filtered down to an empty menu. An unsaved chart survives switching tabs, and *Reset to persona defaults* brings back the persona's chart.

**Image quality per persona:** `Persona.image_quality` (`lean` | `max`, empty = the app setting) overrides *Settings → Image candidates* for that persona's posts. It is applied per job through a context variable (`config.image_quality`, read with `config.fanout`), so two personas can draw at different widths at once without touching the global settings.

**Card shortcuts:** *Draw next idea* sits on the Ideas board (one place for every idea), and *Redraw options* is the caret beside *Redraw*.

## Redraw that improves

`images/remix.py` is the only place a redraw experiment is defined, and every image goes through it. A redraw first critiques the current image (`brainstorm`, `ImprovementPlan`, `prompts/image_improve*.md`, effort `effort_image_improve`; the PNG is sent when the connection can show images, else its source), then draws the same idea with those fixes plus one or two experiments:

| Dimension | Options | Applies to |
| --- | --- | --- |
| Colours (`palette`) | inferno, viridis, ocean, sunrise pastel, forest, one flame on grey, magma noir, candy pop, blueprint, sepia print (house ramps only for openers and memes) | every image |
| Who is in it (`cast`) | dogs, stylized people, no characters | illustrations, visual-metaphor openers, memes |
| Staging (`staging`) | close-up, wide shot, isometric, top-down, before/after split, strict symmetry, diagonal | illustrations, diagrams, visual-metaphor and data-art openers |
| Medium (`medium`) | flat vector, paper cut, line art, soft 3D clay, woodcut/risograph | illustrations, icons, visual-metaphor and data-art openers |

- `choose_tweaks` picks the experiments with no model call, from the dimensions that suit the image (`remix_dimensions`), skipping what the last eight redraws tried (`ProjectImage.remix["recent"]`). A brand-kit palette is never replaced at random; a palette you pin in **Remix** is.
- `POST /api/images/{id}/redraw` takes `tweaks` (`{"palette": "viridis", "cast": "dogs"}`), `improve` (false = only the twist) and `note` (your steer). `GET /api/remix-options` lists the catalog.
- Picking a stored idea or a format, *Draw next idea* and a new round draw what you chose as it is: no critique and no experiment. **Builds on** and **Redraw all images** redraw plainly too. A failed critique never fails the redraw.
- **The judge's fix is not wasted.** When the room's judge names a fix that was not applied (the picture scored well enough), it is kept (`Drawn.fix`, the finalist's `fix`, `ProjectImage.remix["pending_fix"]`), and the first Redraw uses it as its plan with no critique call (`remix.plan_from_fix`). Later redraws critique the new picture. The critique also runs only when the redraw draws the picture on show again (`ImageService._redraws_current`).

## Images that build on each other

Two images that tell one story (a single fitted line, then the same points split into groups for Simpson's paradox) must look like the same data taken further.

- The planner sets `builds_on` on an image slot to the id of the earlier image it extends (`ImageSlot.builds_on`); `normalize_slots` keeps only links to an earlier image still in the post.
- The later image waits for the earlier one (in a new post and in *Redraw all* alike: both use the one scheduler in `images/schedule.py`), then is designed with that image's source in the prompt (`ImageService._builds_on`): a chart copies the base chart's data rows, scales, colours and size; other kinds reuse the palette, shapes, labels and layout.
- **Builds on** on the card links or unlinks an image (`POST`/`DELETE /api/images/{id}/build-on`). Redrawing the earlier image offers **Redraw them to match** (`POST /api/images/{id}/redraw-dependents`).
- The opening image and the closing meme stand on their own. An upload can be a base: the later image is shown the picture (`ImageService._upload_base`). Building on is drawn with no random twist (it would fight "same colours as the base").

## Drawing several images at once

Writing a post and *Redraw all* (Image studio, a brand-kit change) share one scheduler, `images/schedule.draw_images`: five images at a time (`CONCURRENCY`; each model connection still caps its own calls: Claude Code runs 3 processes, ChatGPT 3, and the API retries rate limits), plus the closing meme, which never queues for a slot (it is mostly drawn by code, and should be under way while the opener is judged). The closing meme waits only for the opener's decision (see *Meme sandwich*), and an image that builds on another waits for that one's new picture when both are in the run (a cycle is never waited on). Inside one image whose candidates are all painted (an in-body painting, a painted meme), once one is drawn the others get two more minutes (`base.STRAGGLER_GRACE`, `gather_with_grace`); a painting still running then is stopped and the room judges what it has, so one slow painting no longer holds up the picture.

**Progress as it happens.** Every room reports its stages ("Pitching ideas", "Drawing 3 candidates", "Judging", "Refining the winner") through `ImageService.create(progress=)`; the rooms call `signals.stage`, which reaches the caller's sink through a ContextVar, so no room signature changed. A single-image job turns them into its progress bar and message (the card's busy pill shows both); a post or *Redraw all* streams them as `image_progress` events (`{image_id, message, progress}`), and `image_ready` when each image is done. The generation view shows each image as soon as it is ready, and what the others are doing.

**Cards never spin forever.** `GET /api/projects/{id}/image-jobs` lists the jobs drawing the post's images (`JobManager.start(image_ids=)`) with the images each has still to finish and their latest stage, so every card shows busy, with its progress, after a reload and while Image studio or *Redraw all* runs. If a job's event stream drops, `useJob` checks `GET /api/jobs/{id}` a few times with backoff: a running job is followed again from the last event, an ended one finishes, and a job the server no longer knows (it restarted) fails with "Lost track of this job", which frees the card.

## Text that follows the image

An image and the sentences around it should agree (`writer/image_text.py`, `writer/add_image.py`).

**Every change to what an image shows is followed by the text.** The sentences around an image are checked when what it shows changed: another idea, format, meme or opening words, data origin, or picture, or an **Edit** that changed the caption. `describe_image(..., substance=True)` leaves out the alt text and caption, which every redraw rewords, so a plain Redraw of the same idea, or a *Redraw all* that only rewords alt text, makes no text call. When something did change, Claude gets what each image was and is now (`describe_image`) and returns small find/replace edits to any sentence that described the old picture (`prompts/image_text_sync.md`). Most changes need none.

| Change | How the text follows |
| --- | --- |
| Redraw, Ideas, Edit, Builds on | In the same job (`_image_job`) |
| *Redraw all*, Image studio, *Redraw them to match* | In the same job, only for images whose substance changed |
| **Replace** | The answer carries `text_job_id`: a job reads the picture (one vision call, stored as `ProjectImage.description` so `describe_image` can compare uploads too) and then matches the text |
| A finalist picked, a version restored, **Words** | The picture changes at once with no model call; when what it shows changed, the answer carries `text_job_id`, a job that matches the text (`_follow`) |
| A chart switched between real and illustrative | Inside the `chart_data` job, folded into the switch's undo point |
| A hands-on *Rerun code*, a feedback tweak's own redraws, an upload's restore of the same picture | Not checked (nothing the text says changed, or the tweak already edited the text) |

All of them go through one helper, `writer/image_text.follow_image_change(before=snapshot(image), after=...)`. When text changes, the card (or the brand kit card, for Image studio jobs) shows **Text updated to match** with what changed; **Undo last change** reverts it (`Project.revisions`, kind `image`), and after a chart switch the card's **Undo** reverts the text, the picture and the kind together. The check never fails the image change (`text_error`). While another text job runs it is skipped and the card says so quietly (`text_skipped`).

**Add an image at a highlight.** Highlight text in the Preview (or the Markdown editor) and click **Add image** (`POST /api/projects/{id}/images`, job `add_image`). Claude (`prompts/image_add.md`) picks the kind, what it shows, the paragraph or sentence it follows and any adjacent sentence to change. Code picks a safe break (`place_placeholder`: never inside a code block, list, table or quote, never between a lead-in and its example, never after the closing meme), adds the next `imgN` slot to the plan and puts the row in reading order. At most 22 images per post. **Undo last change** takes the image and its text edits out together.

## The Cartoon Character Kit

The author's own Cartoon Character Kit (sheets in the reference library's `Cartoon Character Kit/` folder) is used for two things:

- **Painted meme settings** (`images/memes/settings.py`). The kit's meme setting sheet paints the places famous memes happen: the street of *Distracted*, the garden of *Is this a...?*, the burning room of *This is fine*, the meadow of *Right? Right?*, the basement of *Pointing twins*. A staged format with a setting is drawn over that painting, enlarged and only lightly softened (`SETTING_BLUR`), so it still reads as the place the meme happens, with the code-drawn cast in front.

- **Style sheets for paintings** (`images/paint_refs.py`). When GPT paints a scene with characters or a meme, it is shown a crop of the kit's people panel (plus the dog, cat or robot panel when one is cast) to match the kit's bold inked comic look, never its characters; a painted meme is also shown its format's setting tile, unblurred (`PAINT_SETTINGS`, `setting_png`).

The code-drawn cast never comes from the kit (it is our own figure library), and the kit's characters are never sent to the designer or the judge. The kit's meme sheets, which show real people, are only cut for their painted settings, and the pose sheet is never shown to anyone. Nobody's likeness is drawn photographically: a famous meme is a stylized cartoon homage of its original ([the homage rule](#the-scene-bible-and-the-homage-rule)), and everything else uses our own cast. Without the kit on the machine, every format keeps its code backdrop and paintings go out with the brief alone.

## Quality loop

### The reference library

`images/references.py` (`ReferenceLibrary`) reads a folder of example images the author collected as the quality bar: `Settings.image_reference_dir`, by default `examples/` at the repository root in development (`%LOCALAPPDATA%\Inferno Ghostwriter\references` in the packaged app). One subfolder per category: `Meme`, `Data Art`, `Data Viz Jokes` (chart jokes; `Cartoon Jokes` is the old name), `Cheatsheets`, `Others` (diagrams) and `Cartoon Character Kit`. Besides being the judge's references, the character kit, the author's ChatGPT data art and the cheat sheet are shown to GPT as style sheets when it paints. `MEME_REFERENCES` maps every famous meme format to the file-name prefix (or prefixes) of the picture that shows its original; a format with no such file is judged and painted from its written scene alone. The images are third-party memes and art, so the folder is **git-ignored and never shipped**; nothing depends on it. Without it, the judge simply has no references and the compare galleries show only our side.

### Galleries

Each gallery is free (no model calls) and writes into `data/` (git-ignored):

| Command (in `backend/`) | Shows |
| --- | --- |
| `uv run python scripts/meme_gallery.py [--compare] [--refs DIR]` | every meme format; `--compare` puts each next to its original from the reference library with the scene checklist the judge scores it against, says which originals the library lacks, and lists the paint-only formats. `--real --yes` makes real memes for your latest posts (costs money). |
| `uv run python scripts/art_gallery.py [--compare]` | every data-art engine in light and dark schemes, the crop band marked; `--compare` adds the `Data Art` references; `--shapes all` gives every silhouette a row, `--colour turbo` (or `plasma`, `ramp`) sets the colour dial, `--tile 1600` renders full size |
| `uv run python scripts/diagram_gallery.py [--compare] [--extras]` | every diagram template with sample content; `--compare` adds the `Others` references, `--extras` the list layouts and each new template's smallest and largest fills |
| `uv run python scripts/slide_gallery.py [--icons] [--layouts] [--canvases ...] [--spec FILE]` | the sample slides in two schemes with what the slop check says about each, each also as a `.pptx`; the named layouts on each of `--canvases` (default 16:9 and 1:1; `--layouts` draws only them), `--icons` adds a sheet of every icon, `--spec` checks and draws a slide spec of your own |
| `uv run python scripts/figure_sheet.py` | three pages (`--page poses\|expressions\|extras`): every figure style in every pose and expression, then every accessory, prop, close-up, outfit, hair and meme look |
| `uv run python scripts/opening_gallery.py` | every opening template with canned words, the crop band marked; `--palette "#0b1d2a #38bdf8 #f472b6"` shows a brand palette |
| `uv run python scripts/paint_prompts.py [--refs DIR] [--only opening\|body\|meme] [--format ID]` | every painting brief (one per paintable meme format), the request Codex receives and the pictures attached (originals, style sheets, settings, layouts) |

Review them by eye after any change to a format, engine, template or figure.

### Eval

```bash
uv run python evals/image_quality.py --demo   # free wiring check
uv run python evals/image_quality.py --yes    # real openers and memes for eight posts (costs money)
uv run python evals/image_quality.py --yes --posts 4 --only body   # in-body diagrams only
```

Is the judge consistent? `evals/judge_consistency.py` re-judges a run's opening-image sheets twice, in order and reversed, and reports how often the winner stays the same, the mean score change and how often the picture read first wins (ties for first are counted apart):

```bash
uv run python evals/judge_consistency.py --demo   # free wiring check on the latest run (the canned judge ties every picture)
uv run python evals/judge_consistency.py --yes    # the real judge: two vision calls per post (costs money)
```

Each run writes a contact sheet with the finalists, the judge's readings, scores and fixes, and seconds per image (for a diagram also what it filled: template, items, notes, highlight, takeaway, edge labels), and saves `results.json`, so two runs can be compared before and after a change.

### How often the first picture ships

```bash
uv run python scripts/image_history.py              # free: reads a copy of your own database, sends nothing anywhere
uv run python scripts/image_history.py --recent 8 --json out.json
uv run python scripts/image_history.py --since 2026-12-19   # only posts started on or after a date
```

It prints, per kind of image, how often the picture on show is still the first draft (over every post and the latest ones), the same split by what made the first draft, the same with bulk runs set aside (versions of three or more images made within two minutes, as with *Redraw all*, say the set was redone, not that one picture missed), how often you ended on a finalist the judge ranked lower, and per persona the opening styles and meme formats the rooms will be told you keep or pass over. Run it before and after a change meant to improve first attempts.

### What each action costs

```bash
uv run python scripts/usage_report.py --actions   # free: every card action once on a demo post, through the real API
```

It prints the model calls each card action makes (Redraw, Redraw options, each Ideas action, Edit, Words, Source, a Freeform redraw, finalist pick, Replace, editing and redrawing an upload, Builds on, Undo). Run it before and after a change that touches the image flow. `tests/api/test_image_actions.py` pins the budgets that matter:

- a picked meme idea makes no drawing call, and a picked in-body idea makes one
- a plain Redraw makes no text call
- the first Redraw after a fresh run uses the judge's saved fix
- editing or redrawing an upload takes one call
- every room ranks its pitches (one text call) and judges what it draws, even a single picture (one vision call); a refined winner costs one more small vision call
- a diagram's second layout costs nothing (code draws it from the same fill), and a new post makes one `image briefs` call for all its in-body images
- Replace reads the picture once (one vision call) and checks the text at most once

`tests/api/test_image_source.py` pins the rest: applying a hand-edited source or new colours to a code-drawn picture makes no model call (only the text check when what it shows changed), a painting's prompt is painted once as written, and an Edit of an uploaded SVG or photo takes one call.

## The kind table

`images/kinds.py` (`KindSpec`, `KINDS`) is the one place per-kind rules live: label, room, whether GPT may paint it and at what size, render width, lint mode, what it may be redrawn as, and what a redraw may vary. `body.PAINTABLE`, `body.KIND_OPTIONS`, `remix.KIND_DIMENSIONS` and `api.image_room.KIND_LABELS` are views of it, and `ImageOut.kind_label` sends the label to the app. To add a kind, add it to `writer.schemas.ImageKind` and `KINDS`, then teach its room to draw it.

## Adding a style or template

- **An opening style:** add an `OpeningStyle` to `STYLES` in `images/opening/styles.py` (`builder`: `svg`, `template` or `meme`; `suits`; `templates`; `needs_data`; `thumbnail_fit`). An SVG style also needs its drawing rules in `SVG_RULES` in `room.py`. Add canned pitch words to `_DEMO_OPENING_CONCEPTS` in `demo.py`.
- **An opening template:** a layout function in `templates.py` (or a chart in `charts.py`) that draws on a `Canvas`, a `Template` entry with its limits, listed on its style, and a canned build in `DEMO_OPENING_BUILDS` in `demo.py`. The tests render every template and check its text stays in the crop-safe band.
- **A diagram template:** a typed spec in `images/diagrams/specs.py`, a layout in `templates.py` or `flows.py` registered in `TEMPLATES` with its "use when" and "looks" lines, the relations it shows in `_FITS` (and in `briefs.RELATION_TEMPLATES`, best first, so a slot with that relation reaches it), sample content in `samples.py` (with a takeaway) and its smallest and largest fills in `EXTRAS`. Give it a `*_height` function if its height follows its content. Then run `uv run python scripts/diagram_gallery.py --extras --schemes inferno:light_gray viridis:white magma:near_black` and look at every picture: the tests check that text fits its box and stays on the canvas, not that the drawing is balanced.
- **A data-art engine:** a module in `images/art/` that draws only data marks with `palette_for(params, scheme)` colours, an entry in `ENGINES` (the one line Claude reads when choosing), `_DRAW` and `specs.EngineId`, a paragraph in `prompts/opening_build_art.md`, and a row in the topic tables there and in `opening_ideas.md` when its shape hints at a topic (`TOPIC`).
- **A silhouette:** a function in `images/art/masks.py` that returns a `Mask`, listed in `MASKS`, `specs.ShapeId` and `masks._HINTS`.
