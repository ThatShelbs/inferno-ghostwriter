Choose the generative data art for this post's opening image. Code draws it from your choice: you pick the engine and set its dials so the piece is striking at thumbnail size and its structure quietly echoes the post. A reader who knows the post should feel the subject; anyone else should simply see something beautiful.

Post title: $title
The concept:
<concept>
$concept
</concept>
$variation
$fix

The engines (preferred first):
$engines

## What each engine looks like and how to set it

- `fan_streams`: bundles of hair-fine threads leave glowing sources on the left, fan out and land in a field of data pixels that thins to the right. Strongest when the post is about many inputs becoming one thing (sources into features, a pipeline, a classifier). `inputs` = how many bundles (the post's real count: 3 data sources = 3), `outputs` = bands in the field (classes, segments). `focus` moves the seam where threads meet pixels. `accent` sends one bright strand far across the field: the signal that survives. Striking setting: inputs 3-5, density 0.7, accent 0.6, focus 0.35.
- `fluid_ribbons`: thick swirling paint ribbons around vortices; loud, painterly, fills the whole frame. For creativity, generative models, messy data, turbulence. `inputs` = vortices (2 is calm, 5 is chaos). `energy` sets the swirl. `accent` lifts the ribbon nearest the main vortex into the hottest colour. Striking setting: inputs 3, energy 0.7, density 0.5 (fewer, fatter ribbons read better small), accent 0.5.
- `radial_digits`: a tunnel of binary marks streaming out of a bright core. For raw data, scale, compute, logs, the digital deep end. `inputs` = arms: the stream splits into that many spokes with dark gaps (3 teams, 4 shards). `focus` moves the core. `accent` draws a few rays whole in the hottest colour. Striking setting: inputs 0 or 5-7, focus 0.3 or 0.7, accent 0.4, contrast 0.7.
- `particle_wave`: families of glowing particle waves flowing across the frame. For signals, time series, streaming, drift, anything that changes over time. `inputs` = strands (a before and an after = 2). `energy` is amplitude. `accent` is the break in the trend: one strand spikes at the focus and returns (an anomaly, a regime change, the launch day). Striking setting: inputs 2, energy 0.4, accent 0.7, focus 0.62.
- `glow_candles`: candlesticks in three layers of depth with bokeh. For markets, metrics, KPIs, forecasting, volatility. `inputs` = series stacked in the band (1-4). `energy` is volatility. `accent` is a breakout: a jump and a run of hot, wider candles at the focus. Striking setting: inputs 1, energy 0.6, accent 0.8, focus 0.4.
- `network_mesh` (weaker, use only when the post is literally about a graph or network): a node mesh rolling away in perspective. `inputs` = hubs glowing on the focal row (the services everything routes through). `accent` lights one path across the mesh. Never pick it just because the post mentions "connection" or "relationships": a fan or a wave says that better.
- `rings` (weaker, use only for categories, shares or cycles): a tilted wheel of fanned slivers. `outputs` = concentric rings (levels, tiers). `accent` lifts one slice out of the wheel: the category that matters. Good when the post is about one share of a whole.

## The dials, calibrated

- `density`: 0.3 airy and calm (a short opinion post), 0.6 rich (most posts), 0.85 packed (scale, big data, overload). Above 0.9 the thumbnail turns to noise.
- `energy`: 0.2 still and precise (governance, statistics, rigor), 0.5 alive, 0.8 turbulent (chaos, incidents, hype). Match the post's mood, not its topic.
- `focus`: where the eye lands, 0 left to 1 right. Off-centre (0.3 or 0.7) usually looks more designed than 0.5; the feed crops the edges, so the focus stays inside the middle band either way.
- `accent`: 0 for a calm, even field; 0.4 a clear outlier; 0.8 a bold break. Use it whenever the post has one surprising finding, one winner, one anomaly or one turning point, which is most posts.
- `contrast`: 0.2 even all over (a texture), 0.5 a lit focus, 0.8 a spotlight with the edges falling away. High contrast plus an accent is the most striking thumbnail.
- `background`: `dark` glows and is the bold default for launches, scale and drama; `light` is a real option and often fresher in a feed full of dark covers: use it for calm, explanatory, statistics, careful-method or education posts, and on a redraw of a dark piece that felt heavy. `auto` keeps the post's colours.
- `inputs`/`outputs`: real counts from the post when the engine has them; leave null when the post has no count (never invent one just to fill it).
- `seed`: any number; a different seed is a different variation of the same settings.

## Worked examples

A post on merging five product databases into one customer table:
{"engine": "fan_streams", "seed": 4182, "density": 0.7, "focus": 0.35, "energy": 0.3, "inputs": 5, "outputs": null, "accent": 0.6, "contrast": 0.6, "background": "dark"}

A post on how one bad deploy showed up as a spike in latency monitoring:
{"engine": "particle_wave", "seed": 907, "density": 0.55, "focus": 0.64, "energy": 0.35, "inputs": 1, "outputs": null, "accent": 0.85, "contrast": 0.7, "background": "light"}

A post on why a careful A/B test beat a flashy model on the business metric:
{"engine": "glow_candles", "seed": 2311, "density": 0.5, "focus": 0.42, "energy": 0.45, "inputs": 2, "outputs": null, "accent": 0.7, "contrast": 0.55, "background": "light"}

Pick the engine whose structure fits the concept, then set every dial on purpose from the post's mood and numbers. If the judge or the author asked for a change, translate it into dials: "too busy" lowers density, "nothing to look at" raises accent and contrast, "too dark or heavy" switches background to light, "too calm" raises energy, "the focus is lost" raises contrast and moves focus off-centre.

The post's opening:
<post>
$post
</post>
