
import logging

from fastapi import FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from pydantic import BaseModel

try:
    from floorplan.schema import FloorPlanInput, FloorPlanOutput, ErrorResponse, EditLayoutRequest, Layout
    from floorplan.runner import execute_pipeline, execute_engine_request, execute_engine_edit
    from floorplan.coordinates import to_buildable_coordinates
except ModuleNotFoundError:
    from schema import FloorPlanInput, FloorPlanOutput, ErrorResponse, EditLayoutRequest, Layout
    from runner import execute_pipeline, execute_engine_request, execute_engine_edit
    from coordinates import to_buildable_coordinates

log = logging.getLogger("floorplan.api")

IMPORT_ERRORS: dict = {}

def _note(component: str, exc: Exception) -> None:
    IMPORT_ERRORS.setdefault(component, []).append(f"{type(exc).__name__}: {exc}")

try:
    from floorplan.engine import solve_request, edit_layout
except ImportError as e:
    _note("engine", e)
    try:
        from engine import solve_request, edit_layout
    except ImportError as e2:
        _note("engine", e2)
        solve_request, edit_layout = None, None

try:
    from geometry import solve_layout
except ImportError as e:
    _note("solver", e)
    try:
        from floorplan.geometry import solve_layout
    except ImportError as e2:
        _note("solver", e2)
        solve_layout = None

try:
    from validate_all import validate_all, errors_only
except ImportError as e:
    _note("checker", e)
    validate_all, errors_only = None, None

if validate_all is None:
    try:
        try:
            from floorplan.validator import validate as _p4_validate
            from floorplan.config import get_checker_size_table
        except ModuleNotFoundError:
            from validator import validate as _p4_validate
            from config import get_checker_size_table

        def validate_all(inp, layout):
            return _p4_validate(inp, layout, size_table=get_checker_size_table(inp["rooms"]))

        errors_only = None
    except ImportError as e3:
        _note("checker", e3)

for _name, _loaded in (("engine", solve_request), ("solver", solve_layout), ("checker", validate_all)):
    if _loaded is not None:
        IMPORT_ERRORS.pop(_name, None)

app = FastAPI(
    title="2D Floor Plan Engine (P3)",
    description="Glue REST API bridging Streamlit UI to layout engine and validation",
    version="1.2.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/health", tags=["System"])
def health():
    return {
        "status": "healthy",
        "service": "floorplan-p3",
        "engine_loaded": solve_request is not None,
        "solver_loaded": solve_layout is not None or solve_request is not None,
        "checker_loaded": validate_all is not None or solve_request is not None,
        "import_errors": IMPORT_ERRORS,
    }

def dispatch_generation(payload: FloorPlanInput):
    if solve_request is not None:
        return execute_engine_request(payload, solve_request)

    return execute_pipeline(
        payload,
        solver_func=solve_layout,
        checker_func=validate_all,
        errors_only_func=errors_only,
    )

def _respond(result):
    if isinstance(result, ErrorResponse):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=result.model_dump(mode="json"),
        )
    return result

@app.post(
    "/generate",
    response_model=FloorPlanOutput,
    responses={400: {"model": ErrorResponse}},
    tags=["Layout Generation"],
)
def generate(payload: FloorPlanInput):
    return _respond(dispatch_generation(payload))

@app.post(
    "/edit",
    response_model=FloorPlanOutput,
    responses={400: {"model": ErrorResponse}},
    tags=["Layout Generation"],
)
def edit(payload: FloorPlanInput):
    return _respond(dispatch_generation(payload))

@app.post(
    "/edit-layout",
    response_model=FloorPlanOutput,
    responses={400: {"model": ErrorResponse}},
    tags=["Layout Generation"],
)
def edit_layout_endpoint(payload: EditLayoutRequest):
    if edit_layout is None:
        return _respond(ErrorResponse(
            error_code="NO_ENGINE_AVAILABLE",
            message="Editing needs P2's engine.py, which is not loaded (see /health).",
        ))
    return _respond(execute_engine_edit(payload, edit_layout))

try:
    from floorplan.render import render_layout_to_svg
except ImportError as e:
    _note("render", e)
    render_layout_to_svg = None

DOOR_WIDTH_FT = 3

class RenderRequest(BaseModel):
    input: FloorPlanInput
    layout: Layout

def _drawing_doors(layout: dict) -> list:
    boxes = {r["name"]: r for r in layout["rooms"]}
    boxes.update({h["id"]: h for h in layout.get("hallway_segments", [])})
    doors = []
    for door in layout.get("doors", []):
        a, b = door["between"]
        box = boxes.get(b if a in ("outside", "exterior") else a) or boxes.get(b)
        vertical = bool(box) and door["x"] in (box["x"], box["x"] + box["w"])
        half = DOOR_WIDTH_FT / 2
        doors.append({
            **door,
            "orientation": "vertical" if vertical else "horizontal",
            "x": door["x"] if vertical else door["x"] - half,
            "y": door["y"] - half if vertical else door["y"],
            "width": DOOR_WIDTH_FT,
        })
    return doors

@app.post("/render", tags=["Drawing"], response_class=Response,
          responses={200: {"content": {"image/svg+xml": {}}}})

def render_endpoint(payload: RenderRequest):
    if render_layout_to_svg is None:
        return _respond(ErrorResponse(
            error_code="NO_RENDERER_AVAILABLE",
            message="floorplan/render.py is not loaded (see /health)."
        ))

    inp = payload.input.model_dump()
    layout = payload.layout.model_dump()

    layout = to_buildable_coordinates(
        layout,
        inp["setbacks"],
    )

    layout["doors"] = _drawing_doors(layout)

    svg = render_layout_to_svg(
        layout,
        plot=tuple(inp["plot"]),
        setbacks=inp["setbacks"],
        entrance=inp["entrance"],
    )

    return Response(content=svg, media_type="image/svg+xml")

try:
    from floorplan.export import export_layout_to_pdf, export_layout_to_dxf
except ImportError:
    from export import export_layout_to_pdf, export_layout_to_dxf

class ExportRequest(BaseModel):
    input: FloorPlanInput
    layout: Layout
    page_size: str = "A4"
    title: str = "PlanCraft 2D Floor Plan"

@app.post("/export/pdf", tags=["Drawing"], response_class=Response,
          responses={200: {"content": {"application/pdf": {}}}})
def export_pdf_endpoint(payload: ExportRequest):
    inp = payload.input.model_dump()
    layout = to_buildable_coordinates(payload.layout.model_dump(), inp["setbacks"])
    layout["doors"] = _drawing_doors(layout)
    pdf_bytes = export_layout_to_pdf(
        layout,
        plot=tuple(inp["plot"]),
        setbacks=inp["setbacks"],
        entrance=inp["entrance"],
        page_size=payload.page_size,
        title=payload.title,
    )
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="plancraft-{payload.page_size.lower()}.pdf"'},
    )

@app.post("/export/dxf", tags=["Drawing"], response_class=Response,
          responses={200: {"content": {"application/dxf": {}}}})
def export_dxf_endpoint(payload: ExportRequest):
    inp = payload.input.model_dump()
    layout = to_buildable_coordinates(payload.layout.model_dump(), inp["setbacks"])
    layout["doors"] = _drawing_doors(layout)
    dxf_str = export_layout_to_dxf(
        layout,
        plot=tuple(inp["plot"]),
        setbacks=inp["setbacks"],
        entrance=inp["entrance"],
    )
    return Response(
        content=dxf_str,
        media_type="application/dxf",
        headers={"Content-Disposition": 'attachment; filename="plancraft-floorplan.dxf"'},
    )
