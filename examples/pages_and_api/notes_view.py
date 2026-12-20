"""What Home draws, and its callback: kept out of pages/, so a test can
draw it with Resources() of its own, and the callback is given the
resources it needs rather than looking them up as it runs."""

from __future__ import annotations

from typing import Any

import dash_mantine_components as dmc
from dash import Input, Output, State, callback

from sifti.dash import Panel
from sifti.notifications import notify, success, warning
from sifti.users import current_user

from resources import Notebook, Resources

NOTES, TEXT, ADD = "notes", "note-text", "add-note"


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


def register(resources: Resources) -> None:
    """Home's callback, for these resources."""
    notebook = resources.notebook

    @callback(
        Output(NOTES, "children"),
        Output(TEXT, "value"),
        Input(ADD, "n_clicks"),
        State(TEXT, "value"),
        prevent_initial_call=True,
    )
    def add(clicks: Any, text: Any) -> Any:
        user = current_user()
        if user is None:
            notify(warning("Name a user (PAGES_AND_API_USER_NAME) to write notes."))
            return note_list(notebook), text
        if text:
            notebook.add(text, user.id)
            notify(success("Noted."))
        return note_list(notebook), ""
