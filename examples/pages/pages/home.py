"""Home, at /: the app's name in the bar links here too."""

import dash
import dash_mantine_components as dmc

from sifti.dash import Panel

dash.register_page(__name__, path="/", name="Home", order=0, icon="tabler:home")


def layout(**query):
    """Drawn as the page loads (Dash passes the address's query)."""
    return Panel(
        dmc.Text("Welcome. Reports are a link away; Alerts, a feature away."),
        title="Home",
    )
