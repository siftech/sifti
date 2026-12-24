"""A gallery as a static site, for GitHub Pages or any web server: every
component's page (what it's for, its import, each example's picture and
code, its props), pictured in the light and dark themes, from the same
gallery (sifti.gallery.core.Gallery) the app shows. sifti's by default;
any library's with --gallery:

    python -m sifti.gallery.site shots --out site/shots  # photograph the gallery
    python -m sifti.gallery.site build --out site        # write the pages
    python -m sifti.gallery.site all --out site          # both
    python -m sifti.gallery.site all --gallery mylib.gallery:GALLERY --out site

`shots` starts the gallery (python -m sifti.gallery --gallery ...) on a free
port, opens each component's page in headless Chromium in each theme, and
photographs each example's demo, several photographers at once; it needs
sifti[gallery-site] (Playwright) and its Chromium (playwright install
chromium). `build` needs neither a browser nor a server: it reads the
gallery, so the site's text is the gallery's own. Pictures are what the
static site adds; working examples stay the app's (the site says how to run
it, Gallery.run). `build --placeholders` writes the pages from whatever
pictures there are, a placeholder for each one missing.

The site uses relative links only, so it works under a path (GitHub Pages'
/<repository>/) and opened from disk alike. sifti's own: `poe site`,
`poe site-render`, `poe docs`, and .github/workflows/pages.yml on each
version tag.
"""

from __future__ import annotations

import argparse
import html
import queue
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
import webbrowser
from collections.abc import Iterable, Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from sifti.gallery.core import Entry, Gallery, load_gallery

THEMES = ("light", "dark")  # sifti's built-in themes, by registered name
SIFTI_GALLERY = "sifti.gallery.catalog:SIFTI"
# Photographers at once (shoot(workers=), --workers): each a Chromium of its
# own, a few hundred MB; four keeps a laptop, or CI's four-core runner, busy.
WORKERS = 4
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


def thumb_name(example_name: str, theme: str) -> str:
    """An example's demo, pictured small for the home page's card."""
    return f"{example_name}-{theme}-card.png"


def page_shot_name(slug: str, theme: str) -> str:
    """A component's whole page in the gallery, pictured in `theme`."""
    return f"page-{slug}-{theme}.png"


def site_shot_url(gallery: Gallery, name: str) -> str:
    """A picture's address on the gallery's deployed site (for a README)."""
    if not gallery.site_url:
        raise ValueError(f"{gallery.ref} has no site_url")
    return f"{gallery.site_url}shots/{name}"


# ------------------------------------------------------------------ shots


def _free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("localhost", 0))
        return probe.getsockname()[1]


@contextmanager
def running_gallery(gallery: Gallery, timeout: float = 90.0) -> Iterator[str]:
    """The gallery's app, started as people start it (python -m
    sifti.gallery --gallery <its ref>) on a free port, from the current
    folder, until the block ends; yields its address. What the
    gallery prints (Dash's and uvicorn's lines, one per request) goes to a
    log, shown, its last lines, only if something in the block fails."""
    port = _free_port()
    address = f"http://localhost:{port}"
    with tempfile.TemporaryDirectory(prefix="sifti-gallery-") as folder:
        log_path = Path(folder) / "gallery.log"
        with log_path.open("w", encoding="utf-8") as log:
            process = subprocess.Popen(
                [
                    sys.executable,
                    "-m",
                    "sifti.gallery",
                    "--gallery",
                    gallery.ref,
                    "--port",
                    str(port),
                ],
                stdout=log,
                stderr=subprocess.STDOUT,
            )
            try:
                _wait_for(process, address, timeout)
                yield address
            except BaseException:
                _show_tail(log_path)
                raise
            finally:
                process.terminate()
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()


def _wait_for(process: subprocess.Popen, address: str, timeout: float) -> None:
    """Until the gallery answers at `address`."""
    deadline = time.monotonic() + timeout
    while True:
        if process.poll() is not None:
            raise RuntimeError(
                f"the gallery stopped as it started (exit {process.returncode})",
            )
        try:
            with urllib.request.urlopen(address, timeout=2):
                return
        except OSError:  # not listening yet
            if time.monotonic() > deadline:
                raise RuntimeError(
                    f"the gallery didn't answer at {address} in {timeout:.0f} s",
                ) from None
            time.sleep(0.1)  # it answers within seconds: don't overshoot


def _show_tail(log_path: Path, lines: int = 40) -> None:
    """The end of the gallery's log, after a failure, to say why."""
    try:
        tail = log_path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return
    if tail:
        print(
            f"--- the gallery's last {min(lines, len(tail))} lines ---", file=sys.stderr
        )
        print("\n".join(tail[-lines:]), file=sys.stderr)


# Run in the page: true once a demo has drawn. Dash marks components still
# waiting on a callback with data-dash-is-loading; a dcc.Graph's figure is
# drawn once its .main-svg exists (Plotly loads after the page). Graphs are
# found by Dash's class and by Plotly's, so a renamed one doesn't let a
# blank chart through.
_DRAWN = """(demos) => {
    if (document.querySelector('[data-dash-is-loading="true"]')) return false;
    return demos.every((demo) => {
        const graphs = demo.querySelectorAll('.dash-graph, .js-plotly-plot');
        return [...graphs].every((graph) => graph.querySelector('.main-svg'));
    });
}"""


def _settle(page, selectors: list[str], timeout_ms: int = 30_000) -> None:
    """Wait until every demo on the page has drawn and stopped changing size
    (charts animate in, grids lay out their rows). The page's demos are
    watched together, and the network once a page, not once a demo: half
    the time it took demo by demo, for the same pictures."""
    demos = [
        page.wait_for_selector(selector, timeout=timeout_ms) for selector in selectors
    ]
    page.wait_for_load_state("networkidle", timeout=timeout_ms)
    page.wait_for_function(_DRAWN, arg=demos, timeout=timeout_ms)
    previous = None
    for _ in range(30):  # at most about 6 s
        boxes = [demo.bounding_box() for demo in demos]
        if None not in boxes and boxes == previous:
            return
        previous = boxes
        page.wait_for_timeout(200)


def shoot(
    out: Path,
    *,
    gallery: Gallery | None = None,
    address: str | None = None,
    only: Iterable[str] | None = None,
    themes: Iterable[str] = THEMES,
    browser: Any = None,
    workers: int = WORKERS,
) -> list[Path]:
    """Photograph each example's demo (and the showcase's whole page) in
    each theme, into `out`; returns the pictures written. `gallery`: whose
    (sifti's by default); `address`: the gallery already running (by
    default, one is started); `only`: these components' slugs (by default,
    all).

    `workers` photographers work at once, each with its own Chromium,
    taking the next (component, theme) from one list: most of a picture's
    time is waiting for its page to finish drawing, and the waits overlap.
    `browser`: a Playwright Chromium already running, used alone, one page
    at a time. Playwright allows one synchronous session per thread, so
    code already holding one (a test's browser fixture) passes its browser
    in; each photographer's thread has its own."""
    gallery = gallery if gallery is not None else load_gallery(SIFTI_GALLERY)
    wanted = set(only) if only is not None else None
    entries = [
        entry for entry in gallery.entries if wanted is None or entry.slug in wanted
    ]
    # Each job: a component, a theme, and whether its whole page is pictured.
    jobs = [
        (entry, theme, entry.slug == gallery.showcase)
        for theme in themes
        for entry in entries
    ]
    out.mkdir(parents=True, exist_ok=True)
    with running_gallery(gallery) if address is None else _given(address) as base:
        if browser is not None:
            return _photograph(browser, base, jobs, out)
        return _photograph_at_once(base, jobs, out, max(1, workers))


def _photograph_at_once(
    base: str,
    jobs: list[tuple[Entry, str, bool]],
    out: Path,
    workers: int,
) -> list[Path]:
    """shoot()'s pictures, taken by `workers` photographers at once, each in
    a thread of its own with its own Chromium, taking jobs from one queue
    (so a slow page holds up no one else). The first failure stops the
    rest, and is raised."""
    from playwright.sync_api import sync_playwright

    waiting: queue.Queue = queue.Queue()
    for job in jobs:
        waiting.put(job)
    failed = threading.Event()

    def photographer() -> list[Path]:
        def next_jobs() -> Iterator[tuple[Entry, str, bool]]:
            while not failed.is_set():
                try:
                    yield waiting.get_nowait()
                except queue.Empty:
                    return

        with sync_playwright() as playwright:
            launched = playwright.chromium.launch()
            try:
                return _photograph(launched, base, next_jobs(), out)
            except BaseException:
                failed.set()
                raise
            finally:
                launched.close()

    photographers = min(workers, len(jobs)) or 1  # no idle Chromium
    with ThreadPoolExecutor(max_workers=photographers) as pool:
        running = [pool.submit(photographer) for _ in range(photographers)]
        # Each photographer's pictures; the first failure, raised, after the
        # others have stopped.
        return [picture for done in running for picture in done.result()]


def _photograph(
    browser: Any,
    base: str,
    jobs: Iterable[tuple[Entry, str, bool]],
    out: Path,
) -> list[Path]:
    """Each job's pictures (a component, in a theme), taken with `browser`
    from the gallery at `base`, a page per theme kept open between jobs."""
    written: list[Path] = []
    pages: dict[str, Any] = {}
    try:
        for entry, theme, whole_page in jobs:
            if theme not in pages:
                pages[theme] = _themed_page(browser, base, theme)
            written.extend(
                _photograph_entry(pages[theme], base, entry, theme, out, whole_page),
            )
            print(f"{theme}: {entry.name}", flush=True)
    finally:
        for page in pages.values():
            page.context.close()
    return written


def _themed_page(browser: Any, base: str, theme: str) -> Any:
    """A page of its own context, drawn in `theme`: the gallery draws each
    request in the theme its cookie names (sifti.theme.THEME_COOKIE), as a
    person's choice in its theme menu would."""
    context = browser.new_context(
        viewport=VIEWPORT,
        device_scale_factor=SCALE,
        color_scheme=theme if theme in THEMES else None,
    )
    context.add_cookies([{"name": "sifti_theme", "value": theme, "url": base}])
    return context.new_page()


def _photograph_entry(
    page: Any,
    base: str,
    entry: Entry,
    theme: str,
    out: Path,
    whole_page: bool = False,
) -> list[Path]:
    """One component's pictures in one theme: each example's demo, its card,
    and, for the gallery's showcase (whole_page), its whole page."""
    written = []
    page.goto(f"{base}{entry.href}")
    _settle(page, [f"#gallery-demo-{name}" for name in entry.examples])
    if whole_page:
        # The whole page first, as it opens: photographing an element
        # scrolls the gallery's pane to it.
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
    # The home page's card: the first example at one pixel per CSS pixel, a
    # quarter of the full picture's pixels.
    target = out / thumb_name(entry.examples[0], theme)
    page.locator(f"#gallery-demo-{entry.examples[0]}").screenshot(
        path=str(target),
        animations="disabled",
        scale="css",
    )
    written.append(target)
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
# Keeps the side navigation where the reader left it: each page is a page of
# its own, so it would open at its top. Its scroll is kept for the tab
# (sessionStorage), and the page's own link is brought into view if it isn't.
NAV_SCRIPT = """\
(function () {
  var nav = document.querySelector("nav"), key = "sifti-site-nav";
  if (!nav) return;
  try {
    var kept = sessionStorage.getItem(key);
    if (kept !== null) nav.scrollTop = Number(kept);
  } catch (problem) {}
  var here = nav.querySelector('[aria-current="page"]');
  if (here) {
    var link = here.getBoundingClientRect(), frame = nav.getBoundingClientRect();
    if (link.top < frame.top || link.bottom > frame.bottom) {
      here.scrollIntoView({block: "center"});
    }
  }
  addEventListener("pagehide", function () {
    try { sessionStorage.setItem(key, String(nav.scrollTop)); } catch (problem) {}
  });
})();
"""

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


def _escape(text: str) -> str:
    return html.escape(text, quote=True)


def _pictures(
    name: str,
    prefix: str,
    shots: Path | None,
    alt: str,
    *,
    card: bool = False,
) -> str:
    """An example's picture in both themes (the page's theme shows one), or
    a placeholder where none was taken. card: the small one, for the home
    page. Each picture carries its size, so the page is laid out before
    the pictures arrive, and they load as they scroll into view."""
    naming, scale = (thumb_name, 1) if card else (shot_name, SCALE)
    if shots is None or not all(
        (shots / naming(name, theme)).exists() for theme in THEMES
    ):
        return '<div class="missing">No picture yet.</div>'
    pictures = []
    for theme in THEMES:
        width, height = _size(shots / naming(name, theme), scale)
        pictures.append(
            f'<img class="shot-{theme}" src="{prefix}shots/{naming(name, theme)}" '
            f'alt="{_escape(alt)}" width="{width}" height="{height}" '
            'loading="lazy" decoding="async">',
        )
    return "".join(pictures)


def _size(picture: Path, scale: int = SCALE) -> tuple[int, int]:
    """A PNG's size in CSS pixels (its pixels over the scale it was taken
    at), read from its header, so the page shows it as it was on screen."""
    header = picture.read_bytes()[16:24]
    width, height = int.from_bytes(header[:4], "big"), int.from_bytes(header[4:], "big")
    return max(1, width // scale), max(1, height // scale)


def _logos(gallery: Gallery) -> dict[str, Path]:
    """The gallery's logo files that are there: {"light", "dark", "mark"}."""
    return {
        role: Path(file)
        for role, file in (gallery.logos or {}).items()
        if Path(file).is_file()
    }


def _frame(
    gallery: Gallery,
    title: str,
    body: str,
    *,
    prefix: str,
    current: str | None,
) -> str:
    """A whole page: the bar (logo or name, links, theme button), the side
    navigation, and `body`. `prefix` leads from the page to the site's top
    ("" or "../")."""
    nav = []
    for category, links in gallery.sections():
        nav.append(f"<h4>{_escape(category)}</h4>")
        for link in links:
            slug = link["href"].rsplit("/", 1)[-1]
            here = ' aria-current="page"' if slug == current else ""
            nav.append(
                f'<a href="{prefix}components/{slug}.html"{here}>'
                f"{_escape(link['label'])}</a>",
            )
    logos = _logos(gallery)
    if "light" in logos and "dark" in logos:
        brand = "".join(
            f'<img class="logo shot-{theme}" src="{prefix}assets/{logos[theme].name}" '
            f'alt="{_escape(gallery.name)}">'
            for theme in THEMES
        )
    else:
        brand = f"<strong>{_escape(gallery.name)}</strong>"
    icon = (
        f'<link rel="icon" href="{prefix}assets/{logos["mark"].name}">'
        if "mark" in logos
        else ""
    )
    links = "".join(
        f'<a href="{_escape(address)}">{_escape(label)}</a>'
        for label, address in gallery.links
        if address.startswith(("http://", "https://"))
    )
    return f"""<!DOCTYPE html>
<html lang="en" data-theme="light">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{_escape(title)}</title>
{icon}
<link rel="stylesheet" href="{prefix}style.css">
<script>{THEME_SCRIPT}</script>
</head>
<body>
<header>
<a href="{prefix}index.html">{brand}</a>
<span class="dimmed">gallery</span>
<span class="spacer"></span>
{links}
<button type="button" onclick="siftiToggleTheme()">Light / dark</button>
</header>
<div class="frame">
<nav>{''.join(nav)}</nav>
<script>{NAV_SCRIPT}</script>
<main>
{body}
<footer>{_footer(gallery)}</footer>
</main>
</div>
</body>
</html>
"""


def _version(gallery: Gallery) -> str:
    """The library's installed version, by its name, if it's installed so."""
    from importlib import metadata

    try:
        return metadata.version(gallery.name)
    except metadata.PackageNotFoundError:
        return ""


def _footer(gallery: Gallery) -> str:
    version = _version(gallery)
    parts = [f"{_escape(gallery.name)} {_escape(version)}".strip() + "."]
    run = (
        f" To try every example working: <code>{_escape(gallery.run)}</code>."
        if gallery.run
        else ""
    )
    parts.append(f"These are pictures.{run}")
    if gallery.license:
        parts.append(_escape(gallery.license))
    return " ".join(parts)


def home_page(gallery: Gallery, shots: Path | None) -> str:
    """Every component, by category, each a card with its first example's
    picture."""
    parts = [f"<h1>{_escape(gallery.title)}</h1>"]
    if gallery.intro:
        parts.append(f'<p class="dimmed">{_escape(gallery.intro)}</p>')
    if gallery.links:
        parts.append(
            "<p>"
            + " · ".join(
                f'<a href="{_escape(address)}">{_escape(label)}</a>'
                for label, address in gallery.links
            )
            + "</p>",
        )
    for category in gallery.categories:
        cards = []
        for entry in (entry for entry in gallery.entries if entry.category == category):
            thumb = _pictures(entry.examples[0], "", shots, entry.name, card=True)
            cards.append(
                f'<a class="card" href="components/{entry.slug}.html">'
                f'<div class="thumb">{thumb}</div>'
                f'<div class="words"><strong>{_escape(entry.name)}</strong>'
                f"<span>{_escape(entry.summary)}</span></div></a>",
            )
        parts.append(f"<h2>{_escape(category)}</h2>")
        parts.append(f'<div class="cards">{"".join(cards)}</div>')
    return _frame(gallery, gallery.title, "\n".join(parts), prefix="", current=None)


def entry_page(gallery: Gallery, entry: Entry, shots: Path | None) -> str:
    """A component's page: what it's for, its import, each example (its
    caption, its picture, its code), and its props."""
    parts = [
        f'<p class="kicker">{_escape(entry.category)}</p>',
        f"<h1>{_escape(entry.name)}</h1>",
        f"<p>{_escape(entry.summary)}</p>",
        f"<pre><code>from {_escape(entry.module)} import "
        f"{_escape(entry.name)}</code></pre>",
    ]
    if entry.guide and gallery.docs:
        parts.append(
            f'<p><a href="{_escape(gallery.docs + entry.guide)}">Its guide</a></p>',
        )
    parts.append("<h2>Examples</h2>")
    for name in entry.examples:
        shown = gallery.example(name)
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
        for prop in gallery.props(entry)
    )
    parts.append(
        "<h2>Props</h2>"
        '<div class="table"><table><thead><tr><th>Name</th><th>Type</th>'
        f"<th>Default</th><th>Description</th></tr></thead><tbody>{rows}"
        "</tbody></table></div>",
    )
    return _frame(
        gallery,
        f"{entry.name} · {gallery.title}",
        "\n".join(parts),
        prefix="../",
        current=entry.slug,
    )


def missing_shots(gallery: Gallery, shots: Path) -> list[str]:
    """The pictures the gallery's site shows that `shots` lacks, by name."""
    wanted = [
        shot_name(name, theme)
        for entry in gallery.entries
        for name in entry.examples
        for theme in THEMES
    ]
    wanted += [
        thumb_name(entry.examples[0], theme)
        for entry in gallery.entries
        for theme in THEMES
    ]
    if gallery.showcase:
        wanted += [page_shot_name(gallery.showcase, theme) for theme in THEMES]
    # Each once: an example can be on more than one page.
    return [name for name in dict.fromkeys(wanted) if not (shots / name).exists()]


def build(
    out: Path,
    shots: Path | None = None,
    *,
    gallery: Gallery | None = None,
    strict: bool = True,
) -> Path:
    """Write the gallery's site (sifti's by default) into `out`: index.html,
    components/<slug>.html, the stylesheet, the logos, and the pictures from
    `shots` (by default, out/shots). strict: refuse to build with any
    picture missing, naming them (a published site never shows a
    placeholder); otherwise each missing one is a placeholder. Returns the
    site's index."""
    gallery = gallery if gallery is not None else load_gallery(SIFTI_GALLERY)
    shots = shots if shots is not None else out / "shots"
    if strict:
        missing = missing_shots(gallery, shots)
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
    for file in _logos(gallery).values():
        shutil.copyfile(file, out / "assets" / file.name)
    if available is not None and available.resolve() != (out / "shots").resolve():
        shutil.copytree(available, out / "shots", dirs_exist_ok=True)
    (out / "index.html").write_text(home_page(gallery, available), encoding="utf-8")
    for entry in gallery.entries:
        (out / "components" / f"{entry.slug}.html").write_text(
            entry_page(gallery, entry, available),
            encoding="utf-8",
        )
    return out / "index.html"


# ---------------------------------------------------------------- command


def main(arguments: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("step", choices=("shots", "build", "all"))
    parser.add_argument(
        "--gallery",
        default=SIFTI_GALLERY,
        help=f'whose gallery, as "module:NAME" (default {SIFTI_GALLERY})',
    )
    parser.add_argument("--out", type=Path, default=Path("site"))
    parser.add_argument(
        "--address",
        help="the gallery already running (by default, one is started)",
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
        "--workers",
        type=int,
        default=WORKERS,
        help=f"photographers at once, each its own Chromium (default {WORKERS})",
    )
    parser.add_argument(
        "--placeholders",
        action="store_true",
        help="build even with pictures missing, showing placeholders",
    )
    parser.add_argument(
        "--open",
        action="store_true",
        help="open the site in a browser once it's built",
    )
    chosen = parser.parse_args(arguments)
    gallery = load_gallery(chosen.gallery)
    # `shots` alone writes straight into --out; the others use the site's
    # shots/, unless told where.
    if chosen.shots is not None:
        shots = chosen.shots
    else:
        shots = chosen.out if chosen.step == "shots" else chosen.out / "shots"
    if chosen.step in ("shots", "all"):
        written = shoot(
            shots,
            gallery=gallery,
            address=chosen.address,
            only=chosen.only,
            workers=chosen.workers,
        )
        print(f"{len(written)} pictures in {shots}")
    if chosen.step in ("build", "all"):
        missing = missing_shots(gallery, shots) if chosen.placeholders else []
        index = build(
            chosen.out, shots, gallery=gallery, strict=not chosen.placeholders
        )
        print(f"The site: {index}")
        if missing:
            print(
                f"{len(missing)} pictures missing, shown as placeholders: the "
                "`shots` step takes them.",
            )
        if chosen.open:
            webbrowser.open(index.resolve().as_uri())


if __name__ == "__main__":
    main()
