"""Home, at /: the notes, and a box to add one. What it draws comes from
the app's resources (app_resources); its callback is in notes_view.py, given
them by app.py."""

import dash

from sifti.server import app_resources

import notes_view
from resources import Resources

dash.register_page(__name__, path="/", name="Notes", order=0, icon="tabler:notes")


def layout(**query):
    return notes_view.notes_panel(app_resources(Resources).notebook)
