"""The written docs' links lead somewhere: every link from the README and
docs/ into the repository names a file that's here, and every #section a
heading that exists, as GitHub makes its anchors. The gallery's links into
the guides too. (Shrinking a guide, or renaming a heading, breaks links
silently otherwise: GitHub opens the page at its top.)"""

import re
from collections import Counter
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
DOCS = [
    ROOT / "README.md",
    ROOT / "CONTRIBUTING.md",
    ROOT / "SECURITY.md",
    *sorted((ROOT / "docs").glob("*.md")),
]
# The repository's own files, by full URL (as the README writes them, so
# PyPI can follow them): read as paths from the repository's top.
OWN = re.compile(r"^https://github\.com/siftech/sifti/(?:blob|tree)/main/(.*)$")
LINK = re.compile(r"\]\(([^)\s]+)\)")
FENCE = re.compile(r"^(```|~~~)")


def anchors_of(markdown):
    """The #anchors GitHub gives a document's headings: lowercased, without
    punctuation (hyphens and underscores stay), spaces as hyphens, and a
    heading repeated gets -1, -2, ..."""
    found, seen, fenced = set(), Counter(), False
    for line in markdown.splitlines():
        if FENCE.match(line.strip()):
            fenced = not fenced
            continue
        heading = re.match(r"^#{1,6}\s+(.*?)\s*#*\s*$", line)
        if fenced or heading is None:
            continue
        text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", heading.group(1))  # links
        slug = re.sub(r"[^\w\- ]", "", text.lower()).replace(" ", "-")
        found.add(f"{slug}-{seen[slug]}" if seen[slug] else slug)
        seen[slug] += 1
    return found


def target_of(document, link):
    """Where a link leads in the repository, and its #anchor; None for a
    link leaving it."""
    own = OWN.match(link)
    if own:
        path, base = own.group(1), ROOT
    elif re.match(r"^[a-z]+:", link):
        return None  # another site, or mailto:
    else:
        path, base = link, document.parent
    path, _, anchor = path.partition("#")
    return (base / path if path else document).resolve(), anchor


def links_in(document):
    """Each link a document makes, with its line, outside code blocks."""
    fenced = False
    for number, line in enumerate(document.read_text("utf-8").splitlines(), 1):
        if FENCE.match(line.strip()):
            fenced = not fenced
            continue
        if not fenced:
            for link in LINK.findall(line):
                yield number, link


@pytest.mark.parametrize("document", DOCS, ids=lambda path: path.name)
def test_every_link_into_the_repository_leads_somewhere(document):
    broken = []
    for number, link in links_in(document):
        target = target_of(document, link)
        if target is None:
            continue
        path, anchor = target
        if not path.exists():
            broken.append(f"line {number}: {link} (no such file)")
        elif anchor and path.suffix == ".md":
            if anchor not in anchors_of(path.read_text("utf-8")):
                broken.append(f"line {number}: {link} (no such section)")
    assert broken == []


def test_the_anchor_reader_makes_anchors_as_github_does():
    markdown = (
        "# Getting started\n## 2. Pages and a feature (examples/pages)\n"
        "## Callback sets: an app's own callbacks\n## Notes\n## Notes\n"
        "```\n# not a heading\n```\n## `Grid` and [links](x.md)\n"
    )
    assert anchors_of(markdown) == {
        "getting-started",
        "2-pages-and-a-feature-examplespages",
        "callback-sets-an-apps-own-callbacks",
        "notes",
        "notes-1",
        "grid-and-links",
    }


def test_the_gallerys_links_into_the_guides_lead_to_their_sections():
    pytest.importorskip("dash_mantine_components")
    from sifti.gallery.catalog import CATALOG

    broken = []
    for entry in CATALOG:
        if not entry.guide:
            continue
        page, _, anchor = entry.guide.partition("#")
        path = ROOT / "docs" / page
        if not path.is_file():
            broken.append(f"{entry.name}: {entry.guide} (no such file)")
        elif anchor and anchor not in anchors_of(path.read_text("utf-8")):
            broken.append(f"{entry.name}: {entry.guide} (no such section)")
    assert broken == []
