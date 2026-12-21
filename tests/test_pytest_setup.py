"""How sifti's tests are set up: each test module has a name of its own,
and Dash's pytest plugin stays out."""

import re
import tomllib
from collections import Counter
from pathlib import Path

TESTS = Path(__file__).resolve().parent
PYPROJECT = TESTS.parent / "pyproject.toml"


def test_no_two_test_modules_share_a_name():
    """The test folders aren't packages, so pytest imports each module by
    its file name alone: two files with one name (tests/x.py and
    tests/browser/x.py) stop collection with "import file mismatch"."""
    names = Counter(path.name for path in TESTS.rglob("test_*.py"))
    assert [name for name, count in names.items() if count > 1] == []


def test_dashs_pytest_plugin_stays_out_and_nothing_needs_it():
    """Dash's plugin (dash.testing) registers wherever Dash is installed;
    sifti turns it off (`-p no:dash`), which is safe only while no test
    uses its fixtures: sifti's browser tests use their own, on Playwright."""
    settings = tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))
    options = settings["tool"]["pytest"]["ini_options"]["addopts"].split()
    assert ["-p", "no:dash"] == options[options.index("-p") :][:2]
    dash_fixtures = re.compile(
        r"\b(dash_duo|dash_br|dash_thread_server|dash_process_server|dashr)\b",
    )
    users = [
        path.name
        for path in TESTS.rglob("*.py")
        if path != Path(__file__).resolve()
        and dash_fixtures.search(path.read_text(encoding="utf-8"))
    ]
    assert users == []
