"""The getting-started guide's example apps (examples/): each one built and
served as its guide says, so the guide can't quietly rot.

Each whole app runs in a Python of its own (a subprocess, in its folder):
Dash's page registry and the apps' module names (app, pages' home) are
process-wide, so five apps can't share one. Where the packages an app needs
aren't installed, its test skips, saying which.
"""

import importlib.util
import os
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
EXAMPLES = ROOT / "examples"
SERVED = ("fastapi", "pydantic_settings", "httpx", "a2wsgi")  # sifti[server]


def needs(*modules):
    """Skip unless each module is installed (a real Dash among them)."""
    for module in modules:
        pytest.importorskip(module)
    pytest.importorskip("dash.dash")  # a real Dash (its app class's module)


def run_example(folder, *parts, **environment):
    """Run a script, its `parts` joined (each dedented on its own: pieces
    indented differently can't be dedented together), in a fresh Python, in
    examples/<folder>, as its guide runs it from there; fails with its
    output when the script does."""
    script = "\n".join(textwrap.dedent(part) for part in parts)
    paths = [
        str(EXAMPLES / folder),
        str(ROOT / "src"),
        os.environ.get("PYTHONPATH", ""),
    ]
    finished = subprocess.run(
        [sys.executable, "-c", script],
        cwd=EXAMPLES / folder,
        env={
            **os.environ,
            "PYTHONPATH": os.pathsep.join(filter(None, paths)),
            **environment,
        },
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert finished.returncode == 0, finished.stdout + finished.stderr
    return finished.stdout


# Shared by the scripts: no errors from check_app (advice is the app's call).
CHECKED = """
from sifti.check import check_app
errors = [str(problem) for problem in check_app(CHECKED_APP) if problem.level == "error"]
assert errors == [], errors
"""


def test_the_single_page_serves_its_page():
    needs(*SERVED)
    run_example(
        "single_page",
        """
        from fastapi.testclient import TestClient
        import app
        server = app.create_app()
        CHECKED_APP = server
        """,
        CHECKED,
        """
        page = TestClient(server).get("/")
        assert page.status_code == 200 and "A single page" in page.text
        """,
    )


def test_the_pages_app_links_its_pages_and_a_feature_only_when_on():
    needs(*SERVED)
    script = (
        """
        import dash
        import app
        server = app.create_app()
        CHECKED_APP = server
        """,
        CHECKED,
        """
        from sifti.shell import page_links
        print(",".join(link["label"] for link in page_links()))
        """,
    )
    assert run_example("pages", *script).strip() == "Home,Reports"
    on = run_example("pages", *script, PAGES_FEATURES="alerts")
    assert on.strip() == "Home,Reports,Alerts"


def test_the_pages_and_api_app_shares_its_notebook_and_user():
    needs(*SERVED)
    run_example(
        "pages_and_api",
        """
        from fastapi.testclient import TestClient
        import app
        server = app.create_app()
        CHECKED_APP = server
        """,
        CHECKED,
        """
        client = TestClient(server)
        assert client.get("/api/me").json() == {"id": "rosa-siftie", "name": "Rosa Siftie"}
        written = client.post("/api/notes", json={"text": "from a test"}).json()
        assert written["author"] == "rosa-siftie"
        assert [note["text"] for note in client.get("/api/notes").json()] == ["from a test"]
        # The page reads the same notebook, through app_resources.
        from resources import Resources
        from sifti.server import app_resources
        assert app_resources(Resources).notebook.notes()[0].text == "from a test"
        assert client.get("/").status_code == 200
        """,
        PAGES_AND_API_USER_NAME="Rosa Siftie",
    )


def test_the_existing_dash_app_is_set_up_for_sifti():
    needs("flask")
    run_example(
        "existing_dash",
        """
        from sifti.check import check_app
        import app
        problems = [str(problem) for problem in check_app(app.app)]
        assert problems == [], problems  # errors and advice alike: all done
        assert app.server.test_client().get("/").status_code == 200
        """,
    )


def test_the_existing_fastapi_service_keeps_its_routes_beside_its_head():
    needs(*SERVED)
    run_example(
        "existing_fastapi",
        """
        from fastapi.testclient import TestClient
        import head
        CHECKED_APP = head.server
        """,
        CHECKED,
        """
        client = TestClient(head.server)
        assert client.get("/items/nuts").json()["count"] == 300  # as before
        assert client.get("/items/screws").status_code == 404
        page = client.get("/ui/")
        assert page.status_code == 200 and "Inventory" in page.text
        """,
        SIFTI_SECRET_KEY="test",
    )


# ------------------------------------------- pieces, without a whole server


def example_module(folder, name):
    """A module of an example, imported from its folder."""
    sys.path.insert(0, str(EXAMPLES / folder))
    try:
        spec = importlib.util.spec_from_file_location(
            f"example_{folder}_{name}",
            EXAMPLES / folder / f"{name}.py",
        )
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module  # as an import would (dataclasses need it)
        spec.loader.exec_module(module)
        return module
    finally:
        sys.path.remove(str(EXAMPLES / folder))


def test_the_notebook_keeps_notes_in_order_and_by_whom():
    resources = example_module("pages_and_api", "resources")
    notebook = resources.Notebook()
    notebook.add("first", "rosa")
    notebook.add("second", "sam")
    assert [(note.text, note.author) for note in notebook.notes()] == [
        ("first", "rosa"),
        ("second", "sam"),
    ]
    assert resources.Resources().notebook.notes() == []  # each its own


def test_every_example_is_listed_in_the_guide():
    guide = (ROOT / "docs" / "GETTING-STARTED.md").read_text(encoding="utf-8")
    folders = [path.name for path in EXAMPLES.iterdir() if path.is_dir()]
    for folder in sorted(name for name in folders if not name.startswith((".", "_"))):
        assert f"examples/{folder}" in guide, folder


def test_the_notes_callback_is_in_the_apps_set_not_dashs_global_list():
    pytest.importorskip("dash_mantine_components")
    notes_view = example_module("pages_and_api", "notes_view")
    (entry,) = notes_view.callbacks.registered()
    assert entry.function is notes_view.add  # registered unchanged
    assert entry.first_output.component_id == notes_view.NOTES
