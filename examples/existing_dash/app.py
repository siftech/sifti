"""A Dash app you already have (dash.Dash, its own server), using sifti's
components: the few lines it needs, each marked "sifti:" below.

    pip install "sifti[all]"
    python app.py                      # Dash's own server, http://localhost:8050
    python -m sifti.check app:app      # what's missing, if anything

mount_dash does all of this for an app it makes; an app made with dash.Dash
itself does it by hand, once, at startup. sifti.check.check_app(app) says
what's still missing, in plain sentences: run it after a change, or keep it
in a test (assert not check_app(app)).
"""

from __future__ import annotations

import dash
import dash_mantine_components as dmc
from dash import Input, Output, callback

import sifti
from sifti.i18n import install_locale
from sifti.mantine import ThemeChooser
from sifti.notifications import NotificationCenter, notify, success
from sifti.rings import ScoreRing
from sifti.server import provided, resolve_react_version, set_react_version
from sifti.theme import install_theme

# sifti: Mantine Components 3 runs on React 19; Dash serves 18 unless asked.
# Before making the app.
react = resolve_react_version(dmc)
if react:
    set_react_version(dash, react)

app = dash.Dash(__name__, title="An existing Dash app")
server = app.server  # Flask: what Dash serves from

sifti.install(app)  # sifti: its own callbacks (sheets, pins, chat, ...)
install_theme(server)  # sifti: each person's theme (ThemeChooser), per request
install_locale(server)  # sifti: each person's language, per request


def layout():
    """The app's layout, as before; then wrapped in Mantine's provider."""
    return [
        NotificationCenter(),  # sifti: where notify()'s messages appear
        dmc.Container(
            [
                dmc.Group([dmc.Title("An existing Dash app", order=3), ThemeChooser()]),
                ScoreRing(0.72, name="Confidence", tooltip=True),
                dmc.Button("Say hello", id="hello"),
            ],
            py="md",
        ),
    ]


# sifti: Mantine's provider around the layout, in each person's light or
# dark scheme (a layout function stays a function).
app.layout = provided(dmc, layout)


@callback(Output("hello", "children"), Input("hello", "n_clicks"))
def hello(clicks):
    if clicks:
        notify(success("Hello from sifti."))
    return "Say hello"


if __name__ == "__main__":
    app.run(debug=True, port=8050)
