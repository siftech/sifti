"""Code with highlighting and a Copy button, which copies the code exactly as
given; long code scrolls."""

import json

from sifti.dash import CodeView
from sifti.gallery.samples import claim_rows


def example():
    return CodeView(json.dumps(claim_rows()[:2], indent=2), "json", max_height=240)
