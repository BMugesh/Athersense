import { useEffect, useState } from "react";

/**
 * Explicitly illustrative 2D SVG diagram introducing the AetherSense handover concept.
 * Not presented as live backend telemetry.
 */
export function Hero2DNetworkPreview() {
  const [phase, setPhase] = useState(0);

  useEffect(() => {
    const id = window.setInterval(() => {
      setPhase((p) => (p + 1) % 120);
    }, 60);
    return () => window.clearInterval(id);
  }, []);

  const t = phase / 119;
  const uavX = 95 + t * 290;
  const uavY = 128 - Math.sin(t * Math.PI) * 28;
  const obstructed = uavX >= 205 && uavX <= 305;
  const rerouted = uavX >= 220;

  return (
    <div
      className="eng-card"
      style={{
        padding: 14,
        background: "#090d14",
        borderColor: "var(--border-strong)",
      }}
    >
      <div className="eng-card-header" style={{ marginBottom: 8 }}>
        <span>2D CONCEPTUAL DIAGRAM · ILLUSTRATIVE ANIMATION</span>
        <span className="badge badge-violet">NON-LIVE PREVIEW</span>
      </div>

      <svg
        viewBox="0 0 480 260"
        style={{ width: "100%", height: "auto", display: "block", background: "#06090f", borderRadius: 4 }}
        role="img"
        aria-label="Illustrative 2D network diagram showing UAVs, ground stations, obstacles, degrading link, and alternative handover route"
      >
        <defs>
          <pattern id="hero-grid" width="24" height="24" patternUnits="userSpaceOnUse">
            <path d="M 24 0 L 0 0 0 24" fill="none" stroke="#131d2b" strokeWidth="1" />
          </pattern>
        </defs>
        <rect width="480" height="260" fill="url(#hero-grid)" />

        {/* Munich-style building obstacles */}
        <rect x="180" y="148" width="110" height="58" fill="#131c28" stroke="#2d3f57" strokeWidth="1.2" />
        <text x="235" y="180" textAnchor="middle" fill="#64748b" fontSize="9.5" fontFamily="var(--font-mono)">
          OBSTRUCTION
        </text>
        <rect x="332" y="42" width="66" height="44" fill="#131c28" stroke="#2d3f57" strokeWidth="1.2" />
        <rect x="78" y="40" width="54" height="40" fill="#131c28" stroke="#2d3f57" strokeWidth="1.2" />

        {/* Trajectory corridor */}
        <path
          d="M 95 128 Q 240 72 385 128"
          fill="none"
          stroke="#334155"
          strokeDasharray="4 4"
          strokeWidth="1.2"
        />

        {/* Primary gNB (bottom-left) */}
        <g transform="translate(88, 222)">
          <circle r="22" fill="rgba(34, 211, 238, 0.06)" stroke="rgba(34, 211, 238, 0.2)" />
          <polygon points="0,-10 9,7 -9,7" fill="#0e1622" stroke="#22d3ee" strokeWidth="1.6" />
          <text x="0" y="21" textAnchor="middle" fill="#94a3b8" fontSize="9" fontFamily="var(--font-mono)">
            gNB_primary
          </text>
        </g>

        {/* Backup gNB (top-right) */}
        <g transform="translate(410, 198)">
          <circle r="22" fill="rgba(16, 185, 129, 0.06)" stroke="rgba(16, 185, 129, 0.25)" />
          <polygon points="0,-10 9,7 -9,7" fill="#0e1622" stroke="#10b981" strokeWidth="1.6" />
          <text x="0" y="21" textAnchor="middle" fill="#94a3b8" fontSize="9" fontFamily="var(--font-mono)">
            gNB_backup
          </text>
        </g>

        {/* Primary Link (Healthy -> Degrading -> Obstructed) */}
        <line
          x1="88"
          y1="222"
          x2={uavX}
          y2={uavY}
          stroke={obstructed ? "#ef4444" : rerouted ? "#64748b" : "#22d3ee"}
          strokeWidth={obstructed ? 1.8 : 2.1}
          strokeDasharray={obstructed || rerouted ? "5 4" : undefined}
        />

        {/* Selected Alternative Link */}
        {rerouted && (
          <line
            x1="410"
            y1="198"
            x2={uavX}
            y2={uavY}
            stroke="#10b981"
            strokeWidth="2.4"
          />
        )}

        {/* Secondary UAV */}
        <g transform="translate(348, 152)">
          <polygon points="0,-7 6,6 0,3 -6,6" fill="#3b82f6" />
          <line x1="0" y1="0" x2="62" y2="46" stroke="#22d3ee" strokeWidth="1.2" strokeOpacity="0.6" />
          <text x="0" y="-11" textAnchor="middle" fill="#94a3b8" fontSize="8.5" fontFamily="var(--font-mono)">
            UAV_02
          </text>
        </g>

        {/* Lead UAV */}
        <g transform={`translate(${uavX}, ${uavY})`}>
          <circle r="15" fill="none" stroke={rerouted ? "#10b981" : "#22d3ee"} strokeOpacity="0.35" strokeDasharray="3 2" />
          <polygon points="8,0 -6,-6 -3,0 -6,6" fill={rerouted ? "#10b981" : "#22d3ee"} />
          <text x="0" y="-14" textAnchor="middle" fill="#e2e8f0" fontSize="9.5" fontFamily="var(--font-mono)">
            UAV_01
          </text>
        </g>

        {/* Status Callout */}
        <rect x="12" y="10" width="232" height="24" rx="3" fill="rgba(14,19,27,0.9)" stroke="#1e293b" />
        <text x="20" y="26" fill={rerouted ? "#34d399" : obstructed ? "#f87171" : "#22d3ee"} fontSize="10" fontFamily="var(--font-mono)">
          {rerouted
            ? "ALTERNATIVE ROUTE SELECTED: gNB_backup"
            : obstructed
              ? "PRIMARY PATH OBSTRUCTED · HANDOVER"
              : "DIRECT LOS PATH · PREDICTING RISK"}
        </text>
      </svg>
    </div>
  );
}
