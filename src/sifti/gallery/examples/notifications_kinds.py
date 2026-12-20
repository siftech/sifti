"""Notifications, from any callback (background ones too): notify() shows
them in the page's NotificationCenter, which every sifti app has."""

import dash_mantine_components as dmc
from dash import Input, ctx

from sifti.callbacks import Callbacks
from sifti.notifications import error, info, notify, success, warning

callbacks = Callbacks("notifications example")  # an app's own set

KINDS = {"success": success, "info": info, "warning": warning, "error": error}


def example():
    return dmc.Group(
        [
            dmc.Button(kind.title(), id=f"gallery-notify-{kind}", variant="light")
            for kind in KINDS
        ],
    )


@callbacks.callback(
    [Input(f"gallery-notify-{kind}", "n_clicks") for kind in KINDS],
    prevent_initial_call=True,
)
def show(*clicks):
    kind = ctx.triggered_id.removeprefix("gallery-notify-")  # which button
    notify(KINDS[kind](f"A {kind} notification.", title=kind.title()))
