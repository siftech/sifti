"""Data handling behind the timelines (plain pandas; no drawing)."""

import pandas as pd
import pytest

pytest.importorskip("plotly")  # sifti's charts need plotly

from sifti.template import plotly_template
from sifti.theme import STANDARD_DATA, Theme
from sifti.timeline import (
    dated_rows,
    fold_into_others,
    ranked_categories,
    shared_time_range,
)

DOCUMENTS = pd.DataFrame(
    {
        "published_date": pd.to_datetime(
            ["2026-01-01", "2026-01-02", None, "2026-01-02", "2026-01-05"],
            utc=True,
        ),
        "outlet": ["bbc", "rt", "rt", "rt", "tass"],
    },
)


def test_undated_rows_are_counted_not_hidden():
    dated, undated_count = dated_rows(DOCUMENTS, "published_date")
    assert len(dated) == 4 and undated_count == 1


def test_shared_range_covers_every_frame_with_padding():
    later = DOCUMENTS.assign(
        published_date=DOCUMENTS["published_date"] + pd.Timedelta(days=30),
    )
    start, end = shared_time_range([DOCUMENTS, later], pad="12h")
    assert start == pd.Timestamp("2025-12-31 12:00", tz="UTC")
    assert end == pd.Timestamp("2026-02-04 12:00", tz="UTC")
    assert shared_time_range([DOCUMENTS.iloc[2:3]]) is None  # only undated rows


def test_categories_rank_by_frequency_and_fold_with_a_count():
    assert ranked_categories(DOCUMENTS, "outlet") == ["rt", "bbc", "tass"]
    folded, label = fold_into_others(DOCUMENTS, "outlet", keep={"rt"})
    assert label == "Others (2)"
    assert folded["outlet"].tolist().count("Others (2)") == 2
    every_outlet = {"rt", "bbc", "tass"}
    unchanged, no_label = fold_into_others(DOCUMENTS, "outlet", keep=every_outlet)
    assert no_label is None


def test_unknown_bin_names_are_rejected():
    from sifti.timeline import time_bin_edges

    times = pd.Series(pd.to_datetime(["2026-01-01", "2026-01-09"], utc=True))
    with pytest.raises(ValueError, match="bin must be one of"):
        time_bin_edges(times, "fortnight")


def test_polarity_colors_and_sequential_scale_come_from_the_theme():
    theme = Theme()
    assert theme.polarity_colors("Disagree", "Neutral", "Agree") == {
        "Disagree": STANDARD_DATA.negative,
        "Neutral": theme.neutral_fill,
        "Agree": STANDARD_DATA.positive,
    }
    scales = plotly_template(theme)["layout"]["colorscale"]
    assert scales["sequential"] == "Plasma"


def test_a_selected_zone_reads_as_utc_times_and_a_value_range():
    from sifti.timeline import selection_bounds

    rectangle = {
        "points": [],  # a density has no selectable points; the range is what counts
        "range": {"x": ["2026-01-05", "2026-01-01 12:00"], "y": [-0.2, -1.0]},
    }
    bounds = selection_bounds(rectangle)
    assert bounds["start"] == pd.Timestamp("2026-01-01 12:00", tz="UTC")  # sorted
    assert bounds["end"] == pd.Timestamp("2026-01-05", tz="UTC")
    assert (bounds["low"], bounds["high"]) == (-1.0, -0.2)
    span = selection_bounds({"range": {"x": ["2026-01-01", "2026-01-02"]}})
    assert span["low"] is None  # a time span only
    assert selection_bounds(None) is None
    assert selection_bounds({"points": []}) is None  # a click, not a drag


def test_rows_in_a_selected_zone():
    from sifti.timeline import rows_in_selection

    regard = pd.DataFrame(
        {
            "term": ["russia", "ukraine", "nato", "eu"],
            "published_date": pd.to_datetime(
                ["2026-01-01", "2026-01-03", "2026-01-03", "2026-02-01"],
                utc=True,
            ),
            "opposed_advocated": [-0.6, -0.5, 0.4, -0.7],
        },
    )
    zone = {"range": {"x": ["2026-01-01", "2026-01-10"], "y": [-1, -0.2]}}
    inside = rows_in_selection(regard, zone, value="opposed_advocated")
    assert inside["term"].tolist() == ["russia", "ukraine"]  # nato too high, eu late
    span_only = rows_in_selection(regard, zone)  # no value: time span alone
    assert span_only["term"].tolist() == ["russia", "ukraine", "nato"]
    assert rows_in_selection(regard, None).empty


def test_bins_start_on_natural_boundaries_and_cover_every_time():
    from sifti.timeline import bin_index, time_bin_edges

    times = pd.Series(
        pd.to_datetime(
            ["2026-01-01 05:00", "2026-01-07", "2026-03-31 23:00"],
            utc=True,
            format="ISO8601",
        ),
    )
    days = time_bin_edges(times, "day")
    weeks = time_bin_edges(times, "week")
    months = time_bin_edges(times, "month")
    assert days[0] == pd.Timestamp("2026-01-01", tz="UTC")  # midnight
    assert weeks[0].day_name() == "Monday"
    assert months[0] == pd.Timestamp("2026-01-01", tz="UTC")  # the 1st
    for edges in (days, weeks, months):
        assert (bin_index(times, edges) >= 0).all()  # nothing falls off the end
    assert len(time_bin_edges(times, "auto")) - 1 == len(days) - 1  # 90-day span


def test_auto_bins_widen_with_the_span():
    from sifti.timeline import time_bin_edges

    def span(days):
        return pd.Series(
            pd.to_datetime(["2020-01-01", "2020-01-01"], utc=True)
            + pd.to_timedelta([0, days], unit="D"),
        )

    def width(days):
        edges = time_bin_edges(span(days), "auto")
        return edges[1] - edges[0]

    assert width(60) == pd.Timedelta(days=1)
    assert width(700) == pd.Timedelta(days=7)
    assert width(2000) >= pd.Timedelta(days=28)  # months


def test_times_outside_the_range_and_missing_times_are_not_binned():
    from sifti.timeline import bin_index, time_bin_edges

    edges = time_bin_edges(
        pd.Series(pd.to_datetime(["2026-01-01"], utc=True)),
        "day",
        ["2026-01-01", "2026-01-03"],
    )
    times = pd.Series(
        pd.to_datetime(["2025-12-31", "2026-01-02", None], utc=True),
    )
    assert bin_index(times, edges).tolist() == [-1, 1, -1]


def test_density_grid_counts_every_row_once_including_the_top_edge():
    import numpy as np

    from sifti.timeline import density_grid, time_bin_edges

    times = pd.Series(pd.to_datetime(["2026-01-01"] * 4, utc=True))
    values = pd.Series([-1.0, 0.0, 1.0, 1.0])  # +1 sits exactly on the top edge
    edges = time_bin_edges(times, "day")
    grid = density_grid(
        times,
        values,
        time_edges=edges,
        value_edges=np.linspace(-1, 1, 5),
    )
    assert grid.sum() == 4
    assert grid[-1, 0] == 2  # both +1 scores in the top bin


def test_binned_counts_per_category_leave_out_empty_bins():
    from sifti.timeline import binned_counts, time_bin_edges

    counted = binned_counts(
        DOCUMENTS.dropna(subset=["published_date"]),
        "published_date",
        edges=time_bin_edges(DOCUMENTS["published_date"], "day"),
        color="outlet",
    )
    assert counted["n"].sum() == 4  # the four dated documents
    assert (counted["n"] > 0).all()  # no zero-height bars sent
    assert set(counted["width_ms"]) == {86_400_000}


def test_zones_read_from_relayout_data_and_from_the_figure_too():
    from sifti.timeline import rows_in_selection, selection_bounds

    box = {
        "type": "rect",
        "xref": "x",
        "yref": "y",
        "x0": "2026-01-01 05:21:37.8",
        "x1": "2026-01-10",
        "y0": -0.2,
        "y1": -1.0,
    }
    from_relayout = selection_bounds({"selections": [box]})
    assert from_relayout["start"] == pd.Timestamp("2026-01-01 05:21:37.8", tz="UTC")
    assert (from_relayout["low"], from_relayout["high"]) == (-1.0, -0.2)
    from_figure = selection_bounds({"data": [], "layout": {"selections": [box]}})
    assert from_figure == from_relayout
    # Cleared, a zoom, or a partial resize: no complete zone to read.
    assert selection_bounds({"selections": []}) is None
    assert selection_bounds({"xaxis.range[0]": "2026-01-01"}) is None
    assert selection_bounds({"selections[0].x1": "2026-01-12"}) is None
    regard = pd.DataFrame(
        {
            "published_date": pd.to_datetime(["2026-01-03", "2026-01-03"], utc=True),
            "opposed_advocated": [-0.6, 0.4],
        },
    )
    zone = rows_in_selection(regard, {"selections": [box]}, value="opposed_advocated")
    assert zone["opposed_advocated"].tolist() == [-0.6]


def test_auto_range_fits_most_values_and_snaps_to_quarter_steps():
    import numpy as np

    from sifti.timeline import symmetric_range

    rng = np.random.default_rng(0)
    hugging_neutral = pd.Series(
        np.concatenate([rng.normal(0, 0.08, 990), [0.95, -0.9] * 5]),
    )
    # A handful of strong mentions (1%, within the 2% coverage leaves out)
    # doesn't pin the range at +/-1.
    assert symmetric_range(hugging_neutral) == (-0.25, 0.25)
    spread = pd.Series(rng.uniform(-1, 1, 1000))
    assert symmetric_range(spread) == (-1.0, 1.0)
    moderate = pd.Series(rng.uniform(-0.6, 0.6, 1000))
    assert symmetric_range(moderate) == (-0.75, 0.75)
    assert symmetric_range(pd.Series([0.0, 0.0])) == (-0.25, 0.25)
    assert symmetric_range(pd.Series([], dtype=float)) == (-1.0, 1.0)


def test_hidden_rows_show_as_a_short_inlay_with_details_on_hover():
    from sifti.timeline import _beyond_text, hidden_rows_inlay

    assert _beyond_text(-0.5, 0.5) == "beyond ±0.5"
    assert _beyond_text(0, 1) == "outside 0 to 1"
    short, details = hidden_rows_inlay(12, (37, "beyond ±0.5"))
    assert short == "49 not shown"
    assert details == "37 beyond ±0.5 · 12 undated, not shown"
    assert hidden_rows_inlay(1200, None) == (
        "1,200 not shown",
        "1,200 undated, not shown",
    )
    assert hidden_rows_inlay(0, (0, "beyond ±1")) is None  # nothing hidden


def test_emphasis_lifts_sparse_regions_and_keeps_empty_cells_empty():
    import numpy as np

    from sifti.timeline import density_shading

    grid = np.array([[0, 1, 4], [9, 100, 0]])
    assert density_shading(grid).tolist() == grid.tolist()  # linear: as counted
    rooted = density_shading(grid, "sqrt")
    assert rooted[1, 0] == 3.0  # 9 -> 3: the gap to the busiest cell narrows
    logged = density_shading(grid, "log")
    assert logged[0, 0] == 0.0  # empty cells stay empty (log1p)
    assert logged[1, 1] / logged[0, 1] < 100  # far less contrast than raw
    with pytest.raises(ValueError, match="emphasis"):
        density_shading(grid, "extreme")


def test_timelines_slim_their_bottom_margin_without_dates():
    from sifti.style import resolve_margin
    from sifti.timeline import DATELESS_BOTTOM, _timeline_margins

    plain = resolve_margin(_timeline_margins({}, show_dates=True))
    dateless = resolve_margin(_timeline_margins({}, show_dates=False))
    assert dateless["b"] == DATELESS_BOTTOM < plain["b"]
    assert dateless["t"] == plain["t"]  # the hidden-rows inlay needs no room
    yours = _timeline_margins({"margin": {"b": 20}}, show_dates=False)
    assert resolve_margin(yours)["b"] == 20  # an explicit margin still wins


def test_the_density_grid_reaches_its_bin_edges():
    import numpy as np

    from sifti.timeline import bin_centers, reach_the_edges, time_bin_edges

    times = pd.Series(pd.to_datetime(["2026-01-01", "2026-01-03"], utc=True))
    time_edges = time_bin_edges(times, "day")
    time_centers, _ = bin_centers(time_edges)
    value_edges = np.linspace(-1, 1, 5)
    grid = np.arange(4 * 3).reshape(4, 3)  # 4 value bins x 3 days
    contour_x, contour_y, padded = reach_the_edges(
        grid,
        time_centers=time_centers,
        time_edges=time_edges,
        value_edges=value_edges,
    )
    # The drawn grid starts and ends exactly at the outermost edges...
    assert (contour_x[0], contour_x[-1]) == (time_edges[0], time_edges[-1])
    assert (contour_y[0], contour_y[-1]) == (-1.0, 1.0)
    # ...by repeating the outermost counts, so nothing drops to zero there.
    assert padded.shape == (4 + 2, 3 + 2)
    assert (padded[1:-1, 1:-1] == grid).all()
    assert (padded[0, 1:-1] == grid[0]).all()  # bottom edge copies the first row
    assert (padded[1:-1, -1] == grid[:, -1]).all()  # right edge, the last column


def test_time_axes_cover_the_data_not_its_bins():
    from sifti.timeline import data_time_span, time_bin_edges

    times = pd.Series(pd.to_datetime(["2026-01-20", "2026-03-10"], utc=True))
    edges = time_bin_edges(times, "month")
    # Monthly bins reach back to Jan 1 and on to Apr 1...
    assert (edges[0].day, edges[-1].month) == (1, 4)
    # ...but the axis shows only Jan 20 to Mar 10.
    assert data_time_span(times, edges) == (times.min(), times.max())
    one_instant = pd.Series(pd.to_datetime(["2026-01-20"] * 3, utc=True))
    single_edges = time_bin_edges(one_instant, "day")
    assert data_time_span(one_instant, single_edges) == (
        single_edges[0],
        single_edges[-1],
    )  # never a zero-width axis


def test_trend_is_the_median_per_bin_with_gaps_for_sparse_bins():
    import numpy as np

    from sifti.timeline import binned_trend, time_bin_edges

    times = pd.Series(
        pd.to_datetime(
            ["2026-01-01"] * 5 + ["2026-01-02"] * 2 + ["2026-01-03"] * 5,
            utc=True,
        ),
    )
    values = pd.Series([-0.5, -0.4, -0.3, 0.9, -0.2] + [0.1, 0.2] + [0.0] * 5)
    trend = binned_trend(times, values, edges=time_bin_edges(times, "day"))
    assert trend["value"].iloc[0] == pytest.approx(-0.3)  # the 0.9 doesn't drag it
    assert np.isnan(trend["value"].iloc[1])  # two mentions: a gap, not a point
    assert trend["n"].tolist() == [5, 2, 5]
    means = binned_trend(
        times,
        values,
        edges=time_bin_edges(times, "day"),
        statistic="mean",
    )
    assert means["value"].iloc[0] == pytest.approx(-0.1)  # the mean moves


def test_list_columns_are_recognized_and_mixtures_refused():
    import numpy as np
    import pandas as pd

    from sifti.timeline import holds_lists

    assert holds_lists(pd.Series([["#a"], None, ("#b",), np.array(["#c"])]))
    assert not holds_lists(pd.Series(["RT", "BBC", None]))
    assert not holds_lists(pd.Series([None, float("nan")]))  # nothing to judge
    with pytest.raises(ValueError, match="mixes lists with single values"):
        holds_lists(pd.Series([["#a"], "RT"]), "tags")


def test_member_rows_build_only_the_matches_once_per_row():
    import pandas as pd

    from sifti.timeline import member_rows

    data = pd.DataFrame(
        {
            "doc_id": ["d1", "d2", "d3", "d4"],
            "hashtags": [["ukraine", "nato", "ukraine"], ["nato"], None, ["food"]],
        },
    )
    rows, members = member_rows(data, "hashtags", members=["nato", "ukraine"])
    assert members == ["nato", "ukraine"]
    assert list(zip(rows["doc_id"], rows["hashtags"], strict=True)) == [
        ("d1", "ukraine"),  # once, though listed twice
        ("d1", "nato"),
        ("d2", "nato"),
    ]
    _, most_common = member_rows(data, "hashtags", top=1)
    assert most_common == ["nato"]  # listed by two rows; ukraine and food by one


def test_legends_rank_by_frequency_unless_the_order_means_something():
    import pandas as pd

    from sifti.timeline import _legend_ranks

    counts = pd.DataFrame(
        {
            "outlet": ["RT", "BBC", "BBC", "DW", "Others (3)"],
            "n": [2, 4, 3, 1, 9],
        },
    )
    order = ["RT", "BBC", "DW", "Others (3)"]  # the stacking order
    ranks = _legend_ranks(counts, "outlet", order, {}, "Others (3)")
    assert sorted(ranks, key=ranks.get) == ["BBC", "RT", "DW", "Others (3)"]
    polarity = ["Disagree", "Neutral", "Agree"]
    explicit = {name: "#000000" for name in polarity}
    kept = _legend_ranks(counts.iloc[0:0], "stance", polarity, explicit, None)
    assert sorted(kept, key=kept.get) == polarity  # meaningful order kept
    assert _legend_ranks(counts, None, [], {}, None) == {}


def test_bounded_densities_hold_up_at_the_bounds():
    import numpy as np

    from sifti.timeline import bounded_kde

    rng = np.random.default_rng(1)
    grid, density = bounded_kde(rng.uniform(-1, 1, 100_000), (-1, 1))
    width = grid[1] - grid[0]
    assert density.sum() * width == pytest.approx(1.0)
    # Uniform data: 0.5 everywhere, ends included (a plain cutoff sags there).
    assert density[0] == pytest.approx(0.5, abs=0.03)
    assert density[-1] == pytest.approx(0.5, abs=0.03)
    # Mirror data, mirror curve (values off bin edges: a value exactly on an
    # edge counts in the bin it starts, a half-bin offset).
    _, symmetric = bounded_kde(np.array([-0.4321, 0.4321]), (-1, 1))
    assert list(symmetric) == pytest.approx(list(symmetric[::-1]))
    _, outside = bounded_kde(np.array([5.0, 7.0]), (-1, 1))
    assert not outside.any()  # nothing inside the bounds: no curve


def test_selections_off_the_time_axis_are_ignored():
    from sifti.timeline import selection_bounds

    on_map = {
        "selections": [
            {
                "type": "rect",
                "xref": "x",
                "yref": "y",
                "x0": "2014-08-01",
                "x1": "2014-08-10",
                "y0": -0.2,
                "y1": 0.3,
            },
        ],
    }
    bounds = selection_bounds(on_map)
    assert str(bounds["start"].date()) == "2014-08-01" and bounds["high"] == 0.3
    # The same drag over the marginal column (its own axis, x2): no selection,
    # not densities misread as dates in 1970.
    on_marginal = {
        "selections": [
            {
                "type": "rect",
                "xref": "x2",
                "yref": "y",
                "x0": 0.2,
                "x1": 1.4,
                "y0": -0.2,
                "y1": 0.3,
            },
        ],
    }
    assert selection_bounds(on_marginal) is None
    assert selection_bounds({"range": {"x2": [0.2, 1.4], "y": [-0.2, 0.3]}}) is None
    assert (
        selection_bounds(
            {"range": {"x": ["2014-08-01", "2014-08-10"], "y": [-0.2, 0.3]}},
        )["low"]
        == -0.2
    )
