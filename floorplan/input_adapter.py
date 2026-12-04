

def build_room_specs(input_data, room_size_table):

    room_specs = {}

    for room in input_data["rooms"]:
        name = room["name"]
        room_type = room["type"]

        if room_type not in room_size_table:
            raise ValueError(
                f"No room dimensions configured for type: {room_type}"
            )

        base_min, base_max = room_size_table[room_type]

        min_dimensions = list(base_min)
        max_dimensions = list(base_max)

        if "min" in room:
            min_dimensions = list(room["min"])

        if "max" in room:
            max_dimensions = list(room["max"])

        if len(min_dimensions) != 2 or len(max_dimensions) != 2:
            raise ValueError(
                f"Invalid dimensions for room: {name}"
            )

        min_width, min_height = min_dimensions
        max_width, max_height = max_dimensions

        if min_width > max_width or min_height > max_height:
            raise ValueError(
                f"Minimum dimensions exceed maximum dimensions for room: {name}"
            )

        room_specs[name] = {
            "min_width": min_width,
            "max_width": max_width,
            "min_height": min_height,
            "max_height": max_height,
        }

    return room_specs

def build_solver_arguments(input_data, room_size_table):

    plot = input_data["plot"]

    if len(plot) != 2:
        raise ValueError(
            "Plot must contain exactly [width, length]"
        )

    plot_width, plot_height = plot

    input_setbacks = input_data.get("setbacks", {})

    setbacks = {
        "left": input_setbacks.get("left", 0),
        "right": input_setbacks.get("right", 0),
        "front": input_setbacks.get("front", 0),
        "back": input_setbacks.get("back", 0),
    }

    room_specs = build_room_specs(
        input_data,
        room_size_table
    )

    layout_input = {
        "rooms": [
            {
                "name": room["name"],
                "type": room["type"],
                **(
                    {"zone": room["zone"]}
                    if "zone" in room else {}
                ),
                **(
                    {"zone_mode": room["zone_mode"]}
                    if "zone_mode" in room else {}
                ),
                **(
                    {"attached_to": room["attached_to"]}
                    if "attached_to" in room else {}
                ),
            }
            for room in input_data["rooms"]
        ],
        "entrance": input_data["entrance"],
        "north": input_data.get("north", "up"),
    }

    return {
        "plot_width": plot_width,
        "plot_height": plot_height,
        "room_specs": room_specs,
        "setbacks": setbacks,
        "include_hallway": True,
        "layout_input": layout_input,
    }

CONNECTED_TYPES = ("living", "bedroom", "bathroom", "kitchen")

GAP_WEIGHT = 20

def build_preferred_adjacencies(input_data):
    names = {}
    for room in input_data["rooms"]:
        names.setdefault(room["type"], []).append(room["name"])

    pairs = []
    for room in input_data["rooms"]:
        if room["type"] == "bathroom" and not room.get("attached_to"):
            pairs += [(room["name"], bedroom) for bedroom in names.get("bedroom", [])]
    for dining in names.get("dining", []):
        pairs += [(dining, kitchen) for kitchen in names.get("kitchen", [])]
        pairs += [(dining, living) for living in names.get("living", [])[:1]]
    return pairs

def build_preference_arguments(input_data, room_size_table, preferred_sizes=None):
    args = build_solver_arguments(input_data, room_size_table)
    specs = args["room_specs"]
    preferred_sizes = preferred_sizes or {}

    preferences = {}
    for room in input_data["rooms"]:
        spec = specs[room["name"]]
        spec["rotatable"] = (
            spec["min_width"] != spec["min_height"]
            or spec["max_width"] != spec["max_height"]
        )
        if room["type"] in preferred_sizes:
            spec["pref_width"], spec["pref_height"] = preferred_sizes[room["type"]]
        if room.get("zone"):
            preferences[room["name"]] = {
                "zone": room["zone"],
                "zone_mode": room.get("zone_mode", "try"),
            }

    pins = {}
    for pin in input_data.get("pins", []):
        pins[pin["room"]] = {
            side: pin[side] for side in ("width", "height") if pin.get(side) is not None
        }

    return {
        "plot_width": args["plot_width"],
        "plot_height": args["plot_height"],
        "room_specs": specs,
        "setbacks": args["setbacks"],
        "include_hallway": True,
        "layout_input": args["layout_input"],
        "preferences": preferences,
        "preferred_adjacencies": build_preferred_adjacencies(input_data),
        "pinned_dimensions": pins or None,
        "entrance": input_data["entrance"],
        "north": input_data.get("north", "up"),
        "entrance_room": next(
            (r["name"] for r in input_data["rooms"] if r["type"] == "living"), None
        ),
        "must_connect": [
            r["name"] for r in input_data["rooms"] if r["type"] not in CONNECTED_TYPES
        ],
        "gap_weight": GAP_WEIGHT,
    }

def build_no_hallway_arguments(args, input_data):
    living = args["entrance_room"]
    pairs = []
    for room in input_data["rooms"]:
        if room["name"] == living or room["type"] not in CONNECTED_TYPES + ("living",):
            continue
        pairs.append((room["name"], room.get("attached_to") or living))

    return {
        **args,
        "include_hallway": False,
        "layout_input": None,
        "required_adjacencies": pairs,
        "entrance_wall": True,
    }
