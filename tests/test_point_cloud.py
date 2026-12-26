"""PointCloudChart: its decisions directly, and its figures with real plotly."""

import pandas as pd
import pytest

pytest.importorskip("plotly")

from sifti import point_cloud as chart  # noqa: E402
from sifti.theme import contrast_ratio, theme_named  # noqa: E402


def points():
    return pd.DataFrame(
        {
            "text_id": [10, 11, 12, 13, 14],
            "x": [0.0, 1.0, 2.0, 3.0, 4.0],
            "y": [0.0, 1.0, 0.0, 1.0, 0.0],
            "cluster": [1, 0, -1, 0, 1],
            "occurrences": [0, 3, 1, 12, 0],
            "claim": [
                "A claim long enough to need wrapping in a hover label, surely.",
                "Short.",
                "Noise.",
                "Tall.",
                "Flat.",
            ],
        },
    )


def test_scales_lose_the_end_that_fades_into_the_page():
    light = chart.readable_scale(theme_named("light"))
    assert light[0] == [0.0, "#0d0887"] and light[-1][0] == 1.0
    assert "#f0f921" not in [stop for _, stop in light]  # pale yellow, gone
    assert contrast_ratio(light[-1][1], "#ffffff") >= chart.SCALE_CONTRAST
    dark = chart.readable_scale(theme_named("dark"))
    assert dark[-1][1] == "#f0f921"  # bright on black: kept
    assert "#0d0887" not in [stop for _, stop in dark]  # near-black: gone


def test_clusters_come_in_order_with_noise_last_and_gray():
    groups = chart.category_groups(points()["cluster"], noise=-1)
    assert list(groups) == [0, 1, -1]
    assert groups[0] == [1, 3]
    theme = theme_named("light")
    colors = chart.category_colors(groups, theme, noise=-1)
    assert colors[0] == theme.data.categorical[0]  # the largest, first color
    assert colors[-1] == theme.data.others


def test_without_a_noise_value_minus_one_is_just_a_category():
    groups = chart.category_groups(points()["cluster"])
    assert list(groups) == [-1, 0, 1]  # numbers ascending: nothing special
    colors = chart.category_colors(groups, theme_named("light"))
    assert colors[-1] == theme_named("light").data.categorical[0]


def test_hover_text_wraps_labels_and_names_values():
    texts = chart.hover_texts(
        points(),
        label="claim",
        hover=["cluster"],
        height="occurrences",
        height_title="# Occurrences",
    )
    assert texts[0].count("<br>") >= 2  # wrapped, then the values
    assert texts[3].endswith("cluster: 0<br># Occurrences: 12")


def test_stems_go_where_asked():
    heights = points()["occurrences"]
    ids = points()["text_id"].tolist()
    assert chart.stem_rows(heights, True, ids) == [1, 2, 3]  # above the lowest
    assert chart.stem_rows(heights, 3, ids) == [1, 3]  # at least 3 high
    assert chart.stem_rows(heights, [13, 99], ids) == [3]  # by id


def test_links_and_stems_become_separated_segments():
    ids = points()["text_id"].tolist()
    pairs = chart.link_rows([(11, 13), (10, 999)], ids)
    assert pairs == [(1, 3)]  # a link to a point not drawn is skipped
    frame = pd.DataFrame({"source": [11], "target": [13]})
    assert chart.link_rows(frame, ids) == [(1, 3)]
    drawn = chart.segments(
        points(),
        "x",
        "y",
        "occurrences",
        [(1, 3), (3, None)],
        0.0,
    )
    assert drawn["x"] == [1.0, 3.0, None, 3.0, 3.0, None]
    assert drawn["z"] == [3, 12, None, 12, 0.0, None]  # the stem reaches the floor


def test_marker_sizes_scale_between_bounds():
    assert chart.marker_sizes(pd.Series([0, 5, 10])) == [4.0, 10.0, 16.0]
    assert chart.marker_sizes(pd.Series([2, 2])) == [4, 4]  # all equal: smallest
    assert chart.marker_sizes(pd.Series([5, 10])) == [4.0, 16.0]  # from the lowest
    assert chart.marker_sizes(pd.Series([], dtype=float)) == []


def test_terrain_layouts_flatten_and_can_be_logarithmic():
    theme = theme_named("light")
    terrain = chart.layout(
        "terrain",
        theme,
        "# Occurrences",
        True,
        0.2,
        0.5,
        True,
        axes=False,
    )
    scene = terrain["scene"]
    assert scene["aspectratio"] == {"x": 1, "y": 1, "z": 0.2}
    assert scene["zaxis"]["type"] == "log" and scene["camera"]["eye"]["x"] == 0.5
    assert terrain["uirevision"] == "point-cloud"
    assert scene["xaxis"]["showticklabels"] is False  # projected: no units
    assert scene["zaxis"]["title"]["text"] == "# Occurrences"  # height: shown
    flat = chart.layout("flat", theme, None, False, 0.25, 1.0, False)
    assert "scene" not in flat and "uirevision" not in flat


def test_real_coordinates_keep_their_titled_axes():
    space = chart.layout(
        "space",
        theme_named("light"),
        None,
        False,
        0.25,
        1.0,
        True,
        titles=("longitude", "latitude", "elevation"),
    )["scene"]
    assert space["xaxis"]["title"]["text"] == "longitude"
    assert space["zaxis"]["title"]["text"] == "elevation"
    assert "showticklabels" not in space["xaxis"]  # shown, as plotly does


# ----------------------------------------------- figures, with real plotly


def real_plotly():
    pytest.importorskip("plotly.colors")  # the sandbox's stand-in lacks it


def test_a_terrain_colored_by_height_with_stems_and_links():
    real_plotly()
    figure = chart.PointCloudChart(
        points(),
        height="occurrences",
        color="occurrences",
        label="claim",
        point_id="text_id",
        stems=True,
        links=[(11, 13)],
        log_height=False,
    )
    kinds = [(trace.type, trace.mode) for trace in figure.data]
    assert kinds == [
        ("scatter3d", "markers"),
        ("scatter3d", "lines"),
        ("scatter3d", "lines"),
    ]
    marker = figure.data[0].marker
    assert list(marker.color) == [0, 3, 1, 12, 0]  # color and height agree
    assert figure.layout.scene.aspectratio.z == 0.25


def test_a_space_colored_by_cluster_and_a_flat_map():
    real_plotly()
    frame = points().assign(z=[0.0, 0.5, 1.0, 0.5, 0.0])
    space = chart.PointCloudChart(
        frame,
        z="z",
        color="cluster",
        noise=-1,  # implies categories
        label="claim",
        point_id="text_id",
        axes=False,
    )
    assert [trace.name for trace in space.data] == ["0", "1", "noise"]
    assert list(space.data[0].customdata[0]) == [11, 0]  # [id, cluster]
    as_numbers = chart.PointCloudChart(frame, z="z", color="cluster")
    assert len(as_numbers.data) == 1  # one trace on a scale: numbers by default
    flat = chart.PointCloudChart(
        frame,
        label="claim",
        color="cluster",
        continuous=False,
    )
    assert all(trace.type == "scattergl" for trace in flat.data)


def test_emphasized_points_are_marked_and_labeled_in_the_texts_color():
    theme = theme_named("light")
    terrain = chart.PointCloudChart(
        points(),
        height="occurrences",
        label="claim",
        point_id="text_id",
        emphasized=[10, 13],
        theme=theme,
    )
    marks = terrain.data[-1]
    assert marks.marker.symbol == "diamond-open"
    assert marks.marker.color == theme.app.text
    assert list(marks.text) == [
        f"{chart.EMPHASIS_GLYPH} A claim long enough to need…",
        f"{chart.EMPHASIS_GLYPH} Tall.",
    ]
    assert [row[0] for row in marks.customdata] == [10, 13]  # clicks as ever
    flat = chart.PointCloudChart(points(), point_id="text_id", emphasized=["11"])
    assert flat.data[-1].marker.symbol == "star-open"
    plain = chart.PointCloudChart(points(), point_id="text_id")
    assert len(plain.data) == len(flat.data) - 1
