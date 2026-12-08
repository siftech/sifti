"""sifti works on its own: every module imports, and the parts most likely to
lean on a domain library (catalogs, translations, poles, theme colors) work,
with no domain library installed. Run with only sifti on the path."""

import importlib
from pathlib import Path

import pytest

SOURCE = Path(__file__).resolve().parents[1] / "src" / "sifti"


def test_every_module_imports_without_a_domain_library():
    pytest.importorskip("dash")
    for path in sorted(SOURCE.glob("*.py")):
        if path.stem != "__init__":
            importlib.import_module(f"sifti.{path.stem}")


def test_translations_come_from_siftis_own_catalogs():
    from sifti.i18n import catalog, tr, use_locale

    assert catalog("es")  # shipped inside sifti
    with use_locale("es"):
        assert tr("Send") == "Enviar"


def test_poles_are_whatever_a_domain_registers():
    from sifti import poles
    from sifti.theme import current_theme

    saved = poles.pole_axes()
    try:
        poles.register_poles({"market": ("bearish", "bullish")})
        theme = current_theme()
        assert theme.pole_color("bearish") == theme.data.negative
        assert theme.pole_color("bullish") == theme.data.positive
        assert "bullish" in poles.all_poles()
        assert poles.count_column("bullish") == "n_bullish"
        with pytest.raises(KeyError, match="register it"):
            theme.pole_color("sideways")
        with pytest.raises(TypeError, match="negative, positive"):
            poles.register_poles({"broken": ("only one",)})
    finally:
        poles._axes.clear()
        poles._axes.update(saved)


def test_brand_colors_match_their_rgb_definitions():
    from sifti import brand

    rgb = {
        brand.SIFT_PURPLE: (160, 0, 170),
        brand.SIFT_LIGHT_PURPLE: (200, 100, 215),
        brand.SIFT_TEAL: (70, 160, 160),
        brand.SIFT_DARK: (18, 52, 54),
        brand.SIFT_LIGHT: (132, 200, 218),
    }
    for hex_color, (red, green, blue) in rgb.items():
        assert hex_color == f"#{red:02x}{green:02x}{blue:02x}"
    assert set(brand.BRAND_COLORS.values()) == set(rgb)


def test_domains_bring_their_own_vocabulary():
    from sifti import i18n

    with i18n.use_locale("es"):
        assert i18n.tr("reply") == "reply"  # a domain's word: not sifti's to translate
    assert "reply" not in i18n.catalog("es")
    # A domain registers its own: a package shipping locales/<locale>.json.
    sources = list(i18n._sources)
    try:
        i18n.register_catalogs("a_domain_without_catalogs")  # tolerated: none ship
        with i18n.use_locale("es"):
            assert i18n.tr("Send") == "Enviar"  # sifti's still read
    finally:
        i18n._sources[:] = sources
        i18n._loaded.clear()
        i18n._shipped_catalogs.clear()


def test_the_version_can_stamp_dash_asset_urls():
    import sifti

    # Dash stamps sifti.css and sifti.js URLs with the version: no "+" there,
    # including the fallback used when running from a source tree.
    assert "+" not in sifti.__version__
    assert {entry["namespace"] for entry in sifti._css_dist + sifti._js_dist} == {
        "sifti",
    }
