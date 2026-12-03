"""Best-effort dates from whatever sources send: strings in many formats,
epoch numbers, datetimes. Standard library only; no frames involved.

    coerce_date("29/08/2014")             # 2014-08-29 00:00 UTC
    coerce_date("Fri Aug 29 06:30:00 +0000 2014")
    coerce_date(1409293800)               # epoch seconds (or ms, by size)
    coerce_dates(values)                  # many, each distinct value once

Results are timezone-aware UTC datetimes, or None when a value can't be read
(error=True raises instead). Values without a timezone are taken as UTC.

Slash and dash dates are judged one value at a time, since sources mix
conventions: 29/08/2014 can only be day-first, 08/29/2014 only month-first,
and 03/04/2014 is ambiguous, settled by `ambiguous` ("month", the US reading;
"day"; or "reject" for None). Dotted dates (29.08.2014) are day-first, the
convention that writes them.

There's deliberately no free-form fallback: general parsers fill missing
parts from today's date, so a stray "May" would come back as a plausible
wrong date. An honest None is safer.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Iterable
from datetime import UTC, date, datetime
from typing import Any, Literal

logger = logging.getLogger("sifti.dates")

Ambiguity = Literal["month", "day", "reject"]

# Numeric dates with separators: 29/08/2014, 08-29-14, 29.08.2014.
NUMERIC_DATE = re.compile(r"^(\d{1,2})([/.\-])(\d{1,2})\2(\d{2}|\d{4})$")

# Wikidata-style times: +2014-08-00T00:00:00Z, zeroed parts meaning unknown.
WIKIDATA_TIME = re.compile(r"^\+(\d{4,})-(\d{2})-(\d{2})(T.*)$")

# Formats strptime reads exactly (English month and day names).
FORMATS = (
    "%a %b %d %H:%M:%S %z %Y",  # Twitter: Fri Aug 29 06:30:00 +0000 2014
    "%d %B %Y",  # 29 August 2014
    "%d %b %Y",  # 29 Aug 2014
    "%B %d, %Y",  # August 29, 2014
    "%b %d, %Y",  # Aug 29, 2014
    "%B %d %Y",  # August 29 2014
    "%d %B %Y %H:%M",
    "%B %d, %Y %H:%M",
    "%Y/%m/%d",  # 2014/08/29
    "%Y/%m/%d %H:%M:%S",
    "%Y-%m",  # 2014-08: the month's first day
)


def coerce_date(
    value: Any,
    *,
    ambiguous: Ambiguity = "month",
    error: bool = False,
) -> datetime | None:
    """A UTC datetime from a string, epoch number, date, or datetime; None
    when it can't be read (or a ValueError, with error=True). See the module
    docstring for what's read and how ambiguity is settled."""
    result = _coerce(value, ambiguous)
    if result is None and error and not _blank(value):
        raise ValueError(f"couldn't read a date from {value!r}")
    return result


def coerce_dates(
    values: Iterable[Any],
    *,
    ambiguous: Ambiguity = "month",
) -> list[datetime | None]:
    """coerce_date for many values, each distinct one parsed once; one
    warning (sifti.dates logger) counts the values that couldn't be read,
    with a few examples."""
    cache: dict[Any, datetime | None] = {}
    results, failed = [], []
    for value in values:
        try:
            hash(value)
            key: Any = value
        except TypeError:  # unhashable (a list, say): cached by its text
            key = repr(value)
        if key not in cache:
            cache[key] = _coerce(value, ambiguous)
            if cache[key] is None and not _blank(value):
                failed.append(value)
        results.append(cache[key])
    if failed:
        examples = ", ".join(repr(value) for value in failed[:3])
        logger.warning(
            "couldn't read %d distinct date value(s), e.g. %s",
            len(failed),
            examples,
        )
    return results


def epoch_seconds(values: Any) -> Any:
    """Epoch numbers in seconds, whatever their unit: each value judged by its
    size, as coerce_date does (EPOCH_UNITS: under 1e11 seconds, then
    milliseconds, microseconds, nanoseconds), so the two always agree.

        epoch_seconds(1693530700000)       # 1693530700 (it was milliseconds)
        epoch_seconds(doc_df["published_at"])  # a whole column, vectorized

    For comparing epoch numbers from sources with different units without
    converting to dates. Whole numbers stay whole, rounding down to the
    second; other numbers keep their fraction. Takes a number, or an array
    or Series (returned as the same kind); missing values stay missing.
    """
    if not hasattr(values, "__array__"):  # a single number
        if _blank(values):
            return None
        per_second = _per_second(abs(values))
        return values // per_second if isinstance(values, int) else values / per_second
    import numpy as np  # arrays: vectorized, one pass

    is_series = hasattr(values, "index") and hasattr(values, "dtype")
    if is_series:
        # pandas' own arithmetic: integer columns with missing values (nullable
        # Int64) stay whole numbers, the missing ones staying missing.
        magnitude = values.abs().to_numpy(dtype=float, na_value=np.nan)
        whole = values.dtype.kind in "iu"
    else:
        values = np.asarray(values)
        magnitude = np.abs(values.astype(float))
        whole = np.issubdtype(values.dtype, np.integer)
    per_second = np.select(
        [magnitude < limit for limit, _ in EPOCH_UNITS],
        [units for _, units in EPOCH_UNITS],
        default=NANOSECONDS,
    )
    # Whole numbers round down to the second; others keep their fraction.
    return values // per_second if whole else values / per_second


def utc_timestamps(values: Any) -> Any:
    """A column of times as UTC timestamps, whatever form it's in now:

    * already timestamps: converted to UTC (naive ones taken as UTC);
    * epoch numbers: each value's unit judged by size, as epoch_seconds
      does, keeping fractions of a second;
    * anything else (strings, timestamp objects, mixtures): each value read
      by coerce_date.

    A pandas Series in (or any sequence) gives a datetime64 UTC Series out,
    index kept; missing or unreadable values become NaT. Safe to apply to a
    column that's already been converted:

        doc_df["published_at"] = utc_timestamps(doc_df["published_at"])
    """
    import numpy as np
    import pandas as pd

    utc = "datetime64[ns, UTC]"  # one type out, whatever came in
    series = values if isinstance(values, pd.Series) else pd.Series(list(values))
    if pd.api.types.is_datetime64_any_dtype(series):
        if series.dt.tz is None:
            return series.dt.tz_localize("UTC").astype(utc)
        return series.dt.tz_convert("UTC").astype(utc)
    numeric = pd.api.types.is_numeric_dtype(series)
    if numeric and not pd.api.types.is_bool_dtype(series):
        magnitude = series.astype("float64").abs()
        per_second = np.select(
            [magnitude < limit for limit, _ in EPOCH_UNITS],
            [units for _, units in EPOCH_UNITS],
            default=NANOSECONDS,
        )
        if pd.api.types.is_integer_dtype(series):
            # Whole numbers: exact nanoseconds, in integers (floating point
            # would blur milliseconds at this size).
            nanos = series.astype("Int64") * pd.array(
                NANOSECONDS // per_second,
                dtype="Int64",
            )
            return pd.to_datetime(nanos, unit="ns", utc=True).astype(utc)
        # Fractions: microseconds, where floating point is still exact enough.
        micros = (series.astype("float64") / per_second * 1_000_000).round()
        return pd.to_datetime(micros, unit="us", utc=True).astype(utc)
    moments = [coerce_date(value) for value in series]
    return pd.Series(
        pd.to_datetime(pd.Series(moments, dtype="object"), utc=True).to_numpy(),
        index=series.index,
        name=series.name,
    ).astype(utc)


def utc_now() -> datetime:
    """The current time, timezone-aware, in UTC."""
    return datetime.now(UTC)


def utc_iso(moment: datetime | None = None) -> str:
    """An ISO 8601 UTC string ending in Z: "2014-08-29T06:30:00Z". Defaults
    to now; naive datetimes are taken as UTC."""
    moment = utc_now() if moment is None else _as_utc(moment)
    return moment.isoformat().replace("+00:00", "Z")


# ------------------------------------------------------------- internals


def _coerce(value: Any, ambiguous: Ambiguity) -> datetime | None:
    if _blank(value):
        return None
    if isinstance(value, datetime):  # pandas Timestamps are datetimes too
        return _as_utc(value)
    if isinstance(value, date):
        return datetime(value.year, value.month, value.day, tzinfo=UTC)
    if hasattr(value, "item") and not isinstance(value, str):  # numpy scalars
        return _coerce(value.item(), ambiguous)
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return _from_epoch(value)
    if not isinstance(value, str):
        return None
    return _from_text(value.strip(), ambiguous)


def _from_text(text: str, ambiguous: Ambiguity) -> datetime | None:
    if not text or text.startswith("-"):  # BCE: beyond Python's datetime
        return None
    if text.isdigit():
        if len(text) == 4:  # a bare year
            return datetime(int(text), 1, 1, tzinfo=UTC)
        if len(text) == 8:  # 20140829
            return _iso(text)
        return _from_epoch(int(text))  # epoch seconds, milliseconds, ...
    wikidata = WIKIDATA_TIME.match(text)
    if wikidata:
        year, month, day, rest = wikidata.groups()
        # Zeroed month or day means unknown: the first.
        text = f"{year}-{max(int(month), 1):02d}-{max(int(day), 1):02d}{rest}"
    elif text.startswith("+"):
        text = text[1:]
    numeric = NUMERIC_DATE.match(text)
    if numeric:
        return _from_numeric(numeric, ambiguous)
    parsed = _iso(text)
    if parsed is not None:
        return parsed
    for pattern in FORMATS:
        try:
            return _as_utc(datetime.strptime(text, pattern))
        except ValueError:
            continue
    return None


def _from_numeric(match: re.Match[str], ambiguous: Ambiguity) -> datetime | None:
    """29/08/2014 and friends, judged per value (see the module docstring)."""
    first, separator, second, year_text = match.groups()
    first_number, second_number = int(first), int(second)
    year = int(year_text)
    if len(year_text) == 2:  # strptime's rule: 69-99 is the 1900s, 00-68 the 2000s
        year += 1900 if year >= 69 else 2000
    if separator == "." or first_number > 12:
        day, month = first_number, second_number
    elif second_number > 12:
        month, day = first_number, second_number
    elif ambiguous == "reject" and first_number != second_number:
        return None
    elif ambiguous == "day":
        day, month = first_number, second_number
    else:
        month, day = first_number, second_number
    try:
        return datetime(year, month, day, tzinfo=UTC)
    except ValueError:  # 31/02/2014, a 13th month, ...
        return None


def _iso(text: str) -> datetime | None:
    try:
        return _as_utc(datetime.fromisoformat(text))
    except ValueError:
        return None


# Epoch units judged by size: any date from 1973 to 5138 is under 1e11 in
# seconds, and over it in milliseconds; likewise up the scale. (upper limit,
# units per second); anything larger is nanoseconds.
EPOCH_UNITS = ((1e11, 1), (1e14, 1_000), (1e17, 1_000_000))
NANOSECONDS = 1_000_000_000


def _per_second(magnitude: float) -> int:
    """How many of this epoch number's units make a second, by its size."""
    for limit, per_second in EPOCH_UNITS:
        if magnitude < limit:
            return per_second
    return NANOSECONDS


def _from_epoch(number: float) -> datetime | None:
    """Epoch time, its unit judged by size (EPOCH_UNITS)."""
    per_second = _per_second(abs(number))
    try:
        return datetime.fromtimestamp(number / per_second, tz=UTC)
    except (OverflowError, OSError, ValueError):
        return None


def _as_utc(moment: datetime) -> datetime:
    """Aware and in UTC; naive values are taken as UTC already."""
    if moment.tzinfo is None:
        return moment.replace(tzinfo=UTC)
    return moment.astimezone(UTC)


def _blank(value: Any) -> bool:
    """None, empty or whitespace text, or a missing value (NaN, NaT, NA)."""
    if value is None:
        return True
    if isinstance(value, str):
        return not value.strip()
    try:
        # NaN, NaT, and pandas NA aren't equal to themselves.
        return bool(value != value)
    except Exception:  # pandas NA refuses bool(); it's missing too
        return True
