"""Pattern-matching ids: next_id and id_section, and match_id for callbacks."""

import threading

import pytest

pytest.importorskip("dash")

from dash import ALL, MATCH

from sifti.dash import id_section, match_id, next_id


def test_outside_sections_ids_never_repeat_and_carry_no_section():
    first, second = next_id("probe-a"), next_id("probe-a")
    assert second["index"] == first["index"] + 1  # one counter per type
    assert "section" not in first and first["type"] == "probe-a"
    assert next_id("probe-b", label="agree")["label"] == "agree"


def test_sections_number_afresh_each_build_and_mark_their_ids():
    def build():
        with id_section("claims"):
            return [next_id("grid", label=label) for label in ("agree", "neutral")]

    first, again = build(), build()
    assert first == again  # the same page gives the same ids
    assert [grid["index"] for grid in first] == [0, 1]
    assert first[0]["section"] == "claims"
    with id_section("page"):
        with id_section("claims") as path:
            assert path == "page/claims"
            assert next_id("grid")["section"] == "page/claims"
        assert next_id("grid") == {"type": "grid", "section": "page", "index": 0}


def test_ids_keep_their_own_keys_and_dash_safe_values():
    with pytest.raises(ValueError, match="sets index itself"):
        next_id("grid", index=3)
    with pytest.raises(TypeError, match="string, number, or boolean"):
        next_id("grid", needle=["a", "list"])


def test_each_request_keeps_its_own_section():
    seen = {}
    with id_section("claims"):

        def other_request():
            seen["id"] = next_id("probe-thread")

        worker = threading.Thread(target=other_request)
        worker.start()
        worker.join()
    assert "section" not in seen["id"]  # another thread isn't in this section


def test_non_ascii_id_values_are_encoded_and_decode_back():
    from sifti.ids import from_id, id_safe

    chinese = next_id("regard_polar", term="中国")
    assert chinese["term"] == "%E4%B8%AD%E5%9B%BD"  # ASCII: Dash can match it
    assert chinese["term"].isascii() and from_id(chinese["term"]) == "中国"
    english = next_id("regard_polar", term="united states")
    assert english["term"] == "united states"  # ASCII ids are unchanged
    already = next_id("regard_polar", term=id_safe("中国"))
    assert already["term"] == chinese["term"]  # encoded by hand: not twice
    assert from_id(3) == 3 and from_id("nato") == "nato"
    assert from_id(id_safe("50% off")) == "50% off"  # "%" round-trips too


def test_match_id_names_the_keys_next_id_gave():
    """A pattern matches an id when it has exactly the id's keys, each value
    equal or a wildcard: what Dash checks."""

    def matches(pattern, element_id):
        wildcards = (ALL, MATCH)
        return pattern.keys() == element_id.keys() and all(
            value in wildcards or value == element_id[key]
            for key, value in pattern.items()
        )

    saved = next_id("btn_save_context", context="spam")
    pattern = match_id("btn_save_context", context=ALL)
    assert pattern == {"type": "btn_save_context", "index": MATCH, "context": ALL}
    assert matches(pattern, saved)
    assert match_id("btn_save_context", index=ALL, context=ALL)["index"] == ALL
    assert match_id("btn_save_context", index=3, context=ALL)["index"] == 3
    assert not matches(match_id("btn_save_context"), saved)  # context unnamed
    with id_section("page"):
        within = next_id("grid", label="agree")
    assert not matches(match_id("grid", label=ALL), within)  # no section given
    assert matches(match_id("grid", section="page", label=ALL), within)
    assert matches(match_id("grid", section=ALL, label="agree"), within)
    chinese = next_id("regard_polar", term="中国")
    assert matches(match_id("regard_polar", term="中国"), chinese)  # encoded alike
    with pytest.raises(ValueError, match="sets type itself"):
        match_id("grid", type="other")
