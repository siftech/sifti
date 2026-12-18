"""Themes, concept colors, and the plotly template (plain data; no drawing)."""

import threading

import pandas as pd
import pytest

pytest.importorskip("plotly")  # sifti's charts need plotly

from sifti.colors import (
    assign_concept_colors,
    current_concept_colors,
    use_concept_colors,
)
from sifti.presets import AMBER_ON_BLACK, NARROW_LIGHT
from sifti.template import plotly_template
from sifti.theme import (
    DARK,
    LIGHT,
    STANDARD_DATA,
    AppStyle,
    DataStyle,
    Theme,
    contrast_ratio,
    current_theme,
    set_default_theme,
    use_theme,
)

DATA_COLORS = [
    STANDARD_DATA.negative,
    STANDARD_DATA.positive,
    STANDARD_DATA.others,
    *STANDARD_DATA.categorical,
]


@pytest.mark.parametrize("app", [LIGHT, DARK], ids=["light", "dark"])
def test_pole_colors_are_visible_on_both_app_styles(app):
    # 3:1 is the WCAG minimum for graphics; the poles carry meaning everywhere.
    for color in (STANDARD_DATA.negative, STANDARD_DATA.positive):
        assert contrast_ratio(color, app.background) >= 3, color
    assert contrast_ratio(app.marks, app.background) >= 3  # single-series marks


def test_categorical_colors_carry_labels_and_show_on_any_page():
    for color in (*STANDARD_DATA.categorical, STANDARD_DATA.others):
        # Labels sit on these colors: light ones carry black text at 8:1,
        # deep ones white text at 4.5:1.
        black = contrast_ratio("#000000", color)
        white = contrast_ratio("#ffffff", color)
        assert black >= 8 or white >= 4.5, color
        assert contrast_ratio(color, LIGHT.background) >= 2.3, color  # fills show
        assert contrast_ratio(color, DARK.background) >= 3, color


def test_categorical_colors_stay_distinct_from_each_other():
    import itertools
    import math

    from sifti.theme import parse_color

    def lab(color):
        def linear(channel):
            channel /= 255
            if channel <= 0.04045:
                return channel / 12.92
            return ((channel + 0.055) / 1.055) ** 2.4

        red, green, blue = (linear(value) for value in parse_color(color))
        x = (0.4124 * red + 0.3576 * green + 0.1805 * blue) / 0.95047
        y = 0.2126 * red + 0.7152 * green + 0.0722 * blue
        z = (0.0193 * red + 0.1192 * green + 0.9505 * blue) / 1.08883

        def bend(value):
            return value ** (1 / 3) if value > 0.008856 else 7.787 * value + 16 / 116

        return 116 * bend(y) - 16, 500 * (bend(x) - bend(y)), 200 * (bend(y) - bend(z))

    # As far apart as the original six-color palette's closest pair, or more.
    for first, second in itertools.combinations(STANDARD_DATA.categorical, 2):
        assert math.dist(lab(first), lab(second)) >= 15.9, (first, second)


@pytest.mark.parametrize("app", [LIGHT, DARK], ids=["light", "dark"])
def test_neutral_recedes_into_the_background(app):
    theme = Theme(app=app)
    assert contrast_ratio(theme.neutral, app.background) < 1.3
    assert theme.diverging_scale()[0][1] == STANDARD_DATA.negative
    assert theme.diverging_scale()[-1][1] == STANDARD_DATA.positive


def test_poles_map_to_red_and_blue():
    from sifti import poles

    # A domain's poles, registered as a domain would (one measuring
    # regard, say); the registry is restored afterwards.
    saved = poles.pole_axes()
    poles.register_poles(
        {
            "stance": ("opposed", "advocated"),
            "effect": ("harmful", "helpful"),
            "status": ("victimized", "aided"),
        },
    )
    try:
        theme = Theme()
        negative_poles = ("opposed", "harmful", "victimized")
        assert {theme.pole_color(pole) for pole in negative_poles} == {
            STANDARD_DATA.negative,
        }
        assert theme.pole_color("aided") == STANDARD_DATA.positive
        with pytest.raises(KeyError):
            theme.pole_color("confused")
    finally:
        poles._axes.clear()
        poles._axes.update(saved)


@pytest.mark.parametrize(
    "app",
    [LIGHT, DARK, AMBER_ON_BLACK.app, NARROW_LIGHT.app],
    ids=["light", "dark", "amber", "narrow"],
)
def test_the_highlight_stands_out_and_is_no_data_color(app):
    # A highlight is what the app points at, now: it must show on the page
    # (3:1, as graphics need) and never pass for a pole or a concept.
    assert contrast_ratio(app.highlight, app.background) >= 3
    assert app.highlight.lower() not in {color.lower() for color in DATA_COLORS}


def test_the_highlight_is_sift_s_purple_light_on_dark_pages():
    assert LIGHT.highlight == "#a000aa"
    assert DARK.highlight == "#c864d7"
    with pytest.raises(ValueError, match="#rrggbb"):
        AppStyle(
            name="bad",
            background="#ffffff",
            surface="#ffffff",
            text="#000000",
            heading="#000000",
            muted_text="#555555",
            border="#cccccc",
            grid="#eeeeee",
            marks="#777777",
            highlight="purple",
        )


def test_palette_may_not_reuse_meaningful_colors():
    with pytest.raises(ValueError, match="reuses a pole"):
        DataStyle(
            name="bad",
            negative="#d6604d",
            positive="#4393c3",
            categorical=("#d6604d",),
            others="#8c8c8c",
        )
    with pytest.raises(ValueError, match="#rrggbb"):
        DataStyle(
            name="bad",
            negative="red",
            positive="#4393c3",
            categorical=(),
            others="#8c8c8c",
        )


def test_theme_precedence_and_thread_isolation():
    original = current_theme()
    try:
        set_default_theme(Theme(app=DARK))
        assert current_theme().app is DARK
        with use_theme(Theme(app=LIGHT)):
            assert current_theme().app is LIGHT
            assert current_theme(Theme(app=DARK)).app is DARK  # explicit wins
            seen = []
            worker = threading.Thread(target=lambda: seen.append(current_theme().app))
            worker.start()
            worker.join()
            assert seen == [DARK]  # another request keeps the app default
    finally:
        set_default_theme(original)


def test_concept_colors_are_distinct_deterministic_and_overflow_to_others():
    concepts = [
        f"concept{index}" for index in range(len(STANDARD_DATA.categorical) + 2)
    ]
    colors = assign_concept_colors(concepts)
    assert len(set(colors.values())) == len(STANDARD_DATA.categorical)
    assert colors.overflow == tuple(concepts[-2:])
    assert colors.color_of(concepts[-1]) == STANDARD_DATA.others
    assert colors.color_of("never seen") == STANDARD_DATA.others
    assert dict(assign_concept_colors(concepts)) == dict(colors)


def test_pinned_colors_win_and_raw_columns_are_accepted():
    pinned = DataStyle(
        name="pinned",
        negative=STANDARD_DATA.negative,
        positive=STANDARD_DATA.positive,
        categorical=STANDARD_DATA.categorical,
        others=STANDARD_DATA.others,
        pinned={"russia": STANDARD_DATA.categorical[0]},
    )
    column = pd.Series(["ukraine", "russia", None, "ukraine"], dtype="category")
    colors = assign_concept_colors(column, theme=Theme(data=pinned))
    assert colors["russia"] == STANDARD_DATA.categorical[0]
    assert colors["ukraine"] == STANDARD_DATA.categorical[1]  # skips the pinned color
    assert set(colors) == {"russia", "ukraine"}


def test_explicit_empty_colors_are_respected():
    empty = assign_concept_colors([])
    with use_concept_colors(assign_concept_colors(["a"])):
        assert current_concept_colors(empty) is empty
        assert "a" in current_concept_colors()
    assert current_concept_colors() is None


def test_template_follows_app_style_with_transparent_backgrounds():
    template = plotly_template(Theme(app=DARK))["layout"]
    assert template["paper_bgcolor"] == template["plot_bgcolor"] == "rgba(0,0,0,0)"
    assert template["font"]["color"] == DARK.text
    assert template["title"]["font"]["color"] == DARK.heading
    assert template["colorway"] == list(STANDARD_DATA.categorical)


def test_diverging_color_runs_red_through_neutral_to_blue_and_clamps():
    theme = Theme()
    assert theme.diverging_color(-1) == STANDARD_DATA.negative
    assert theme.diverging_color(0) == theme.neutral
    assert theme.diverging_color(1) == STANDARD_DATA.positive
    assert theme.diverging_color(-3.5) == STANDARD_DATA.negative  # amplified, clamped


@pytest.mark.parametrize("app", [LIGHT, DARK], ids=["light", "dark"])
def test_highlight_text_stays_readable(app):
    theme = Theme(app=app)
    for score in (-1, -0.5, 0, 0.5, 1):
        background = theme.diverging_color(score)
        assert contrast_ratio(theme.readable_text_on(background), background) >= 4.5


@pytest.mark.parametrize("app", [LIGHT, DARK], ids=["light", "dark"])
def test_labels_stay_readable_over_tinted_rank_bars(app):
    from sifti.rank import BAR_TINT
    from sifti.theme import mix

    for color in [*DATA_COLORS, app.marks]:
        fill = mix(color, app.background, BAR_TINT)
        assert contrast_ratio(app.text, fill) >= 4.5, color


def test_legends_sit_above_the_plot_and_get_room_reserved():
    from sifti.style import resolve_margin, with_legend_space

    legend = plotly_template(Theme())["layout"]["legend"]
    # Bottom-anchored at or above the plot's top edge (y=1), so fully above it.
    assert legend["orientation"] == "h" and legend["y"] >= 1
    assert legend["yanchor"] == "bottom" and legend["x"] == 0
    assert legend["tracegroupgap"] == 0  # no padding between entries
    with_room = resolve_margin(with_legend_space({}, shown=True))
    without = resolve_margin(with_legend_space({}, shown=False))
    assert with_room["t"] > without["t"]
    # A caller's margin still wins over the reserved room.
    assert resolve_margin(with_legend_space({"margin": {"t": 3}}, shown=True))["t"] == 3


def test_misplaced_graph_keywords_fail_loudly_with_directions():
    from sifti.style import check_style_keywords

    with pytest.raises(TypeError) as raised:
        check_style_keywords({"h": 300, "id": "timeline"})
    message = str(raised.value)
    assert 'graph={"id": ...}' in message and "WebGraph(figure, id=...)" in message
    with pytest.raises(TypeError, match="unexpected keyword argument.*colour"):
        check_style_keywords({"colour": "red"})
    check_style_keywords({"h": 300, "title": "Fine", "graph": {"id": "ok"}})  # no error


def test_colors_read_from_hex_short_hex_rgb_and_rgba():
    from sifti.theme import as_hex, mix, parse_color

    for color in ("#4bb294", "rgb(75, 178, 148)", "rgba(75,178,148,0.5)"):
        assert parse_color(color) == (75, 178, 148)
    assert as_hex("#4b9") == "#44bb99"
    # Tinting an rgb() color (what a rank chart does to its bars) works.
    assert mix("rgb(75, 178, 148)", "#ffffff", 0.5) == mix("#4bb294", "#ffffff", 0.5)
    for unreadable in ("teal", "#zzzzzz", "4bb294"):
        with pytest.raises(ValueError, match="use hex"):
            parse_color(unreadable)


def test_explicit_colors_read_a_c_mapping_and_ignore_single_colors():
    from sifti.colors import explicit_colors

    assert explicit_colors({"c": {"A": "#d6604d", 2: "#4393c3"}}) == {
        "A": "#d6604d",
        "2": "#4393c3",  # names compared as text, like chart categories
    }
    assert explicit_colors({"c": "#4bb294"}) == {}  # a single color isn't a map
    assert explicit_colors({}) == {}


def test_fading_a_color_keeps_its_hue_and_compounds_alpha():
    from sifti.style import _with_opacity

    assert _with_opacity("#4bb294", 0.5) == "rgba(75,178,148,0.5)"
    assert _with_opacity("rgb(75, 178, 148)", 0.5) == "rgba(75,178,148,0.5)"
    assert _with_opacity("rgba(75,178,148,0.5)", 0.5) == "rgba(75,178,148,0.25)"


def test_app_styles_set_title_size_and_weight():
    from dataclasses import replace

    from sifti.style import _styled_title
    from sifti.theme import LIGHT, Theme

    assert (LIGHT.heading_size, LIGHT.heading_weight) == (15, 600)  # as before
    template_title = plotly_template(Theme())["layout"]["title"]["font"]
    assert template_title["size"] == 16  # chart titles one larger, as before
    bold = Theme(app=replace(LIGHT, heading_weight=700, heading_size=18))
    assert plotly_template(bold)["layout"]["title"]["font"]["size"] == 19
    assert _styled_title("Coverage", bold) == "<b>Coverage</b>"
    assert _styled_title("Coverage", Theme()) == "Coverage"  # 600: not bold
    assert _styled_title("<b>Mine</b>", bold) == "<b>Mine</b>"  # not doubled
    with pytest.raises(ValueError, match="heading_weight"):
        replace(LIGHT, heading_weight=1000)
    with pytest.raises(ValueError, match="heading_size"):
        replace(LIGHT, heading_size=0)


def test_themes_can_be_registered_and_looked_up_by_name():
    from dataclasses import replace

    from sifti.theme import LIGHT, Theme, register_theme, theme_named, theme_names

    assert theme_names()[:2] == ["light", "dark"]
    assert theme_named(None).app.name == "light"  # an untouched dropdown
    assert theme_named("dark").app.name == "dark"
    narrow = Theme(app=replace(LIGHT, name="narrow", heading_weight=700))
    register_theme("narrow (test)", narrow)
    assert theme_named("narrow (test)") is narrow
    assert "narrow (test)" in theme_names()
    with pytest.raises(KeyError, match="no theme named 'neon'.*light"):
        theme_named("neon")


@pytest.mark.parametrize("name", ["light", "dark", "amber on black", "narrow light"])
def test_every_preset_is_registered_and_readable(name):
    from sifti.presets import PRESETS
    from sifti.theme import theme_named

    app = theme_named(name).app
    # 4.5:1 is the usual readability guideline for text.
    for role in ("text", "heading", "muted_text"):
        assert contrast_ratio(getattr(app, role), app.background) >= 4.5, role
    assert contrast_ratio(app.marks, app.background) >= 3  # graphics: 3:1
    if name in PRESETS:
        assert PRESETS[name] is theme_named(name)


def test_a_css_width_without_a_page_element_says_what_to_do():
    from sifti.style import apply_style

    with pytest.raises(ValueError, match="needs a page element.*graph=True"):
        apply_style(object(), {"w": "100%"})


def test_pole_colors_are_balanced_and_stand_apart_from_concept_colors():
    import math

    from sifti.theme import STANDARD_DATA, parse_color

    def lab(color):
        def linear(channel):
            channel /= 255
            if channel <= 0.04045:
                return channel / 12.92
            return ((channel + 0.055) / 1.055) ** 2.4

        red, green, blue = (linear(value) for value in parse_color(color))
        x = (0.4124 * red + 0.3576 * green + 0.1805 * blue) / 0.95047
        y = 0.2126 * red + 0.7152 * green + 0.0722 * blue
        z = (0.0193 * red + 0.1192 * green + 0.9505 * blue) / 1.08883

        def bend(value):
            return value ** (1 / 3) if value > 0.008856 else 7.787 * value + 16 / 116

        return 116 * bend(y) - 16, 500 * (bend(x) - bend(y)), 200 * (bend(y) - bend(z))

    negative, positive = lab(STANDARD_DATA.negative), lab(STANDARD_DATA.positive)
    # Balanced: neither pole looks more emphatic on a diverging scale.
    assert abs(negative[0] - positive[0]) <= 2
    # Distinct from every concept color, so no concept reads as a pole.
    for pole in (STANDARD_DATA.negative, STANDARD_DATA.positive):
        for concept in (*STANDARD_DATA.categorical, STANDARD_DATA.others):
            assert math.dist(lab(pole), lab(concept)) >= 30, (pole, concept)


def test_text_fills_lighten_on_light_pages_and_deepen_on_dark_ones():
    from sifti.presets import AMBER_ON_BLACK
    from sifti.theme import DARK, LIGHT, Theme

    for app in (LIGHT, DARK, AMBER_ON_BLACK.app):
        theme = Theme(app=app)
        for color in (theme.data.positive, theme.data.negative):
            fill = theme.text_fill(color)
            # The page's own text reads well on it...
            assert contrast_ratio(app.text, fill) >= app.fill_contrast
            # ...because it moved toward the page: lighter or darker to match.
            closer = contrast_ratio(fill, app.background)
            assert closer < contrast_ratio(color, app.background)
    vivid = Theme(app=LIGHT).text_fill(STANDARD_DATA.positive, contrast=4.5)
    calm = Theme(app=LIGHT).text_fill(STANDARD_DATA.positive, contrast=8.0)
    assert contrast_ratio(LIGHT.text, vivid) < contrast_ratio(LIGHT.text, calm)


def test_id_options_passed_to_a_chart_point_to_graph():
    from sifti.style import check_style_keywords

    with pytest.raises(TypeError, match="graph="):
        check_style_keywords({"id_type": "chart"})


def test_margins_passed_to_a_chart_point_to_graph():
    from sifti.style import check_style_keywords

    with pytest.raises(TypeError, match="graph="):
        check_style_keywords({"mb": "md"})


def test_padding_passed_to_a_chart_points_to_graph():
    from sifti.style import check_style_keywords

    with pytest.raises(TypeError, match="graph="):
        check_style_keywords({"p": "md"})


def test_the_assistant_and_teammates_have_colors_of_their_own():
    from sifti.presets import AMBER_ON_BLACK
    from sifti.theme import (
        ASSISTANT_DARK,
        ASSISTANT_LIGHT,
        STANDARD_DATA,
        TEAMMATES_DARK,
        TEAMMATES_LIGHT,
        teammate_color,
    )

    assert LIGHT.assistant == ASSISTANT_LIGHT == "#46a0a0"  # SIFT teal
    assert DARK.assistant == AMBER_ON_BLACK.app.assistant == ASSISTANT_DARK
    assert LIGHT.teammates == TEAMMATES_LIGHT and len(TEAMMATES_LIGHT) == 6
    assert DARK.teammates == AMBER_ON_BLACK.app.teammates == TEAMMATES_DARK
    # No teammate shares a color with a pole, a concept, purple, or teal.
    taken = {
        STANDARD_DATA.negative,
        STANDARD_DATA.positive,
        *STANDARD_DATA.categorical,
        LIGHT.highlight,
        DARK.highlight,
        ASSISTANT_LIGHT,
        ASSISTANT_DARK,
    }
    assert not taken & {*TEAMMATES_LIGHT, *TEAMMATES_DARK}
    # Initials read on them: white on the light ones, dark on the dark ones.
    for color in TEAMMATES_LIGHT:
        assert contrast_ratio(color, "#ffffff") >= 4.5, color
    for color in TEAMMATES_DARK:
        assert contrast_ratio(color, DARK.surface) >= 4.5, color
    # A person keeps their color, whatever the session.
    assert teammate_color("rosa-siftie") == teammate_color("rosa-siftie")
    assert teammate_color("rosa-siftie") in TEAMMATES_LIGHT
    with pytest.raises(ValueError, match="#rrggbb"):
        AppStyle(**{**LIGHT.__dict__, "teammates": ("teal",)})
