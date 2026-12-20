"""The gallery as an app: a bar (sifti's name, linking Home; a search box
for components; the theme), the components down the side, by category, and
the page the address names.

    python -m sifti.gallery                 # http://localhost:8060
    python -m sifti.gallery --port 8070     # any server setting
"""

from __future__ import annotations

from functools import lru_cache
from typing import Any

import dash_mantine_components as dmc
from dash import Input, Output, callback, dcc, html, no_update
from pydantic_settings import SettingsConfigDict

from sifti.gallery.catalog import CATALOG, example_callbacks, sections
from sifti.gallery.pages import page_for
from sifti.mantine import ThemeChooser
from sifti.notifications import NotificationCenter
from sifti.server import ServerSettings, create_server, mount_dash, run
from sifti.shell import AppBar, AppPage, SideNav

LOCATION, CONTENT, SEARCH = "gallery-location", "gallery-content", "gallery-search"


class GallerySettings(ServerSettings):
    """The gallery's server settings (SIFTI_GALLERY_PORT=..., or --port)."""

    model_config = SettingsConfigDict(env_prefix="sifti_gallery_")

    title: str = "sifti gallery"
    port: int = 8060


@lru_cache
def current_settings() -> GallerySettings:
    return GallerySettings()


def search_box() -> Any:
    """Every component, by name, to go to its page."""
    return dmc.Select(
        id=SEARCH,
        data=[{"value": entry.href, "label": entry.name} for entry in CATALOG],
        placeholder="Search components",
        searchable=True,
        clearable=True,
        w=260,
        size="xs",
    )


def layout() -> Any:
    """The frame: the bar, the side navigation, and the page, which follows
    the address (no reload: the links and the search change it)."""
    bar = AppBar("sifti", left=[search_box()], right=[ThemeChooser()], href="/")
    body = html.Div(
        [
            SideNav(sections(), id="gallery-nav"),
            html.Main(
                html.Div(id=CONTENT, style={"maxWidth": 1080}),
                style={"flex": 1, "minWidth": 0, "overflowY": "auto", "padding": 24},
            ),
        ],
        style={"display": "flex", "flex": 1, "minHeight": 0},
    )
    return AppPage(
        bar,
        [
            NotificationCenter(),
            dcc.Location(id=LOCATION, refresh="callback-nav"),
            body,
        ],
    )


def register() -> None:
    """The gallery's callbacks: the page for the address, and the search
    box's choice as the address."""

    @callback(Output(CONTENT, "children"), Input(LOCATION, "pathname"))
    def show_page(path: str | None) -> Any:
        return page_for(path)

    @callback(
        Output(LOCATION, "pathname"),
        Output(SEARCH, "value"),
        Input(SEARCH, "value"),
        prevent_initial_call=True,
    )
    def go_to(chosen: str | None) -> Any:
        # Go to the component's page, and empty the box for the next search.
        return (chosen, None) if chosen else (no_update, no_update)


def create_app():
    """The gallery, made in each server process."""
    settings = current_settings()
    register()
    server = create_server(settings=settings)
    mount_dash(
        server,
        settings=settings,
        pages=None,
        layout=layout,
        callbacks=example_callbacks(),  # examples' own: before any page loads
    )
    return server


def main() -> None:
    run("sifti.gallery.app:create_app", settings=GallerySettings(_cli_parse_args=True))
