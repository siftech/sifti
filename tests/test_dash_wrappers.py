"""Plain-Dash wrappers. Needs dash and plotly; skipped without them."""

import pytest

pytest.importorskip("dash")

pytest.importorskip("plotly")  # sifti.dash draws figures (WebGraph)

import plotly.graph_objects as go  # noqa: E402
from dash import dcc  # noqa: E402

from sifti.dash import Panel, WebGraph
from sifti.style import set_interactive


def style_of(component):
    """A component's style, or {}: real Dash components raise on props never set."""
    return getattr(component, "style", None) or {}


def find_all(component, kind):
    """Every component of type `kind` in a Dash component tree."""
    found = [component] if isinstance(component, kind) else []
    children = getattr(component, "children", None)
    if children is None or isinstance(children, str):
        return found
    for child in children if isinstance(children, (list, tuple)) else [children]:
        found.extend(find_all(child, kind))
    return found


def bar_figure():
    return go.Figure(go.Bar(x=["russia"], y=[3]))


def test_webgraph_follows_the_chart_preference_unless_overridden():
    static_chart = set_interactive(bar_figure(), False)
    (graph,) = find_all(WebGraph(static_chart), dcc.Graph)
    assert graph.config["staticPlot"] is True
    (graph,) = find_all(WebGraph(static_chart, interactive=True), dcc.Graph)
    assert graph.config["staticPlot"] is False


def test_page_height_wins_over_figure_height():
    figure = bar_figure().update_layout(height=400)
    (graph,) = find_all(WebGraph(figure, h=250), dcc.Graph)
    assert graph.style["height"] == "250px"
    assert graph.figure.layout.height is None
    assert figure.layout.height == 400  # the caller's figure is untouched


def test_empty_figures_show_a_message_instead_of_axes():
    empty = go.Figure(go.Bar(x=[], y=[]))
    wrapped = WebGraph(empty, empty_message="No mentions match.")
    assert find_all(wrapped, dcc.Graph) == []
    assert "No mentions match." in str(wrapped)


def test_gauges_are_not_mistaken_for_empty():
    gauge = go.Figure(go.Indicator(mode="gauge+number", value=0.4))
    assert len(find_all(WebGraph(gauge), dcc.Graph)) == 1


def test_panel_never_modifies_the_callers_style():
    shared_style = {"marginTop": "4px"}
    Panel("content", h=100, style=shared_style)
    assert shared_style == {"marginTop": "4px"}


def test_graph_keyword_wraps_any_chart_and_passes_its_size_along():
    import pandas as pd

    from sifti.basic import BarChart

    data = pd.DataFrame({"name": ["a", "b"], "n": [1, 2]})
    wrapped = BarChart(data, x="name", y="n", h=220, graph={"title": "Counts"})
    (graph,) = find_all(wrapped, dcc.Graph)
    assert graph.style["height"] == "220px"
    assert "Counts" in str(wrapped)
    assert isinstance(BarChart(data, x="name", y="n"), go.Figure)  # unwrapped


def test_gap_controls_space_between_header_and_content():
    from dash import html

    def header_gaps(component):
        return [
            div.style["marginBottom"]
            for div in find_all(component, html.Div)
            if "marginBottom" in style_of(div)
        ]

    assert header_gaps(Panel("content", title="T", description="D")) == ["6px"]
    assert header_gaps(Panel("content", title="T", gap=0)) == ["0px"]
    assert header_gaps(Panel("content")) == []  # no header, no gap
    wrapped = WebGraph(bar_figure(), title="T", description="D", gap="0.25rem")
    assert header_gaps(wrapped) == ["0.25rem"]


def test_stripe_is_laid_out_for_the_wrappers_height():
    import pandas as pd

    from sifti.timeline import DATE_LABEL_SPACE, TimelineHistogram

    data = pd.DataFrame(
        {
            "published_date": pd.to_datetime(["2026-01-01", "2026-01-09"], utc=True),
            "tag": ["a", "b"],
        },
    )
    wrapped = TimelineHistogram(data, color="tag", stripe=True, graph={"h": 300})
    (graph,) = find_all(wrapped, dcc.Graph)
    figure = graph.figure
    margin = figure.layout.margin
    plot_height = 300 - margin.t - margin.b  # what it's actually drawn at
    gap = (figure.layout.yaxis.domain[0] - figure.layout.yaxis2.domain[1]) * plot_height
    assert gap >= DATE_LABEL_SPACE


def test_wide_charts_scroll_inside_a_window_at_full_width():
    import pandas as pd
    from dash import html

    from sifti.basic import BoxChart

    data = pd.DataFrame(
        {
            "outlet": [f"outlet {index}" for index in range(200) for _ in range(3)],
            "score": [0.1, 0.2, 0.3] * 200,
        },
    )
    # BoxChart sizes its own width from the 200 boxes when w isn't given.
    wrapped = BoxChart(data, x="outlet", y="score", graph={"scroll_w": 800})
    (graph,) = find_all(wrapped, dcc.Graph)
    # The chart's computed width reaches WebGraph as `w`, so it's on the
    # element's style (the figure itself autosizes to fill it).
    full_width = int(graph.style["width"].removesuffix("px"))
    assert full_width > 800
    assert graph.style["minWidth"] == graph.style["width"]
    assert graph.config["responsive"] is False  # plotly mustn't shrink it back
    windows = [
        div
        for div in find_all(wrapped, html.Div)
        if style_of(div).get("overflowX") == "auto"
    ]
    assert windows and windows[0].style["maxWidth"] == "800px"


def test_charts_without_scrolling_stay_responsive():
    (graph,) = find_all(WebGraph(bar_figure()), dcc.Graph)
    assert graph.config["responsive"] is True


def test_webgraph_stamps_findings_and_the_listing_links_to_them():
    import numpy as np
    import pandas as pd
    from dash import html

    from sifti.basic import BoxChart
    from sifti.dash import FindingsList
    from sifti.findings import collect_findings, findings_of

    rng = np.random.default_rng(3)
    scores = pd.DataFrame(
        {
            "outlet": ["rt"] * 40 + ["bbc"] * 40,
            "score": np.concatenate(
                [rng.normal(-0.4, 0.2, 40), rng.normal(0, 0.2, 40)],
            ),
        },
    )
    chart_id = {"type": "regard-graph", "index": 7}  # pattern-matching id
    with collect_findings() as findings:
        wrapped = BoxChart(
            scores,
            x="outlet",
            y="score",
            significance="rest",
            graph={"id": chart_id, "title": "Regard by outlet"},
        )
    # With two outlets, each is "the rest" for the other: one comparison,
    # reported once, from the higher side.
    (finding,) = findings
    assert finding.category == "bbc" and "higher than rt's" in finding.statement
    assert finding.chart_id == chart_id and finding.anchor == "sifti-regard-graph-7"
    assert wrapped.id == "sifti-regard-graph-7"  # the panel is the link target
    assert findings_of(wrapped)[0].anchor == finding.anchor  # stamped on the figure
    listing = FindingsList(findings)
    (group,) = find_all(listing, html.Details)  # one chart: still a group
    assert group.open is False  # collapsed by default
    (summary,) = find_all(group, html.Summary)
    assert "Regard by outlet" in str(summary.children)
    assert "1 finding" in str(summary.children)  # one comparison, one finding
    (link,) = find_all(listing, html.A)
    assert link.href == "#sifti-regard-graph-7"
    assert find_all(FindingsList([]), html.A) == []  # nothing: no empty groups


def test_findings_list_groups_by_chart_or_lists_flat_and_can_scroll():
    from dataclasses import replace

    from dash import html

    from sifti.dash import FindingsList
    from sifti.findings import Finding

    def finding(category, chart, direction):
        return Finding(
            kind="box",
            category=category,
            statement=f"{category} is {direction}.",
            direction=direction,
            measure="score",
            comparison="the rest",
            test="Welch t-test",
            chart_title=chart,
            anchor=f"sifti-{chart.lower()}",
        )

    findings = [
        finding("rt", "Outlets", "lower"),
        finding("ukraine", "Concepts", "higher"),
        finding("dw", "Outlets", "higher"),
    ]
    groups = find_all(FindingsList(findings), html.Details)
    assert len(groups) == 2  # one per chart, in order of first appearance
    tallies = [str(find_all(group, html.Summary)[0].children) for group in groups]
    assert "Outlets" in tallies[0] and "2 findings" in tallies[0]
    assert "▼1" in tallies[0] and "▲1" in tallies[0]
    expanded = find_all(FindingsList(findings, collapsed=False), html.Details)
    assert all(group.open for group in expanded)
    flat = FindingsList(findings, group_by_chart=False)
    assert find_all(flat, html.Details) == []
    assert len(find_all(flat, html.A)) == 3  # each line links to its chart
    scrolling = FindingsList(findings, scroll_h=300)
    windows = [
        div
        for div in find_all(scrolling, html.Div)
        if style_of(div).get("overflowY") == "auto"
    ]
    assert windows and windows[0].style["maxHeight"] == "300px"
    untitled = replace(findings[0], chart_title=None, chart_id={"index": 2})
    (group,) = find_all(FindingsList([untitled]), html.Details)
    assert "index" in str(find_all(group, html.Summary)[0].children)  # falls back


def test_grouped_listing_follows_page_order_then_strength():
    from dash import html

    from sifti.dash import FindingsList
    from sifti.findings import Finding

    def finding(category, q_value, chart, order):
        return Finding(
            kind="box",
            category=category,
            statement=f"{category} differs.",
            direction="lower",
            measure="score",
            comparison="the rest",
            test="Welch t-test",
            q_value=q_value,
            chart_title=chart,
            anchor=f"sifti-{chart.lower()}",
            chart_order=order,
        )

    findings = [
        finding("strongest-overall", 0.0001, "Second", 1),  # second chart on page
        finding("weaker", 0.02, "First", 0),
        finding("weakest", 0.04, "First", 0),
        finding("strongest-in-first", 0.001, "First", 0),
    ]
    groups = find_all(FindingsList(findings), html.Details)
    titles = [str(find_all(group, html.Summary)[0].children) for group in groups]
    # Groups follow the page (First, then Second), not overall strength.
    assert "First" in titles[0] and "Second" in titles[1]
    statements = [
        str(div.children)
        for div in find_all(groups[0], html.Div)
        if style_of(div).get("fontSize") == "13px"
    ]
    # Within a group: strongest first.
    assert [statement.split("'")[-2] for statement in statements] == [
        "strongest-in-first differs.",
        "weaker differs.",
        "weakest differs.",
    ]


def test_panels_align_their_header_and_content_separately():
    from dash import html

    panel = Panel(
        html.Div("content"),
        title="Centered",
        description="Header only",
        align="center",
    )
    header, content = panel.children
    assert header.style["textAlign"] == "center"
    assert "alignItems" not in content.style  # content left as it was
    centered = Panel(html.Div("pie"), content_align="center")
    (content,) = centered.children
    assert (content.style["display"], content.style["alignItems"]) == (
        "flex",
        "center",
    )
    right = Panel(html.Div("x"), content_align="right")
    assert right.children[0].style["alignItems"] == "flex-end"


def test_fixed_width_charts_can_be_centered_and_others_keep_full_width():
    from sifti.tally import TallyPie

    pie = WebGraph(TallyPie({"rt": 5, "bbc": 3}), content_align="center")
    (graph,) = find_all(pie, dcc.Graph)
    assert graph.style["width"] == "120px"  # matches the pie, so it can move
    (wide,) = find_all(WebGraph(bar_figure(), content_align="center"), dcc.Graph)
    assert wide.style["width"] == "100%"  # can't shrink in a centered column


def test_panel_titles_follow_the_themes_heading_settings():
    from dataclasses import replace

    from dash import html

    from sifti.theme import LIGHT, Theme

    theme = Theme(app=replace(LIGHT, heading_weight=700, heading_size=17))
    panel = Panel(html.Div("x"), title="Coverage", theme=theme)
    titled = [
        div
        for div in find_all(panel, html.Div)
        if style_of(div).get("fontWeight") == 700
    ]
    assert titled and titled[0].style["fontSize"] == "17px"


def test_page_style_follows_the_theme():
    from sifti.dash import page_style
    from sifti.theme import DARK, Theme

    style = page_style(Theme(app=DARK))
    assert (style["background"], style["color"]) == (DARK.background, DARK.text)
    assert style["fontFamily"] == DARK.font_family


def test_css_widths_size_the_panel_and_the_graph_fills_it():
    import pandas as pd

    from sifti.timeline import TimelineHistogram

    data = pd.DataFrame(
        {"published_date": pd.to_datetime(["2026-01-01", "2026-01-09"], utc=True)},
    )
    wrapped = TimelineHistogram(data, graph={"w": "100%"})
    (graph,) = find_all(wrapped, dcc.Graph)
    assert wrapped.style["width"] == "100%"  # the panel fills its container
    assert graph.style["width"] == "100%"  # and the graph fills the panel
    assert graph.figure.layout.width is None  # the figure autosizes to fit
    pixels = TimelineHistogram(data, graph={"w": 640})
    (fixed,) = find_all(pixels, dcc.Graph)
    assert fixed.style["width"] == "640px" and "width" not in pixels.style
    papered = WebGraph(bar_figure(), w="100%", papered=True)
    assert papered.style["width"] == "calc(100% - (6px + 6px))"  # its margins
    empty = WebGraph(go.Figure(), w="100%")
    assert empty.style["width"] == "100%"  # the empty state is sized too


def test_empty_states_keep_their_message_off_the_border():
    from sifti.dash import EMPTY_MIN_HEIGHT, EmptyState

    empty = EmptyState(h=20)  # e.g. a rank chart with no rows
    assert empty.style["padding"] and empty.style["boxSizing"] == "border-box"
    assert empty.style["minHeight"] == EMPTY_MIN_HEIGHT


def test_webgraph_shows_the_omnibus_sentence_under_the_description():
    import numpy as np
    import pandas as pd

    from sifti.basic import BoxChart

    rng = np.random.default_rng(6)
    scores = pd.DataFrame(
        {
            "outlet": np.repeat(["rt", "bbc", "dw"], 30),
            "score": rng.normal(0, 0.3, 90),  # no real differences
        },
    )
    shown = BoxChart(
        scores,
        x="outlet",
        y="score",
        significance="rest",
        graph={"description": "Scores by outlet."},
    )
    text = str(shown)
    assert "Scores by outlet." in text and "between the groups" in text
    hidden = BoxChart(
        scores,
        x="outlet",
        y="score",
        significance="rest",
        graph={"show_omnibus": False},
    )
    assert "between the groups" not in str(hidden)


def test_panels_are_unframed_unless_asked():
    from dash import html

    assert "border" not in style_of(Panel(html.Div("x")))
    framed = style_of(Panel(html.Div("x"), papered=True))
    assert "border" in framed and "background" in framed


def test_graphs_can_draw_their_ids_from_next_id():
    import pandas as pd

    from sifti.basic import BarChart
    from sifti.dash import id_section

    with id_section("overview"):
        first = WebGraph(bar_figure(), id_type="chart", id_args={"panel": "counts"})
        data = pd.DataFrame({"name": ["a", "b"], "n": [1, 2]})
        second = BarChart(
            data,
            x="name",
            y="n",
            graph={"id_type": "chart", "id_args": {"panel": "more"}},
        )
    (graph,) = find_all(first, dcc.Graph)
    assert graph.id == {
        "type": "chart",
        "section": "overview",
        "index": 0,
        "panel": "counts",
    }
    (other,) = find_all(second, dcc.Graph)
    assert other.id["index"] == 1 and other.id["panel"] == "more"
    with pytest.raises(ValueError, match="not both"):
        WebGraph(bar_figure(), id="mine", id_type="chart")


def test_panels_take_mantine_style_margins():
    from dash import html

    from sifti.dash import SPACING

    style = style_of(Panel(html.Div("x"), m="md", mt=0, mx=4, me="xl"))
    assert style["marginTop"] == "0px"  # mt beats m
    assert style["marginBottom"] == f"{SPACING['md']}px"
    assert style["marginLeft"] == "4px"  # mx beats m
    assert style["marginInlineEnd"] == "32px" and "marginRight" not in style
    assert style_of(Panel(html.Div("x"), mb="1rem"))["marginBottom"] == "1rem"
    assert not any(key.startswith("margin") for key in style_of(Panel(html.Div("x"))))
    framed = style_of(Panel(html.Div("x"), papered=True, w="100%", mx="lg"))
    assert framed["width"] == "calc(100% - (20px + 20px))"  # stays inside


def test_graph_margins_go_to_the_panel():
    import pandas as pd

    from sifti.basic import BarChart

    data = pd.DataFrame({"name": ["a", "b"], "n": [1, 2]})
    wrapped = BarChart(data, x="name", y="n", graph={"mb": "md"})
    assert style_of(wrapped)["marginBottom"] == "16px"
    (graph,) = find_all(wrapped, dcc.Graph)
    assert "mb" not in vars(graph)


def test_panels_take_mantine_style_padding_from_the_themes_default():
    from dash import html

    framed = style_of(Panel(html.Div("x"), papered=True, pt=0))
    assert framed["paddingTop"] == "0px"  # just the top, removed
    assert (framed["paddingBottom"], framed["paddingLeft"]) == ("12px", "16px")
    assert style_of(Panel(html.Div("x"), p="md"))["paddingRight"] == "16px"
    assert not any(key.startswith("padding") for key in style_of(Panel(html.Div("x"))))
    logical = style_of(Panel(html.Div("x"), px="xs", pe="xl"))
    assert logical["paddingInlineEnd"] == "32px" and "paddingRight" not in logical


def test_graph_padding_goes_to_the_panel():
    import pandas as pd

    from sifti.basic import BarChart

    data = pd.DataFrame({"name": ["a", "b"], "n": [1, 2]})
    wrapped = BarChart(data, x="name", y="n", graph={"p": "xs"})
    assert style_of(wrapped)["paddingTop"] == "10px"
