"""Grids: sortable, filterable, searchable tables, themed like the rest.

    grid = Grid(
        rows,  # a DataFrame, or a list of dicts
        [
            text_column("text", "Claim"),
            number_column("stance", "Stance", format=".0%"),
        ],
        search=True,  # a box above, filtering on every column
        filters=True,  # a filter row under the headers
        selection="multiple",  # checkboxes; callbacks read selectedRows
        row_id="claim_id",
    )

A row can carry a button (`action_column`: its label in a field, none
where the field is empty) or a small menu (`menu_column`: its choices in a
field, none where there are none); a click, or a choice, sets the grid's
`cellRendererData`, the action and the row's id, for a callback to act on
that row. A text column can link each row's text to a page
(`text_column(href_field=)`, or `linked` on any column): the row's own
address, in a field of its own, none where it's empty.

Built on Dash AG Grid: install with `pip install 'sifti[grid]'`. The grid's
colors and font come from sifti's theme (dark ones included), through AG
Grid's own style variables; sifti.css does what those can't (text that
scrolls within its cell, the header's weight, quieter rows).
"""

from __future__ import annotations

import json
import math
from collections.abc import Mapping, Sequence
from datetime import date, datetime
from typing import Any, Literal

from ._optional import require
from .dash import Panel, next_id, spacing
from .i18n import tr
from .theme import Theme, current_theme, mix

dash = require("dash", extra="grid")
dag = require("dash_ag_grid", extra="grid")
from dash import dcc, html  # noqa: E402  (must follow the require() checks above)

# Sizes, in pixels, that a page-fitting height is worked out from.
LINE_PX = 20  # a text cell's line height
CELL_PAD_PX = 5  # a text cell's padding above and below
HEADER_PX = 30  # the column headers' row
# The filter row, when shown: taller than the headers, so its boxes (26 px,
# sifti.css) have room above and below and don't read as the next row.
FILTER_PX = 40
PAGING_PX = 48  # AG Grid's page controls, below the rows
BORDER_PX = 2  # the grid's own border, top and bottom
# A row's height beyond its lines: the padding, plus the cell's and row's
# borders (measured in a browser: a 70 px row left 57 px for text).
CELL_CHROME_PX = 2 * CELL_PAD_PX + 3
# Without a row height (max_lines=None, measured in the browser), a grid has
# nothing to count, so it gets this height unless given one.
UNMEASURED_PX = 600

# sifti.css's classes: the panel holding a grid, a text column's cells (their
# text scrolls), and the rows muted_field marks (quieter).
GRID_CLASS = "sifti-grid"
SCROLLING_CELL = "sifti-scrolling-cell"
MUTED_ROW = "sifti-grid-muted"
FOUND_ROW = "sifti-grid-found"  # the row found_field marks (reveal_row's)
# reveal_row's browser side: sifti.js's window.dash_clientside.sifti.reveal.
REVEAL_NAMESPACE, REVEAL_FUNCTION = "sifti", "reveal"
# The search box's id type and class: {"type": GRID_SEARCH, "grid": <the
# grid's id, as the page writes it>}. sifti.js filters the grid it names as
# you type: a listener in the page, not a Dash callback, which Dash would hand
# only to the first app that starts in a process.
GRID_SEARCH = "sifti-grid-search"
# The checkbox column, when rows are selectable: as wide as its box needs,
# not AG Grid's default, which left it looking like a column of its own.
SELECTION_PX = 40
SELECTION_COLUMN = {
    "width": SELECTION_PX,
    "minWidth": SELECTION_PX,
    "maxWidth": SELECTION_PX,
    "resizable": False,
    "suppressHeaderMenuButton": True,
}

# A row's button (action_column) and menu (menu_column): sifti.js's cell
# renderers, and their classes.
ACTION_RENDERER = "SiftiAction"
ACTION_CLASS = "sifti-grid-action"
ACTION_CELL_CLASS = "sifti-grid-action-cell"  # its cell: no focus border
MENU_RENDERER = "SiftiMenu"
MENU_CLASS = "sifti-grid-menu"
# A cell linking to its row's page (linked, text_column(href_field=)).
LINK_RENDERER = "SiftiLink"
LINK_CLASS = "sifti-grid-link"

# How much a hovered or selected row leans from the surface toward the text
# color: enough to see, not enough to compete with the text.
HOVER_BLEND = 0.06
SELECTED_BLEND = 0.12

Selection = Literal["single", "multiple"]


def table_height(
    rows: int,
    *,
    page_size: int,
    row_height: int | None,
    pagination: bool,
    filters: bool = False,
) -> int:
    """A grid's height, fitting a page: the header (and the filter row, with
    filters), a page of rows (page_size, or fewer when there are fewer; room
    for at least two, so an empty grid's message fits), and the page
    controls when paginated. UNMEASURED_PX without a row height."""
    if row_height is None:
        return UNMEASURED_PX
    shown = max(min(rows, page_size), 2)
    headers = HEADER_PX * (2 if filters else 1)
    paging = PAGING_PX if pagination else 0
    return headers + shown * row_height + paging + BORDER_PX


def row_height_for(max_lines: float) -> int:
    """The height of a row showing max_lines lines of text, in pixels."""
    if max_lines < 1:
        raise ValueError(f"max_lines is at least 1, or None; got {max_lines}")
    return round(max_lines * LINE_PX) + CELL_CHROME_PX


# ----------------------------------------------------------------- columns


def text_column(
    field: str,
    header: str | None = None,
    *,
    min_width: int = 160,
    flex: float = 1,
    tooltip_field: str | None = None,
    href_field: str | None = None,
    new_tab: bool = False,
    **options: Any,
) -> dict[str, Any]:
    """A column of text that wraps, taking the grid's spare width (flex).

    In a Grid with max_lines, its cells are that many lines tall, a longer
    text scrolling within its own cell; with max_lines=None, each row is as
    tall as its text. Filters by "contains", ignoring case. tooltip_field:
    a field whose value shows on hovering a cell. href_field: a field
    holding each row's address, its text then a link there (linked; in a
    new tab with new_tab). Other
    keywords are AG Grid column options, as they are (headerTooltip,
    pinned, ...)."""
    column: dict[str, Any] = {
        "field": field,
        "headerName": header if header is not None else field,
        # Takes the grid's width, whatever it is, as soon as it has one: AG
        # Grid watches its own container, so a grid created before its
        # container is laid out (in a hidden tab, say) still fills it.
        "flex": flex,
        "minWidth": min_width,
        "wrapText": True,
        "filter": "agTextColumnFilter",
        "cellStyle": {
            "wordBreak": "normal",
            "lineHeight": f"{LINE_PX}px",
            "paddingTop": f"{CELL_PAD_PX}px",
            "paddingBottom": f"{CELL_PAD_PX}px",
        },
    }
    if tooltip_field is not None:
        column["tooltipField"] = tooltip_field
    column.update(options)
    return linked(column, href_field, new_tab=new_tab) if href_field else column


def linked(
    column: dict[str, Any],
    href_field: str,
    *,
    new_tab: bool = False,
) -> dict[str, Any]:
    """A copy of a column whose cells link to their row's page: the address
    in the row's `href_field` (a path, or an http(s) URL); a row without one
    shows its text alone. A link is a plain one (a new tab with the
    browser's usual keys); new_tab: always in a new tab, so the page with
    the grid stays as it was (its filters, scroll, an open drawer). Clicking
    it leaves the row's selection alone. Filtering and sorting still read
    the text."""
    params = {
        **column.get("cellRendererParams", {}),
        "hrefField": href_field,
        "className": LINK_CLASS,
    }
    if new_tab:
        params["newTab"] = True
    return {**column, "cellRenderer": LINK_RENDERER, "cellRendererParams": params}


def label_column(
    field: str,
    header: str | None = None,
    *,
    width: int | None = None,
    **options: Any,
) -> dict[str, Any]:
    """A column of short labels (a status, a kind): one line, as wide as
    width (or AG Grid's default), filtering by "contains"."""
    column: dict[str, Any] = {
        "field": field,
        "headerName": header if header is not None else field,
        "filter": "agTextColumnFilter",
    }
    if width is not None:
        column["width"] = width
    column.update(options)
    return column


def action_column(
    field: str,
    *,
    action: str | None = None,
    header: str = "",
    width: int = 96,
    colors: dict[str, str] | None = None,
) -> dict[str, Any]:
    """A column of buttons, one in each row whose `field` holds the
    button's label (rows with none have no button). A click sets the grid's
    cellRendererData: its value `action` (default: the field's name), its
    rowId the row's id (the grid's row_id), so a callback reading
    cellRendererData knows what to do and to which row. Never filtered.

    `colors` maps labels to CSS colors: a button so labeled is drawn in its
    color on a light tint of it (others stay in the text's color), so one
    column can tell its rows apart, e.g. {"Sweep": teal, "Sweep++": orange}.
    The cell takes no focus border, so a clicked button doesn't sit in a
    box."""
    params: dict[str, Any] = {"action": action or field, "className": ACTION_CLASS}
    if colors:
        params["colors"] = dict(colors)
    return {
        "field": field,
        "headerName": header,
        "cellRenderer": ACTION_RENDERER,
        "cellRendererParams": params,
        "cellClass": ACTION_CELL_CLASS,
        "suppressNavigable": True,  # the keyboard skips it; the button's a click
        "width": width,
        "maxWidth": width,
        "resizable": False,
        "filter": False,
        "sortable": False,
        "suppressHeaderMenuButton": True,
        "cellStyle": {
            "display": "flex",
            "alignItems": "center",
            "justifyContent": "center",
        },
    }


def menu_column(
    field: str,
    *,
    prompt: str = "⋯",
    header: str = "",
    width: int = 120,
) -> dict[str, Any]:
    """A column of small menus, one in each row whose `field` holds its
    choices: a list of {"value", "label"} (or of strings, each its own value
    and label); rows with none have no menu. Each menu shows `prompt` until
    a choice is made; a choice sets the grid's cellRendererData (its value,
    and the row's id under the grid's row_id), and the menu shows `prompt`
    again. The menu is the browser's own, so it's never clipped by the
    grid. Never filtered."""
    return {
        "field": field,
        "headerName": header,
        "cellRenderer": MENU_RENDERER,
        "cellRendererParams": {"prompt": prompt, "className": MENU_CLASS},
        "width": width,
        "maxWidth": width,
        "resizable": False,
        "filter": False,
        "sortable": False,
        "suppressHeaderMenuButton": True,
        "cellStyle": {"display": "flex", "alignItems": "center"},
    }


def number_column(
    field: str,
    header: str | None = None,
    *,
    format: str = ",",
    at_least_field: str | None = None,
    width: int | None = 110,
    **options: Any,
) -> dict[str, Any]:
    """A column of numbers: right-aligned, sorted as numbers, and filtered
    by comparisons (equals, greater than, between, ...).

    format: a d3-format specifier, as Dash AG Grid's formatters take ("," a
    count with separators, ".2f" two decimals, ".0%" a percentage). An
    empty cell (None) shows blank. at_least_field: a field which, when true
    in a row, marks its value as a lower bound, "≥ 42" (still sorted and
    filtered as 42)."""
    value = f"d3.format({json.dumps(format)})(params.value)"
    if at_least_field is not None:
        flag = f"params.data && params.data[{json.dumps(at_least_field)}]"
        value = f"({flag} ? '≥ ' : '') + {value}"
    column: dict[str, Any] = {
        "field": field,
        "headerName": header if header is not None else field,
        "type": "numericColumn",  # right-aligned, header included
        "filter": "agNumberColumnFilter",
        "valueFormatter": {
            # null and undefined (a missing value) both show blank.
            "function": f"params.value == null ? '' : {value}",
        },
    }
    if width is not None:
        column["width"] = width
    column.update(options)
    return column


# -------------------------------------------------------------------- rows


def grid_rows(rows: Any) -> list[dict[str, Any]]:
    """Rows as a grid takes them, from a DataFrame or a list of dicts: a
    dict per row, with missing values (None, NaN, NaT) as None, and dates as
    ISO text, so they travel to the browser as JSON."""
    if hasattr(rows, "to_dict") and hasattr(rows, "columns"):  # a DataFrame
        records = rows.to_dict("records")
    else:
        records = [dict(row) for row in rows]
    return [
        {key: _json_value(value) for key, value in record.items()} for record in records
    ]


def _json_value(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, float) and math.isnan(value):
        return None
    if type(value).__name__ in ("NaTType", "NAType"):  # pandas' missing values
        return None
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if hasattr(value, "item") and not isinstance(value, (list, dict, str)):
        # A NumPy scalar: its Python value (np.int64 isn't JSON).
        return _json_value(value.item())
    return value


# -------------------------------------------------------------------- grid


def Grid(
    rows: Any,
    columns: Sequence[Mapping[str, Any]],
    *,
    id: str | dict[str, Any] | None = None,  # Dash's own name for component ids
    row_id: str | None = None,
    max_lines: float | None = 3.5,
    search: bool = False,
    search_placeholder: str | None = None,
    filters: bool = False,
    sortable: bool = True,
    selection: Selection | None = None,
    pagination: bool = False,
    page_size: int = 10,
    h: int | str | None = None,
    header_fill: str | None = None,
    hover: bool = True,
    muted_field: str | None = None,
    found_field: str | None = None,
    grid_options: Mapping[str, Any] | None = None,
    theme: Theme | None = None,
    **panel_options: Any,
) -> html.Div:
    """A table of rows, in a Panel: sortable, and optionally searchable,
    filterable, and selectable. rows: a DataFrame or a list of dicts (see
    grid_rows); columns: AG Grid column definitions, such as text_column,
    label_column, and number_column make.

    * id: the grid's id, for callbacks (rowData, selectedRows, ...); made
      with next_id("grid") when search needs one and none is given.
    * row_id: the field that identifies a row, so a selection (and the
      grid's scroll position) survives the rows being replaced.
    * max_lines: text columns' rows this many lines tall, a longer text
      scrolling within its cell, a thin scrollbar showing which have more.
      The default, three and a half, cuts the last line in half: another
      hint that there's more. None sizes each row to its text (AG Grid's
      automatic heights, measured in the browser).
    * search: a box above the grid, filtering its rows on every column as
      you type, ignoring case.
    * filters: a filter row under the headers: text columns by what they
      contain (ignoring case), number columns by comparisons.
    * sortable: click a header to sort by its column (the default).
    * selection: "single" or "multiple" rows, with checkboxes (and, for
      multiple, a header checkbox selecting every row the filters leave);
      callbacks read the grid's selectedRows.
    * pagination and page_size: pages of rows, or (the default) one
      scrolling list.
    * h: the grid's height (pixels, or any CSS height). By default worked
      out to fit a page (see table_height).
    * header_fill: the header row's color (by default the theme's surface);
      the header's text is the theme's text color, so pick a fill it reads
      on (Theme.text_fill makes one from any color).
    * hover: shade the row under the mouse (the default).
    * found_field: a field which, when true in a row, bands the row in the
      theme's primary color: the row a page found for the person (a click
      on a chart, say; see reveal_row).
    * muted_field: a field which, when true in a row, draws the row muted
      (lighter, italic): provisional, superseded, or otherwise to be read
      with care.
    * grid_options: AG Grid options, added to (and overriding) the grid's
      own; other keywords (title, description, papered, ...) go to the
      Panel.

    Arguments: search_placeholder: the search box's hint; pagination: pages of rows
    (page_size each) instead of one scrolling list.
    """
    active = current_theme(theme)
    data = grid_rows(rows)
    columns = [dict(column) for column in columns]  # the caller's are untouched
    if not filters:
        # No filters asked for: none anywhere, not even in a column's menu.
        for column in columns:
            column["filter"] = False

    # Text columns (those that wrap): evenly sized rows, their text
    # scrolling, or each row measured to fit its text.
    sizing: dict[str, Any] = {}
    wrapping = [column for column in columns if column.get("wrapText")]
    if max_lines is None:
        for column in wrapping:
            column["autoHeight"] = True
    else:
        sizing["rowHeight"] = row_height_for(max_lines)
        for column in wrapping:
            # AG Grid's own value element, inside the cell, holds the text at
            # the row's height and hides the rest; sifti.css lets it scroll
            # there (a cell style can't reach it).
            column["cellClass"] = _with_class(column.get("cellClass"), SCROLLING_CELL)
    if h is None:
        h = table_height(
            len(data),
            page_size=page_size,
            row_height=sizing.get("rowHeight"),
            pagination=pagination,
            filters=filters,
        )
    if search and id is None:
        id = next_id("grid")

    options: dict[str, Any] = {
        "enableCellTextSelection": True,
        "ensureDomOrder": True,
        "animateRows": False,
        "pagination": pagination,
        "paginationPageSize": page_size,
        "paginationPageSizeSelector": False,
        "headerHeight": HEADER_PX,
        **sizing,
        "tooltipShowDelay": 400,  # no flicker while the mouse passes over
    }
    if not hover:
        options["suppressRowHoverHighlight"] = True
    if filters:
        options["floatingFiltersHeight"] = FILTER_PX
    if selection is not None:
        options["rowSelection"] = _row_selection(selection)
        options["selectionColumnDef"] = SELECTION_COLUMN  # just wide enough
    rules = {
        row_class: f"params.data && !!params.data[{json.dumps(field)}]"
        for row_class, field in ((MUTED_ROW, muted_field), (FOUND_ROW, found_field))
        if field is not None
    }
    if rules:
        options["rowClassRules"] = rules
    options.update(grid_options or {})

    default_column: dict[str, Any] = {"sortable": sortable, "resizable": True}
    if filters:
        default_column["floatingFilter"] = True
        default_column["filterParams"] = {"buttons": ["reset"]}

    grid_props: dict[str, Any] = {} if id is None else {"id": id}
    if row_id is not None:
        grid_props["getRowId"] = f"params.data[{json.dumps(row_id)}]"
    grid = dag.AgGrid(
        columnDefs=columns,
        rowData=data,
        defaultColDef=default_column,
        dashGridOptions=options,
        style={
            "height": f"{h}px" if isinstance(h, int) else h,  # set above
            "width": "100%",
            **grid_style(active, header_fill=header_fill),
        },
        **grid_props,
    )
    content: Any = grid
    if search:
        content = html.Div(
            [_search_box(id, search_placeholder, active), grid],
            style={"display": "flex", "flexDirection": "column", "gap": spacing(6)},
        )
    classes = _with_class(GRID_CLASS, panel_options.pop("className", None))
    return Panel(content, theme=theme, className=classes, **panel_options)


def grid_style(theme: Theme | None = None, *, header_fill: str | None = None) -> dict:
    """AG Grid's style variables from sifti's theme: the grid's colors and
    font, set on the grid itself so they follow the theme (dark included)."""
    active = current_theme(theme)
    app = active.app
    return {
        "--ag-background-color": app.surface,
        "--ag-odd-row-background-color": app.surface,
        "--ag-foreground-color": app.text,
        "--ag-header-background-color": header_fill or app.surface,
        "--ag-header-foreground-color": app.text,
        "--ag-row-hover-color": mix(app.surface, app.text, HOVER_BLEND),
        "--ag-selected-row-background-color": mix(
            app.surface, app.text, SELECTED_BLEND
        ),
        "--ag-border-color": app.border,
        "--ag-font-family": app.font_family,
        # Read by sifti.css for the header text (CSS can't read the theme).
        "--sifti-heading-weight": str(app.heading_weight),
        "--sifti-muted-text": app.muted_text,
    }


def grid_dom_id(id: str | Mapping[str, Any]) -> str:
    """The id a page gives a component, as text: a string id as it is, a
    dict id as Dash writes it (JSON, keys sorted, no spaces)."""
    if isinstance(id, str):
        return id
    return json.dumps(dict(id), sort_keys=True, separators=(",", ":"))


def reveal_row(
    grid_id: str | Mapping[str, Any], row_id: str, stamp: Any = None
) -> dict:
    """What a page asks to show one row of a grid: its search box emptied,
    its filters cleared, the row scrolled to the middle (its page turned
    to, if paginated) and flashed. The data for a store that a clientside
    callback hands to sifti.js:

        app.clientside_callback(
            ClientsideFunction(REVEAL_NAMESPACE, REVEAL_FUNCTION),
            Output("store_revealed", "data"),  # a store of the page's: unused
            Input("store_reveal", "data"),  # reveal_row(...)'s
        )

    The grid needs a row_id (the row's id is its value there); one not
    drawn yet (in a drawer just opening, say) is waited for, a couple of
    seconds at most. stamp tells one request from the last, so the same row
    can be revealed twice. To keep it marked after the flash, mark it with
    the grid's found_field too."""
    return {"grid": grid_dom_id(grid_id), "row": str(row_id), "stamp": stamp}


def _search_box(grid_id: Any, placeholder: str | None, theme: Theme) -> Any:
    """The search box: a dcc.Input inside a div of sifti's own, which carries
    the id naming the grid. sifti.js finds the id by walking up from the
    <input> typed in, so it doesn't matter how a version of Dash draws its
    input (Dash 4 wraps the <input> in a container of its own). No Dash
    callback reads it, so it keeps no value in Dash."""
    app = theme.app
    return html.Div(
        dcc.Input(
            type="search",
            placeholder=placeholder if placeholder is not None else tr("Search"),
            autoComplete="off",
            debounce=False,  # every keystroke reaches the page (sifti.js)
            style={
                "width": "100%",
                "padding": "4px 8px",
                "border": f"1px solid {app.border}",
                "borderRadius": "4px",
                "background": app.surface,
                "color": app.text,
                "fontFamily": app.font_family,
            },
        ),
        id={"type": GRID_SEARCH, "grid": grid_dom_id(grid_id)},
        className=GRID_SEARCH,
        style={"width": "100%", "maxWidth": "360px"},
    )


def _row_selection(selection: Selection) -> dict[str, Any]:
    """AG Grid's row selection (its object form: AG Grid 32.2 and later)."""
    if selection not in ("single", "multiple"):
        raise ValueError(f"selection is 'single' or 'multiple'; got {selection!r}")
    if selection == "single":
        return {"mode": "singleRow", "checkboxes": True, "enableClickSelection": False}
    return {
        "mode": "multiRow",
        "checkboxes": True,
        "headerCheckbox": True,
        "selectAll": "filtered",  # the header box selects what's shown
        "enableClickSelection": False,  # clicks select text; boxes select rows
    }


def _with_class(classes: Any, extra: str | None) -> str:
    """Class names joined, skipping empty ones and repeats."""
    names: list[str] = []
    for part in (classes, extra):
        if isinstance(part, (list, tuple)):
            part = " ".join(part)
        for name in (part or "").split():
            if name not in names:
                names.append(name)
    return " ".join(names)
