"""Component ids that survive any text: non-ASCII values percent-encoded.

Dash matches pattern-matching ids between the browser and the server as
strings, and the two render non-ASCII characters differently, so an id like
{"type": "regard_polar", "term": "中国"} silently matches no callback: clicks
on that component never arrive. next_id (sifti.dash) encodes such
values itself; decode them in a callback with from_id:

    term = from_id(ctx.triggered_id["term"])  # "中国" again

ASCII values pass through unchanged, so English ids look as they always did.
"""

from __future__ import annotations

from typing import Any
from urllib.parse import quote, unquote

# Printable ASCII passes through unchanged, except "%" itself, which must be
# encoded so decoding stays unambiguous.
ID_SAFE = "".join(chr(code) for code in range(32, 127) if chr(code) != "%")


def id_safe(text: str) -> str:
    """Text for a component id: non-ASCII characters (and "%") percent-
    encoded, "中国" as "%E4%B8%AD%E5%9B%BD"; other ASCII unchanged."""
    return quote(text, safe=ID_SAFE)


def from_id(value: Any) -> Any:
    """The original text of an id value encoded by id_safe or next_id;
    anything else back as it is."""
    return unquote(value) if isinstance(value, str) else value


def id_values_safe(values: dict[str, Any]) -> dict[str, Any]:
    """An id's values with every non-ASCII text encoded. ASCII text is left
    alone, so values a caller already encoded aren't encoded twice."""
    return {
        key: (
            id_safe(value) if isinstance(value, str) and not value.isascii() else value
        )
        for key, value in values.items()
    }
