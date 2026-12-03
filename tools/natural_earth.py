"""Natural Earth's countries (a shapefile) as sifti's countries GeoJSON: ids
as ISO 3166-1 alpha-3 (Natural Earth's own code where there's none), features
sharing an id merged, coordinates rounded, repeated points and collapsed
rings removed, orientation as RFC 7946 asks.

    python tools/natural_earth.py ne_50m_admin_0_countries countries.geojson
"""
import json
import sys

from shapefile_read import read_dbf, read_shp


def code(record, *fields):
    for field in fields:
        value = str(record.get(field, "")).strip("\0 ")
        if value and value != "-99":
            return value
    return None


def signed_area(ring):
    return sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(ring, ring[1:], strict=False)) / 2


def contains(ring, point):
    x, y = point
    inside = False
    for (x0, y0), (x1, y1) in zip(ring, ring[1:], strict=False):
        if (y0 > y) != (y1 > y) and x < (x1 - x0) * (y - y0) / (y1 - y0) + x0:
            inside = not inside
    return inside


def cleaned(ring, places):
    out = []
    for x, y in ring:
        point = (round(x, places), round(y, places))
        if not out or point != out[-1]:
            out.append(point)
    if out and out[0] != out[-1]:
        out.append(out[0])
    return out if len(out) >= 4 and signed_area(out) != 0 else None


def polygons(rings, places):
    """Shapefile rings as GeoJSON polygons: outer rings (clockwise in a
    shapefile) each with the holes inside them; outer rings counterclockwise
    and holes clockwise, as RFC 7946 asks."""
    kept = [ring for ring in (cleaned(r, places) for r in rings) if ring]
    outers = [r for r in kept if signed_area(r) < 0]
    holes = [r for r in kept if signed_area(r) > 0]
    shapes = [[outer[::-1]] for outer in outers]
    for hole in holes:
        for index, outer in enumerate(outers):
            if contains(outer, hole[0]):
                shapes[index].append(hole)  # counterclockwise in the file: reversed below
                break
    return [[shape[0], *[h[::-1] for h in shape[1:]]] for shape in shapes]


def convert(stem, places):
    records = read_dbf(f"{stem}.dbf")
    shapes = read_shp(f"{stem}.shp")
    by_id = {}
    for record, rings in zip(records, shapes, strict=True):
        alpha3 = code(record, "ISO_A3", "ISO_A3_EH", "ADM0_A3")
        entry = by_id.setdefault(
            alpha3,
            {
                "properties": {
                    "ISO3166-1-Alpha-3": alpha3,
                    "ISO3166-1-Alpha-2": code(record, "ISO_A2", "ISO_A2_EH"),
                    "ADM0_A3": code(record, "ADM0_A3"),
                    "name": code(record, "NAME"),
                },
                "polygons": [],
            },
        )
        entry["polygons"] += polygons(rings, places)
    features = []
    for alpha3, entry in sorted(by_id.items()):
        if not entry["polygons"]:
            continue
        features.append(
            {
                "type": "Feature",
                "id": alpha3,
                "properties": entry["properties"],
                "geometry": {"type": "MultiPolygon", "coordinates": entry["polygons"]},
            },
        )
    return {"type": "FeatureCollection", "features": features}


if __name__ == "__main__":
    stem, target = sys.argv[1], sys.argv[2]
    places = int(sys.argv[3]) if len(sys.argv) > 3 else 3
    collection = convert(stem, places)
    text = json.dumps(collection, separators=(",", ":"), ensure_ascii=False)
    open(target, "w", encoding="utf-8").write(text)
    print(f"{len(collection['features'])} countries, {len(text):,} bytes")
