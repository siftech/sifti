"""sifti stays domain-free: it never imports psymon (or any domain library).

The same rule is in the workspace's .importlinter for import-linter; this test
enforces it wherever sifti's tests run, with no extra tools.
"""

import ast
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[1] / "src" / "sifti"
DOMAINS = ("psymon", "remmi", "arakni")  # domains, and remmi: sifti stands apart


def imported_modules(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            yield from (alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            yield node.module


def test_sifti_never_imports_a_domain_library():
    crossings = sorted(
        f"{path.relative_to(SOURCE)}: {module}"
        for path in SOURCE.rglob("*.py")
        for module in imported_modules(path)
        if module.split(".")[0] in DOMAINS
    )
    assert not crossings, f"sifti must stay domain-free: {crossings}"
