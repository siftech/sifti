"""Browser tests: sifti's components rendered in headless Chromium, checked
as a person would see them (a number on one line, money not read as math).

    poetry run poe setup                     # once: Playwright's own browser
    poetry run poe test-browser              # just these

Without Playwright or its browser, these skip, saying what to install.
"""

import threading

import pytest

playwright_api = pytest.importorskip(
    "playwright.sync_api",
    reason="browser tests need Playwright: poetry install, then "
    "poetry run poe setup",
)
dash = pytest.importorskip("dash")
dmc = pytest.importorskip("dash_mantine_components")


@pytest.fixture(scope="session")
def browser():
    """Headless Chromium, for the whole session."""
    with playwright_api.sync_playwright() as playwright:
        try:
            # With scrollbars, as people see pages: headless Chromium hides
            # them unless told not to, which would hide a scrollbar's space
            # and whether one shows.
            launched = playwright.chromium.launch(
                ignore_default_args=["--hide-scrollbars"],
            )
        except Exception as problem:  # Playwright's browser isn't installed
            pytest.skip(
                f"no Chromium for Playwright; run: poetry run poe setup "
                f"({problem})",
            )
        yield launched
        launched.close()


@pytest.fixture
def page(browser):
    """A fresh page per test."""
    opened = browser.new_page()
    yield opened
    opened.close()


@pytest.fixture
def serve():
    """serve(layout, callbacks=None): start a Dash app showing `layout` (inside
    Mantine's provider, with sifti's React version, Mantine's styles, users'
    themes, and sifti's own callbacks, as sifti.server sets them up), in a
    background thread; returns its address. `layout` may be a function,
    drawn for each page load (in its user's theme). callbacks(app), if given, registers the
    app's callbacks. Each test's app is a new one in the same process, as a
    second app mounted beside a first would be."""
    from werkzeug.serving import make_server

    import sifti
    from sifti.server import (
        provided,
        resolve_react_version,
        set_react_version,
        with_mantine_styles,
    )
    from sifti.theme import install_theme

    servers = []

    def start(layout, callbacks=None):
        react = resolve_react_version(dmc)
        if react:
            set_react_version(dash, react)
        app = dash.Dash(
            __name__,
            external_stylesheets=with_mantine_styles(dmc, []),
            suppress_callback_exceptions=True,  # sifti's own callbacks, unused here
        )
        app.layout = provided(dmc, layout)  # as mount_dash does, from here
        install_theme(app.server)
        sifti.install(app)
        if callbacks is not None:
            callbacks(app)
        server = make_server("127.0.0.1", 0, app.server, threaded=True)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        servers.append(server)
        return f"http://127.0.0.1:{server.server_port}/"

    yield start
    for server in servers:
        server.shutdown()


@pytest.fixture
def line_count():
    """line_count(page, selector): how many lines an element's text occupies,
    as rendered."""
    return _line_count


def _line_count(page, selector: str) -> int:
    return page.locator(selector).evaluate(
        """element => {
            const range = document.createRange();
            range.selectNodeContents(element);
            const boxes = Array.from(range.getClientRects());
            const tops = boxes.map((box) => Math.round(box.top));
            return new Set(tops).size;
        }""",
    )
