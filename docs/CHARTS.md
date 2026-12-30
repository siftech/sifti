# Charts

sifti's charts, and the conventions any chart built on sifti follows.

## The contract

1. **Plotly only.** A chart lives in `src/sifti/<topic>.py`, imports plotly
   but never Dash, and returns a `plotly.graph_objects.Figure`. It works in a
   notebook and in an app.
2. **CapWords name, standard frames in.** `RegardBar(summary, ...)`, not
   `make_regard_bar(...)`. The first parameters are standard frames, guarded
   with `@validates(...)`. Everything else is keyword-only.
3. **Shared keywords.** Accept `**style: Unpack[StyleKwargs]` (`h`, `w`, `c`,
   `title`, `theme`, `margin`, `graph`) and finish with
   `return apply_style(figure, style)`. That one call is what makes `graph=`
   (auto-wrapping in a WebGraph) and `margin=` work for every chart, so never
   post-process a figure returned by another chart: with `graph=` it's a Dash
   component, not a figure. `apply_style` also rejects keywords it doesn't
   know with a `TypeError`, so a typo or a misplaced graph keyword fails
   loudly; `id`, `interactive`, `scroll_w` and the like belong to the graph
   (`graph={"id": ...}`), not the chart. Never collect extra keywords into
   `**style` that `StyleKwargs` doesn't declare.
4. **Colors come from the theme, never literals.** No hex codes in chart code.
   - Poles: `theme.pole_color("opposed")`; red for negative, blue for positive.
   - Continuous scores: `theme.diverging_scale()` (or the template's
     `"diverging"` colorscale), with `range_color=(-1, 1)` so 0 is always neutral.
   - Concepts: `current_concept_colors(colors)`, falling back to
     `assign_concept_colors(...)` on the concepts being drawn. Overflow concepts
     use `colors.others_color`.
   - A single series with no color meaning: `theme.app.marks` (or `c` if given).
   - Text drawn over data (an inner title, labels on a heatmap) takes its color
     from what's behind it, not the page: black or white, whichever has more
     contrast against that background (see `_readable_on` in `timeline.py`),
     with a translucent backing if the data behind it varies.
5. **One meaning per color, per chart.** Color encodes *either* concept *or*
   polarity. A chart needing both shows concepts by position (grouped bars,
   facets) and polarity by red and blue.
6. **Labels.** Label marks by `label_column(frame)`: `concept` when a lexicon
   has been applied, else `term`.
7. **Interactivity.** Small charts with nothing to hover (gauges) call
   `set_interactive(figure, False)`. `WebGraph` follows that preference.
   Charts whose series cross (the drift chart's ribbons) can call
   `set_emphasis(figure)`: hovering a trace, its legend entry, or a label
   named for its legend group (an annotation's `name`) fades every other
   group to a fifth, until the mouse leaves (sifti.js, in the page; traces
   and labels without a group stay as they are).
8. **Click data.** Put each mark's identifying keys (concept or term, `doc_id`,
   ...) in `customdata`, and document the order in the docstring under
   "Click data:". Dash callbacks read `clickData["points"][0]["customdata"]`
   to drill down, without the chart knowing anything about callbacks.
9. **Empty input is not an error.** Return a figure with no points; `WebGraph`
   shows an empty-state message in its place.
10. **Count large data in Python, not in the browser.** Plotly's histogram
    traces ship every row to the browser and count there: about 18 MB of JSON
    for half a million regard mentions. If a chart's input can be that large,
    aggregate first and send the counts: `time_bin_edges`, `binned_counts`, and
    `density_grid` in `timeline.py` do this for time series. Any selection a
    user makes is still filtered against the full frame on the server
    (`rows_in_selection`).
11. **Layout in pixels needs the drawn size.** A chart that positions things
    in pixels (rows of fixed height, labels at fixed offsets) must call
    `style = adopt_graph_size(style)` first, so a size given only to the graph
    (`graph={"h": 300}`) is the size it lays out for; otherwise plotly scales
    the figure to fit, and every pixel gap shrinks with it.
12. **Category labels can be shortened.** Charts with category labels accept
    `max_label_chars` and shorten only the *drawn* labels, via
    `shortened_ticks` or `truncate_label`: categories, hover, and click data
    keep the full names, so two labels that start alike still mark two rows.
    Shorten the name before appending anything (like significance stars), so
    the appendage always survives.
13. **Charts that test categories share one interface and one glyph.**
    Accept `significance=` (`"zero"`, `"rest"`, `"baseline"` with
    `baseline=`, or the caller's own p-values), `stars_by=`,
    `significance_display=`, and `show_untested=`; run the matching test from
    `sifti.stats`; turn the results into marks with `significance_marks`;
    and draw each with `draw_significance`, which puts sifti's glyph (see
    `sifti.glyphs`: a triangle up or down with one to three dots, or
    the dots alone when undirected) at whatever point the chart chooses. A
    new chart only decides *where* glyphs go: between an axis and its labels
    (box, diverging), beyond a label (rank), on a ring (polar). Untested
    categories get a muted placeholder, never a blank that reads as "not
    significant". Glyphs are shapes, drawn only for significant results, so
    a chart with hundreds of rows stays fast.
14. **Charts that test categories also record findings.** Build `Finding`s for
    the significant results (see `box_findings` and friends in `findings.py`)
    and call `attach_findings(figure, findings)` before `apply_style`. Their
    sentences come from fixed templates filled with the test's own numbers,
    never generated text. `WebGraph` stamps them with the chart's id and
    anchor, so a `FindingsList` can link back.

## Skeleton

```python
from typing import Unpack

import pandas as pd
import plotly.graph_objects as go

from ..frames import REGARD_SUMMARY, validates
from .colors import ConceptColors, assign_concept_colors, current_concept_colors
from .basic import shortened_ticks
from .style import StyleKwargs, apply_style, label_column
from .theme import current_theme


@validates(summary=REGARD_SUMMARY)
def ExampleBar(
    summary: pd.DataFrame,
    *,
    top: int = 10,
    max_label_chars: int | None = None,
    colors: ConceptColors | None = None,
    **style: Unpack[StyleKwargs],
) -> go.Figure:
    """One bar per concept (or term), longest first.

    max_label_chars shortens the drawn labels; hover keeps the full text.

    Click data: [label]
    """
    theme = current_theme(style.get("theme"))
    label = label_column(summary)
    shown = summary.nlargest(top, "n_mentions")
    concept_colors = current_concept_colors(colors) or assign_concept_colors(
        shown[label],
        theme=theme,
    )
    figure = go.Figure(
        go.Bar(
            x=shown["n_mentions"],
            y=shown[label].astype(str),
            orientation="h",
            marker_color=[concept_colors.color_of(value) for value in shown[label]],
            customdata=shown[[label]].astype(str),
        ),
    )
    figure.update_yaxes(**shortened_ticks(shown[label].astype(str), max_label_chars))
    return apply_style(figure, style)
```

## Testing a chart

Tests that build figures need plotly installed; keep the data work (binning,
statistics, label shortening, layout arithmetic) in plain functions so it can
be tested without it. Test data must be valid standard frames: if a test
changes regard scores, rerun `compute_regard_flags` so the pole flags still
agree with them, or validation will rightly refuse the frame.

    With three or more groups, they also run an **omnibus test** across all
    of them at once (`category_omnibus`, `lean_omnibus`, `pole_omnibus` in
    `sifti.stats`, each matching the chart's per-category test) and record
    it with `attach_omnibus`. `WebGraph` shows its sentence, either way it
    came out, under the description: a scattering of glyphs on a chart whose
    groups don't differ overall shouldn't be over-read. Significant results
    also become findings.

## The stylesheet

`sifti.css` hold only what inline styles can't do: styling inside
third-party components (like AG Grid's row-menu button), hover and open
states, scrollbars, and narrow-screen layouts. Dash serves it to any app that
imports `sifti.dash`, as it does component libraries' stylesheets, so
apps need no setup. Its rules:

- **Scoped:** every selector starts from a `sifti-` class on one of sifti's
  own components, so nothing reaches the rest of the app.
- **No colors:** colors come from the Python theme, so light and dark themes
  keep working; the stylesheet handles sizing and layout only.
- **Small:** anything an inline style can do stays inline.

`tests/test_assets.py` loads a real app's page and follows the
stylesheet's link, so a change in how Dash serves component stylesheets fails
a test instead of silently dropping styles.

## Element ids

For elements a page makes an unknown number of, `next_id(id_type, **id_args)`
in `sifti.dash` gives the next pattern-matching id of a type:
`{"type": ..., "index": ...}` plus `id_args`, matched in callbacks with `ALL`
or `MATCH`.

- **Inside `with id_section("claims"):`** numbering restarts each time the
  section is built, so the same page gives the same ids (and a callback that
  rebuilds the section reproduces them), and ids carry `"section"`, so
  sections can't collide. Sections nest (`"page/claims"`).
- **Outside any section,** ids have no section, and numbers come from one
  counter per type for the whole process: never reused, though not the same
  from one render to the next. Use a section when ids must stay put across
  renders (persistence, a callback aimed at one index).
- **Sections belong to one request:** they live in a context variable, so
  pages built in parallel for different users can't share numbering.

**Non-ASCII text in ids is encoded for you.** Dash silently fails to match a
pattern-matching id holding, say, Chinese text, so clicks on that component
never reach a callback. `next_id` percent-encodes such values (`"中国"` becomes
`"%E4%B8%AD%E5%9B%BD"`), leaving ASCII ones as they are; read them back with
`from_id`:

```python
from sifti.ids import from_id

term = from_id(ctx.triggered_id["term"])
```

A callback matching one specific value, rather than `ALL` or `MATCH`, uses
`id_safe(value)` in its pattern.

Components that make several elements take `id_type` and `id_args` and add
what only they know (e.g. `AgreementTables` adds each table's `label`).

## Callback guards

Pattern-matching ids make Dash run callbacks without a user action: for
components another callback has just drawn (even with
`prevent_initial_call=True`), or with a fresh control's untouched value.
`ensure_action_trigger()` in `sifti.dash` returns the trigger's id for a
real action and stops the callback otherwise:

```python
trigger = ensure_action_trigger()  # first line of the callback
```

Untouched means no trigger, `None`, `0` (a button never clicked), or `[]`
(nothing selected yet); `allow_zero` and `allow_empty` accept those where
they're real choices. Booleans always count: a switch turned off reports
`False`. `prevent_update()` stops a callback anywhere, without importing
Dash's exception.

## Click data

Every point of a sifti plotly chart carries a list in `customdata`: the
category first, then the chart's own fields, listed in its docstring under
"Click data" (`[category, pole]` for polar charts, `[category, segment label,
count, percent]` for diverging ones). Read it in a callback with
`click_values`, and name the fields by unpacking:

```python
category, pole = click_values(click_data) or prevent_update()
```

Every chart also takes `click_payload=`: the app's own data per category (a
mapping, or a function of the category), any JSON. It rides at the end of
`customdata`, wrapped so `click_values` leaves it out, and `click_payload`
hands it back:

```python
RegardPolar(summary, by="subset", click_payload={"RT": {"corpus": "rt-24"}})
payload = click_payload(click_data)
```

Two-sided charts (log-odds, delta) also take `side_payload=`, keyed by the
names given to the chart (`name` and `reference_name`, or `name` and
`baseline_name`), when what a click should carry depends on the side, which
its color shows, rather than the category. A chart takes one kind of payload
or the other, never both, and a key naming no side raises.

New charts follow the same shape, so one reader serves them all, and pass
their customdata rows through `with_payloads` (in `sifti.clicks`) so
every clickable trace carries payloads. Put what a
callback needs in `customdata` rather than relying on `x`, `y`, or `theta`,
which can be drawn positions (polar bars are rotated per series).

## Scatter charts

```python
ScatterChart(data, x="karma", y="agreement", color="platform", trendline=True)
ScatterChart(data, x="published_at", y="score", facet_col="year", graph=True, h=200, w=200)
```

`data` is a DataFrame or dict. `trendline=True` (or `"ols"`) draws a
least-squares line per drawn series, per color and facet, in its color,
computed by sifti (no statsmodels needed; dates on the x-axis work); other
values ("lowess", ...) go to plotly, which needs statsmodels for them. `mode`
("lines+markers") changes the points only. Axis titles are hidden unless given
(`x_title`, `y_title`). Click data is `[x, y, color]`; `click_payload` is per
color series. `graph=True` wraps it for Dash, with `title`, `h`, `w`, and
`margin` as on every chart.

## Effect planes

`EffectPlane` (`sifti.effects`) plots two effects of each item, each
measured against the rest (log odds ratios, say), one point per (series,
item): which categories bring something up more than the others, and, when
they do, lean one way more.

```python
EffectPlane(
    frame,
    x="lean",
    y="reach",
    item="country",
    series="topic",
    size="engaged",
    x_significant="lean_significant",
    y_significant="reach_significant",
    y_floor="reach_floor",
    x_line_label="leans like the rest",
    y_line_label="reaches it like the rest",
)
```

- **Filled** where an effect survives correction on either axis (the caller
  says which, in `x_significant` and `y_significant`), translucent so
  overlaps show; **hollow** where neither does.
- **Size** by area: 8 pixels plus up to 26, by the square root of each
  value's share of the largest.
- **Floors** (`x_floor`, `y_floor`: the true value is at least this) are
  triangles pointing the way the value could go, and say "at least" on
  hover.
- **Labels** on the significant points first, strongest first, then the
  largest: `labels=14` in all.
- **Emphasized** (`emphasized=`: series, or items without a series, the
  person pinned, say): each point ringed in the page's text color, its
  label bold, starred, and named ahead of the rest, its legend entry
  starred. Weight and a glyph, never a color: the series keep theirs.
- **Lines** at `x_line` and `y_line` (0, "like the rest", by default; None
  for none), solid, in the theme's muted text color. The vertical line's
  label sits just inside the plot's top, right of the line, clear of the
  legend; the horizontal line's sits inside the plot's right end, just
  above the line, reading across. Effect axes are
  symmetric around them, at least ±1.
- **Shares** instead of effects: `percent=True`, with the lines wherever
  the share means "like the rest" (`x_line=0.5`).

Click data: `[item, series]`. `sifti.stats.g_test(table)` is the omnibus
test to go with it: do the categories (rows) split their counts (columns)
differently at all?

## Key events

`DriftChart`, `TimelineHistogram`, and `TimelineDensity` take `events=`:
landmarks (an invasion, an election, a report) to read a chart against
(`sifti.events`).

```python
events = [
    {"date": "2022-02-24", "label": "Invasion begins"},
    {"date": "2022-08-29", "end": "2022-10-01", "label": "Kharkiv counteroffensive",
     "note": "Ukraine retakes most of Kharkiv oblast"},
]
TimelineHistogram(documents, events=events)
```

- An event without `end` is an instant: a dotted line across the plot; one
  with `end`, a span: a faint band.
- Each has a numbered marker on a lane at the plot's foot (numbered by
  date); hovering it says its label, dates, and note.
- Labels are in a key of their own beneath the chart ("Key events", plotly's
  second legend), never on the plot, clear of the chart's legend above;
  clicking an entry hides or shows its event. Timelines stacked as one can
  key them under the last alone (`events_key=False` on the others).
- Only events within the chart's dates are drawn (a span overlapping them,
  cut to them); none given, nothing drawn.
- One quiet color (the theme's muted text; on a density map, light on the
  scale), so events never compete with the data's colors.

`add_key_events(figure, events, span=, theme=)` draws them on any time
chart; `key_events(events)` and `within(events, first, last)` read and
pick them.

## Drift charts

`DriftChart` (`sifti.drift`) shows how things drift between two sides over
time: two **poles** (sets of documents: a stance, a category, everyone
else), one hanging from the ceiling and one rising from the floor, and a
**ribbon** for each thing that drifts between them (a claim, a topic), day
by day.

```python
DriftChart(
    days,                       # one row per day: what was collected
    ribbons,                    # one row per ribbon and day: its hits
    top_label="RU state media",
    bottom_label="everyone else",
    events=[{"date": "2026-05-30", "label": "Shelling reported"}],  # key events
)
```

- **Height** compares rates, not counts: r = a pole's documents hitting
  the ribbon / the pole's documents in its reach, and height = (r_top −
  r_bottom) / (r_top + r_bottom), so the middle means as common on either
  side, whatever the poles' sizes. Heights stay in a band between the
  poles' flows.
- **Thickness:** hits per 1,000 collected (`measure="proportion"`) or per
  day (`"count"`); `weight="interactions"` counts interactions instead of
  documents. `impact=True` splits each ribbon at its center, documents
  below and interactions above (lightened, on the documents' scale), so a
  claim drawing more than its share of attention shows a bigger top half.
- **A pole's flow:** the share of its documents hitting any ribbon (or
  their count).
- **Smoothing:** a Gaussian kernel over days (`bandwidth`, 2 days;
  heights `height_bandwidth`, 7), numerators and denominators apart, then
  divided.
- **Emphasized:** ribbons marked `emphasized` (pinned, say), outlined in
  the page's text color, their labels and legend entries bold and
  starred; their colors stay their own.
- **Faded:** ribbons marked `faded` (a partial sample), and stretches
  where either pole has fewer than `min_documents` (10) in the height
  kernel's window. **Hatched:** gaps in collection (two or more days with
  nothing), never drawn as a dip to zero. A strip under the floor shows
  what was collected each day; every other month is shaded. Lines in the
  page's text color run along the ceiling, the floor, and the strip's foot,
  over the data's days alone, and the date axis ends where the data does.
- **A span:** `span=(start, end)` draws those days alone, smoothed over
  every day (so the edges don't sag for want of the days beyond them) and
  scaled to what's drawn. `span_of_interest(days)` suggests one: every day
  less the stretches at either end, beyond a gap, holding under 1% of what
  was collected (`least_share`), trimmed again and again: a few stray
  documents years early no longer stretch the chart into hatching, and
  gaps within the rest stay.
- **Labels:** each ribbon has a key number and a legend entry (above the
  plot); ribbons reaching the right edge are labeled there (two lines,
  then "…", the whole label on hover), the others at their peak by their
  key. Colors: a ribbon's `color` column, else the screen's concept colors
  by label.
- **Hover and the legend:** hovering a ribbon, its legend entry, or its
  label fades the other ribbons (`set_emphasis`); clicking a legend entry
  hides or shows its ribbon (Plotly's own), and its label with it.

The frames' columns are in the module's notes: `days` has `collected`,
`top_total`, `top_engaged`, `bottom_total`, `bottom_engaged`; `ribbons` has
`ribbon`, `label`, `top_hits`, `top_total`, `bottom_hits`, `bottom_total`,
`hits`, `total`; interactions add the same ending `_interactions`.
`drift_geometry(...)` gives the chart's geometry (centers, edges, gaps,
label places) without drawing, for tests or other renderers.

## Point clouds and projections

**`PointCloudChart`** draws points at coordinates it's given: real ones
(longitude, latitude, elevation), or a projection of high-dimensional data
(embeddings, features), which **`sifti.projection`** makes. `pip install
'sifti[projection]'` brings scikit-learn, UMAP, and hdbscan for the latter.

```python
from sifti.point_cloud import PointCloudChart
from sifti.projection import cluster, reduce

clustering = cluster(vectors)  # 0 the largest cluster, 1 the next...; -1 noise
layout = reduce(vectors, 2, target=clustering.labels)  # clusters laid out apart

points = pd.DataFrame(layout.coordinates, columns=["x", "y"])
points["cluster"] = clustering.labels
points["occurrences"] = heights  # your measure: virality, frequency, ...
PointCloudChart(
    points,
    height="occurrences",  # a terrain
    color="occurrences",  # read twice: by color and by height
    stems=True,  # every point above the lowest
    label="claim",
    axes=False,  # projected coordinates have no units
    zoom=0.5,
)
```

**`cluster(vectors, ...)`** reduces first (`reduce_to=10` dimensions, by UMAP),
then runs HDBSCAN (`min_cluster_size=3`, `min_samples=1`, `epsilon=0.15`,
`selection="leaf"`), clusters what was noise again (`outlier_passes=1`; what's
still noise stays noise), splits clusters over `max_cluster_size` by k-means,
and numbers clusters by size. It uses the hdbscan package when installed, else
scikit-learn's HDBSCAN, with `min_samples` meaning the same for both;
`backend="hdbscan"` or `"scikit-learn"` pins one, for identical results across
machines. Results
carry what produced them (`clustering.info`: parameters, seed, the library,
and the embedding's own info via `source=`), and repeat exactly: the seed is
fixed by default (`seed=None` for speed, as a seed makes UMAP single-threaded).
`progress(message, fraction)` is told when each stage starts, with messages
like "Clustering 1,234 points (HDBSCAN, leaf)": give it a `ProgressLog`'s
`part(start, end)` (see the components guide).

**`reduce(vectors, dims, ...)`** by UMAP (cosine, 40 neighbors, minimum
distance 0.05) or PCA (`method="pca"`: fast, deterministic, linear). Given a
`target` (a label per vector), UMAP lays labeled groups out apart: the
principled way to show clusters separately, rather than appending cluster
numbers to the vectors, which distorts distances.

**`PointCloudChart(points, ...)`:**

- **Space** (`z=` a third coordinate), **terrain** (`height=` a measure of
  each point, on a flattened scene: `flatten=0.25`), or **flat** (neither).
- **Color** by a column: numbers on the theme's sequential scale (Plasma),
  trimmed at whichever end would fade into the page (its pale yellow on white,
  its near-black on black); anything else, or numbers with `continuous=False`,
  as categories in the theme's colors, in order. `noise=` names the value
  meaning "in no category" (-1 for HDBSCAN's clusters), drawn last in gray;
  giving it implies categories, so clusters are `color="cluster", noise=-1`.
- **Axes** are titled by their columns; `axes=False` hides them for
  coordinates without units. A terrain's height axis is always shown.
- **Stems** (terrains) drop lines to the floor: `True` for every point above
  the lowest, a number for points at least that high, or ids. **Links** draw
  lines between related points: pairs of ids, or a frame with `source` and
  `target`. `log_height=True` for long-tailed measures.
- **Emphasized** points (`emphasized=`, ids; pinned ones, say): marked in
  the page's text color (an open diamond, or a star on a flat map) and
  labeled, starred, with their label's first words. A glyph, never a color.
- Hover shows the wrapped `label` and any `hover` columns; click data is
  `[point id, color value]`, with ids from `point_id=` (default: row
  positions). The camera stays where the user left it across updates
  (`lock_camera`). `graph=` wraps it in a `WebGraph` panel, as for every chart.

## Maps

Choropleth maps (`sifti.geo`): regions colored by a value, on a map following
the page's light or dark theme, in a `WebGraph` panel.

```python
from sifti.geo import ChoroplethMap, MapLayer

ChoroplethMap(
    [MapLayer(frame, locations="iso3", color="mentions")],
    title="Mentions by country",
    h=500,
)
```

**Boundaries.** sifti ships Natural Earth's countries (public domain; see
`src/sifti/geodata/README.md`), keyed by ISO 3166-1 alpha-3 in
`properties.ISO3166-1-Alpha-3`: `"countries"` (1:50m, 240 countries, small
states included, the default) and `"countries-coarse"` (1:110m, 177, for world
overviews). A few without an ISO code (Kosovo, Somaliland, Northern Cyprus)
use Natural Earth's own (`KOS`, `SOL`, `CYN`), also in every feature's
`ADM0_A3`. Apps register finer boundaries, once:

```python
from sifti.geo import register_geojson

register_geojson("districts", "data/geo/districts.geojson",
                 featureidkey="properties.shapeID")
register_geojson("districts", "data/geo/districts/")   # a folder: one file per shard
```

Boundaries are read on first use and kept, per process; a folder's files are
read only as maps ask for them (`MapLayer(..., shards=["UKR"])`). Large
boundaries are worth preparing first (simplified, coordinates rounded, unused
properties dropped, split by country): they travel to the browser inside each
figure, trimmed to the regions shown.

**Layers** draw in order, the last on top, each with its own color scale and
range, so districts can sit over their countries; only the top layer shows a
color bar unless told otherwise:

```python
ChoroplethMap(
    [
        MapLayer(by_country, "iso3", "mentions", opacity=0.35),
        MapLayer(by_district, "district", "mentions", geojson="districts",
                 shards=["UKR"], colorbar_title="Mentions"),
    ],
    center={"lat": 49, "lon": 31},
    zoom=4,
)
```

```python
MapLayer(frame, locations, color, geojson="countries", *, featureidkey=None,
         shards=None, scale=None, range_color=None, opacity=0.7,
         showscale=None, colorbar_title=None, hover_name=None)
ChoroplethMap(layers, *, center=None, zoom=None, map_style=None, theme=None,
              **webgraph_options)
```

`scale` takes sifti's scales (`DEFAULT_SCALE`, `CONFIDENCE_SCALE`, ...), blended
as sifti blends them; `map_style` overrides the theme's (`"carto-positron"`
light, `"carto-darkmatter"` dark). `choropleth_figure(layers, ...)` gives the
figure alone; `geojson(name, ids=None, shards=None)` and `filter_geojson` give
boundaries for other uses.
