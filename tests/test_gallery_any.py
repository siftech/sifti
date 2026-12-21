"""Any library's gallery, not just sifti's: a toy library, written to a
temporary folder, with its own component, examples, and Gallery, gets the
gallery's pages, props, site, and checks, with nothing of sifti's own
catalog in them."""

import json
import re
import sys
import textwrap

import pytest

pytest.importorskip("dash_mantine_components")

from sifti.gallery import Gallery, load_gallery, pages  # noqa: E402
from sifti.gallery import site as gallery_site  # noqa: E402

TOY = '''
    """toylib's gallery: a library built on sifti, with one component."""

    from sifti.dash import Panel
    from sifti.gallery import Entry, Gallery


    def Widget(data, wobble=1, title="A widget"):
        """A widget. Arguments: data: the rows to show; title: its heading."""
        return Panel(str(len(data)), title=title)


    GALLERY = Gallery(
        ref="toylib_gallery:GALLERY",
        name="toylib",
        title="toylib gallery",
        entries=(
            Entry(
                "widget",
                "Widget",
                "Widgets",
                "Shows how many rows there are.",
                "toylib_gallery.Widget",
                ("widget_basic",),
                guide="WIDGETS.md#widgets",
            ),
        ),
        categories=("Widgets",),
        examples="toylib_gallery.examples",
        intro="A toy library's gallery.",
        links=(("Repository", "https://example.org/toylib"),),
        docs="https://example.org/toylib/docs/",
        run="pip install toylib, then python -m toylib.gallery",
        license="MIT, Toy Makers.",
    )
'''

EXAMPLE = '''
    """Three rows, counted."""

    from toylib_gallery import Widget


    def example():
        return Widget([1, 2, 3], title="Counted")
'''


@pytest.fixture
def toy(tmp_path):
    """The toy library's gallery, importable as toylib_gallery for the test."""
    package = tmp_path / "toylib_gallery"
    (package / "examples").mkdir(parents=True)
    (package / "__init__.py").write_text(textwrap.dedent(TOY))
    (package / "examples" / "__init__.py").write_text("")
    (package / "examples" / "widget_basic.py").write_text(textwrap.dedent(EXAMPLE))
    sys.path.insert(0, str(tmp_path))
    try:
        yield load_gallery("toylib_gallery:GALLERY")
    finally:
        sys.path.remove(str(tmp_path))
        for name in [name for name in sys.modules if name.startswith("toylib_gallery")]:
            del sys.modules[name]


def text_of(component):
    """Everything a component tree says, as one string."""
    return json.dumps(
        component.to_plotly_json(),
        default=lambda value: (
            value.to_plotly_json() if hasattr(value, "to_plotly_json") else str(value)
        ),
    )


def test_a_gallery_is_found_by_its_name_and_a_wrong_name_says_so(toy):
    assert isinstance(toy, Gallery) and toy.name == "toylib"
    with pytest.raises(ValueError, match="module:NAME"):
        load_gallery("toylib_gallery")
    with pytest.raises(TypeError, match="not a Gallery"):
        load_gallery("sifti.gallery.catalog:CATEGORIES")


def test_its_pages_are_its_own(toy):
    home = text_of(pages.page_for("/", toy))
    assert "toylib" in home and "A toy library's gallery." in home
    assert "Widget" in home and "TallyPie" not in home  # none of sifti's
    assert "https://example.org/toylib" in home
    page = text_of(pages.page_for("/components/widget", toy))
    assert "Three rows, counted." in page  # its example's caption
    assert "from toylib_gallery import Widget" in page
    assert "https://example.org/toylib/docs/WIDGETS.md#widgets" in page
    assert "Not found" in text_of(pages.page_for("/components/tally-pie", toy))
    assert toy.sections() == [
        ("Widgets", [{"label": "Widget", "href": "/components/widget"}])
    ]


def test_its_props_come_from_its_docstrings_and_undescribed_ones_are_named(toy):
    (entry,) = toy.entries
    described = {prop.name: prop.description for prop in toy.props(entry)}
    assert described["data"] == "the rows to show"
    assert described["title"] == "its heading"
    assert toy.undescribed() == ["Widget.wobble"]  # for the library's own test


def test_its_site_is_its_own_and_every_link_is_there(toy, tmp_path):
    index = gallery_site.build(tmp_path / "site", gallery=toy, strict=False)
    home = index.read_text(encoding="utf-8")
    assert "<title>toylib gallery</title>" in home
    assert "<strong>toylib</strong>" in home  # no logos: its name
    assert 'href="https://example.org/toylib"' in home
    assert "siftech" not in home and "sifti 0" not in home
    assert "pip install toylib" in home and "MIT, Toy Makers." in home
    page = index.parent / "components" / "widget.html"
    assert "Three rows, counted." in page.read_text(encoding="utf-8")
    for each in (index, page):
        for link in re.findall(r'(?:href|src)="([^"]+)"', each.read_text("utf-8")):
            if not link.startswith(("http://", "https://", "#")):
                assert (each.parent / link).resolve().is_file(), link
    assert gallery_site.missing_shots(toy, tmp_path) == [
        "widget_basic-light.png",
        "widget_basic-dark.png",
        "widget_basic-light-card.png",
        "widget_basic-dark-card.png",
    ]  # no showcase: no whole page pictured


def test_the_app_serves_the_gallery_its_settings_name(toy, monkeypatch):
    pytest.importorskip("pydantic_settings")
    from sifti.gallery import app

    assert app.GallerySettings().gallery == "sifti.gallery.catalog:SIFTI"
    monkeypatch.setenv("SIFTI_GALLERY_GALLERY", "toylib_gallery:GALLERY")
    assert load_gallery(app.GallerySettings().gallery) is toy
    bar = text_of(app.layout(toy))
    assert "toylib" in bar and "Widget" in bar


def test_a_librarys_own_command_serves_its_gallery_unless_told_otherwise(
    toy,
    monkeypatch,
):
    """python -m toylib.gallery is main("toylib_gallery:GALLERY"): its own,
    unless the command line (or the environment) names another."""
    pytest.importorskip("pydantic_settings")
    from sifti.gallery import app

    monkeypatch.delenv("SIFTI_GALLERY_GALLERY", raising=False)
    monkeypatch.setattr(sys, "argv", ["toylib.gallery"])
    chosen = app.chosen_settings("toylib_gallery:GALLERY")
    assert chosen.gallery == "toylib_gallery:GALLERY"
    monkeypatch.setattr(
        sys,
        "argv",
        ["toylib.gallery", "--gallery", "sifti.gallery.catalog:SIFTI"],
    )
    assert app.chosen_settings("toylib_gallery:GALLERY").gallery == (
        "sifti.gallery.catalog:SIFTI"
    )


def test_the_gallery_is_quiet_by_default_and_says_where_it_is(toy):
    """uvicorn logs every request at "info", and a gallery page makes dozens:
    the gallery logs warnings only, and says its own address instead."""
    pytest.importorskip("pydantic_settings")
    from sifti.gallery import app

    settings = app.GallerySettings()
    assert settings.log_level == "warning"
    said = app.running_message(settings, toy)
    assert said.startswith("toylib gallery: http://localhost:8060")
    assert "--log-level info" in said
    louder = settings.model_copy(update={"log_level": "info"})
    assert app.running_message(louder, toy) == "toylib gallery: http://localhost:8060"
