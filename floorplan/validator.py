
BASE_SIZES = {
    "living": ([12, 12], [20, 20]),
    "kitchen": ([8, 8], [12, 12]),
    "bedroom": ([10, 10], [16, 16]),
    "bathroom": ([5, 7], [8, 10]),
}

SIZE_ALIASES = {
    "dining": "living",
    "study": "living",
    "utility": "kitchen",
    "store": "kitchen",
    "storage": "kitchen",
    "laundry": "kitchen",
}

SIZE_TABLE = {
    **BASE_SIZES,
    **{alias: (list(BASE_SIZES[base][0]), list(BASE_SIZES[base][1]))
       for alias, base in SIZE_ALIASES.items()},
}

def violation(code, message, rooms, severity="error"):
    return {"code": code, "message": message, "rooms": list(rooms), "severity": severity}

def check_input(inp):
    found = []
    if inp.get("entrance") not in ("N", "E", "S", "W"):
        found.append(violation("I1", f"entrance must be N, E, S or W, got {inp.get('entrance')!r}", []))
    if inp.get("north", "up") not in ("up", "down", "left", "right"):
        found.append(violation("I1", f"north must be up, down, left or right, got {inp.get('north')!r}", []))
    rooms = inp.get("rooms") or []
    if not rooms:
        found.append(violation("I1", "the input has no rooms", []))
    seen = set()
    for room in rooms:
        name = room.get("name")
        if name == "hallway" or (isinstance(name, str) and name.startswith("hallway_") and name[8:].isdigit()):
            found.append(violation("I1", f"room name '{name}' is reserved for the hallway", [name]))
        if name in seen:
            found.append(violation("I1", f"two rooms are named '{name}'", [name]))
        seen.add(name)
    names = [room.get("name") for room in rooms]
    for room in rooms:
        target = room.get("attached_to")
        if target and target not in names:
            found.append(violation(
                "I1", f"{room.get('name')} is attached to '{target}', which is not in the input",
                [room.get("name"), target]))
    return found

def buildable_area(inp):
    plot_w, plot_l = inp["plot"]
    s = inp.get("setbacks", {})
    width = plot_w - s.get("left", 0) - s.get("right", 0)
    length = plot_l - s.get("front", 0) - s.get("back", 0)
    return width, length

HALLWAY_ID = "hallway_1"

def hallway_segments(layout):
    segments = layout.get("hallway_segments")
    if segments is None:
        one = layout.get("hallway")
        segments = [one] if one else []
    return [{**s, "name": s.get("id") or f"hallway_{i + 1}"} for i, s in enumerate(segments)]

def all_rooms(layout):
    return list(layout["rooms"]) + hallway_segments(layout)

def check_inside_plot(inp, layout):
    width, length = buildable_area(inp)
    found = []
    for r in all_rooms(layout):
        if r["x"] < 0 or r["y"] < 0 or r["x"] + r["w"] > width or r["y"] + r["h"] > length:
            found.append(violation(
                "H1",
                f"{r['name']} sticks out of the buildable area ({width} x {length} ft)",
                [r["name"]],
            ))
    return found

def check_no_overlap(layout):
    rooms = all_rooms(layout)
    found = []
    for i in range(len(rooms)):
        for j in range(i + 1, len(rooms)):
            a, b = rooms[i], rooms[j]
            overlaps = (
                a["x"] < b["x"] + b["w"] and b["x"] < a["x"] + a["w"]
                and a["y"] < b["y"] + b["h"] and b["y"] < a["y"] + a["h"]
            )
            if overlaps:
                found.append(violation(
                    "H3",
                    f"{a['name']} and {b['name']} overlap",
                    [a["name"], b["name"]],
                ))
    return found

def check_size_limits(inp, layout, size_table=SIZE_TABLE):
    found = []
    types = {r["name"]: r for r in inp["rooms"]}
    for r in layout["rooms"]:
        spec = types.get(r["name"])
        if spec is None:
            found.append(violation("H2", f"{r['name']} is not in the input", [r["name"]]))
            continue
        if spec["type"] not in size_table:
            found.append(violation(
                "H2", f"no size rule for room type '{spec['type']}' ({r['name']})", [r["name"]]))
            continue
        table_min, table_max = size_table[spec["type"]]
        lo = sorted(spec.get("min", table_min))
        hi = sorted(spec.get("max", table_max))
        sides = sorted([r["w"], r["h"]])
        if sides[0] < lo[0] or sides[1] < lo[1]:
            found.append(violation(
                "H2",
                f"{r['name']} is {r['w']} x {r['h']} ft, below its minimum of {lo[0]} x {lo[1]} ft",
                [r["name"]],
            ))
        if sides[0] > hi[0] or sides[1] > hi[1]:
            found.append(violation(
                "H2",
                f"{r['name']} is {r['w']} x {r['h']} ft, above its maximum of {hi[0]} x {hi[1]} ft",
                [r["name"]],
            ))
    for pin in inp.get("pins", []):
        room = next((r for r in layout["rooms"] if r["name"] == pin["room"]), None)
        if room is None:
            found.append(violation("H2", f"pinned room {pin['room']} is missing", [pin["room"]]))
            continue
        if "width" in pin and room["w"] != pin["width"]:
            found.append(violation(
                "H2", f"{pin['room']} width is {room['w']}, pinned to {pin['width']}", [pin["room"]]))
        if "height" in pin and room["h"] != pin["height"]:
            found.append(violation(
                "H2", f"{pin['room']} height is {room['h']}, pinned to {pin['height']}", [pin["room"]]))
    return found

def validate(inp, layout, size_table=SIZE_TABLE):
    return (
        check_inside_plot(inp, layout)
        + check_no_overlap(layout)
        + check_size_limits(inp, layout, size_table)
    )