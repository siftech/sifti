"""What frame cells hold: single values, or lists of them.

pandas's dtype can't tell: text is stored as `object` in pandas 2 (its own
string type in pandas 3), and so are lists. These look at the cells.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

# Cell types counted as lists of values.
LIST_TYPES = (list, tuple, np.ndarray)


def holds_lists(values: pd.Series, column: str = "column") -> bool:
    """Whether a column holds lists (lists, tuples, or arrays) rather than
    single values; missing cells are ignored. A column mixing both raises,
    rather than guessing which was meant. A column whose type can't hold
    lists (text in pandas' string type, numbers, booleans, dates) answers at
    once, without looking at its cells."""
    if _single_valued(values.dtype):
        return False
    present = [value for value in values if not missing_cell(value)]
    listlike = [isinstance(value, LIST_TYPES) for value in present]
    if any(listlike) and not all(listlike):
        raise ValueError(f"'{column}' mixes lists with single values")
    return bool(listlike) and all(listlike)


def _single_valued(dtype: Any) -> bool:
    """Whether a column of this type holds single values only (object
    columns, and Arrow's own types, may hold lists)."""
    types = pd.api.types
    return (
        isinstance(dtype, pd.StringDtype)
        or types.is_bool_dtype(dtype)
        or types.is_numeric_dtype(dtype)
        or types.is_datetime64_any_dtype(dtype)
    ) and not isinstance(dtype, pd.ArrowDtype)


def missing_cell(value: Any) -> bool:
    """A missing cell: None, or a missing scalar (NaN, NA). Lists aren't,
    even empty ones."""
    if value is None:
        return True
    if isinstance(value, LIST_TYPES):
        return False
    try:
        return bool(pd.isna(value))
    except (TypeError, ValueError):
        return False
