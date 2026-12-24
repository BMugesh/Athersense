import type { IndoorClientLink, IndoorStateResponse } from "../../types/indoor";

interface IndoorRoomCanvasProps {
  state: IndoorStateResponse;
  selectedClientId: string;
  onSelectClient: (clientId: string) => void;
  showCoverage: boolean;
  showReflections: boolean;
  showGroundTruthActors: boolean;
  showDetections: boolean;
}

const MATERIAL_STYLE: Record<string, { fill: string; stroke: string; label: string }> = {
  wood: { fill: "rgba(180, 120, 62, 0.25)", stroke: "#b4783e", label: "Wood" },
  glass: { fill: "rgba(56, 189, 248, 0.16)", stroke: "#38bdf8", label: "Glass" },
  concrete: { fill: "rgba(100, 116, 139, 0.36)", stroke: "#94a3b8", label: "Concrete" },
  metal_rack: { fill: "rgba(244, 114, 182, 0.16)", stroke: "#9ca3af", label: "Metal Rack" },
  drywall: { fill: "rgba(71, 85, 105, 0.3)", stroke: "#64748b", label: "Drywall" },
};

function snrToHeatColor(snrDb: number): string {
  // Maps ~15 dB (weak) -> ~65 dB (strong) to subtle dark-teal/emerald/amber heatmap
  const norm = Math.max(0, Math.min(1, (snrDb - 20) / 42));
  if (norm < 0.33) {
    const a = 0.08 + (1 - norm / 0.33) * 0.16;
    return `rgba(239, 68, 68, ${a.toFixed(2)})`;
  }
  if (norm < 0.66) {
    return `rgba(245, 158, 11, ${(0.08 + (0.66 - norm) * 0.16).toFixed(2)})`;
  }
  return `rgba(16, 185, 129, ${(0.07 + ((norm - 0.66) / 0.34) * 0.17).toFixed(2)})`;
}

export function IndoorRoomCanvas({
  state,
  selectedClientId,
  onSelectClient,
  showCoverage,
  showReflections,
  showGroundTruthActors,
  showDetections,
}: IndoorRoomCanvasProps) {
  const { layout, coverage_grid: grid, tracks, sensor_detections: dets, links } = state;
  const pad = 42;
  const scale = Math.min(720 / Math.max(layout.width_m, 1), 430 / Math.max(layout.depth_m, 1));
  const roomW = layout.width_m * scale;
  const roomH = layout.depth_m * scale;
  const vbW = roomW + pad * 2;
  const vbH = roomH + pad * 2;

  // Room coordinate (0,0) = bottom-left -> SVG y inverted so North is top
  const toX = (x: number) => pad + x * scale;
  const toY = (y: number) => pad + (layout.depth_m - y) * scale;

  const selectedLink: IndoorClientLink | undefined =
    links.find((l) => l.client_id === selectedClientId) ?? links[0];

  const wallStroke =
    layout.wall_material === "concrete"
      ? "#64748b"
      : layout.wall_material === "glass"
        ? "#38bdf8"
        : "#475569";

  return (
    <svg
      viewBox={`0 0 ${vbW.toFixed(1)} ${vbH.toFixed(1)}`}
      style={{ width: "100%", height: "100%", maxHeight: 510, display: "block" }}
      role="img"
      aria-label={`2D indoor room visualization for ${layout.layout_id}`}
    >
      <defs>
        <pattern id="indoor-floor-grid" width={scale} height={scale} patternUnits="userSpaceOnUse">
          <path
            d={`M ${scale} 0 L 0 0 0 ${scale}`}
            fill="none"
            stroke="rgba(148,163,184,0.07)"
            strokeWidth="1"
          />
        </pattern>
      </defs>

      {/* Outer backdrop */}
      <rect x="0" y="0" width={vbW} height={vbH} fill="#070b10" />

      {/* Room floor */}
      <rect x={pad} y={pad} width={roomW} height={roomH} fill="#0b1118" />

      {/* Optional physics-based signal coverage heatmap */}
      {showCoverage &&
        grid?.values_snr_db?.map((row, rIdx) => {
          const cellW = roomW / grid.cols;
          const cellH = roomH / grid.rows;
          // rIdx=0 corresponds to low y (bottom of room)
          const cy = pad + (grid.rows - 1 - rIdx) * cellH;
          return row.map((snrVal, cIdx) => (
            <rect
              key={`${rIdx}-${cIdx}`}
              x={pad + cIdx * cellW}
              y={cy}
              width={cellW + 0.5}
              height={cellH + 0.5}
              fill={snrToHeatColor(snrVal)}
            />
          ));
        })}

      {/* 1-meter floor grid */}
      <rect x={pad} y={pad} width={roomW} height={roomH} fill="url(#indoor-floor-grid)" />

      {/* Walls */}
      <rect
        x={pad}
        y={pad}
        width={roomW}
        height={roomH}
        fill="none"
        stroke={wallStroke}
        strokeWidth="4"
      />

      {/* Axis dimension labels */}
      <text
        x={pad + roomW / 2}
        y={vbH - 12}
        textAnchor="middle"
        fill="#64748b"
        fontSize="10"
        fontFamily="var(--font-mono)"
      >
        {layout.width_m.toFixed(1)} m · Wall: {layout.wall_material.toUpperCase()}
      </text>
      <text
        x={14}
        y={pad + roomH / 2}
        textAnchor="middle"
        fill="#64748b"
        fontSize="10"
        fontFamily="var(--font-mono)"
        transform={`rotate(-90 14 ${pad + roomH / 2})`}
      >
        {layout.depth_m.toFixed(1)} m
      </text>
      <text
        x={pad + roomW / 2}
        y={pad - 12}
        textAnchor="middle"
        fill="#94a3b8"
        fontSize="10"
        fontFamily="var(--font-mono)"
      >
        {layout.layout_id} ({layout.is_heldout_layout ? "HELD-OUT EVALUATION LAYOUT" : "TRAINING / IN-DOMAIN LAYOUT"})
      </text>

      {/* Obstacles / Furniture */}
      {layout.obstacles.map((ob) => {
        const ms = MATERIAL_STYLE[ob.material] ?? MATERIAL_STYLE.drywall;
        const x = toX(ob.x_min);
        const y = toY(ob.y_max);
        const w = (ob.x_max - ob.x_min) * scale;
        const h = (ob.y_max - ob.y_min) * scale;
        return (
          <g key={ob.obstacle_id}>
            <rect x={x} y={y} width={w} height={h} fill={ms.fill} stroke={ms.stroke} strokeWidth="1.5" rx="2" />
            {w > 34 && h > 20 && (
              <text
                x={x + w / 2}
                y={y + h / 2 - 2}
                textAnchor="middle"
                fill="#cbd5e1"
                fontSize="8.5"
                fontFamily="var(--font-mono)"
              >
                {ob.obstacle_id}
              </text>
            )}
            {w > 46 && h > 30 && (
              <text
                x={x + w / 2}
                y={y + h / 2 + 9}
                textAnchor="middle"
                fill="#94a3b8"
                fontSize="7.5"
                fontFamily="var(--font-mono)"
              >
                {ms.label} (-{ob.penetration_loss_db} dB)
              </text>
            )}
          </g>
        );
      })}

      {/* All client links — background non-selected links subtle, selected link rich */}
      {links.map((lk) => {
        const isSel = selectedLink?.client_id === lk.client_id;
        const directPath = lk.serving_paths.find((p) => p.path_type === "DIRECT") ?? lk.serving_paths[0];
        if (!directPath) return null;
        const riskHigh = lk.risk_forecast.obstructed_prob >= 0.45;
        const disturbed = lk.disturbance.disturbance_detected;
        const directColor = !directPath.los_clear
          ? "#ef4444"
          : riskHigh
            ? "#f59e0b"
            : isSel
              ? "#22d3ee"
              : "rgba(34, 211, 238, 0.35)";

        return (
          <g key={`link-${lk.client_id}`}>
            {/* Risk corridor highlight for selected obstructed link */}
            {isSel && riskHigh && directPath.segments[0] && (
              <line
                x1={toX(directPath.segments[0][0][0])}
                y1={toY(directPath.segments[0][0][1])}
                x2={toX(directPath.segments[0][1][0])}
                y2={toY(directPath.segments[0][1][1])}
                stroke="rgba(245, 158, 11, 0.22)"
                strokeWidth="16"
                strokeLinecap="round"
              />
            )}

            {/* Reflected specular wall paths (only if enabled & strictly from backend segments) */}
            {isSel &&
              showReflections &&
              lk.serving_paths
                .filter((p) => p.path_type !== "DIRECT")
                .map((rp) => {
                  const isActiveRefl = lk.serving_path_type === rp.path_type;
                  const pts = [
                    rp.segments[0][0],
                    ...rp.segments.map((seg) => seg[1]),
                  ]
                    .map(([px, py]) => `${toX(px).toFixed(1)},${toY(py).toFixed(1)}`)
                    .join(" ");
                  return (
                    <g key={`${lk.client_id}-${rp.path_type}`}>
                      <polyline
                        points={pts}
                        fill="none"
                        stroke={isActiveRefl ? "#10b981" : rp.los_clear ? "rgba(52,211,153,0.42)" : "rgba(148,163,184,0.22)"}
                        strokeWidth={isActiveRefl ? 2.4 : 1.15}
                        strokeDasharray={isActiveRefl ? undefined : "4 4"}
                      />
                      {rp.reflection_point_m && (isActiveRefl || rp.los_clear) && (
                        <circle
                          cx={toX(rp.reflection_point_m[0])}
                          cy={toY(rp.reflection_point_m[1])}
                          r={isActiveRefl ? 4 : 2.5}
                          fill={isActiveRefl ? "#10b981" : "#34d399"}
                          opacity={isActiveRefl ? 1 : 0.7}
                        />
                      )}
                    </g>
                  );
                })}

            {/* Direct ray segment */}
            {directPath.segments[0] && (
              <line
                x1={toX(directPath.segments[0][0][0])}
                y1={toY(directPath.segments[0][0][1])}
                x2={toX(directPath.segments[0][1][0])}
                y2={toY(directPath.segments[0][1][1])}
                stroke={directColor}
                strokeWidth={isSel ? (disturbed ? 2.6 : 2.1) : 1.2}
                strokeDasharray={!directPath.los_clear ? "6 4" : undefined}
              />
            )}

            {/* CSI disturbance ripple around disturbed link midpoint */}
            {disturbed && directPath.segments[0] && (
              <circle
                cx={(toX(directPath.segments[0][0][0]) + toX(directPath.segments[0][1][0])) / 2}
                cy={(toY(directPath.segments[0][0][1]) + toY(directPath.segments[0][1][1])) / 2}
                r={isSel ? 13 : 8}
                fill="none"
                stroke="#f59e0b"
                strokeWidth="1.2"
                strokeDasharray="3 2"
                opacity="0.8"
              />
            )}

            {/* Proposed alternative path (only when backend proposed a switch) */}
            {isSel &&
              (lk.decision.proposed_ap_id !== lk.prev_ap_id ||
                lk.decision.proposed_beam_idx !== lk.prev_beam_idx) &&
              lk.proposed_path?.segments?.length > 0 && (
                <polyline
                  points={[
                    lk.proposed_path.segments[0][0],
                    ...lk.proposed_path.segments.map((seg) => seg[1]),
                  ]
                    .map(([px, py]) => `${toX(px).toFixed(1)},${toY(py).toFixed(1)}`)
                    .join(" ")}
                  fill="none"
                  stroke={lk.decision.safety_approved ? "#10b981" : "#c4b5fd"}
                  strokeWidth="2.2"
                  strokeDasharray="6 3"
                />
              )}
          </g>
        );
      })}

      {/* Active directional beam cone for AP serving selected client */}
      {selectedLink && (() => {
        const ap = layout.access_points.find((a) => a.ap_id === selectedLink.serving_ap_id);
        if (!ap) return null;
        const steerAngle = -Math.PI + (2 * Math.PI * selectedLink.serving_beam_idx) / Math.max(1, ap.num_beams);
        const halfWidth = Math.PI / Math.max(ap.num_beams, 2);
        const lenPx = scale * 2.2;
        const cx = toX(ap.position_m[0]);
        const cy = toY(ap.position_m[1]);
        const x1 = cx + Math.cos(steerAngle - halfWidth) * lenPx;
        const y1 = cy - Math.sin(steerAngle - halfWidth) * lenPx;
        const x2 = cx + Math.cos(steerAngle + halfWidth) * lenPx;
        const y2 = cy - Math.sin(steerAngle + halfWidth) * lenPx;
        return (
          <path
            d={`M ${cx} ${cy} L ${x1} ${y1} A ${lenPx} ${lenPx} 0 0 0 ${x2} ${y2} Z`}
            fill="rgba(16, 185, 129, 0.14)"
            stroke="rgba(16, 185, 129, 0.45)"
            strokeWidth="1"
          />
        );
      })()}

      {/* Raw Sensor Detections (including clutter) */}
      {showDetections &&
        dets.map((d, i) => (
          <circle
            key={`det-${i}`}
            cx={toX(d.position_m[0])}
            cy={toY(d.position_m[1])}
            r="3.2"
            fill={d.is_clutter ? "#f43f5e" : "#38bdf8"}
            opacity="0.7"
          />
        ))}

      {/* Isolated Ground-Truth Human Actors */}
      {showGroundTruthActors &&
        state.isolated_ground_truth_actors.map((a) => (
          <g key={a.actor_id}>
            <circle
              cx={toX(a.position_m[0])}
              cy={toY(a.position_m[1])}
              r={Math.max(8, a.body_radius_m * scale)}
              fill="rgba(245, 158, 11, 0.22)"
              stroke="#f59e0b"
              strokeWidth="1.6"
            />
            <circle cx={toX(a.position_m[0])} cy={toY(a.position_m[1])} r="3.5" fill="#fbbf24" />
            <text
              x={toX(a.position_m[0])}
              y={toY(a.position_m[1]) - Math.max(12, a.body_radius_m * scale + 5)}
              textAnchor="middle"
              fill="#fde68a"
              stroke="#070b10"
              strokeWidth="3"
              paintOrder="stroke"
              fontSize="8.5"
              fontFamily="var(--font-mono)"
            >
              {a.actor_id} (GT)
            </text>
          </g>
        ))}

      {/* EKF Tracked Entities + Uncertainty Rings + Velocity Arrows */}
      {tracks.map((tr) => {
        const tx = toX(tr.position_m[0]);
        const ty = toY(tr.position_m[1]);
        const rStd = Math.max(6, Math.min(48, tr.position_std_m * scale));
        const col =
          tr.lifecycle_state === "CONFIRMED"
            ? "#22d3ee"
            : tr.lifecycle_state === "COASTING"
              ? "#c4b5fd"
              : "#94a3b8";
        // Predicted position at active horizon_s
        const predX = toX(tr.position_m[0] + tr.velocity_mps[0] * state.horizon_s);
        const predY = toY(tr.position_m[1] + tr.velocity_mps[1] * state.horizon_s);
        const speed = Math.hypot(tr.velocity_mps[0], tr.velocity_mps[1]);
        return (
          <g key={tr.track_id}>
            <circle
              cx={tx}
              cy={ty}
              r={rStd}
              fill="rgba(34, 211, 238, 0.06)"
              stroke={col}
              strokeWidth="1.1"
              strokeDasharray="3 2"
            />
            <rect x={tx - 3.5} y={ty - 3.5} width="7" height="7" fill="none" stroke={col} strokeWidth="1.5" />
            {speed > 0.15 && (
              <>
                <line x1={tx} y1={ty} x2={predX} y2={predY} stroke={col} strokeWidth="1.4" strokeDasharray="3 2" />
                <circle cx={predX} cy={predY} r="2.8" fill={col} opacity="0.85" />
              </>
            )}
            <text
              x={tx}
              y={ty + rStd + 12}
              textAnchor="middle"
              fill={col}
              stroke="#070b10"
              strokeWidth="3"
              paintOrder="stroke"
              fontSize="8.5"
              fontFamily="var(--font-mono)"
            >
              {tr.track_id} ({tr.lifecycle_state[0]})
            </text>
          </g>
        );
      })}

      {/* Wi-Fi Access Points */}
      {layout.access_points.map((ap) => {
        const ax = toX(ap.position_m[0]);
        const ay = toY(ap.position_m[1]);
        const load = state.ap_loads[ap.ap_id] ?? 0;
        const isServingSel = selectedLink?.serving_ap_id === ap.ap_id;
        return (
          <g key={ap.ap_id} transform={`translate(${ax}, ${ay})`}>
            <circle
              r={isServingSel ? 17 : 13}
              fill={isServingSel ? "rgba(16, 185, 129, 0.14)" : "rgba(16, 185, 129, 0.06)"}
              stroke={isServingSel ? "#10b981" : "rgba(16, 185, 129, 0.45)"}
              strokeWidth={isServingSel ? 1.8 : 1.1}
            />
            <rect x="-7" y="-7" width="14" height="14" rx="3" fill="#0d1e1c" stroke="#10b981" strokeWidth="1.6" />
            <circle r="2.4" fill="#34d399" />
            <text
              x="0"
              y="26"
              textAnchor="middle"
              fill="#e2e8f0"
              fontSize="9"
              fontWeight="600"
              fontFamily="var(--font-mono)"
            >
              {ap.ap_id}
            </text>
            <text
              x="0"
              y="36"
              textAnchor="middle"
              fill="#94a3b8"
              fontSize="7.5"
              fontFamily="var(--font-mono)"
            >
              {load}/{ap.max_devices} dev
            </text>
          </g>
        );
      })}

      {/* Client Devices (clickable) */}
      {links.map((lk) => {
        const cx = toX(lk.client_position_m[0]);
        const cy = toY(lk.client_position_m[1]);
        const isSel = selectedLink?.client_id === lk.client_id;
        return (
          <g
            key={lk.client_id}
            transform={`translate(${cx}, ${cy})`}
            style={{ cursor: "pointer" }}
            onClick={() => onSelectClient(lk.client_id)}
          >
            {isSel && (
              <circle r="15" fill="none" stroke="#22d3ee" strokeWidth="1.4" strokeDasharray="3 2" />
            )}
            <circle r="8.5" fill="#0f172a" stroke={isSel ? "#22d3ee" : "#60a5fa"} strokeWidth="1.8" />
            <circle r="3" fill={isSel ? "#22d3ee" : "#60a5fa"} />
            <text
              x="0"
              y="-13"
              textAnchor="middle"
              fill={isSel ? "#e0f2fe" : "#cbd5e1"}
              fontSize="8.8"
              fontWeight={isSel ? "700" : "500"}
              fontFamily="var(--font-mono)"
            >
              {lk.client_id}
            </text>
          </g>
        );
      })}
    </svg>
  );
}
