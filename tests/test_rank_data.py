"""Selection behind RankChart and RegardRank (plain pandas; no drawing)."""

import pandas as pd
import pytest

pytest.importorskip("plotly")  # sifti's charts need plotly

from sifti.rank import rank_rows, ranking_frame
from sifti.style import fit_rows, resolve_margin

SCORES = pd.DataFrame(
    {
        "name": ["a", "b", "c", "d", "e", "f", "g"],
        "value": [0.9, 0.5, 0.2, 0.0, -0.1, 0.4, 0.7],
    },
)


def names(rows):
    return rows["name"].tolist()


def test_top_mode_is_largest_first_without_zeros():
    assert names(rank_rows(SCORES, category="name", value="value", top=3)) == [
        "a",
        "g",
        "b",
    ]
    everything = rank_rows(SCORES, category="name", value="value", top=None)
    assert "d" not in names(everything)  # 0.0 dropped by default


def test_both_mode_lends_unused_slots_to_the_other_side():
    rows = rank_rows(SCORES, category="name", value="value", top=4, mode="both")
    # Only one negative exists, so positives take the remaining three slots;
    # negatives come last, most negative at the bottom.
    assert names(rows) == ["a", "g", "b", "e"]


def test_thresholds_keep_either_side_not_the_overlap():
    rows = rank_rows(
        SCORES,
        category="name",
        value="value",
        top=None,
        positive_threshold=0.6,
        negative_threshold=-0.05,
    )
    assert names(rows) == ["a", "g", "e"]


def test_mappings_are_accepted_as_data():
    frame = ranking_frame({"x": 1.0, "y": 2.0}, category="name", value="value")
    assert frame.to_dict("list") == {"name": ["x", "y"], "value": [1.0, 2.0]}


def test_rows_get_exactly_their_height_plus_room_for_axis_labels():
    fitted = fit_rows({}, rows=5, row_height=17)
    margin = resolve_margin(fitted)
    assert margin["b"] >= 24  # x tick labels fit below the plot
    assert fitted["h"] == 5 * 17 + margin["t"] + margin["b"]
    titled = fit_rows({"title": "Top"}, rows=5, row_height=17, legend_on_top=True)
    assert resolve_margin(titled)["t"] > margin["t"] + 40  # title and legend
    explicit = fit_rows({"h": 300, "margin": 5}, rows=5, row_height=17)
    assert (explicit["h"], explicit["margin"]) == (300, 5)  # caller's choices win


def test_partial_margin_keeps_row_charts_room_for_x_tick_labels():
    fitted = fit_rows({"margin": {"t": 0}}, rows=5, row_height=17)
    margin = resolve_margin(fitted)
    assert margin["t"] == 0
    assert margin["b"] >= 24  # still room for the x tick labels
    assert fitted["h"] == 5 * 17 + margin["t"] + margin["b"]


def test_log_odds_hover_is_short_lines_with_raw_counts():
    import pandas as pd

    from sifti.rank import log_odds_hover
    from sifti.stats import log_odds_ratios

    scored = log_odds_ratios(
        pd.DataFrame(
            {
                "label": ["sanctions", "ceasefire"],
                "pos": [80, 5],
                "neg": [920, 995],
                "ref_pos": [0, 60],
                "ref_neg": [1000, 940],
            },
        ),
    ).set_index("label")

    def lines(term):
        row = scored.loc[term].to_dict()
        return log_odds_hover(row, name="RT", reference_name="BBC").split("<br>")

    absent = lines("sanctions")  # never in BBC
    assert absent[0] == "more in RT"
    assert absent[1].startswith("≈ ") and absent[1].endswith("× the odds")
    assert absent[2:4] == ["RT: 80 of 1,000", "BBC: 0 of 1,000"]
    assert absent[4].startswith("p ") and absent[5].startswith("q ")
    leaning_back = lines("ceasefire")
    assert leaning_back[0] == "more in BBC"
    # The same way round as RT's side (above 1, not 0.09): with the default
    # Haldane correction, (60.5 / 940.5) / (5.5 / 995.5) = 11.6, shown as "12".
    assert leaning_back[1] == "12× the odds"
    assert all(len(line) <= 20 for line in leaning_back)  # fits a narrow chart


def test_bars_take_the_payload_of_their_sign():
    from sifti.rank import _payload_per_bar

    by_bar = _payload_per_bar(
        ["sanctions", "ceasefire", "talks"],
        [0.9, -0.4, 0.0],
        None,
        ("reference side", "target side"),
    )
    assert by_bar("sanctions") == "target side"  # positive: leans to the target
    assert by_bar("ceasefire") == "reference side"
    assert by_bar("talks") is None  # no lean either way
    assert _payload_per_bar(["a"], [1.0], {"a": 1}, None) == {"a": 1}  # per category
    with pytest.raises(ValueError, match="not both"):
        _payload_per_bar(["a"], [1.0], {"a": 1}, ("x", "y"))
