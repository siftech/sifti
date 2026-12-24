"""A gallery as an app: a bar (the library's logo, or its name, linking
Home; a search box for components; a light and dark toggle), the components down the side, by category,
and the page the address names.

    python -m sifti.gallery                 # sifti's, on http://localhost:8060
    python -m sifti.gallery --port 8070     # any server setting
    python -m sifti.gallery --gallery mylib.gallery:GALLERY   # another's

A library's own `python -m mylib.gallery` can be main("mylib.gallery:GALLERY").
"""

from __future__ import annotations

import base64
from functools import lru_cache
from typing import Any

import dash_mantine_components as dmc
from dash import Input, Output, callback, dcc, html, no_update
from pydantic_settings import SettingsConfigDict

from sifti.gallery.core import Gallery, load_gallery
from sifti.gallery.pages import page_for
from sifti.mantine import ThemeToggle
from sifti.notifications import NotificationCenter
from sifti.server import ServerSettings, create_server, mount_dash, run
from sifti.shell import AppBar, AppPage, SideNav

LOCATION, CONTENT, SEARCH = "gallery-location", "gallery-content", "gallery-search"


SIFTI_GALLERY = "sifti.gallery.catalog:SIFTI"


class GallerySettings(ServerSettings):
    """The gallery's server settings (SIFTI_GALLERY_PORT=..., or --port).
    gallery: which gallery to serve, as "module:NAME" (sifti's by default);
    title: the page's title (the gallery's own unless given)."""

    model_config = SettingsConfigDict(env_prefix="sifti_gallery_")

    gallery: str = SIFTI_GALLERY
    title: str = ""
    port: int = 8060
    # Quiet: a gallery page makes dozens of requests (each example's
    # callbacks), and uvicorn logs each at "info". --log-level info for them.
    log_level: str = "warning"


@lru_cache
def current_settings() -> GallerySettings:
    return GallerySettings()


def search_box(gallery: Gallery) -> Any:
    """Every component, by name, to go to its page."""
    return dmc.Select(
        id=SEARCH,
        data=[{"value": entry.href, "label": entry.name} for entry in gallery.entries],
        placeholder="Search components",
        searchable=True,
        clearable=True,
        w=260,
        size="xs",
    )


def bar_logo(gallery: Gallery) -> str | None:
    """The gallery's logo for the bar, which is dark whatever the page's
    theme: its "dark" logo, inlined as a data URI (the app serves no files of
    the library's), or None without one."""
    file = (gallery.logos or {}).get("dark")
    if file is None or not file.exists():
        return None
    kinds = {".svg": "image/svg+xml", ".png": "image/png"}
    kind = kinds.get(file.suffix.lower(), "application/octet-stream")
    return f"data:{kind};base64,{base64.b64encode(file.read_bytes()).decode()}"


def layout(gallery: Gallery) -> Any:
    """The frame: the bar, the side navigation, and the page, which follows
    the address (no reload: the links and the search change it). The bar
    shows the library's logo when it has one (the logo is its name, so the
    name isn't repeated as text), and a toggle between the light and dark
    themes, the two the static site pictures."""
    logo = bar_logo(gallery)
    bar = AppBar(
        None if logo else gallery.name,
        left=[search_box(gallery)],
        right=[ThemeToggle()],
        logo=logo,
        logo_alt=gallery.name,
        href="/",
    )
    body = html.Div(
        [
            SideNav(gallery.sections(), id="gallery-nav"),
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


def register(gallery: Gallery) -> None:
    """The gallery's callbacks: the page for the address, and the search
    box's choice as the address."""

    @callback(Output(CONTENT, "children"), Input(LOCATION, "pathname"))
    def show_page(path: str | None) -> Any:
        return page_for(path, gallery)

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
    """The gallery the settings name, made in each server process."""
    settings = current_settings()
    gallery = load_gallery(settings.gallery)
    if not settings.title:
        settings = settings.model_copy(update={"title": gallery.title})
    register(gallery)
    server = create_server(settings=settings)
    mount_dash(
        server,
        settings=settings,
        pages=None,
        layout=lambda: layout(gallery),
        # Examples' own callbacks: before any page loads.
        callbacks=gallery.example_callbacks(),
    )
    return server


def chosen_settings(gallery: str | None = None) -> GallerySettings:
    """The settings from the command line and the environment, serving
    `gallery` ("module:NAME") unless they name another (--gallery,
    SIFTI_GALLERY_GALLERY), else sifti's."""
    settings = GallerySettings(_cli_parse_args=True)
    if gallery is not None and "gallery" not in settings.model_fields_set:
        settings = settings.model_copy(update={"gallery": gallery})
    return settings


def main(gallery: str | None = None) -> None:
    """Serve a gallery (see chosen_settings): a library's own `python -m
    mylib.gallery` is main("mylib.gallery:GALLERY"). Its settings reach the
    server's processes through the environment (sifti.server.run)."""
    settings = chosen_settings(gallery)
    chosen = load_gallery(settings.gallery)  # a mistyped name fails here, plainly
    print(running_message(settings, chosen), flush=True)
    run("sifti.gallery.app:create_app", settings=settings)


def running_message(settings: GallerySettings, gallery: Gallery) -> str:
    """What the gallery says as it starts, in place of uvicorn's own lines
    (quiet below "warning"): where it is, and how to hear more."""
    title = settings.title or gallery.title
    address = f"http://{settings.host}:{settings.port}"
    if settings.log_level.lower() in ("info", "debug", "trace"):
        return f"{title}: {address}"
    return f"{title}: {address}  (Ctrl+C stops it; --log-level info logs each request)"
