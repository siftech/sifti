"""The smallest sifti app: one page, a bar across the top, and a chart.

    pip install "sifti[all]"
    python app.py                    # then open http://localhost:8000
    python app.py --port 8050        # any setting, from the command line
    SINGLE_PAGE_PORT=8050 python app.py   # or the environment (or a .env)

sifti's server is FastAPI with Dash mounted in it, set up for sifti's
components by mount_dash: Mantine's provider, each person's theme and
language, sifti's own callbacks, notifications. Nothing to remember.
"""

from __future__ import annotations

from functools import lru_cache

import dash_mantine_components as dmc
import pandas as pd
from pydantic_settings import SettingsConfigDict

from sifti.basic import BarChart
from sifti.dash import Panel, WebGraph
from sifti.mantine import ThemeChooser
from sifti.notifications import NotificationCenter
from sifti.server import ServerSettings, create_server, mount_dash, run
from sifti.shell import AppBar, AppPage


class Settings(ServerSettings):
    """The server's settings (host, port, debug, users, ...), read from
    SINGLE_PAGE_ variables, a .env file, or (when run) the command line."""

    model_config = SettingsConfigDict(env_prefix="single_page_")

    title: str = "A single page"


@lru_cache
def current_settings() -> Settings:
    """The settings, once per process, from the environment: run() puts the
    command line's there for each server process."""
    return Settings()


# Made-up numbers: an app's would come from its data.
VISITS = pd.DataFrame(
    {
        "month": ["Jan", "Feb", "Mar", "Jan", "Feb", "Mar"],
        "visits": [120, 135, 160, 80, 95, 90],
        "site": ["North", "North", "North", "South", "South", "South"],
    },
)


def layout():
    """The page, made for each page load (a function, so each person gets
    their own theme, and whatever the data is now)."""
    figure = BarChart(VISITS, x="month", y="visits", color="site")
    bar = AppBar(current_settings().title, right=[ThemeChooser()])
    content = dmc.Container(
        Panel(
            WebGraph(figure),
            title="Visits by month",
            description="Each site's visits, month by month.",
        ),
        size="md",
        py="md",
    )
    return AppPage(bar, [NotificationCenter(), content])


def create_app():
    """The app, made in each server process."""
    settings = current_settings()
    server = create_server(settings=settings)
    mount_dash(server, settings=settings, pages=None, layout=layout)
    return server


if __name__ == "__main__":
    run("app:create_app", settings=Settings(_cli_parse_args=True))
