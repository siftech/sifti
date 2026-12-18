"""The profile panel: what a person's profile holds (sifti.profile), for
them to see and undo. Where UserMenu's profile link goes.

    from sifti.profile_panel import ProfilePanel

    dash.register_page(__name__, path="/profile")


    def layout():
        return ProfilePanel()  # in a layout function: each person's own

Its Preferences tab lists each registered preference the person has saved,
its value and its default, by group: select rows to forget them (back to
their defaults), or reset them all. A session profile's panel says it lasts
until the browser closes. Pins and recent work get tabs of their own in
sifti 0.28.0.

Needs sifti[mantine] and sifti[grid], profiles installed (mount_dash does),
and sifti's own callbacks (mount_dash, or sifti.install(app)).
"""

from __future__ import annotations

from typing import Any

from ._optional import require

dash = require("dash", extra="grid")
dmc = require("dash_mantine_components", extra="mantine")

from dash import dcc, html  # noqa: E402  (must follow the require() checks above)

from . import profile as profiles  # noqa: E402
from .grid import Grid, label_column, text_column  # noqa: E402
from .i18n import tr  # noqa: E402

# Pattern-matching id types, by the panel's name (a page could hold two).
PROFILE_GRID = "sifti-profile-preferences"
PROFILE_FORGET = "sifti-profile-forget"
PROFILE_RESET = "sifti-profile-reset"
PROFILE_REDRAW = "sifti-profile-redraw"  # the server says: draw again
PROFILE_RELOAD = "sifti-profile-reload"  # the browser reloads (a sink)
# Preferences whose change shows only once the page is drawn again: the
# theme's colors and the language's words are set as components are drawn.
REDRAWN = (profiles.THEME_PREFERENCE, profiles.LANGUAGE_PREFERENCE)


def preference_rows() -> list[dict[str, Any]]:
    """The current profile's saved preferences, as the panel lists them:
    {key, group, setting, value, default}, in registration order, labels and
    groups in the reader's language."""
    registered = profiles.registered_preferences()
    rows = []
    for key, value in profiles.saved_preferences().items():
        spec = registered[key]
        rows.append(
            {
                "key": key,
                "group": tr(spec.group) if spec.group else "",
                "setting": tr(spec.label) if spec.label else key,
                "value": spec.shown(value),
                "default": (
                    spec.shown(spec.default)
                    if spec.default is not None
                    else tr("the app's default")
                ),
            },
        )
    return rows


def ProfilePanel(*, name: str = "profile") -> Any:
    """The person's profile: a tab of their saved preferences (forget some,
    or reset them all). name: the panel's key, for a page with more than
    one. Build it in a layout function, so it shows each person's own."""
    if profiles.current_owner() is None:
        return dmc.Text(
            tr("Nothing can be kept for you here: sign in to keep your preferences."),
            c="dimmed",
            size="sm",
        )
    preferences = dmc.Stack(
        [
            Grid(
                preference_rows(),
                [
                    label_column("group", tr("Group"), width=140),
                    text_column("setting", tr("Setting")),
                    text_column("value", tr("Value")),
                    text_column("default", tr("Default")),
                ],
                id={"type": PROFILE_GRID, "name": name},
                row_id="key",
                selection="multiple",
                max_lines=None,
                grid_options={
                    "overlayNoRowsTemplate": tr(
                        "Nothing saved: every preference is at its default.",
                    ),
                },
            ),
            dmc.Group(
                [
                    dmc.Button(
                        tr("Forget selected"),
                        id={"type": PROFILE_FORGET, "name": name},
                        variant="light",
                        size="sm",
                    ),
                    dmc.Button(
                        tr("Reset to defaults"),
                        id={"type": PROFILE_RESET, "name": name},
                        variant="light",
                        color="red",
                        size="sm",
                    ),
                ],
                gap="sm",
            ),
        ],
        gap="sm",
    )
    parts: list[Any] = []
    if profiles.is_session_profile():
        parts.append(
            dmc.Text(
                tr(
                    "You aren't signed in: this profile lasts until you close "
                    "the browser.",
                ),
                c="dimmed",
                size="sm",
            ),
        )
    parts.append(
        dmc.Tabs(
            [
                dmc.TabsList([dmc.TabsTab(tr("Preferences"), value="preferences")]),
                dmc.TabsPanel(preferences, value="preferences", pt="sm"),
            ],
            value="preferences",
        ),
    )
    parts.append(dcc.Store(id={"type": PROFILE_REDRAW, "name": name}))
    parts.append(dcc.Store(id={"type": PROFILE_RELOAD, "name": name}))
    return html.Div(parts, className="sifti-profile-panel")


def forget_or_reset(
    forget_clicks: Any,
    reset_clicks: Any,
    selected: list[dict[str, Any]] | None,
    triggered: str | None,
) -> tuple[list[dict[str, Any]], list[str]]:
    """The panel's buttons: forget the selected rows' preferences, or reset
    them all. Returns the rows to show, and the preferences forgotten that
    change how the page is drawn (the theme, the language): the page is
    drawn again, and their cookies cleared too."""
    before = profiles.saved_preferences()
    if triggered == PROFILE_RESET:
        profiles.reset_preferences()
        touched = set(before)
    else:
        touched = {row["key"] for row in selected or [] if "key" in row}
        profiles.forget_preferences(touched)
    redrawn = [key for key in REDRAWN if key in touched and key in before]
    return preference_rows(), redrawn


def _clear_cookies(redrawn: list[str]) -> None:
    """Clear the cookies the theme and language fall back to, for those
    forgotten: otherwise the cookie would bring the choice straight back."""
    from .i18n import DEFAULT_COOKIE
    from .theme import THEME_COOKIE, _theme_cookie

    names = {
        profiles.THEME_PREFERENCE: _theme_cookie or THEME_COOKIE,
        profiles.LANGUAGE_PREFERENCE: DEFAULT_COOKIE,
    }
    response = dash.callback_context.response
    for key in redrawn:
        response.delete_cookie(names[key])


def _register_profile_panel() -> None:
    """The panel's callbacks, on sifti's own list: its buttons (the server
    forgets), then the page reloaded when that changed how it's drawn."""
    from dash import MATCH, Input, Output, State

    from .callbacks import sifti_callback, sifti_clientside_callback

    @sifti_callback(
        Output({"type": PROFILE_GRID, "name": MATCH}, "rowData"),
        Output({"type": PROFILE_REDRAW, "name": MATCH}, "data"),
        Input({"type": PROFILE_FORGET, "name": MATCH}, "n_clicks"),
        Input({"type": PROFILE_RESET, "name": MATCH}, "n_clicks"),
        State({"type": PROFILE_GRID, "name": MATCH}, "selectedRows"),
        prevent_initial_call=True,
    )
    def _profile_buttons(
        forget_clicks: Any,
        reset_clicks: Any,
        selected: list[dict[str, Any]] | None,
    ) -> Any:
        triggered = dash.ctx.triggered_id
        kind = triggered.get("type") if isinstance(triggered, dict) else None
        rows, redrawn = forget_or_reset(forget_clicks, reset_clicks, selected, kind)
        if not redrawn:
            return rows, dash.no_update
        _clear_cookies(redrawn)
        return rows, True

    sifti_clientside_callback(
        """
        function (redraw) {
            if (redraw) {
                window.location.reload();  // drawn again, as now chosen
            }
            return window.dash_clientside.no_update;
        }
        """,
        Output({"type": PROFILE_RELOAD, "name": MATCH}, "data"),
        Input({"type": PROFILE_REDRAW, "name": MATCH}, "data"),
        prevent_initial_call=True,
    )


_register_profile_panel()
