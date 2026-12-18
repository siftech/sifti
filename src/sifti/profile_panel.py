"""The profile panel: what a person's profile holds (sifti.profile), for
them to see and undo. Where UserMenu's profile link goes.

    from sifti.profile_panel import ProfilePanel

    dash.register_page(__name__, path="/profile")


    def layout():
        return ProfilePanel()  # in a layout function: each person's own

Its Preferences tab lists each registered preference the person has saved,
its value and its default, by group: select rows to forget them (back to
their defaults), or reset them all. Its Pins tab lists what they've pinned
(select to unpin); its Recent tab, the work they've opened lately, each a
link that opens it (select to remove, or clear them all). A session
profile's panel says it lasts until the browser closes.

Needs sifti[mantine], profiles installed (mount_dash does), and sifti's own
callbacks (mount_dash, or sifti.install(app)); and sifti[grid] once a panel
is built (its tables), not to import this module, so an app's tests can
import pages that use it without Dash AG Grid.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from ._optional import require

dash = require("dash", extra="mantine")
dmc = require("dash_mantine_components", extra="mantine")

from dash import dcc, html  # noqa: E402  (must follow the require() checks above)

from . import profile as profiles  # noqa: E402
from .i18n import tr  # noqa: E402

# Pattern-matching id types, by the panel's name (a page could hold two).
PROFILE_GRID = "sifti-profile-preferences"
PROFILE_FORGET = "sifti-profile-forget"
PROFILE_RESET = "sifti-profile-reset"
PROFILE_PINS = "sifti-profile-pins"
PROFILE_UNPIN = "sifti-profile-unpin"
PROFILE_RECENT = "sifti-profile-recent"
PROFILE_REMOVE = "sifti-profile-remove"
PROFILE_CLEAR = "sifti-profile-clear"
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


# Between a row's kind and its id: a character neither uses.
_JOIN = "\x1f"


def _when(moment: float) -> str:
    """A moment, as the panel shows it: its date and time, in UTC."""
    return datetime.fromtimestamp(moment, UTC).strftime("%Y-%m-%d %H:%M UTC")


def pin_rows() -> list[dict[str, Any]]:
    """The current profile's pins, as the panel lists them: {key, kind,
    item, title, pinned}, latest first."""
    return [
        {
            "key": f"{found.kind}{_JOIN}{found.item}",
            "kind": found.kind,
            "item": found.item,
            "title": found.title or found.item,
            "pinned": _when(found.pinned),
        }
        for found in profiles.pins()
    ]


def _markdown_text(text: str) -> str:
    """Text safe inside a Markdown link's words."""
    return "".join("\\" + char if char in "\\[]()*_`<>" else char for char in text)


def recent_rows() -> list[dict[str, Any]]:
    """The current profile's recent work, as the panel lists it: {key, kind,
    title (a link that opens it, when there is one), opened}, latest
    first."""
    rows = []
    for entry in profiles.recent():
        words = _markdown_text(entry.title or entry.ref)
        rows.append(
            {
                "key": f"{entry.kind}{_JOIN}{entry.ref}",
                "kind": entry.kind,
                "title": f"[{words}](<{entry.href}>)" if entry.href else words,
                "opened": _when(entry.opened),
            },
        )
    return rows


def _actions(*buttons: Any) -> Any:
    return dmc.Group(list(buttons), gap="sm")


def _button(text: str, id: Any, *, color: str | None = None) -> Any:
    options: dict[str, Any] = {"id": id, "variant": "light", "size": "sm"}
    if color is not None:
        options["color"] = color
    return dmc.Button(text, **options)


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
    # Only now: Dash AG Grid is needed to draw the panel's tables, not to
    # import the module (an app's pages, and its tests, import it early).
    from .grid import Grid, label_column, text_column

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
            _actions(
                _button(tr("Forget selected"), {"type": PROFILE_FORGET, "name": name}),
                _button(
                    tr("Reset to defaults"),
                    {"type": PROFILE_RESET, "name": name},
                    color="red",
                ),
            ),
        ],
        gap="sm",
    )
    pinned = dmc.Stack(
        [
            Grid(
                pin_rows(),
                [
                    text_column("title", tr("Pinned")),
                    label_column("kind", tr("Kind"), width=140),
                    label_column("pinned", tr("When"), width=170),
                ],
                id={"type": PROFILE_PINS, "name": name},
                row_id="key",
                selection="multiple",
                max_lines=None,
                grid_options={"overlayNoRowsTemplate": tr("Nothing pinned yet.")},
            ),
            _actions(
                _button(tr("Unpin selected"), {"type": PROFILE_UNPIN, "name": name}),
            ),
        ],
        gap="sm",
    )
    lately = dmc.Stack(
        [
            Grid(
                recent_rows(),
                [
                    text_column("title", tr("Work"), cellRenderer="markdown"),
                    label_column("kind", tr("Kind"), width=140),
                    label_column("opened", tr("Opened"), width=170),
                ],
                id={"type": PROFILE_RECENT, "name": name},
                row_id="key",
                selection="multiple",
                max_lines=None,
                grid_options={"overlayNoRowsTemplate": tr("No recent work yet.")},
            ),
            _actions(
                _button(tr("Remove selected"), {"type": PROFILE_REMOVE, "name": name}),
                _button(
                    tr("Clear"),
                    {"type": PROFILE_CLEAR, "name": name},
                    color="red",
                ),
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
                dmc.TabsList(
                    [
                        dmc.TabsTab(tr("Preferences"), value="preferences"),
                        dmc.TabsTab(tr("Pins"), value="pins"),
                        dmc.TabsTab(tr("Recent"), value="recent"),
                    ],
                ),
                dmc.TabsPanel(preferences, value="preferences", pt="sm"),
                dmc.TabsPanel(pinned, value="pins", pt="sm"),
                dmc.TabsPanel(lately, value="recent", pt="sm"),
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


def _keys(selected: list[dict[str, Any]] | None) -> list[tuple[str, str]]:
    """The (kind, id) pairs of the rows selected."""
    pairs = []
    for row in selected or []:
        kind, _, item = str(row.get("key", "")).partition(_JOIN)
        if kind:
            pairs.append((kind, item))
    return pairs


def unpin_selected(selected: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    """The Pins tab's button: unpin the rows selected; the rows to show."""
    for kind, item in _keys(selected):
        profiles.unpin(kind, item)
    return pin_rows()


def remove_or_clear(
    selected: list[dict[str, Any]] | None,
    triggered: str | None,
) -> list[dict[str, Any]]:
    """The Recent tab's buttons: remove the rows selected, or clear them
    all; the rows to show."""
    if triggered == PROFILE_CLEAR:
        profiles.forget_recent()
    else:
        profiles.forget_recent(_keys(selected))
    return recent_rows()


def _clear_cookies(redrawn: list[str], response: Any = None) -> None:
    """Clear the cookies the theme and language fall back to, for those
    forgotten: otherwise the cookie would bring the choice straight back.
    Expired with set_cookie (empty, max_age 0), which every Dash's callback
    response has, as set_user_theme uses it; Dash 4's has no
    delete_cookie."""
    from .i18n import DEFAULT_COOKIE
    from .theme import THEME_COOKIE, _theme_cookie

    names = {
        profiles.THEME_PREFERENCE: _theme_cookie or THEME_COOKIE,
        profiles.LANGUAGE_PREFERENCE: DEFAULT_COOKIE,
    }
    if response is None:
        response = dash.callback_context.response
    for key in redrawn:
        response.set_cookie(names[key], "", max_age=0, samesite="Lax")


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

    @sifti_callback(
        Output({"type": PROFILE_PINS, "name": MATCH}, "rowData"),
        Input({"type": PROFILE_UNPIN, "name": MATCH}, "n_clicks"),
        State({"type": PROFILE_PINS, "name": MATCH}, "selectedRows"),
        prevent_initial_call=True,
    )
    def _profile_unpin(clicks: Any, selected: list[dict[str, Any]] | None) -> Any:
        return unpin_selected(selected)

    @sifti_callback(
        Output({"type": PROFILE_RECENT, "name": MATCH}, "rowData"),
        Input({"type": PROFILE_REMOVE, "name": MATCH}, "n_clicks"),
        Input({"type": PROFILE_CLEAR, "name": MATCH}, "n_clicks"),
        State({"type": PROFILE_RECENT, "name": MATCH}, "selectedRows"),
        prevent_initial_call=True,
    )
    def _profile_recent(
        remove_clicks: Any,
        clear_clicks: Any,
        selected: list[dict[str, Any]] | None,
    ) -> Any:
        triggered = dash.ctx.triggered_id
        kind = triggered.get("type") if isinstance(triggered, dict) else None
        return remove_or_clear(selected, kind)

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
