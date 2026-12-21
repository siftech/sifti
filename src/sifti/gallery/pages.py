"""The gallery's pages, drawn from its catalog: Home (every component, by
category), each component's page (what it's for, how to import it, its
examples with their code, and its props), and a plain page for anything
else."""

from __future__ import annotations

from typing import Any

import dash_mantine_components as dmc
from dash import html

from sifti.dash import CodeView, Panel
from sifti.gallery.catalog import CATALOG, CATEGORIES, DOCS, Entry, example, props


def page_for(path: str | None) -> Any:
    """The page at `path`: Home at "/", a component's at its address, and
    "not found" for the rest."""
    from sifti.gallery.catalog import entry_at

    if path in (None, "", "/"):
        return home_page()
    entry = entry_at(path)
    return entry_page(entry) if entry is not None else not_found(path)


def home_page() -> Any:
    """Every component, by category, each a card linking its page."""
    return dmc.Stack(
        [
            dmc.Title("sifti", order=1),
            dmc.Text(
                "SIFT's interface kit for Dash: components, charts, themes, and "
                "a server. Each page here shows a component working, the code "
                "that drew it, and what it takes.",
                c="dimmed",
                maw=720,
            ),
            dmc.Group(
                [
                    dmc.Anchor(
                        "Getting started",
                        href=f"{DOCS}GETTING-STARTED.md",
                        target="_blank",
                    ),
                    dmc.Anchor(
                        "Guides",
                        href=DOCS.replace("/blob/", "/tree/"),
                        target="_blank",
                    ),
                ],
            ),
            *[_category(category) for category in CATEGORIES],
        ],
        gap="md",
    )


def _category(category: str) -> Any:
    entries = [entry for entry in CATALOG if entry.category == category]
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


def entry_page(entry: Entry) -> Any:
    """A component's page: what it's for, its import, its examples (each a
    demo and its code), and its props."""
    header = [
        dmc.Text(entry.category, size="sm", c="dimmed", tt="uppercase", fw=700),
        dmc.Title(entry.name, order=1),
        dmc.Text(entry.summary, maw=760),
        CodeView(f"from {entry.module} import {entry.name}", "python", copy=True),
    ]
    if entry.guide:
        header.append(
            dmc.Anchor(
                "Its guide",
                href=f"{DOCS}{entry.guide}",
                target="_blank",
                size="sm",
            ),
        )
    shown = [_example(name, index) for index, name in enumerate(entry.examples)]
    return dmc.Stack(
        [
            *header,
            dmc.Title("Examples", order=2, mt="lg"),
            *shown,
            dmc.Title("Props", order=2, mt="lg"),
            props_table(entry),
        ],
        gap="sm",
    )


def _example(name: str, index: int) -> Any:
    """One example: its caption, then a demo and its code, in tabs. An
    example that fails says so in its place, rather than taking the page
    with it."""
    shown = example(name)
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
                    # (tools/gallery_site.py) can photograph just it.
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


def props_table(entry: Entry) -> Any:
    """The component's arguments: name, type, default, and what its
    docstring says of each."""
    rows = [
        dmc.TableTr(
            [
                dmc.TableTd(dmc.Code(prop.name)),
                dmc.TableTd(dmc.Text(prop.annotation, size="xs", ff="monospace")),
                dmc.TableTd(dmc.Text(prop.default, size="xs", ff="monospace")),
                dmc.TableTd(dmc.Text(prop.description, size="sm")),
            ],
        )
        for prop in props(entry)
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
