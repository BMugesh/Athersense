import React, { useEffect, useRef } from "react";
import type { ConceptId, SimulationConfig, SimulationState, Vec3 } from "../../simulation/types";
import { munichToScene } from "../../api/backendAdapter";

interface Simulation2DViewProps {
  simState: SimulationState;
  config: SimulationConfig;
  reducedMotion: boolean;
  onSelectConcept: (concept: ConceptId) => void;
}

export const Simulation2DView: React.FC<Simulation2DViewProps> = ({
  simState,
  config,
  reducedMotion,
  onSelectConcept,
}) => {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const stateRef = useRef(simState);
  const configRef = useRef(config);
  const reducedMotionRef = useRef(reducedMotion);

  stateRef.current = simState;
  configRef.current = config;
  reducedMotionRef.current = reducedMotion;

  useEffect(() => {
    const container = containerRef.current;
    const canvas = canvasRef.current;
    if (!container || !canvas) return;

    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    let animId = 0;
    const startWall = performance.now();

    const getTransform = (w: number, h: number) => {
      // Compute dynamic scene bounds including all active gNBs (TX, RX1, RX2, gNB_east) and drones
      const s = stateRef.current;
      let minX = -48;
      let maxX = 48;
      let minZ = -38;
      let maxZ = 38;
      const includePt = (pt?: Vec3) => {
        if (!pt) return;
        minX = Math.min(minX, pt[0]);
        maxX = Math.max(maxX, pt[0]);
        minZ = Math.min(minZ, pt[2]);
        maxZ = Math.max(maxZ, pt[2]);
      };
      includePt(s.transmitter.position);
      s.receivers.forEach((r) => {
        if (r.active) includePt(r.position);
      });
      includePt(s.drone.position);
      s.multiNetwork?.gnbs?.forEach((g) => includePt(g.position));
      s.multiNetwork?.drones?.forEach((d) => includePt(d.position));

      const padWorld = 10;
      minX -= padWorld;
      maxX += padWorld;
      minZ -= padWorld;
      maxZ += padWorld;
      const spanX = Math.max(80, maxX - minX);
      const spanZ = Math.max(64, maxZ - minZ);
      const padPx = w < 540 ? 32 : 58;
      const scale = Math.min((w - padPx * 2) / spanX, (h - padPx * 2) / spanZ);
      const midWorldX = (minX + maxX) * 0.5;
      const midWorldZ = (minZ + maxZ) * 0.5;
      const cx = w * 0.5;
      const cy = h * 0.5;
      return {
        scale,
        toPx: (pt: Vec3): [number, number] => [
          cx + (pt[0] - midWorldX) * scale,
          cy + (pt[2] - midWorldZ) * scale,
        ],
      };
    };

    const draw = () => {
      animId = requestAnimationFrame(draw);
      const w = container.clientWidth;
      const h = container.clientHeight;
      if (w < 10 || h < 10) return;

      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      if (canvas.width !== Math.round(w * dpr) || canvas.height !== Math.round(h * dpr)) {
        canvas.width = Math.round(w * dpr);
        canvas.height = Math.round(h * dpr);
      }
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

      const s = stateRef.current;
      const cfg = configRef.current;
      const wallSec = (performance.now() - startWall) * 0.001;
      const { scale, toPx } = getTransform(w, h);

      // Deep background
      ctx.fillStyle = "#06090B";
      ctx.fillRect(0, 0, w, h);

      // Coordinate Grid (every 10m)
      ctx.lineWidth = 1;
      for (let x = -50; x <= 50; x += 10) {
        const [px] = toPx([x, 0, 0]);
        ctx.strokeStyle = x % 20 === 0 ? "rgba(85, 217, 232, 0.10)" : "rgba(146, 154, 155, 0.05)";
        ctx.beginPath();
        ctx.moveTo(px, 0);
        ctx.lineTo(px, h);
        ctx.stroke();
      }
      for (let z = -40; z <= 40; z += 10) {
        const [, py] = toPx([0, 0, z]);
        ctx.strokeStyle = z % 20 === 0 ? "rgba(85, 217, 232, 0.10)" : "rgba(146, 154, 155, 0.05)";
        ctx.beginPath();
        ctx.moveTo(0, py);
        ctx.lineTo(w, py);
        ctx.stroke();
      }

      // Expanding Wavefronts around Transmitter
      const [txX, txY] = toPx(s.transmitter.position);
      const phase = reducedMotionRef.current ? 0.45 : (wallSec * 0.38) % 1;
      for (let i = 0; i < 3; i++) {
        const p = (phase + i * 0.3333) % 1;
        const radius = p * 26 * scale;
        const alpha = (1 - p) * 0.35;
        ctx.strokeStyle = `rgba(85, 217, 232, ${alpha.toFixed(3)})`;
        ctx.lineWidth = 1.2;
        ctx.beginPath();
        ctx.arc(txX, txY, radius, 0, Math.PI * 2);
        ctx.stroke();
      }

      // Buildings (top-down footprint)
      for (const b of s.buildings) {
        if (b.footprint.length < 3) continue;
        ctx.beginPath();
        b.footprint.forEach(([bx, bz], idx) => {
          const [px, py] = toPx([bx, 0, bz]);
          if (idx === 0) ctx.moveTo(px, py);
          else ctx.lineTo(px, py);
        });
        ctx.closePath();
        ctx.fillStyle = "rgba(19, 32, 42, 0.88)";
        ctx.fill();
        ctx.strokeStyle =
          cfg.selectedConcept === "obstruction" ? "#E57D78" : "rgba(124, 166, 184, 0.45)";
        ctx.lineWidth = cfg.selectedConcept === "obstruction" ? 1.6 : 1;
        ctx.stroke();
      }

      // Signal Paths
      if (cfg.showSignalPaths) {
        for (const path of s.signalPaths) {
          if (path.points.length < 2) continue;
          const ptsPx = path.points.map(toPx);
          const color =
            path.kind === "direct"
              ? "#55D9E8"
              : path.kind === "reflected"
                ? "#568DFF"
                : "#E57D78";

          ctx.save();
          ctx.strokeStyle = color;
          ctx.lineWidth = path.kind === "direct" ? 2.1 : 1.7;
          ctx.globalAlpha = path.kind === "obstructed" ? 0.58 : 0.78;
          if (path.kind === "obstructed") ctx.setLineDash([5, 5]);
          ctx.beginPath();
          ptsPx.forEach(([px, py], i) => {
            if (i === 0) ctx.moveTo(px, py);
            else ctx.lineTo(px, py);
          });
          ctx.stroke();
          ctx.restore();

          // Traveling pulse packet
          if (!reducedMotionRef.current) {
            const pulseU = (wallSec * (path.kind === "direct" ? 0.65 : 0.5)) % 1;
            const totalSegs = ptsPx.length - 1;
            const segF = pulseU * totalSegs;
            const segIdx = Math.min(totalSegs - 1, Math.floor(segF));
            const localU = segF - segIdx;
            const px =
              ptsPx[segIdx][0] + (ptsPx[segIdx + 1][0] - ptsPx[segIdx][0]) * localU;
            const py =
              ptsPx[segIdx][1] + (ptsPx[segIdx + 1][1] - ptsPx[segIdx][1]) * localU;

            ctx.fillStyle = color;
            ctx.beginPath();
            ctx.arc(px, py, 3.2, 0, Math.PI * 2);
            ctx.fill();
          }

          // Bounce or Obstruction marker
          if (path.obstructionPoint) {
            const [ox, oy] = toPx(path.obstructionPoint);
            ctx.strokeStyle = "#E57D78";
            ctx.lineWidth = 2;
            ctx.beginPath();
            ctx.moveTo(ox - 4, oy - 4);
            ctx.lineTo(ox + 4, oy + 4);
            ctx.moveTo(ox + 4, oy - 4);
            ctx.lineTo(ox - 4, oy + 4);
            ctx.stroke();
          } else if (path.bouncePoint && path.points.length >= 3) {
            const [bx, by] = toPx(path.bouncePoint);
            ctx.fillStyle = "#568DFF";
            ctx.beginPath();
            ctx.arc(bx, by, 3.8, 0, Math.PI * 2);
            ctx.fill();
          }
        }
      }

      // Drone Trail & Predicted Trajectory
      if (cfg.showTrajectory && s.drone.trail.length > 1) {
        ctx.strokeStyle = "rgba(146, 154, 155, 0.35)";
        ctx.lineWidth = 1.5;
        ctx.beginPath();
        s.drone.trail.forEach((pt, idx) => {
          const [px, py] = toPx(pt);
          if (idx === 0) ctx.moveTo(px, py);
          else ctx.lineTo(px, py);
        });
        ctx.stroke();

        const predPts = [s.fusedEstimate.position, ...s.drone.predictedTrajectory];
        ctx.save();
        ctx.setLineDash([4, 4]);
        ctx.strokeStyle = "#71E6AE";
        ctx.lineWidth = 1.8;
        ctx.beginPath();
        predPts.forEach((pt, idx) => {
          const [px, py] = toPx(pt);
          if (idx === 0) ctx.moveTo(px, py);
          else ctx.lineTo(px, py);
        });
        ctx.stroke();
        ctx.restore();
      }

      // Multi-sensor observation perspectives
      if (cfg.enableSecondReceiver && s.sensorObservations.length >= 2) {
        const [fx, fy] = toPx(s.fusedEstimate.position);
        s.sensorObservations.forEach((obs, idx) => {
          const [ox, oy] = toPx(obs.estimatedTargetPos);
          const col = idx === 0 ? "#568DFF" : "#E8BB70";
          ctx.strokeStyle = `${col}66`;
          ctx.lineWidth = 1.2;
          ctx.beginPath();
          ctx.moveTo(ox, oy);
          ctx.lineTo(fx, fy);
          ctx.stroke();

          ctx.fillStyle = col;
          ctx.beginPath();
          ctx.arc(ox, oy, 3.6, 0, Math.PI * 2);
          ctx.fill();
        });
      }

      // Fused Track Reticle + Uncertainty Circle
      const [fx, fy] = toPx(s.fusedEstimate.position);
      const trackColor = s.fusedEstimate.confidence >= 0.72 ? "#71E6AE" : "#E8BB70";
      ctx.strokeStyle = trackColor;
      ctx.fillStyle =
        s.fusedEstimate.confidence >= 0.72
          ? "rgba(113, 230, 174, 0.10)"
          : "rgba(232, 187, 112, 0.12)";
      ctx.lineWidth = 1.5;
      ctx.beginPath();
      ctx.arc(fx, fy, Math.max(8, s.fusedEstimate.uncertaintyRadiusM * scale), 0, Math.PI * 2);
      ctx.fill();
      ctx.stroke();

      // Actual Drone Position
      const [dx, dy] = toPx(s.drone.position);
      ctx.fillStyle = "#F1F2EF";
      ctx.beginPath();
      ctx.arc(dx, dy, 4.5, 0, Math.PI * 2);
      ctx.fill();

      // Label Tracked
      ctx.font = '600 10px "Geist Mono", monospace';
      ctx.fillStyle = trackColor;
      ctx.fillText(s.telemetry.stale ? "TELEMETRY STALE" : s.telemetry.trackingStatus, fx + 12, fy - 10);

      // Render additional active fused tracks (index >= 1) in multi-target scenarios
      const extraTracks = (s.orchestration?.tracks ?? []).slice(1);
      extraTracks.forEach((trk) => {
        const tPos = munichToScene(trk.position_m);
        const [tx2, ty2] = toPx(tPos);
        const tColor =
          trk.status === "CONFIRMED"
            ? "#55D9E8"
            : trk.status === "TENTATIVE"
              ? "#E8BB70"
              : "#E57D78";
        ctx.save();
        ctx.strokeStyle = tColor;
        ctx.fillStyle = `${tColor}1A`;
        ctx.lineWidth = 1.3;
        if (trk.status === "LOST" || trk.status === "TENTATIVE") ctx.setLineDash([3, 3]);
        ctx.beginPath();
        ctx.arc(tx2, ty2, Math.max(6, trk.position_uncertainty_m * 0.65 * scale), 0, Math.PI * 2);
        ctx.fill();
        ctx.stroke();
        ctx.setLineDash([]);
        ctx.fillStyle = tColor;
        ctx.beginPath();
        ctx.arc(tx2, ty2, 3.6, 0, Math.PI * 2);
        ctx.fill();
        ctx.font = '600 9px "Geist Mono", monospace';
        ctx.fillText(`${trk.track_id} (${trk.status})`, tx2 + 9, ty2 - 6);
        ctx.restore();
      });

      // Transmitter & Receiver Nodes
      const drawNode = (pos: Vec3, label: string, color: string, yOffset = 0) => {
        const [nx, ny] = toPx(pos);
        ctx.fillStyle = color;
        ctx.beginPath();
        ctx.arc(nx, ny, 5.5, 0, Math.PI * 2);
        ctx.fill();
        ctx.strokeStyle = `${color}55`;
        ctx.lineWidth = 5;
        ctx.beginPath();
        ctx.arc(nx, ny, 9.5, 0, Math.PI * 2);
        ctx.stroke();

        ctx.save();
        ctx.font = '600 10px "Geist Mono", monospace';
        ctx.fillStyle = color;
        if (pos[0] > 15) {
          ctx.textAlign = "right";
          ctx.fillText(label, nx - 13, ny + 3 + yOffset);
        } else {
          ctx.textAlign = "left";
          ctx.fillText(label, nx + 13, ny + 3 + yOffset);
        }
        ctx.restore();
      };

      const txRxDist = Math.hypot(
        s.transmitter.position[0] - s.receivers[0].position[0],
        s.transmitter.position[2] - s.receivers[0].position[2]
      );
      drawNode(s.transmitter.position, "TRANSMITTER", "#55D9E8", txRxDist < 2 ? -7 : 0);
      drawNode(s.receivers[0].position, "RECEIVER", "#568DFF", txRxDist < 2 ? 9 : 0);
      if (s.receivers[1]?.active) {
        drawNode(
          s.receivers[1].position,
          s.orchestration?.servingGnb === "gNB_backup" ? "gNB_backup · SERVING" : "gNB_backup",
          s.orchestration?.servingGnb === "gNB_backup" ? "#55D9E8" : "#71E6AE"
        );
      }

      if (s.multiNetwork?.available) {
        const eastGnb = s.multiNetwork.gnbs.find((g) => g.gnb_id === "gNB_east");
        if (eastGnb) {
          drawNode(
            eastGnb.position,
            `gNB_east (${eastGnb.health})`,
            eastGnb.health === "OUTAGE" ? "#E57D78" : eastGnb.health === "DEGRADED" ? "#E8BB70" : "#8AD879"
          );
        }
        if (extraTracks.length === 0) {
          s.multiNetwork.drones
            .filter((d) => d.entity_id !== "UAV_01")
            .forEach((md) => {
              const [mx, my] = toPx(md.position);
              const mColor = md.geomLos ? "#55D9E8" : "#E8BB70";
              const gnb = s.multiNetwork!.gnbs.find((g) => g.gnb_id === md.servingGnbId);
              if (gnb && cfg.showSignalPaths) {
                const [gx, gy] = toPx(gnb.position);
                ctx.save();
                ctx.strokeStyle = `${mColor}66`;
                ctx.setLineDash([4, 4]);
                ctx.lineWidth = 1.2;
                ctx.beginPath();
                ctx.moveTo(gx, gy);
                ctx.lineTo(mx, my);
                ctx.stroke();
                ctx.restore();
              }
              ctx.fillStyle = mColor;
              ctx.beginPath();
              ctx.arc(mx, my, 4, 0, Math.PI * 2);
              ctx.fill();
              ctx.font = '600 9px "Geist Mono", monospace';
              ctx.fillText(`${md.entity_id} · ${md.servingGnbId}`, mx + 8, my - 5);
            });
        }
      }
    };

    draw();

    const handleClick = (e: MouseEvent) => {
      const rect = canvas.getBoundingClientRect();
      const mx = e.clientX - rect.left;
      const my = e.clientY - rect.top;
      const { toPx } = getTransform(rect.width, rect.height);
      const s = stateRef.current;

      const distPx = (pt: Vec3) => {
        const [px, py] = toPx(pt);
        return Math.hypot(mx - px, my - py);
      };

      if (distPx(s.transmitter.position) < 26) onSelectConcept("direct");
      else if (distPx(s.drone.position) < 30 || distPx(s.fusedEstimate.position) < 30)
        onSelectConcept(configRef.current.enableSecondReceiver ? "fusion" : "tracking");
      else if (s.receivers[1]?.active && distPx(s.receivers[1].position) < 26)
        onSelectConcept("fusion");
      else if (distPx(s.receivers[0].position) < 26) onSelectConcept("reflected");
      else if (s.signalPaths.some((p) => p.obstructionPoint && distPx(p.obstructionPoint) < 26))
        onSelectConcept("obstruction");
    };

    canvas.addEventListener("click", handleClick);
    return () => {
      cancelAnimationFrame(animId);
      canvas.removeEventListener("click", handleClick);
    };
  }, [onSelectConcept]);

  return (
    <div
      ref={containerRef}
      className="sim-viewport"
      role="region"
      aria-label="Interactive 2D top-down wireless sensing simulation"
    >
      <canvas
        ref={canvasRef}
        style={{ width: "100%", height: "100%", display: "block", cursor: "crosshair" }}
      />
    </div>
  );
};
