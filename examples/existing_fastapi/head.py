"""The service in service.py, with a sifti head: a page at /ui, beside its
routes, which are untouched.

    pip install "sifti[all]"
    uvicorn head:server                # the routes, and the page at /ui
    # SIFTI_SECRET_KEY=... keeps sessions across restarts (else a random key,
    # with a warning)

The service keeps its own server; mount_dash mounts Dash on it, under /ui,
so its routes keep their addresses. (Mounted at "/", Dash would answer
every path added after it: a route added later would never be reached.)
"""

from __future__ import annotations

import dash_mantine_components as dmc
import pandas as pd

from sifti.basic import BarChart
from sifti.dash import Panel, WebGraph
from sifti.mantine import ThemeChooser
from sifti.notifications import NotificationCenter
from sifti.server import mount_dash
from sifti.shell import AppBar, AppPage

from service import ITEMS, server


def layout():
    """The page: the inventory against its reorder points, as it is now."""
    stock = pd.DataFrame(
        [
            {"item": item["name"], "level": level, "count": item[key]}
            for item in ITEMS.values()
            for level, key in (("in stock", "count"), ("reorder at", "reorder_at"))
        ],
    )
    figure = BarChart(stock, x="item", y="count", color="level")
    bar = AppBar("Inventory", href="/ui/", right=[ThemeChooser()])
    content = dmc.Container(
        Panel(
            WebGraph(figure),
            title="Stock",
            description="The same data as /items, for people.",
        ),
        size="md",
        py="md",
    )
    return AppPage(bar, [NotificationCenter(), content])


mount_dash(
    server,
    "/ui",  # under a path: the service's routes keep theirs
    title="Inventory",
    pages=None,
    layout=layout,
)
