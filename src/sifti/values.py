"""Formatting values for compact property listings (see sifti.dash.PropVals).

Plain Python, no Dash: what a value looks like as text, and how a value splits
into the items to show inline versus behind a "+n more" dropdown.
"""

from __future__ import annotations

import datetime
from collections.abc import Mapping
from typing import Any

import numpy as np
import pandas as pd

from .i18n import current_locale, format_date, format_number, plotly_separators, tr

MISSING = "—"


def format_value(value: Any) -> str:
    """A value as compact, readable text.

    Integers get thousands separators (12,345); other numbers three
    significant digits (0.123, 4.57), or a rounded whole number from 1,000 up
    (12,346); dates and times drop a midnight time; missing values (None,
    NaN, NaT) become "—"; booleans become "yes" / "no".
    """
    if value is None or (_is_scalar(value) and pd.isna(value)):
        return MISSING
    # Words, numbers, and dates in the user's language (sifti.i18n);
    # English output is unchanged.
    if isinstance(value, (bool, np.bool_)):
        return tr("yes") if value else tr("no")
    if isinstance(value, (int, np.integer)):
        return format_number(int(value))
    if isinstance(value, (float, np.floating)):
        number = float(value)
        if number.is_integer() and abs(number) < 1e15:
            return format_number(int(number))
        if abs(number) >= 1000:
            return format_number(round(number))
        decimal_mark = plotly_separators()[0]  # the locale's decimal mark
        return f"{number:.3g}".replace(".", decimal_mark)
    if isinstance(value, (pd.Timestamp, datetime.datetime)):
        timestamp = pd.Timestamp(value)
        midnight = (timestamp.hour, timestamp.minute, timestamp.second) == (0, 0, 0)
        in_utc = timestamp.tzinfo is not None and str(timestamp.tz) == "UTC"
        zone = " UTC" if in_utc else ""
        if current_locale() == "en" or current_locale().startswith("en-"):
            if midnight:
                return timestamp.strftime("%Y-%m-%d")
            return timestamp.strftime("%Y-%m-%d %H:%M") + zone
        if midnight:
            return format_date(timestamp)
        return format_date(timestamp, time=True) + zone
    if isinstance(value, datetime.date):
        english = current_locale() == "en" or current_locale().startswith("en-")
        return value.isoformat() if english else format_date(value)
    return str(value)


def value_items(value: Any) -> tuple[list[Any], bool]:
    """The items a property's value shows, and whether they must all collapse
    into one dropdown (the legacy {"hover": [...]} marker asks for that).

    Lists, tuples, sets, arrays, and Series become their items; anything else
    (a scalar, or a Dash component) is a single item.
    """
    if isinstance(value, Mapping) and list(value) == ["hover"]:
        items, _ = value_items(value["hover"])
        return items, True
    if isinstance(value, (list, tuple, set, frozenset)):
        return list(value), False
    if isinstance(value, (np.ndarray, pd.Series, pd.Index)):
        return list(value), False
    return [value], False


def split_inline(
    items: list[Any],
    max_inline: int,
    *,
    collapse_all: bool = False,
) -> tuple[list[Any], list[Any]]:
    """(shown inline, behind the dropdown). A dropdown holding just one item
    would be silly, so a list one longer than max_inline shows in full."""
    if collapse_all:
        return [], items
    if len(items) <= max_inline + 1:
        return items, []
    return items[:max_inline], items[max_inline:]


def _is_scalar(value: Any) -> bool:
    return np.ndim(value) == 0 and not isinstance(value, Mapping)
