"""tools/gallery_site.py, the gallery as a static site: its pages say what
the gallery's do, every link and picture it names is there, it refuses to
build with pictures missing, and the README's pictures are ones it makes.
(Taking the pictures needs a browser: tests/browser/test_gallery_shots.py.)"""

import html
import importlib.util
import re
import struct
import zlib
from pathlib import Path

import pytest

pytest.importorskip("dash_mantine_components")
pytest.importorskip("plotly")

from sifti.gallery import catalog  # noqa: E402
from sifti.gallery.catalog import CATALOG  # noqa: E402

REPO = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location(
    "gallery_site",
    REPO / "tools" / "gallery_site.py",
)
gallery_site = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(gallery_site)

LINK = re.compile(r'(?:href|src)="([^"]+)"')


def png(width, height):
    """A blank PNG of this size: all the site reads of a picture is its
    header, and that it's there."""

    def chunk(kind, data):
        body = kind + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body))

    rows = b"".join(b"\x00" + b"\xff\xff\xff" * width for _ in range(height))
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(rows))
        + chunk(b"IEND", b"")
    )


@pytest.fixture
def every_shot(tmp_path):
    """A picture for every one the site shows, each 600 x 200 pixels."""
    shots = tmp_path / "shots"
    shots.mkdir()
    for name in gallery_site.missing_shots(shots):
        (shots / name).write_bytes(png(600, 200))
    return shots


def local_links(page):
    """The site's own links and pictures a page names (not the web's)."""
    return [
        link
        for link in LINK.findall(page.read_text(encoding="utf-8"))
        if not link.startswith(("http://", "https://", "#"))
    ]


def test_every_component_has_a_page_saying_what_the_gallerys_does(tmp_path):
    index = gallery_site.build(tmp_path / "site", strict=False)
    home = index.read_text(encoding="utf-8")
    for entry in CATALOG:
        assert f'href="components/{entry.slug}.html"' in home, entry.name
        page = (index.parent / "components" / f"{entry.slug}.html").read_text(
            encoding="utf-8",
        )
        assert f"<h1>{html.escape(entry.name)}</h1>" in page
        assert f"from {entry.module} import {entry.name}" in page
        for name in entry.examples:
            shown = catalog.example(name)
            assert html.escape(shown.caption) in page, name
            assert html.escape(shown.code) in page, name  # the code, exactly
        for prop in catalog.props(entry):
            assert f"<code>{html.escape(prop.name)}</code>" in page, prop.name


def test_without_pictures_each_example_says_so_and_names_none(tmp_path):
    index = gallery_site.build(tmp_path / "site", strict=False)
    page = (index.parent / "components" / "tally-pie.html").read_text(
        encoding="utf-8",
    )
    assert "No picture yet" in page and "shots/" not in page


def test_every_link_and_picture_on_every_page_is_in_the_site(tmp_path, every_shot):
    index = gallery_site.build(tmp_path / "site", every_shot)
    pages = [index, *sorted((index.parent / "components").glob("*.html"))]
    assert len(pages) == len(CATALOG) + 1
    for page in pages:
        for link in local_links(page):
            assert (page.parent / link).resolve().is_file(), f"{page.name}: {link}"


def test_each_example_is_pictured_in_both_themes_at_its_on_screen_size(
    tmp_path,
    every_shot,
):
    index = gallery_site.build(tmp_path / "site", every_shot)
    page = (index.parent / "components" / "tally-pie.html").read_text(
        encoding="utf-8",
    )
    for theme in gallery_site.THEMES:
        picture = gallery_site.shot_name("tally_pie_basic", theme)
        found = re.search(
            rf'<img class="shot-{theme}" src="../shots/{picture}"[^>]*>',
            page,
        )
        assert found, theme
        # Taken at twice the pixels, shown at the size it was on screen, its
        # size given so the page is laid out before the picture arrives.
        assert f'width="{600 // gallery_site.SCALE}"' in found.group(0)
        assert f'height="{200 // gallery_site.SCALE}"' in found.group(0)
    home = (index.parent / "index.html").read_text(encoding="utf-8")
    card = gallery_site.thumb_name("tally_pie_basic", "light")
    # The home page's cards use the small pictures, shown at their own size.
    assert f'src="shots/{card}"' in home
    assert gallery_site.shot_name("tally_pie_basic", "light") not in home


def test_the_site_refuses_to_build_with_pictures_missing_naming_them(
    tmp_path,
    every_shot,
):
    (every_shot / gallery_site.shot_name("tally_pie_basic", "dark")).unlink()
    with pytest.raises(SystemExit, match="tally_pie_basic-dark.png"):
        gallery_site.build(tmp_path / "site", every_shot)


def test_every_example_and_the_showcase_page_are_photographed():
    wanted = gallery_site.missing_shots(Path("/nonexistent"))
    assert len(wanted) == len(set(wanted))  # each once, though pages share
    for entry in CATALOG:
        for name in entry.examples:
            for theme in gallery_site.THEMES:
                assert gallery_site.shot_name(name, theme) in wanted
    assert gallery_site.SHOWCASE in {entry.slug for entry in CATALOG}
    for theme in gallery_site.THEMES:
        assert gallery_site.page_shot_name(gallery_site.SHOWCASE, theme) in wanted
        for entry in CATALOG:
            assert gallery_site.thumb_name(entry.examples[0], theme) in wanted


def test_the_readmes_gallery_pictures_are_ones_the_site_publishes():
    readme = (REPO / "README.md").read_text(encoding="utf-8")
    assert gallery_site.SITE_URL in readme
    for theme in gallery_site.THEMES:
        picture = gallery_site.page_shot_name(gallery_site.SHOWCASE, theme)
        assert gallery_site.site_shot_url(picture) in readme, theme


def test_the_pages_workflow_builds_the_site_on_each_version_tag():
    workflow = (REPO / ".github" / "workflows" / "pages.yml").read_text(
        encoding="utf-8",
    )
    assert re.search(r"tags:\s*\[\s*\"v\*\"\s*\]", workflow)
    assert "poetry run poe site-render" in workflow  # every picture taken
    assert "path: site" in workflow  # where `poe site-render` writes
