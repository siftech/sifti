"""A titled container for anything, with a description, papered (on a
card), and folding away when it isn't needed."""

import dash_mantine_components as dmc

from sifti.dash import Panel


def example():
    return Panel(
        dmc.Text("Whatever the panel holds: a chart, a table, a form."),
        title="Sources",
        description="Where the documents came from.",
        papered=True,
        collapsible=True,
    )
