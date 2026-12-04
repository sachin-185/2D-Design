export function findSharedWalls(nodeA, nodeB) {
  const aLeft = nodeA.x;
  const aRight = nodeA.x + nodeA.w;
  const aBottom = nodeA.y;
  const aTop = nodeA.y + nodeA.h;

  const bLeft = nodeB.x;
  const bRight = nodeB.x + nodeB.w;
  const bBottom = nodeB.y;
  const bTop = nodeB.y + nodeB.h;

  if (aRight === bLeft || aLeft === bRight) {
    const sharedX = aRight === bLeft ? aRight : aLeft;
    const overlapStart = Math.max(aBottom, bBottom);
    const overlapEnd = Math.min(aTop, bTop);
    const overlapLen = overlapEnd - overlapStart;

    if (overlapLen >= 3) {
      return {
        type: "vertical",
        x: sharedX,
        yStart: overlapStart,
        yEnd: overlapEnd,
        length: overlapLen,
        roomLeft:
          aRight === bLeft ? nodeA.id || nodeA.name : nodeB.id || nodeB.name,
        roomRight:
          aRight === bLeft ? nodeB.id || nodeB.name : nodeA.id || nodeA.name,
      };
    }
  }

  if (aTop === bBottom || aBottom === bTop) {
    const sharedY = aTop === bBottom ? aTop : aBottom;
    const overlapStart = Math.max(aLeft, bLeft);
    const overlapEnd = Math.min(aRight, bRight);
    const overlapLen = overlapEnd - overlapStart;

    if (overlapLen >= 3) {
      return {
        type: "horizontal",
        y: sharedY,
        xStart: overlapStart,
        xEnd: overlapEnd,
        length: overlapLen,
        roomBottom:
          aTop === bBottom ? nodeA.id || nodeA.name : nodeB.id || nodeB.name,
        roomTop:
          aTop === bBottom ? nodeB.id || nodeB.name : nodeA.id || nodeA.name,
      };
    }
  }

  return null;
}

function hasDoorSwingConflict(x, y, orientation, width, existingDoors) {
  const cx = orientation === "horizontal" ? x + width / 2 : x;
  const cy = orientation === "vertical" ? y + width / 2 : y;

  return existingDoors.some((d) => {
    const dWidth = d.width || 3.0;
    const dcx = d.orientation === "horizontal" ? d.x + dWidth / 2 : d.x;
    const dcy = d.orientation === "vertical" ? d.y + dWidth / 2 : d.y;
    const dist = Math.hypot(cx - dcx, cy - dcy);
    return dist < 2.5;
  });
}

function chooseDoorPosition(shared, doorWidth, existingDoors) {
  const isVert = shared.type === "vertical";
  const start = isVert ? shared.yStart : shared.xStart;
  const end = isVert ? shared.yEnd : shared.xEnd;
  const mid = start + (shared.length - doorWidth) / 2;

  const candidates =
    shared.length >= doorWidth + 2
      ? [start + 1, mid, end - doorWidth - 1]
      : [mid, start];

  for (const pos of candidates) {
    const x = isVert ? shared.x : Math.round(pos * 10) / 10;
    const y = isVert ? Math.round(pos * 10) / 10 : shared.y;
    if (!hasDoorSwingConflict(x, y, shared.type, doorWidth, existingDoors)) {
      return { x, y, clearanceOk: shared.length >= doorWidth + 1 };
    }
  }

  const fallbackPos = Math.round((shared.length >= doorWidth + 2 ? start + 1 : mid) * 10) / 10;
  return {
    x: isVert ? shared.x : fallbackPos,
    y: isVert ? fallbackPos : shared.y,
    clearanceOk: false,
  };
}

export function placeDoors(
  rooms,
  hallwaySegments = [],
  entranceSide = "S",
  buildableBounds,
  inputRoomRequests = [],
) {
  const doors = [];
  const unconnectedRooms = [];
  const doorWidth = 3.0;

  const segments = Array.isArray(hallwaySegments)
    ? hallwaySegments
    : hallwaySegments
      ? [{ id: "hallway_1", ...hallwaySegments }]
      : [];
  const livingRooms = rooms.filter(
    (r) => r.type === "living" || r.name.toLowerCase().includes("living"),
  );
  const firstLiving = livingRooms[0] || null;

  const reqMap = new Map();
  inputRoomRequests.forEach((req) => reqMap.set(req.name, req));

  const addDoor = (id, between, shared, swingInto) => {
    const pos = chooseDoorPosition(shared, doorWidth, doors);
    doors.push({
      id,
      between,
      orientation: shared.type,
      x: pos.x,
      y: pos.y,
      width: doorWidth,
      swingDir: "in",
      swingInto,
      clearanceOk: pos.clearanceOk,
    });
  };

  rooms.forEach((room) => {
    if (room === firstLiving && segments.length === 0) {
      return;
    }

    const req = reqMap.get(room.name);
    let placed = false;

    if (room.type === "bathroom" && req?.attached_to) {
      const targetBed = rooms.find((r) => r.name === req.attached_to);
      if (targetBed) {
        const shared = findSharedWalls(room, targetBed);
        if (shared) {
          addDoor(`door-${room.name}-${targetBed.name}`, [room.name, targetBed.name], shared, room.name);
          placed = true;
        }
      }
      if (!placed) {
        unconnectedRooms.push({
          room: room.name,
          reason: `Attached bathroom '${room.name}' cannot connect to bedroom '${req.attached_to}' (no shared wall >= 3 ft).`,
        });
      }
      return;
    }

    if (room.type === "kitchen" && firstLiving) {
      const sharedLiving = findSharedWalls(room, firstLiving);
      if (sharedLiving) {
        addDoor(`door-${room.name}-${firstLiving.name}`, [room.name, firstLiving.name], sharedLiving, room.name);
        placed = true;
      }
    }

    if (!placed && segments.length > 0) {
      for (const seg of segments) {
        const shared = findSharedWalls(room, seg);
        if (shared) {
          addDoor(`door-${room.name}-${seg.id || "hallway"}`, [room.name, seg.id || "hallway"], shared, room.name);
          placed = true;
          break;
        }
      }
    }

    if (!placed) {
      for (const liv of livingRooms) {
        if (liv.name !== room.name) {
          const shared = findSharedWalls(room, liv);
          if (shared) {
            addDoor(`door-${room.name}-${liv.name}`, [room.name, liv.name], shared, room.name);
            placed = true;
            break;
          }
        }
      }
    }

    if (!placed) {
      unconnectedRooms.push({
        room: room.name,
        reason: `Room '${room.name}' has no shared wall >= 3 ft with hallway or living room.`,
      });
    }
  });

  if (segments.length > 1) {
    for (let i = 0; i < segments.length - 1; i++) {
      const segA = segments[i];
      const segB = segments[i + 1];
      const shared = findSharedWalls(segA, segB);
      if (shared) {
        doors.push({
          id: `door-${segA.id}-${segB.id}`,
          between: [segA.id, segB.id],
          orientation: shared.type,
          x: shared.type === "vertical" ? shared.x : shared.xStart,
          y: shared.type === "vertical" ? shared.yStart : shared.y,
          width: doorWidth,
          swingDir: "open",
          clearanceOk: true,
        });
      }
    }
  }

  if (buildableBounds) {
    const W = buildableBounds.width;
    const L = buildableBounds.length;
    let mainDoor = null;

    if (entranceSide === "S") {
      const candidate =
        segments.find((s) => Math.abs(s.y) < 0.1) ||
        rooms.find(
          (r) =>
            Math.abs(r.y) < 0.1 && (r.type === "living" || r === firstLiving),
        );
      if (candidate) {
        const doorX = candidate.x + (candidate.w - 3.5) / 2;
        mainDoor = {
          id: "door-main-entrance",
          isMainEntrance: true,
          between: ["exterior", candidate.id || candidate.name],
          orientation: "horizontal",
          x: Math.round(doorX * 10) / 10,
          y: 0,
          width: 3.5,
          swingDir: "in",
          swingInto: candidate.id || candidate.name,
          clearanceOk: true,
        };
      }
    } else if (entranceSide === "N") {
      const candidate =
        segments.find((s) => Math.abs(s.y + s.h - L) < 0.1) ||
        rooms.find(
          (r) =>
            Math.abs(r.y + r.h - L) < 0.1 &&
            (r.type === "living" || r === firstLiving),
        );
      if (candidate) {
        const doorX = candidate.x + (candidate.w - 3.5) / 2;
        mainDoor = {
          id: "door-main-entrance",
          isMainEntrance: true,
          between: ["exterior", candidate.id || candidate.name],
          orientation: "horizontal",
          x: Math.round(doorX * 10) / 10,
          y: L,
          width: 3.5,
          swingDir: "in",
          swingInto: candidate.id || candidate.name,
          clearanceOk: true,
        };
      }
    } else if (entranceSide === "E") {
      const candidate = rooms.find(
        (r) =>
          Math.abs(r.x + r.w - W) < 0.1 &&
          (r.type === "living" || r === firstLiving),
      );
      if (candidate) {
        const doorY = candidate.y + (candidate.h - 3.5) / 2;
        mainDoor = {
          id: "door-main-entrance",
          isMainEntrance: true,
          between: ["exterior", candidate.id || candidate.name],
          orientation: "vertical",
          x: W,
          y: Math.round(doorY * 10) / 10,
          width: 3.5,
          swingDir: "in",
          swingInto: candidate.id || candidate.name,
          clearanceOk: true,
        };
      }
    } else if (entranceSide === "W") {
      const candidate = rooms.find(
        (r) =>
          Math.abs(r.x) < 0.1 && (r.type === "living" || r === firstLiving),
      );
      if (candidate) {
        const doorY = candidate.y + (candidate.h - 3.5) / 2;
        mainDoor = {
          id: "door-main-entrance",
          isMainEntrance: true,
          between: ["exterior", candidate.id || candidate.name],
          orientation: "vertical",
          x: 0,
          y: Math.round(doorY * 10) / 10,
          width: 3.5,
          swingDir: "in",
          swingInto: candidate.id || candidate.name,
          clearanceOk: true,
        };
      }
    }

    if (mainDoor) {
      doors.unshift(mainDoor);
    }
  }

  return { doors, unconnectedRooms };
}

function getWindowRule(roomType) {
  const type = (roomType || "").toLowerCase();
  if (type === "living" || type === "dining") {
    return { width: 4.0, maxWindows: 2, kind: "daylight" };
  }
  if (type === "bedroom" || type === "study") {
    return { width: 3.5, maxWindows: 2, kind: "daylight" };
  }
  if (type === "kitchen") {
    return { width: 3.0, maxWindows: 2, kind: "ventilation" };
  }
  if (type === "bathroom" || type === "utility" || type === "laundry") {
    return { width: 2.0, maxWindows: 1, kind: "privacy-vent" };
  }
  if (type === "store" || type === "storage") {
    return { width: 0, maxWindows: 0, kind: "none" };
  }
  return { width: 3.0, maxWindows: 1, kind: "daylight" };
}

function findNonOverlappingWindowPos(wallOrientation, fixedCoord, spanStart, spanEnd, winWidth, doors) {
  if (spanEnd - spanStart < winWidth + 0.5) return null;

  const center = spanStart + (spanEnd - spanStart - winWidth) / 2;
  const leftOffset = spanStart + 1.0;
  const rightOffset = spanEnd - winWidth - 1.0;
  const candidates = [center, leftOffset, rightOffset].filter(
    (p) => p >= spanStart + 0.25 && p + winWidth <= spanEnd - 0.25,
  );

  for (const pos of candidates) {
    const conflictsWithDoor = doors.some((d) => {
      if (d.orientation !== wallOrientation) return false;
      const dFixed = wallOrientation === "horizontal" ? d.y : d.x;
      if (Math.abs(dFixed - fixedCoord) > 0.2) return false;
      const dStart = wallOrientation === "horizontal" ? d.x : d.y;
      const dEnd = dStart + (d.width || 3.0);
      return !(pos + winWidth + 0.5 <= dStart || pos >= dEnd + 0.5);
    });

    if (!conflictsWithDoor) {
      return Math.round(pos * 10) / 10;
    }
  }

  return null;
}

export function placeWindows(
  rooms,
  buildableBounds,
  coordinateSpace = "buildable",
  doors = [],
) {
  const windows = [];

  const left = coordinateSpace === "plot" ? buildableBounds.originX : 0;
  const right = left + buildableBounds.width;

  const south = coordinateSpace === "plot" ? buildableBounds.originY : 0;
  const north = south + buildableBounds.length;

  rooms.forEach((room) => {
    const rule = getWindowRule(room.type);
    if (rule.maxWindows === 0 || rule.width <= 0) return;

    const touchesSouth = Math.abs(room.y - south) < 0.1;
    const touchesNorth = Math.abs(room.y + room.h - north) < 0.1;
    const touchesWest = Math.abs(room.x - left) < 0.1;
    const touchesEast = Math.abs(room.x + room.w - right) < 0.1;

    let windowCount = 0;

    if (touchesSouth && windowCount < rule.maxWindows) {
      const wx = findNonOverlappingWindowPos("horizontal", south, room.x, room.x + room.w, rule.width, doors);
      if (wx !== null) {
        windows.push({
          id: `win-${room.name}-S`,
          room: room.name,
          wall: "S",
          orientation: "horizontal",
          x: wx,
          y: south,
          width: rule.width,
          kind: rule.kind,
        });
        windowCount++;
      }
    }

    if (touchesNorth && windowCount < rule.maxWindows) {
      const wx = findNonOverlappingWindowPos("horizontal", north, room.x, room.x + room.w, rule.width, doors);
      if (wx !== null) {
        windows.push({
          id: `win-${room.name}-N`,
          room: room.name,
          wall: "N",
          orientation: "horizontal",
          x: wx,
          y: north,
          width: rule.width,
          kind: rule.kind,
        });
        windowCount++;
      }
    }

    if (touchesWest && windowCount < rule.maxWindows) {
      const wy = findNonOverlappingWindowPos("vertical", left, room.y, room.y + room.h, rule.width, doors);
      if (wy !== null) {
        windows.push({
          id: `win-${room.name}-W`,
          room: room.name,
          wall: "W",
          orientation: "vertical",
          x: left,
          y: wy,
          width: rule.width,
          kind: rule.kind,
        });
        windowCount++;
      }
    }

    if (touchesEast && windowCount < rule.maxWindows) {
      const wy = findNonOverlappingWindowPos("vertical", right, room.y, room.y + room.h, rule.width, doors);
      if (wy !== null) {
        windows.push({
          id: `win-${room.name}-E`,
          room: room.name,
          wall: "E",
          orientation: "vertical",
          x: right,
          y: wy,
          width: rule.width,
          kind: rule.kind,
        });
        windowCount++;
      }
    }
  });

  return windows;
}
