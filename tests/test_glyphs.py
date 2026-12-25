"""The significance glyph's geometry (no drawing)."""

import math
import re

import pytest

pytest.importorskip("plotly")  # sifti's charts need plotly

from sifti.glyphs import (
    DOT_AIR,
    DOT_RADIUS,
    GLYPH_HEIGHT,
    GLYPH_WIDTH,
    dot_centers,
    glyph_path,
)


def clearance_inside_up_triangle(x, y):
    """Distance from a dot's edge to the nearest side of the up triangle."""
    corners = [(0, GLYPH_HEIGHT), (GLYPH_WIDTH / 2, 0), (GLYPH_WIDTH, GLYPH_HEIGHT)]
    sides = list(zip(corners, corners[1:] + corners[:1], strict=True))
    return (
        min(
            abs((y2 - y1) * x - (x2 - x1) * y + x2 * y1 - y2 * x1)
            / math.hypot(x2 - x1, y2 - y1)
            for (x1, y1), (x2, y2) in sides
        )
        - DOT_RADIUS
    )


def test_levels_share_rows_so_adding_a_dot_never_moves_the_others():
    pair_rows = sorted({y for _, y in dot_centers(2, "higher")})
    pyramid_rows = sorted({y for _, y in dot_centers(3, "higher")})
    assert pyramid_rows == pytest.approx(pair_rows)
    (single,) = dot_centers(1, "higher")
    assert single[1] == pytest.approx(sum(pair_rows) / 2)  # the pair's center
    xs = {round(x, 6) for x, _ in dot_centers(2, "higher")}
    assert xs == {GLYPH_WIDTH / 2}  # the pair stacks on the center line


def test_dots_keep_clear_of_each_other_and_of_the_triangle():
    for level in (1, 2, 3):
        dots = dot_centers(level, "higher")
        assert all(clearance_inside_up_triangle(x, y) > 0.5 for x, y in dots)
        for index, (ax, ay) in enumerate(dots):
            for bx, by in dots[index + 1 :]:
                gap = math.hypot(ax - bx, ay - by) - 2 * DOT_RADIUS
                assert gap >= DOT_AIR - 1e-9


def test_lower_glyphs_mirror_higher_ones():
    for level in (1, 2, 3):
        up = dot_centers(level, "higher")
        mirrored = sorted((x, GLYPH_HEIGHT - y) for x, y in up)
        down = sorted(dot_centers(level, "lower"))
        for (mirror_x, mirror_y), (down_x, down_y) in zip(mirrored, down, strict=True):
            assert (down_x, down_y) == pytest.approx((mirror_x, mirror_y))


def test_paths_use_only_absolute_commands_and_one_shape_per_part():
    path = glyph_path(3, "higher", dx=5, dy=-8)
    assert set(re.findall(r"[A-Za-z]", path)) <= {"M", "L", "C", "Z"}
    assert path.count("M") == 1 + 3  # the triangle, then three dots
    assert glyph_path(2, None).count("M") == 2  # undirected: dots only
    with pytest.raises(ValueError, match="level must be"):
        dot_centers(4, "higher")


def test_higher_points_up_and_lower_points_down_in_plotly_pixels():
    def apex_y(path):
        """The y of the triangle's lone vertex (its point)."""
        triangle = path.split("Z")[0]
        pairs = re.findall(r"-?[\d.]+,-?[\d.]+", triangle)
        ys = [float(pair.split(",")[1]) for pair in pairs]
        lone = [y for y in ys if ys.count(y) == 1]
        return lone[0]

    # Plotly pixel offsets run upward, so an up triangle's point is its top.
    assert apex_y(glyph_path(1, "higher")) == pytest.approx(GLYPH_HEIGHT / 2)
    assert apex_y(glyph_path(1, "lower")) == pytest.approx(-GLYPH_HEIGHT / 2)


def test_gathered_marks_are_set_at_once_as_if_added_one_by_one(monkeypatch):
    import plotly.graph_objects as go

    from sifti.glyphs import add_annotation, add_glyph, gathered

    def draw(figure):
        for level in (1, 2, 3):
            add_glyph(
                figure,
                level=level,
                direction="higher",
                x=level,
                y=0,
                xref="x",
                yref="paper",
                color="#000",
                hover=f"q at level {level}",
            )
        add_annotation(figure, x=0, y=0, text="ref", showarrow=False)

    one_by_one = go.Figure()
    draw(one_by_one)
    together = go.Figure()
    together.add_annotation(x=9, y=9, text="already there")
    calls = []
    for method in ("add_shape", "add_annotation"):
        monkeypatch.setattr(
            together,
            method,
            lambda *arguments, name=method, **options: calls.append(name),
        )
    with gathered(together):
        with gathered(together):  # nested: the outer one sets them
            draw(together)
        assert calls == [] and len(together.layout.annotations) == 1  # waiting
    assert calls == []  # never one at a time
    assert len(together.layout.shapes) == len(one_by_one.layout.shapes) == 3
    texts = [annotation.text for annotation in together.layout.annotations]
    assert texts[0] == "already there"  # kept, then the new ones in order
    assert texts[1:] == [
        annotation.text for annotation in one_by_one.layout.annotations
    ]


def test_a_failed_gathering_sets_nothing():
    import plotly.graph_objects as go
    import pytest

    from sifti.glyphs import add_shape, gathered

    figure = go.Figure()
    with pytest.raises(RuntimeError), gathered(figure):
        add_shape(figure, type="line", x0=0, x1=1, y0=0, y1=1)
        raise RuntimeError("the chart failed")
    assert figure.layout.shapes == ()
    add_shape(figure, type="line", x0=0, x1=1, y0=0, y1=1)  # not gathering now
    assert len(figure.layout.shapes) == 1
