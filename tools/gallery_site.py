"""The gallery as a static site, for GitHub Pages: every component's page
(what it's for, its import, each example's picture and code, its props),
pictured in the light and dark themes, from the same catalog and examples
the gallery app shows.

    python tools/gallery_site.py shots --out site/shots   # photograph the gallery
    python tools/gallery_site.py build --out site         # write the pages
    python tools/gallery_site.py all --out site           # both (poe site)

`shots` starts the gallery (python -m sifti.gallery) on a free port, opens
each component's page in headless Chromium in each theme, and photographs
each example's demo; it needs the gallery extra and Playwright's Chromium
(poe setup). `build` needs neither a browser nor a server: it reads the
catalog, so the site's text is the gallery's own. Pictures are what the
static site adds; working examples stay the gallery's (the site says how
to run it).

The site uses relative links only, so it works under GitHub Pages' /sifti/
and opened from disk alike. `.github/workflows/pages.yml` runs `all` on
each version tag, so the site shows the release on PyPI.
"""

from __future__ import annotations

import argparse
import html
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[1]
THEMES = ("light", "dark")  # sifti's built-in themes, by registered name
SITE_URL = "https://siftech.github.io/sifti/"  # where pages.yml deploys it
# The component whose whole page (bar, navigation, demo) the README shows.
SHOWCASE = "effect-plane"
VIEWPORT = {"width": 1280, "height": 860}
# Pictures at twice the CSS pixels, so they stay sharp on high-density
# screens; the pages show them at their CSS size.
SCALE = 2


# ------------------------------------------------------------------ names
#
# One place names every picture, so the shots, the pages, and the README
# (whose links a test checks) can't disagree.


def shot_name(example_name: str, theme: str) -> str:
    """An example's demo, pictured in `theme`."""
    return f"{example_name}-{theme}.png"


def page_shot_name(slug: str, theme: str) -> str:
    """A component's whole page in the gallery, pictured in `theme`."""
    return f"page-{slug}-{theme}.png"


def site_shot_url(name: str) -> str:
    """A picture's address on the deployed site (for the README)."""
    return f"{SITE_URL}shots/{name}"


# ------------------------------------------------------------------ shots


def _free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("localhost", 0))
        return probe.getsockname()[1]


@contextmanager
def running_gallery(timeout: float = 90.0) -> Iterator[str]:
    """The gallery app, started as people start it (python -m sifti.gallery)
    on a free port, until the block ends; yields its address."""
    port = _free_port()
    address = f"http://localhost:{port}"
    process = subprocess.Popen(
        [sys.executable, "-m", "sifti.gallery", "--port", str(port)],
        cwd=REPO,
    )
    try:
        deadline = time.monotonic() + timeout
        while True:
            if process.poll() is not None:
                raise RuntimeError(
                    f"the gallery stopped as it started (exit {process.returncode})",
                )
            try:
                with urllib.request.urlopen(address, timeout=2):
                    break
            except OSError:  # not listening yet
                if time.monotonic() > deadline:
                    raise RuntimeError(
                        f"the gallery didn't answer at {address} in {timeout:.0f} s",
                    ) from None
                time.sleep(0.5)
        yield address
    finally:
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()


# Run in the page: true once a demo has drawn. Dash marks components still
# waiting on a callback with data-dash-is-loading; a dcc.Graph's figure is
# drawn once its .main-svg exists (Plotly loads after the page). Graphs are
# found by Dash's class and by Plotly's, so a renamed one doesn't let a
# blank chart through.
_DRAWN = """(demo) => {
    if (document.querySelector('[data-dash-is-loading="true"]')) return false;
    const graphs = demo.querySelectorAll('.dash-graph, .js-plotly-plot');
    return [...graphs].every((graph) => graph.querySelector('.main-svg'));
}"""


def _settle(page, selector: str, timeout_ms: int = 30_000) -> None:
    """Wait until the element at `selector` has drawn and stopped changing
    size (charts animate in, grids lay out their rows)."""
    demo = page.wait_for_selector(selector, timeout=timeout_ms)
    page.wait_for_load_state("networkidle", timeout=timeout_ms)
    page.wait_for_function(_DRAWN, arg=demo, timeout=timeout_ms)
    previous = None
    for _ in range(20):  # at most about 6 s
        box = demo.bounding_box()
        if box is not None and box == previous:
            return
        previous = box
        page.wait_for_timeout(300)


def shoot(
    out: Path,
    *,
    address: str | None = None,
    only: Iterable[str] | None = None,
    themes: Iterable[str] = THEMES,
    browser: Any = None,
) -> list[Path]:
    """Photograph each example's demo (and the showcase's whole page) in
    each theme, into `out`; returns the pictures written. `address`: a
    gallery already running (by default, one is started); `only`: these
    components' slugs (by default, all); `browser`: a Playwright Chromium
    already running (by default, one is launched). Playwright allows one
    synchronous session per thread, so code already holding one (a test's
    browser fixture) passes its browser in."""
    from sifti.gallery.catalog import CATALOG

    wanted = set(only) if only is not None else None
    entries = [entry for entry in CATALOG if wanted is None or entry.slug in wanted]
    out.mkdir(parents=True, exist_ok=True)
    with running_gallery() if address is None else _given(address) as base:
        if browser is not None:
            return _photograph(browser, base, entries, themes, out)
        from playwright.sync_api import sync_playwright

        with sync_playwright() as playwright:
            launched = playwright.chromium.launch()
            try:
                return _photograph(launched, base, entries, themes, out)
            finally:
                launched.close()


def _photograph(
    browser: Any,
    base: str,
    entries: list[Any],
    themes: Iterable[str],
    out: Path,
) -> list[Path]:
    """shoot()'s pictures, taken with `browser` from the gallery at `base`."""
    written: list[Path] = []
    for theme in themes:
        context = browser.new_context(
            viewport=VIEWPORT,
            device_scale_factor=SCALE,
            color_scheme=theme if theme in THEMES else None,
        )
        try:
            # The gallery draws each request in the theme its cookie names
            # (sifti.theme.THEME_COOKIE), as a person's choice in its theme
            # menu would.
            context.add_cookies([{"name": "sifti_theme", "value": theme, "url": base}])
            page = context.new_page()
            for entry in entries:
                page.goto(f"{base}{entry.href}")
                for name in entry.examples:
                    _settle(page, f"#gallery-demo-{name}")
                if entry.slug == SHOWCASE:
                    # The whole page first, as it opens: photographing an
                    # element scrolls the gallery's pane to it.
                    target = out / page_shot_name(entry.slug, theme)
                    page.screenshot(path=str(target), animations="disabled")
                    written.append(target)
                for name in entry.examples:
                    target = out / shot_name(name, theme)
                    page.locator(f"#gallery-demo-{name}").screenshot(
                        path=str(target),
                        animations="disabled",
                    )
                    written.append(target)
                print(f"{theme}: {entry.name}", flush=True)
        finally:
            context.close()
    return written


@contextmanager
def _given(address: str) -> Iterator[str]:
    yield address.rstrip("/")


# ------------------------------------------------------------------ pages

STYLE = """\
:root {
  --page: #ffffff; --surface: #f6f7f8; --text: #1f1f1f; --heading: #111111;
  --muted: #5f6368; --border: #d0d4d9; --accent: #a000aa; --link: #7a0082;
  --code: #f3f4f6;
}
[data-theme="dark"] {
  --page: #121212; --surface: #1c1c1e; --text: #e4e4e4; --heading: #fafafa;
  --muted: #a1a1a6; --border: #3a3a3c; --accent: #c864d7; --link: #d99be4;
  --code: #232326;
}
* { box-sizing: border-box; }
body {
  margin: 0; background: var(--page); color: var(--text);
  font: 15px/1.5 Inter, system-ui, -apple-system, "Segoe UI", sans-serif;
}
a { color: var(--link); }
header {
  display: flex; align-items: center; gap: 16px; padding: 10px 20px;
  border-bottom: 1px solid var(--border); position: sticky; top: 0;
  background: var(--page); z-index: 1;
}
header .logo { height: 28px; display: block; }
header .spacer { flex: 1; }
header button {
  font: inherit; color: var(--text); background: var(--surface);
  border: 1px solid var(--border); border-radius: 6px; padding: 4px 10px;
  cursor: pointer;
}
.frame { display: flex; align-items: flex-start; }
nav {
  width: 220px; flex: none; padding: 16px 12px; position: sticky; top: 49px;
  max-height: calc(100vh - 49px); overflow-y: auto; font-size: 14px;
}
nav h4 {
  margin: 14px 8px 4px; font-size: 12px; text-transform: uppercase;
  letter-spacing: 0.04em; color: var(--muted);
}
nav a {
  display: block; padding: 3px 8px; border-radius: 4px; color: var(--text);
  text-decoration: none;
}
nav a:hover { background: var(--surface); }
nav a[aria-current="page"] { color: var(--accent); font-weight: 600; }
main { flex: 1; min-width: 0; max-width: 1080px; padding: 24px 32px 64px; }
h1, h2, h3 { color: var(--heading); line-height: 1.25; }
.kicker {
  font-size: 13px; font-weight: 700; text-transform: uppercase;
  color: var(--muted); margin: 0;
}
.dimmed { color: var(--muted); }
pre {
  background: var(--code); border: 1px solid var(--border); border-radius: 6px;
  padding: 12px 14px; overflow-x: auto; font-size: 13px; line-height: 1.45;
}
code { font-family: ui-monospace, "SF Mono", Menlo, Consolas, monospace; }
.example {
  border: 1px solid var(--border); border-radius: 8px; padding: 16px;
  margin: 16px 0 24px; background: var(--surface);
}
.example h3 { margin: 0 0 12px; font-size: 16px; font-weight: 600; }
.example img { display: block; max-width: 100%; height: auto; }
.example details { margin-top: 12px; }
.example summary { cursor: pointer; color: var(--muted); }
.missing {
  padding: 32px; text-align: center; color: var(--muted);
  border: 1px dashed var(--border); border-radius: 6px;
}
[data-theme="dark"] .shot-light, [data-theme="light"] .shot-dark { display: none; }
.cards {
  display: grid; gap: 14px;
  grid-template-columns: repeat(auto-fill, minmax(240px, 1fr));
}
.card {
  display: block; border: 1px solid var(--border); border-radius: 8px;
  overflow: hidden; color: var(--text); text-decoration: none;
  background: var(--surface);
}
.card:hover { border-color: var(--accent); }
.card .thumb {
  height: 140px; overflow: hidden; background: var(--page);
  border-bottom: 1px solid var(--border);
}
.card .thumb img { width: 100%; height: 100%; object-fit: cover; object-position: top; }
.card .words { padding: 10px 12px; }
.card strong { display: block; color: var(--heading); }
.card span { font-size: 13px; color: var(--muted); }
table { border-collapse: collapse; width: 100%; font-size: 14px; }
th, td {
  text-align: left; vertical-align: top; padding: 6px 10px;
  border-bottom: 1px solid var(--border);
}
td code, td.mono { font-size: 12px; }
td.mono { font-family: ui-monospace, "SF Mono", Menlo, Consolas, monospace; }
.table { overflow-x: auto; }
footer { margin-top: 48px; font-size: 13px; color: var(--muted); }
@media (max-width: 760px) { nav { display: none; } main { padding: 16px; } }
"""

# Chooses the theme before the page draws (no flash): the reader's own
# choice, kept in the browser, else their system's. The button switches it.
THEME_SCRIPT = """\
(function () {
  var key = "sifti-site-theme", root = document.documentElement, stored = null;
  try { stored = localStorage.getItem(key); } catch (problem) {}
  var dark = window.matchMedia && matchMedia("(prefers-color-scheme: dark)").matches;
  root.dataset.theme = stored || (dark ? "dark" : "light");
  window.siftiToggleTheme = function () {
    root.dataset.theme = root.dataset.theme === "dark" ? "light" : "dark";
    try { localStorage.setItem(key, root.dataset.theme); } catch (problem) {}
  };
})();
"""

LOGOS = {
    "light": "sifti-logo-light.svg",
    "dark": "sifti-logo-dark.svg",
}  # from docs/assets


def _escape(text: str) -> str:
    return html.escape(text, quote=True)


def _pictures(name: str, prefix: str, shots: Path | None, alt: str) -> str:
    """An example's picture in both themes (the page's theme shows one), or
    a placeholder where none was taken."""
    if shots is None or not all(
        (shots / shot_name(name, theme)).exists() for theme in THEMES
    ):
        return (
            '<div class="missing">No picture yet: run the gallery to see this '
            "one.</div>"
        )
    return "".join(
        f'<img class="shot-{theme}" src="{prefix}shots/{shot_name(name, theme)}" '
        f'alt="{_escape(alt)}" loading="lazy" '
        f'width="{_width(shots / shot_name(name, theme))}">'
        for theme in THEMES
    )


def _width(picture: Path) -> int:
    """A PNG's width in CSS pixels (its pixels over SCALE), read from its
    header, so the page shows it at the size it was on screen."""
    header = picture.read_bytes()[16:20]
    return max(1, int.from_bytes(header, "big") // SCALE)


def _frame(title: str, body: str, *, prefix: str, current: str | None) -> str:
    """A whole page: the bar (logo, theme button), the side navigation, and
    `body`. `prefix` leads from the page to the site's top ("" or "../")."""
    from sifti.gallery.catalog import sections

    nav = []
    for category, links in sections():
        nav.append(f"<h4>{_escape(category)}</h4>")
        for link in links:
            slug = link["href"].rsplit("/", 1)[-1]
            here = ' aria-current="page"' if slug == current else ""
            nav.append(
                f'<a href="{prefix}components/{slug}.html"{here}>'
                f"{_escape(link['label'])}</a>",
            )
    logos = "".join(
        f'<img class="logo shot-{theme}" src="{prefix}assets/{file}" alt="sifti">'
        for theme, file in LOGOS.items()
    )
    return f"""<!DOCTYPE html>
<html lang="en" data-theme="light">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{_escape(title)}</title>
<link rel="icon" href="{prefix}assets/sifti-mark.svg">
<link rel="stylesheet" href="{prefix}style.css">
<script>{THEME_SCRIPT}</script>
</head>
<body>
<header>
<a href="{prefix}index.html">{logos}</a>
<span class="dimmed">gallery</span>
<span class="spacer"></span>
<a href="https://github.com/siftech/sifti">GitHub</a>
<a href="https://pypi.org/project/sifti/">PyPI</a>
<button type="button" onclick="siftiToggleTheme()">Light / dark</button>
</header>
<div class="frame">
<nav>{''.join(nav)}</nav>
<main>
{body}
<footer>{_footer()}</footer>
</main>
</div>
</body>
</html>
"""


def _footer() -> str:
    from sifti import __version__

    return (
        f"sifti {_escape(__version__)}. These are pictures: to try every "
        'example working, <code>pip install "sifti[gallery]"</code>, then '
        "<code>python -m sifti.gallery</code>. Apache-2.0, Smart Information "
        "Flow Technologies."
    )


def home_page(shots: Path | None) -> str:
    """Every component, by category, each a card with its first example's
    picture."""
    from sifti.gallery.catalog import CATALOG, CATEGORIES, DOCS

    parts = [
        "<h1>sifti gallery</h1>",
        '<p class="dimmed">SIFT\'s interface kit for Dash: components, '
        "charts, themes, and a server. Each page shows a component, the code "
        "that drew it, and what it takes.</p>",
        f'<p><a href="{DOCS}GETTING-STARTED.md">Getting started</a> · '
        f'<a href="{DOCS.replace("/blob/", "/tree/")}">Guides</a></p>',
    ]
    for category in CATEGORIES:
        cards = []
        for entry in (entry for entry in CATALOG if entry.category == category):
            thumb = _pictures(entry.examples[0], "", shots, entry.name)
            cards.append(
                f'<a class="card" href="components/{entry.slug}.html">'
                f'<div class="thumb">{thumb}</div>'
                f'<div class="words"><strong>{_escape(entry.name)}</strong>'
                f"<span>{_escape(entry.summary)}</span></div></a>",
            )
        parts.append(f"<h2>{_escape(category)}</h2>")
        parts.append(f'<div class="cards">{"".join(cards)}</div>')
    return _frame("sifti gallery", "\n".join(parts), prefix="", current=None)


def entry_page(entry, shots: Path | None) -> str:
    """A component's page: what it's for, its import, each example (its
    caption, its picture, its code), and its props."""
    from sifti.gallery.catalog import DOCS, example, props

    parts = [
        f'<p class="kicker">{_escape(entry.category)}</p>',
        f"<h1>{_escape(entry.name)}</h1>",
        f"<p>{_escape(entry.summary)}</p>",
        f"<pre><code>from {_escape(entry.module)} import "
        f"{_escape(entry.name)}</code></pre>",
    ]
    if entry.guide:
        parts.append(f'<p><a href="{DOCS}{_escape(entry.guide)}">Its guide</a></p>')
    parts.append("<h2>Examples</h2>")
    for name in entry.examples:
        shown = example(name)
        parts.append(
            f'<section class="example" id="{_escape(name)}">'
            f"<h3>{_escape(shown.caption)}</h3>"
            f"{_pictures(name, '../', shots, shown.caption)}"
            f"<details open><summary>Code</summary>"
            f'<pre><code class="language-python">{_escape(shown.code)}</code></pre>'
            f"</details></section>",
        )
    rows = "".join(
        "<tr>"
        f"<td><code>{_escape(prop.name)}</code></td>"
        f'<td class="mono">{_escape(prop.annotation)}</td>'
        f'<td class="mono">{_escape(prop.default)}</td>'
        f"<td>{_escape(prop.description)}</td>"
        "</tr>"
        for prop in props(entry)
    )
    parts.append(
        "<h2>Props</h2>"
        '<div class="table"><table><thead><tr><th>Name</th><th>Type</th>'
        f"<th>Default</th><th>Description</th></tr></thead><tbody>{rows}"
        "</tbody></table></div>",
    )
    return _frame(
        f"{entry.name} · sifti gallery",
        "\n".join(parts),
        prefix="../",
        current=entry.slug,
    )


def missing_shots(shots: Path) -> list[str]:
    """The pictures the site shows that `shots` lacks, by name."""
    from sifti.gallery.catalog import CATALOG

    wanted = [
        shot_name(name, theme)
        for entry in CATALOG
        for name in entry.examples
        for theme in THEMES
    ] + [page_shot_name(SHOWCASE, theme) for theme in THEMES]
    # Each once: an example can be on more than one page.
    return [name for name in dict.fromkeys(wanted) if not (shots / name).exists()]


def build(out: Path, shots: Path | None = None, *, strict: bool = True) -> Path:
    """Write the site into `out`: index.html, components/<slug>.html, the
    stylesheet, the logos, and the pictures from `shots` (by default,
    out/shots). strict: refuse to build with any picture missing, naming
    them (the deployed site never shows a placeholder); otherwise each
    missing one is a placeholder. Returns the site's index."""
    from sifti.gallery.catalog import CATALOG

    shots = shots if shots is not None else out / "shots"
    if strict:
        missing = missing_shots(shots)
        if missing:
            raise SystemExit(
                f"{len(missing)} pictures missing from {shots} (run `shots` "
                f"first): {', '.join(missing[:8])}"
                + (" ..." if len(missing) > 8 else ""),
            )
    available = shots if shots.is_dir() else None
    out.mkdir(parents=True, exist_ok=True)
    (out / "components").mkdir(exist_ok=True)
    (out / "assets").mkdir(exist_ok=True)
    (out / "style.css").write_text(STYLE, encoding="utf-8")
    for file in (*LOGOS.values(), "sifti-mark.svg"):
        shutil.copyfile(REPO / "docs" / "assets" / file, out / "assets" / file)
    if available is not None and available.resolve() != (out / "shots").resolve():
        shutil.copytree(available, out / "shots", dirs_exist_ok=True)
    (out / "index.html").write_text(home_page(available), encoding="utf-8")
    for entry in CATALOG:
        (out / "components" / f"{entry.slug}.html").write_text(
            entry_page(entry, available),
            encoding="utf-8",
        )
    return out / "index.html"


# ---------------------------------------------------------------- command


def main(arguments: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("step", choices=("shots", "build", "all"))
    parser.add_argument("--out", type=Path, default=REPO / "site")
    parser.add_argument(
        "--address",
        help="a gallery already running (by default, one is started)",
    )
    parser.add_argument(
        "--only",
        nargs="+",
        metavar="SLUG",
        help="photograph only these components",
    )
    parser.add_argument(
        "--shots",
        type=Path,
        help="where the pictures are, or go (by default, the site's shots/)",
    )
    parser.add_argument(
        "--placeholders",
        action="store_true",
        help="build even with pictures missing, showing placeholders",
    )
    chosen = parser.parse_args(arguments)
    # `shots` alone writes straight into --out; the others use the site's
    # shots/, unless told where.
    if chosen.shots is not None:
        shots = chosen.shots
    else:
        shots = chosen.out if chosen.step == "shots" else chosen.out / "shots"
    if chosen.step in ("shots", "all"):
        written = shoot(shots, address=chosen.address, only=chosen.only)
        print(f"{len(written)} pictures in {shots}")
    if chosen.step in ("build", "all"):
        index = build(chosen.out, shots, strict=not chosen.placeholders)
        print(f"The site: {index}")


if __name__ == "__main__":
    main()
