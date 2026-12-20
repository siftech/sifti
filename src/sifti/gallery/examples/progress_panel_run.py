"""A long task's progress, from a background callback: a bar, and each step
with when it started and how long it took."""

import time

import dash_mantine_components as dmc
from dash import Input, Output

from sifti.callbacks import Callbacks
from sifti.mantine import (
    ProgressPanel,
    progress_log,
    progress_outputs,
    progress_running,
)

callbacks = Callbacks("progress example")  # an app's own set

STEPS = ["Loading documents", "Chunking", "Embedding", "Scoring claims"]


def example():
    return dmc.Stack(
        [
            dmc.Button("Run", id="gallery-progress-run", w=120),
            ProgressPanel("gallery-progress", title="Progress", log_height=220),
        ],
    )


@callbacks.callback(
    Output("gallery-progress-run", "children"),
    Input("gallery-progress-run", "n_clicks"),
    background=True,
    progress=progress_outputs("gallery-progress"),
    running=[
        (Output("gallery-progress-run", "loading"), True, False),
        *progress_running("gallery-progress"),
    ],
    prevent_initial_call=True,
)
def run(set_progress, clicks):
    log = progress_log(set_progress)
    for index, step in enumerate(STEPS):
        log.step(step, fraction=index / len(STEPS))
        time.sleep(0.8)  # the work
    log.finish("Done")
    return "Run again"
