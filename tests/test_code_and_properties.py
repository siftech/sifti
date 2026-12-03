"""sifti.dash's CodeView, and PropVals' list layout."""

import pytest
from dash import dcc

from sifti.dash import CodeView, PropVals


def find_all(component, kind):
    """Every component of type `kind` in a Dash component tree."""
    found = [component] if isinstance(component, kind) else []
    children = getattr(component, "children", None)
    if children is None or isinstance(children, str):
        return found
    for child in children if isinstance(children, (list, tuple)) else [children]:
        found.extend(find_all(child, kind))
    return found


# ------------------------------------------------------------------ code


def test_code_views_highlight_scroll_and_copy_the_exact_text():
    code = '{"tool": "post_summary",\n "note": "Use ``` for code"}'
    view = CodeView(code, "json", max_height=300, id="serialized")
    assert view.id == "serialized" and "sifti-code-view" in view.className
    (markdown,) = find_all(view, dcc.Markdown)
    fence = markdown.children.split("\n", 1)[0]
    assert fence == "````json"  # longer than the code's own ``` run
    assert markdown.children.endswith("\n````")
    assert markdown.highlight_config == {"theme": "light"}
    scroller = view.children[0]
    assert scroller.style["maxHeight"] == "300px"
    assert scroller.style["overflow"] == "auto"
    (clipboard,) = find_all(view, dcc.Clipboard)
    assert clipboard.content == code  # exactly as given, never the rendering
    assert clipboard.style["position"] == "absolute"  # stays put as code scrolls
    plain = CodeView("x = 1", "python", max_height=None, copy=False)
    assert not find_all(plain, dcc.Clipboard)
    assert plain.children[0].style["maxHeight"] is None


def test_code_views_match_dark_pages():
    from sifti.theme import theme_named, use_theme

    with use_theme(theme_named("dark")):
        (markdown,) = find_all(CodeView("<a/>", "xml"), dcc.Markdown)
    assert markdown.highlight_config == {"theme": "dark"}


# ------------------------------------------------------------------ properties


def test_property_lists_put_each_label_above_its_value():
    values = {"Model": "gpt-x", "Tools": ["search", "fetch"]}
    listing = PropVals(values, layout="list")
    assert listing.style["flexDirection"] == "column"
    rows = listing.children
    assert len(rows) == 2
    label, values = rows[0].children
    assert label.children == "Model"  # the label first, its value below
    with pytest.raises(ValueError, match="inline, stacked, or list"):
        PropVals({"a": 1}, layout="grid")
