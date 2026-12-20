"""An app with pages and an API beside them, sharing what the app builds
(its resources) and who's using it (its user).

    pip install "sifti[all]"
    cp .env.example .env               # a user, until a proxy signs people in
    python app.py                      # pages at /, the API at /api, its docs at /docs

- resources.py: what's built once per process (a notebook, here), given to
  mount_dash(resources=...). Pages and callbacks ask for it (app_resources),
  routes take it as a dependency (resources_of).
- routes.py: the API, FastAPI's own routes, through two aliases (App,
  CurrentUser), given to mount_dash(routers=[...]).
- pages/: the pages; notes_view.py, what Home draws, and its callback, in
  the app's callback set (notes_view.callbacks), given to
  mount_dash(callbacks=[...]).
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import dash
import dash_mantine_components as dmc
from pydantic_settings import SettingsConfigDict

from sifti.mantine import ThemeChooser, UserMenu
from sifti.notifications import NotificationCenter
from sifti.server import ServerSettings, create_server, mount_dash, run
from sifti.shell import AppBar, AppPage, BarLinks, page_links

import notes_view
import routes
from resources import Resources

APP_DIR = Path(__file__).resolve().parent


class Settings(ServerSettings):
    """The server's settings, from PAGES_AND_API_ variables or the .env
    beside this file (a user: PAGES_AND_API_USER_NAME)."""

    model_config = SettingsConfigDict(
        env_prefix="pages_and_api_",
        env_file=APP_DIR / ".env",
    )


@lru_cache
def current_settings() -> Settings:
    return Settings()


def layout(resources: Resources):
    """The frame around every page: the bar, with the user's menu."""
    bar = AppBar(
        resources.title,
        left=[BarLinks(page_links())],
        right=[ThemeChooser(), UserMenu([])],
    )
    page = dmc.Container(dash.page_container, size="lg", py="md")
    return AppPage(bar, [NotificationCenter(), page])


def create_app():
    settings = current_settings()
    resources = Resources()
    server = create_server(settings=settings)
    mount_dash(
        server,
        settings=settings,
        root=APP_DIR,
        # sifti imports the pages (a list, even empty: with None, Dash would,
        # naming them after the running program, which isn't always a file).
        features=settings.features or [],
        resources=resources,
        callbacks=[notes_view.callbacks],  # into this app, with its resources
        routers=[routes.router],  # the API, before the pages take "/"
        layout=lambda: layout(resources),
    )
    return server


if __name__ == "__main__":
    run("app:create_app", settings=Settings(_cli_parse_args=True))
