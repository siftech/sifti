<h1 align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/siftech/sifti/main/docs/assets/sifti-logo-dark.png">
    <img alt="sifti" src="https://raw.githubusercontent.com/siftech/sifti/main/docs/assets/sifti-logo-light.png" width="400">
  </picture>
</h1>

<p align="center">
  <a href="https://github.com/siftech/sifti/actions/workflows/check.yml"><img alt="Check" src="https://github.com/siftech/sifti/actions/workflows/check.yml/badge.svg"></a>
  <a href="https://pypi.org/project/sifti/"><img alt="PyPI" src="https://img.shields.io/pypi/v/sifti"></a>
  <a href="https://pypi.org/project/sifti/"><img alt="Python" src="https://img.shields.io/pypi/pyversions/sifti"></a>
  <a href="https://github.com/siftech/sifti/blob/main/LICENSE"><img alt="License: Apache-2.0" src="https://img.shields.io/github/license/siftech/sifti"></a>
  <a href="https://github.com/psf/black"><img alt="Code style: black" src="https://img.shields.io/badge/code%20style-black-000000.svg"></a>
  <a href="https://github.com/astral-sh/ruff"><img alt="Ruff" src="https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json"></a>
</p>

**sifti** is SIFT's interface kit: general, domain-free building blocks for
Dash apps: components, charts, themes, translations, and a server. Domain
libraries build on sifti; sifti never depends on them.

```bash
pip install sifti           # the base: themes, dates, translations (pandas, NumPy)
pip install "sifti[all]"    # Dash components, charts, stats, Mantine, the server
```

Every component, the code that drew it, and what it takes, in light and
dark: [the gallery](https://siftech.github.io/sifti/).

<p align="center">
  <a href="https://siftech.github.io/sifti/components/effect-plane.html">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="https://siftech.github.io/sifti/shots/page-effect-plane-dark.png">
      <img alt="EffectPlane's page in the sifti gallery: its example, drawn, beside the gallery's side navigation" src="https://siftech.github.io/sifti/shots/page-effect-plane-light.png" width="720">
    </picture>
  </a>
</p>

To try them working, run the gallery yourself:

```bash
pip install "sifti[gallery]"
python -m sifti.gallery       # http://localhost:8060
```

A library built on sifti can have a gallery of its own, app and site, from
a list of its components and an example file per example: see
[galleries](https://github.com/siftech/sifti/blob/main/docs/GALLERY.md).

Start with [getting started](https://github.com/siftech/sifti/blob/main/docs/GETTING-STARTED.md):
five small apps, from a single page to an API beside pages, and what an
app you already have needs to use sifti's components (`check_app` says).
Then the guides: [setting up an app](https://github.com/siftech/sifti/blob/main/docs/APP-SETUP.md),
[charts](https://github.com/siftech/sifti/blob/main/docs/CHARTS.md), [components](https://github.com/siftech/sifti/blob/main/docs/COMPONENTS.md),
[translations](https://github.com/siftech/sifti/blob/main/docs/TRANSLATIONS.md), [server](https://github.com/siftech/sifti/blob/main/docs/SERVER.md).
What each release changed: [CHANGELOG.md](https://github.com/siftech/sifti/blob/main/CHANGELOG.md).

| Module | What it holds | Needs |
|---|---|---|
| `sifti.dash` | `Panel` (layouts, sizes, hiding, `affix=`), `WebGraph`, `EmptyState`, `PropVals`, `FindingsList`, ids and sections, callback guards | `sifti[dash]` |
| `sifti.mantine` | `Icon`, `Nuggets`, progress panels, and everything in `sifti.chat` and `sifti.rings`, re-exported | `sifti[mantine]` |
| `sifti.chat` | chat entries (with reasoning, attachments, math), their history, the input, and streaming replies (`ChatEntry`, `ChatHistory`, `ChatInput`, `stream_reply`) | `sifti[mantine]` |
| `sifti.rings` | score rings, and confidence (ICD 203's levels) and likelihood (its seven bands) on them (`ScoreRing`, `ConfidenceRing`, `LikelihoodRing`, `band_of`) | `sifti[mantine]` |
| `sifti.basic`, `sifti.tally`, `sifti.polar`, `sifti.diverging`, `sifti.delta`, `sifti.rank`, `sifti.timeline`, `sifti.effects`, `sifti.drift` | charts: bar, box, scatter, tally pies and bars, polar, diverging, delta, rank and log odds, timeline histograms and densities, effect planes, drift between two sides over time | `sifti[charts]` |
| `sifti.point_cloud`, `sifti.projection` | point clouds (space, terrain, flat); reducing high-dimensional data (UMAP, PCA) and clustering it (HDBSCAN) | `sifti[charts]`, `sifti[projection]` |
| `sifti.findings`, `sifti.significance`, `sifti.glyphs`, `sifti.clicks` | significance marks and findings on charts, click data | `sifti[charts]` |
| `sifti.stats` | the tests behind significance marks, and omnibus tests (the G-test among them) | `sifti[stats]` |
| `sifti.theme`, `sifti.presets`, `sifti.colors`, `sifti.style`, `sifti.template` | themes (the app's, and each user's: `install_theme`, `set_user_theme`, chosen with `sifti.mantine.ThemeChooser`), color assignment, chart styling | base |
| `sifti.server` | a web server: FastAPI hosting Dash, set up for sifti, run by uvicorn ([guide](https://github.com/siftech/sifti/blob/main/docs/SERVER.md)) | `sifti[server]` |
| `sifti.geo` | choropleth maps in layers (`ChoroplethMap`, `MapLayer`), on [Natural Earth](https://www.naturalearthdata.com)'s countries (shipped, public domain) or registered boundaries (`register_geojson`) | `sifti[charts]` |
| `sifti.shell` | an app's bar (`AppPage`, `AppBar`, `BarMenu`, `menu_group`, `BarLinks`) and sheets opening from it or anywhere: docks, drawers, modals, and floating windows (`Sheets`, `Sheet`, `open_sheet`) | `sifti[mantine]` |
| `sifti.callbacks` | sifti's own callbacks, installed into every app (`sifti.install(app)`; `mount_dash` does it) | base |
| `sifti.grid` | tables to sort, search, filter, and select rows in, themed like the rest (`Grid`, `text_column`, `number_column`, `label_column`), on Dash AG Grid | `sifti[grid]` |
| `sifti.flows` | siftflo's flow canvas for workflow and provenance graphs, themed like the rest, in the reader's language (`Flow`, `confidence_color`, `concept_color`; siftflo's graph classes and builders re-exported) | `sifti[flows]` |
| `sifti.status` | status lists: rows marked ✓, ✗, ·, or an app's own status, with `names` as code (`StatusList`, `StatusItem`, `register_status`) | `sifti[dash]` |
| `sifti.notifications` | brief messages from any callback: success, info, warning, error, and progress, customizable app-wide (`NotificationCenter`, `notify`) | `sifti[mantine]` |
| `sifti.date_slider` | a range slider over dates that shows them as it's dragged and says its range once let go (`DateRangeSlider`, `released_id`, `released_value`) | `sifti[mantine]` |
| `sifti.progress` | a long task's steps, durations, and fraction done (`ProgressLog`); shown by `sifti.mantine.ProgressPanel` | base |
| `sifti.poles` | the poles a domain measures along, registered by the domain (`register_poles`) | base |
| `sifti.named_colors` | an app's own palette by name, light and dark, as CSS variables and values (`register_colors`, `color_variable`, `color_named`) | base |
| `sifti.users` | who uses the app, per request: a fixed user or one a trusted proxy names (`current_user`, `fixed_user`, `header_user`); `UserMenu` and `user_speaker` in `sifti.mantine` | base |
| `sifti.i18n` | per-user translations with English fallback, and its catalogs | base |
| `sifti.values`, `sifti.dates`, `sifti.cells`, `sifti.ids` | value formatting, date reading, cell helpers, ids safe for any text | base |
| `sifti.brand` | SIFT's colors: `SIFT_PURPLE`, `SIFT_DARK`, ... | base |

The base needs only pandas and NumPy.

Importing `sifti.dash` has Dash serve sifti's stylesheet and script
(`sifti.css`, and `sifti.js` for chat autoscrolling and Ctrl+Enter). Every rule
is scoped to a `sifti-` class and sets no colors, leaving the look to the theme.

**Class names:** components carry `sifti-` classes only (`sifti-panel`,
`sifti-chat-entry`, ...).

## Poles

The theme colors poles, and pole tests default to them, but which poles exist is
up to the domain:

```python
from sifti.poles import register_poles

register_poles({"market": ("bearish", "bullish")})
```

A domain library registers its own axes the same way, when it loads.

## Named colors

An app's own palette (its step states, say) is registered once by name,
with a value for light pages and one for dark, and then shared by its CSS,
its components, and its charts:

```python
from sifti.named_colors import color_named, color_variable, register_colors
from sifti.status import register_status

register_colors({"running": ("#1c7ed6", "#74c0fc"), "done": "#2f9e44"})

register_status("running", mark="●", color=color_variable("running"))
trace_color = color_named("running")  # the current theme's value
```

`mount_dash` serves them as CSS variables (`var(--sifti-color-running)`),
switching with Mantine's color scheme, so the app's own CSS can use them
too; an app making its own Dash app calls `add_named_colors(app)`. sifti
registers no names itself.

## Users

sifti carries who is using the app; signing in is the deployment's (an
identity provider, or a proxy in front of the app). `mount_dash` gives every
request its user, from settings: `user_name` for one user per process (a
single-user app, or development), or `user_header` for the user a trusted
proxy names. Anywhere in a request:

```python
from sifti.mantine import UserMenu, user_speaker
from sifti.users import current_user

user = current_user()  # a User (id, name, email, image, roles), or None
menu = UserMenu([dmc.MenuItem("Settings", href="/settings")], profile_href="/me")
speaker = user_speaker(color="#a000aa")  # the person's chat entries
```

A user's `id` is stable: work is attributed to it, not to the name. The fixed
user's id is their name as a slug (`rosa-siftie`) unless `user_id` is set. The
header resolver trusts the header it's given, so it belongs only behind a
proxy that sets it.

## Profiles

Each person's preferences are kept between visits (`sifti.profile`): a
signed-in user's by their `id`, and with nobody signed in, a session profile
of the browser's own, until it closes. The app registers what it offers, and
reads a person's choice anywhere in a request (or background callback):

```python
from sifti.profile import Preference, preference, register_preferences, set_preference

register_preferences(
    {
        "flows.edge_labels": Preference(
            "hover",
            choices=("always", "hover", "off"),
            label="Edge labels",
            group="Display",
        ),
    },
)
preference("flows.edge_labels")  # their choice, else "hover"
set_preference("flows.edge_labels", "off")  # in a callback
```

A value the app no longer allows, or a key it stopped registering, is
ignored (the default is used), never an error. The theme and language a
person chooses are kept here too, ahead of their cookies. Profiles live in
a SQLite file, `profile_path` in the settings (relative to the settings'
`data_dir`, else to the app's root); without one, in memory, with a
warning. `ProfilePanel()` (in
`sifti.profile_panel`) lists what a person has saved, to forget or reset.

Pins say "I care about this": an item's kind and id (the app's own), in a
space the app names (`mount_dash(..., profile_space=...)`: its workspace or
corpus), private to the person. A `PinToggle(kind, item, title=)` (in
`sifti.pins`) pins or unpins at once, from any list or card; `pin_column`
does the same in a grid; `Flow(graph, pins=kind)` offers a pin on every node
of the flow canvas. A click needs no callback; `PinEvents()` in the layout
tells the app's callbacks of each pin saved. `pins()`, `pinned_first(rows, kind=)`, and
`pinned_only(rows, kind=)` let the app put them to use. Recent work is a
list of links to work the person opened: the app calls `note_recent(kind,
ref, title=, href=)`, and the work itself stays with the app's data.

## Translations

sifti ships Spanish, Simplified and Traditional Chinese, and Japanese catalogs
for its own interface text. A domain library ships catalogs for its vocabulary
the same way (`locales/<locale>.json` inside the package) and registers them
once, when it loads:

```python
from sifti.i18n import register_catalogs

register_catalogs("mylib")  # your package's name
```

The user's language cookie is `sifti_locale`.

The translations are drafts awaiting review by native speakers: usable, but
corrections are welcome (as issues). `python -m sifti.i18n review` shows each
language's status; [the translations guide](https://github.com/siftech/sifti/blob/main/docs/TRANSLATIONS.md) says
how a review goes.

## Mantine Components 2.x and 3.x

sifti works with Mantine Components 2.8 and later, on either major version, so
apps can choose: 3.x for its newer components, or 2.x where another library
needs React 18 (dash-flows 1.3, for one, fails on React 19). `mount_dash` asks
Dash for React 19 only when 3.x is installed; 2.x runs on Dash's default,
React 18. sifti's own components use only props both versions share
(how sifti tests both: [docs/DEVELOPMENT.md](https://github.com/siftech/sifti/blob/main/docs/DEVELOPMENT.md)).

## Flows

The flow canvas is its own library, [siftflo](https://github.com/siftech/siftflo),
usable without sifti; `sifti.flows` themes it for sifti apps. Who's looking
where takes the theme's colors: `your_attention(ids)` (the theme's purple),
`assistant_attention(ids)` (SIFT teal, a spark for its face), and
`teammate_attention(user, ids)` (one of the theme's six teammate colors,
kept by the person's id, `sifti.theme.teammate_color`), for the canvas's
`highlighted`. Dark themes take lighter versions of each. Its earlier
plan, written when it was to be part of sifti:
[docs/FLOW-PLAN.md](https://github.com/siftech/sifti/blob/main/docs/FLOW-PLAN.md).

## Issues and security

Issues are welcome at [github.com/siftech/sifti/issues](https://github.com/siftech/sifti/issues);
pull requests aren't accepted for now ([CONTRIBUTING.md](https://github.com/siftech/sifti/blob/main/CONTRIBUTING.md)).
Report vulnerabilities privately, as [SECURITY.md](https://github.com/siftech/sifti/blob/main/SECURITY.md) says.
Working on sifti itself (its tests, tools, and releases):
[docs/DEVELOPMENT.md](https://github.com/siftech/sifti/blob/main/docs/DEVELOPMENT.md).

## License

sifti is licensed under the [Apache License 2.0](https://github.com/siftech/sifti/blob/main/LICENSE).
Copyright 2026 Smart Information Flow Technologies, LLC. It includes country
boundaries from [Natural Earth](https://www.naturalearthdata.com), in the
public domain ([NOTICE](https://github.com/siftech/sifti/blob/main/NOTICE)).
