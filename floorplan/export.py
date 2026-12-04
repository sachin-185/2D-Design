import io
from datetime import datetime
from reportlab.lib import colors
from reportlab.lib.pagesizes import A3, A4, landscape
from reportlab.pdfgen import canvas

def export_layout_to_pdf(
    layout: dict,
    plot: tuple = (30, 40),
    setbacks: dict = None,
    entrance: str = "S",
    page_size: str = "A4",
    title: str = "PlanCraft 2D Floor Plan",
) -> bytes:
    buf = io.BytesIO()
    base_size = A3 if str(page_size).upper() == "A3" else A4
    page_dims = landscape(base_size)
    page_w, page_h = page_dims

    c = canvas.Canvas(buf, pagesize=page_dims)
    c.setTitle(title)

    plot_w, plot_l = plot
    setbacks = setbacks or {"front": 5, "back": 3, "left": 3, "right": 3}
    left_sb = setbacks.get("left", 3)
    right_sb = setbacks.get("right", 3)
    front_sb = setbacks.get("front", 5)
    back_sb = setbacks.get("back", 3)

    b_w = max(1, plot_w - left_sb - right_sb)
    b_l = max(1, plot_l - front_sb - back_sb)

    margin = 36
    title_block_h = 56
    draw_area_w = page_w - 2 * margin
    draw_area_h = page_h - 2 * margin - title_block_h - 14

    scale = min((draw_area_w * 0.88) / plot_w, (draw_area_h * 0.88) / plot_l)
    origin_x = margin + (draw_area_w - plot_w * scale) / 2
    origin_y = margin + title_block_h + 14 + (draw_area_h - plot_l * scale) / 2

    bx = origin_x + left_sb * scale
    by = origin_y + front_sb * scale

    def px(x):
        return bx + x * scale

    def py(y):
        return by + y * scale

    c.setStrokeColor(colors.HexColor("#0f172a"))
    c.setLineWidth(1.5)
    c.rect(margin, margin, page_w - 2 * margin, page_h - 2 * margin)

    c.saveState()
    c.setStrokeColor(colors.HexColor("#64748b"))
    c.setLineWidth(1.0)
    c.setDash(4, 3)
    c.rect(origin_x, origin_y, plot_w * scale, plot_l * scale)
    c.restoreState()

    c.setFont("Helvetica", 7.5)
    c.setFillColor(colors.HexColor("#475569"))
    c.drawString(origin_x + 4, origin_y + plot_l * scale + 5, f"PLOT BOUNDARY: {plot_w}' x {plot_l}' ({plot_w * plot_l} sq ft)")

    c.setStrokeColor(colors.HexColor("#0284c7"))
    c.setLineWidth(1.0)
    c.rect(bx, by, b_w * scale, b_l * scale)

    hallway_segments = layout.get("hallway_segments") or (
        [{"id": "hallway_1", **layout["hallway"]}] if layout.get("hallway") else []
    )
    for seg in hallway_segments:
        hx, hy = px(seg["x"]), py(seg["y"])
        hw, hh = seg["w"] * scale, seg["h"] * scale
        c.setFillColor(colors.HexColor("#f1f5f9"))
        c.setStrokeColor(colors.HexColor("#64748b"))
        c.setLineWidth(1.0)
        c.rect(hx, hy, hw, hh, fill=1, stroke=1)
        c.setFillColor(colors.HexColor("#475569"))
        c.setFont("Helvetica-Bold", 7.5)
        c.drawCentredString(hx + hw / 2, hy + hh / 2 - 3, seg.get("id", "HALLWAY").upper())

    room_fills = {
        "living": "#eff6ff",
        "kitchen": "#ecfdf5",
        "bedroom": "#f5f3ff",
        "bathroom": "#ecfeff",
        "dining": "#fffbeb",
        "study": "#fdf2f8",
    }

    rooms = layout.get("rooms", [])
    total_area = 0
    for r in rooms:
        rx, ry = px(r["x"]), py(r["y"])
        rw, rh = r["w"] * scale, r["h"] * scale
        area = r["w"] * r["h"]
        total_area += area
        rtype = r.get("type", "bedroom").lower()
        fill_hex = room_fills.get(rtype, "#f8fafc")

        c.setFillColor(colors.HexColor(fill_hex))
        c.setStrokeColor(colors.HexColor("#0f172a"))
        c.setLineWidth(1.6)
        c.rect(rx, ry, rw, rh, fill=1, stroke=1)

        cx, cy = rx + rw / 2, ry + rh / 2
        c.setFillColor(colors.HexColor("#0f172a"))
        c.setFont("Helvetica-Bold", 8.5)
        c.drawCentredString(cx, cy + 5, r["name"].upper())
        c.setFont("Helvetica", 7.5)
        c.setFillColor(colors.HexColor("#334155"))
        c.drawCentredString(cx, cy - 5, f"{r['w']}' x {r['h']}'")
        c.setFont("Helvetica", 6.5)
        c.setFillColor(colors.HexColor("#64748b"))
        c.drawCentredString(cx, cy - 14, f"{area} sq ft")

    for d in layout.get("doors", []):
        dw = d.get("width", 3.0) * scale
        is_horiz = d.get("orientation", "horizontal") == "horizontal"
        dx, dy = px(d["x"]), py(d["y"])

        c.setStrokeColor(colors.HexColor("#d97706"))
        c.setLineWidth(1.5)
        if is_horiz:
            c.setFillColor(colors.white)
            c.rect(dx, dy - 1.5, dw, 3, fill=1, stroke=0)
            c.line(dx, dy, dx, dy + dw)
            c.saveState()
            c.setDash(2, 2)
            c.arc(dx - dw, dy - dw, dx + dw, dy + dw, startAng=0, extent=90)
            c.restoreState()
        else:
            c.setFillColor(colors.white)
            c.rect(dx - 1.5, dy, 3, dw, fill=1, stroke=0)
            c.line(dx, dy, dx + dw, dy)
            c.saveState()
            c.setDash(2, 2)
            c.arc(dx - dw, dy - dw, dx + dw, dy + dw, startAng=0, extent=90)
            c.restoreState()

    for w in layout.get("windows", []):
        ww = w.get("width", 3.5) * scale
        is_horiz = w.get("orientation", "horizontal") == "horizontal"
        wx, wy = px(w["x"]), py(w["y"])

        c.setFillColor(colors.HexColor("#e0f2fe"))
        c.setStrokeColor(colors.HexColor("#0284c7"))
        c.setLineWidth(1.2)
        if is_horiz:
            c.rect(wx, wy - 2, ww, 4, fill=1, stroke=1)
            c.line(wx, wy, wx + ww, wy)
        else:
            c.rect(wx - 2, wy, 4, ww, fill=1, stroke=1)
            c.line(wx, wy, wx, wy + ww)

    nx, ny = page_w - margin - 26, page_h - margin - 26
    c.setStrokeColor(colors.HexColor("#0f172a"))
    c.setFillColor(colors.HexColor("#f8fafc"))
    c.setLineWidth(1.0)
    c.circle(nx, ny, 14, fill=1, stroke=1)
    c.setFillColor(colors.HexColor("#ef4444"))
    c.drawCentredString(nx, ny + 4, "N")
    c.setFillColor(colors.HexColor("#0f172a"))
    c.drawCentredString(nx, ny - 8, "^")

    tb_y = margin
    c.setFillColor(colors.HexColor("#f8fafc"))
    c.setStrokeColor(colors.HexColor("#0f172a"))
    c.setLineWidth(1.2)
    c.rect(margin, tb_y, page_w - 2 * margin, title_block_h, fill=1, stroke=1)

    col1 = margin + 12
    col2 = margin + (page_w - 2 * margin) * 0.45
    col3 = margin + (page_w - 2 * margin) * 0.75

    c.line(col2 - 10, tb_y, col2 - 10, tb_y + title_block_h)
    c.line(col3 - 10, tb_y, col3 - 10, tb_y + title_block_h)

    c.setFillColor(colors.HexColor("#0f172a"))
    c.setFont("Helvetica-Bold", 11)
    c.drawString(col1, tb_y + 34, title)
    c.setFont("Helvetica", 8)
    c.setFillColor(colors.HexColor("#475569"))
    c.drawString(col1, tb_y + 18, f"Archetype: {layout.get('archetype', '2D Floor Plan')} | Entrance: {entrance}")
    c.drawString(col1, tb_y + 8, f"Plot: {plot_w}' x {plot_l}' | Buildable: {b_w}' x {b_l}'")

    c.setFillColor(colors.HexColor("#0f172a"))
    c.setFont("Helvetica-Bold", 8.5)
    c.drawString(col2, tb_y + 34, f"NET ROOM AREA: {total_area} sq ft")
    c.setFont("Helvetica", 8)
    c.setFillColor(colors.HexColor("#475569"))
    c.drawString(col2, tb_y + 20, f"Rooms: {len(rooms)} | Doors: {len(layout.get('doors', []))} | Windows: {len(layout.get('windows', []))}")
    c.drawString(col2, tb_y + 8, "Units: Imperial (Feet)")

    c.setFillColor(colors.HexColor("#0f172a"))
    c.setFont("Helvetica-Bold", 8.5)
    c.drawString(col3, tb_y + 34, f"SHEET: {str(page_size).upper()} LANDSCAPE")
    c.setFont("Helvetica", 8)
    c.setFillColor(colors.HexColor("#475569"))
    c.drawString(col3, tb_y + 20, f"Date: {datetime.now().strftime('%Y-%m-%d')}")
    c.drawString(col3, tb_y + 8, "Generated by PlanCraft 2D CAD")

    c.showPage()
    c.save()
    return buf.getvalue()

def _dxf_rect(layer: str, x: float, y: float, w: float, h: float, color: int = 7) -> list:
    pts = [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]
    lines = []
    for i in range(4):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % 4]
        lines.extend([
            "0", "LINE",
            "8", layer,
            "62", str(color),
            "10", f"{x1:.2f}",
            "20", f"{y1:.2f}",
            "30", "0.0",
            "11", f"{x2:.2f}",
            "21", f"{y2:.2f}",
            "31", "0.0",
        ])
    return lines

def _dxf_text(layer: str, x: float, y: float, text: str, height: float = 0.6, color: int = 7) -> list:
    return [
        "0", "TEXT",
        "8", layer,
        "62", str(color),
        "10", f"{x:.2f}",
        "20", f"{y:.2f}",
        "30", "0.0",
        "40", f"{height:.2f}",
        "1", text,
        "72", "1",
        "11", f"{x:.2f}",
        "21", f"{y:.2f}",
        "31", "0.0",
    ]

def export_layout_to_dxf(
    layout: dict,
    plot: tuple = (30, 40),
    setbacks: dict = None,
    entrance: str = "S",
) -> str:
    plot_w, plot_l = plot
    setbacks = setbacks or {"front": 5, "back": 3, "left": 3, "right": 3}
    ox = setbacks.get("left", 3)
    oy = setbacks.get("front", 5)
    bw = max(1, plot_w - ox - setbacks.get("right", 3))
    bl = max(1, plot_l - oy - setbacks.get("back", 3))

    try:
        import ezdxf
        doc = ezdxf.new("R2010")
        msp = doc.modelspace()
        for lname, col in [
            ("SETBACKS", 8),
            ("WALLS", 7),
            ("HALLWAYS", 9),
            ("DOORS", 30),
            ("WINDOWS", 4),
            ("LABELS", 7),
        ]:
            if lname not in doc.layers:
                doc.layers.add(lname, color=col)

        msp.add_lwpolyline([(0, 0), (plot_w, 0), (plot_w, plot_l), (0, plot_l)], close=True, dxfattribs={"layer": "SETBACKS"})
        msp.add_lwpolyline([(ox, oy), (ox + bw, oy), (ox + bw, oy + bl), (ox, oy + bl)], close=True, dxfattribs={"layer": "SETBACKS"})

        hallways = layout.get("hallway_segments") or ([{"id": "hallway_1", **layout["hallway"]}] if layout.get("hallway") else [])
        for seg in hallways:
            sx, sy = ox + seg["x"], oy + seg["y"]
            msp.add_lwpolyline([(sx, sy), (sx + seg["w"], sy), (sx + seg["w"], sy + seg["h"]), (sx, sy + seg["h"])], close=True, dxfattribs={"layer": "HALLWAYS"})
            msp.add_text(seg.get("id", "HALLWAY").upper(), height=0.6, dxfattribs={"layer": "LABELS", "insert": (sx + seg["w"] / 2, sy + seg["h"] / 2)})

        for r in layout.get("rooms", []):
            rx, ry = ox + r["x"], oy + r["y"]
            msp.add_lwpolyline([(rx, ry), (rx + r["w"], ry), (rx + r["w"], ry + r["h"]), (rx, ry + r["h"])], close=True, dxfattribs={"layer": "WALLS"})
            msp.add_text(f"{r['name'].upper()} ({r['w']}'x{r['h']}')", height=0.7, dxfattribs={"layer": "LABELS", "insert": (rx + r["w"] / 2, ry + r["h"] / 2)})

        for d in layout.get("doors", []):
            dx, dy = ox + d["x"], oy + d["y"]
            dw = d.get("width", 3.0)
            if d.get("orientation", "horizontal") == "horizontal":
                msp.add_line((dx, dy), (dx, dy + dw), dxfattribs={"layer": "DOORS"})
                msp.add_arc((dx, dy), radius=dw, start_angle=0, end_angle=90, dxfattribs={"layer": "DOORS"})
            else:
                msp.add_line((dx, dy), (dx + dw, dy), dxfattribs={"layer": "DOORS"})
                msp.add_arc((dx, dy), radius=dw, start_angle=0, end_angle=90, dxfattribs={"layer": "DOORS"})

        for w in layout.get("windows", []):
            wx, wy = ox + w["x"], oy + w["y"]
            ww = w.get("width", 3.5)
            if w.get("orientation", "horizontal") == "horizontal":
                msp.add_line((wx, wy - 0.15), (wx + ww, wy - 0.15), dxfattribs={"layer": "WINDOWS"})
                msp.add_line((wx, wy + 0.15), (wx + ww, wy + 0.15), dxfattribs={"layer": "WINDOWS"})
            else:
                msp.add_line((wx - 0.15, wy), (wx - 0.15, wy + ww), dxfattribs={"layer": "WINDOWS"})
                msp.add_line((wx + 0.15, wy), (wx + 0.15, wy + ww), dxfattribs={"layer": "WINDOWS"})

        stream = io.StringIO()
        doc.write(stream)
        return stream.getvalue()
    except ImportError:
        out = [
            "0", "SECTION",
            "2", "HEADER",
            "0", "ENDSEC",
            "0", "SECTION",
            "2", "TABLES",
            "0", "TABLE",
            "2", "LAYER",
        ]
        for lname, col in [("SETBACKS", 8), ("WALLS", 7), ("HALLWAYS", 9), ("DOORS", 30), ("WINDOWS", 4), ("LABELS", 7)]:
            out.extend(["0", "LAYER", "2", lname, "70", "0", "62", str(col), "6", "CONTINUOUS"])
        out.extend(["0", "ENDTAB", "0", "ENDSEC", "0", "SECTION", "2", "ENTITIES"])

        out.extend(_dxf_rect("SETBACKS", 0, 0, plot_w, plot_l, color=8))
        out.extend(_dxf_rect("SETBACKS", ox, oy, bw, bl, color=8))

        hallways = layout.get("hallway_segments") or ([{"id": "hallway_1", **layout["hallway"]}] if layout.get("hallway") else [])
        for seg in hallways:
            sx, sy = ox + seg["x"], oy + seg["y"]
            out.extend(_dxf_rect("HALLWAYS", sx, sy, seg["w"], seg["h"], color=9))
            out.extend(_dxf_text("LABELS", sx + seg["w"] / 2, sy + seg["h"] / 2, seg.get("id", "HALLWAY").upper(), height=0.5, color=9))

        for r in layout.get("rooms", []):
            rx, ry = ox + r["x"], oy + r["y"]
            out.extend(_dxf_rect("WALLS", rx, ry, r["w"], r["h"], color=7))
            out.extend(_dxf_text("LABELS", rx + r["w"] / 2, ry + r["h"] / 2 + 0.4, r["name"].upper(), height=0.65, color=7))
            out.extend(_dxf_text("LABELS", rx + r["w"] / 2, ry + r["h"] / 2 - 0.5, f"{r['w']}' x {r['h']}'", height=0.5, color=7))

        for d in layout.get("doors", []):
            dx, dy = ox + d["x"], oy + d["y"]
            dw = d.get("width", 3.0)
            if d.get("orientation", "horizontal") == "horizontal":
                out.extend(["0", "LINE", "8", "DOORS", "62", "30", "10", f"{dx:.2f}", "20", f"{dy:.2f}", "30", "0.0", "11", f"{dx:.2f}", "21", f"{dy + dw:.2f}", "31", "0.0"])
            else:
                out.extend(["0", "LINE", "8", "DOORS", "62", "30", "10", f"{dx:.2f}", "20", f"{dy:.2f}", "30", "0.0", "11", f"{dx + dw:.2f}", "21", f"{dy:.2f}", "31", "0.0"])
            out.extend(["0", "ARC", "8", "DOORS", "62", "30", "10", f"{dx:.2f}", "20", f"{dy:.2f}", "30", "0.0", "40", f"{dw:.2f}", "50", "0.0", "51", "90.0"])

        for w in layout.get("windows", []):
            wx, wy = ox + w["x"], oy + w["y"]
            ww = w.get("width", 3.5)
            if w.get("orientation", "horizontal") == "horizontal":
                out.extend(["0", "LINE", "8", "WINDOWS", "62", "4", "10", f"{wx:.2f}", "20", f"{wy - 0.15:.2f}", "30", "0.0", "11", f"{wx + ww:.2f}", "21", f"{wy - 0.15:.2f}", "31", "0.0"])
                out.extend(["0", "LINE", "8", "WINDOWS", "62", "4", "10", f"{wx:.2f}", "20", f"{wy + 0.15:.2f}", "30", "0.0", "11", f"{wx + ww:.2f}", "21", f"{wy + 0.15:.2f}", "31", "0.0"])
            else:
                out.extend(["0", "LINE", "8", "WINDOWS", "62", "4", "10", f"{wx - 0.15:.2f}", "20", f"{wy:.2f}", "30", "0.0", "11", f"{wx - 0.15:.2f}", "21", f"{wy + ww:.2f}", "31", "0.0"])
                out.extend(["0", "LINE", "8", "WINDOWS", "62", "4", "10", f"{wx + 0.15:.2f}", "20", f"{wy:.2f}", "30", "0.0", "11", f"{wx + 0.15:.2f}", "21", f"{wy + ww:.2f}", "31", "0.0"])

        out.extend(["0", "ENDSEC", "0", "EOF"])
        return "\n".join(out)
