import argparse
import copy
import json
import math
import sys

from validate_all import adapt_solver_result, errors_only, validate_all, warnings_only

EXIT_VALID = 0
EXIT_INVALID = 1
EXIT_FILE_PROBLEM = 2

RECT_FIELDS = ("x", "y", "w", "h")
SOLVER_SUCCESS = "success"

BUILDABLE = "buildable"
PLOT = "plot"
COORDINATE_SYSTEMS = (BUILDABLE, PLOT)
COORDINATE_MARKER = "coordinate_system"
SETBACK_SIDES = ("front", "back", "left", "right")
POSITIONED_LISTS = ("rooms", "hallway_segments", "doors", "windows")

class FileProblem(Exception):
    pass

def read_json(path):
    try:
        with open(path, encoding="utf-8-sig") as f:
            return json.load(f)
    except FileNotFoundError:
        raise FileProblem(f"file not found: {path}") from None
    except json.JSONDecodeError as e:
        raise FileProblem(f"{path} is not valid JSON (line {e.lineno}, column {e.colno}: {e.msg})") from None
    except (OSError, UnicodeDecodeError) as e:
        raise FileProblem(f"could not read {path}: {e}") from None

def load_input(path):
    data = read_json(path)
    if isinstance(data, dict) and isinstance(data.get("input"), dict):
        data = data["input"]
    check_input_shape(data, path)
    if data.get("setbacks", {}) is None:
        data = {**data, "setbacks": {}}
    return data

def load_layout(path, layout_index=0):
    return to_layout(read_json(path), path, layout_index)

def to_layout(data, path="layout", layout_index=0):
    if not isinstance(data, dict):
        raise FileProblem(f"{path}: the layout must be a JSON object")

    if "layouts" in data:
        layouts = data["layouts"]
        if not isinstance(layouts, list) or not layouts:
            raise FileProblem(f"{path}: 'layouts' must be a non-empty list")
        if not 0 <= layout_index < len(layouts):
            raise FileProblem(
                f"{path}: layout index {layout_index} does not exist (the file has {len(layouts)} layouts)")
        return to_layout(layouts[layout_index], f"{path} layouts[{layout_index}]")

    if "status" in data or isinstance(data.get("rooms"), dict):
        if data.get("status") != SOLVER_SUCCESS:
            reason = data.get("message") or "no message"
            raise FileProblem(f"{path}: the solver result has status {data.get('status')!r} ({reason})")
        if not isinstance(data.get("rooms"), dict):
            raise FileProblem(f"{path}: a solver result must have a 'rooms' dictionary")
        try:
            layout = adapt_solver_result(data)
        except ValueError as e:
            raise FileProblem(f"{path}: {e}") from None
    else:
        layout = data

    check_layout_shape(layout, path)
    return layout

def is_whole_number(value):
    return isinstance(value, int) and not isinstance(value, bool)

def check_rectangle(rect, label, path):
    if not isinstance(rect, dict):
        raise FileProblem(f"{path}: {label} must be a JSON object")
    for field in RECT_FIELDS:
        if not is_whole_number(rect.get(field)):
            raise FileProblem(f"{path}: {label} needs a whole number '{field}', got {rect.get(field)!r}")
    if rect["w"] <= 0 or rect["h"] <= 0:
        raise FileProblem(f"{path}: {label} must have a positive width and height")

def check_layout_shape(layout, path="layout"):
    rooms = layout.get("rooms")
    if not isinstance(rooms, list):
        raise FileProblem(f"{path}: the layout needs a 'rooms' list")
    for i, room in enumerate(rooms):
        label = f"room {i + 1}"
        if isinstance(room, dict) and not isinstance(room.get("name"), str):
            raise FileProblem(f"{path}: {label} needs a 'name'")
        check_rectangle(room, f"{label} ({room.get('name')})" if isinstance(room, dict) else label, path)

    segments = layout.get("hallway_segments")
    if segments is not None:
        if not isinstance(segments, list):
            raise FileProblem(f"{path}: 'hallway_segments' must be a list")
        for i, segment in enumerate(segments):
            check_rectangle(segment, f"hallway segment {i + 1}", path)
    elif layout.get("hallway") is not None:
        check_rectangle(layout["hallway"], "hallway", path)

    check_positions(layout, "doors", "door", required=("x", "y"), optional=(), path=path)
    check_positions(layout, "windows", "window", required=("x",), optional=("y",), path=path)

def is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)

def describe(item):
    if not isinstance(item, dict):
        return ""
    if isinstance(item.get("between"), list):
        return f" ({' / '.join(str(name) for name in item['between'])})"
    if item.get("room") is not None:
        return f" ({item['room']}, {item.get('wall', '?')} wall)"
    return ""

def check_positions(layout, key, label, required, optional, path):
    items = layout.get(key)
    if items is None:
        return
    if not isinstance(items, list):
        raise FileProblem(f"{path}: '{key}' must be a list, got {type(items).__name__}")
    for i, item in enumerate(items):
        name = f"{label} {i + 1}{describe(item)}"
        if not isinstance(item, dict):
            raise FileProblem(f"{path}: {name} must be a JSON object")
        for field in required:
            if not is_number(item.get(field)):
                raise FileProblem(f"{path}: {name} needs a number '{field}', got {item.get(field)!r}")
        for field in optional:
            if field in item and not is_number(item[field]):
                raise FileProblem(f"{path}: {name} has '{field}' {item[field]!r}, it must be a number")

def check_input_shape(inp, path="input"):
    if not isinstance(inp, dict):
        raise FileProblem(f"{path}: the input must be a JSON object")

    plot = inp.get("plot")
    if not (isinstance(plot, list) and len(plot) == 2 and all(is_whole_number(v) and v > 0 for v in plot)):
        raise FileProblem(f"{path}: 'plot' must be [width, length] in whole feet, got {plot!r}")

    setbacks = inp.get("setbacks")
    if setbacks is None:
        setbacks = {}
    if not isinstance(setbacks, dict) or not all(is_whole_number(v) and v >= 0 for v in setbacks.values()):
        raise FileProblem(f"{path}: 'setbacks' must map sides to whole feet of 0 or more")

    rooms = inp.get("rooms", [])
    if not isinstance(rooms, list):
        raise FileProblem(f"{path}: 'rooms' must be a list")
    for i, room in enumerate(rooms):
        if not (isinstance(room, dict) and isinstance(room.get("name"), str) and isinstance(room.get("type"), str)):
            raise FileProblem(f"{path}: room {i + 1} needs a 'name' and a 'type'")

    pins = inp.get("pins", [])
    if not isinstance(pins, list) or not all(isinstance(p, dict) and "room" in p for p in pins):
        raise FileProblem(f"{path}: 'pins' must be a list of objects with a 'room'")

def setback_offsets(inp, path="input"):
    setbacks = inp.get("setbacks")
    if setbacks is None:
        return 0, 0
    if not isinstance(setbacks, dict):
        raise FileProblem(f"{path}: 'setbacks' must be an object")
    for side in SETBACK_SIDES:
        if side in setbacks and not (is_whole_number(setbacks[side]) and setbacks[side] >= 0):
            raise FileProblem(f"{path}: setback '{side}' must be a whole number of 0 or more, got {setbacks[side]!r}")
    return setbacks.get("left", 0), setbacks.get("front", 0)

def shift_layout(layout, dx, dy):
    shifted = copy.deepcopy(layout)
    items = [item for key in POSITIONED_LISTS for item in (shifted.get(key) or []) if isinstance(item, dict)]
    if isinstance(shifted.get("hallway"), dict):
        items.append(shifted["hallway"])
    for item in items:
        for field, delta in (("x", dx), ("y", dy)):
            value = item.get(field)
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                item[field] = value + delta
    return shifted

def plot_to_buildable(layout, inp):
    left, front = setback_offsets(inp)
    return shift_layout(layout, -left, -front)

def buildable_to_plot(layout, inp):
    left, front = setback_offsets(inp)
    return shift_layout(layout, left, front)

def marker_in_file(data, layout_index=0):
    if not isinstance(data, dict):
        return None
    layouts = data.get("layouts")
    if isinstance(layouts, list) and 0 <= layout_index < len(layouts) and isinstance(layouts[layout_index], dict):
        if COORDINATE_MARKER in layouts[layout_index]:
            return layouts[layout_index][COORDINATE_MARKER]
    return data.get(COORDINATE_MARKER)

def choose_coordinate_system(option, marker, path="layout"):
    if option is not None:
        system, source = option, "--coords option"
    elif marker is not None:
        system, source = marker, f"'{COORDINATE_MARKER}' in the file"
    else:
        return BUILDABLE, "default"
    if system not in COORDINATE_SYSTEMS:
        raise FileProblem(f"{path}: coordinate system must be one of {', '.join(COORDINATE_SYSTEMS)}, "
                          f"got {system!r} (from the {source})")
    return system, source

def load_case(input_path, layout_path, layout_index=0, coords=None):
    inp = load_input(input_path)
    data = read_json(layout_path)
    system, source = choose_coordinate_system(coords, marker_in_file(data, layout_index), layout_path)
    layout = to_layout(data, layout_path, layout_index)
    if system == PLOT:
        layout = plot_to_buildable(layout, inp)
    return inp, layout, system, source

def check_files(input_path, layout_path, layout_index=0, coords=None, **validate_options):
    inp, layout, _, _ = load_case(input_path, layout_path, layout_index, coords)
    return run_checker(inp, layout, **validate_options)

def run_checker(inp, layout, **validate_options):
    try:
        return validate_all(inp, layout, **validate_options)
    except (KeyError, TypeError, ValueError, AttributeError) as e:
        raise FileProblem(f"the checker could not read the files ({type(e).__name__}: {e})") from None

def format_problem(problem):
    return f"  [{problem['code']}] {problem['message']}"

def format_report(problems, input_path, layout_path, coordinates=None):
    errors, warnings = errors_only(problems), warnings_only(problems)
    lines = [f"Input:  {input_path}", f"Layout: {layout_path}"]
    if coordinates:
        lines.append(f"Coordinates: {coordinates[0]} (from the {coordinates[1]})")
    lines.append("")
    for title, group in (("ERRORS", errors), ("WARNINGS", warnings)):
        if group:
            lines.append(f"{title} ({len(group)})")
            lines += [format_problem(p) for p in group]
            lines.append("")
    verdict = "NOT VALID" if errors else "VALID"
    lines.append(f"Result: {verdict} ({count(errors, 'error')}, {count(warnings, 'warning')})")
    return "\n".join(lines)

def count(items, word):
    return f"{len(items)} {word}{'' if len(items) == 1 else 's'}"

def json_report(problems, input_path, layout_path, coordinates=None):
    report = {
        "input": str(input_path),
        "layout": str(layout_path),
        "valid": not errors_only(problems),
        "errors": errors_only(problems),
        "warnings": warnings_only(problems),
    }
    if coordinates:
        report["coordinate_system"], report["coordinate_source"] = coordinates
    return json.dumps(report, indent=2)

def build_parser():
    parser = argparse.ArgumentParser(description="Check one floor plan layout against its input.")
    parser.add_argument("input", help="input JSON file (plain input or a test case file)")
    parser.add_argument("layout", help="layout JSON file (checker format, P1 solver result or P3 output)")
    parser.add_argument("--layout-index", type=int, default=0,
                        help="which layout to check when the file has a 'layouts' list (default 0)")
    parser.add_argument("--coords", choices=COORDINATE_SYSTEMS, default=None,
                        help="coordinate system of the layout file; overrides its 'coordinate_system' field "
                             "(default: that field, else buildable)")
    parser.add_argument("--json", action="store_true", help="print the result as JSON")
    return parser

def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        inp, layout, system, source = load_case(args.input, args.layout, args.layout_index, args.coords)
        problems = run_checker(inp, layout)
    except FileProblem as e:
        if args.json:
            print(json.dumps({"input": args.input, "layout": args.layout, "valid": False,
                              "file_problem": str(e)}, indent=2))
        else:
            print(f"FILE PROBLEM: {e}", file=sys.stderr)
        return EXIT_FILE_PROBLEM

    if args.json:
        print(json_report(problems, args.input, args.layout, (system, source)))
    else:
        print(format_report(problems, args.input, args.layout, (system, source)))
    return EXIT_INVALID if errors_only(problems) else EXIT_VALID

if __name__ == "__main__":
    sys.exit(main())
