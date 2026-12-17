"""Reading clicks (sifti.clicks): a chart's clickData, and a flow canvas's
click events, both through click_payload."""

from sifti.clicks import PAYLOAD_KEY, click_payload, click_values


def test_a_chart_s_payload_rides_at_the_end_of_its_customdata():
    click_data = {"points": [{"customdata": ["RT", "opposed", {PAYLOAD_KEY: 7}]}]}
    assert click_payload(click_data) == 7
    assert click_values(click_data) == ["RT", "opposed"]


def test_a_flow_canvas_s_click_gives_the_item_s_data():
    node = {"id": "claim", "time": 1797515764562, "data": {"claim": "c-12"}}
    port = {"node": "claim", "port": "supports", "side": "in", "time": 1, "data": 3}
    assert click_payload(node) == {"claim": "c-12"}
    assert click_payload(port) == 3
    # An item without data, and no click yet.
    assert click_payload({"id": "rate", "time": 2}) is None
    assert click_payload(None) is None
