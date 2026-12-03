"""Friendly errors for optional dependencies.

The core install is pandas + plotly. Dash and Mantine live behind extras, so the
modules that need them import through `require()` and tell the user exactly which
extra to install instead of surfacing a bare ModuleNotFoundError.
"""

from __future__ import annotations

import importlib
from types import ModuleType


def require(module_name: str, *, extra: str) -> ModuleType:
    try:
        return importlib.import_module(module_name)
    except ImportError as error:
        raise ImportError(
            f"This feature needs '{module_name}'. "
            f"Install it with: pip install 'sifti[{extra}]'",
        ) from error
