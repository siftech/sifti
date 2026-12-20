"""Alerts, at /alerts: a feature's page. More of its pages go in this folder
(pages/alerts/rules.py, say, at /alerts/rules)."""

import dash
import dash_mantine_components as dmc

from sifti.dash import Panel

dash.register_page(
    __name__,
    path="/alerts",
    name="Alerts",
    order=2,
    icon="tabler:bell",
)


def layout(**query):
    return Panel(dmc.Text("Alerts go here."), title="Alerts")
