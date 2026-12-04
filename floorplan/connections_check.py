from collections import deque
import math
from .validator import all_rooms, buildable_area, hallway_segments, violation

DOOR_MIN = 3

def shared_wall_length(a, b):
    best = 0
    if a["x"] + a["w"] == b["x"] or b["x"] + b["w"] == a["x"]:
        best = max(best, min(a["y"] + a["h"], b["y"] + b["h"]) - max(a["y"], b["y"]))
    if a["y"] + a["h"] == b["y"] or b["y"] + b["h"] == a["y"]:
        best = max(best, min(a["x"] + a["w"], b["x"] + b["w"]) - max(a["x"], b["x"]))
    return max(best, 0)

def build_graph(layout, door_min=DOOR_MIN):
    rooms = all_rooms(layout)
    graph = {r["name"]: set() for r in rooms}
    for i in range(len(rooms)):
        for j in range(i + 1, len(rooms)):
            if shared_wall_length(rooms[i], rooms[j]) >= door_min:
                graph[rooms[i]["name"]].add(rooms[j]["name"])
                graph[rooms[j]["name"]].add(rooms[i]["name"])
    return graph

def reachable_rooms(graph, start):
    seen, queue = {start}, deque([start])
    while queue:
        room = queue.popleft()
        for nxt in graph[room]:
            if nxt not in seen:
                seen.add(nxt)
                queue.append(nxt)
    return seen

def check_reachability(layout, entrance_room="living", door_min=DOOR_MIN):
    graph = build_graph(layout, door_min)
    if entrance_room not in graph:
        return [violation("F5", f"entrance room '{entrance_room}' is not in the layout", [entrance_room])]
    seen = reachable_rooms(graph, entrance_room)
    return [
        violation("F5", f"{name} cannot be reached from {entrance_room}", [name])
        for name in sorted(graph) if name not in seen
    ]

def check_no_gaps(inp, layout):
    width, length = buildable_area(inp)
    total = sum(r["w"] * r["h"] for r in all_rooms(layout))
    if total == width * length:
        return []
    diff = width * length - total
    word = "unused" if diff > 0 else "extra"
    severity = "warning" if diff > 0 else "error"
    return [violation("H4", f"rooms cover {total} sq ft of {width * length} sq ft ({abs(diff)} sq ft {word})", [], severity)]

HALLWAY = "hallway"

def expected_connections(inp):
    names_by_type = {}
    attached = {}
    for r in inp["rooms"]:
        names_by_type.setdefault(r["type"], []).append(r["name"])
        if r["type"] == "bathroom" and r.get("attached_to"):
            attached[r["name"]] = r["attached_to"]
    pairs = []
    for room_type in ("living", "bedroom", "bathroom"):
        pairs += [(name, attached.get(name, HALLWAY)) for name in names_by_type.get(room_type, [])]
    living = names_by_type.get("living", [])
    if living:
        pairs += [(kitchen, living[0]) for kitchen in names_by_type.get("kitchen", [])]
    return pairs

LIVING_ALTERNATIVE_TYPES = ("bedroom", "bathroom")

def longest_shared_wall(room, others):
    return max((shared_wall_length(room, other) for other in others), default=0)

def check_hallway_requirement(name, room_type, rooms, halls, living_rooms, door_min=DOOR_MIN):
    if name not in rooms:
        return [violation("H6", f"{name} is missing from the layout", [name])]
    room = rooms[name]
    hall_names = [hall["name"] for hall in halls]

    if room_type in LIVING_ALTERNATIVE_TYPES:
        hall_wall = longest_shared_wall(room, halls)
        living_wall = longest_shared_wall(room, living_rooms)
        if max(hall_wall, living_wall) >= door_min:
            return []
        hall_note = "" if halls else " (the layout has no hallway)"
        living_note = "" if living_rooms else " (the layout has no living room)"
        return [violation(
            "H6",
            f"{name} shares {hall_wall} ft with the hallway network{hall_note} and {living_wall} ft "
            f"with a living room{living_note}; needs {door_min} ft with one of them",
            [name] + hall_names + [living["name"] for living in living_rooms],
        )]

    if not halls:
        return []
    hall_wall = longest_shared_wall(room, halls)
    if hall_wall >= door_min:
        return []
    return [violation(
        "H6", f"{name} shares {hall_wall} ft with the hallway network; needs {door_min} ft", [name] + hall_names)]

def check_required_connections(inp, layout, door_min=DOOR_MIN):
    rooms = {r["name"]: r for r in layout["rooms"]}
    halls = hallway_segments(layout)
    types = {r["name"]: r["type"] for r in inp["rooms"]}
    living_rooms = [rooms[name] for name, kind in types.items() if kind == "living" and name in rooms]
    rooms.update({hall["name"]: hall for hall in halls})
    found = []

    for a, b in expected_connections(inp):
        if b == HALLWAY:
            found += check_hallway_requirement(a, types.get(a), rooms, halls, living_rooms, door_min)
            continue

        missing = [name for name in (a, b) if name not in rooms]
        if missing:
            found.append(violation("H6", f"{missing[0]} is missing from the layout, so {a} and {b} cannot connect", [a, b]))
            continue
        length = shared_wall_length(rooms[a], rooms[b])
        if length < door_min:
            found.append(violation("H6", f"{a} and {b} share {length} ft of wall, need {door_min} ft", [a, b]))
    return found

def check_hallway_connectivity(layout, door_min=DOOR_MIN):
    halls = hallway_segments(layout)
    if len(halls) <= 1:
        return []

    graph = {hall["name"]: set() for hall in halls}
    for i, first in enumerate(halls):
        for second in halls[i + 1:]:
            if shared_wall_length(first, second) >= door_min:
                graph[first["name"]].add(second["name"])
                graph[second["name"]].add(first["name"])

    seen = reachable_rooms(graph, halls[0]["name"])
    missing = sorted(set(graph) - seen)
    if missing:
        return [violation("HW2", f"Hallway segments are disconnected: {', '.join(missing)}", missing)]
    return []

def check_bedroom_through_bedroom(inp, layout, entrance_room, door_min=DOOR_MIN):
    types = {r["name"]: r["type"] for r in inp["rooms"]}
    graph = build_graph(layout, door_min)
    if entrance_room not in graph:
        return []
    everyone = reachable_rooms(graph, entrance_room)
    seen, queue = {entrance_room}, deque([entrance_room])
    while queue:
        room = queue.popleft()
        if types.get(room) == "bedroom" and room != entrance_room:
            continue
        for nxt in graph[room]:
            if nxt not in seen:
                seen.add(nxt)
                queue.append(nxt)
    return [
        violation("F1", f"{name} can only be reached through another bedroom", [name])
        for name in sorted(everyone - seen) if types.get(name) == "bedroom"
    ]

HALLWAY_WIDTH = (3, 4)
HALLWAY_MIN_LENGTH = 12

ENTRANCE_EDGE = {
    "up":    {"N": "top", "S": "bottom", "E": "right", "W": "left"},
    "down":  {"N": "bottom", "S": "top", "E": "left", "W": "right"},
    "left":  {"N": "left", "S": "right", "E": "top", "W": "bottom"},
    "right": {"N": "right", "S": "left", "E": "bottom", "W": "top"},
}

def check_hallway_shape(layout):
    halls = hallway_segments(layout)
    found = []
    total_long_side = 0
    for hall in halls:
        short, long_ = sorted([hall["w"], hall["h"]])
        total_long_side += long_
        if not HALLWAY_WIDTH[0] <= short <= HALLWAY_WIDTH[1]:
            found.append(violation(
                "HW1", f"{hall['name']} is {short} ft wide, must be {HALLWAY_WIDTH[0]} to {HALLWAY_WIDTH[1]} ft",
                [hall["name"]],
            ))
    if halls and total_long_side < HALLWAY_MIN_LENGTH:
        found.append(violation(
            "HW1", f"Hallway network has {total_long_side} ft total length; needs at least {HALLWAY_MIN_LENGTH} ft",
            [hall["name"] for hall in halls],
        ))
    return found

def check_no_5x5_hallway_square(layout):
    halls = hallway_segments(layout)

    if not halls:
        return []

    min_x = min(hall["x"] for hall in halls)
    min_y = min(hall["y"] for hall in halls)

    max_x = max(hall["x"] + hall["w"] for hall in halls)
    max_y = max(hall["y"] + hall["h"] for hall in halls)

    for start_x in range(math.floor(min_x), math.floor(max_x) - 4):
        for start_y in range(math.floor(min_y), math.floor(max_y) - 4):

            square_is_covered = True

            for dx in range(5):
                for dy in range(5):

                    cell_x = start_x + dx + 0.5
                    cell_y = start_y + dy + 0.5

                    covered = any(
                        hall["x"] <= cell_x < hall["x"] + hall["w"]
                        and
                        hall["y"] <= cell_y < hall["y"] + hall["h"]
                        for hall in halls
                    )

                    if not covered:
                        square_is_covered = False
                        break

                if not square_is_covered:
                    break

            if square_is_covered:
                return [
                    violation(
                        "HW3",
                        (
                            "Hallway network contains a complete "
                            f"5x5 ft square at ({start_x}, {start_y}). "
                            "Hallway area must not accommodate a 5x5 ft square."
                        ),
                        [hall["name"] for hall in halls],
                    )
                ]

    return []

def check_entrance_wall(inp, layout):
    living = next((r["name"] for r in inp["rooms"] if r["type"] == "living"), None)
    room = next((r for r in layout["rooms"] if r["name"] == living), None)
    if room is None:
        return []
    width, length = buildable_area(inp)
    edge = ENTRANCE_EDGE[inp.get("north", "up")][inp["entrance"]]
    touches = {
        "bottom": room["y"] == 0,
        "top": room["y"] + room["h"] == length,
        "left": room["x"] == 0,
        "right": room["x"] + room["w"] == width,
    }[edge]
    if touches:
        return []
    return [violation(
        "E1", f"{living} must touch the {edge} edge of the plot (entrance side {inp['entrance']}), but it does not",
        [living])]
