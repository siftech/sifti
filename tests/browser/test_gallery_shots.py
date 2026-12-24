"""The gallery site's pictures, taken as the Pages workflow takes them: the
gallery started as people start it, components' pages opened in each
theme, and their demos photographed.

One test, one gallery: starting it (a Python of its own importing Dash,
Plotly, and Mantine) was half of each of the two tests this used to be, and
5 s apiece made them the suite's slowest by far. Both ways of taking
pictures still run against it: one page at a time in the fixture's
browser, and several photographers at once.
"""

import pytest

pytest.importorskip("pydantic_settings")
pytest.importorskip("uvicorn")

from sifti.gallery import site as gallery_site  # noqa: E402
from sifti.gallery.core import load_gallery  # noqa: E402


def test_demos_are_photographed_in_each_theme_alone_or_at_once(browser, tmp_path):
    gallery = load_gallery(gallery_site.SIFTI_GALLERY)
    with gallery_site.running_gallery(gallery) as address:
        # In the fixture's browser: Playwright allows one synchronous session
        # per thread, and the fixture's is open, so it's passed in.
        alone = gallery_site.shoot(
            tmp_path / "alone",
            address=address,
            only=["tally-pie"],
            browser=browser,
        )
        # Several photographers, each a Chromium in a thread of its own
        # (they start their own sessions), sharing the jobs.
        together = gallery_site.shoot(
            tmp_path / "together",
            address=address,
            only=["bar-chart"],
            workers=2,
        )

    # Alone: a picture and a card per theme, drawn, different in each theme.
    shots = tmp_path / "alone"
    light, dark = (
        shots / gallery_site.shot_name("tally_pie_basic", theme)
        for theme in gallery_site.THEMES
    )
    cards = {
        shots / gallery_site.thumb_name("tally_pie_basic", theme)
        for theme in gallery_site.THEMES
    }
    assert set(alone) == {light, dark} | cards
    for picture in (light, dark):
        assert picture.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
        assert gallery_site._size(picture)[0] > 100
    assert light.read_bytes() != dark.read_bytes()
    # The card is the same picture at a quarter of the pixels.
    card = shots / gallery_site.thumb_name("tally_pie_basic", "light")
    assert gallery_site._size(card, 1) == gallery_site._size(light)

    # At once: every picture taken, none twice (the card only for the
    # component's first example).
    shots = tmp_path / "together"
    expected = {
        shots / gallery_site.shot_name(name, theme)
        for name in ("bar_chart_grouped", "bar_chart_horizontal")
        for theme in gallery_site.THEMES
    } | {
        shots / gallery_site.thumb_name("bar_chart_grouped", theme)
        for theme in gallery_site.THEMES
    }
    assert sorted(together) == sorted(expected)  # each once
    assert all(picture.is_file() for picture in expected)
