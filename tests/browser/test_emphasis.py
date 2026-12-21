"""Emphasis on hover (sifti.style.set_emphasis, in sifti.js), on a real
Plotly chart: the gallery's DriftChart. Hovering a ribbon, its legend entry,
or its right-edge label fades every other ribbon (its traces, legend entry,
and labels) to a fifth; the chart's frame (the poles, the strip) stays; the
mouse leaving puts everything back."""

import time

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

    # Room for the whole chart, strip and legend included: the mouse can only
    # reach what's inside the window.
    page.set_viewport_size({"width": 1280, "height": 1000})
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


def mismatches(page, group):
    """How the page differs from `group` emphasized (None: none faded)."""
    found = []
    for each, faded in faded_groups(page).items():
        wanted = {each is not None and group is not None and each != group}
        if faded != wanted:
            found.append((each, sorted(faded)))
    return found


def assert_emphasized(page, group, within=2.0):
    """`group` emphasized (the frame never faded), allowing a moment for a
    redraw: Plotly can redraw a chart as it's hovered (Dash setting its
    hoverData), and sifti.js reapplies the emphasis after each redraw."""
    deadline = time.monotonic() + within
    while mismatches(page, group) and time.monotonic() < deadline:
        page.wait_for_timeout(100)
    wrong = mismatches(page, group)
    if wrong:
        # Say what sifti.js saw: whether it listened to the chart's hover
        # events, and which group it thinks is hovered.
        seen = page.evaluate(
            """() => {
                const graph = document.querySelector('.js-plotly-plot');
                return {heard: !!graph._siftiEmphasisHeard,
                        emphasized: graph._siftiEmphasized === undefined
                            ? 'never set' : graph._siftiEmphasized};
            }""",
        )
        raise AssertionError(
            f"wanted {group!r} emphasized; differing (group, faded): {wrong}; "
            f"sifti.js: {seen}",
        )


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


# Where on the screen a point of a ribbon's center line is drawn, from
# Plotly's own axes: the middle of a ribbon's hover line (its center).
POINT_ON_A_RIBBON = """(nth) => {
    const graph = document.querySelector('.js-plotly-plot');
    const layout = graph._fullLayout;
    const lines = graph.data.filter(
        (trace) => trace.legendgroup && trace.hoverinfo === 'text');
    const trace = lines[nth % lines.length];
    let index = Math.floor(trace.y.length / 2);
    while (trace.y[index] === null && index < trace.y.length - 1) index++;
    const box = graph.getBoundingClientRect();
    return {
        x: box.left + layout.xaxis._offset + layout.xaxis.d2p(trace.x[index]),
        y: box.top + layout.yaxis._offset + layout.yaxis.d2p(trace.y[index]),
    };
}"""

# The group of the trace Plotly reports hovered, or null.
HOVERED = """() => {
    const hovered = document.querySelector('.js-plotly-plot')._hoverdata || [];
    const point = hovered[0];
    return (point && point.data && point.data.legendgroup) || null;
}"""


def test_hovering_a_ribbon_fades_the_others_and_leaving_restores_them(drift):
    """The mouse over a ribbon, as a person moves it: Plotly reports the
    hover (plotly_hover), and the mouse leaving the chart unhovers it."""
    group = None
    for nth in range(4):  # a point Plotly gives to a ribbon, not a pole
        spot = drift.evaluate(POINT_ON_A_RIBBON, nth)
        drift.mouse.move(spot["x"] - 1, spot["y"])
        drift.mouse.move(spot["x"], spot["y"])
        drift.wait_for_timeout(150)
        group = drift.evaluate(HOVERED)
        if group:
            break
    assert group, "Plotly reported no ribbon hovered at any of the points tried"
    assert_emphasized(drift, group)
    drift.mouse.move(2, 2)  # off the chart: Plotly unhovers
    assert_emphasized(drift, None)


# Each named label's group and whether it's shown: [[group, shown], ...].
LABELS_SHOWN = """() => {
    const graph = document.querySelector('.js-plotly-plot');
    const notes = graph.layout.annotations || [];
    return [...graph.querySelectorAll('.annotation')]
        .map((element) => [notes[Number(element.getAttribute('data-index'))],
                           getComputedStyle(element).display !== 'none'])
        .filter(([note]) => note && note.name)
        .map(([note, shown]) => [note.name, shown]);
}"""


def test_a_ribbon_hidden_from_the_legend_takes_its_labels_with_it(drift):
    """Clicking a legend entry hides its ribbon (Plotly's own) and, with it,
    the ribbon's right-edge label or peak key; clicking again brings both
    back."""
    entry = drift.locator(".legend .traces").nth(0)
    group = drift.evaluate(
        "() => document.querySelectorAll('.legend .traces')[0].__data__[0].trace.legendgroup",
    )
    assert all(shown for _, shown in drift.evaluate(LABELS_SHOWN))
    entry.click()
    drift.wait_for_function(
        """(group) => document.querySelector('.js-plotly-plot').data
            .filter((trace) => trace.legendgroup === group)
            .every((trace) => trace.visible === 'legendonly')""",
        arg=group,
    )
    labels = drift.evaluate(LABELS_SHOWN)
    assert any(name == group for name, _ in labels)  # it has a label to hide
    for name, shown in labels:
        assert shown == (name != group), (name, shown)
    entry.click()
    drift.wait_for_function(
        """() => [...document.querySelectorAll('.js-plotly-plot .annotation')]
            .every((element) => getComputedStyle(element).display !== 'none')""",
    )
