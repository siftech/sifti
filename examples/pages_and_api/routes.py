"""The app's API, under /api: FastAPI's own routes, taking the app's
resources and the request's user from sifti, through two aliases defined
once. app.py gives the router to mount_dash(routers=[...]), which includes
it before the pages take every other path.

    curl localhost:8000/api/notes
    curl -X POST localhost:8000/api/notes -H 'content-type: application/json' \\
         -d '{"text": "from curl"}'
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from sifti.server import error_responses, resources_of
from sifti.users import User, user_of

from resources import Resources

# The app's resources, and who's asking (None: nobody signed in).
App = Annotated[Resources, Depends(resources_of(Resources))]
CurrentUser = Annotated[User | None, Depends(user_of())]

router = APIRouter(prefix="/api", tags=["notes"])


class NewNote(BaseModel):
    text: str


@router.get("/notes")
def notes(app: App) -> list[dict[str, Any]]:
    """Every note, oldest first."""
    return [
        {"text": note.text, "author": note.author, "written": note.written}
        for note in app.notebook.notes()
    ]


@router.post("/notes", responses=error_responses(401))
def add_note(new: NewNote, app: App, user: CurrentUser) -> dict[str, Any]:
    """A note, attributed to whoever's signed in (an error with nobody)."""
    if user is None:
        raise HTTPException(status_code=401, detail="sign in to write notes")
    note = app.notebook.add(new.text, user.id)
    return {"text": note.text, "author": note.author, "written": note.written}


@router.get("/me")
def me(user: CurrentUser) -> dict[str, Any] | None:
    """Who's asking, as the app knows them (null: nobody)."""
    return None if user is None else {"id": user.id, "name": user.name}
