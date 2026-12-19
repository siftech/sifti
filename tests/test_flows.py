"""The flow canvas (sifti.flows): siftflo's, in sifti's theme and language,
with colors from meaning, everything else passed through."""

import importlib.util

import pytest

pytest.importorskip("dash")
pytest.importorskip("siftflo")
if importlib.util.find_spec("siftflo._imports_") is None:
    pytest.skip(
        "siftflo's component isn't built here (a checkout without its build)",
        allow_module_level=True,
    )

from sifti.colors import assign_concept_colors, use_concept_colors  # noqa: E402
from sifti.flows import (  # noqa: E402
    Flow,
    ProvenanceGraph,
    concept_color,
    confidence_color,
    flow_labels,
    flow_variables,
    row,
)
from sifti.i18n import use_locale  # noqa: E402
from sifti.theme import CONFIDENCE_SCALE, DARK, LIGHT, Theme, color_at  # noqa: E402


def payback():
    graph = ProvenanceGraph()
    graph.add_glyph("rate", kind="value", title="energy rate", at=(60, 80))
    graph.add_card(
        "claim",
        kind="claim",
        title="Payback ≤ 10 yr",
        at=(240, 50),
        inputs=[row("supports", "the rate", kind="supports")],
    )
    graph.add_edge("rate", "claim", target_port="supports")
    return graph


# ------------------------------------------------------------------ theme


def test_the_canvas_takes_the_theme_s_colors_and_font():
    light = flow_variables(Theme(app=LIGHT))
    assert light["--sf-ink"] == LIGHT.text
    assert light["--sf-muted"] == LIGHT.muted_text
    assert light["--sf-line"] == LIGHT.border
    assert light["--sf-card"] == LIGHT.surface
    assert light["--sf-font"] == LIGHT.font_family
    assert light["--sf-glyph-ink"] == LIGHT.background
    dark = flow_variables(Theme(app=DARK))
    assert dark["--sf-ink"] == DARK.text  # near-white on charcoal
    assert dark["--sf-selection"] == DARK.heading
    # What the app points at: the theme's highlight, not siftflo's blue.
    assert light["--sf-highlight"] == LIGHT.highlight
    assert dark["--sf-highlight"] == DARK.highlight
    # Every value is a CSS variable siftflo reads.
    assert all(name.startswith("--sf-") for name in light)


def test_flow_is_light_or_dark_as_the_theme_s_page_is():
    assert Flow(payback(), theme=Theme(app=LIGHT)).colorMode == "light"
    assert Flow(payback(), theme=Theme(app=DARK)).colorMode == "dark"
    assert Flow(payback(), theme=Theme(app=DARK), colorMode="light").colorMode == (
        "light"
    )


def test_the_app_s_style_adds_to_the_theme_s_and_wins():
    flow = Flow(payback(), style={"height": 500, "--sf-ink": "#000000"})
    assert flow.style["height"] == 500
    assert flow.style["--sf-ink"] == "#000000"
    assert flow.style["--sf-line"] == flow_variables()["--sf-line"]


# ------------------------------------------------------------------ language


def test_the_canvas_s_words_are_the_reader_s():
    assert flow_labels()["compact"] == "Compact"
    with use_locale("es"):
        flow = Flow(payback())
    assert flow.labels["compact"] == "Compacto"
    assert flow.labels["detail"] == "Detalle: {level}"  # siftflo fills it in
    assert flow.labels["status"] == "Estado: {label}"
    assert flow_labels()["status"] == "Status: {label}"
    # The app's own words win.
    assert Flow(payback(), labels={"glyph": "Dot"}).labels["glyph"] == "Dot"


# ------------------------------------------------------------- pass-through


def test_the_graph_and_every_other_prop_pass_through():
    graph = payback()
    flow = Flow(graph, id="flow", measures={"ring": 1.5}, calloutMode="list")
    assert flow.graph == graph.to_plotly_json()
    assert flow.id == "flow"
    assert flow.measures == {"ring": 1.5}
    assert flow.calloutMode == "list"
    # A dict of the graph's shape works too.
    assert Flow({"preset": "provenance", "nodes": []}).graph["preset"] == "provenance"


# ----------------------------------------------------------------- colors


def test_confidence_colors_are_sifti_s_confidence_scale():
    assert confidence_color(0.0) == color_at(0.0, CONFIDENCE_SCALE)
    assert confidence_color(0.72) == color_at(0.72, CONFIDENCE_SCALE)
    # No strength: the canvas's plain edge color; half: between.
    plain = flow_variables()["--sf-edge"]
    assert confidence_color(0.9, strength=0) == plain
    assert confidence_color(0.9, strength=0.5) not in (plain, confidence_color(0.9))


def test_concept_colors_are_the_screen_s():
    colors = assign_concept_colors(["russia", "ukraine"])
    assert concept_color("ukraine", colors) == colors["ukraine"]
    with use_concept_colors(colors):
        assert concept_color("russia") == colors["russia"]
        assert concept_color("nato") == colors.others_color  # no color of its own
    with pytest.raises(ValueError, match="assign_concept_colors"):
        concept_color("russia")  # no colors in use, none given


# ------------------------------------------------------------------- pins


def test_a_graph_with_pins_offers_the_pin_and_shows_the_person_s():
    from sifti import profile as profiles
    from sifti.flows import PINNED, pin_vocabulary, with_pins
    from sifti.profile import MemoryProfileStore, Owner, use_owner

    profiles._reset()
    profiles._store = MemoryProfileStore()
    try:
        with use_owner(Owner("user", "rosa")):
            profiles.pin("claim", "claim")
            shaped = with_pins(payback(), "claim")
        marks = shaped["vocabulary"]["marks"]
        assert marks[PINNED] == pin_vocabulary()["marks"][PINNED]
        assert marks[PINNED]["toggle"] is True
        nodes = {node["id"]: node for node in shaped["nodes"]}
        assert nodes["claim"]["marks"] == [PINNED]
        assert not nodes["rate"]["marks"]
        with use_locale("es"):
            assert pin_vocabulary()["marks"][PINNED]["label"] == "Anclado"
    finally:
        profiles._reset()


def test_a_pin_flipped_on_the_canvas_is_saved():
    from sifti import profile as profiles
    from sifti.flows import PINNED, save_toggled_pin
    from sifti.profile import MemoryProfileStore, Owner, use_owner

    profiles._reset()
    profiles._store = MemoryProfileStore()
    try:
        with use_owner(Owner("user", "rosa")):
            event = {"id": "claim", "mark": PINNED, "on": True, "data": {"rid": 7}}
            assert save_toggled_pin(event, "claim", title="Payback ≤ 10 yr")
            assert save_toggled_pin(
                event,
                "record",
                item=lambda toggled: toggled["data"]["rid"],
            )
            assert [(pin.kind, pin.item) for pin in profiles.pins()] == [
                ("record", "7"),
                ("claim", "claim"),
            ]
            assert not save_toggled_pin({**event, "mark": "starred"}, "claim")
            assert not save_toggled_pin(None, "claim")
            assert save_toggled_pin({**event, "on": False}, "claim")
            assert profiles.pinned_items("claim") == set()
    finally:
        profiles._reset()


# ------------------------------------------------------------- attention


def test_whos_looking_is_drawn_in_the_themes_colors():
    from sifti.flows import assistant_attention, teammate_attention, your_attention
    from sifti.theme import ASSISTANT_DARK, TEAMMATES_DARK, teammate_color
    from sifti.users import User

    light, dark = Theme(app=LIGHT), Theme(app=DARK)
    yours = your_attention(["read"], theme=light)
    assert yours == {
        "ids": ["read"],
        "color": LIGHT.highlight,
        "label": "You",
        "face": False,
    }
    assistant = assistant_attention(["search"], theme=dark)
    assert assistant["color"] == ASSISTANT_DARK and assistant["icon"] == "work"
    assert assistant["label"] == "Assistant"
    rosa = User(id="rosa-siftie", name="Rosa Siftie")
    hers = teammate_attention(rosa, ["cite"], theme=light)
    assert hers["initials"] == "RS" and hers["label"] == "Rosa Siftie"
    assert hers["color"] == teammate_color("rosa-siftie", light)
    # The same person, the same place in the palette, on a dark page.
    on_dark = teammate_attention(rosa, ["cite"], theme=dark)["color"]
    index = LIGHT.teammates.index(hers["color"])
    assert on_dark == TEAMMATES_DARK[index]
