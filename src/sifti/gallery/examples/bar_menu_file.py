"""A named menu on an app's bar (File, View, ...), in the bar's colors."""

import dash_mantine_components as dmc

from sifti.mantine import Icon
from sifti.shell import AppBar, BarMenu


def example():
    menu = BarMenu(
        "File",
        [
            dmc.MenuItem(
                "Open corpus", leftSection=Icon("tabler:folder-open", width=16)
            ),
            dmc.MenuItem(
                "Export claims", leftSection=Icon("tabler:download", width=16)
            ),
            dmc.MenuDivider(),
            dmc.MenuItem("Close", leftSection=Icon("tabler:x", width=16)),
        ],
        icon="tabler:file",
    )
    return AppBar("My app", left=[menu], href=None)
