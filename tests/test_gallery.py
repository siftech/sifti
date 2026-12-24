"""sifti's gallery: every entry's page draws, every example runs, and what
each page shows (code, props) is what the component is."""

import pytest

pytest.importorskip("dash_mantine_components")
pytest.importorskip("plotly")

from sifti.gallery import catalog, pages  # noqa: E402
from sifti.gallery.catalog import CATALOG, CATEGORIES  # noqa: E402


def text_of(component):
    """Every string in a component tree, joined (what a reader would see)."""
    if isinstance(component, str):
        return component
    if isinstance(component, (list, tuple)):
        return " ".join(text_of(each) for each in component)
    if not hasattr(component, "to_plotly_json"):
        return ""
    props = component.to_plotly_json().get("props", {})
    return " ".join(text_of(value) for value in props.values())


def test_every_entry_is_in_a_category_and_imports():
    slugs = [entry.slug for entry in CATALOG]
    assert len(slugs) == len(set(slugs))  # one page each
    for entry in CATALOG:
        assert entry.category in CATEGORIES, entry.name
        assert entry.component().__name__ == entry.name  # the target is real
        assert entry.examples, f"{entry.name} has no example"


@pytest.mark.parametrize(
    "name",
    sorted({name for entry in CATALOG for name in entry.examples}),
)
def test_every_example_shows_its_own_code(name):
    """What each example says and shows; whether it draws is the page
    test's, below, which draws it as the gallery does (here as well, every
    example was drawn twice: a quarter of the suite's time was the
    gallery's)."""
    shown = catalog.example(name)
    assert shown.caption and not shown.caption.startswith('"')
    assert '"""' not in shown.code.split("\n")[0]  # the caption isn't repeated
    assert "def example():" in shown.code


def pieces_of(component):
    """A component tree's components, the tree's root first."""
    if isinstance(component, (list, tuple)):
        for each in component:
            yield from pieces_of(each)
        return
    if not hasattr(component, "to_plotly_json"):
        return
    yield component
    yield from pieces_of(list(component.to_plotly_json().get("props", {}).values()))


def find_id(component, wanted):
    """The component in a tree with id `wanted`, or None."""
    if isinstance(component, (list, tuple)):
        return next(
            (found for each in component if (found := find_id(each, wanted))),
            None,
        )
    if not hasattr(component, "to_plotly_json"):
        return None
    props = component.to_plotly_json().get("props", {})
    if props.get("id") == wanted:
        return component
    return find_id(list(props.values()), wanted)


@pytest.mark.parametrize("entry", CATALOG, ids=lambda entry: entry.slug)
def test_every_entry_page_draws_each_example(entry):
    """Each example drawn once, as the gallery draws it: on its page, which
    shows a failing example's error in its place rather than failing."""
    page = pages.page_for(entry.href)
    seen = text_of(page)
    assert entry.name in seen and f"from {entry.module} import {entry.name}" in seen
    failures = [
        str(alert.children)
        for alert in pieces_of(page)
        if getattr(alert, "title", None) == "This example failed"
    ]
    assert failures == [], f"examples on {entry.slug}'s page failed: {failures}"
    for name in entry.examples:
        demo = find_id(page, f"gallery-demo-{name}")
        assert demo is not None and demo.children is not None, name  # it drew
        # Just the demo, for the site's pictures: no tabs, no padding.
        assert "style" not in demo.to_plotly_json()["props"], name


def test_props_come_from_the_signature_and_what_the_docstring_says():
    drift = next(entry for entry in CATALOG if entry.name == "DriftChart")
    found = {prop.name: prop for prop in catalog.props(drift)}
    assert found["days"].default == "required"
    assert found["measure"].default == "'proportion'"
    assert found["top_label"].description.startswith("the poles' names")
    assert "**style" in found  # the rest, as the signature has it


def test_shared_arguments_are_described_where_a_docstring_is_silent():
    bar = next(entry for entry in CATALOG if entry.name == "BarChart")
    found = {prop.name: prop.description for prop in catalog.props(bar)}
    assert found["max_label_chars"].startswith("shortens the drawn category labels")
    assert found["**style"].startswith("sifti's style options")
    # A component's own description comes first: DriftChart says what
    # its measure is.
    drift = next(entry for entry in CATALOG if entry.name == "DriftChart")
    measure = {prop.name: prop.description for prop in catalog.props(drift)}
    assert "proportion" in measure["measure"]


def test_the_docstring_reader_finds_shared_and_single_clauses():
    docstring = (
        "Draws a thing. top, bottom: the ends; color: its ink. "
        "width: how wide it is."
    )
    assert catalog._described("bottom", docstring) == "the ends"
    assert catalog._described("color", docstring) == "its ink"
    assert catalog._described("width", docstring) == "how wide it is"
    assert catalog._described("height", docstring) == ""
    prose = (
        "The brand (`logo`, an image's address, and `brand`, text); `left`, its pieces."
    )
    assert catalog._described("logo", prose) == "an image's address"
    assert catalog._described("brand", prose) == "text"
    assert catalog._described("left", prose) == "its pieces"
    stated = "Axis titles are hidden. `plotly_options` is passed straight on."
    assert catalog._described("plotly_options", stated) == "passed straight on"


def test_the_docstring_reader_takes_lists_and_bullets_but_not_prose():
    """Descriptions start where a docstring describes an argument; the same
    shapes elsewhere are about something else. (0.41.0 described TallyPie's
    `data` as "the slice label", from "Click data: the slice label".)"""
    described = catalog._described
    bullets = (
        "Draws a grid. * before / after: things at either end. "
        "* pagination and page_size: pages of rows."
    )
    assert described("after", bullets) == "things at either end"
    assert described("page_size", bullets) == "pages of rows"
    listed = "then `left`, the app's pieces; then `right`, at the far end."
    assert described("right", listed) == "at the far end"
    closing = 'The label. ("percent" is a form.) number: how it reads.'
    assert described("number", closing) == "how it reads"
    # Prose with the same shapes describes something else.
    for name, prose in (
        ("data", "Hover keeps the text. Click data: the slice label."),
        ("name", "side_payload={name: ..., other: ...} gives each a payload."),
        ("theme", "scale: color stops (sifti.theme: DEFAULT_SCALE, ...)."),
        ("data", "value: with `data`, the column whose values are counted."),
        ("width", "It scrolls on its own, at `width`, beside the content."),
        ("number", 'and "full" (the name and the number: for large rings).'),
    ):
        assert described(name, prose) == "", prose


def test_home_lists_every_component_and_other_paths_are_not_found():
    home = text_of(pages.page_for("/"))
    assert all(entry.name in home for entry in CATALOG)
    assert "Not found" in text_of(pages.page_for("/components/nothing"))
    assert catalog.entry_at("/components/grid/").name == "Grid"  # a trailing /


def test_the_side_navigation_has_every_entry_under_its_category():
    sections = dict(catalog.sections())
    assert list(sections) == list(CATEGORIES)
    linked = {link["href"] for links in sections.values() for link in links}
    assert linked == {entry.href for entry in CATALOG}


def test_the_gallery_is_ready_for_sifti(monkeypatch):
    pytest.importorskip("flask")
    # React 19, as mount_dash chooses for Mantine 3: the stand-in app below
    # chooses none, and Dash's own is whatever an earlier test left.
    monkeypatch.setenv("REACT_VERSION", "19.2.4")
    pytest.importorskip("pydantic_settings")
    import dash_mantine_components as dmc

    from sifti.check import check_app
    from sifti.gallery import app as gallery
    from sifti.gallery.catalog import SIFTI
    from sifti.server import provided
    from test_check import FakeDash, set_up

    checked = set_up(FakeDash(provided(dmc, lambda: gallery.layout(SIFTI))))
    assert [str(problem) for problem in check_app(checked)] == []


def test_the_bar_shows_the_logo_and_a_light_and_dark_toggle(tmp_path):
    """The bar is dark: its logo is the gallery's dark one, inlined, in place
    of the name (the logo is the name); the four-theme chooser made the bar
    four lines tall, so two themes and one toggle, as the site has."""
    pytest.importorskip("pydantic_settings")
    import base64
    from dataclasses import replace

    from sifti.gallery import app as gallery
    from sifti.gallery.catalog import SIFTI

    def bar_of(chosen):
        (bar,) = [
            piece
            for piece in walk(gallery.layout(chosen))
            if type(piece).__name__ == "Header"
        ]
        return bar

    bar = bar_of(SIFTI)
    pieces = list(walk(bar))
    kinds = [type(piece).__name__ for piece in pieces]
    assert "ActionIcon" in kinds and "RadioGroup" not in kinds  # the toggle
    (image,) = [piece for piece in pieces if type(piece).__name__ == "Img"]
    assert image.src.startswith("data:image/svg+xml;base64,")
    assert (
        base64.b64decode(image.src.split(",", 1)[1]) == SIFTI.logos["dark"].read_bytes()
    )
    assert image.alt == "sifti"
    assert not [
        piece
        for piece in pieces
        if getattr(piece, "className", "") == "sifti-bar-brand-name"
    ]
    # Without a logo file (a library without one, or not in a checkout),
    # the name, as before.
    plain = replace(SIFTI, logos={"dark": tmp_path / "missing.svg"})
    names = [
        piece.children
        for piece in walk(bar_of(plain))
        if getattr(piece, "className", "") == "sifti-bar-brand-name"
    ]
    assert names == ["sifti"]


def walk(component):
    """A component and everything inside it, children and component props."""
    yield component
    props = (
        component.to_plotly_json().get("props", {})
        if hasattr(component, "to_plotly_json")
        else {}
    )
    for value in props.values():
        for each in value if isinstance(value, (list, tuple)) else [value]:
            if hasattr(each, "to_plotly_json"):
                yield from walk(each)


def test_examples_with_callbacks_bring_their_own_sets_for_the_gallery():
    sets = catalog.example_callbacks()
    names = {each.name for each in sets}
    assert {"notifications example", "progress example"} <= names
    # The progress example's callback runs in the background.
    progress = next(each for each in sets if each.name == "progress example")
    assert progress.background


def test_every_argument_of_every_component_is_described():
    """A component gaining an argument describes it ("name: what it is", in
    its docstring's Arguments), or the gallery's props table has a hole."""
    from sifti.gallery.catalog import SIFTI

    assert SIFTI.undescribed() == []
