"""The gallery site's pictures, taken as the Pages workflow takes them: the
gallery started as people start it, one component's page opened in each
theme, and its demo photographed."""

import importlib.util
from pathlib import Path

import pytest

pytest.importorskip("pydantic_settings")
pytest.importorskip("uvicorn")

REPO = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location(
    "gallery_site",
    REPO / "tools" / "gallery_site.py",
)
gallery_site = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(gallery_site)


def test_a_components_demo_is_photographed_in_each_theme(browser, tmp_path):
    # The fixture's browser: Playwright allows one synchronous session per
    # thread, and the fixture's is open.
    written = gallery_site.shoot(tmp_path, only=["tally-pie"], browser=browser)
    light, dark = (
        tmp_path / gallery_site.shot_name("tally_pie_basic", theme)
        for theme in gallery_site.THEMES
    )
    cards = {
        tmp_path / gallery_site.thumb_name("tally_pie_basic", theme)
        for theme in gallery_site.THEMES
    }
    assert set(written) == {light, dark} | cards
    # Pictures, drawn (not blank), and different in each theme.
    for picture in (light, dark):
        assert picture.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
        assert gallery_site._size(picture)[0] > 100
    assert light.read_bytes() != dark.read_bytes()
    # The card is the same picture at a quarter of the pixels.
    card = tmp_path / gallery_site.thumb_name("tally_pie_basic", "light")
    assert gallery_site._size(card, 1) == gallery_site._size(light)
