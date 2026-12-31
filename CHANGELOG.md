# Changelog

Notable changes to sifti, newest first: what changed, and what callers must
do about it. The layout follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
with entries under Added, Changed, Fixed, and Removed. Versions follow
[Semantic Versioning](https://semver.org/); below 1.0, a minor version may
break things, so such entries start with **Breaking:** and say what to change.

## Unreleased

## 0.59.0 (2026-12-31)

### Added

- `sifti.date_slider.DateRangeSlider`: a range slider over dates (seconds
  since 1970), the same wherever an app uses one: the thumbs show their
  dates as they're dragged (sifti.js's `siftiEpochDate` label), five m/d/y
  marks in UTC, and a released holder (`released_id(name)`, `RELEASED`)
  written once a drag, a click, or the arrow keys are let go, only when the
  range changed, for callbacks too slow to run at each step. It always
  drags: dash-mantine-components' `updatemode="mouseup"` left the thumbs
  still until let go. Its browser side is tested under Node
  (`tests/js/date_slider.test.js`), skipped without it.

## 0.58.1 (2026-12-30)

### Fixed

- The key events tests read the figure as plain data (`to_dict()`), as
  plotly keeps an axis's range as a tuple and reads every property of its
  own objects as present: two failed with real plotly.

## 0.58.0 (2026-12-30)

### Added

- **Key events** (`sifti.events`): `DriftChart`, `TimelineHistogram`, and
  `TimelineDensity` take `events=[{date, end, label, note}]`. Instants are
  dotted lines, spans (with `end`) faint bands, each with a numbered marker
  on a lane at the plot's foot (hover: label, dates, note), and the labels
  in a "Key events" key beneath the chart (plotly's second legend), where a
  click hides or shows an event. Only events within the chart's dates are
  drawn. Timelines stacked as one can leave the key to the last
  (`events_key=False` on the others). `add_key_events(figure, events,
  span=, theme=, key=)` for other charts.
  "Key events" is translated, as a draft for review, in each catalog.

### Changed

- `DriftChart(events=)` draws them so, in place of a line and a note at
  the top (which sat among the legend's entries); `{date, text}` still
  reads, as a label.

## 0.57.0 (2026-12-30)

### Added

- `DriftChart(span=(start, end))` (and `drift_geometry(span=)`): draw those
  days alone, smoothed over every day, so the edges don't sag, and scaled
  to what's drawn.
- `sifti.drift.span_of_interest(days, least_share=0.01)`: the days worth
  drawing, every day less the stretches at either end, beyond a gap in
  collection, holding under `least_share` of what was collected, trimmed
  again and again (stray documents far outside a collection stretch a
  chart into hatching); gaps within what's left stay.

## 0.56.2 (2026-12-29)

### Fixed

- `projection.reduce` with UMAP 0.6 no longer warns, on every layout, that
  UMAP's default layout will change (`compatibility_layout` left unset):
  sifti asks for the 0.5 layout by name where UMAP offers the choice, so
  layouts stay as they were, and the same for a seed. Older UMAPs, which
  have only that layout, are asked for nothing new.

## 0.56.1 (2026-12-27)

### Fixed

- A progress panel no longer crashes as its run ends ("Objects are not
  valid as a React child (found: object with keys {_dash_no_update})").
  `progress_running` left the panel as it was after a run by giving
  `running=` `no_update` as the value for the end, but Dash writes that
  value into the page as it stands, so the panel's children became the
  object `{"_dash_no_update": ...}`. This, not a race, is what crashed
  `dmc.Timeline` in 0.55 ("Cannot read properties of undefined (reading
  'props')"); 0.56.0's plain rows only changed the message.

### Changed

- `progress_running(name)` sets nothing by default (`after="keep"`): the
  panel keeps a run's final steps, and the next run's first report
  replaces them, so the old steps show for about a second. For a panel
  hidden between runs, `progress_running(name, after="clear")` empties it
  as each run starts and ends.

## 0.56.0 (2026-12-27)

### Fixed

- `ProgressPanel` no longer crashes with "Cannot read properties of
  undefined (reading 'props')" under dmc 3 (seen with Dash 4.5 and dmc
  3.1, from a chart drawing as its page loads and reporting quickly). dmc
  3's `Timeline` looks up each item's layout as it draws, and an item a
  progress update had just replaced could be gone by then. The timeline
  is now plain rows drawn like Mantine's (`sifti.css`): a check or a
  loader, the message, when it started and how long it took, and a line
  to the next step, colored from each ended one. `PROGRESS_STEP` is now
  the rows' class.

### Changed

- **Breaking**, only for callers that name the props themselves:
  `progress_outputs` and `progress_running` set the timeline's
  `data-active` (`PROGRESS_ACTIVE`), not `active`, and the timeline is an
  `html.Div`, not a `dmc.Timeline`. Callers using `progress_outputs`,
  `progress_running`, and `progress_items` together change nothing.

## 0.55.1 (2026-12-27)

### Fixed

- Background callbacks start again on macOS: 0.55.0's forkserver couldn't
  pickle Dash's job function ("cannot pickle '_contextvars.ContextVar'
  object"), so jobs fork again by default. The crash it meant to fix (a
  forked job's first HTTP request asking macOS for its proxies) is fixed
  instead by handing each job the server's proxy settings as environment
  variables (`sifti.lifecycle.proxy_environment`, set by `bound_job`), so
  urllib and requests read those and never ask the system.
  `SIFTI_JOB_START` still picks how jobs start, for experiments.

## 0.55.0 (2026-12-27)

### Fixed

- On macOS, background jobs no longer crash ("Python quit unexpectedly")
  once the server has made an HTTP request: a forked job's own first
  request (the system's proxy lookup) wasn't safe in a forked copy. sifti's
  background manager now starts jobs from a clean helper process (a
  forkserver, preloading NumPy, pandas, Dash, and Plotly), as Linux's
  Python 3.14 does by default (`sifti.lifecycle.prepare_job_processes`,
  `job_start_method`). `SIFTI_JOB_START` (fork, spawn, forkserver) chooses
  otherwise. Jobs' resources were already required to pickle.

## 0.54.0 (2026-12-27)

### Added

- `Grid(found_field=)`: rows whose field is true are banded in the theme's
  primary color (a tint and a bar at the left), the row a page found for
  the person.
- `grid.reveal_row(grid_id, row_id, stamp)` and sifti.js's
  `dash_clientside.sifti.reveal`: one row shown, the grid's search box
  emptied and its filters cleared, the row (waited for while the grid
  draws) turned to, scrolled to the middle, and flashed.
- `DriftChart`'s click data: [ribbon], a clicked ribbon's identity.

## 0.53.0 (2026-12-26)

### Added

- A grid row's text can link to its page: `text_column(href_field=)`, or
  `sifti.grid.linked(column, href_field)` on any column. The address is in
  the row's own field (a path, or an http(s) URL; anything else, and an
  empty field, shows plain text); `new_tab=True` opens it in a new tab, so
  the grid's page stays as it was. The link is faintly underlined in the
  text's color, and clicking it leaves the row's selection alone.

## 0.52.0 (2026-12-26)

### Added

- `action_column(colors=)`: a label's buttons drawn in its CSS color, on a
  light tint of it, so one column can tell its rows apart (`{"Sweep":
  teal, "Sweep++": orange}`).

### Fixed

- A row's button no longer sits in AG Grid's focus box once clicked (its
  cell, `ACTION_CELL_CLASS`, takes no focus border and the keyboard skips
  it), and it's centered in its column.

## 0.51.0 (2026-12-26)

### Changed

- A selectable grid's checkbox column is 40 px (`SELECTION_PX`,
  `selectionColumnDef`), just wide enough for its box, where AG Grid's
  default made it look like a column of its own.
- A row's button (`action_column`) outranks a theme's or reset's rules for
  buttons inside the grid, so it always reads as a button, not as text.

## 0.50.0 (2026-12-26)

The grid's row menus and roomier filter row, which reached `main` after
0.49.0 was tagged and published.

### Added

- `sifti.grid.menu_column(field, prompt=, header=, width=)`: a small menu
  (the browser's own select, never clipped by the grid) in each row whose
  `field` holds its choices; a choice sets `cellRendererData` (its value,
  the row's id). sifti.js's `SiftiMenu`; `.sifti-grid-menu` in sifti.css.

### Changed

- The filter row is 40 px tall (`FILTER_PX`), its boxes 26 px, so there's
  room above and below them and they don't read as the next row.

## 0.49.0 (2026-12-26)

### Added

- `sifti.grid.action_column(field, action=, header=, width=)`: a button in
  each row whose `field` holds its label (none where it's empty); a click
  sets the grid's `cellRendererData` (the column's action, the row's id)
  for a callback, leaving the row's selection alone. sifti.js's
  `SiftiAction` renderer; `.sifti-grid-action` in sifti.css.
- The lifecycle's Plotly loading takes only properties each trace type
  has, and never fails a start (0.48.0's fix).

## 0.48.0 (2026-12-26)

### Added

- `sifti.lifecycle`: nothing outlives the server, so a stopped app never
  leaves a process holding its port ("Address already in use"):
  - with reloading, the serving process exits once the reloader is gone
    (`run` exports `SIFTI_SERVER_PARENT`; `watch_reloader`,
    `exit_with_parent`, a daemon thread checking every second);
  - `create_server(shutdown_grace=5)`: threads still running 5 seconds
    after shutdown are logged with their Python stacks, and the process
    exits without them (`exit_after_shutdown`, around the app's own
    lifespan);
  - background jobs from sifti's manager exit once the server process that
    started them is gone (`bound_manager`, `bound_job`);
  - Plotly's lazily loaded classes are loaded when the Dash app is made
    (`load_plotly`), so request threads never take the import lock for them.

### Changed

- `run` gives open requests 5 seconds at shutdown
  (`timeout_graceful_shutdown`), where uvicorn waited forever.

## 0.47.0 (2026-12-25)

### Added

- Emphasis by weight and a glyph, never by color, for what a person marks
  (pins, say):
  - `DriftChart`: a ribbon with `emphasized` true is outlined in the page's
    text color (`EMPHASIS_WIDTH`, 2 px), its labels and legend entry bold
    and starred (`EMPHASIS_GLYPH`, ★).
  - `EffectPlane(emphasized=...)`: those series (or, without a series, those
    items) have each point ringed in the page's text color (2.5 px), their
    labels bold, starred, and named ahead of the rest, their legend entries
    starred. `labeled_points(first=...)` ranks marked points first.
  - `PointCloudChart(emphasized=...)`: those points' ids marked in the
    page's text color (an open diamond in a space or terrain, an open star
    on a flat map) and labeled, starred, with their label's first words
    (`short_label`); clicks on them read as on the point.

## 0.46.0 (2026-12-25)

### Added

- `sifti.glyphs.gathered(figure)`: shapes and annotations added through
  `sifti.glyphs.add_shape` and `add_annotation` inside it are set on the
  figure in one step when it ends. Plotly checks every annotation again
  each time one is added, so marks added one at a time cost time growing
  with the square of their count.

### Changed

- Faster charts with many significance marks: the box, rank, log-odds,
  diverging, delta, and polar charts gather their marks (a comparison page
  with 384 spent most of a second adding them).
- `holds_lists` answers at once for columns whose type can't hold lists
  (pandas' string type, numbers, booleans, dates), without reading every
  cell.

## 0.45.0 (2026-12-25)

### Added

- `AppBar(logo_height=..., logo_margin_left=...)`: the logo's height
  (26 pixels by default, as before; up to 32 fits the bar without making it
  taller) and the space from the bar's left edge to the logo (the bar's
  16-pixel padding by default; `0` sets the logo flush). Pixels or CSS.

## 0.44.1 (2026-12-24)

### Changed

- Quicker tests: the gallery's tests draw each example once, on its page,
  as the gallery does (they drew every example twice, and were a quarter
  of the suite's time). A failing example's error is named in the page
  test's failure.

## 0.44.0 (2026-12-24)

### Added

- `sifti.mantine.ThemeToggle(light="light", dark="dark")`: a light theme
  and a dark one behind one button, a moon or a sun, with a tooltip; it
  keeps the choice as `ThemeChooser` does, and takes the bar's colors on an
  `AppBar`.
- `AppBar(logo_alt=...)`: the logo's text for screen readers, for a logo
  that is the brand's only name.
- A gallery's app shows its dark logo in the bar, in place of the name, and
  switches between the light and dark themes with `ThemeToggle` (the
  four-theme chooser made the bar four lines tall). sifti's gallery shows
  `TimelineDensity` with its volume strip, marginal, and inner title too.

### Changed

- **Breaking (looks):** `TimelineDensity` colors by the square root of its
  counts by default (`emphasis="sqrt"`), lifting sparse regions that raw
  counts left at the scale's dark end; its contour labels are off with it.
  `emphasis="linear"` brings back raw counts and their labels.
- `TimelineDensity`'s volume strip and marginal column meet the map by
  default (`volume_gap=0`, `marginal_gap=0`; they were 0.03 and 0.01).
- `EffectPlane`'s reference lines are solid, 1.5 px, in the theme's muted
  text color (they were thin and dashed, and looked unfinished), and the
  vertical line's label sits just inside the plot's top, beside the line
  (above it, it overlapped the legend), and the horizontal line's inside
  the plot's right end, just above the line, reading across (turned along
  the plot's right edge, outside it, a long label was cut off).

- `python -m sifti.gallery.site` notices the gallery it started is
  answering sooner (it checks every 0.1 s, not 0.5 s). Its two browser
  tests are one, sharing one gallery: about half the time.

### Removed

- **Breaking:** `sifti.polar.polar_label_positions`, deprecated since
  0.42.2: use `polar_label_offsets` (pixels from the circle's center).

## 0.43.0 (2026-12-21)

### Added

- Galleries for any library, not just sifti's: `sifti.gallery.Gallery`
  holds what's library-specific (name and title, entries in categories,
  the examples package, home-page text and links, docs, shared argument
  descriptions, logos, site address and showcase), and the app, pages,
  props tables, and static site take it. `python -m sifti.gallery
  --gallery mylib.gallery:GALLERY` serves one (a library's own command is
  `sifti.gallery.app.main("mylib.gallery:GALLERY")`), and
  `gallery.undescribed()` names every argument no docstring describes, for
  a library's own test. Guide: docs/GALLERY.md.
- The static site's tool is part of sifti: `python -m sifti.gallery.site`
  (shots, build, all; `--gallery` for another library's), with a new extra,
  `sifti[gallery-site]` (Playwright), for taking the pictures.

### Changed

- sifti's gallery is `sifti.gallery.catalog.SIFTI`; `catalog`'s functions
  (`entry_at`, `sections`, `example`, `example_callbacks`, `props`) still
  answer for it, and the pages' functions take a gallery, sifti's by
  default. `tools/gallery_site.py` is now `sifti.gallery.site`, its
  functions taking the gallery (`build(..., gallery=)`, `shoot(...,
  gallery=)`, `missing_shots(gallery, shots)`, `site_shot_url(gallery,
  name)`). The gallery app's `title` setting defaults to the gallery's.
- The gallery app is quiet: it logs warnings only (uvicorn logged every
  request, dozens a page), and says its own address as it starts;
  `--log-level info` brings the requests back.

## 0.42.2 (2026-12-21)

### Added

- Emphasis on hover: `sifti.style.set_emphasis(figure)` asks for it, and
  sifti.js does it in the page. Hovering a trace, its legend entry, or a
  label named for its legend group fades every other group (traces,
  legend entries, labels) to a fifth, until the mouse leaves, and again
  after any redraw (as Dash records the chart's hoverData); traces and
  labels without a group stay. Labels named for a group also hide while a
  legend click has hidden the group's traces. DriftChart asks for it, and
  names its right-edge labels and peak keys for their ribbons.

### Fixed

- PolarChart's tangent labels sat off to the sides in a chart filling a
  wide panel (all but the top and bottom one): they were placed as
  fractions of a width assumed square. They're placed as the marks are,
  in pixels from the circle's center along their spokes,
  `polar_label_offsets`. `polar_label_positions` is deprecated (it goes in
  0.44.0).
- DriftChart's date axis ended past the last day, with ticks (and the
  dashed middle line) after the data; it ends where the data does.

## 0.42.1 (2026-12-21)

### Changed

- DriftChart's legend sits above the plot, as every sifti chart's does:
  below, it ran into the collection strip's dates. Lines in the page's
  text color (near black, or near white on a dark page) run along the
  ceiling and the floor, setting the drift apart from the legend and the
  strip, and along the strip's foot, setting its bars apart from the
  dates; each spans the data alone, not the room kept for labels.
- The gallery site: `poe site` writes the pages from the pictures already
  taken (seconds), `poe site-render` photographs everything first (as the
  Pages workflow does), and `poe docs` writes the pages and opens them.
  Four photographers work at once (`--workers`), each with its own
  Chromium, sharing the pages: most of a picture's time is waiting for its
  page to draw, and the waits overlap. Each waits once per page rather
  than once per example, the gallery's output goes to a log shown only on
  failure, and each component gets a small picture for the home page's
  cards. Pictures carry their sizes, so pages are laid out before
  they arrive, and the side navigation keeps its place from page to page.
- `poe check` (and so `poe release`) fails when `poetry.lock` doesn't match
  `pyproject.toml` (`poe lock-check`). `poe ready` runs `poe check` and
  writes the site's pages: what to run before a release.

### Added

- A test that every link from the README and docs/ into the repository
  leads to a file that's there, and every `#section` to a heading that
  exists, the gallery's links into the guides included.

## 0.42.0 (2026-12-21)

### Added

- The gallery as a static site on GitHub Pages,
  https://siftech.github.io/sifti/: every component's page, with pictures
  of each example in the light and dark themes (the reader's choice, kept
  in their browser), its code, and its props. `tools/gallery_site.py`
  photographs the gallery in headless Chromium (its own, or one passed in:
  Playwright allows one synchronous session per thread) and writes the
  pages from its catalog; `poe site` runs both; `.github/workflows/pages.yml` builds
  and deploys the site on each version tag. The README shows a component's
  page from it. Each demo in the gallery has an id (`gallery-demo-<example>`)
  for the pictures.

### Changed

- `poe test` and `poe test-browser` run the tests across every core
  (pytest-xdist, a new development dependency): about twice as fast. Plain
  `pytest` still runs in one process, for debugging.
- The server tests' client is on httpx2, which Starlette's test client now
  prefers (httpx warned), and Dash's pytest plugin, unused, is turned off
  (its old-style hook warned in every worker).

### Fixed

- The gallery's props tables described some arguments with prose about
  something else: TallyPie's `data` as "the slice label" (from "Click data:
  the slice label"), several charts' `name` from `{name: ...}` sketches,
  ScoreRing's `theme` from "sifti.theme:". A description now starts only
  where a docstring describes an argument: the docstring's start, after a
  sentence or clause, a bullet, or a parenthesis. Bullets naming two
  arguments ("before / after:", "pagination and page_size:") count for
  both. The eleven arguments this left undescribed (DeltaChart's
  `category`, `name`, `baseline_name`; DivergingChart's and RankChart's
  `category`; RankChart's `value`; LogOddsChart's `name` and
  `reference_name`; SideNav's `width`; TimelineDensity's `bin` and
  `marginal`) are described in their docstrings.
- The remembered-docks tests name their dock group generically, as sifti
  names nothing built on it.
- Test modules have names of their own (pytest imports each by its file
  name), and a test keeps them so (`tests/test_pytest_setup.py`).

## 0.41.0 (2026-12-20)

### Changed

- Every argument of every component in the gallery is described: each
  docstring ends with an Arguments paragraph ("name: what it is") for those
  its prose left out, and the gallery describes Mantine's spacing
  shorthands and the arguments charts share once. The props tables are
  complete (536 of 536), and your editor's tooltips say what each argument
  does. A test keeps it so: an undescribed argument fails it, named.

## 0.40.0 (2026-12-20)

### Added

- The gallery has the rest of sifti's components, 36 in all: Panel,
  Markdown, CodeView, PropVals, EmptyState, Alert, StatusList,
  FindingsList, Nuggets (Content); ChatEntry, ChatHistory, ChatInput
  (Chat); BarMenu and SideNav (App shell); notify and ProgressPanel
  (Feedback); PinToggle (Pins); and LikelihoodRing on ScoreRing's page.
  Each page's guide link goes to its section.
- Examples with callbacks keep them in their own set (sifti's
  `Callbacks`), as an app would; the gallery loads every example and
  installs their sets as it starts, since its pages change without
  reloading. The notifications example shows each kind; the progress
  example runs a background task, step by step.

## 0.39.0 (2026-12-20)

### Added

- The gallery has every chart: ScatterChart, BoxChart, PolarChart,
  TallyPie, TallyBar, DeltaChart, DivergingChart (and DivergingSurveyChart),
  RankChart, LogOddsChart, EffectPlane, TimelineHistogram, TimelineDensity,
  ChoroplethMap, and PointCloudChart, each with a working example on seeded
  sample data, in new categories (Comparisons, Over time, Maps and spaces).
- Props tables describe the arguments sifti's charts share (colors, titles,
  significance, payloads, sizes, ...) where a chart's own docstring is
  silent, and read "`name` is ..." too: about 70% of arguments described,
  up from about 30%.

## 0.38.0 (2026-12-20)

### Added

- Callback sets an app owns: `sifti.callbacks.Callbacks`. Modules register
  with the app's set at module level (`@callbacks.callback(...)`,
  `callbacks.clientside_callback(...)`), and `mount_dash(callbacks=[...])`
  (or `install_callbacks(app, ...)`) installs it into that app alone,
  through `app.callback`, so its callbacks never reach other apps in the
  process (Dash's global list goes to the first app made), and background
  ones run on that app's manager. Each callback is wrapped as it's
  installed, so `app_resources()` inside it returns the installing app's
  resources, background callbacks included. Decorated functions come back
  unchanged, for tests. `SERVER.md`, "Callback sets".
- Installing a set with background callbacks checks the app's resources
  can be copied into a job (pickled, as Dash's manager does: dill when
  installed): it refuses, naming the attribute (`MyApp.client._lock:
  cannot pickle '_thread.lock' object`), and warns of a copy over 10 MB,
  naming its largest part (`check_copyable`).
- `set_app_resources(app, resources, server=...)`, for apps made with
  `dash.Dash` directly.

### Fixed

- Pages sifti imports (with `features=`) get their layouts in Dash's page
  registry, as Dash's own import gives them: a page registers before its
  file defines `layout`, and Dash refused every request ("No layout in
  module ...") with a page registered without one.

### Changed

- sifti's own components' callbacks are one such set (`SIFTI_CALLBACKS`);
  `sifti_callback`, `sifti_clientside_callback`, `registered_callbacks`,
  and `install` work as before.
- `app_resources()` reads, in order: a test's `use_app_resources`, the
  running callback's app, the app serving the request, the last app made.
- The pages-and-API example registers its callback with the app's set.

## 0.37.0 (2026-12-20)

### Added

- The gallery, `sifti.gallery`: every component working, the code that
  drew it, and its props, in an app built with sifti. `pip install
  "sifti[gallery]"`, then `python -m sifti.gallery`. A side navigation by
  category, a search box, the theme; each component's page has its import,
  examples (a demo and its code, from one file, so the code shown is the
  code that ran), and a props table read from its signature and docstring.
  It starts with DriftChart, BarChart, ScoreRing, AppBar (with sheets), and
  Grid; the rest follow.
- `sifti.shell.SideNav(sections)`: links down the side of a page, in
  sections, marked as `BarLinks`' are.

## 0.36.0 (2026-12-20)

### Added

- `docs/GETTING-STARTED.md`, and five example apps it walks through
  (`examples/`): a single page; pages and a feature; pages and an API
  sharing resources and a user; a `dash.Dash` app set up by hand; and a
  FastAPI service gaining a page beside its routes. `tests/test_examples.py`
  runs each as the guide does.
- `sifti.check.check_app(app)`: what an app lacks for sifti's components
  (Mantine's provider, React 19 for Mantine 3, sifti's callbacks, the
  notification center, profiles for pins, named colors, themes, languages),
  in plain sentences with fixes; `python -m sifti.check module:app` from a
  shell, exiting 1 on errors. `mount_dash` records its Dash apps on the
  server (`server.state.sifti_dash_apps`) so a server can be checked.
- `sifti.shell.page_links()`: `BarLinks`' links from Dash's page registry,
  in each page's order, so a feature that's off has no link.

### Changed

- The README is about using sifti; developing and releasing it moved to
  `docs/DEVELOPMENT.md`.

## 0.35.0 (2026-12-20)

### Added

- API routes get the app's resources and each request's user:
  `resources_of(MyApp)` and `user_of()` are FastAPI dependencies (each the
  same callable every time, so `dependency_overrides` can replace them), and
  `current_user()` works inside routes (`RouteUsers`, middleware
  `mount_dash` installs with the app's resolver; `install_route_users` for
  servers set up by hand). `SERVER.md`'s "Routes" shows the pattern: an
  app's `Annotated` aliases, defined once, on FastAPI's own decorators.
- `mount_dash(routers=[...])`: the app's API routers, included just before
  Dash is mounted, so none is added too late to be reached.

### Fixed

- `app_resources()` in a request reads the resources of the app serving
  it, not the last app the process made (`dash.get_app()`), so a process
  with several apps (tests) never reads another's.

## 0.34.0 (2026-12-19)

### Added

- An app's resources: what it built once (a corpus's manager, service
  clients, ...) for its pages and callbacks to share.
  `mount_dash(resources=...)` keeps them on the Dash app, before the pages
  are imported; `app_resources(MyApp)` returns them, checked and typed as
  the app's own class; `use_app_resources(...)` gives them to tests without
  a Dash app. `SERVER.md`, "Resources".

## 0.33.0 (2026-12-18)

### Changed

- **The dark theme is neutral now:** charcoal (a `#121212` page, `#1c1c1e`
  panels), near-white text, gray secondary text, slate marks, and white
  headings, leaving color to the data. It was black and amber; that look
  remains as the **amber on black** preset. A saved or cookie choice of
  "dark" gets the new look; dark app bars (`AppBar(tone="dark")`) turn
  charcoal too.
- Three dark teammate colors (copper, mustard, hot pink) lightened a step,
  so initials and rings keep 4.5:1 against charcoal panels.

## 0.32.0 (2026-12-18)

### Added

- `sifti.drift.DriftChart`: how things drift between two sides over time.
  Two poles (sets of documents) hang from the ceiling and rise from the
  floor; a ribbon per thing that drifts sits at a height comparing its
  rates on each side, (r_top − r_bottom) / (r_top + r_bottom), its
  thickness its hits per 1,000 collected (or per day), smoothed over days
  (numerators and denominators apart). Interactions instead of documents,
  and an impact mode splitting each ribbon (documents below, interactions
  above); faded ribbons and thin stretches; gaps in collection hatched; a
  strip of what was collected; month stripes; events; right-edge labels
  and keys at peaks. `drift_geometry` gives its geometry without drawing.
  The catalogs gain its words, as drafts.

## 0.31.0 (2026-12-18)

### Added

- A `data_dir` setting (and `mount_dash(data_dir=)`): where the app keeps
  its data, relative to the app's root unless absolute (or `~`). A relative
  `profile_path` is found there, so profiles can live outside the source
  tree. `sifti.server.data_path(name, settings=, root=)` finds the app's
  own files there the same way. Without one, the app's root, as before.
- `sifti.pins.PinEvents(id=)`: a store that sifti.js writes each pin
  change to once the server has saved it (`{kind, item, title, on,
  time}`), from a `PinToggle` or a grid's pin column, so an app's callbacks
  can act on a click (`Input(PIN_EVENTS, "data")`). A refused pin writes
  nothing. Pattern-matching ids work.

### Changed

- `sifti.profile_panel` imports Dash AG Grid only when a panel is built, so
  an app's pages (and its tests) can import it without `sifti[grid]`.

## 0.30.0 (2026-12-18)

### Added

- The assistant's color and teammates', in every theme: `AppStyle.assistant`
  (SIFT teal `#46a0a0`; `#6db8b8` on the dark and amber-on-black themes) and
  `AppStyle.teammates`, six colors chosen to stay apart from every pole,
  concept, confidence, brand, and theme color (deep blue, brown, olive,
  wine, sky, raspberry, with white initials at 4.6:1 or more; lighter
  versions of the same hues on dark pages, with dark initials). Constants
  `ASSISTANT_LIGHT`, `ASSISTANT_DARK`, `TEAMMATES_LIGHT`, `TEAMMATES_DARK`.
- `sifti.theme.teammate_color(person_id, theme=None)`: a teammate's color,
  chosen by their id, so a person keeps theirs in every session.
- `sifti.flows`: `your_attention(ids)`, `assistant_attention(ids, label=)`,
  and `teammate_attention(user, ids)`, siftflo's attention groups in the
  theme's colors (the person's has no face; the assistant's face is a
  spark; a teammate's, their initials), for the canvas's `highlighted`.

## 0.29.0 (2026-12-18)

### Added

- `Sheets(..., remember=True)`: each person's docks open as they left them,
  and as wide. Which sheet each dock holds is saved in their profile as
  they open and close them (the sheets' callback); a dock's width, when
  they let go of its corner (`sifti.js`, through the new preference
  route). Kept as two preferences of the group's, `sifti.sheets.<group>.docks`
  and `sifti.sheets.<group>.widths`, listed in the profile panel. A name
  no longer a dock on its side is passed over; drawers, modals, and windows
  always start closed. The group itself is never changed: each request
  draws its own person's docks (`Sheets.shown_state`, `shown_widths`).
- `Preference(browser=True)`: a preference the page may save itself,
  through `POST /_sifti/preference` (`{key, value}`, with a header another
  site's page can't send); anything else is refused.

## 0.28.0 (2026-12-18)

### Added

- Pins (`sifti.profile`): `pin(kind, item, title=)`, `unpin`, `is_pinned`,
  `pins(kind=)`, `pinned_items(kind)`, `pinned_first(rows, kind=, key=)`,
  `pinned_only(rows, kind=, key=)`. A pin is an item's kind and id (the
  app's own, opaque to sifti) with its title as pinned, in a space
  (`install_profile(space=)`, or `mount_dash(profile_space=)`: a function of
  the request, such as the app's workspace or corpus; one space by
  default), private to the person.
- Pin controls (`sifti.pins`): `PinToggle(kind, item, title=)`, outlined
  until pinned and filled once it is, and `pin_column(kind, item_field=,
  title_field=)` with `pin_rows(rows, kind=)` for a grid (an unpinned row's
  pin shows on hover). A click pins at once, in the browser: sifti.js sends
  it to the server's pins route (`/_sifti/pins`, which wants a header
  another site's page can't send), with no Dash callback. With no profile
  to pin to, the settings' `pins_without_profile` hides them (the default)
  or disables them.
- On the flow canvas (`sifti.flows`): `Flow(graph, pins=kind)` offers a pin
  on every node, siftflo 0.13.0's toggle marks, the person's pins shown;
  `save_toggled_pin(toggled, kind, title=)` saves what they flip, from the
  app's callback on `toggledMark`; `with_pins` and `pin_vocabulary` for
  graphs drawn otherwise.
- Recent work: `note_recent(kind, ref, title=, href=)` (again: to the top),
  `recent(kind=, limit=)`, `forget_recent(entries=)`; the latest 50 kept per
  person and space. Only a reference and a link: the work stays with the
  app's data.
- `ProfilePanel` gains Pins (select to unpin) and Recent (links to the
  work; select to remove, or clear) tabs. Their words, and the pin's, are
  in the catalogs as drafts.

### Changed

- **Breaking:** `sifti[flows]` needs siftflo 0.13 or later (toggle marks).

## 0.27.0 (2026-12-18)

### Added

- `sifti.profile`: each person's profile, kept between visits. A signed-in
  user's is keyed by their `User.id`; with nobody signed in, each browser
  gets a session profile of its own (a random token in an HttpOnly cookie,
  lasting until the browser closes; the store keeps only its hash), made
  just in time and pruned after `session_profile_days` idle. Background
  callbacks find the same profile.
- Preferences: an app registers what it offers
  (`register_preferences({key: Preference(default, choices=, check=,
  label=, group=, show=)})`) and reads a person's choice with
  `preference(key)` (their saved value if still allowed, else the
  default); `set_preference`, `forget_preference`, `reset_preferences`,
  `saved_preferences`. A saved value the app no longer allows, or a key it
  stopped registering, is ignored, never an error, and kept until reset.
- The store: `SqliteProfileStore(path)`, one file per deployment, shared
  by every process (WAL mode, a short transaction per change), its schema
  versioned and migrated in order on open; `MemoryProfileStore()` for tests
  and development; the `ProfileStore` protocol for others.
- Settings: `profile_path` (the SQLite file, relative to the app's root;
  none: in memory, with a warning), `session_profiles` (default true),
  `session_profile_days` (default 7). `mount_dash` installs profiles
  (`profiles=False` to not; `profile_store=` for a store of your own);
  `install_profile(app.server, store=...)` for an app made another way,
  after `install_user`.
- `sifti.profile_panel.ProfilePanel()`: a person's saved preferences in a
  grid, to forget selected ones or reset them all (the page drawn again
  when the theme or language goes back to its default). Its words are in
  the catalogs as drafts.

### Changed

- The theme and language a person chooses are kept in their profile too
  (`sifti.theme` and `sifti.language`), and read from it ahead of their
  cookies, which remain for a first visit and apps without profiles.
  `set_user_theme` and `set_user_locale` save to both.
- `mount_dash` installs users before languages and themes (which now read
  the person's profile); an app installing them itself does the same:
  `install_user`, then `install_profile`, then `install_locale` and
  `install_theme`.

## 0.26.0 (2026-12-17)

### Added

- `AppStyle.highlight`: what the app points at from elsewhere on the screen
  (a list entry hovered, its nodes lit on a flow canvas). SIFT's purple
  (`#a000aa`, `sifti.brand`'s highlight) by default; SIFT's light purple
  (`#c864d7`) in the dark and amber-on-black themes, where the purple is
  too dark. Vivid where the concept colors are muted, and neither pole's
  red nor blue. A theme of your own may set its own.
- `sifti.flows`: the canvas's `--sf-highlight` is the theme's highlight
  (siftflo 0.7.0's `highlighted`), in place of siftflo's placeholder blue,
  which sat beside sifti's positive pole; and the canvas's spoken status
  label (`"Status: {label}"`, siftflo 0.6.0) in the reader's language,
  shipped as drafts in the catalogs awaiting review.

## 0.25.0 (2026-12-17)

### Added

- `sifti.flows` (`sifti[flows]`): siftflo's flow canvas in sifti's theme
  (`Flow`): its colors and font from the theme, light or dark as the
  theme's page is, its few words in the reader's language (shipped
  catalogs have them as drafts awaiting review); every other prop passed
  through to `siftflo.Flow`. `confidence_color` (sifti's confidence
  scale, with a strength fading toward the canvas's plain edge color) and
  `concept_color` (the screen's concept colors) for nodes and edges.
  siftflo's graph classes and builders are re-exported.
- `click_payload` reads a flow canvas's click events too: the clicked
  item's `data`.
- `mount_dash` warns when siftflo is installed beside Mantine Components 2:
  siftflo needs React 19, which Mantine Components 2 can't run on.

## 0.24.0 (2026-12-16)

### Added

- `sifti.effects.EffectPlane`: two effects of each item against the rest,
  one point per (series, item): filled where an effect survives correction,
  hollow where not; sized by area; floors as triangles pointing the way the
  value could go; the significant and largest points labeled (14 at most);
  labeled reference lines, effect axes symmetric around them; or shares
  (`percent=True`). With `point_sizes`, `floor_symbol`, and
  `labeled_points`.
- `sifti.stats.g_test(table)`: the G-test of independence for a table of
  counts (categories by outcomes), shaped like the other omnibus tests.
- "at least {value}" and "significant", in Spanish, Japanese, and Chinese
  (drafts).

## 0.23.0 (2026-12-16)

### Added

- Each user's theme, kept as languages are: `sifti.theme.install_theme`
  draws every request in the theme its user chose (a cookie), else the
  app's default, background callbacks included (from the cookie Dash copies
  to them); `set_user_theme(name)` chooses one in a callback;
  `user_theme_name()` and `default_theme_name()` say which.
- `sifti.mantine.ThemeChooser`: the registered themes, each with swatches
  of its colors, the user's choice selected; choosing one keeps it and
  reloads the page, drawn in it.
- "Light", "Dark", "Amber on black", and "Narrow light", in Spanish,
  Japanese, and Chinese (drafts).

### Changed

- `mount_dash` installs users' themes (`themes=True`, the default), and the
  Mantine provider it wraps a layout in follows the current theme's light
  or dark scheme (`forceColorScheme`; `sifti.server.color_scheme`), so
  Mantine's own controls match sifti's. An app whose default theme is dark
  now gets Mantine's dark scheme too.

## 0.22.0 (2026-12-16)

### Added

- `sifti.shell`: an app's bar and its sheets. `AppPage` puts a bar above
  the page's content; `AppBar` draws a brand, the app's pieces, and those
  at the far end, dark (sifti's dark theme) on any page, or following the
  page's theme (`tone=`); Mantine's segmented controls, inputs, and selects
  on it take its colors. `BarMenu` (a named menu), `menu_group` (a submenu,
  or a labeled group on a Mantine Components without them), and `BarLinks`
  (page links, the current page marked from the address) go on it.
- Sheets: `Sheets` and `Sheet`, places things open: docks beside a view
  (one per side), drawers and modals (one at a time), and floating
  windows (as many as you like; Mantine Components 3.1 or later). A group
  keeps what's open in one store; its buttons toggle sheets, `opener`
  makes any component open one, and any callback opens one with
  `open_sheet`. Only a real click opens a sheet, and closed sheets stay
  mounted, so what's in them survives.
- `UserMenu(tone=...)`: the user's menu in the bar's colors.
- `sifti.callbacks`: sifti's own callbacks (`sifti_callback`), installed
  into every app `mount_dash` makes, or by `sifti.install(app)`; and
  `rising_click`, telling a click from a re-rendered button's old count.
- "Close", in Spanish, Japanese, and Chinese (drafts).

### Changed

- **Breaking:** chat attachments' callback is on sifti's own list, not
  Dash's global one, so every app gets it, not only the first in a process.
  An app made with `dash.Dash` (not `mount_dash`) and using
  `ChatInput(attach=True)` calls `sifti.install(app)` once.
- **Breaking:** `sifti[mantine]` and `sifti[server]` skip Mantine
  Components 3.0 (`>=2.8,!=3.0.*`). 3.0 hid kept-mounted content (closed
  drawers and modals) with React's Activity, which stops its effects; 3.1
  went back to `display: none`. Apps on 3.0 move to 3.1; 2.x stays fine.

## 0.21.0 (2026-12-15)

### Added

- `sifti.grid`: `Grid`, tables to sort, search, filter, and select rows in,
  on Dash AG Grid, with a new extra, `sifti[grid]` (in `sifti[all]` too).
  `search=True` adds a box above the grid filtering on every column as you
  type, ignoring case; `filters=True` a filter row under the headers;
  `selection="single"` or `"multiple"` checkboxes, read from the grid's
  `selectedRows`; `muted_field` quieter rows. Colors and font follow the
  theme, dark included.
- Columns: `text_column` (wrapping, the rows `max_lines` tall with longer
  text scrolling in its cell), `label_column`, and `number_column`
  (d3-format specifiers, blank for `None`, and `at_least_field` marking
  lower bounds, "≥ 42"). `grid_rows` turns a DataFrame into rows that travel
  as JSON; `table_height` fits a page of them.
- "Search", in Spanish, Japanese, and Chinese (drafts).

## 0.20.1 (2026-12-14)

### Fixed

- `current_user()` in a background callback is the user who started it:
  Dash copies the request's headers onto the callback's context, and a
  header resolver reads them there (0.20.0 knew only a fixed user in a
  background callback). An app can attribute what a background job
  creates to whoever asked for it.
- `header_user` finds its headers whatever the case of their names, as
  HTTP has them: the copied headers are a plain dict, and HTTP/2 proxies
  send names in lowercase.


## 0.20.0 (2026-12-13)

### Added

- `sifti.users`: who uses the app, per request. A `User` (a stable `id`, a
  `name`, and optionally an email, an avatar image, roles, and anything
  else in `extra`); `current_user()`, set for each request by
  `install_user` and for a block by `use_user`; and two resolvers:
  `fixed_user` (one user per process, also current outside requests) and
  `header_user` (the user a trusted proxy names in request headers;
  oauth2-proxy's header names by default). sifti signs no one in: that's
  the deployment's.
- A fixed user's id is their name as a slug (`user_slug`: lowercase, each
  run of anything but letters and digits one hyphen, accents kept) unless
  an id is given, so an app's existing ids by name carry over.
- `mount_dash(user=, logout_url=)`, and the settings `user_name`, `user_id`,
  `user_header`, and `logout_url`: a header names the user behind a proxy
  (and wins over a name), else a name gives the fixed user, else there's
  no user.
- `sifti.mantine.UserMenu`: the app's menu, opened from the user's avatar
  (initials without an image), with their name, a profile link, the app's
  own Mantine items, and Sign out when there's a logout address; with no
  user, the same items from a plain menu icon. Other keyword arguments
  reach `dmc.Menu`, for an app's own styling.
- `sifti.mantine.user_speaker`: the user's `ChatSpeaker` (their name and
  image, on the right), or "You" with no user.
- `.sifti-visually-hidden` in `sifti.css`: text for screen readers only.
- Translations of "You", "Profile", "Sign out", and "Open the menu" (drafts).


## 0.19.0 (2026-12-10)

### Added

- Named colors (`sifti.named_colors`): an app or a domain library registers
  its palette once, by name, with a value for light pages and one for dark
  (`register_colors({"running": ("#1c7ed6", "#74c0fc")})`). Its CSS uses
  `var(--sifti-color-<name>)`, which switches with Mantine's color scheme;
  its components take `color_variable(name)` wherever they take a CSS color
  (a status's mark, say); and Python needing the value itself (a chart) asks
  `color_named(name)`, for the current theme. sifti registers no names of
  its own.
- `mount_dash` serves the named colors' stylesheet (`/_sifti/colors.css`,
  made when asked for, never cached) and links it on every page;
  `add_named_colors(app)` does the same for a Dash app made otherwise.

## 0.18.1 (2026-12-10)

### Changed

- Code blocks in chat entries are framed, with a thin border in the theme's
  border color, and a wide line scrolls inside the frame with a scrollbar
  that stays visible (styled, so macOS doesn't hide it until scrolled). An
  app that drew its own frame can drop it.

### Added

- Browser tests: each chevron side's turn (right then down on the left,
  down then up on the right), and a wide chat code block's frame and
  scrollbar. The browser tests now run with scrollbars shown, as people see
  pages (headless Chromium hides them by default).

## 0.18.0 (2026-12-10)

### Changed

- A collapsible panel's chevron is on the left by default, a disclosure
  triangle: before the title, pointing right when closed and down when open,
  as tree views and the browser's own `<details>` do (sifti's findings
  groups and chat reasoning sections already look so). It was on the right,
  pointing down and turning up: `Panel(..., chevron_position="right")` keeps
  that, an accordion's turn, as Mantine's Accordion does.

### Added

- `Panel(chevron_position="left" | "right")`, the chevron's side, its turn
  following the side. The title row carries `sifti-panel-chevron-left` or
  `-right`, for an app's CSS.

## 0.17.0 (2026-12-07)

sifti names none of the libraries built on it, in its code or its docs.

### Changed

- **Breaking:** the standard data style is `sifti.theme.STANDARD_DATA`
  (named "standard"), in place of its old domain-named constant. Import the
  new name.
- **Breaking:** what charts record in a figure's `layout.meta` (findings, an
  omnibus result, interactivity) is under `meta["sifti"]`, and click
  payloads travel as `sifti_payload` (in a `_sifti_click_payload` column).
  Read them through sifti (`findings_of`, `omnibus_of`, `click_payload`) and
  nothing else changes; code reading the old keys directly must use the new
  ones, and figures saved before still load, without their findings.
- **Breaking:** the locale cookie's pre-sifti name is no longer read: a user
  who chose a language before sifti 0.7 chooses it once more.
- `tests/test_boundary.py` checks that sifti imports only the standard
  library and what `pyproject.toml` declares (an allowlist), rather than
  naming the libraries it must not import.
- The README's plans moved to a section of their own near the end, and
  `docs/FLOW-PLAN.md` describes the app it was written for generically;
  its step 1, browser tests, is marked done.
- Install hints in `sifti.dash` and `sifti.stats` name sifti's own extras.

## 0.16.3 (2026-12-07)

The first release after sifti reached PyPI. No change to sifti's code.

### Added

- The README's PyPI badge, with the latest version.
- Dependabot, proposing updates to the workflows' actions monthly.

### Changed

- The README's Python badge reads the supported versions from PyPI, in
  place of `pyproject.toml` on GitHub, whose badge didn't render.
- The workflows' actions are versions that run on Node.js 24 (checkout and
  setup-python 7, upload-artifact 7, download-artifact 8), ending
  GitHub's Node.js 20 deprecation notice.

## 0.16.2 (2026-12-07)

The logo's word in the family's typeface. No change to sifti's code.

### Changed

- The wordmark is Montserrat SemiBold, upright, the lettering of SIFT's logo
  and its other projects', in place of Inter Display ExtraBold Italic. The i dots,
  purple and teal, are round and sit centered over upright stems; the tiles
  are unchanged. The SVGs, their PNG renders, and the social preview card
  are redrawn; the square mark has no letters and stays as it was.

## 0.16.1 (2026-12-07)

A logo. No change to sifti's code.

### Added

- The logo, in SIFT's purple and teal: four dashboard tiles, two pale ones
  holding a network and a bar chart, beside the wordmark, whose two i dots
  are purple and teal. In `docs/assets/`: light and dark SVGs (the letters
  outlined, so no font is needed), the README's PNG renders, a square mark
  for avatars and favicons, and a 1280×640 social preview card to upload in
  the repository's settings. `docs/assets/README.md` describes each.
- The README opens with the logo, switching between light and dark with the
  reader's GitHub theme, above centered badges: the Check workflow, the
  Python versions from `pyproject.toml`, the license, black, and ruff.
- Tests that every image the README's header links is in the repository,
  that the logo's SVGs use no font, and that the Check badge names a
  workflow that exists.

## 0.16.0 (2026-12-03)

Ready for public release, on GitHub (siftech/sifti) and PyPI. No change to
sifti's code.

### Added

- Licensed under the Apache License 2.0 (`LICENSE`), copyright Smart
  Information Flow Technologies, LLC; `NOTICE` credits Natural Earth for the
  shipped country boundaries. Both ship in the wheel.
- Package metadata for PyPI: the license (an SPDX expression, PEP 639; builds
  need poetry-core 2.2 or later), author, keywords, classifiers, and links to
  the repository, documentation, changelog, and issues.
- GitHub Actions: `check.yml` (format, lint, and tests on Python 3.11 to
  3.13, the browser tests, and the tests with Mantine Components 2.x, as GitLab
  CI did) and `publish.yml` (on a version tag: build, check, and publish to
  PyPI by trusted publishing).
- `tools/check_dist.py`: checks a build's wheel holds every file sifti needs
  besides its code (catalogs, map data, stylesheet, script, license files)
  and nothing it shouldn't, before it's published.
- `SECURITY.md` (reporting vulnerabilities privately), `CONTRIBUTING.md`
  (issues welcome; pull requests not accepted for now), and a link to private
  reporting when opening an issue.

### Changed

- The README's links are full GitHub links (PyPI shows the README away from
  the repository), and it says how to install from PyPI, that the
  translations are drafts awaiting review, and how to report issues and
  vulnerabilities.
- `.gitignore` also ignores `.env.*` files and `.venv-*` environments.

## 0.15.1 (2026-12-02)

### Changed

- **Breaking:** `match_id`'s index defaults to `MATCH`, not `ALL`: callbacks
  acting on one element at a time are the usual kind. A callback gathering
  every element into one plain output passes `index=ALL` (Dash raises when
  such a callback first runs with `MATCH`).

## 0.15.0 (2026-12-02)

### Added

- `match_id(id_type, **id_args)`: a callback's pattern for `next_id`'s ids,
  `{"type", "index": ALL}` plus the keys given, so
  `Input(match_id("btn_save_context", context=ALL), "n_clicks")` replaces
  `Input(dict(type="btn_save_context", index=ALL, context=ALL), "n_clicks")`.
  `index=` takes `MATCH` or a number; `section=` (a path or a wildcard) for
  ids made inside `id_section`. Non-ASCII values are encoded as `next_id`
  encodes them.

## 0.14.1 (2026-11-08)

### Changed

- The volume strip is styled as the marginal is: a filled density curve of
  when items were collected, in the theme's muted color on the page
  background, its axis hidden, with the marginal's baseline
  (`marginal_baseline`), instead of bars. Reflected at the time range's
  ends, so it doesn't sag there; scaled to items per time bin, which hover
  reads ("≈120 per bin"). `volume_curve` gives its numbers.

## 0.14.0 (2026-11-08)

### Added

- `TimelineDensity(normalize=...)`: None counts rows; "bin" makes each time
  bin's column sum to 1 (the mix of values in the bin, whatever its volume);
  "documents" divides each bin by the items collected in it (`collected=`:
  their times), so a heavily collected period doesn't look dense everywhere
  while a real surge of attention still shows. Contour labels switch off
  when normalized. Helpers: `normalized_grid`, `collected_counts`.
- `TimelineDensity(volume=True)`: a strip above the map with items
  collected per time bin (`collected`, or the map's own rows), on the same
  time axis; `volume_height`, `volume_gap`.

### Changed

- The inner title, the hidden-rows note, and pole labels at the edges are
  placed on the map's own top and bottom rather than the figure's (the same
  without a strip; inside the map with one).

## 0.13.3 (2026-11-08)

### Fixed

- A progress timeline step shown while running kept its loader and never
  showed its duration once it ended, though the log had it (UMAP's ten
  seconds, for instance): an item drawn once isn't reliably redrawn when its
  content changes. Items are keyed by whether their step has ended too, so a
  step that ends is drawn afresh, with its check mark and duration.

### Added

- Point clouds' hover cards take their points' colors (`PointCloudChart(...,
  hover_in_color=True)`, the default), with text that reads on them
  (`theme.readable_text_on`), so it's clear which point is under the pointer:
  a cluster's color, or each point's color on a numeric scale, interpolated
  as Plotly draws it. `False` keeps the theme's neutral cards. Helpers:
  `point_cloud.hover_label`, `point_cloud.scale_colors`.

## 0.13.2 (2026-11-08)

### Fixed

- A progress timeline rerun on the same page could show the previous run's
  steps mixed with the new run's, with impossible durations: the timeline's
  items had no ids, so a new run's were matched with the old run's by
  position. Each log now has a run token (`ProgressLog.run`, carried as
  `ProgressState.run`), and each item's id is its run and position, so a new
  run's items are always created afresh.
- A log reported to from several threads at once (a client's workers) could
  start the same step twice: whether a message was new, and starting its
  step, are now one action under the log's lock.

### Added

- `progress_running(name)`: a background callback's `running=` entries
  clearing a ProgressPanel as each run starts, its final timeline left in
  place after (`running=[..., *progress_running(name)]`).

## 0.13.1 (2026-11-08)

### Fixed

- On macOS, numerical work in a background callback (UMAP, clustering) could
  crash the process outright (a segmentation fault, "crashed on child side of
  fork", no Python error): Apple's Accelerate, NumPy's math there, hands work
  to system thread queues, which crash in the forked process Dash runs
  background callbacks in. `run` (`ensure_fork_safety`) now also sets
  `VECLIB_MAXIMUM_THREADS=1` before anything loads, restarting as it does for
  `OBJC_DISABLE_INITIALIZE_FORK_SAFETY`; values already set are left alone.
  Linux and containers are unaffected.

## 0.13.0 (2026-11-08)

### Added

- Collapsible panels: `Panel(..., collapsible=True, expanded=True,
  collapsed_layout="compact")` folds a panel under its title row, a native
  `<details>`: the whole row toggles it, keyboard operable and announced as
  expanded or collapsed, with a chevron at its right (down when closed, up
  when open, as Mantine's Accordion). Collapsed, only the title row shows, or
  with `collapsed_layout="full"` the description too. With an `id` (a string
  or a pattern-matching dict), the reader's choice is remembered for the
  tab's session (sessionStorage, by sifti.js) and restored before paint when
  Dash redraws the panel; a panel never toggled starts as `expanded`. Drawn
  and restored states aren't taken for choices. papered, sizes, margins,
  padding, and scroll_h apply as on any panel.
- `Panel`'s `title` can be components, laid out as one row.

## 0.12.0 (2026-11-08)

### Added

- `sifti.geo`: choropleth maps (`ChoroplethMap`, `choropleth_figure`) in layers
  (`MapLayer`), each with its own color scale and range, the lower layers'
  color bars hidden, each layer's boundaries trimmed to its regions; on a map
  following the page's light or dark theme, with sifti's color scales.
- Natural Earth's country boundaries (public domain), shipped:
  `"countries"` (1:50m, 240 countries) and `"countries-coarse"` (1:110m, 177),
  keyed by ISO 3166-1 alpha-3, with Natural Earth's "-99" codes resolved and
  countries sharing a code merged. `tools/natural_earth.py` prepares them.
- `register_geojson(name, source, featureidkey=)`: an app's own boundaries, a
  file or a folder of per-shard files, read on first use and kept;
  `geojson(name, ids, shards)` and `filter_geojson` for other uses.

### Changed

- `WebGraph` shows its empty message for a map with no regions, as for other
  charts with nothing to draw.

## 0.11.0 (2026-11-08)

### Added

- `sifti.status`: status lists, promoted from an app's findings list. Rows
  marked ✓ (passed), ✗ (failed), or · (neutral), the mark colored and standing
  as the row's marker, `names` in backticks shown as code; from items
  (`StatusItem`) or marked lines (`StatusList.from_lines`). Beyond the app's:
  statuses of an app's own (`register_status`), a dimmed `detail` per row,
  components as row text, `empty=` for an empty list (else nothing drawn, so it
  sits in a `Panel`), and marks labeled for screen readers. Styles in
  sifti.css.

## 0.10.4 (2026-11-08)

### Added

- `poe setup`: the step after `poetry install` for what Poetry can't install,
  today Playwright's Chromium for the browser tests. The README's development
  steps include it, and the browser tests' skip messages name it, so a
  machine without the browser says what to run instead of quietly skipping.

## 0.10.3 (2026-11-08)

### Fixed

- The browser test of a chat entry's reasoning section checked visibility at
  an instant, but Markdown renders asynchronously: it now waits for the text
  to exist (so "hidden" means closed, not yet drawn), then, after the click,
  for it to become visible.

## 0.10.2 (2026-11-08)

### Fixed

- Notifications sent from a callback, on a page with no other icons, failed:
  Dash Iconify was imported only when an icon was first drawn, which for a
  notification happens inside a callback, and Dash refuses a component library
  imported there (`ImportedInsideCallbackError`); the browser also had no code
  for it. `sifti.mantine` and `sifti.notifications` now import Dash Iconify
  when they load, so it's always registered before a page is served. Found by
  the browser tests in CI.

### Added

- A test that importing `sifti.notifications` alone, in a fresh Python,
  registers Dash Iconify with Dash; and the notification browser test reports
  whether its callback ran and the browser's errors, if it fails.

## 0.10.1 (2026-11-08)

### Fixed

- `tests/test_extras.py` no longer blocks packages an extra's own packages
  depend on: it blocked Plotly while allowing Dash, which depends on Plotly,
  so with the real Dash the `mantine` check failed. It now reads each
  package's dependencies from installed metadata, and the Plotly-missing check
  skips where Dash brings Plotly (everywhere, today).

### Corrected

- 0.9.1's "Fixed" entry overstated it: since Dash depends on Plotly, the
  `mantine` extra always brought Plotly, so `ChatEntry` never actually failed
  without it in a real install. Loading Plotly only when charts are drawn
  remains, as a tidier import.

## 0.10.0 (2026-11-08)

### Added

- `sifti.chat` and `sifti.rings`: the chat components and the score rings,
  moved out of `sifti.mantine` (1,700 lines) into modules of their own.
  `sifti.mantine` re-exports everything, so imports from it keep working.
- `BAND_NAMES` (`sifti.rings`): every band name sifti translates, for checks of
  translation catalogs, which can't find them in the code (they reach `tr()`
  through `band_of`).
- Draft translations marked: each catalog's `drafts` lists the messages
  awaiting review by a native speaker (all of them, today);
  `catalog_drafts(locale, package)` and `python -m sifti.i18n review [--list]`
  report each language's status. See "Reviewing them" in
  `docs/TRANSLATIONS.md`.
- `tests/test_mantine_properties.py`: every property sifti passes to every
  Mantine component (found by reading sifti's source) is checked against the
  installed Mantine Components, so differences between 2.x and 3.x fail the
  tests, naming the file and line.

### Removed

- The fallback to Mantine Components' pre-2.0 `NotificationProvider`, which
  sifti's minimum version (2.8) rules out.

## 0.9.2 (2026-11-08)

### Added

- Browser tests (`tests/browser/`, `poe test-browser`): components rendered in
  headless Chromium through Playwright, checking what a person would see: a
  small ring's number on one line (in each number form), escaped money shown
  as money beside rendered math, a notification sent from a callback
  appearing, and a reasoning section closed until its label is clicked.
  Without Playwright's browser they skip; CI runs them in a `browser` job.
  Playwright joins the development dependencies.

## 0.9.1 (2026-11-08)

### Fixed

- The chat, rings, panels, notifications, and `Markdown` work with only the
  `mantine` extra installed: `sifti.dash`, `sifti.findings`, and `sifti.style`
  imported Plotly at load, so `ChatEntry` failed without it. Plotly is now
  imported where charts are drawn; `WebGraph` without it says to install
  `sifti[charts]`.

### Added

- `tests/test_extras.py`: each extra's promises run in a fresh Python with
  every other extra's packages blocked (read from `pyproject.toml`), so a
  dependency leaking across extras fails the tests, whatever is installed.

## 0.9.0 (2026-11-08)

### Added

- ICD 203's likelihood bands: `LIKELIHOOD_TERMS` (seven bands at the
  directive's fixed cutoffs, in both rows of its terms, "chance" and
  "probability") and `ICD203_LIKELIHOOD_BANDS`; and `LikelihoodRing`, labeled
  with them, on the same color scale as confidence.
- `CONFIDENCE_QUINTILES`: confidence in fifths, the five bands
  `CONFIDENCE_BANDS` held before.
- Draft translations of "Likelihood" and the fourteen likelihood terms.

### Changed

- **Breaking:** `CONFIDENCE_BANDS` (and so `band_of` by default, and
  `ConfidenceRing`) now holds ICD 203's three confidence levels, Low,
  Moderate, and High, in equal thirds (the cutoffs being sifti's choice, not
  the directive's), also named `ICD203_CONFIDENCE_BANDS`. For the five bands
  as before, use `CONFIDENCE_QUINTILES`.

## 0.8.0 (2026-11-08)

### Added

- `Markdown` (`sifti.dash`): sifti's Markdown, Dash's `dcc.Markdown` with
  math (LaTeX through MathJax) when asked, and `escape_currency`, a safety net
  escaping each `$` before a digit (outside code and displayed math), so
  amounts of money aren't read as math. `configure_markdown` sets both
  app-wide (both off by default); `escape_currency(text)` is the safety net on
  its own.
- Math in chat: `ChatEntry(math=..., escape_currency=...)`, for the message
  and its reasoning; `stream_reply(escape_currency=...)`, escaping what it
  shows but not the `StreamedReply` it returns.
- `docs/APP-SETUP.md`: everything an app sets once at startup, in one place,
  with what `sifti.server` does automatically.

## 0.7.3 (2026-11-08)

### Added

- `docs/FLOW-PLAN.md`: the plan for a React Flow component (`sifti-flow`, a
  separate package) to replace an app's use of dash-flows: the app's needs,
  findings from dash-flows' source, the decision and its reasons, a staged
  plan starting with browser tests for sifti, design notes, and open
  questions. Not started.

## 0.7.2 (2026-11-08)

### Changed

- `CONFIDENCE_SCALE` starts at crimson (`#b0182c`) and stays red until 0.25
  (`#d63a33`), then turns through orange to amber at 0.5, so low confidence
  reads as red: before, the scale turned orange right away (0.1 was
  `#db603c`; now `#bf272f`). The upper half is unchanged.

## 0.7.1 (2026-11-08)

### Fixed

- Ring labels fit their rings: each line is sized to the room Mantine leaves
  inside the ring (its size less four thicknesses), and numbers never break
  across lines, which in small rings split "0.85" or "85%" and broke the
  layout.

### Changed

- `CONFIDENCE_SCALE` turns a clear green by 0.65 and deepens to pine
  (`#1e6b45`) at 1, instead of passing through olive on its way to a bright
  grass green.
- A ring's thickness defaults to a tenth of its size (at least 3 pixels),
  leaving room for its label at small sizes; the default 80-pixel ring keeps
  its thickness of 8.

## 0.7.0 (2026-11-08)

### Added

- A model's reasoning in chat: `ChatEntry(thinking=..., thinking_seconds=...,
  thinking_open=...)` shows it in a collapsible section above the reply,
  closed by default. `stream_reply` fills it from `("thinking", piece)`
  events, labeled "Thinking…" while it lasts and "Thought for 12 s" once the
  reply begins; `StreamedReply.thinking` holds it all.

### Removed

- **Breaking:** the transitional class names from before sifti was its own
  library (the panel's and the chat's). Components carry only their
  `sifti-` classes; CSS still using an old name needs only its prefix
  changed to `sifti-`. The old locale cookie is still read, so users keep
  their chosen language.

## 0.6.1 (2026-11-08)

### Fixed

- The tests checking sifti's properties against the real `RingProgress` and
  `NotificationContainer` read them from the components' constructors rather
  than building one, which failed for `RingProgress` (it requires `sections`).

## 0.6.0 (2026-11-08)

### Added

- Score rings at three densities: `label="number"` (a bold number alone, for
  small rings), `"both"` (the number with the band beneath, no name), and the
  new `"full"` (the name, the number, and the band, for large rings), each
  line sized to the ring, the number largest and boldest, never below a
  legible size.
- `number=` for how a ring's number reads, in any label: `"percent"` (73%),
  `"plain"` (73), or `"value"` (0.73).

### Changed

- A ring's default label is `"number"` (as `"percent"` was); `label="percent"`
  and `label="value"` still work, as `"number"` in that form. `"both"` now
  puts the number first, the band beneath it.

## 0.5.0 (2026-11-08)

### Added

- `ScoreRing` (`sifti.mantine`): a ring filled to a 0-to-1 value, colored from a
  scale at that value, the rest gray, with a percent, value, band, both, or
  anything else in the middle, and an optional tooltip. Tiny values stay
  visible as a sliver; None shows an empty ring.
- `ConfidenceRing`: a `ScoreRing` for confidence: red through yellow to green,
  labeled by quintile (Low, Moderately low, Moderate, Moderately high, High),
  with "Confidence: 73% (Moderately high)" on hover. `band_of(value, bands)`
  gives a value's band name.
- `color_at(value, scale)` (`sifti.theme`): a color from a scale of (position,
  color) stops, blended in OKLab for even, clean steps; with
  `DEFAULT_SCALE`, `CONFIDENCE_SCALE`, and `COLORBLIND_SAFE_SCALE`.
- Translations of the ring's words in the draft catalogs, awaiting review.

## 0.4.0 (2026-11-08)

### Added

- `sifti.notifications`: brief messages from any callback, on Mantine
  Components' `NotificationContainer`. `NotificationCenter()` in the layout
  (sifti.server's default layout includes one); `notify(success(...))`,
  `info`, `warning`, `error`, and `progress` (a spinner, then
  `update(id, ..., kind="success")`); `hide_notifications` and
  `clear_notifications`; and `register_kind` to change or add kinds of
  notification for the whole app. `notify` uses Dash's `set_props`, so
  callbacks, background ones included, needn't declare an output for it.

### Changed

- The default layout's notifications area has the id `sifti-notifications`
  (so `notify` finds it) and sits at the bottom right, Mantine's default,
  rather than the bottom left.

## 0.3.2 (2026-11-08)

### Added

- `poe archive` packs the last commit as `../<repository>.zip` (named for the
  repository's folder), warning about uncommitted changes, which it leaves out.

## 0.3.1 (2026-11-08)

### Added

- `poe release` and `poe tag` refuse to run unless `CHANGELOG.md` has a
  section for the version being released (`poe require-changelog`), so a
  release can't go out without its notes.

### Changed

- Attachments stored without a configured store (no `mount_dash`, no
  `SIFTI_ATTACHMENTS_DIR`) go to the project's own folder,
  `<project>/.cache/sifti/attachments`, rather than the system's temporary
  folder: nothing is kept outside the project. The project is the nearest
  folder, from where the program runs, holding `pyproject.toml` or `.git`.

## 0.3.0

### Added

- `ChatEntry(time=..., time_format=...)`: a timestamp at the header's right, an
  HTML `<time>` with the class `sifti-chat-time`, localized, with the full date
  and time on hover; `chat_time` makes the same element anywhere.
- `ChatEntry(footer_bleed=True)`: a footer reaching the card's edges and
  corners, for tinted footers.
- `CodeView(code, language)`: highlighted code, scrolling past a maximum
  height, with a Copy button copying the exact text.
- `PropVals(..., layout="list")`: each label above its value, one per row.

### Changed

- `ChatEntry`'s content is optional: with none, an entry is its title bar and
  footer, with no empty body between.
