# Getting started

sifti is SIFT's interface kit: components, charts, themes, translations, and
a server, for Dash apps. This guide starts five small apps, each a little
more than the last, and then makes an app you already have ready for sifti's
components. Each app is in [`examples/`](../examples), runs as it is, and is
tested as this guide runs it.

```bash
pip install "sifti[all]"
```

## How a sifti app is put together

A sifti app is a **FastAPI server with Dash mounted in it**. FastAPI serves
whatever API the app has (and `/status`, and its docs at `/docs`); Dash
serves the pages. `sifti.server` makes both:

```python
server = create_server(settings=settings)        # FastAPI, with a status route
mount_dash(server, settings=settings, layout=...) # Dash in it, set up for sifti
run("app:create_app", settings=settings)          # uvicorn, as settings say
```

`mount_dash` does everything sifti's components need, so an app made with
it has nothing to remember: Mantine's provider (in each person's light or
dark scheme), the React version Mantine needs, sifti's own callbacks, each
request's user, theme, and language, people's profiles (their preferences
and pins), notifications, and the app's named colors.

**Settings** come from the environment, a `.env` file, or the command line
when run: an app's `Settings` extends sifti's `ServerSettings` (host, port,
debug, users, features, ...) with its own, under its own prefix
(`MYAPP_PORT=8050`). Each example reads them the same way:

```python
class Settings(ServerSettings):
    model_config = SettingsConfigDict(env_prefix="myapp_")

    title: str = "My app"


@lru_cache
def current_settings() -> Settings:
    return Settings()  # the environment (run() puts the command line's there)


if __name__ == "__main__":
    run("app:create_app", settings=Settings(_cli_parse_args=True))
```

The command line is read only when the app is run, never on import, so a
test or a server process importing `app.py` doesn't parse someone else's
arguments. `create_app` is called in each server process (uvicorn's
factory), so each makes its own.

## 1. A single page: [`examples/single_page`](../examples/single_page)

One page: a bar across the top (the app's name, a theme chooser) and a chart.
The place to begin, and enough for a dashboard.

```bash
cd examples/single_page
python app.py                # http://localhost:8000
python app.py --port 8050    # any setting, from the command line
```

```python
def layout():
    figure = BarChart(VISITS, x="month", y="visits", color="site")
    bar = AppBar(current_settings().title, right=[ThemeChooser()])
    content = dmc.Container(Panel(WebGraph(figure), title="Visits by month"))
    return AppPage(bar, [NotificationCenter(), content])


def create_app():
    settings = current_settings()
    server = create_server(settings=settings)
    mount_dash(server, settings=settings, pages=None, layout=layout)
    return server
```

The layout is a **function**, called for each page load: each person gets
their own theme, and the data as it is now. A layout built once, at
startup, would show everyone the first page load's.

## 2. Pages, and a feature: [`examples/pages`](../examples/pages)

Several pages, each its own address, linked from the bar; and a feature, a
set of pages there only when it's turned on.

```bash
cd examples/pages
python app.py                     # Home and Reports
python app.py --features alerts   # and Alerts
```

Each page is a file in `pages/` registering itself, with its address, its
name, its place in the bar, and its icon:

```python
dash.register_page(__name__, path="/reports", name="Reports", order=1, icon="tabler:report")


def layout(**query):
    return Panel(dmc.Text("Reports go here."), title="Reports")
```

The bar's links come from what's registered, so there's no list to keep
beside the pages: `BarLinks(page_links())`. The app's name in the bar links
Home. Changing pages swaps only the middle of the page
(`dash.page_container`); the bar and anything that pops up stay.

**A feature** is a folder in `pages/` (`pages/alerts/`), turned on by the
`features` setting (`PAGES_FEATURES=alerts`). Off, sifti never imports it:
no page, no link, and its addresses aren't found. Pass
`features=settings.features or []` to `mount_dash`: with `None`, Dash would
import every folder itself, features or not.

## 3. Pages and an API: [`examples/pages_and_api`](../examples/pages_and_api)

Pages and an API beside them, sharing what the app builds once (a notebook,
here: an app's would be its data, clients for the services it calls, a
model) and who's using it.

```bash
cd examples/pages_and_api
cp .env.example .env   # names a user, until a proxy signs people in
python app.py          # pages at /, the API at /api, its docs at /docs
```

**Resources** are what the app builds once per process, in one dataclass
of its own, given to `mount_dash(resources=...)`:

| Where | How it gets them |
|---|---|
| a page's `layout()` (Dash calls it) | `app_resources(Resources)`, typed |
| an API route | `Depends(resources_of(Resources))` |
| a callback in the app's callback set | `app_resources(Resources)`, the installing app's, even in a background job (which gets a copy) |
| a test | `use_app_resources(Resources(...))`, or call the function with them |

**Callbacks** register with the app's own set, at module level, and the
app installs it, so they reach this app alone and run with its resources
([SERVER.md](SERVER.md#callback-sets-an-apps-own-callbacks)):

```python
callbacks = Callbacks("notes")


@callbacks.callback(Output(NOTES, "children"), Input(ADD, "n_clicks"), State(TEXT, "value"))
def add(clicks, text):
    notebook = app_resources(Resources).notebook
    ...


mount_dash(server, settings=settings, resources=resources, callbacks=[callbacks])
```

**The API** is FastAPI's own routes, taking the resources and the user
through two aliases defined once:

```python
App = Annotated[Resources, Depends(resources_of(Resources))]
CurrentUser = Annotated[User | None, Depends(user_of())]

router = APIRouter(prefix="/api")


@router.post("/notes")
def add_note(new: NewNote, app: App, user: CurrentUser): ...
```

and given to `mount_dash(routers=[routes.router])`, which includes them
before Dash takes every other path (a route added after Dash at "/" is
never reached).

**Users:** `PAGES_AND_API_USER_NAME="Rosa Siftie"` gives the app one user,
for development or a single-user app; behind a proxy that signs people in,
`PAGES_AND_API_USER_HEADER=X-Forwarded-User` takes each request's user from
it (only behind such a proxy: [SERVER.md](SERVER.md#users)). Pages,
callbacks, and routes all read the same user: `current_user()`, or
`user_of()` as a route's dependency.

## 4. A Dash app you already have: [`examples/existing_dash`](../examples/existing_dash)

An app made with `dash.Dash` itself, on its own server, using sifti's
components. It does by hand, once, what `mount_dash` would:

```python
react = resolve_react_version(dmc)         # Mantine 3 runs on React 19
if react:
    set_react_version(dash, react)          # before making the app

app = dash.Dash(__name__)
sifti.install(app)                          # sifti's own callbacks
install_theme(app.server)                   # each person's theme
install_locale(app.server)                  # each person's language
app.layout = provided(dmc, layout)          # Mantine's provider, in their scheme
# and NotificationCenter() in the layout, for notify()'s messages
```

```bash
cd examples/existing_dash
python app.py                     # Dash's own server
python -m sifti.check app:app     # what's missing, if anything
```

## 5. A FastAPI service you already have: [`examples/existing_fastapi`](../examples/existing_fastapi)

A service with routes of its own, gaining a page beside them. `service.py`
is the service, untouched; `head.py` mounts sifti's Dash on its server,
under a path, so its routes keep their addresses:

```python
from service import server

mount_dash(server, "/ui", title="Inventory", pages=None, layout=layout)
```

```bash
cd examples/existing_fastapi
uvicorn head:server   # /items as before, and the page at /ui
```

Mounted at "/" instead, Dash would answer every path added after it, so a
service adding routes later mounts Dash under a path, or gives `mount_dash`
its routers.

## Making an app ready for sifti

Every sifti component needs a few things from the app around it. An app
made by `mount_dash` has them all; one made otherwise (example 4) sets them
up itself:

| What | Without it | How |
|---|---|---|
| Mantine's provider around the layout | Mantine's components (and sifti's) don't draw | `provided(dmc, layout)` (a layout function stays a function), or `dmc.MantineProvider(layout, forceColorScheme=color_scheme())` |
| React 19, for Mantine Components 3 | Mantine's components don't draw | `set_react_version(dash, resolve_react_version(dmc))` before making the app, or `REACT_VERSION=19.2.4` |
| sifti's own callbacks | sheets, pins, chat attachments, and the like do nothing | `sifti.install(app)`, once |
| `NotificationCenter()` in the layout | `notify()`'s messages never appear | add it to the layout (once, at its top) |
| profiles, for pins and preferences | a pin's click saves nothing | `install_profile(app.server, store=...)`, after `install_user` |
| named colors served | `var(--sifti-color-...)` is empty | `add_named_colors(app)`, when the app registers colors |
| each person's theme | everyone gets the app's default | `install_theme(app.server)` |
| each person's language | sifti's text is in the default language | `install_locale(app.server)` |
| users | `current_user()` is None | `install_user(app.server, resolver)` ([SERVER.md](SERVER.md#users)) |

**Checking:** `check_app` says what's missing or misconfigured, in plain
sentences, each with its fix. An "error" means some component won't work;
"advice" means a feature is off, which may be the app's choice:

```python
from sifti.check import check_app

for problem in check_app(app):  # a Dash app, or a server mount_dash used
    print(problem)
# error: Mantine's provider: the layout isn't inside Mantine's provider, ...
#   Fix: wrap it: dmc.MantineProvider(layout, ...), or sifti.server.provided(...)
```

From a shell, on an app's module (an app, a server, or a factory making
one); it exits with 1 when there's an error, for CI:

```bash
python -m sifti.check app:app
python -m sifti.check app:create_app
```

And in a test, to keep it so:

```python
def test_the_app_is_ready_for_sifti():
    assert [str(problem) for problem in check_app(app)] == []
```

It builds the app's layout once, as a page load would. A pages app's pages
aren't built: check one with `check_app(app, layout=page.layout())`.

## Where next

- **The gallery:** every component working, the code that drew it, and
  what it takes. `pip install "sifti[gallery]"`, then
  `python -m sifti.gallery` (http://localhost:8060).
- [APP-SETUP.md](APP-SETUP.md): the app-wide choices (Markdown and math,
  translations, poles, named colors, notifications, themes), made once at
  startup.
- [SERVER.md](SERVER.md): settings, users, features, resources, routes, and
  errors from API routes.
- [COMPONENTS.md](COMPONENTS.md) and [CHARTS.md](CHARTS.md): what there is
  to put on a page.
- [TRANSLATIONS.md](TRANSLATIONS.md): sifti's languages, and an app's own.
