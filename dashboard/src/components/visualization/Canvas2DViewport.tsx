import React, { useCallback, useEffect, useRef, useState } from "react";
import { Crosshair, Maximize2, Minus, Plus, RotateCcw } from "lucide-react";
import type { BuildingFootprint } from "../../types/aethersense";
import { classifySnrTier, signalColorForTier } from "../../utils/formatting";

export interface CanvasGnbNode {
  id: string;
  position: [number, number, number];
  health: string;
  available: boolean;
  isPrimary?: boolean;
  load?: number;
  capacity?: number;
}

export interface CanvasUavEntity {
  id: string;
  position: [number, number, number];
  velocity?: [number, number, number];
  headingRad?: number;
  servingGnbId?: string;
  previousGnbId?: string;
  snrDb?: number | null;
  los?: boolean | null;
  blockProb?: number | null;
  action?: string;
  handoverActive?: boolean;
  trail?: Array<[number, number]>;
  predictedPath?: Array<[number, number]>;
  isTruthOnly?: boolean;
}

export interface CanvasTrackNode {
  trackId: string;
  position: [number, number, number];
  uncertaintyM: number;
  lifecycleState: string;
  label?: string | null;
}

export interface CanvasObstacleBox {
  id: string;
  minX: number;
  minY: number;
  maxX: number;
  maxY: number;
  isPreview?: boolean;
  label?: string;
}

export interface CanvasReflectionRay {
  id: string;
  txPos: [number, number];
  bouncePos: [number, number];
  rxPos: [number, number];
}

export interface Canvas2DViewportProps {
  buildings: BuildingFootprint[];
  gnbs: CanvasGnbNode[];
  uavs: CanvasUavEntity[];
  tracks: CanvasTrackNode[];
  obstacles: CanvasObstacleBox[];
  reflections?: CanvasReflectionRay[];
  truthOverlayEntities?: Array<{ id: string; position: [number, number, number] }>;
  selectedObject?: { kind: "uav" | "gnb" | "obstacle"; id: string } | null;
  onSelectObject?: (obj: { kind: "uav" | "gnb" | "obstacle"; id: string } | null) => void;
  showBuildings: boolean;
  showSignalPaths: boolean;
  showTracks: boolean;
  showReflections: boolean;
  showTruthOverlay: boolean;
  placingObstacleMode?: boolean;
  previewHalfExtentsM?: [number, number];
  onPlacePreviewAt?: (worldPos: [number, number]) => void;
  dataModeBadge: string;
  dataSourceNote: string;
}

interface Camera2D {
  centerX: number; // world X (m) at viewport center
  centerY: number; // world Y (m) at viewport center
  pxPerMeter: number;
}

const DEFAULT_CAMERA: Camera2D = {
  centerX: 14,
  centerY: 66,
  pxPerMeter: 3.4,
};

export function Canvas2DViewport({
  buildings,
  gnbs,
  uavs,
  tracks,
  obstacles,
  reflections = [],
  truthOverlayEntities = [],
  selectedObject,
  onSelectObject,
  showBuildings,
  showSignalPaths,
  showTracks,
  showReflections,
  showTruthOverlay,
  placingObstacleMode = false,
  previewHalfExtentsM = [5, 3],
  onPlacePreviewAt,
  dataModeBadge,
  dataSourceNote,
}: Canvas2DViewportProps) {
  const wrapRef = useRef<HTMLDivElement | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const [camera, setCamera] = useState<Camera2D>(DEFAULT_CAMERA);
  const [hoverWorld, setHoverWorld] = useState<[number, number] | null>(null);
  const [size, setSize] = useState<{ w: number; h: number }>({ w: 800, h: 500 });

  const dragRef = useRef<{
    active: boolean;
    startX: number;
    startY: number;
    origCenterX: number;
    origCenterY: number;
    movedPx: number;
  }>({
    active: false,
    startX: 0,
    startY: 0,
    origCenterX: 0,
    origCenterY: 0,
    movedPx: 0,
  });

  // Track container dimensions cleanly via ResizeObserver
  useEffect(() => {
    const el = wrapRef.current;
    if (!el) return;
    const update = () => {
      const rect = el.getBoundingClientRect();
      if (rect.width > 0 && rect.height > 0) {
        setSize({ w: Math.round(rect.width), h: Math.round(rect.height) });
      }
    };
    update();
    if (typeof ResizeObserver !== "undefined") {
      const ro = new ResizeObserver(update);
      ro.observe(el);
      return () => ro.disconnect();
    }
    window.addEventListener("resize", update);
    return () => window.removeEventListener("resize", update);
  }, []);

  const worldToScreen = useCallback(
    (wx: number, wy: number, cam: Camera2D, w: number, h: number): [number, number] => [
      w / 2 + (wx - cam.centerX) * cam.pxPerMeter,
      h / 2 - (wy - cam.centerY) * cam.pxPerMeter,
    ],
    []
  );

  const screenToWorld = useCallback(
    (sx: number, sy: number, cam: Camera2D, w: number, h: number): [number, number] => [
      cam.centerX + (sx - w / 2) / cam.pxPerMeter,
      cam.centerY - (sy - h / 2) / cam.pxPerMeter,
    ],
    []
  );

  const resetCamera = useCallback(() => {
    setCamera(DEFAULT_CAMERA);
  }, []);

  const fitEntities = useCallback(() => {
    const pts: Array<[number, number]> = [
      ...gnbs.map((g) => [g.position[0], g.position[1]] as [number, number]),
      ...uavs.map((u) => [u.position[0], u.position[1]] as [number, number]),
    ];
    if (pts.length === 0) {
      setCamera(DEFAULT_CAMERA);
      return;
    }
    const xs = pts.map((p) => p[0]);
    const ys = pts.map((p) => p[1]);
    const minX = Math.min(...xs) - 25;
    const maxX = Math.max(...xs) + 25;
    const minY = Math.min(...ys) - 25;
    const maxY = Math.max(...ys) + 25;
    const spanX = Math.max(40, maxX - minX);
    const spanY = Math.max(40, maxY - minY);
    const scale = Math.min(size.w / spanX, size.h / spanY) * 0.88;
    setCamera({
      centerX: (minX + maxX) / 2,
      centerY: (minY + maxY) / 2,
      pxPerMeter: Math.max(0.8, Math.min(18, scale)),
    });
  }, [gnbs, uavs, size.w, size.h]);

  const zoomAt = useCallback(
    (factor: number, sx: number, sy: number) => {
      setCamera((prev) => {
        const nextScale = Math.max(0.6, Math.min(22, prev.pxPerMeter * factor));
        const [wx, wy] = screenToWorld(sx, sy, prev, size.w, size.h);
        const nextCenterX = wx - (sx - size.w / 2) / nextScale;
        const nextCenterY = wy + (sy - size.h / 2) / nextScale;
        return { centerX: nextCenterX, centerY: nextCenterY, pxPerMeter: nextScale };
      });
    },
    [screenToWorld, size.w, size.h]
  );

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const onNativeWheel = (e: WheelEvent) => {
      e.preventDefault();
      const rect = canvas.getBoundingClientRect();
      const sx = e.clientX - rect.left;
      const sy = e.clientY - rect.top;
      const factor = e.deltaY < 0 ? 1.14 : 1 / 1.14;
      zoomAt(factor, sx, sy);
    };
    canvas.addEventListener("wheel", onNativeWheel, { passive: false });
    return () => {
      canvas.removeEventListener("wheel", onNativeWheel);
    };
  }, [zoomAt]);

  const handlePointerDown = (e: React.PointerEvent<HTMLCanvasElement>) => {
    e.currentTarget.setPointerCapture(e.pointerId);
    dragRef.current = {
      active: true,
      startX: e.clientX,
      startY: e.clientY,
      origCenterX: camera.centerX,
      origCenterY: camera.centerY,
      movedPx: 0,
    };
  };

  const handlePointerMove = (e: React.PointerEvent<HTMLCanvasElement>) => {
    const rect = e.currentTarget.getBoundingClientRect();
    const sx = e.clientX - rect.left;
    const sy = e.clientY - rect.top;
    setHoverWorld(screenToWorld(sx, sy, camera, size.w, size.h));

    if (!dragRef.current.active) return;
    const dx = e.clientX - dragRef.current.startX;
    const dy = e.clientY - dragRef.current.startY;
    dragRef.current.movedPx = Math.hypot(dx, dy);

    if (dragRef.current.movedPx > 2) {
      setCamera((prev) => ({
        ...prev,
        centerX: dragRef.current.origCenterX - dx / prev.pxPerMeter,
        centerY: dragRef.current.origCenterY + dy / prev.pxPerMeter,
      }));
    }
  };

  const handlePointerUp = (e: React.PointerEvent<HTMLCanvasElement>) => {
    if (!dragRef.current.active) return;
    const moved = dragRef.current.movedPx;
    dragRef.current.active = false;
    try {
      e.currentTarget.releasePointerCapture(e.pointerId);
    } catch {
      // Ignore if already released
    }

    if (moved < 5) {
      const rect = e.currentTarget.getBoundingClientRect();
      const sx = e.clientX - rect.left;
      const sy = e.clientY - rect.top;
      const [wx, wy] = screenToWorld(sx, sy, camera, size.w, size.h);

      if (placingObstacleMode && onPlacePreviewAt) {
        onPlacePreviewAt([Number(wx.toFixed(1)), Number(wy.toFixed(1))]);
        return;
      }

      if (onSelectObject) {
        // Hit-test UAVs, then gNBs, then obstacles
        for (const u of uavs) {
          const [ux, uy] = worldToScreen(u.position[0], u.position[1], camera, size.w, size.h);
          if (Math.hypot(ux - sx, uy - sy) <= 18) {
            onSelectObject({ kind: "uav", id: u.id });
            return;
          }
        }
        for (const g of gnbs) {
          const [gx, gy] = worldToScreen(g.position[0], g.position[1], camera, size.w, size.h);
          if (Math.hypot(gx - sx, gy - sy) <= 18) {
            onSelectObject({ kind: "gnb", id: g.id });
            return;
          }
        }
        for (const ob of obstacles) {
          if (wx >= ob.minX && wx <= ob.maxX && wy >= ob.minY && wy <= ob.maxY) {
            onSelectObject({ kind: "obstacle", id: ob.id });
            return;
          }
        }
        onSelectObject(null);
      }
    }
  };

  // Draw 2D scene
  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const dpr = Math.min(2, window.devicePixelRatio || 1);
    canvas.width = Math.max(1, Math.floor(size.w * dpr));
    canvas.height = Math.max(1, Math.floor(size.h * dpr));

    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    ctx.save();
    ctx.scale(dpr, dpr);

    // 1. Background
    ctx.fillStyle = "#06090e";
    ctx.fillRect(0, 0, size.w, size.h);

    // 2. Coordinate grid (ENU meters)
    const minorStepM = camera.pxPerMeter >= 5 ? 10 : camera.pxPerMeter >= 2 ? 20 : 50;
    const [wMinX, wMaxY] = screenToWorld(0, 0, camera, size.w, size.h);
    const [wMaxX, wMinY] = screenToWorld(size.w, size.h, camera, size.w, size.h);

    const startX = Math.floor(wMinX / minorStepM) * minorStepM;
    const startY = Math.floor(wMinY / minorStepM) * minorStepM;

    ctx.lineWidth = 1;
    for (let x = startX; x <= wMaxX; x += minorStepM) {
      const [sx] = worldToScreen(x, 0, camera, size.w, size.h);
      const isMajor = Math.abs(x % 100) < 1e-6;
      ctx.strokeStyle = isMajor ? "rgba(56, 189, 248, 0.14)" : "rgba(30, 41, 59, 0.45)";
      ctx.beginPath();
      ctx.moveTo(sx, 0);
      ctx.lineTo(sx, size.h);
      ctx.stroke();
      if (isMajor) {
        ctx.fillStyle = "#475569";
        ctx.font = "10px monospace";
        ctx.fillText(`${x}m`, sx + 3, size.h - 6);
      }
    }
    for (let y = startY; y <= wMaxY; y += minorStepM) {
      const [, sy] = worldToScreen(0, y, camera, size.w, size.h);
      const isMajor = Math.abs(y % 100) < 1e-6;
      ctx.strokeStyle = isMajor ? "rgba(56, 189, 248, 0.14)" : "rgba(30, 41, 59, 0.45)";
      ctx.beginPath();
      ctx.moveTo(0, sy);
      ctx.lineTo(size.w, sy);
      ctx.stroke();
      if (isMajor) {
        ctx.fillStyle = "#475569";
        ctx.font = "10px monospace";
        ctx.fillText(`${y}m`, 6, sy - 4);
      }
    }

    // Origin axes
    const [ox, oy] = worldToScreen(0, 0, camera, size.w, size.h);
    ctx.strokeStyle = "rgba(139, 92, 246, 0.25)";
    ctx.beginPath();
    ctx.moveTo(ox - 12, oy);
    ctx.lineTo(ox + 12, oy);
    ctx.moveTo(ox, oy - 12);
    ctx.lineTo(ox, oy + 12);
    ctx.stroke();

    // 3. Munich 125 Buildings
    if (showBuildings) {
      for (const b of buildings) {
        ctx.beginPath();
        if (b.polygon && b.polygon.length >= 3) {
          b.polygon.forEach((pt, idx) => {
            const [sx, sy] = worldToScreen(pt[0], pt[1], camera, size.w, size.h);
            if (idx === 0) ctx.moveTo(sx, sy);
            else ctx.lineTo(sx, sy);
          });
          ctx.closePath();
        } else {
          const [sx1, sy1] = worldToScreen(b.min_x, b.max_y, camera, size.w, size.h);
          const [sx2, sy2] = worldToScreen(b.max_x, b.min_y, camera, size.w, size.h);
          ctx.rect(sx1, sy1, sx2 - sx1, sy2 - sy1);
        }
        const heightTint = Math.min(0.28, 0.08 + (b.height_m ?? 15) * 0.004);
        ctx.fillStyle = `rgba(30, 43, 62, ${0.65 + heightTint})`;
        ctx.strokeStyle = "#2b3d54";
        ctx.lineWidth = 1;
        ctx.fill();
        ctx.stroke();
      }
    }

    // 4. Dynamic & User-Placed Obstacles
    for (const ob of obstacles) {
      const [sx1, sy1] = worldToScreen(ob.minX, ob.maxY, camera, size.w, size.h);
      const [sx2, sy2] = worldToScreen(ob.maxX, ob.minY, camera, size.w, size.h);
      const isSel = selectedObject?.kind === "obstacle" && selectedObject.id === ob.id;
      ctx.save();
      if (ob.isPreview) {
        ctx.fillStyle = "rgba(245, 158, 11, 0.16)";
        ctx.strokeStyle = "#f59e0b";
        ctx.setLineDash([5, 4]);
        ctx.lineWidth = 1.8;
      } else {
        ctx.fillStyle = "rgba(239, 68, 68, 0.22)";
        ctx.strokeStyle = isSel ? "#ffffff" : "#ef4444";
        ctx.lineWidth = isSel ? 2.2 : 1.5;
      }
      ctx.fillRect(sx1, sy1, sx2 - sx1, sy2 - sy1);
      ctx.strokeRect(sx1, sy1, sx2 - sx1, sy2 - sy1);
      ctx.fillStyle = ob.isPreview ? "#fbbf24" : "#fca5a5";
      ctx.font = "10px monospace";
      ctx.fillText(ob.label ?? ob.id, sx1 + 3, sy1 - 4);
      ctx.restore();
    }

    // 5. Placing obstacle hover ghost
    if (placingObstacleMode && hoverWorld) {
      const [hx, hy] = previewHalfExtentsM;
      const [sx1, sy1] = worldToScreen(hoverWorld[0] - hx, hoverWorld[1] + hy, camera, size.w, size.h);
      const [sx2, sy2] = worldToScreen(hoverWorld[0] + hx, hoverWorld[1] - hy, camera, size.w, size.h);
      ctx.save();
      ctx.strokeStyle = "#22d3ee";
      ctx.setLineDash([4, 4]);
      ctx.strokeRect(sx1, sy1, sx2 - sx1, sy2 - sy1);
      ctx.restore();
    }

    // 6. Geometric Reflection Estimates
    if (showReflections) {
      for (const ray of reflections) {
        const [tx, ty] = worldToScreen(ray.txPos[0], ray.txPos[1], camera, size.w, size.h);
        const [bx, by] = worldToScreen(ray.bouncePos[0], ray.bouncePos[1], camera, size.w, size.h);
        const [rx, ry] = worldToScreen(ray.rxPos[0], ray.rxPos[1], camera, size.w, size.h);
        ctx.save();
        ctx.strokeStyle = "rgba(167, 139, 250, 0.55)";
        ctx.setLineDash([4, 4]);
        ctx.lineWidth = 1.2;
        ctx.beginPath();
        ctx.moveTo(tx, ty);
        ctx.lineTo(bx, by);
        ctx.lineTo(rx, ry);
        ctx.stroke();
        ctx.fillStyle = "#a78bfa";
        ctx.beginPath();
        ctx.arc(bx, by, 3, 0, Math.PI * 2);
        ctx.fill();
        ctx.restore();
      }
    }

    // 7. Signal Paths & Handover Links
    if (showSignalPaths) {
      for (const u of uavs) {
        const [ux, uy] = worldToScreen(u.position[0], u.position[1], camera, size.w, size.h);
        const serving = gnbs.find((g) => g.id === u.servingGnbId);

        if (u.previousGnbId && u.previousGnbId !== u.servingGnbId) {
          const prevG = gnbs.find((g) => g.id === u.previousGnbId);
          if (prevG) {
            const [pgx, pgy] = worldToScreen(prevG.position[0], prevG.position[1], camera, size.w, size.h);
            ctx.save();
            ctx.strokeStyle = "rgba(100, 116, 139, 0.55)";
            ctx.setLineDash([4, 5]);
            ctx.lineWidth = 1.3;
            ctx.beginPath();
            ctx.moveTo(pgx, pgy);
            ctx.lineTo(ux, uy);
            ctx.stroke();
            ctx.restore();
          }
        }

        if (serving) {
          const [gx, gy] = worldToScreen(serving.position[0], serving.position[1], camera, size.w, size.h);
          const tier = classifySnrTier(u.snrDb, u.los, {
            available: serving.available,
            isAlternative: Boolean(u.handoverActive),
            blockProb: u.blockProb,
          });
          const color = signalColorForTier(tier);
          ctx.save();
          ctx.strokeStyle = color;
          ctx.lineWidth = tier === "alternative" ? 2.4 : 1.9;
          if (tier === "poor" || tier === "inactive") {
            ctx.setLineDash([5, 4]);
          }
          ctx.beginPath();
          ctx.moveTo(gx, gy);
          ctx.lineTo(ux, uy);
          ctx.stroke();
          ctx.restore();
        }
      }
    }

    // 8. UAV Trails & Predicted Trajectories
    for (const u of uavs) {
      if (u.trail && u.trail.length > 1) {
        ctx.save();
        ctx.strokeStyle = "rgba(59, 130, 246, 0.45)";
        ctx.lineWidth = 1.3;
        ctx.beginPath();
        u.trail.forEach((pt, idx) => {
          const [sx, sy] = worldToScreen(pt[0], pt[1], camera, size.w, size.h);
          if (idx === 0) ctx.moveTo(sx, sy);
          else ctx.lineTo(sx, sy);
        });
        ctx.stroke();
        ctx.restore();
      }
      if (u.predictedPath && u.predictedPath.length > 0) {
        ctx.save();
        ctx.strokeStyle = "rgba(167, 139, 250, 0.7)";
        ctx.setLineDash([3, 3]);
        ctx.lineWidth = 1.4;
        ctx.beginPath();
        const [ux, uy] = worldToScreen(u.position[0], u.position[1], camera, size.w, size.h);
        ctx.moveTo(ux, uy);
        u.predictedPath.forEach((pt) => {
          const [sx, sy] = worldToScreen(pt[0], pt[1], camera, size.w, size.h);
          ctx.lineTo(sx, sy);
        });
        ctx.stroke();
        ctx.restore();
      }
    }

    // Label collision-avoidance tracker (screen-space bounding boxes)
    const placedBoxes: Array<{ x1: number; y1: number; x2: number; y2: number }> = [];
    const drawSmartLabel = (
      text: string,
      anchorX: number,
      anchorY: number,
      color: string,
      font: string,
      offsets: Array<[number, number]>,
      pillBg = "rgba(8, 12, 18, 0.82)"
    ) => {
      ctx.save();
      ctx.font = font;
      const tw =
        typeof ctx.measureText === "function"
          ? ctx.measureText(text).width
          : text.length * 6.2;
      const th = 11;
      const padX = 3;
      const padY = 2;

      let chosenX = anchorX + (offsets[0]?.[0] ?? 12);
      let chosenY = anchorY + (offsets[0]?.[1] ?? -4);

      for (const [ox, oy] of offsets) {
        const lx = anchorX + ox;
        const ly = anchorY + oy;
        const clampedX = Math.max(4, Math.min(size.w - tw - padX * 2 - 4, lx));
        const clampedY = Math.max(th + 4, Math.min(size.h - 6, ly));
        const box = {
          x1: clampedX - padX,
          y1: clampedY - th - padY + 2,
          x2: clampedX + tw + padX,
          y2: clampedY + padY + 1,
        };
        const collides = placedBoxes.some(
          (b) => !(box.x2 < b.x1 || box.x1 > b.x2 || box.y2 < b.y1 || box.y1 > b.y2)
        );
        if (!collides) {
          chosenX = clampedX;
          chosenY = clampedY;
          break;
        }
        chosenX = clampedX;
        chosenY = clampedY;
      }

      const finalBox = {
        x1: chosenX - padX,
        y1: chosenY - th - padY + 2,
        x2: chosenX + tw + padX,
        y2: chosenY + padY + 1,
      };
      placedBoxes.push(finalBox);

      ctx.fillStyle = pillBg;
      ctx.fillRect(finalBox.x1, finalBox.y1, finalBox.x2 - finalBox.x1, finalBox.y2 - finalBox.y1);
      ctx.fillStyle = color;
      ctx.fillText(text, chosenX, chosenY);
      ctx.restore();
    };

    // 9. Cooperative Fused Tracks (Uncertainty ellipses)
    if (showTracks) {
      for (const tr of tracks) {
        const [tx, ty] = worldToScreen(tr.position[0], tr.position[1], camera, size.w, size.h);
        const radPx = Math.max(8, Math.min(60, tr.uncertaintyM * camera.pxPerMeter));
        ctx.save();
        ctx.strokeStyle =
          tr.lifecycleState === "CONFIRMED"
            ? "rgba(34, 211, 238, 0.6)"
            : tr.lifecycleState === "COASTING"
              ? "rgba(245, 158, 11, 0.65)"
              : "rgba(148, 163, 184, 0.55)";
        ctx.fillStyle = "rgba(34, 211, 238, 0.06)";
        ctx.setLineDash([3, 3]);
        ctx.lineWidth = 1.2;
        ctx.beginPath();
        ctx.arc(tx, ty, radPx, 0, Math.PI * 2);
        ctx.fill();
        ctx.stroke();

        // Crosshair at fused track estimate
        ctx.setLineDash([]);
        ctx.beginPath();
        ctx.moveTo(tx - 4, ty);
        ctx.lineTo(tx + 4, ty);
        ctx.moveTo(tx, ty - 4);
        ctx.lineTo(tx, ty + 4);
        ctx.stroke();
        ctx.restore();

        drawSmartLabel(
          `${tr.trackId} (${tr.lifecycleState[0] ?? "?"})`,
          tx,
          ty,
          "#cbd5e1",
          "9.5px monospace",
          [
            [radPx + 6, 4],
            [radPx + 6, 18],
            [-82, 18],
            [radPx + 6, -12],
            [-82, -12],
            [radPx + 6, 32],
          ],
          "rgba(8, 12, 18, 0.78)"
        );
      }
    }

    // 10. Optional Evaluation Ground Truth Overlay (strictly separated & labelled)
    if (showTruthOverlay) {
      for (const gt of truthOverlayEntities) {
        const [gx, gy] = worldToScreen(gt.position[0], gt.position[1], camera, size.w, size.h);
        ctx.save();
        ctx.strokeStyle = "#a78bfa";
        ctx.lineWidth = 1.5;
        ctx.strokeRect(gx - 6, gy - 6, 12, 12);
        ctx.fillStyle = "#c4b5fd";
        ctx.font = "9px monospace";
        ctx.fillText(`GT:${gt.id}`, gx + 8, gy + 10);
        ctx.restore();
      }
    }

    // 11. gNB Ground Stations
    for (const g of gnbs) {
      const [gx, gy] = worldToScreen(g.position[0], g.position[1], camera, size.w, size.h);
      const isSel = selectedObject?.kind === "gnb" && selectedObject.id === g.id;
      const strokeCol =
        !g.available || g.health === "OUTAGE"
          ? "#ef4444"
          : g.health === "DEGRADED"
            ? "#f59e0b"
            : "#22d3ee";

      ctx.save();
      // Subtle signal coverage ring
      ctx.strokeStyle =
        !g.available || g.health === "OUTAGE"
          ? "rgba(239, 68, 68, 0.16)"
          : "rgba(34, 211, 238, 0.14)";
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.arc(gx, gy, Math.min(95, 22 * camera.pxPerMeter), 0, Math.PI * 2);
      ctx.stroke();

      if (isSel) {
        ctx.strokeStyle = "#ffffff";
        ctx.lineWidth = 1.5;
        ctx.beginPath();
        ctx.arc(gx, gy, 16, 0, Math.PI * 2);
        ctx.stroke();
      }

      // Station triangle icon
      ctx.fillStyle = "#0e1520";
      ctx.strokeStyle = strokeCol;
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.moveTo(gx, gy - 10);
      ctx.lineTo(gx + 9, gy + 7);
      ctx.lineTo(gx - 9, gy + 7);
      ctx.closePath();
      ctx.fill();
      ctx.stroke();

      const capStr =
        g.load !== undefined && g.capacity !== undefined ? ` [${g.load}/${g.capacity}]` : "";
      ctx.restore();
      drawSmartLabel(
        `${g.id}${capStr}`,
        gx,
        gy,
        "#e2e8f0",
        "10px monospace",
        [
          [12, 4],
          [-110, 4],
          [-40, 22],
          [-40, -14],
        ]
      );
      if (g.health !== "ONLINE") {
        drawSmartLabel(g.health, gx, gy, strokeCol, "9px monospace", [[12, 18], [-55, 18]]);
      }
    }

    // 12. UAVs
    for (const u of uavs) {
      const [ux, uy] = worldToScreen(u.position[0], u.position[1], camera, size.w, size.h);
      const isSel = selectedObject?.kind === "uav" && selectedObject.id === u.id;
      const tier = classifySnrTier(u.snrDb, u.los, {
        isAlternative: Boolean(u.handoverActive),
        blockProb: u.blockProb,
      });
      const fillCol = signalColorForTier(tier);

      let angle = -(u.headingRad ?? 0);
      if (u.velocity && Math.hypot(u.velocity[0], u.velocity[1]) > 0.2) {
        angle = -Math.atan2(u.velocity[1], u.velocity[0]);
      }

      ctx.save();
      if (isSel) {
        ctx.strokeStyle = "#ffffff";
        ctx.lineWidth = 1.6;
        ctx.beginPath();
        ctx.arc(ux, uy, 15, 0, Math.PI * 2);
        ctx.stroke();
      }

      ctx.translate(ux, uy);
      ctx.rotate(angle);
      ctx.fillStyle = fillCol;
      ctx.strokeStyle = "#080b10";
      ctx.lineWidth = 1.2;
      ctx.beginPath();
      ctx.moveTo(10, 0);
      ctx.lineTo(-7, -6);
      ctx.lineTo(-4, 0);
      ctx.lineTo(-7, 6);
      ctx.closePath();
      ctx.fill();
      ctx.stroke();
      ctx.restore();

      const snrTag = u.snrDb != null ? ` ${u.snrDb.toFixed(1)}dB` : "";
      drawSmartLabel(
        `${u.id}${snrTag}`,
        ux,
        uy,
        "#f1f5f9",
        "10px monospace",
        [
          [13, -6],
          [13, -20],
          [13, 12],
          [-98, -6],
          [-98, -20],
          [-98, 12],
          [13, -34],
          [13, 26],
          [-98, -34],
          [-98, 26],
        ]
      );
    }

    ctx.restore();
  }, [
    size,
    camera,
    buildings,
    gnbs,
    uavs,
    tracks,
    obstacles,
    reflections,
    truthOverlayEntities,
    selectedObject,
    showBuildings,
    showSignalPaths,
    showTracks,
    showReflections,
    showTruthOverlay,
    placingObstacleMode,
    hoverWorld,
    previewHalfExtentsM,
    worldToScreen,
    screenToWorld,
  ]);

  return (
    <div className="sim-canvas-stage">
      <div
        ref={wrapRef}
        className={`sim-canvas-wrap ${placingObstacleMode ? "placing" : ""}`}
      >
        <canvas
          ref={canvasRef}
          onPointerDown={handlePointerDown}
          onPointerMove={handlePointerMove}
          onPointerUp={handlePointerUp}
          aria-label="2D Network Simulation Viewport"
          style={{ width: "100%", height: "100%", display: "block", touchAction: "none" }}
        />

        <div className="sim-canvas-overlay-tl">
          <span className="badge badge-cyan">{dataModeBadge}</span>
          <span className="badge">{dataSourceNote}</span>
          {hoverWorld && (
            <span className="badge mono">
              ENU ({hoverWorld[0].toFixed(1)}m, {hoverWorld[1].toFixed(1)}m)
            </span>
          )}
        </div>

        <div className="sim-canvas-overlay-tr">
          <button
            type="button"
            className="btn btn-xs"
            onClick={() => zoomAt(1.25, size.w / 2, size.h / 2)}
            title="Zoom in"
            aria-label="Zoom in"
          >
            <Plus size={13} />
          </button>
          <button
            type="button"
            className="btn btn-xs"
            onClick={() => zoomAt(1 / 1.25, size.w / 2, size.h / 2)}
            title="Zoom out"
            aria-label="Zoom out"
          >
            <Minus size={13} />
          </button>
          <button
            type="button"
            className="btn btn-xs"
            onClick={fitEntities}
            title="Fit fleet & stations"
            aria-label="Fit fleet and stations"
          >
            <Maximize2 size={13} />
          </button>
          <button
            type="button"
            className="btn btn-xs"
            onClick={resetCamera}
            title="Reset camera view"
            aria-label="Reset camera view"
          >
            <RotateCcw size={13} />
          </button>
        </div>

        {placingObstacleMode && (
          <div
            style={{
              position: "absolute",
              bottom: 12,
              left: 12,
              background: "rgba(14, 19, 27, 0.92)",
              border: "1px solid var(--accent-amber)",
              borderRadius: 4,
              padding: "6px 10px",
              fontSize: 11.5,
              color: "#fbbf24",
              display: "flex",
              alignItems: "center",
              gap: 6,
            }}
          >
            <Crosshair size={14} />
            <span>Click anywhere on the 2D map to preview obstacle placement</span>
          </div>
        )}
      </div>

      <div className="sim-canvas-legend mono">
        <div style={{ display: "flex", flexWrap: "wrap", gap: 14, alignItems: "center" }}>
          <span style={{ display: "inline-flex", alignItems: "center", gap: 5 }}>
            <span style={{ width: 10, height: 3, background: "#22d3ee" }} /> Healthy Path
          </span>
          <span style={{ display: "inline-flex", alignItems: "center", gap: 5 }}>
            <span style={{ width: 10, height: 3, background: "#f59e0b" }} /> Degrading Path
          </span>
          <span style={{ display: "inline-flex", alignItems: "center", gap: 5 }}>
            <span style={{ width: 10, height: 3, background: "#ef4444" }} /> Poor / Obstructed
          </span>
          <span style={{ display: "inline-flex", alignItems: "center", gap: 5 }}>
            <span style={{ width: 10, height: 3, background: "#10b981" }} /> Selected Alternative
          </span>
          <span style={{ display: "inline-flex", alignItems: "center", gap: 5 }}>
            <span style={{ width: 10, height: 3, background: "#64748b" }} /> Inactive / Previous
          </span>
        </div>
        <span>Drag to pan · Scroll to zoom · Click entity to inspect</span>
      </div>
    </div>
  );
}
