"""What Home draws, and its callback: kept out of pages/, so a test can
draw it with a Notebook of its own. The callback registers with the app's
callback set (callbacks, below), which app.py installs: it reaches this app
alone, and reads the app's resources as it runs (app_resources)."""

from __future__ import annotations

from typing import Any

import dash_mantine_components as dmc
from dash import Input, Output, State

from sifti.callbacks import Callbacks
from sifti.dash import Panel
from sifti.notifications import notify, success, warning
from sifti.server import app_resources
from sifti.users import current_user

from resources import Notebook, Resources

NOTES, TEXT, ADD = "notes", "note-text", "add-note"

# The app's callbacks: registered here, installed by app.py
# (mount_dash(callbacks=[callbacks])).
callbacks = Callbacks("notes")


def notes_panel(notebook: Notebook) -> Any:
    return Panel(
        [
            dmc.Group(
                [
                    dmc.TextInput(id=TEXT, placeholder="A note", w=320),
                    dmc.Button("Add", id=ADD),
                ],
            ),
            dmc.Stack(note_list(notebook), id=NOTES, mt="md", gap="xs"),
        ],
        title="Notes",
        description="Also at /api/notes, for programs.",
    )


def note_list(notebook: Notebook) -> list[Any]:
    notes = notebook.notes()
    if not notes:
        return [dmc.Text("No notes yet.", c="dimmed")]
    return [
        dmc.Text(f"{note.text} ({note.author}, {note.written:%H:%M})")
        for note in reversed(notes)
    ]


@callbacks.callback(
    Output(NOTES, "children"),
    Output(TEXT, "value"),
    Input(ADD, "n_clicks"),
    State(TEXT, "value"),
    prevent_initial_call=True,
)
def add(clicks: Any, text: Any) -> Any:
    """A note, attributed to whoever's using the app."""
    notebook = app_resources(Resources).notebook
    user = current_user()
    if user is None:
        notify(warning("Name a user (PAGES_AND_API_USER_NAME) to write notes."))
        return note_list(notebook), text
    if text:
        notebook.add(text, user.id)
        notify(success("Noted."))
    return note_list(notebook), ""
