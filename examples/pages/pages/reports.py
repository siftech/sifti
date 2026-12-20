"""Reports, at /reports: always on."""

import dash
import dash_mantine_components as dmc

from sifti.dash import Panel

dash.register_page(
    __name__,
    path="/reports",
    name="Reports",
    order=1,
    icon="tabler:report",
)


def layout(**query):
    return Panel(dmc.Text("Reports go here."), title="Reports")
