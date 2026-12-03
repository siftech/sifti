"""sifti.dates: best-effort dates from single values."""

import logging
from datetime import UTC, date, datetime, timedelta

import pytest

from sifti.dates import coerce_date, coerce_dates, utc_iso, utc_now

UTC = UTC

DAY = datetime(2014, 8, 29, tzinfo=UTC)

MOMENT = datetime(2014, 8, 29, 6, 30, tzinfo=UTC)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("2014-08-29", DAY),
        ("2014-08-29T06:30:00Z", MOMENT),
        ("2014-08-29T06:30:00.000000000Z", MOMENT),  # nanoseconds
        ("2014-08-29T08:30:00+02:00", MOMENT),  # converted to UTC
        ("2014-08-29 06:30", MOMENT),  # no timezone: taken as UTC
        ("20140829", DAY),
        ("+2014-08-29T06:30:00Z", MOMENT),
        # Zeroed month and day mean unknown: the first.
        ("+2014-00-00T00:00:00Z", datetime(2014, 1, 1, tzinfo=UTC)),
        ("Fri Aug 29 06:30:00 +0000 2014", MOMENT),  # Twitter
        ("29 August 2014", DAY),
        ("August 29, 2014", DAY),
        ("29 Aug 2014", DAY),
        ("2014/08/29", DAY),
        ("2014-08", datetime(2014, 8, 1, tzinfo=UTC)),
        ("2014", datetime(2014, 1, 1, tzinfo=UTC)),
        ("29.08.2014", DAY),  # dots: day-first
        (1409293800, MOMENT),  # epoch seconds
        (1409293800000, MOMENT),  # milliseconds
        ("1409293800", MOMENT),
        (date(2014, 8, 29), DAY),
        (datetime(2014, 8, 29, 6, 30), MOMENT),  # naive: taken as UTC
    ],
)
def test_many_forms_read_as_utc(value, expected):
    assert coerce_date(value) == expected


def test_slash_dates_are_judged_one_value_at_a_time():
    assert coerce_date("29/08/2014") == DAY  # 29 can't be a month: day-first
    assert coerce_date("08/29/2014") == DAY  # 29 can't be a month: month-first
    assert coerce_date("03/04/2014") == datetime(2014, 3, 4, tzinfo=UTC)  # US
    day_first = coerce_date("03/04/2014", ambiguous="day")
    assert day_first == datetime(2014, 4, 3, tzinfo=UTC)
    assert coerce_date("03/04/2014", ambiguous="reject") is None
    assert coerce_date("05/05/2014", ambiguous="reject") is not None  # same either way
    assert coerce_date("12/03/14") == datetime(2014, 12, 3, tzinfo=UTC)  # 2-digit year


def test_what_cant_be_read_is_none_or_an_error():
    unreadable = ("Monday", "May", "31/02/2014", "0000-01-01", "-0044-03-15T00:00:00Z")
    for value in unreadable:
        assert coerce_date(value) is None, value
    for blank in (None, "", "   ", float("nan")):
        assert coerce_date(blank) is None
    with pytest.raises(ValueError, match="couldn't read a date from 'Monday'"):
        coerce_date("Monday", error=True)
    assert coerce_date(None, error=True) is None  # missing isn't an error


def test_many_values_parse_each_distinct_one_once_and_report_failures():
    class Recorder(logging.Handler):
        def __init__(self):
            super().__init__()
            self.messages = []

        def emit(self, record):
            self.messages.append(record.getMessage())

    recorder = Recorder()
    logger = logging.getLogger("sifti.dates")  # moved to sifti
    logger.addHandler(recorder)
    try:
        results = coerce_dates(["2014-08-29", "nonsense", "2014-08-29", None])
    finally:
        logger.removeHandler(recorder)
    assert results == [DAY, None, DAY, None]
    assert recorder.messages == [
        "couldn't read 1 distinct date value(s), e.g. 'nonsense'",
    ]


def test_utc_helpers():
    now = utc_now()
    assert now.tzinfo == UTC and abs(datetime.now(UTC) - now) < timedelta(seconds=5)
    assert utc_iso(MOMENT) == "2014-08-29T06:30:00Z"
    assert utc_iso(datetime(2014, 8, 29, 6, 30)) == "2014-08-29T06:30:00Z"  # naive
    assert utc_iso().endswith("Z")


def test_values_from_pandas_and_numpy_read_too():
    np = pytest.importorskip("numpy")
    pd = pytest.importorskip("pandas")

    assert coerce_date(pd.Timestamp("2014-08-29 06:30", tz="UTC")) == MOMENT
    assert coerce_date(pd.Timestamp("2014-08-29 08:30", tz="Europe/Berlin")) == MOMENT
    assert coerce_date(np.datetime64("2014-08-29T06:30:00")) == MOMENT
    assert coerce_date(np.int64(1409293800)) == MOMENT
    assert coerce_date(pd.NaT) is None and coerce_date(pd.NA) is None
    assert coerce_date(np.nan) is None


def test_epoch_numbers_reconcile_to_seconds_whatever_their_unit():
    from sifti.dates import epoch_seconds

    assert epoch_seconds(1697987240) == 1697987240  # already seconds
    assert epoch_seconds(1693530700000) == 1693530700  # milliseconds
    assert epoch_seconds(1693530700000000) == 1693530700  # microseconds
    assert epoch_seconds(1693530700123.0) == pytest.approx(1693530700.123)
    assert epoch_seconds(None) is None
    # It always agrees with coerce_date's reading of the same number.
    assert coerce_date(1693530700000).timestamp() == epoch_seconds(1693530700000)


def test_epoch_columns_convert_in_one_pass_keeping_their_shape():
    pd = pytest.importorskip("pandas")

    mixed = pd.Series(
        [1693530700000, 1697987240, None],
        dtype="Int64",
        index=["a", "b", "c"],
        name="published_at",
    )
    seconds = epoch_seconds_of(mixed)
    assert seconds.tolist()[:2] == [1693530700, 1697987240]
    assert pd.isna(seconds["c"]) and str(seconds.dtype) == "Int64"  # still whole
    assert list(seconds.index) == ["a", "b", "c"] and seconds.name == "published_at"


def epoch_seconds_of(values):
    from sifti.dates import epoch_seconds

    return epoch_seconds(values)


def test_time_columns_become_utc_timestamps_whatever_their_form():
    pd = pytest.importorskip("pandas")
    from sifti.dates import utc_timestamps

    utc = "datetime64[ns, UTC]"
    moment = pd.Timestamp("2014-08-29 06:30", tz="UTC")
    forms = {
        "timestamp objects": pd.Series([moment, None], dtype="object"),
        "naive column": pd.Series(pd.to_datetime(["2014-08-29 06:30", None])),
        "other timezone": pd.Series(
            pd.to_datetime(["2014-08-29 08:30", None]).tz_localize("Europe/Berlin"),
        ),
        "epoch seconds": pd.Series([1409293800, None], dtype="Int64"),
        "strings": pd.Series(["2014-08-29T06:30:00Z", None]),
    }
    for name, values in forms.items():
        result = utc_timestamps(values)
        assert str(result.dtype) == utc, name
        assert result.iloc[0] == moment and pd.isna(result.iloc[1]), name
        pd.testing.assert_series_equal(utc_timestamps(result), result)  # twice: same
    exact = utc_timestamps(pd.Series([1409293800123]))  # milliseconds, exactly
    assert exact.iloc[0] == moment + pd.Timedelta(milliseconds=123)
    indexed = pd.Series(["2014-08-29T06:30:00Z"], index=["d7"], name="published_at")
    kept = utc_timestamps(indexed)
    assert list(kept.index) == ["d7"] and kept.name == "published_at"
