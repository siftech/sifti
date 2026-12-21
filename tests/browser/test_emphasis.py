"""Emphasis on hover (sifti.style.set_emphasis, in sifti.js), on a real
Plotly chart: the gallery's DriftChart. Hovering a ribbon, its legend entry,
or its right-edge label fades every other ribbon (its traces, legend entry,
and labels) to a fifth; the chart's frame (the poles, the strip) stays; the
mouse leaving puts everything back."""

import pytest

pytest.importorskip("plotly")

from dash import html  # noqa: E402

FADE = 0.2

# Each drawn ribbon element's group and opacity, read as sifti.js reads them
# (Plotly's data bindings, and each label's annotation name).
STATE = """() => {
    const graph = document.querySelector('.js-plotly-plot');
    const notes = graph.layout.annotations || [];
    const groupOf = (element) => {
        const datum = element.__data__;
        const trace = datum && datum[0] && datum[0].trace;
        return trace && trace.legendgroup;
    };
    const seen = [];
    graph.querySelectorAll('.trace, .legend .traces').forEach((element) => {
        seen.push({group: groupOf(element) || null,
                   kind: element.matches('.legend .traces') ? 'entry' : 'trace',
                   opacity: getComputedStyle(element).opacity});
    });
    graph.querySelectorAll('.annotation').forEach((element) => {
        const note = notes[Number(element.getAttribute('data-index'))];
        seen.push({group: (note && note.name) || null, kind: 'label',
                   opacity: getComputedStyle(element).opacity});
    });
    return seen;
}"""


@pytest.fixture
def drift(serve, page):
    """The gallery's drift chart, drawn; returns the page."""
    from sifti.gallery.catalog import example

    page.goto(
        serve(html.Div(example("drift_chart_basic").draw(), style={"width": "1100px"}))
    )
    page.wait_for_selector(".js-plotly-plot .main-svg")
    page.wait_for_selector(".legend .traces")
    return page


def faded_groups(page):
    """Each ribbon group's elements, by whether they're faded: {group:
    {faded, ...}}; the frame (no group) separately, under None."""
    groups = {}
    for element in page.evaluate(STATE):
        faded = abs(float(element["opacity"]) - FADE) < 0.05
        groups.setdefault(element["group"], set()).add(faded)
    return groups


def assert_emphasized(page, group):
    groups = faded_groups(page)
    assert groups.get(None, {False}) == {False}  # the frame never fades
    for each, faded in groups.items():
        if each is None:
            continue
        assert faded == {group is not None and each != group}, (each, faded)


def ribbon_groups(page):
    return sorted(group for group in faded_groups(page) if group)


def test_hovering_a_legend_entry_fades_the_other_ribbons(drift):
    groups = ribbon_groups(drift)
    assert len(groups) >= 2
    assert_emphasized(drift, None)
    drift.locator(".legend .traces").nth(1).hover()
    hovered = drift.evaluate(
        "() => document.querySelectorAll('.legend .traces')[1].__data__[0].trace.legendgroup",
    )
    assert_emphasized(drift, hovered)
    drift.mouse.move(2, 2)  # away from the chart
    assert_emphasized(drift, None)


def test_hovering_a_right_edge_label_fades_the_other_ribbons(drift):
    index, group = drift.evaluate(
        """() => {
            const notes = document.querySelector('.js-plotly-plot').layout.annotations;
            const index = notes.findIndex((note) => note.name && note.xanchor === 'left');
            return [index, notes[index].name];
        }""",
    )
    drift.locator(f".annotation[data-index='{index}']").hover()
    assert_emphasized(drift, group)
    drift.mouse.move(2, 2)
    assert_emphasized(drift, None)


def test_hovering_a_ribbon_fades_the_others_and_leaving_restores_them(drift):
    # Plotly's own hover, on a point of a ribbon's hover line, as the mouse
    # over the ribbon would: it reports plotly_hover, then plotly_unhover.
    group = drift.evaluate(
        """() => {
            const graph = document.querySelector('.js-plotly-plot');
            graph.dispatchEvent(new MouseEvent('mouseover', {bubbles: true}));
            const index = graph.data.findIndex(
                (trace) => trace.legendgroup && trace.hoverinfo === 'text');
            const point = graph.data[index].y.findIndex((y) => y !== null);
            Plotly.Fx.hover(graph, [{curveNumber: index, pointNumber: point}]);
            return graph.data[index].legendgroup;
        }""",
    )
    assert_emphasized(drift, group)
    drift.evaluate("() => Plotly.Fx.unhover(document.querySelector('.js-plotly-plot'))")
    assert_emphasized(drift, None)
