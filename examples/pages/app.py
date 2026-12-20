"""An app with pages: each its own address, linked from the bar, and a
feature whose pages are there only when it's turned on.

    pip install "sifti[all]"
    python app.py                         # Home and Reports
    python app.py --features alerts       # and Alerts, a feature
    # or PAGES_FEATURES=alerts in the environment, or a .env file

The pages are Dash pages, in pages/: each file registers itself
(dash.register_page) with its address, name, place in the bar (order=), and
icon. The bar's links come from what's registered (page_links), so a page
needs no list kept beside it, and a feature that's off has no page, no
link, and its files never run. A feature is a folder in pages/
(pages/alerts/), turned on by the features setting.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import dash
import dash_mantine_components as dmc
from pydantic_settings import SettingsConfigDict

from sifti.mantine import ThemeChooser
from sifti.notifications import NotificationCenter
from sifti.server import ServerSettings, create_server, mount_dash, run
from sifti.shell import AppBar, AppPage, BarLinks, page_links

APP_DIR = Path(__file__).resolve().parent  # its pages/ are found from here


class Settings(ServerSettings):
    """The server's settings, features among them (PAGES_FEATURES=alerts)."""

    model_config = SettingsConfigDict(env_prefix="pages_")

    title: str = "Pages"


@lru_cache
def current_settings() -> Settings:
    return Settings()


def layout():
    """The frame around every page: the bar (the app's name links Home), and
    whichever page the address names, in the middle (dash.page_container).
    Changing pages swaps only the middle."""
    bar = AppBar(
        current_settings().title,
        left=[BarLinks(page_links())],
        right=[ThemeChooser()],
    )
    page = dmc.Container(dash.page_container, size="lg", py="md")
    return AppPage(bar, [NotificationCenter(), page])


def create_app():
    settings = current_settings()
    server = create_server(settings=settings)
    mount_dash(
        server,
        settings=settings,
        root=APP_DIR,
        # Always a list: a feature's folder is imported only when it's named
        # (None would have Dash import every folder, features or not).
        features=settings.features or [],
        layout=layout,
    )
    return server


if __name__ == "__main__":
    run("app:create_app", settings=Settings(_cli_parse_args=True))
