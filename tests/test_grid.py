"""Grids (sifti.grid): columns, rows, sizing, search, filters, selection, and
the theme."""

import json
import math
from datetime import UTC, datetime
from pathlib import Path

import pytest

pytest.importorskip("dash")
pytest.importorskip("dash_ag_grid")

import pandas as pd  # noqa: E402

import sifti  # noqa: E402
from sifti.grid import (  # noqa: E402
    GRID_CLASS,
    GRID_SEARCH,
    MUTED_ROW,
    SCROLLING_CELL,
    Grid,
    grid_dom_id,
    grid_rows,
    label_column,
    number_column,
    row_height_for,
    table_height,
    text_column,
)
from sifti.theme import DARK, Theme  # noqa: E402

CSS = (Path(sifti.__file__).parent / "sifti.css").read_text()


def walk(component):
    """Every component inside `component`, itself first."""
    yield component
    children = getattr(component, "children", None)
    for child in children if isinstance(children, (list, tuple)) else [children]:
        if child is not None and not isinstance(child, (str, int, float)):
            yield from walk(child)


def the_grid(component):
    (grid,) = [node for node in walk(component) if type(node).__name__ == "AgGrid"]
    return grid


def claims():
    return [
        {"claim_id": "c1", "text": "Sanctions work", "stance": 0.8, "partial": False},
        {"claim_id": "c2", "text": "Sanctions fail", "stance": None, "partial": True},
    ]


COLUMNS = [text_column("text", "Claim"), number_column("stance", format=".0%")]


def test_a_grid_holds_its_rows_and_columns_in_a_classed_panel():
    panel = Grid(claims(), COLUMNS, title="Claims")
    grid = the_grid(panel)
    assert [row["text"] for row in grid.rowData] == ["Sanctions work", "Sanctions fail"]
    assert [column["field"] for column in grid.columnDefs] == ["text", "stance"]
    assert GRID_CLASS in panel.className.split()
    assert "sifti-panel" in panel.className.split()  # still a Panel
    assert "Claims" in str(panel)
    assert grid.defaultColDef["sortable"]  # sorting: on by default
    assert grid.style["width"] == "100%"


def test_a_callers_class_and_columns_are_kept_as_they_are():
    columns = [text_column("text")]
    panel = Grid(claims(), columns, className="mine")
    assert set(panel.className.split()) >= {"mine", GRID_CLASS}
    assert "cellClass" not in columns[0]  # the grid works on a copy


def test_rows_from_a_frame_travel_as_json():
    frame = pd.DataFrame(
        {
            "count": pd.Series([3, 4], dtype="int64"),
            "share": [0.5, math.nan],
            "when": [datetime(2026, 12, 15, tzinfo=UTC), pd.NaT],
            "who": ["rosa", None],
        },
    )
    rows = grid_rows(frame)
    assert rows[0] == {
        "count": 3,
        "share": 0.5,
        "when": "2026-12-15T00:00:00+00:00",
        "who": "rosa",
    }
    assert rows[1]["share"] is None and rows[1]["when"] is None
    assert rows[1]["who"] is None
    json.dumps(rows)  # nothing NumPy or pandas left in them
    assert type(rows[0]["count"]) is int


def test_text_columns_wrap_take_the_spare_width_and_scroll_in_their_cells():
    grid = the_grid(Grid(claims(), COLUMNS))
    text, number = grid.columnDefs
    assert text["wrapText"] and text["flex"] == 1 and text["minWidth"] > 0
    assert text["cellClass"] == SCROLLING_CELL
    assert "cellClass" not in number  # only text columns scroll
    assert grid.dashGridOptions["rowHeight"] == 70 + 13  # 3.5 lines, plus chrome
    assert f".{GRID_CLASS} .{SCROLLING_CELL} .ag-cell-value" in CSS
    assert ".ag-cell-value::-webkit-scrollbar-thumb" in CSS


def test_rows_can_instead_fit_their_text():
    grid = the_grid(Grid(claims(), COLUMNS, max_lines=None))
    assert grid.columnDefs[0]["autoHeight"]
    assert "rowHeight" not in grid.dashGridOptions
    assert grid.style["height"] == "600px"  # nothing to count: a fixed height
    with pytest.raises(ValueError, match="max_lines"):
        Grid(claims(), COLUMNS, max_lines=0.5)


def test_number_columns_format_mark_lower_bounds_and_show_none_blank():
    column = number_column("raising", "Raising", format=",", at_least_field="partial")
    formatter = column["valueFormatter"]["function"]
    assert formatter.startswith("params.value == null ? '' : ")
    assert 'd3.format(",")(params.value)' in formatter
    assert "'≥ '" in formatter and 'params.data["partial"]' in formatter
    assert column["filter"] == "agNumberColumnFilter"
    assert column["type"] == "numericColumn"
    plain = number_column("n")
    assert "≥" not in plain["valueFormatter"]["function"]
    assert plain["headerName"] == "n"  # the field, without a header


def test_label_columns_and_options_pass_through():
    column = label_column("status", "Sweep", width=120, pinned="left")
    assert (column["width"], column["pinned"]) == (120, "left")
    assert text_column("text", headerTooltip="Who said it")["headerTooltip"]


def test_heights_fit_a_page_of_rows():
    row = row_height_for(3.5)
    assert table_height(40, page_size=10, row_height=row, pagination=True) == (
        30 + 10 * row + 48 + 2  # header, a page, the page controls, the border
    )
    assert table_height(3, page_size=10, row_height=row, pagination=False) == (
        30 + 3 * row + 2
    )
    assert table_height(0, page_size=10, row_height=row, pagination=False) == (
        30 + 2 * row + 2  # room for the "no rows" message
    )
    assert table_height(
        3, page_size=10, row_height=row, pagination=False, filters=True
    ) == (
        2 * 30 + 3 * row + 2  # the filter row is a header's height too
    )
    grid = the_grid(Grid(claims(), COLUMNS))
    fitted = table_height(2, page_size=10, row_height=row, pagination=False)
    assert grid.style["height"] == f"{fitted}px"
    assert the_grid(Grid(claims(), COLUMNS, h=420)).style["height"] == "420px"
    assert the_grid(Grid(claims(), COLUMNS, h="50vh")).style["height"] == "50vh"


def test_without_filters_no_column_offers_one():
    grid = the_grid(Grid(claims(), COLUMNS))
    assert all(column["filter"] is False for column in grid.columnDefs)
    assert not grid.defaultColDef.get("floatingFilter")


def test_filters_add_a_row_under_the_headers():
    grid = the_grid(Grid(claims(), COLUMNS, filters=True))
    text, number = grid.columnDefs
    assert text["filter"] == "agTextColumnFilter"  # contains, ignoring case
    assert number["filter"] == "agNumberColumnFilter"  # comparisons
    assert grid.defaultColDef["floatingFilter"]
    assert grid.dashGridOptions["floatingFiltersHeight"] == 40  # room around its boxes


def search_boxes(component):
    """The search boxes in a component: sifti's divs naming their grids."""
    return [
        node
        for node in walk(component)
        if isinstance(getattr(node, "id", None), dict)
        and node.id.get("type") == GRID_SEARCH
    ]


def test_search_puts_a_box_above_naming_its_grid():
    panel = Grid(claims(), COLUMNS, search=True, id={"type": "claims", "index": 0})
    grid = the_grid(panel)
    (box,) = search_boxes(panel)
    # The grid as the page writes its id: JSON, keys sorted, no spaces.
    assert box.id["grid"] == '{"index":0,"type":"claims"}'
    assert box.id["grid"] == grid_dom_id(grid.id)
    assert type(box).__name__ == "Div"  # sifti's own: its id lands as given
    (field,) = [node for node in walk(box) if getattr(node, "type", "") == "search"]
    assert type(field).__name__ == "Input"  # dcc's, whatever it draws inside
    assert field.placeholder == "Search"
    named = Grid(claims(), COLUMNS, search=True, id="claims")
    assert search_boxes(named)[0].id["grid"] == "claims"


def test_search_gives_an_unnamed_grid_an_id():
    grid = the_grid(Grid(claims(), COLUMNS, search=True))
    assert grid.id is not None
    unsearched = the_grid(Grid(claims(), COLUMNS))
    assert getattr(unsearched, "id", None) is None


def test_sifti_js_filters_the_grid_a_box_names_without_a_callback():
    """A listener in sifti.js, not a Dash callback: Dash hands callbacks
    registered at import to the first app that starts, so a later app in the
    same process (tests make many) wouldn't get it."""
    panel = Grid(claims(), COLUMNS, search=True, id="claims")
    (box,) = search_boxes(panel)
    assert box.className == GRID_SEARCH
    script = (Path(sifti.__file__).parent / "sifti.js").read_text()
    assert f'var GRID_SEARCH = "{GRID_SEARCH}"' in script
    assert 'addEventListener("input"' in script
    assert "JSON.parse(node.id)" in script  # the grid the box names
    assert "node.parentElement" in script  # walking up from the <input>
    assert 'setGridOption("quickFilterText"' in script
    assert "getApiAsync" in script and "getApi(grid)" in script  # old and new


def test_selection_uses_checkboxes_and_rows_keep_their_ids():
    grid = the_grid(Grid(claims(), COLUMNS, selection="multiple", row_id="claim_id"))
    selection = grid.dashGridOptions["rowSelection"]
    assert selection["mode"] == "multiRow" and selection["checkboxes"]
    assert selection["headerCheckbox"] and selection["selectAll"] == "filtered"
    assert grid.getRowId == 'params.data["claim_id"]'
    single = the_grid(Grid(claims(), COLUMNS, selection="single"))
    assert single.dashGridOptions["rowSelection"]["mode"] == "singleRow"
    with pytest.raises(ValueError, match="selection"):
        Grid(claims(), COLUMNS, selection="some")


def test_muted_rows_are_marked_by_a_field():
    grid = the_grid(Grid(claims(), COLUMNS, muted_field="partial"))
    rule = grid.dashGridOptions["rowClassRules"][MUTED_ROW]
    assert 'params.data["partial"]' in rule
    assert f".{GRID_CLASS} .{MUTED_ROW} .ag-cell" in CSS


def test_a_found_row_is_banded_and_a_page_can_ask_to_reveal_it():
    from pathlib import Path

    import sifti
    from sifti.grid import FOUND_ROW, REVEAL_FUNCTION, REVEAL_NAMESPACE, reveal_row

    grid = the_grid(Grid(claims(), COLUMNS, found_field="found", muted_field="partial"))
    rules = grid.dashGridOptions["rowClassRules"]
    assert 'params.data["found"]' in rules[FOUND_ROW] and MUTED_ROW in rules
    assert f".{GRID_CLASS} .{FOUND_ROW} .ag-cell" in CSS
    assert reveal_row("claims", 42, 3) == {"grid": "claims", "row": "42", "stamp": 3}
    assert reveal_row({"type": "g", "n": 1}, "a")["grid"] == '{"n":1,"type":"g"}'
    script = (Path(sifti.__file__).parent / "sifti.js").read_text()
    assert f"window.dash_clientside.{REVEAL_NAMESPACE}" in script
    assert f"{REVEAL_FUNCTION}: reveal" in script
    assert 'ensureNodeVisible(node, "middle")' in script


def test_colors_follow_the_theme_dark_included():
    theme = Theme(app=DARK)
    grid = the_grid(Grid(claims(), COLUMNS, theme=theme))
    assert grid.style["--ag-background-color"] == DARK.surface
    assert grid.style["--ag-foreground-color"] == DARK.text
    assert grid.style["--ag-header-background-color"] == DARK.surface
    assert grid.style["--ag-border-color"] == DARK.border
    assert grid.style["--sifti-heading-weight"] == str(DARK.heading_weight)
    filled = the_grid(Grid(claims(), COLUMNS, header_fill="#123456"))
    assert filled.style["--ag-header-background-color"] == "#123456"
    assert ".sifti-grid .ag-header-cell-text" in CSS


def test_grid_options_add_to_and_override_the_grids_own():
    grid = the_grid(
        Grid(claims(), COLUMNS, hover=False, grid_options={"tooltipShowDelay": 0}),
    )
    assert grid.dashGridOptions["suppressRowHoverHighlight"]
    assert grid.dashGridOptions["tooltipShowDelay"] == 0
    assert grid.dashGridOptions["enableCellTextSelection"]  # the rest stay


def test_an_action_column_puts_a_button_in_the_rows_that_name_one():
    from sifti.grid import ACTION_CLASS, ACTION_RENDERER, action_column

    column = action_column("sweep", action="sweep-claim", header="Sweep")
    assert column["field"] == "sweep" and column["cellRenderer"] == ACTION_RENDERER
    assert column["cellRendererParams"] == {
        "action": "sweep-claim",
        "className": ACTION_CLASS,
    }
    assert column["filter"] is False and column["sortable"] is False
    assert action_column("open")["cellRendererParams"]["action"] == "open"


def test_an_action_columns_labels_can_have_colors_and_its_cells_no_focus_box():
    from sifti.grid import ACTION_CELL_CLASS, action_column

    colors = {"Sweep": "#1f9e98", "Sweep++": "#e8590c"}
    column = action_column("sweep", colors=colors)
    assert column["cellRendererParams"]["colors"] == colors
    assert column["cellClass"] == ACTION_CELL_CLASS
    assert column["cellStyle"]["justifyContent"] == "center"


def test_sifti_js_renders_the_action_columns_buttons():
    from pathlib import Path

    import sifti
    from sifti.grid import ACTION_CLASS, ACTION_RENDERER

    script = (Path(sifti.__file__).parent / "sifti.js").read_text()
    assert f"gridFunctions.{ACTION_RENDERER} = function" in script
    assert "props.setData(" in script  # cellRendererData, with the row's id
    css = (Path(sifti.__file__).parent / "sifti.css").read_text()
    assert f".{ACTION_CLASS} {{" in css
    assert "props.colors" in script  # a label's color
    assert "sifti-grid-action-cell.ag-cell-focus" in css


def test_a_text_column_can_link_each_rows_text_to_its_page():
    from pathlib import Path

    import sifti
    from sifti.grid import LINK_CLASS, LINK_RENDERER, linked, text_column

    column = text_column("text", "Claim", href_field="href", tooltip_field="tip")
    assert column["cellRenderer"] == LINK_RENDERER
    assert column["cellRendererParams"] == {
        "hrefField": "href",
        "className": LINK_CLASS,
    }
    assert column["tooltipField"] == "tip" and column["wrapText"] is True
    assert "cellRenderer" not in text_column("text")  # plain without one
    tabbed = text_column("text", href_field="href", new_tab=True)
    assert tabbed["cellRendererParams"]["newTab"] is True
    plain = {"field": "name", "cellRendererParams": {"keep": 1}}
    made = linked(plain, "url")
    assert made["cellRendererParams"] == {
        "keep": 1,
        "hrefField": "url",
        "className": LINK_CLASS,
    }
    assert plain == {"field": "name", "cellRendererParams": {"keep": 1}}  # a copy
    script = (Path(sifti.__file__).parent / "sifti.js").read_text()
    assert f"gridFunctions.{LINK_RENDERER} = function" in script
    assert "SAFE_HREF" in script  # never a javascript: address
    assert 'props.newTab ? "_blank"' in script
    css = (Path(sifti.__file__).parent / "sifti.css").read_text()
    assert f".{LINK_CLASS}," in css


def test_a_menu_column_offers_each_rows_choices():
    from sifti.grid import MENU_CLASS, MENU_RENDERER, menu_column

    column = menu_column("actions", prompt="Sweep…", header="Sweep")
    assert column["cellRenderer"] == MENU_RENDERER
    assert column["cellRendererParams"] == {"prompt": "Sweep…", "className": MENU_CLASS}
    assert column["headerName"] == "Sweep" and column["filter"] is False


def test_sifti_js_renders_the_menu_columns_menus():
    from pathlib import Path

    import sifti
    from sifti.grid import MENU_CLASS, MENU_RENDERER

    script = (Path(sifti.__file__).parent / "sifti.js").read_text()
    assert f"gridFunctions.{MENU_RENDERER} = function" in script
    css = (Path(sifti.__file__).parent / "sifti.css").read_text()
    assert f".{MENU_CLASS} {{" in css
    assert ".sifti-grid .ag-floating-filter .ag-input-field-input" in css


def test_a_selectable_grids_checkbox_column_is_just_wide_enough():
    from sifti.grid import SELECTION_PX

    grid = the_grid(Grid(claims(), COLUMNS, row_id="claim_id", selection="multiple"))
    column = grid.dashGridOptions["selectionColumnDef"]
    assert column["width"] == column["maxWidth"] == SELECTION_PX
    plain = the_grid(Grid(claims(), COLUMNS))
    assert "selectionColumnDef" not in plain.dashGridOptions
