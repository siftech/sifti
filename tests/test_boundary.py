"""sifti stands on its own: it imports only the standard library, itself, and
the libraries its pyproject.toml declares (base and extras).

An allowlist rather than a list of forbidden libraries: whatever library
someone might reach for, if sifti doesn't declare it, sifti can't import it.
So the libraries built on sifti stay out of it without being named here.
Imports through `require()` and `importlib.import_module()` count too, read
from their string arguments.
"""

import ast
import re
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "src" / "sifti"

# Distributions whose import name isn't their name with "-" as "_".
IMPORT_NAMES = {
    "scikit-learn": "sklearn",
    "umap-learn": "umap",
    "pillow": "PIL",
}
# Libraries sifti imports that come with a declared one, each with the
# dependency that guarantees it.
INCLUDED_WITH = {
    "flask": "dash",  # Dash's server
    "starlette": "fastapi",  # FastAPI's requests (sifti[server])
    "dill": "multiprocess",  # what background jobs pickle with (sifti[server])
    "pydantic": "pydantic-settings",
}
# Calls importing a library named by a string.
STRING_IMPORTS = {"require", "import_module"}


def declared_imports():
    """The import names of every dependency in pyproject.toml."""
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
    requirements = list(project["dependencies"])
    for extra in project.get("optional-dependencies", {}).values():
        requirements += extra
    names = set()
    for requirement in requirements:
        distribution = re.match(r"[A-Za-z0-9_.-]+", requirement).group(0).lower()
        names.add(IMPORT_NAMES.get(distribution, distribution.replace("-", "_")))
    return names


def imported_modules(path):
    """Every module a file imports: by import statement, or by a string given
    to require() or import_module()."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            yield from (alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            yield node.module
        elif (
            isinstance(node, ast.Call)
            and getattr(node.func, "id", getattr(node.func, "attr", None))
            in STRING_IMPORTS
            and node.args
            and isinstance(node.args[0], ast.Constant)
            and isinstance(node.args[0].value, str)
        ):
            yield node.args[0].value


def test_sifti_imports_only_what_it_declares():
    declared = declared_imports()
    allowed = (
        declared
        | {"sifti"}
        | {
            library
            for library, dependency in INCLUDED_WITH.items()
            if dependency.replace("-", "_") in declared
        }
    )
    undeclared = sorted(
        f"{path.relative_to(SOURCE)}: {module}"
        for path in SOURCE.rglob("*.py")
        for module in imported_modules(path)
        if module.split(".")[0] not in allowed
        and module.split(".")[0] not in sys.stdlib_module_names
    )
    assert not undeclared, f"sifti imports what it doesn't declare: {undeclared}"


def test_an_undeclared_library_is_caught(tmp_path):
    # The check itself works: a file importing a library sifti doesn't
    # declare (by statement or by name) is found.
    sample = tmp_path / "sample.py"
    sample.write_text(
        "import json\n"
        "import some_domain_library\n"
        "require('another_library', extra='all')\n",
    )
    modules = set(imported_modules(sample))
    assert {"json", "some_domain_library", "another_library"} <= modules
    assert "some_domain_library" not in declared_imports()
