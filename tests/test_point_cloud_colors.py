"""Point clouds' hover cards in their points' colors (no Plotly needed)."""

import pandas as pd

from sifti.point_cloud import hover_label, scale_colors
from sifti.theme import current_theme

SCALE = [[0.0, "#000000"], [0.5, "#ff0000"], [1.0, "#ffffff"]]


def test_values_take_their_colors_from_the_scale_as_plotly_draws_them():
    values = pd.Series([0, 5, 10, 2.5, None, "n/a"])
    colors = scale_colors(values, SCALE, missing="#cccccc")
    assert colors[:3] == ["#000000", "#ff0000", "#ffffff"]  # lowest, middle, highest
    assert colors[3] == "#800000"  # halfway from black to red
    assert colors[4:] == ["#cccccc", "#cccccc"]  # not numbers
    assert scale_colors(pd.Series([3, 3]), SCALE, "#cccccc") == ["#ff0000"] * 2


def test_hover_cards_take_their_points_colors_with_readable_text():
    theme = current_theme()
    one = hover_label(["#000000"], theme)  # a cluster's trace: one color
    assert one["bgcolor"] == one["bordercolor"] == "#000000"
    assert one["font"]["color"] == theme.readable_text_on("#000000")
    each = hover_label(["#000000", "#ffffff", "#000000"], theme)  # per point
    assert each["bgcolor"] == ["#000000", "#ffffff", "#000000"]
    fonts = each["font"]["color"]
    assert fonts[0] == fonts[2] != fonts[1]  # dark text on white, light on black
