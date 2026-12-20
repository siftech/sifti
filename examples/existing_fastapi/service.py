"""A FastAPI service you already have: an inventory, with its own routes.
Nothing here knows about sifti; head.py adds a page beside these routes.

    uvicorn service:server             # the service alone, as it was
"""

from __future__ import annotations

from fastapi import FastAPI, HTTPException

server = FastAPI(title="Inventory")

# An app's would be a database.
ITEMS = {
    "bolts": {"name": "Bolts", "count": 1200, "reorder_at": 500},
    "nuts": {"name": "Nuts", "count": 300, "reorder_at": 400},
    "washers": {"name": "Washers", "count": 950, "reorder_at": 300},
}


@server.get("/items")
def items() -> dict[str, dict]:
    return ITEMS


@server.get("/items/{item_id}")
def item(item_id: str) -> dict:
    if item_id not in ITEMS:
        raise HTTPException(status_code=404, detail=f"no item {item_id!r}")
    return ITEMS[item_id]
