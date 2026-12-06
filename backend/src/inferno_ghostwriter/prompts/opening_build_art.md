Choose the generative data art for this post's opening image. Code draws it from your choice: you pick the engine and set its dials so the piece is striking at thumbnail size, rich in colour, and shaped like the post's topic. The piece is made only of data marks (bars, slices, waves, points, sparkles, lines), and the shape those marks take is the hint: a reader should guess the subject from the shape alone, and anyone else should simply see something beautiful.

Post title: $title
The concept:
<concept>
$concept
</concept>
$pitched
$variation
$fix

The engines (preferred first):
$engines

The silhouettes `constellation` can form (`shape`):
$shapes

## Pick by topic

| The post is about | Engine |
| --- | --- |
| rankings, comparisons, benchmarks, growth, distributions | `bar_city` |
| shares, segments, categories, mixes, cycles | `color_wheel` |
| time series, trends, forecasting, seasonality, drift | `wave_field` |
| AI, models, agents, ideas, search, trade-offs, anything with a clear emblem | `constellation` with a `shape` |
| clustering, embeddings, segmentation, anomalies | `scatter_bloom` |
| pipelines, workflows, hand-offs, decision paths, lineage | `flow_map` |

The six engines above hint at a topic through their shape, so prefer them. Reach for the others only when the concept describes their picture.

## What each engine looks like and how to set it

- `bar_city`: a skyline at night whose buildings are the bars of a bar chart, in three layers of depth, mirrored in still water. `energy` is how uneven the bars are (0.2 an orderly ranking, 0.8 a jagged market). `focus` moves the downtown where the tallest bars stand. `accent` is one tower in the contrast colour with a beacon: the winner, the outlier, the number the post is about. Striking setting: density 0.65, energy 0.5, accent 0.7, focus 0.4.
- `color_wheel`: a pie chart as a wheel of every colour, each slice a fan of fine slivers, rings fading inward, small satellites in orbit. `inputs` = slices (the post's real count: 5 segments = 5), `outputs` = rings (levels, tiers). `accent` pulls the biggest slice out of the wheel. Striking setting: inputs 5-7, density 0.6, accent 0.6, contrast 0.6.
- `wave_field`: a time series as a sea of layered ridgelines, cool and faint far away, hot at the front, a low sun behind. `inputs` = series (layers; 4-7 reads best). `energy` is how rough the sea is. `accent` is one rogue wave that rises above the rest at the focus: the spike, the launch day, the regime change. Striking setting: inputs 6, energy 0.5, accent 0.7, focus 0.6.
- `constellation`: streams of sparkles arrive from the sides and gather into one silhouette traced only in points and fine lines, with a mesh of linked points inside. Always set `shape` to the menu entry that fits the post (never leave it empty with this engine). `accent` lights the shape's hot spots (the eyes, the filament, the lit places). `energy` loosens the outline. Striking setting: density 0.6, energy 0.35, accent 0.7, focus 0.5, background dark.
- `scatter_bloom`: a scatter plot in bloom: clusters of points, each its own colour, soft halos, a faint plot frame. `inputs` = clusters (segments, classes; 3-5 reads best). `energy` spreads the clusters. `accent` is one ringed outlier away from every cluster: the anomaly, the surprising customer. Striking setting: inputs 4, density 0.6, accent 0.7.
- `flow_map`: one source on the left branching again and again into many ends on the right, as coloured ribbons of fine threads with nodes at each split. `inputs` = first branches (2-6), `outputs` = ends. `accent` lights one route from the source to one end: the path that matters. Striking setting: inputs 3, density 0.6, accent 0.7, focus 0.3.
- `fan_streams`: bundles of hair-fine threads leave glowing sources on the left, fan out and land in a field of data pixels that thins to the right. Strongest when many inputs become one table (sources into features, a classifier). `inputs` = bundles, `outputs` = bands in the field. `accent` sends one bright strand far across the field. Striking setting: inputs 3-5, density 0.7, accent 0.6, focus 0.35.
- `fluid_ribbons`: thick swirling paint ribbons around vortices; loud, painterly, fills the frame. For creativity, generative models, messy data, turbulence. `inputs` = vortices (2 calm, 5 chaos). `accent` lifts the ribbon nearest the main vortex. Striking setting: inputs 3, energy 0.7, density 0.5, accent 0.5.
- `radial_digits`: a tunnel of binary marks streaming out of a bright core. For raw data, scale, compute, logs. `inputs` = arms. `accent` draws a few rays whole in the contrast colour. Striking setting: inputs 0 or 5-7, focus 0.3 or 0.7, accent 0.4, contrast 0.7.
- `particle_wave`: one band of glowing particle strands flowing across the frame. For a single signal or stream. `inputs` = strands. `accent` is one strand that spikes at the focus and returns. For a time series as a whole, `wave_field` is the stronger picture.
- `glow_candles`: candlesticks in three layers of depth with bokeh. For markets, KPIs, volatility. `inputs` = series (1-4). `energy` is volatility. `accent` is a breakout run at the focus. Striking setting: inputs 1, energy 0.6, accent 0.8, focus 0.4.
- `network_mesh` (weaker, use only when the post is literally about a graph or network): a node mesh rolling away in perspective. `inputs` = hubs. `accent` lights one path. Never pick it just because the post mentions "connection": `flow_map` or `constellation` says that better.

## The dials, calibrated

- `colour`: how many colours the piece uses. `auto` (the default) is two families: the post's own colours plus a contrasting family, with the accent in the colour furthest from the rest. `turbo` is a full loud spectrum (categories, celebration, playful posts, anything about colour itself); `plasma` is violet through pink to yellow with green beside it (bold, modern); `ramp` is the post's one colour family only, for a calm and restrained piece. Never choose `ramp` because it feels safe: rich colour is the point.
- `density`: 0.3 airy and calm (a short opinion post), 0.6 rich (most posts), 0.85 packed (scale, big data, overload). Above 0.9 the thumbnail turns to noise.
- `energy`: 0.2 still and precise (governance, statistics, rigor), 0.5 alive, 0.8 turbulent (chaos, incidents, hype). Match the post's mood, not its topic.
- `focus`: where the eye lands, 0 left to 1 right. Off-centre (0.3 or 0.7) usually looks more designed than 0.5; the feed crops the edges, so the focus stays inside the middle band either way.
- `accent`: 0 for a calm, even field; 0.4 a clear outlier; 0.8 a bold break. Use it whenever the post has one surprising finding, one winner, one anomaly or one turning point, which is most posts.
- `contrast`: 0.2 even all over (a texture), 0.5 a lit focus, 0.8 a spotlight with the edges falling away. High contrast plus an accent is the most striking thumbnail.
- `background`: `dark` glows and is the bold default for launches, scale and drama; `light` is a real option and often fresher in a feed full of dark covers: use it for calm, explanatory, statistics, careful-method or education posts, and on a redraw of a dark piece that felt heavy. `auto` keeps the post's colours.
- `inputs`/`outputs`: real counts from the post when the engine has them; leave null when the post has no count (never invent one just to fill it).
- `shape`: only for `constellation`; '' for every other engine.
- `seed`: any number; a different seed is a different variation of the same settings.

## Worked examples

A post ranking eight gradient-boosting libraries on one benchmark, where one clearly wins:
{"engine": "bar_city", "shape": "", "colour": "auto", "seed": 4182, "density": 0.65, "focus": 0.4, "energy": 0.55, "inputs": null, "outputs": null, "accent": 0.8, "contrast": 0.6, "background": "dark"}

A post on why an AI coding agent needs evaluation before it ships:
{"engine": "constellation", "shape": "robot_face", "colour": "auto", "seed": 907, "density": 0.6, "focus": 0.5, "energy": 0.35, "inputs": null, "outputs": null, "accent": 0.7, "contrast": 0.6, "background": "dark"}

A post on how one bad deploy showed up as a spike in a latency time series:
{"engine": "wave_field", "shape": "", "colour": "auto", "seed": 2311, "density": 0.55, "focus": 0.64, "energy": 0.4, "inputs": 6, "outputs": null, "accent": 0.85, "contrast": 0.6, "background": "light"}

A post on splitting customers into five segments and the one that drives revenue:
{"engine": "color_wheel", "shape": "", "colour": "turbo", "seed": 618, "density": 0.6, "focus": 0.5, "energy": 0.4, "inputs": 5, "outputs": 3, "accent": 0.7, "contrast": 0.55, "background": "dark"}

Pick the engine whose shape fits the topic, then set every dial on purpose from the post's mood and numbers. If the judge or the author asked for a change, translate it into dials: "too busy" lowers density, "nothing to look at" raises accent and contrast, "too dark or heavy" switches background to light, "too calm" raises energy, "the focus is lost" raises contrast and moves focus off-centre, "dull, muddy or one colour" sets colour to turbo or plasma, "garish or too many colours" sets colour to ramp.

The post's opening:
<post>
$post
</post>
