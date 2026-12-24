import type { IndoorCsiFrame, IndoorHistoryPoint } from "../../types/indoor";

interface CsiSubcarrierChartProps {
  frame: IndoorCsiFrame | null;
  mode: "amplitude" | "phase";
}

export function CsiSubcarrierChart({ frame, mode }: CsiSubcarrierChartProps) {
  const w = 320;
  const h = 96;
  const padL = 34;
  const padR = 10;
  const padT = 12;
  const padB = 20;

  if (!frame || frame.is_missing) {
    return (
      <div
        className="eng-card mono"
        style={{ padding: "12px 10px", fontSize: 11, color: "#fbbf24", textAlign: "center" }}
      >
        {frame?.is_missing
          ? "PACKET DROPPED — MISSING SIMULATED CSI FRAME"
          : "No simulated CSI frame loaded."}
      </div>
    );
  }

  const raw = mode === "amplitude" ? frame.amplitudes : frame.phases_rad;
  const vals = raw.filter((v): v is number => v !== null && Number.isFinite(v));
  if (vals.length < 2) {
    return (
      <div className="eng-card mono" style={{ padding: 10, fontSize: 11, color: "var(--text-muted)" }}>
        Insufficient subcarrier samples.
      </div>
    );
  }

  let minV = Math.min(...vals);
  let maxV = Math.max(...vals);
  if (Math.abs(maxV - minV) < 1e-4) {
    minV -= 1;
    maxV += 1;
  }

  const plotW = w - padL - padR;
  const plotH = h - padT - padB;
  const pts = raw
    .map((v, idx) => {
      if (v === null || !Number.isFinite(v)) return null;
      const x = padL + (idx / Math.max(1, raw.length - 1)) * plotW;
      const y = padT + (1 - (v - minV) / (maxV - minV)) * plotH;
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    })
    .filter((s): s is string => s !== null)
    .join(" ");

  const stroke = mode === "amplitude" ? "#10b981" : "#38bdf8";

  return (
    <svg
      viewBox={`0 0 ${w} ${h}`}
      style={{ width: "100%", height: "auto", display: "block", background: "#060b10", borderRadius: 4, border: "1px solid var(--border-subtle)" }}
      role="img"
      aria-label={`Simulated 30-subcarrier CSI ${mode} profile`}
    >
      <line x1={padL} y1={padT} x2={padL} y2={h - padB} stroke="#1f2c3a" strokeWidth="1" />
      <line x1={padL} y1={h - padB} x2={w - padR} y2={h - padB} stroke="#1f2c3a" strokeWidth="1" />
      <polyline points={pts} fill="none" stroke={stroke} strokeWidth="1.8" />
      <text x={padL - 4} y={padT + 6} textAnchor="end" fill="#94a3b8" fontSize="9.5" fontFamily="var(--font-mono)">
        {maxV.toFixed(mode === "amplitude" ? 0 : 1)}
      </text>
      <text x={padL - 4} y={h - padB} textAnchor="end" fill="#94a3b8" fontSize="9.5" fontFamily="var(--font-mono)">
        {minV.toFixed(mode === "amplitude" ? 0 : 1)}
      </text>
      <text x={padL} y={h - 4} fill="#94a3b8" fontSize="9.5" fontFamily="var(--font-mono)">
        Subcarrier 1
      </text>
      <text x={w - padR} y={h - 4} textAnchor="end" fill="#94a3b8" fontSize="9.5" fontFamily="var(--font-mono)">
        {raw.length} · 20 MHz OFDM
      </text>
    </svg>
  );
}

interface IndoorHistoryChartProps {
  history: IndoorHistoryPoint[];
}

export function IndoorHistoryChart({ history }: IndoorHistoryChartProps) {
  const w = 320;
  const h = 104;
  const padL = 34;
  const padR = 10;
  const padT = 12;
  const padB = 20;

  if (history.length < 2) {
    return (
      <div className="eng-card mono" style={{ padding: 10, fontSize: 11, color: "var(--text-muted)" }}>
        Step simulation to accumulate SNR &amp; prediction history.
      </div>
    );
  }

  const allSnr = history
    .flatMap((p) => [p.primary_snr_db, p.predicted_snr_db])
    .filter((v): v is number => v !== null && Number.isFinite(v));

  const minV = allSnr.length ? Math.min(...allSnr) - 2 : 0;
  const maxV = allSnr.length ? Math.max(...allSnr) + 2 : 60;
  const plotW = w - padL - padR;
  const plotH = h - padT - padB;

  const buildLine = (getter: (p: IndoorHistoryPoint) => number | null) =>
    history
      .map((pt, i) => {
        const val = getter(pt);
        if (val === null || !Number.isFinite(val)) return null;
        const x = padL + (i / Math.max(1, history.length - 1)) * plotW;
        const y = padT + (1 - (val - minV) / Math.max(1e-3, maxV - minV)) * plotH;
        return `${x.toFixed(1)},${y.toFixed(1)}`;
      })
      .filter((s): s is string => s !== null)
      .join(" ");

  return (
    <svg
      viewBox={`0 0 ${w} ${h}`}
      style={{ width: "100%", height: "auto", display: "block", background: "#060b10", borderRadius: 4, border: "1px solid var(--border-subtle)" }}
      role="img"
      aria-label="Simulated indoor primary link SNR vs predicted SNR history"
    >
      <line x1={padL} y1={padT} x2={padL} y2={h - padB} stroke="#1f2c3a" strokeWidth="1" />
      <line x1={padL} y1={h - padB} x2={w - padR} y2={h - padB} stroke="#1f2c3a" strokeWidth="1" />
      <polyline points={buildLine((p) => p.primary_snr_db)} fill="none" stroke="#22d3ee" strokeWidth="1.8" />
      <polyline
        points={buildLine((p) => p.predicted_snr_db)}
        fill="none"
        stroke="#c4b5fd"
        strokeWidth="1.5"
        strokeDasharray="4 3"
      />
      <text x={padL - 4} y={padT + 6} textAnchor="end" fill="#94a3b8" fontSize="9.5" fontFamily="var(--font-mono)">
        {maxV.toFixed(0)} dB
      </text>
      <text x={padL - 4} y={h - padB} textAnchor="end" fill="#94a3b8" fontSize="9.5" fontFamily="var(--font-mono)">
        {minV.toFixed(0)} dB
      </text>
      <text x={padL} y={h - 5} fill="#22d3ee" fontSize="8" fontFamily="var(--font-mono)">
        — Current SNR
      </text>
      <text x={padL + 84} y={h - 5} fill="#c4b5fd" fontSize="8" fontFamily="var(--font-mono)">
        -- Predicted SNR
      </text>
    </svg>
  );
}
