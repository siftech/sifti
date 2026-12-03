"""sifti serves its own stylesheet and script to Dash apps."""

import re
from importlib import resources

import pytest


def test_the_assets_ship_inside_the_package():
    import sifti

    package = resources.files("sifti")
    css = package.joinpath(sifti._css_dist[0]["relative_package_path"])
    script = package.joinpath(sifti._js_dist[0]["relative_package_path"])
    assert ".sifti-panel[hidden]" in css.read_text()
    assert ".sifti-chat-history > *" in css.read_text()
    assert "data-autoscroll" in script.read_text()
    assert ".sifti-chat-primary" in script.read_text()


def test_dash_links_and_serves_both():
    """What a browser does: load an app's page, follow sifti's links."""
    dash = pytest.importorskip("dash")
    # A real Dash (with its component registry), not a stand-in.
    pytest.importorskip("dash.development.base_component")
    from dash import html

    import sifti.dash  # noqa: F401  (importing registers the assets)

    app = dash.Dash(__name__)
    app.layout = html.Div("page")
    client = app.server.test_client()
    page = client.get("/").get_data(as_text=True)
    suite = "_dash-component-suites/sifti/sifti"
    for kind, pattern, marker in (
        ("stylesheet", rf'href="([^"]*{suite}[^"]*css)"', b".sifti-panel"),
        ("script", rf'src="([^"]*{suite}[^"]*js)"', b"data-autoscroll"),
    ):
        link = re.search(pattern, page)
        assert link, f"Dash didn't link sifti's {kind} into the page"
        served = client.get(link.group(1))
        assert served.status_code == 200 and marker in served.data
