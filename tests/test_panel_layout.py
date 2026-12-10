"""Panel layouts: rows and stacks of children. Needs Dash, not plotly."""

import pytest

pytest.importorskip("dash")


def test_panels_arrange_their_children_in_rows_or_stacks():
    from sifti.dash import Panel

    def body_style(panel):
        # The content div: the outer div's last child.
        children = panel.children
        children = children if isinstance(children, list) else [children]
        return children[-1].style

    row = body_style(Panel(["a", "b"], arrange="row", spacing="lg"))
    assert row["display"] == "flex" and row["flexDirection"] == "row"
    assert row["gap"] == "20px" and row["flexWrap"] == "nowrap"  # FlexRow's
    stack = body_style(Panel(["a", "b"], arrange="stack", spacing=4, wrap=True))
    assert stack["flexDirection"] == "column" and stack["gap"] == "4px"
    aligned = body_style(
        Panel(["a"], arrange="row", align_items="center", justify="space-between"),
    )
    assert aligned["alignItems"] == "center"
    assert aligned["justifyContent"] == "space-between"
    assert "display" not in body_style(Panel(["a"]))  # unarranged: as before
    with pytest.raises(ValueError, match="row or stack"):
        Panel(["a"], arrange="grid")


def test_panels_size_their_title_and_description_together():
    from sifti.dash import Panel

    def header_sizes(panel):
        children = panel.children
        children = children if isinstance(children, list) else [children]
        header = children[0]
        parts = header.children if isinstance(header.children, list) else [header]
        return [part.style["fontSize"] for part in parts]

    small = Panel(["x"], title="Topics", description="Uncheck to exclude.", size="xs")
    assert header_sizes(small) == ["12px", "10px"]  # Mantine's xs
    large = Panel(["x"], title="Topics", description="More.", size="xl")
    assert header_sizes(large) == ["20px", "18px"]
    default = Panel(["x"], title="Topics", description="As before.")
    assert header_sizes(default)[1] == "13px"  # unsized: unchanged
    with pytest.raises(ValueError, match="size is one of"):
        Panel(["x"], title="Topics", size="huge")


def test_panels_hide_and_display_without_losing_their_style():
    from importlib import resources

    from sifti.dash import Panel

    shown = Panel(["x"], display="flex", m="md", className="mine")
    assert shown.style["display"] == "flex" and shown.style["marginTop"] == "16px"
    # sifti's class, then the caller's.
    assert shown.className == "sifti-panel mine"
    assert shown.hidden is False
    hidden = Panel(["x"], hidden=True, display="flex")
    assert hidden.hidden is True  # a callback toggles this, style untouched
    css = resources.files("sifti").joinpath("sifti.css").read_text()
    assert ".sifti-panel[hidden]" in css  # hidden wins over display: flex
    assert "display" not in Panel(["x"]).style  # unset: as before


# ----------------------------------------------------------- collapsible panels


def collapsible(**options):
    from sifti.dash import Panel

    return Panel(
        "content",
        title="Workflow code",
        description="What the cell runs.",
        collapsible=True,
        **options,
    )


def test_a_collapsible_panel_folds_under_its_title_row():
    panel = collapsible(expanded=False, papered=True)
    assert type(panel).__name__ == "Details" and panel.open is False
    assert "sifti-panel-collapsible" in panel.className.split()
    summary, body = panel.children
    assert type(summary).__name__ == "Summary"
    chevron, shown = summary.children  # the chevron first: on the left
    assert chevron.className == "sifti-panel-chevron"
    assert "Workflow code" in str(shown) and "What the cell runs." not in str(shown)
    assert "What the cell runs." in str(body)  # compact: shown when open
    assert panel.style["border"].startswith("1px solid")  # papered, as any panel
    assert collapsible().open is True  # expanded by default


def test_the_chevron_turns_as_its_side_has_it():
    # Left (the default): a disclosure triangle, before the title, turning
    # from right to down. Right: an accordion's, after it, from down to up.
    # sifti.css turns each by the title row's class.
    left = collapsible().children[0]
    assert "sifti-panel-chevron-left" in left.className.split()
    assert left.children[0].className == "sifti-panel-chevron"
    right = collapsible(chevron_position="right").children[0]
    assert "sifti-panel-chevron-right" in right.className.split()
    assert right.children[-1].className == "sifti-panel-chevron"
    with pytest.raises(ValueError, match="chevron_position is left or right"):
        collapsible(chevron_position="top")


def test_sifti_css_turns_the_left_chevron():
    # The left side's own turn is in sifti.css: without it, a left chevron
    # would point down and up, the right side's.
    from pathlib import Path

    import sifti

    css = (Path(sifti.__file__).parent / "sifti.css").read_text()
    assert ".sifti-panel-chevron-left > .sifti-panel-chevron" in css
    assert (
        ".sifti-panel-collapsible[open] > .sifti-panel-chevron-left"
        " > .sifti-panel-chevron" in css
    )


def test_a_full_layout_shows_the_description_while_collapsed():
    summary, body = collapsible(collapsed_layout="full").children
    assert "What the cell runs." in str(summary)
    assert "What the cell runs." not in str(body)
    with pytest.raises(ValueError, match="collapsed_layout"):
        collapsible(collapsed_layout="expanded")


def test_a_panels_id_keys_its_remembered_state():
    plain = collapsible(id="cell-3")
    assert getattr(plain, "data-sifti-key") == "cell-3"
    matched = collapsible(id={"type": "log-entry", "index": 7})
    assert getattr(matched, "data-sifti-key") == '{"index":7,"type":"log-entry"}'
    assert not hasattr(collapsible(), "data-sifti-key")  # no id: not remembered


def test_titles_can_be_a_row_of_components():
    from dash import html

    from sifti.dash import Panel

    title = [html.Span("10:42"), html.Span("search"), html.Span("3 results")]
    panel = Panel("details", title=title, collapsible=True)
    row = panel.children[0].children[1].children[0]  # after the chevron
    assert row.style["display"] == "flex" and row.style["alignItems"] == "center"
    plain = Panel("details", title=title)  # not collapsible: the same row
    assert type(plain).__name__ == "Div"
    assert plain.children[0].children[0].style["display"] == "flex"
