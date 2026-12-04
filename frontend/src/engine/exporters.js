import { getBuildableArea } from "./contracts.js";

function dxfRect(layer, x, y, w, h, color = 7) {
  const pts = [
    [x, y],
    [x + w, y],
    [x + w, y + h],
    [x, y + h],
  ];
  const lines = [];
  for (let i = 0; i < 4; i++) {
    const [x1, y1] = pts[i];
    const [x2, y2] = pts[(i + 1) % 4];
    lines.push(
      "0", "LINE",
      "8", layer,
      "62", String(color),
      "10", x1.toFixed(2),
      "20", y1.toFixed(2),
      "30", "0.0",
      "11", x2.toFixed(2),
      "21", y2.toFixed(2),
      "31", "0.0",
    );
  }
  return lines;
}

function dxfText(layer, x, y, text, height = 0.6, color = 7) {
  return [
    "0", "TEXT",
    "8", layer,
    "62", String(color),
    "10", x.toFixed(2),
    "20", y.toFixed(2),
    "30", "0.0",
    "40", height.toFixed(2),
    "1", text,
    "72", "1",
    "11", x.toFixed(2),
    "21", y.toFixed(2),
    "31", "0.0",
  ];
}

export function generateDxf(layout, input) {
  const [plotW, plotL] = input?.plot || [30, 40];
  const buildable = getBuildableArea(input?.plot || [30, 40], input?.setbacks || {});
  const isPlotCoords = Boolean(layout?.backendLayout);
  const ox = isPlotCoords ? 0 : buildable.originX;
  const oy = isPlotCoords ? 0 : buildable.originY;

  const out = [
    "0", "SECTION",
    "2", "HEADER",
    "0", "ENDSEC",
    "0", "SECTION",
    "2", "TABLES",
    "0", "TABLE",
    "2", "LAYER",
  ];

  const layers = [
    ["SETBACKS", 8],
    ["WALLS", 7],
    ["HALLWAYS", 9],
    ["DOORS", 30],
    ["WINDOWS", 4],
    ["LABELS", 7],
  ];
  layers.forEach(([name, col]) => {
    out.push("0", "LAYER", "2", name, "70", "0", "62", String(col), "6", "CONTINUOUS");
  });

  out.push("0", "ENDTAB", "0", "ENDSEC", "0", "SECTION", "2", "ENTITIES");
  out.push(...dxfRect("SETBACKS", 0, 0, plotW, plotL, 8));
  out.push(
    ...dxfRect(
      "SETBACKS",
      buildable.originX,
      buildable.originY,
      buildable.width,
      buildable.length,
      8,
    ),
  );

  const hallways =
    layout?.hallway_segments ||
    (layout?.hallway ? [{ id: "hallway_1", ...layout.hallway }] : []);
  hallways.forEach((seg) => {
    const sx = ox + seg.x;
    const sy = oy + seg.y;
    out.push(...dxfRect("HALLWAYS", sx, sy, seg.w, seg.h, 9));
    out.push(
      ...dxfText(
        "LABELS",
        sx + seg.w / 2,
        sy + seg.h / 2,
        (seg.id || "HALLWAY").toUpperCase(),
        0.5,
        9,
      ),
    );
  });

  (layout?.rooms || []).forEach((r) => {
    const rx = ox + r.x;
    const ry = oy + r.y;
    out.push(...dxfRect("WALLS", rx, ry, r.w, r.h, 7));
    out.push(...dxfText("LABELS", rx + r.w / 2, ry + r.h / 2 + 0.4, r.name.toUpperCase(), 0.65, 7));
    out.push(...dxfText("LABELS", rx + r.w / 2, ry + r.h / 2 - 0.5, `${r.w}' x ${r.h}'`, 0.5, 7));
  });

  (layout?.doors || []).forEach((d) => {
    const dx = ox + d.x;
    const dy = oy + d.y;
    const dw = d.width || 3.0;
    if (d.orientation === "horizontal") {
      out.push("0", "LINE", "8", "DOORS", "62", "30", "10", dx.toFixed(2), "20", dy.toFixed(2), "30", "0.0", "11", dx.toFixed(2), "21", (dy + dw).toFixed(2), "31", "0.0");
    } else {
      out.push("0", "LINE", "8", "DOORS", "62", "30", "10", dx.toFixed(2), "20", dy.toFixed(2), "30", "0.0", "11", (dx + dw).toFixed(2), "21", dy.toFixed(2), "31", "0.0");
    }
    out.push("0", "ARC", "8", "DOORS", "62", "30", "10", dx.toFixed(2), "20", dy.toFixed(2), "30", "0.0", "40", dw.toFixed(2), "50", "0.0", "51", "90.0");
  });

  (layout?.windows || []).forEach((w) => {
    const wx = ox + w.x;
    const wy = oy + w.y;
    const ww = w.width || 3.5;
    if (w.orientation === "horizontal") {
      out.push("0", "LINE", "8", "WINDOWS", "62", "4", "10", wx.toFixed(2), "20", (wy - 0.15).toFixed(2), "30", "0.0", "11", (wx + ww).toFixed(2), "21", (wy - 0.15).toFixed(2), "31", "0.0");
      out.push("0", "LINE", "8", "WINDOWS", "62", "4", "10", wx.toFixed(2), "20", (wy + 0.15).toFixed(2), "30", "0.0", "11", (wx + ww).toFixed(2), "21", (wy + 0.15).toFixed(2), "31", "0.0");
    } else {
      out.push("0", "LINE", "8", "WINDOWS", "62", "4", "10", (wx - 0.15).toFixed(2), "20", wy.toFixed(2), "30", "0.0", "11", (wx - 0.15).toFixed(2), "21", (wy + ww).toFixed(2), "31", "0.0");
      out.push("0", "LINE", "8", "WINDOWS", "62", "4", "10", (wx + 0.15).toFixed(2), "20", wy.toFixed(2), "30", "0.0", "11", (wx + 0.15).toFixed(2), "21", (wy + ww).toFixed(2), "31", "0.0");
    }
  });

  out.push("0", "ENDSEC", "0", "EOF");
  return out.join("\n");
}

export function openPrintablePdfSheet(layout, input, pageSize = "A4") {
  const svgEl = document.querySelector(".cad-svg-sheet");
  if (!svgEl) return;
  const serializer = new XMLSerializer();
  const svgMarkup = serializer.serializeToString(svgEl);
  const [plotW, plotL] = input?.plot || [30, 40];
  const totalNetSqft = (layout?.rooms || []).reduce((acc, r) => acc + r.w * r.h, 0);
  const dateStr = new Date().toISOString().slice(0, 10);
  const sheetUpper = String(pageSize).toUpperCase() === "A3" ? "A3" : "A4";
  const printWin = window.open("", "_blank", "width=1100,height=800");
  if (!printWin) return;

  printWin.document.write(`<!doctype html>
<html>
<head>
<meta charset="utf-8" />
<title>PlanCraft 2D - ${sheetUpper} Blueprint</title>
<style>
  @page { size: ${sheetUpper} landscape; margin: 12mm; }
  * { box-sizing: border-box; }
  body { margin: 0; font-family: Arial, sans-serif; color: #0f172a; background: #ffffff; }
  .sheet { border: 2px solid #0f172a; padding: 10px; display: flex; flex-direction: column; height: 96vh; justify-content: space-between; }
  .drawing-box { flex: 1; display: flex; align-items: center; justify-content: center; overflow: hidden; background: #0a0e17; }
  .drawing-box svg { max-width: 100%; max-height: 100%; width: auto; height: auto; }
  .title-block { display: grid; grid-template-columns: 2fr 1.5fr 1fr; border-top: 2px solid #0f172a; padding-top: 8px; margin-top: 8px; font-size: 11px; }
  .tb-col { padding: 0 10px; border-right: 1px solid #cbd5e1; }
  .tb-col:last-child { border-right: none; }
  .tb-title { font-size: 14px; font-weight: bold; margin-bottom: 4px; }
  .tb-sub { color: #475569; line-height: 1.4; }
</style>
</head>
<body>
  <div class="sheet">
    <div class="drawing-box">${svgMarkup}</div>
    <div class="title-block">
      <div class="tb-col">
        <div class="tb-title">PlanCraft 2D Architectural Floor Plan</div>
        <div class="tb-sub">Archetype: ${layout?.archetype || "2D Layout"} | Entrance: ${input?.entrance || "S"}</div>
        <div class="tb-sub">Plot Dimensions: ${plotW}' x ${plotL}' (${plotW * plotL} sq ft)</div>
      </div>
      <div class="tb-col">
        <div class="tb-title">Schedule Summary</div>
        <div class="tb-sub">Net Room Area: ${totalNetSqft} sq ft</div>
        <div class="tb-sub">Rooms: ${(layout?.rooms || []).length} | Doors: ${(layout?.doors || []).length} | Windows: ${(layout?.windows || []).length}</div>
      </div>
      <div class="tb-col">
        <div class="tb-title">Sheet: ${sheetUpper} Landscape</div>
        <div class="tb-sub">Date: ${dateStr}</div>
        <div class="tb-sub">Units: Feet (1 ft grid)</div>
      </div>
    </div>
  </div>
  <script>window.onload = function() { window.print(); };</script>
</body>
</html>`);
  printWin.document.close();
}