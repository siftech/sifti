"""Every test module has a name of its own: the test folders aren't
packages, so pytest imports each module by its file name alone, and two
files with one name (tests/x.py and tests/browser/x.py) stop collection
with "import file mismatch"."""

from collections import Counter
from pathlib import Path

TESTS = Path(__file__).resolve().parent


def test_no_two_test_modules_share_a_name():
    names = Counter(path.name for path in TESTS.rglob("test_*.py"))
    assert [name for name, count in names.items() if count > 1] == []
