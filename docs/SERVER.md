# Server

Apps built on sifti run as one web server: FastAPI hosting the Dash app,
run by uvicorn. `sifti.server` sets it up the way sifti's components need,
safely by default. `pip install 'sifti[server]'`.

```python
from pathlib import Path

from pydantic_settings import SettingsConfigDict
from sifti.server import ServerSettings, create_server, mount_dash, run

APP_DIR = Path(__file__).parent


class Settings(ServerSettings):  # the server's fields, plus the app's own
    model_config = SettingsConfigDict(env_prefix="myapp_", cli_parse_args=True)

    title: str = "My App"
    service_url: str = "http://localhost:9000"


settings = Settings()


def create_app():
    server = create_server(settings=settings, status={"version": VERSION})
    # API routes go here, before Dash is mounted at "/" (see Routes).
    mount_dash(server, settings=settings, root=APP_DIR)  # assets/, pages/: from here
    return server


if __name__ == "__main__":
    run("app:create_app", settings=settings)
```

The helpers return an ordinary FastAPI server and Dash app, so anything they
don't cover is done afterward, as usual.

## Running a server

Three ways, all serving the same app factory (`create_app`, returning the
FastAPI server):

**1. The app's own entry point** (`python app.py`), with `run`:

```python
if __name__ == "__main__":
    run("app:create_app", settings=settings)
```

```bash
python app.py --port 8050 --debug   # with cli_parse_args=True in the settings
MYAPP_PORT=8050 python app.py       # or from the environment (or .env)
```

**2. uvicorn directly,** for deployment tooling that expects it:

```bash
uvicorn app:create_app --factory --host 0.0.0.0 --port 8050
```

Here settings come from the environment and `.env` only (uvicorn has no idea
of the app's settings), and the macOS fork-safety step `run` takes is skipped.

**3. From an application's own command line,** where the app has commands of
its own (a CLI with Typer, Click, or argparse):

```python
@cli.command()
def ui(port: int = 8050, debug: bool = False):
    """Start the interface."""
    run("myapp.ui:create_app", settings=UiSettings(port=port, debug=debug))
```

`ServerSettings` never reads `sys.argv` unless the settings class asks
(`cli_parse_args=True`), so it doesn't compete with such a CLI for arguments.

**In every case, the factory must be importable by name** (`"module:function"`):
with reloading (`debug`) or several workers, uvicorn imports it afresh in a new
process. That process rebuilds the settings from the environment, so `run`
first writes the settings it was given into the environment under their prefix
(`export_settings`): values from a command line reach the factory there too.

## Settings

`ServerSettings` holds the server's settings, for your app's settings to
extend (pydantic-settings): `host`, `port`, `debug`, `log_level`, `title`,
`version`, `secret_key`, `assets`, `pages`, `cache_dir`, `features`, and
the user's: `user_name`, `user_id`, `user_header`, and `logout_url` (see
**Users**, below); `data_dir` (where the app keeps its data: a relative
`profile_path` is found there, and `data_path(name, settings=, root=)` finds
the app's own files there too; relative to the app's root, which it is by
default); and profiles': `profile_path` (the SQLite file profiles are kept
in, in `data_dir`; none: in memory, lost on restart),
`session_profiles` (a profile for each browser when nobody is signed in,
default true), `session_profile_days` (how long an idle one is kept,
default 7), and `pins_without_profile` (pin controls with no profile to pin
to: `"hide"`, the default, or `"disable"`).

`version` is the app's, shown in `/status` and the API docs (`create_server`
also takes `version=` directly). Set it from the app's own `pyproject.toml`,
through its installed metadata:

```python
from sifti.server import ServerSettings, package_version

class Settings(ServerSettings):
    version: str | None = package_version("myapp")
```

Only the app's version appears by default: listing every library's exact
version on a public route helps anyone looking for known vulnerabilities. Add
them deliberately with `status=` if they're needed.

- **Read from** the environment (`SIFTI_PORT=8050`, or with your own prefix,
  `MYAPP_PORT=8050`), then a `.env` file.
- **The command line** only when your app opts in (`cli_parse_args=True`, as
  above): `python app.py --port 8050`. Off by default, since a library parsing
  `sys.argv` would surprise tools that run your code with arguments of their
  own (pytest, uvicorn's reloader).
- **`secret_key`** is pydantic's `SecretStr`: shown as `**********` wherever
  settings are printed or logged.
- **Every helper takes `settings=`** (this class, or any object with the same
  fields) and explicit arguments win over it, `None` included:
  `mount_dash(server, settings=settings, pages=None)` serves a single page
  whatever the settings say.

## What `mount_dash` sets up

- **Mantine:** all of Mantine's stylesheets (plus your `stylesheets=`), and
  the layout inside `MantineProvider` (unless it already is one). Without a
  `layout=`, the default is the pages in an app shell, with notifications.
- **Pages** from the `pages` directory, when there is one (`pages=None` for a
  single page, which then needs a `layout=`).
- **Background callbacks:** diskcache in `cache_dir`, by default. That suits
  one machine; with several server processes or machines, pass a Celery
  manager as `background=`. `background=False` for none.
- **Everything served locally,** nothing from CDNs (for air-gapped networks).
- **Translations** per user (`sifti.i18n.install_locale`), and sifti's
  stylesheet and script.
- **The favicon** at `/favicon.ico`, when `assets/favicon.ico` exists.
- **Users** (`sifti.users`): every request's user, from `user=` (a resolver,
  or a `User`), else the settings: `user_header` names a trusted proxy's
  header (`header_user`), else `user_name` (and `user_id`) a fixed user, one
  per process (`fixed_user`), else nobody. `logout_url` (a proxy's sign-out
  address) gives `UserMenu` its Sign out item. See **Users**, below.
- **Profiles** (`sifti.profile`): each person's preferences (the theme and
  language they chose among them), pins, and recent work, in
  `profile_store=`, else the SQLite file `profile_path` names, else in
  memory with a warning; a session profile for each browser when nobody is
  signed in, unless `session_profiles` is false. `profile_space=` says
  where pins and recent work belong (a function of the request: the app's
  workspace or corpus); the pin controls send their clicks to
  `/_sifti/pins`. `profiles=False` for none. Users are installed first,
  then profiles, then languages and themes, which read the profile ahead of
  their cookies.
- **Chat attachments** kept in `cache_dir/attachments`, with records signed by
  the secret key (`attachment_store=` for a store of the app's own,
  `attachment_max_size=` for the limit per file, default 25 MB). See the
  components guide's "Attachments".
- **Debugging:** `debug=True` turns on Dash's dev tools, and `run` reloads on
  code changes.

## Safety

- **A user header** is trusted as sent: `header_user` (or `user_header=`)
  belongs only behind a proxy that sets the header itself and strips any the
  browser sent. An app reachable any other way lets a visitor claim to be
  anyone, so keep it listening on `localhost` (or a private network) behind
  the proxy.
- **Status** (`/status`) answers "ok", the title, the start time, and uptime,
  plus what you pass as `status=` (a dict, or a function for live values). It
  never includes your settings unless you put them there: settings often hold
  keys and credentials.
- **The secret key** comes from `secret_key=`, else the `SIFTI_SECRET_KEY`
  environment variable. Without either, a random key is used, with a warning:
  it changes on every restart and differs between server processes, which
  breaks anything signed across them.
- **React's version:** Mantine Components 3 requires React 19, which Dash 4.5
  serves only when asked, so `mount_dash` asks for 19.2.4 whenever Mantine
  Components 3 or later is installed (`react_version="auto"`, the default),
  unless the `REACT_VERSION` environment variable already says. With 2.x,
  Dash's default React 18 is left as is (some libraries, like dash-flows 1.3,
  need it). Pass a version
  to use exactly that, or `None` for Dash's own default. It's set through a
  private Dash function, with a warning if this Dash lacks it.
- **macOS:** `run` sets `OBJC_DISABLE_INITIALIZE_FORK_SAFETY` and
  `VECLIB_MAXIMUM_THREADS=1`, restarting when either isn't set, since a forked
  process (background callbacks, reloading) can otherwise crash: the second
  keeps Apple's Accelerate, NumPy's math there, off system thread queues,
  which crash in a forked process (a segmentation fault, "crashed on child
  side of fork", with no Python error; UMAP and clustering in a background
  callback, for instance). Values already set are left alone. Linux and
  containers are unaffected.
- **macOS background jobs get the server's proxies** as environment
  variables (`sifti.lifecycle.proxy_environment`, handed over by sifti's
  background manager and set by `bound_job` before the job runs): a job
  forked from the running server crashes ("Python quit unexpectedly") on
  its first HTTP request once the server has made one, since asking macOS
  for the proxies isn't safe in a forked copy. With the variables set,
  urllib (and requests) read the environment instead, and the job's
  requests take the same proxies the server's would. A `no_proxy` is always
  among them (the system's exceptions, or localhost): it's what keeps
  urllib off the system when no proxy is set. (0.55.0 started jobs from a
  forkserver instead, which can't pickle Dash's job function, a ContextVar
  in it; `SIFTI_JOB_START`, `fork`, `spawn`, or `forkserver`, still picks
  how jobs start, for experiments.)
- **Nothing outlives the server** (`sifti.lifecycle`), so a stopped app
  never leaves a process holding its port ("Address already in use"):
  - with reloading, the process the reloader starts to serve exits once the
    reloader is gone (`run` records the reloader's process id; a daemon
    thread checks every second);
  - open requests get 5 seconds at shutdown (uvicorn's
    `timeout_graceful_shutdown`), and threads still running 5 seconds after
    that (`create_server(shutdown_grace=5)`) are logged, each with its
    Python stack, and the process exits without them. `None` waits on them
    as Python does;
  - each background job exits once the server process that started it is
    gone (Dash never ends one when its server stops, and a forked job
    holds the server's port);
  - Plotly's classes, which it loads on first use under Python's import
    lock, are loaded when the Dash app is made, not by a request thread
    (`load_plotly`).

## Users

sifti doesn't sign anyone in: that's the deployment's (an identity provider,
oauth2-proxy, or a reverse proxy in front of the app). It carries the answer.
A resolver turns each request into a `User` (or `None`), `current_user()`
reads it anywhere in the request (layouts, callbacks, and API routes), and
`use_user(user)` sets one for a block (tests, scripts, background jobs). An
API route can also take its user as a dependency, `user_of()` (see
[Routes](#routes)).

- **`fixed_user(name, id=None)`:** one user for every request, and the
  process's user outside requests. From settings: `MYAPP_USER_NAME`, and
  optionally `MYAPP_USER_ID`.
- **`header_user()`:** the user a proxy names in `X-Forwarded-User` (its id),
  `X-Forwarded-Preferred-Username` (its name, default the id), and
  `X-Forwarded-Email`: oauth2-proxy's names, changeable. No id header means
  nobody. From settings: `MYAPP_USER_HEADER=X-Forwarded-User`, which wins
  over a user name, so a development user left in a shared `.env` file
  doesn't sign everyone in.

**The id is the identity.** Work an app records is attributed to
`User.id`, which mustn't change when a name does. A fixed user's id is their
name as a slug (`user_slug`: lowercase, each run of anything but letters and
digits one hyphen, accents kept: "José Núñez" is `josé-núñez`) unless
`user_id` is set; set it before renaming someone, to keep their records.

**Background callbacks** run in another process, with no request, but
Dash copies the request's headers onto the callback's context, so
`current_user()` there is still the user who started it (header names are
matched whatever their case, as HTTP has them). Dash has made that copy
since late 2024 (Dash 4 does); with an older Dash, a background callback
behind a proxy has nobody. A fixed user is current everywhere. Callbacks over Dash's WebSocket transport get no headers, so
there `current_user()` is a fixed user or nobody.

**Where it isn't known:** a layout built once, at startup, sees only a fixed
user: build per-request menus in a layout function (`layout=` takes one).
Outside any request or callback (a script, a scheduled job), only a fixed
user is current, unless the code uses `use_user`.

## Features

Pages can be grouped by feature, one folder each, and imported only when the
feature is enabled: a disabled feature's files never run.

```
pages/
  home.py            # always on
  communities/       # the "communities" feature
    overview.py
    _shared.py       # starts with "_": a helper its pages import, not a page
  claim_extract/
    extract.py
```

The enabled features are one setting, `features`, so `mount_dash(server,
settings=settings, root=APP_DIR)` needs nothing more:

```bash
MYAPP_FEATURES=communities,claim_extract     # environment (or a JSON list)
python app.py --features communities,claim_extract   # command line
```

- Pages directly in `pages/` are always on; each subfolder is a feature, on
  when listed.
- **Features needn't be pages:** a feature can gate an API route, an option,
  or anything else. Enabled features without a pages folder are listed in the
  log at startup (`features without a pages folder: bulk_export`), which is
  also where a misspelled one shows.
- **Gating API routers:** `create_server` already knows the features (from
  settings), so routers can be included conditionally before Dash is mounted:

  ```python
  server = create_server(settings=settings)
  if "bulk_export" in enabled_features():
      server.include_router(export.router)
  mount_dash(server, settings=settings, root=APP_DIR)
  ```
- Unset (`None`, the default) means the app doesn't use feature folders:
  Dash imports the whole pages folder, as usual. An empty list means every
  feature is off.
- `mount_dash(..., features=[...])` overrides the setting.
- **URLs** are inferred by Dash from where a page sits, so a page moved into a
  feature folder gets a new one (`pages/communities/members.py` is
  `/communities/members`). Keep an existing URL with an explicit path:
  `dash.register_page(__name__, path="/communities")`.
- Pages relying on each other's code: `_`-prefixed files inside a feature
  (imported relatively, `from ._shared import ...`), or modules outside
  `pages/` entirely, for code several features share.
- **Navigation** from Dash's page registry shows exactly the enabled pages:
  `[dcc.Link(page["name"], href=page["relative_path"]) for page in
  dash.page_registry.values()]`. For anything else that varies by feature:
  `"communities" in enabled_features()`.
- Top-level page and feature names mustn't be names Python could import
  otherwise (`json.py`, a folder named like an installed package): the page
  would take that module's place for the whole process, so it's an error.

Without `features=`, Dash imports the whole pages folder itself, as usual.
Dash names the page modules after the running program, so its import needs
that program to be a file (`python app.py`): run another way (`python -c`,
some process managers), it fails with "module '__main__' has no attribute
'__file__'". With `features=` (a list, even empty), sifti imports them,
by their own names, however the app is run.

## Resources: what pages and callbacks share

An app builds some things once (a corpus's manager, clients for the services
it calls, a model) that its pages and callbacks all use. Dash imports pages
itself, so they can't be handed these as arguments. Give them to
`mount_dash` as the app's resources, one object of the app's own:

```python
@dataclass
class MyApp:
    """What the pages and callbacks share."""

    manager: CorpusManager
    chat: ChatClient | None = None


def create_app():
    settings = current_settings()
    resources = MyApp(manager=..., chat=...)
    server = create_server(settings=settings)
    mount_dash(server, settings=settings, root=APP_DIR, resources=resources)
    return server
```

and ask for them where they're used:

```python
from sifti.server import app_resources


def layout(**query):
    app = app_resources(MyApp)  # typed: editors know app.manager
    corpus = app.manager.current()
    ...
```

- They're kept on the Dash app (`app.sifti_resources`: one name, clear of
  Dash's own attributes), set **before the pages are imported**, so even a
  page's import can use them. Prefer reading them when a page is drawn or a
  callback runs, which keeps imports cheap.
- **Each app its own:** in a request (a layout, a callback), `app_resources`
  reads the app serving it (through Flask's `current_app`), so a process
  that makes several apps (tests do) never reads another's. Outside a
  request, it's the last app made (`dash.get_app()`).
- **API routes** get them as a dependency, `resources_of(MyApp)`, from
  their own server (`server.state.sifti_resources`): see [Routes](#routes).
- `app_resources(MyApp)` checks they're a `MyApp`, and types them as one.
  With none (before `mount_dash`, or none given), it's an error saying
  where they come from.
- **One per process:** each server process makes its own, in its app
  factory. Callbacks read them too, background ones included, when they're
  registered with the app's callback set: see below.
- **In tests,** without a Dash app:

  ```python
  with use_app_resources(MyApp(manager=FakeManager())):
      page = home.layout()
  ```
- Resources are things the app *built*. Settings stay settings: pass them
  to what needs them as the app factory builds it.
- An app made with `dash.Dash` directly sets them with
  `set_app_resources(app, resources)`, before installing its callbacks.

## Callback sets: an app's own callbacks

Dash keeps callbacks registered with `dash.callback` in a global list, and
the first app that sets itself up takes them all, emptying the list: a
second app in the same process (tests make several) never gets them, and
the first gets every module's. An app's own **callback set** avoids both:
its modules register with it, at module level, and the app installs it:

```python
# app_callbacks.py
from sifti.callbacks import Callbacks

callbacks = Callbacks("myapp")
```

```python
# notes_view.py: any module
from app_callbacks import callbacks
from sifti.server import app_resources


@callbacks.callback(Output("notes", "children"), Input("add", "n_clicks"))
def add(clicks):
    notebook = app_resources(MyApp).notebook  # this app's
    ...


@callbacks.callback(Output("report", "children"), Input("build", "n_clicks"), background=True)
def build(clicks):
    corpus = app_resources(MyApp).manager.current()  # in the worker, too
    ...
```

```python
# app.py
mount_dash(server, settings=settings, resources=MyApp(...), callbacks=[callbacks])
```

- **Into that app alone,** through `app.callback`, so background callbacks
  run on its manager. A callback registered after the set is installed (a
  page imported later) is added to the apps that installed it. An app made
  with `dash.Dash` directly: `install_callbacks(app, callbacks)`, after
  `set_app_resources`.
- **With the app's resources:** each callback is wrapped as it's installed,
  so `app_resources()` inside it returns the installing app's, even in a
  background worker. Two apps installing one set each get their own.
- **Decorated functions come back unchanged,** so a test calls one
  directly, in `use_app_resources(MyApp(...))`.
- `dash.callback` still works as it always has, for an app that's the only
  one in its process; its background callbacks can't read resources.

### Background callbacks get a copy

Dash runs each background job in a process of its own, which gets a
**copy** of the resources: forked from the server, or pickled into a
fresh process, depending on the platform and Python (fork on macOS with
Dash's manager, and on Linux before Python 3.14; Python 3.14 starts
Linux's workers with forkserver, which pickles, as Windows' spawn does).
So:

- **Shared state lives outside memory:** files, databases, services. A
  job's change to an in-memory list never reaches the server.
- **Resources must pickle, and pickle small:** leave out what's a process's
  own (locks, sessions, connections: a `__getstate__` leaving them out,
  and a `__setstate__` making them afresh) and caches that can be reloaded (a corpus manager is its
  file, not the corpus it has loaded).
- **Installing checks:** a set with background callbacks refuses resources
  that don't pickle, naming the attribute
  (`MyApp.client._lock: cannot pickle '_thread.lock' object`), so the
  problem shows at startup, not in someone's first background job; a copy
  over 10 MB is warned of, naming its largest part. It pickles as Dash's
  manager does (dill, when installed).
- On macOS, forked processes need `ensure_fork_safety()` (which `run`
  calls), and background jobs get the server's proxies (see above).
- Workers that never saw the app (Celery's) aren't supported yet.

## Errors from API routes

Raise FastAPI's `HTTPException`; `error_responses` documents it in the API's
docs:

```python
from fastapi import HTTPException
from sifti.server import error_responses


@server.get("/claims/{claim_id}", responses=error_responses(404))
async def get_claim(claim_id: int):
    if claim_id not in claims:
        raise HTTPException(status_code=404, detail=f"no claim {claim_id}")
    return claims[claim_id]
```

The answer is `{"detail": "no claim 42"}` (the `ErrorDetail` model), with a real
error status, so callers and generic tools (monitoring, retries, proxies) can
tell failure from success by the status alone, and service clients can read
the message from it. `error_responses(404,
422, ...)` gives each status its standard description.

### Unexpected errors

`create_server` also answers routes' *unexpected* errors (anything other than
an `HTTPException`), safely:

```json
{"detail": "RuntimeError: the database is down (error 3f9a2c1b)", "error_id": "3f9a2c1b"}
```

with status 500, and the full trace in the server's log under that error id,
so a user's report leads straight to it. The trace is included in the response
too only when `debug` is on (from settings): traces reveal file paths, code,
and sometimes values, so they stay out of production responses. Deliberate
`HTTPException`s are untouched. To change the logger or force traces on or
off, pass `handle_errors=False` and call `add_error_handler(server,
show_traceback=..., log=...)` yourself.

## Routes

Starlette matches routes in the order they're added, and Dash mounted at "/"
matches everything: a route added after it is never reached. So give the
app's API routes to `mount_dash` as routers, which it includes just before
mounting Dash:

```python
# routes.py: the app's API, in its own file.
from typing import Annotated

from fastapi import APIRouter, Depends
from sifti.server import resources_of
from sifti.users import User, user_of

from resources import MyApp

# Defined once, used by every route: the app's resources and the user.
App = Annotated[MyApp, Depends(resources_of(MyApp))]
CurrentUser = Annotated[User | None, Depends(user_of())]

router = APIRouter(prefix="/api")


@router.get("/claims")
def claims(app: App, user: CurrentUser):
    return app.manager.current().claim_table().to_dict("records")
```

```python
# app.py
mount_dash(server, settings=settings, resources=MyApp(...), routers=[routes.router])
```

- **FastAPI's own decorators, no wrapper:** the aliases carry what sifti
  adds, typed, so editors know `app.manager` and `user.id`.
- **`resources_of(MyApp)`** gives a route the resources of its own server,
  checked to be a `MyApp`; **`user_of()`**, the request's user (None:
  nobody), from the app's resolver (a fixed user, or the proxy's headers).
  `current_user()` works in routes too, for code further down.
- **In tests,** each is one dependency, so either can be replaced:

  ```python
  server.dependency_overrides[resources_of(MyApp)] = lambda: MyApp(manager=fake)
  server.dependency_overrides[user_of()] = lambda: User(id="rosa", name="Rosa")
  ```

  Replacing `user_of()` changes what routes are given, not what
  `current_user()` reads deeper down: send the proxy's headers
  (`X-Forwarded-User`) to change both.
- **Include, don't mount:** routes reach these through `request.app`, the
  server. A sub-application mounted with `server.mount(...)` is its own
  `request.app`, without them; routers (`routers=`, or `include_router`)
  are the way.
- Without `mount_dash` (or to add routes yourself), include them *before*
  mounting Dash at "/", or mount Dash under a path (`mount_dash(server,
  "/app", ...)`).

## From the earlier helper module

| Before | Now |
|---|---|
| `MvwsSettings` | your settings class, extending `ServerSettings` |
| `create_app(config)` | `create_server(settings=settings, status=...)` |
| `serve_dash_pages(app, route, config)` | `mount_dash(server, route, settings=settings, root=...)` |
| `run_server(name, config)` | `run(name, settings=settings)` |
| `find_dir` (searched from the helper's own file) | `find_dir(name, start)`: from your app (`root=`) |
| `/status` returning the whole config | `/status` returning only what you choose |
| a random secret key per process | `secret_key=`, `SIFTI_SECRET_KEY`, or random with a warning |
| `ErrDescription` (`{"err": ...}`, status 200) | `raise HTTPException(status, detail=...)`, documented with `error_responses(...)` |
| a boolean setting per feature (`communities_feature`, ...) | one setting, `features` (`MYAPP_FEATURES=communities,claim_extract`) |
| `utils.ensure_feature(...)` in each page, `add_pages(...)` | pages in feature folders, imported by `mount_dash` |
| `app.enabled_features` | `enabled_features()` |
| `dash.get_app().manager = ...` (fields on the Dash app) | `mount_dash(resources=...)`, `app_resources(MyApp)` |
| `prevent_update()` | `sifti.dash.prevent_update()` |
| `get_trigger()` | `sifti.dash.ensure_action_trigger()` (also ignores components merely appearing) |
