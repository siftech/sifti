"""A gallery's pages, drawn from its catalog: Home (every component, by
category), each component's page (what it's for, how to import it, its
examples with their code, and its props), and a plain page for anything
else. Each takes the gallery (sifti.gallery.core.Gallery), sifti's own by
default."""

from __future__ import annotations

from typing import Any

import dash_mantine_components as dmc
from dash import html

from sifti.dash import CodeView, Panel
from sifti.gallery.core import Entry, Gallery


def _chosen(gallery: Gallery | None) -> Gallery:
    if gallery is not None:
        return gallery
    from sifti.gallery.catalog import SIFTI

    return SIFTI


def page_for(path: str | None, gallery: Gallery | None = None) -> Any:
    """The page at `path`: Home at "/", a component's at its address, and
    "not found" for the rest."""
    gallery = _chosen(gallery)
    if path in (None, "", "/"):
        return home_page(gallery)
    entry = gallery.entry_at(path)
    return entry_page(entry, gallery) if entry is not None else not_found(path)


def home_page(gallery: Gallery | None = None) -> Any:
    """Every component, by category, each a card linking its page."""
    gallery = _chosen(gallery)
    return dmc.Stack(
        [
            dmc.Title(gallery.name, order=1),
            dmc.Text(gallery.intro, c="dimmed", maw=720) if gallery.intro else None,
            dmc.Group(
                [
                    dmc.Anchor(label, href=address, target="_blank")
                    for label, address in gallery.links
                ],
            ),
            *[_category(category, gallery) for category in gallery.categories],
        ],
        gap="md",
    )


def _category(category: str, gallery: Gallery) -> Any:
    entries = [entry for entry in gallery.entries if entry.category == category]
    return dmc.Stack(
        [
            dmc.Title(category, order=3, mt="md"),
            dmc.SimpleGrid(
                [_card(entry) for entry in entries],
                cols={"base": 1, "sm": 2, "lg": 3},
            ),
        ],
        gap="xs",
    )


def _card(entry: Entry) -> Any:
    return dmc.Anchor(
        dmc.Paper(
            [
                dmc.Text(entry.name, fw=700),
                dmc.Text(entry.summary, size="sm", c="dimmed"),
            ],
            withBorder=True,
            p="md",
            h="100%",
        ),
        href=entry.href,
        underline="never",
        c="inherit",
    )


def entry_page(entry: Entry, gallery: Gallery | None = None) -> Any:
    """A component's page: what it's for, its import, its examples (each a
    demo and its code), and its props."""
    gallery = _chosen(gallery)
    header = [
        dmc.Text(entry.category, size="sm", c="dimmed", tt="uppercase", fw=700),
        dmc.Title(entry.name, order=1),
        dmc.Text(entry.summary, maw=760),
        CodeView(f"from {entry.module} import {entry.name}", "python", copy=True),
    ]
    if entry.guide and gallery.docs:
        header.append(
            dmc.Anchor(
                "Its guide",
                href=f"{gallery.docs}{entry.guide}",
                target="_blank",
                size="sm",
            ),
        )
    shown = [_example(name, gallery) for name in entry.examples]
    return dmc.Stack(
        [
            *header,
            dmc.Title("Examples", order=2, mt="lg"),
            *shown,
            dmc.Title("Props", order=2, mt="lg"),
            props_table(entry, gallery),
        ],
        gap="sm",
    )


def _example(name: str, gallery: Gallery) -> Any:
    """One example: its caption, then a demo and its code, in tabs. An
    example that fails says so in its place, rather than taking the page
    with it."""
    shown = gallery.example(name)
    try:
        demo = shown.draw()
    except Exception as problem:  # say what broke, keep the page
        demo = dmc.Alert(
            f"{type(problem).__name__}: {problem}",
            title="This example failed",
            color="red",
        )
    return Panel(
        dmc.Tabs(
            [
                dmc.TabsList(
                    [
                        dmc.TabsTab("Demo", value="demo"),
                        dmc.TabsTab("Code", value="code"),
                    ],
                ),
                dmc.TabsPanel(
                    # The demo alone carries an id, so the gallery's site
                    # (sifti.gallery.site) can photograph just it.
                    html.Div(
                        html.Div(demo, id=f"gallery-demo-{name}"),
                        style={"paddingTop": 12},
                    ),
                    value="demo",
                ),
                dmc.TabsPanel(
                    html.Div(
                        CodeView(shown.code, "python", max_height=None),
                        style={"paddingTop": 12},
                    ),
                    value="code",
                ),
            ],
            value="demo",
            id=f"gallery-example-{name}",
        ),
        title=shown.caption,
        papered=True,
    )


def props_table(entry: Entry, gallery: Gallery | None = None) -> Any:
    """The component's arguments: name, type, default, and what its
    docstring says of each."""
    gallery = _chosen(gallery)
    rows = [
        dmc.TableTr(
            [
                dmc.TableTd(dmc.Code(prop.name)),
                dmc.TableTd(dmc.Text(prop.annotation, size="xs", ff="monospace")),
                dmc.TableTd(dmc.Text(prop.default, size="xs", ff="monospace")),
                dmc.TableTd(dmc.Text(prop.description, size="sm")),
            ],
        )
        for prop in gallery.props(entry)
    ]
    head = dmc.TableThead(
        dmc.TableTr(
            [
                dmc.TableTh(column)
                for column in ("Name", "Type", "Default", "Description")
            ],
        ),
    )
    return dmc.TableScrollContainer(
        dmc.Table([head, dmc.TableTbody(rows)], striped=True, verticalSpacing="xs"),
        minWidth=720,
    )


def not_found(path: str) -> Any:
    return dmc.Stack(
        [
            dmc.Title("Not found", order=2),
            dmc.Text(f"There's no page at {path}."),
            dmc.Anchor("Home", href="/"),
        ],
    )
