"""What the app builds once per process and shares with its pages,
callbacks, and API routes: here, a notebook (an app's would be its data's
manager, clients for the services it calls, a model, ...)."""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from datetime import UTC, datetime


@dataclass(frozen=True)
class Note:
    text: str
    author: str  # a user's id: what work is attributed to
    written: datetime


class Notebook:
    """Notes, kept in memory (an app's would be in a database), safe to add
    to from several requests at once."""

    def __init__(self) -> None:
        self._notes: list[Note] = []
        self._lock = threading.Lock()

    def add(self, text: str, author: str) -> Note:
        note = Note(text=text, author=author, written=datetime.now(UTC))
        with self._lock:
            self._notes.append(note)
        return note

    def notes(self) -> list[Note]:
        with self._lock:
            return list(self._notes)


@dataclass
class Resources:
    """The app's resources (sifti's mount_dash(resources=...)): pages ask
    for them with app_resources(Resources), routes with
    Depends(resources_of(Resources)), callbacks are handed them."""

    notebook: Notebook = field(default_factory=Notebook)
    title: str = "Pages and an API"
