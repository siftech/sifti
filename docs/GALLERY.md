# A gallery for your library

sifti's [gallery](https://siftech.github.io/sifti/) shows every component
working, the code that drew it, and what it takes. A library built on sifti
can have the same, for its own components: an app to click through, and a
static site of pictures to publish. You write what's shown (a `Gallery`, and
an example file per example); sifti draws the pages, reads the props, runs
the app, and builds the site.

## What you write

A package in your library, say `mylib/gallery/`, holding your `Gallery`
and its examples:

```
mylib/gallery/
    __init__.py         # GALLERY = Gallery(...)
    __main__.py         # python -m mylib.gallery
    examples/
        __init__.py
        widget_basic.py
        widget_grouped.py
```

```python
# mylib/gallery/__init__.py
from pathlib import Path

from sifti.gallery import SHARED, Entry, Gallery

DOCS = "https://github.com/me/mylib/blob/main/docs/"

GALLERY = Gallery(
    ref="mylib.gallery:GALLERY",  # where this object lives
    name="mylib",  # the bar's wordmark
    title="mylib gallery",
    entries=(
        Entry(
            "widget",  # its address: /components/widget
            "Widget",  # its name, as imported
            "Widgets",  # its category
            "Shows a widget.",  # what it's for, in a sentence
            "mylib.widgets.Widget",  # what's imported, and documented
            ("widget_basic", "widget_grouped"),  # its examples, in order
            guide="WIDGETS.md#widgets",  # its guide, under `docs`
        ),
    ),
    categories=("Widgets",),  # the side navigation's sections, in order
    examples="mylib.gallery.examples",
    intro="What mylib is, in a sentence or two.",
    links=(("Guides", DOCS), ("Repository", "https://github.com/me/mylib")),
    docs=DOCS,
    shared={**SHARED, "corpus": "the corpus to draw from"},
    run='pip install "mylib[gallery]", then python -m mylib.gallery',
    license="Apache-2.0, My Organization.",
)
```

```python
# mylib/gallery/__main__.py
from sifti.gallery.app import main

main("mylib.gallery:GALLERY")
```

**An example** is a module with a docstring (its caption), a function
`example()` returning what to show, and, if it needs any, its own callback
set, `callbacks` (a `sifti.callbacks.Callbacks`, installed as the gallery
starts). The page shows the file's code under the demo, without the
docstring, so write it as you'd want it read:

```python
"""A widget over three rows."""

from mylib.widgets import Widget


def example():
    return Widget([1, 2, 3], title="Three rows")
```

Example names are file names, unique within the gallery. Keep examples'
data small and made up, or seeded (sifti's are in `sifti.gallery.samples`),
so they run anywhere and draw the same each time.

## Props tables

Each component's props table comes from its signature, each argument
described by its docstring, in any of the ways sifti's docstrings say it:

- `name: what it is` (or `name, other: what they are`), up to its
  semicolon or the end of its sentence, at the docstring's start, after a
  sentence or clause, a bullet, or an opening parenthesis. An "Arguments:"
  paragraph at the end, `Arguments: data: the rows; title: its heading.`,
  catches the rest;
- `` `name`, what it is ``, as a clause;
- `` `name` is what it is ``.

What the docstring doesn't say, the gallery's `shared` descriptions do, by
argument name (sifti's `SHARED` covers what its charts' arguments mean).
A test keeps the tables complete:

```python
def test_every_argument_of_every_component_is_described():
    from mylib.gallery import GALLERY

    assert GALLERY.undescribed() == []  # ["Widget.wobble", ...] otherwise
```

## Running it

```bash
python -m mylib.gallery                 # http://localhost:8060
python -m mylib.gallery --port 8070     # any of sifti's server settings
python -m sifti.gallery --gallery mylib.gallery:GALLERY   # the same
```

It needs `sifti[gallery]` (the server, Mantine, charts, grids). The
gallery's address names each page (`/components/widget`), so a link to one
works.

## The static site

```bash
pip install "sifti[gallery-site]" && playwright install chromium
python -m sifti.gallery.site all --gallery mylib.gallery:GALLERY --out site
python -m sifti.gallery.site build --gallery mylib.gallery:GALLERY --placeholders --open
```

`shots` starts your gallery on a free port and photographs each example in
the light and dark themes, several at once; `build` writes the pages
(`site/index.html`), and needs neither a browser nor a server. `all` does
both. With `--placeholders`, `build` writes the pages from whatever pictures
`site/shots/` holds; without it, it refuses with any missing, naming them.
The site uses relative links only, so it works from disk and under any
path.

For the bars and the site's tab, give the gallery its logos:
`logos={"light": path, "dark": path, "mark": path}` (files in your
repository; the site copies them). The app's bar, which is always dark,
shows the dark logo in place of the name; the site's shows the logo for its
theme. Without them, both bars show the name. The app's bar switches
between the light and dark themes (`ThemeToggle`), the two the site
pictures.
For a README picture, give `site_url` (where you publish it) and
`showcase` (an entry's slug): the site also pictures that entry's whole
page, as `shots/page-<slug>-light.png` and `-dark.png`.

**Publishing on GitHub Pages:** copy sifti's
[`.github/workflows/pages.yml`](https://github.com/siftech/sifti/blob/main/.github/workflows/pages.yml),
with your command in place of `poe site-render`, and set the repository up
once as [DEVELOPMENT.md](DEVELOPMENT.md#the-gallery-site) says. It builds
on each version tag, so the site shows the release on PyPI.

## Checks worth copying

From sifti's own tests, each a few lines in yours:

- every entry imports, every example runs and shows its own code, every
  page draws (`tests/test_gallery.py`);
- every argument described (above);
- every link from your README and docs into your repository leads to a file
  that's there, and every `#section` to a heading (`tests/test_docs_links.py`,
  which checks the gallery's guide links too).
