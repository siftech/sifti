"""Optional Mantine extras, for apps that already use dash-mantine-components.

The core wrappers in `sifti.dash` don't need Mantine. Install these with
`pip install 'sifti[mantine]'`. Since dash-mantine-components 0.14, every Mantine
component must sit inside a `dmc.MantineProvider` in the app layout.
"""

from __future__ import annotations

import json
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from . import users as _users
from ._optional import require
from .theme import Theme, current_theme

dmc = require("dash_mantine_components", extra="mantine")
# Imported now, not when an icon is first drawn: Dash sends a component
# library's code to the browser only if it was imported before the page was
# served, so an icon first made in a callback (a notification's, say) would
# otherwise reach a browser that can't draw it.
iconify = require("dash_iconify", extra="mantine")


def Alert(
    message: Any,
    *,
    title: str | None = None,
    c: str = "blue",
    h: int | str | None = None,
    w: int | str | None = None,
    id: str | dict[str, Any] | None = None,
    theme: Theme | None = None,
) -> Any:
    """A Mantine alert. `c` is the alert's Mantine accent color ("red", "yellow").

    Arguments: message: the alert's text, or components; title: its title, in bold.
    """
    app = current_theme(theme).app
    alert_arguments: dict[str, Any] = {
        "title": title,
        # Mantine also has a style prop named `c` meaning *text* color; ours maps
        # to `color` so `c` keeps one meaning across sifti.
        "color": c,
        "style": {"fontFamily": app.font_family},
    }
    for dimension, value in (("h", h), ("w", w)):
        if value is not None:
            alert_arguments[dimension] = value
    if id is not None:
        alert_arguments["id"] = id
    return dmc.Alert(message, **alert_arguments)


# ------------------------------------------------------------------ icons


def Icon(icon: str, **props: Any) -> Any:
    """An icon by its Iconify name ("tabler:info-circle"), as
    dash_iconify.DashIconify, so apps needn't import it themselves. Other
    keyword arguments (width, color, ...) pass through."""
    return iconify.DashIconify(icon=icon, **props)


# ---------------------------------------------------------------- nuggets

# "nugget" is each chip itself: every nugget has one, whatever pieces it has.
NUGGET_PIECES = ("nugget", "check", "info", "delete")


def Nuggets(
    id: str,
    data: Sequence[Mapping[str, Any]],
    *,
    name_key: str = "name",
    info: bool = True,
    checkbox: bool = True,
    checked: bool | Collection[str] = True,
    delete: bool = False,
    shadow: str | int = "xs",
    label: str | None = None,
    description: str | None = None,
    sort: bool = True,
    p: int = 5,
    ps: int = 3,
    pe: int = 3,
    bg: str | None = None,
    check_color: str | None = None,
    info_icon: str = "tabler:info-circle",
    delete_icon: str = "tabler:trash-x",
    theme: Theme | None = None,
    **panel_options: Any,
) -> Any:
    """A group of nuggets: small rounded chips, one per item of `data`, each
    with an optional checkbox, its name (or the item's own "children"), and
    optional info and delete icons. An item's "color" fills its chip.

    info, checkbox, and delete are the group's defaults; an item's own
    "info", "checkbox", or "delete" key overrides them for that nugget:
    {"name": "nato", "info": False} has no info icon.

    Each piece's id is {"type": id, "index": position, "name": name,
    "piece": "check" | "info" | "delete"}, and each chip's own the same with
    "piece": "nugget": callbacks match them with nugget_pattern(id, piece),
    and read them with nugget_names, checked_nuggets, and clicked_nugget.
    Names are the stable key (positions follow the sorted order);
    non-ASCII names are encoded, as next_id does (from_id decodes).

    checked: True or False for every checkbox, or the names to start
    checked. Colors default to the theme's. label, description, and other
    keyword arguments go to the surrounding Panel.

    Arguments: name_key: the key of each item's name; info: an info icon on each chip;
    checkbox: a checkbox on each chip; delete: a delete icon on each chip; shadow: the
    chips' shadow (Mantine's sizes); label: the group's title; description: a muted line
    under the title; sort: sorts the chips by name; check_color: the checkboxes' color
    (default: the theme's marks); info_icon: the info icon (an Iconify name);
    delete_icon: the delete icon (an Iconify name).
    """
    from .dash import Panel
    from .ids import id_values_safe

    app = current_theme(theme).app
    items = list(data)
    if sort:
        items.sort(key=lambda item: str(item[name_key]).casefold())
    starts_checked = (
        (lambda name: checked) if isinstance(checked, bool) else checked.__contains__
    )

    def piece_id(index: int, name: str, piece: str) -> dict[str, Any]:
        return id_values_safe(
            {"type": id, "index": index, "name": name, "piece": piece},
        )

    def icon_button(index: int, name: str, piece: str, icon: str, color: str) -> Any:
        return dmc.ActionIcon(
            Icon(icon),
            id=piece_id(index, name, piece),
            variant="subtle",
            color=color,
            size="xs",
            radius="md",
            p=0,
            m=0,
        )

    nuggets = []
    for index, item in enumerate(items):
        name = str(item[name_key])
        parts: list[Any] = []
        # The group's settings, unless the item says otherwise.
        has_checkbox = item.get("checkbox", checkbox)
        has_info = item.get("info", info)
        has_delete = item.get("delete", delete)
        if has_checkbox:
            parts.append(
                dmc.Checkbox(
                    id=piece_id(index, name, "check"),
                    color=check_color or app.marks,
                    variant="light",
                    size=14,
                    radius="md",
                    checked=bool(starts_checked(name)),
                ),
            )
        if item.get("children"):
            children = item["children"]
            many = isinstance(children, (list, tuple))
            parts += list(children) if many else [children]
        else:
            parts.append(dmc.Text(name, size="xs"))
        if has_info:
            parts.append(icon_button(index, name, "info", info_icon, app.heading))
        if has_delete:
            parts.append(icon_button(index, name, "delete", delete_icon, app.text))
        nuggets.append(
            dmc.Paper(
                dmc.Group(
                    parts,
                    gap=3,
                    justify="center",
                    align="center",
                    wrap="nowrap",
                ),
                radius="lg",
                ps=ps,
                pe=pe,
                pt=1,
                pb=1,
                m=0,
                shadow=shadow,
                bg=item.get("color", app.surface),
                withBorder=True,
                id=piece_id(index, name, "nugget"),  # every nugget findable
            ),
        )
    tray = dmc.Paper(
        dmc.Group(nuggets, gap=p),
        radius="sm",
        bg=bg or current_theme(theme).neutral,
        shadow="none",
        p=p,
        withBorder=True,
    )
    return Panel(
        tray,
        title=label,
        description=description,
        theme=theme,
        **panel_options,
    )


def nugget_pattern(id: str, piece: str = "check") -> dict[str, Any]:
    """The pattern matching every nugget's `piece` in the group `id`, for a
    callback's Input or State:

        State(nugget_pattern("topic_nugget", "check"), "checked")
        Input(nugget_pattern("topic_nugget", "delete"), "n_clicks")
    """
    from dash import ALL

    if piece not in NUGGET_PIECES:
        raise ValueError(f"nugget pieces are {', '.join(NUGGET_PIECES)}; got {piece!r}")
    return {"type": id, "index": ALL, "name": ALL, "piece": piece}


def nugget_names(id: str, *, grouping: Any = None) -> list[str]:
    """The names of every nugget in the group, in display order, from the
    callback context: the callback needs
    State(nugget_pattern(id, "nugget"), "id")."""
    from .dash import context_entries
    from .ids import from_id

    entries = context_entries(grouping=grouping, type=id, piece="nugget")
    ordered = sorted(entries, key=lambda entry: entry["id"].get("index", 0))
    return list(dict.fromkeys(from_id(entry["id"]["name"]) for entry in ordered))


def checked_nuggets(id: str, *, grouping: Any = None) -> list[str]:
    """The names of the group's checked nuggets, from the callback context:
    the callback needs State(nugget_pattern(id, "check"), "checked")."""
    from .dash import context_entries
    from .ids import from_id

    entries = context_entries(grouping=grouping, prop="checked", type=id, piece="check")
    return [from_id(entry["id"]["name"]) for entry in entries if entry["value"]]


def clicked_nugget(
    id: str,
    piece: str = "delete",
    *,
    triggered: Any = None,
) -> str | None:
    """The name of the nugget whose `piece` ("delete" or "info") triggered
    the callback, or None: another input did, or nothing was clicked (Dash
    can fire as nuggets are first drawn, with no clicks)."""
    import dash

    from .ids import from_id

    fired = dash.ctx.triggered if triggered is None else triggered
    for event in fired or []:
        raw_id = event.get("prop_id", "").rsplit(".", 1)[0]
        try:
            component = json.loads(raw_id)
        except ValueError:
            continue  # a plain string id: not a nugget
        is_nugget = (
            isinstance(component, dict)
            and component.get("type") == id
            and component.get("piece") == piece
        )
        if is_nugget and event.get("value"):
            return from_id(component["name"])
    return None


# ---------------------------------------------------------------- progress

PROGRESS_BAR = "sifti-progress-bar"
PROGRESS_TIMELINE = "sifti-progress-timeline"
PROGRESS_STEP = "sifti-progress-step"  # a step's row (its class; sifti.css)
PROGRESS_ACTIVE = "data-active"  # the timeline's last ended step, an attribute


@dataclass(frozen=True)
class ProgressIds:
    """A progress panel's ids, from its name: the bar and the timeline."""

    bar: dict[str, str]
    timeline: dict[str, str]


def progress_ids(name: str) -> ProgressIds:
    """The ids of ProgressPanel(name), for callbacks."""
    from .ids import id_values_safe

    key = id_values_safe({"name": name})["name"]  # non-ASCII encoded
    return ProgressIds(
        bar={"type": PROGRESS_BAR, "name": key},
        timeline={"type": PROGRESS_TIMELINE, "name": key},
    )


def ProgressPanel(
    name: str,
    *,
    log_height: int | str = 600,
    bar_size: str = "lg",
    theme: Theme | None = None,
    **panel_options: Any,
) -> Any:
    """A long task's progress: a bar, and a scrolling timeline of its steps
    (when each started, how long it took, and a loader on the running one),
    in a Panel (panel_options: title, h, w, affix=, hidden=, ...).

    The timeline is plain rows drawn like Mantine's Timeline (sifti.css), not
    dmc.Timeline, whose items are components looked up as it draws.

    Fill it from a background callback: progress=progress_outputs(name),
    and log = progress_log(set_progress) inside it; running=
    progress_running(name, after="clear") too, for a panel hidden between
    runs (see progress_running).

    Arguments: name: the panel's name, its ids' key (progress_outputs(name),
    progress_running(name)); log_height: the steps' timeline's height before it scrolls;
    bar_size: the progress bar's size (Mantine's).
    """
    from dash import html

    from .dash import Panel

    ids = progress_ids(name)
    app = current_theme(theme).app
    log = dmc.ScrollArea(
        html.Div(
            [],
            id=ids.timeline,
            className=PROGRESS_TIMELINE,  # drawn as a timeline (sifti.css)
            **{PROGRESS_ACTIVE: -1},
        ),
        h=log_height,
        type="always",
        offsetScrollbars=True,
        style={
            "border": f"1px solid {app.border}",
            "borderRadius": "4px",
            "padding": "12px",
        },
    )
    bar = dmc.Progress(id=ids.bar, value=0, size=bar_size, radius="md", w="100%")
    return Panel([bar, log], arrange="stack", **panel_options)


def progress_outputs(name: str) -> list[Any]:
    """A background callback's progress= outputs for ProgressPanel(name): the
    timeline's steps and its last ended one, and the bar's value."""
    from dash import Output

    ids = progress_ids(name)
    return [
        Output(ids.timeline, "children"),
        Output(ids.timeline, PROGRESS_ACTIVE),
        Output(ids.bar, "value"),
    ]


def progress_running(name: str, *, after: str = "keep") -> list[tuple[Any, Any, Any]]:
    """A background callback's running= entries for ProgressPanel(name):

        running=[(Output("go", "loading"), True, False), *progress_running(name)]

    after="keep" (the default): none. The panel keeps its final steps after
    a run, and the next run's first report replaces them all (each report
    sends every step), so the old steps show only until then (about a
    second: Dash's polling interval). after="clear": the panel cleared as
    each run starts and again as it ends, for a panel hidden between runs
    (a chart's, shown in its place while it draws), so it never opens on
    the last run's steps.

    Why "keep" sets nothing: running= can't leave a property as it is when
    the run ends. Its third value is written into the page as it stands, and
    no_update there arrives as the object {"_dash_no_update": ...}: as a
    panel's children, React refuses it ("Objects are not valid as a React
    child"), and dmc.Timeline crashed on it ("Cannot read properties of
    undefined (reading 'props')"), both just as the run ended."""
    from dash import Output

    if after not in ("keep", "clear"):
        raise ValueError(f'after is "keep" or "clear", not {after!r}')
    if after == "keep":
        return []
    ids = progress_ids(name)
    return [
        (Output(ids.timeline, "children"), [], []),
        (Output(ids.timeline, PROGRESS_ACTIVE), -1, -1),
        (Output(ids.bar, "value"), 0, 0),
    ]


def progress_log(set_progress: Any, *, interval: float = 0.25) -> Any:
    """A ProgressLog showing itself through a background callback's
    set_progress (with progress=progress_outputs(name))."""
    from .progress import ProgressLog

    return ProgressLog(
        on_change=lambda state: set_progress(progress_items(state)),
        interval=interval,
    )


def progress_items(state: Any) -> tuple[list[Any], int, int]:
    """A log's state as the panel's outputs: timeline rows (a check and a
    duration for each ended step, a loader on the running one; the line from
    each ended step colored), the last ended step's position, and the bar's
    percent."""
    from dash import html

    from .i18n import format_number, tr

    items = []
    for position, step in enumerate(state.steps):
        when = step.started.strftime("%H:%M:%S")
        if position == state.active:
            bullet: Any = dmc.Loader(size=14, type="oval")
        else:
            bullet = Icon("akar-icons:circle-check-fill", width=16)
        if step.seconds is not None and step.ended != step.started:
            seconds = format_number(step.seconds, decimals=2)
            when = tr("{time}; {seconds} s", time=when, seconds=seconds)
        ended = step.ended is not None
        # Plain rows with no ids, the bullet and texts ordinary children
        # (not components in props): redrawn whenever they change, nothing
        # for the browser to look up (see ProgressPanel).
        items.append(
            html.Div(
                [
                    html.Div(bullet, className=f"{PROGRESS_STEP}-bullet"),
                    html.Div(
                        [
                            dmc.Text(step.message, size="xs", fw=500),
                            dmc.Text(f"[{when}]", size="xs", c="dimmed"),
                        ],
                        className=f"{PROGRESS_STEP}-body",
                    ),
                ],
                className=(
                    f"{PROGRESS_STEP} {PROGRESS_STEP}-ended" if ended else PROGRESS_STEP
                ),
            ),
        )
    ended = sum(1 for step in state.steps if step.ended is not None)
    return items, ended - 1, state.percent


# ------------------------------------------------------------------- users

USER_MENU_TRIGGER = "sifti-user-menu-trigger"


def UserMenu(
    items: Sequence[Any] = (),
    *,
    user: Any = _users.CURRENT,
    profile_href: str | None = None,
    profile_label: str | None = None,
    logout_url: Any = _users.CURRENT,
    avatar_color: str | None = None,
    avatar_variant: str = "filled",
    trigger_icon: str = "tabler:menu-2",
    id: str | dict[str, Any] | None = None,
    theme: Theme | None = None,
    tone: str | None = None,
    **menu_props: Any,
) -> Any:
    """The app's menu, opened from the user's avatar (sifti.users; default:
    the current user), or with no user, from a plain menu icon.

    With a user, it opens with their name, then a link to their profile
    (profile_href; labeled profile_label, default "Profile"), then the
    app's own items (Mantine components as given: dmc.MenuItem,
    dmc.MenuDivider, ...), then Sign out, when there's a logout_url (default:
    mount_dash's). Sections are divided by lines. With no user, only the
    app's items (and Sign out). Nothing to show at all: None.

    The avatar shows the user's image, else their initials, in avatar_color
    (a Mantine color or any CSS color; default Mantine's), avatar_variant
    ("filled", "light", ...). Other keyword arguments reach dmc.Menu
    (position, classNames, styles, ...), so an app can restyle the dropdown.
    tone: on an app bar (sifti.shell.AppBar), the bar's tone ("dark",
    "theme", ...): the dropdown, and the plain menu icon, take the bar's
    colors, as the bar's other menus do. Build it in a layout function (or a callback) for a user per request:
    a layout built once, at startup, sees only a fixed user."""
    from dash import html

    from .i18n import tr

    who = _users.current_user() if user is _users.CURRENT else user
    sign_out = _users.logout_url() if logout_url is _users.CURRENT else logout_url
    sections: list[list[Any]] = []
    if who is not None:
        heading: list[Any] = [dmc.MenuLabel(who.name)]
        if profile_href:
            heading.append(
                dmc.MenuItem(
                    profile_label or tr("Profile"),
                    href=profile_href,
                    leftSection=Icon("tabler:user", width=16),
                ),
            )
        sections.append(heading)
    if items:
        sections.append(list(items))
    if sign_out:
        sections.append(
            [
                dmc.MenuItem(
                    tr("Sign out"),
                    href=sign_out,
                    # A full page load: the proxy's address isn't a Dash page.
                    refresh=True,
                    leftSection=Icon("tabler:logout", width=16),
                ),
            ],
        )
    if not sections:
        return None
    dropdown: list[Any] = []
    for number, section in enumerate(sections):
        if number:
            dropdown.append(dmc.MenuDivider())
        dropdown.extend(section)
    # A label screen readers announce, since the button shows only a picture
    # (Mantine's ActionIcon takes no aria-label from Dash).
    label = html.Span(tr("Open the menu"), className="sifti-visually-hidden")
    if who is not None:
        avatar_options: dict[str, Any] = {"variant": avatar_variant}
        if avatar_color:
            avatar_options["color"] = avatar_color
        trigger = dmc.ActionIcon(
            [
                dmc.Avatar(
                    src=who.image,
                    name=who.name,  # Mantine draws the initials
                    radius="xl",
                    size=32,
                    **avatar_options,
                ),
                label,
            ],
            variant="transparent",
            radius="xl",
            size=36,
            className=USER_MENU_TRIGGER,
        )
    else:
        if tone:
            from .shell import bar_style

            icon_color = bar_style(tone, theme).text  # on the bar, its text's
        else:
            icon_color = current_theme(theme).app.text
        trigger = dmc.ActionIcon(
            [Icon(trigger_icon, width=22), label],
            variant="subtle",
            color=icon_color,
            size="lg",
            className=USER_MENU_TRIGGER,
        )
    options: dict[str, Any] = {"position": "bottom-end"}
    if tone:
        from .shell import bar_menu_props

        options.update(bar_menu_props(tone, theme), withinPortal=True)
    options.update(menu_props)  # the app's own choices win
    if id is not None:
        options["id"] = id
    return dmc.Menu([dmc.MenuTarget(trigger), dmc.MenuDropdown(dropdown)], **options)


# ------------------------------------------------------------------- themes

THEME_CHOOSER = "sifti-theme-chooser"  # pattern-matching id types, by name
THEME_CHOSEN = "sifti-theme-chosen"
THEME_RELOAD = "sifti-theme-reload"
THEME_SWATCH = "sifti-theme-swatch"  # one of a theme's colors, as a dot
THEME_TOGGLE = "sifti-theme-toggle"  # ThemeToggle's button, by name
THEME_TOGGLE_TARGET = "sifti-theme-toggle-target"  # the theme it switches to
THEME_TOGGLED = "sifti-theme-toggled"
THEME_TOGGLE_RELOAD = "sifti-theme-toggle-reload"


def theme_label(name: str) -> str:
    """A registered theme's name as people read it, in their language:
    "amber on black" as "Amber on black"."""
    from .i18n import tr

    # sifti's own themes, written out, so the catalogs' scans find them.
    built_in = {
        "light": tr("Light"),
        "dark": tr("Dark"),
        "amber on black": tr("Amber on black"),
        "narrow light": tr("Narrow light"),
    }
    return built_in.get(name) or tr(name[:1].upper() + name[1:])


def ThemeChooser(
    themes: Sequence[str] | None = None,
    *,
    name: str = "themes",
    label: Any = None,
) -> Any:
    """The user's choice of theme: one option per registered theme (or each
    of `themes`, by name), each with swatches of its page, panels, headings,
    and text, the user's current choice selected. Choosing one keeps it for
    them (sifti.theme.set_user_theme: a cookie) and reloads the page, which
    is drawn again in it (sifti's colors are set as components are drawn).
    Needs install_theme, which mount_dash does; and sifti's own callbacks
    (mount_dash, or sifti.install(app)). name: the chooser's key, for a page
    with more than one. Build it in a layout function, so it shows each
    user's own choice."""
    from dash import dcc, html

    from .theme import default_theme_name, theme_named, theme_names, user_theme_name

    names = list(themes) if themes is not None else theme_names()
    options = []
    for theme_name in names:
        style = theme_named(theme_name).app  # an unknown name fails here
        # Plain spans (sifti.css draws them as dots): Dash Mantine Components
        # has no ColorSwatch, though Mantine does.
        swatches = [
            html.Span(className=THEME_SWATCH, style={"background": color})
            for color in (style.background, style.surface, style.heading, style.text)
        ]
        options.append(
            dmc.Radio(
                value=theme_name,
                label=dmc.Group(
                    [
                        dmc.Text(theme_label(theme_name), size="sm"),
                        dmc.Group(swatches, gap=4),
                    ],
                    gap="sm",
                ),
            ),
        )
    return html.Div(
        [
            dmc.RadioGroup(
                dmc.Stack(options, gap="xs"),
                id={"type": THEME_CHOOSER, "name": name},
                value=user_theme_name() or default_theme_name(),
                label=label,
            ),
            dcc.Store(id={"type": THEME_CHOSEN, "name": name}),
            dcc.Store(id={"type": THEME_RELOAD, "name": name}),
        ],
        className="sifti-theme-chooser",
    )


def ThemeToggle(
    light: str = "light",
    dark: str = "dark",
    *,
    name: str = "toggle",
    size: str = "lg",
) -> Any:
    """A light theme and a dark one, a button to switch between them: a moon
    while the user's theme is anything but `dark` (to switch to it), a sun
    while it's `dark` (to switch to `light`), with a tooltip saying which.
    For an app offering just the two, where ThemeChooser's list of every
    registered theme would be more than it needs. Switching keeps the
    choice for the user (sifti.theme.set_user_theme: a cookie) and reloads
    the page, as ThemeChooser does, with the same needs: install_theme
    (mount_dash does it) and sifti's own callbacks. On an AppBar it takes
    the bar's colors. Build it in a layout function, so it shows each
    user's own theme.

    Arguments: light, dark: the two themes, by registered name; name: the
    toggle's key, for a page with more than one; size: Mantine's ActionIcon
    size.
    """
    from dash import dcc, html

    from .i18n import tr
    from .theme import default_theme_name, theme_named, user_theme_name

    theme_named(light), theme_named(dark)  # an unknown name fails here
    in_dark = (user_theme_name() or default_theme_name()) == dark
    target = light if in_dark else dark
    hint = (
        tr("Switch to the light theme") if in_dark else tr("Switch to the dark theme")
    )
    return html.Div(
        [
            dmc.Tooltip(
                dmc.ActionIcon(
                    Icon("tabler:sun" if in_dark else "tabler:moon", width=18),
                    id={"type": THEME_TOGGLE, "name": name},
                    variant="subtle",
                    color="gray",
                    size=size,
                    n_clicks=0,
                ),
                label=hint,
                withArrow=True,
            ),
            dcc.Store(id={"type": THEME_TOGGLE_TARGET, "name": name}, data=target),
            dcc.Store(id={"type": THEME_TOGGLED, "name": name}),
            dcc.Store(id={"type": THEME_TOGGLE_RELOAD, "name": name}),
        ],
        className="sifti-theme-toggle",
    )


def _register_theme_toggle() -> None:
    """The toggle's two callbacks, on sifti's own list, as the chooser's:
    the theme kept (the server sets the cookie), then the page reloaded."""
    import dash
    from dash import MATCH, Input, Output, State

    from . import theme as themes
    from .callbacks import sifti_callback, sifti_clientside_callback

    @sifti_callback(
        Output({"type": THEME_TOGGLED, "name": MATCH}, "data"),
        Input({"type": THEME_TOGGLE, "name": MATCH}, "n_clicks"),
        State({"type": THEME_TOGGLE_TARGET, "name": MATCH}, "data"),
        prevent_initial_call=True,
    )
    def _theme_toggled(clicks: int | None, target: str | None) -> Any:
        if not clicks or not target:
            return dash.no_update
        themes.set_user_theme(target)
        return target

    sifti_clientside_callback(
        """
        function (toggled) {
            if (toggled) {
                window.location.reload();  // drawn again, in the other theme
            }
            return window.dash_clientside.no_update;
        }
        """,
        Output({"type": THEME_TOGGLE_RELOAD, "name": MATCH}, "data"),
        Input({"type": THEME_TOGGLED, "name": MATCH}, "data"),
        prevent_initial_call=True,
    )


def _register_theme_chooser() -> None:
    """The chooser's two callbacks, on sifti's own list: the choice kept
    (the server sets the cookie), then the page reloaded (in the browser,
    once the cookie has arrived)."""
    import dash
    from dash import MATCH, Input, Output

    from . import theme as themes
    from .callbacks import sifti_callback, sifti_clientside_callback

    @sifti_callback(
        Output({"type": THEME_CHOSEN, "name": MATCH}, "data"),
        Input({"type": THEME_CHOOSER, "name": MATCH}, "value"),
        prevent_initial_call=True,
    )
    def _theme_chosen(chosen: str | None) -> Any:
        if not chosen or chosen == themes.user_theme_name():
            return dash.no_update  # nothing new: no cookie, no reload
        themes.set_user_theme(chosen)
        return chosen

    sifti_clientside_callback(
        """
        function (chosen) {
            if (chosen) {
                window.location.reload();  // drawn again, in the new theme
            }
            return window.dash_clientside.no_update;
        }
        """,
        Output({"type": THEME_RELOAD, "name": MATCH}, "data"),
        Input({"type": THEME_CHOSEN, "name": MATCH}, "data"),
        prevent_initial_call=True,
    )


try:
    _register_theme_chooser()
    _register_theme_toggle()
except ImportError:  # no Dash: nothing to choose with
    pass


# The chat and rings live in their own modules, re-exported here, so apps'
# imports from sifti.mantine keep working.
from .chat import (  # noqa: E402  (at the end: sifti.chat imports Icon from here)
    ATTACHMENT_OUTPUTS,
    CHAT_ACTION,
    CHAT_FILE_REMOVE,
    CHAT_FILES,
    CHAT_TEXT,
    CHAT_TINT_SOFTEN,
    CHAT_TRAY,
    CHAT_UPLOAD,
    SIDE_ACTIONS,
    ChatAction,
    ChatEntry,
    ChatHistory,
    ChatInput,
    ChatInputIds,
    ChatSpeaker,
    StreamedReply,
    _attachments_callback,
    append_chat,
    attachment_cards,
    attachment_tray,
    chat_input_ids,
    chat_part_id,
    chat_time,
    chat_tint,
    clicked_action,
    stream_reply,
    updated_attachments,
    user_speaker,
)
from .rings import (  # noqa: E402
    BAND_NAMES,
    CHARACTER_WIDTH,
    CONFIDENCE_BANDS,
    CONFIDENCE_QUINTILES,
    ICD203_CONFIDENCE_BANDS,
    ICD203_LIKELIHOOD_BANDS,
    LIKELIHOOD_TERMS,
    SMALLEST_VISIBLE,
    Bands,
    ConfidenceRing,
    LikelihoodRing,
    ScoreRing,
    band_of,
)

__all__ = [
    "BAND_NAMES",
    "ATTACHMENT_OUTPUTS",
    "Alert",
    "Bands",
    "CHARACTER_WIDTH",
    "CHAT_ACTION",
    "CHAT_FILES",
    "CHAT_FILE_REMOVE",
    "CHAT_TEXT",
    "CHAT_TINT_SOFTEN",
    "CHAT_TRAY",
    "CHAT_UPLOAD",
    "CONFIDENCE_BANDS",
    "CONFIDENCE_QUINTILES",
    "ChatAction",
    "ChatEntry",
    "ChatHistory",
    "ChatInput",
    "ChatInputIds",
    "ChatSpeaker",
    "ConfidenceRing",
    "ICD203_CONFIDENCE_BANDS",
    "ICD203_LIKELIHOOD_BANDS",
    "Icon",
    "LIKELIHOOD_TERMS",
    "LikelihoodRing",
    "NUGGET_PIECES",
    "Nuggets",
    "PROGRESS_ACTIVE",
    "PROGRESS_BAR",
    "PROGRESS_STEP",
    "PROGRESS_TIMELINE",
    "ProgressIds",
    "ProgressPanel",
    "SIDE_ACTIONS",
    "SMALLEST_VISIBLE",
    "ScoreRing",
    "StreamedReply",
    "THEME_CHOOSER",
    "THEME_TOGGLE",
    "THEME_TOGGLED",
    "THEME_TOGGLE_RELOAD",
    "THEME_TOGGLE_TARGET",
    "THEME_CHOSEN",
    "THEME_RELOAD",
    "THEME_SWATCH",
    "ThemeChooser",
    "ThemeToggle",
    "USER_MENU_TRIGGER",
    "UserMenu",
    "_attachments_callback",
    "append_chat",
    "attachment_cards",
    "attachment_tray",
    "band_of",
    "chat_input_ids",
    "chat_part_id",
    "chat_time",
    "chat_tint",
    "checked_nuggets",
    "clicked_action",
    "clicked_nugget",
    "nugget_names",
    "nugget_pattern",
    "progress_ids",
    "progress_items",
    "progress_log",
    "progress_outputs",
    "progress_running",
    "stream_reply",
    "theme_label",
    "updated_attachments",
    "user_speaker",
]
