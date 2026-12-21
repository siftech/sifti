"""Data preparation behind PolarChart (plain pandas; no drawing)."""

import pytest

pytest.importorskip("plotly")  # sifti's charts need plotly

from sifti.polar import (
    nice_radius,
    polar_label_offsets,
    polar_label_positions,
    tangent_angle,
)
from sifti.style import resolve_margin


def test_nice_radius_rounds_up_but_never_clips():
    assert nice_radius(0.3) == 0.5
    assert nice_radius(0.25) == 0.25
    assert nice_radius(42.0) == 42.0


def test_tangent_labels_never_read_upside_down():
    # Top: level. Right: down the circle. Bottom: level again, not inverted.
    assert [tangent_angle(angle) for angle in (0, 45, 90, 135, 180, 270, 315)] == [
        0,
        45,
        90,
        -45,
        0,
        -90,
        -45,
    ]


def test_label_offsets_sit_just_outside_the_circle_along_each_spoke():
    """Pixels from the circle's center: the same however wide the figure
    is drawn (a chart filling a wide panel scattered its side labels when
    they were fractions of a width assumed square)."""
    top, right, bottom, lower_left = polar_label_offsets(
        [0, 90, 180, 225],
        ring_radius=120,
        gap=10,
    )
    assert top == pytest.approx((0, 130), abs=1e-9)
    assert right == pytest.approx((130, 0), abs=1e-9)
    assert bottom == pytest.approx((0, -130), abs=1e-9)
    assert lower_left == pytest.approx((-130 / 2**0.5, -130 / 2**0.5))


def test_label_positions_by_fractions_are_deprecated():
    with pytest.warns(DeprecationWarning, match="polar_label_offsets"):
        (top,) = polar_label_positions(
            [0],
            width=300,
            height=300,
            margin={"l": 30, "r": 30, "t": 30, "b": 30},
            gap=10,
        )
    assert top == pytest.approx((0.5, 0.5 + 130 / 240))


def test_margin_keyword_accepts_a_number_or_some_sides():
    assert resolve_margin({"margin": 25}) == {"l": 25, "r": 25, "t": 25, "b": 25}
    assert resolve_margin({"margin": {"l": 60}, "title": "x"}) == {
        "l": 60,
        "r": 10,
        "t": 50,
        "b": 10,
    }
    with pytest.raises(KeyError, match="l, r, t, b"):
        resolve_margin({"margin": {"left": 60}})


def test_radius_snaps_to_tenths_by_default_or_to_quarters():
    from sifti.polar import snapped_radius

    assert snapped_radius(0.26) == 0.3  # bars around 26% fill most of the circle
    assert snapped_radius(0.3) == 0.3  # exact steps stay put despite float error
    assert snapped_radius(0.71) == 0.8
    assert snapped_radius(0.26, "quarters") == 0.5  # the previous behavior
    assert snapped_radius(0.26, 0.05) == 0.3
    assert snapped_radius(0.21, 0.05) == 0.25
    assert snapped_radius(0.0) == 0.1  # an empty chart still has a circle
    with pytest.raises(ValueError, match="snap must be"):
        snapped_radius(0.3, 0)


def test_clicks_read_as_the_points_customdata():
    from sifti.clicks import click_values, clicked_point

    # As Dash reports a click on a RegardPolar bar.
    click_data = {
        "points": [
            {
                "curveNumber": 6,
                "r": 21.40391254315305,
                "theta": 60,  # the bar's drawn angle, not the pole's
                "customdata": ["nato", "advocated"],
            },
        ],
    }
    category, pole = click_values(click_data)
    assert (category, pole) == ("nato", "advocated")
    assert clicked_point(click_data)["r"] == 21.40391254315305
    assert click_values({"points": [{"customdata": "slice"}]}) == ["slice"]
    assert click_values(None) is None and clicked_point(None) is None  # no click
    assert click_values({"points": [{"r": 3}]}) is None  # nothing to read


def test_payloads_ride_along_and_stay_out_of_the_charts_fields():
    from sifti.clicks import click_payload, click_values, payload_for, with_payloads

    payloads = {"RT": {"corpus": "rt-2024"}, 7: ["seven"]}
    assert payload_for(payloads, "RT") == {"corpus": "rt-2024"}
    assert payload_for(payloads, 7) == ["seven"]
    assert payload_for({"7": "text key"}, 7) == "text key"  # by the category's text
    assert payload_for(str.upper, "rt") == "RT"  # computed
    rows = with_payloads(
        [["RT", "opposed"], ["BBC", "opposed"]],
        ["RT", "BBC"],
        payloads,
    )
    click = {"points": [{"customdata": rows[0]}]}
    category, pole = click_values(click)  # the payload doesn't disturb unpacking
    assert (category, pole) == ("RT", "opposed")
    assert click_payload(click) == {"corpus": "rt-2024"}
    assert click_payload({"points": [{"customdata": rows[1]}]}) is None  # none given
    assert with_payloads([["RT"]], ["RT"], None) == [["RT"]]  # untouched without
    # An app's own trailing dict isn't mistaken for a payload.
    plain = {"points": [{"customdata": ["RT", {"note": "mine"}]}]}
    assert click_values(plain) == ["RT", {"note": "mine"}]
    assert click_payload(plain) is None and click_payload(None) is None


def test_payload_keys_match_categories_in_any_case():
    from sifti.clicks import payload_for

    payloads = {"Russia": {"id": 1}, "NATO": {"id": 2}}
    assert payload_for(payloads, "russia") == {"id": 1}  # a domain's lowercase terms
    assert payload_for(payloads, "nato") == {"id": 2}
    exact = {"US": "country", "us": "pronoun"}
    assert payload_for(exact, "us") == "pronoun"  # an exact match still wins
    assert payload_for({"US": "country", "Us": "band"}, "us") is None  # no guessing


def test_side_payloads_follow_the_sides_names():
    from sifti.clicks import same_payload, side_payloads, single_payload

    sides = ("Rest of Corpus", "Current Context")
    mapping = {"Current Context": {"subset": "current"}}
    assert side_payloads(mapping, sides) == (None, {"subset": "current"})
    assert side_payloads(None, sides) is None
    with pytest.raises(ValueError, match="names no side: Current context"):
        side_payloads({"Current context": 1}, sides)  # a misspelling is caught
    assert same_payload("x")("any category") == "x"
    with pytest.raises(ValueError, match="not both"):
        single_payload({"a": 1}, mapping)
