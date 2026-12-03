"""Color scales (sifti.theme) and score rings (sifti.mantine)."""

import pytest

from sifti.i18n import use_locale
from sifti.mantine import (
    CONFIDENCE_BANDS,
    CONFIDENCE_QUINTILES,
    LIKELIHOOD_TERMS,
    ConfidenceRing,
    LikelihoodRing,
    ScoreRing,
    band_of,
)
from sifti.theme import (
    COLORBLIND_SAFE_SCALE,
    CONFIDENCE_SCALE,
    DEFAULT_SCALE,
    color_at,
    current_theme,
    mix,
    parse_color,
)


def pieces(component, kind):
    """Every component of type `kind` (a name) in a component tree, props
    holding components included."""
    found = [component] if type(component).__name__ == kind else []
    for name in ("children", "label"):
        value = getattr(component, name, None)
        if value is None or isinstance(value, str):
            continue
        for child in value if isinstance(value, (list, tuple)) else [value]:
            found.extend(pieces(child, kind))
    return found


def ring_of(component):
    (ring,) = pieces(component, "RingProgress")
    return ring


def label_lines(component):
    """A ring's label, line by line, top to bottom."""
    return [text.children for text in pieces(ring_of(component).label, "Text")]


def label_text(component):
    (line,) = label_lines(component)
    return line


# ------------------------------------------------------------------- scales


def test_scales_give_their_stops_and_clip_beyond_them():
    assert color_at(0, CONFIDENCE_SCALE) == "#b0182c"  # crimson
    assert color_at(0.5, CONFIDENCE_SCALE) == "#e8b923"
    assert color_at(1, CONFIDENCE_SCALE) == "#1e6b45"  # pine
    assert color_at(-3, CONFIDENCE_SCALE) == color_at(0, CONFIDENCE_SCALE)
    assert color_at(7, CONFIDENCE_SCALE) == color_at(1, CONFIDENCE_SCALE)
    assert color_at(0.4, [(0.0, "#ff0000")]) == "#ff0000"  # one stop: one color
    with pytest.raises(ValueError, match="at least one stop"):
        color_at(0.5, [])


def test_blending_is_perceptual_not_muddy():
    red_green = [(0.0, "#ff0000"), (1.0, "#00ff00")]
    perceptual = parse_color(color_at(0.5, red_green))
    plain = parse_color(mix("#ff0000", "#00ff00", 0.5))
    assert sum(perceptual) > sum(plain) + 100  # bright yellow, not olive
    lows = [color_at(step / 10, COLORBLIND_SAFE_SCALE) for step in range(11)]
    assert len(set(lows)) == 11  # every step a distinct color


# -------------------------------------------------------------------- bands


@pytest.mark.parametrize(
    ("value", "band"),
    [
        (0.0, "Low"),
        (0.19, "Low"),
        (0.2, "Moderately low"),  # bands include their lower bound
        (0.5, "Moderate"),
        (0.79, "Moderately high"),
        (0.8, "High"),
        (1.0, "High"),
        (None, None),
        (float("nan"), None),
    ],
)
def test_values_fall_in_quintiles(value, band):
    assert band_of(value, CONFIDENCE_QUINTILES) == band


# -------------------------------------------------------------------- rings


def test_rings_fill_to_the_value_in_its_color():
    ring = ring_of(ScoreRing(0.5))
    (section,) = ring.sections
    assert section == {"value": 50.0, "color": color_at(0.5, DEFAULT_SCALE)}
    assert ring.rootColor == current_theme().app.grid  # the unfilled part
    assert ring.className == "sifti-score-ring"
    assert label_text(ScoreRing(0.5)) == "50%"
    full = ring_of(ScoreRing(1.7))  # clipped
    assert full.sections[0]["value"] == 100.0
    custom = ring_of(ScoreRing(0.3, empty_color="#eeeeee", size=120, thickness=14))
    assert (custom.rootColor, custom.size, custom.thickness) == ("#eeeeee", 120, 14)


def test_tiny_values_stay_visible_and_none_is_empty():
    tiny = ScoreRing(0.001)
    assert ring_of(tiny).sections[0]["value"] == 2.0  # a visible sliver
    assert label_text(tiny) == "0%"  # the label tells the truth
    assert ring_of(ScoreRing(0.0)).sections == []  # exactly none: empty
    missing = ScoreRing(None)
    assert ring_of(missing).sections == [] and label_text(missing) == "–"


def test_labels_take_every_form():
    assert label_text(ScoreRing(0.734, label="value")) == "0.73"
    assert label_text(ScoreRing(0.734, decimals=1)) == "73.4%"
    assert label_text(ScoreRing(0.734, label="band")) == "73%"  # no bands: percent
    both = ScoreRing(0.734, label="both", bands=CONFIDENCE_QUINTILES)
    assert label_lines(both) == ["73%", "Moderately high"]  # the band beneath
    assert label_text(ScoreRing(0.6, label=lambda v: f"{v:.1f} of 1")) == "0.6 of 1"
    assert label_text(ScoreRing(0.6, label="Good")) == "Good"
    assert ring_of(ScoreRing(0.6, label=None)).label is None


def test_tooltips_name_the_value():
    (tip,) = pieces(ScoreRing(0.734, tooltip=True), "Tooltip")
    assert tip.label == "Score: 73%"
    named = pieces(ScoreRing(0.734, tooltip=True, name="Coverage"), "Tooltip")[0]
    assert named.label == "Coverage: 73%"
    assert pieces(ScoreRing(0.5, tooltip="Custom"), "Tooltip")[0].label == "Custom"
    assert not pieces(ScoreRing(0.5), "Tooltip")  # none unless asked


def test_confidence_rings_anchor_on_icd_203s_levels():
    ring = ConfidenceRing(0.734)
    assert label_text(ring) == "High"  # ICD 203's levels
    assert pieces(ring, "Tooltip")[0].label == "Confidence: 73% (High)"
    assert ring_of(ring).sections[0]["color"] == color_at(0.734, CONFIDENCE_SCALE)
    assert label_text(ConfidenceRing(0.05)) == "Low"
    safe = ConfidenceRing(0.734, scale=COLORBLIND_SAFE_SCALE)
    assert ring_of(safe).sections[0]["color"] == color_at(0.734, COLORBLIND_SAFE_SCALE)


def test_rings_speak_the_users_language():
    with use_locale("es"):
        ring = ConfidenceRing(0.734)
        assert label_text(ring) == "Alta"
        assert pieces(ring, "Tooltip")[0].label == "Confianza: 73% (Alta)"
        assert label_text(LikelihoodRing(0.85)) == "Muy probable"


def test_the_real_ring_has_every_property_sifti_uses():
    pytest.importorskip("dash_mantine_components._imports_")  # the real one
    import inspect

    import dash_mantine_components as dmc

    # Dash makes one constructor parameter per property: no instance needed
    # (RingProgress requires sections).
    names = set(inspect.signature(dmc.RingProgress.__init__).parameters)
    used = {"sections", "label", "size", "thickness", "roundCaps", "rootColor"}
    assert used <= names, sorted(used - names)


# ------------------------------------------------- sizes and number forms


def test_numbers_read_as_percent_plain_or_value():
    assert label_text(ScoreRing(0.734)) == "73%"
    assert label_text(ScoreRing(0.734, number="plain")) == "73"  # no "%"
    assert label_text(ScoreRing(0.734, number="value")) == "0.73"
    assert label_text(ScoreRing(0.734, number="plain", decimals=1)) == "73.4"
    assert label_text(ScoreRing(None, number="plain")) == "–"
    with pytest.raises(ValueError, match="percent, plain, or value"):
        ScoreRing(0.5, number="fraction")
    tip = pieces(ConfidenceRing(0.734, number="value", label="number"), "Tooltip")[0]
    assert tip.label == "Confidence: 73% (High)"  # hover: always exact


def test_rings_fit_three_densities():
    small = ConfidenceRing(0.734, label="number", number="plain", size=32)
    (number,) = pieces(ring_of(small).label, "Text")
    assert number.children == "73" and number.fw == 700  # a small bold number
    assert number.style["fontSize"] == "9px"  # never smaller than legible
    middle = ConfidenceRing(0.734, label="both", size=96)
    assert label_lines(middle) == ["73%", "High"]  # no "Confidence"
    large = ConfidenceRing(0.734, label="full", size=160)
    assert label_lines(large) == ["Confidence", "73%", "High"]
    name, figure, band = pieces(ring_of(large).label, "Text")
    assert figure.fw == 700 and band.fw == 500 and name.fw == 400  # number first
    sizes = [
        float(line.style["fontSize"].rstrip("px")) for line in (name, figure, band)
    ]
    assert sizes[1] == max(sizes)  # the number largest


# ------------------------------------------- fitting labels, and pine greens


def test_numbers_never_break_and_every_line_fits_its_ring():
    from sifti.mantine import CHARACTER_WIDTH

    for number in ("value", "percent", "plain"):
        ring = ring_of(ConfidenceRing(0.85, label="number", number=number, size=48))
        (line,) = pieces(ring.label, "Text")
        assert line.style["whiteSpace"] == "nowrap"  # one line, always
        room = 48 - 4 * ring.thickness  # Mantine's label area
        size = float(line.style["fontSize"].rstrip("px"))
        assert len(line.children) * CHARACTER_WIDTH * size <= room + 1, number
    middle = ring_of(ConfidenceRing(0.734, label="both", size=96))
    figure, band = pieces(middle.label, "Text")
    assert figure.style["whiteSpace"] == "nowrap"
    assert "whiteSpace" not in band.style  # a band may wrap, between words


def test_thickness_follows_size_unless_given():
    assert ring_of(ScoreRing(0.5)).thickness == 8  # the default size, as before
    assert ring_of(ScoreRing(0.5, size=48)).thickness == 5
    assert ring_of(ScoreRing(0.5, size=20)).thickness == 3  # never thinner
    assert ring_of(ScoreRing(0.5, size=48, thickness=8)).thickness == 8


def test_confidence_turns_green_by_0_65_and_deepens_to_pine():
    import math

    from sifti.theme import _oklab

    def hue_and_lightness(color):
        lightness, a, b = _oklab(color)
        return math.degrees(math.atan2(b, a)) % 360, lightness

    assert color_at(1.0, CONFIDENCE_SCALE) == "#1e6b45"  # pine
    steps = [color_at(step / 20, CONFIDENCE_SCALE) for step in range(13, 21)]
    upper = [hue_and_lightness(color) for color in steps]  # 0.65 to 1
    assert all(145 <= hue <= 165 for hue, _ in upper)  # true greens, no olive
    lightness = [light for _, light in upper]
    assert lightness == sorted(lightness, reverse=True)  # steadily deeper


def test_confidence_stays_red_through_low_values():
    import math

    from sifti.theme import _oklab

    def hue(color):
        _, a, b = _oklab(color)
        return math.degrees(math.atan2(b, a)) % 360

    low = [color_at(step / 20, CONFIDENCE_SCALE) for step in range(0, 6)]  # 0 to 0.25
    assert all(hue(color) <= 30 for color in low)  # reds, not oranges
    assert color_at(0.25, CONFIDENCE_SCALE) == "#d63a33"
    assert hue(color_at(0.4, CONFIDENCE_SCALE)) > 45  # orange only after "Low"


# ------------------------------------------------------- ICD 203's bands


def test_confidence_has_icd_203s_three_levels_in_equal_thirds():
    assert [name for _, name in CONFIDENCE_BANDS] == ["Low", "Moderate", "High"]
    levels = [band_of(v) for v in (0.0, 0.33, 0.34, 0.66, 0.67, 1.0)]
    assert levels == ["Low", "Low", "Moderate", "Moderate", "High", "High"]
    quintile = ConfidenceRing(0.734, bands=CONFIDENCE_QUINTILES)
    assert label_text(quintile) == "Moderately high"  # finer steps, on request
    readout = ConfidenceRing(0.734, label="both", number="plain")
    assert label_lines(readout) == ["73", "High"]  # 0-100 with its level


@pytest.mark.parametrize(
    ("value", "chance", "probability"),
    [
        (0.01, "Almost no chance", "Remote"),  # a decisive refutation
        (0.05, "Very unlikely", "Highly improbable"),  # lower bounds belong
        (0.3, "Unlikely", "Improbable"),
        (0.5, "Roughly even chance", "Roughly even odds"),
        (0.55, "Likely", "Probable"),
        (0.85, "Very likely", "Highly probable"),
        (0.99, "Almost certain", "Nearly certain"),  # a decisive verdict
    ],
)
def test_likelihood_has_icd_203s_seven_bands_in_both_rows(value, chance, probability):
    assert band_of(value, LIKELIHOOD_TERMS["chance"]) == chance
    assert band_of(value, LIKELIHOOD_TERMS["probability"]) == probability


def test_likelihood_rings_share_confidences_colors():
    ring = LikelihoodRing(0.85)
    assert label_text(ring) == "Very likely"
    assert pieces(ring, "Tooltip")[0].label == "Likelihood: 85% (Very likely)"
    assert ring_of(ring).sections[0]["color"] == color_at(0.85, CONFIDENCE_SCALE)
    assert label_text(LikelihoodRing(0.85, terms="probability")) == "Highly probable"
    with pytest.raises(ValueError, match="chance or probability"):
        LikelihoodRing(0.5, terms="odds")
