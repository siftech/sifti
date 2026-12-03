"""Reading a polygon shapefile (.shp and .dbf), with no libraries: enough
for Natural Earth's boundaries."""
import struct


def read_dbf(path, encoding="utf-8"):
    """The attribute table: one dict per record."""
    data = open(path, "rb").read()
    count, header_length, record_length = struct.unpack("<IHH", data[4:12])
    fields, position = [], 32
    while data[position] != 0x0D:
        name = data[position : position + 11].split(b"\0")[0].decode("ascii")
        kind = chr(data[position + 11])
        length = data[position + 16]
        fields.append((name, kind, length))
        position += 32
    records = []
    for index in range(count):
        start = header_length + index * record_length + 1  # skip the deletion flag
        record, offset = {}, start
        for name, kind, length in fields:
            raw = data[offset : offset + length].decode(encoding, "replace").strip()
            offset += length
            if kind in "NF" and raw:
                try:
                    raw = float(raw) if "." in raw else int(raw)
                except ValueError:
                    pass
            record[name] = raw
        records.append(record)
    return records


def read_shp(path):
    """Each record's rings: lists of (x, y), as the file stores them
    (outer rings clockwise, holes counterclockwise)."""
    data = open(path, "rb").read()
    position, shapes = 100, []
    while position < len(data):
        _, length = struct.unpack(">ii", data[position : position + 8])
        content = data[position + 8 : position + 8 + length * 2]
        position += 8 + length * 2
        shape_type = struct.unpack("<i", content[:4])[0]
        if shape_type == 0:
            shapes.append([])
            continue
        parts_count, points_count = struct.unpack("<ii", content[36:44])
        parts = list(struct.unpack(f"<{parts_count}i", content[44 : 44 + 4 * parts_count]))
        start = 44 + 4 * parts_count
        flat = struct.unpack(f"<{2 * points_count}d", content[start : start + 16 * points_count])
        points = list(zip(flat[0::2], flat[1::2], strict=True))
        bounds = [*parts, points_count]
        shapes.append([points[bounds[i] : bounds[i + 1]] for i in range(parts_count)])
    return shapes
