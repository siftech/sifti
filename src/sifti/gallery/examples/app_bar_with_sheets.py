"""An app's bar, with links to its pages (the page showing is marked) and
the buttons of its sheets: a drawer and a modal. Here inside the page; an
app's spans the window, above everything."""

import dash_mantine_components as dmc

from sifti.shell import AppBar, BarLinks, Sheet, Sheets


def example():
    sheets = Sheets(
        [
            Sheet(
                "notes",
                "Notes",
                dmc.Text("A drawer, for things to keep beside the work."),
                kind="drawer",
                icon="tabler:notes",
            ),
            Sheet(
                "about",
                "About",
                dmc.Text("A modal, for something to read or settle first."),
                kind="modal",
                icon="tabler:info-circle",
            ),
        ],
        group="gallery-app-bar",
    )
    bar = AppBar(
        "My app",
        left=[BarLinks([("Home", "/"), ("This page", "/components/app-bar")])],
        right=[sheets.buttons()],
        href=None,
    )
    return dmc.Stack([bar, sheets.around(dmc.Text("The page's content."))])
