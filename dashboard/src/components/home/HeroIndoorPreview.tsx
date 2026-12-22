import { useEffect, useState } from "react";

/**
 * Explicitly illustrative 2D SVG diagram introducing Indoor Wi-Fi CSI Sensing & Adaptation.
 * Not presented as live backend telemetry or physical hardware measurement.
 */
export function HeroIndoorPreview() {
  const [phase, setPhase] = useState(0);

  useEffect(() => {
    const id = window.setInterval(() => {
      setPhase((p) => (p + 1) % 120);
    }, 65);
    return () => window.clearInterval(id);
  }, []);

  const t = phase / 119;
  const personX = 115 + Math.sin(t * Math.PI * 2) * 85 + 75;
  const personY = 128 + Math.cos(t * Math.PI * 2) * 32;
  const blockingDirect = Math.abs(personX - 235) < 42 && Math.abs(personY - 122) < 28;

  // Stylized CSI ripple amplitude wave (purely illustrative)
  const pts: string[] = [];
  for (let i = 0; i <= 28; i++) {
    const x = 315 + i * 5;
    const amp = blockingDirect ? 12 : 4;
    const y = 230 + Math.sin(i * 0.65 + phase * 0.28) * amp * Math.sin((i / 28) * Math.PI);
    pts.push(`${x.toFixed(1)},${y.toFixed(1)}`);
  }

  return (
    <div
      className="eng-card"
      style={{
        padding: 12,
        background: "#090d14",
        borderColor: "rgba(16, 185, 129, 0.3)",
      }}
    >
      <div className="eng-card-header" style={{ marginBottom: 8 }}>
        <span>INDOOR FLOOR PLAN · ILLUSTRATIVE</span>
        <span className="badge badge-domain-indoor">CONCEPT PREVIEW</span>
      </div>

      <svg
        viewBox="0 0 480 260"
        style={{ width: "100%", height: "auto", display: "block", background: "#060b0f", borderRadius: 4 }}
        role="img"
        aria-label="Illustrative 2D indoor office diagram showing Wi-Fi access points, furniture, moving person, direct and reflected signal paths, and CSI disturbance waveform"
      >
        {/* Subtle room floor grid */}
        <defs>
          <pattern id="indoor-hero-grid" width="24" height="24" patternUnits="userSpaceOnUse">
            <path d="M 24 0 L 0 0 0 24" fill="none" stroke="#122126" strokeWidth="1" />
          </pattern>
        </defs>
        <rect x="24" y="20" width="432" height="190" fill="url(#indoor-hero-grid)" stroke="#2e4a52" strokeWidth="3" />

        {/* Desk & Partition */}
        <rect x="160" y="156" width="90" height="32" rx="2" fill="#132028" stroke="#36535e" strokeWidth="1.2" />
        <text x="205" y="176" textAnchor="middle" fill="#64748b" fontSize="8.5" fontFamily="var(--font-mono)">
          DESK
        </text>
        <rect x="305" y="24" width="8" height="72" fill="#1a343b" stroke="#22d3ee" strokeWidth="0.9" strokeOpacity="0.6" />
        <text x="320" y="64" fill="#64748b" fontSize="8" fontFamily="var(--font-mono)">
          GLASS
        </text>

        {/* Direct path AP_WEST -> CLIENT */}
        <line
          x1="54"
          y1="115"
          x2="412"
          y2="132"
          stroke={blockingDirect ? "#ef4444" : "#22d3ee"}
          strokeWidth={blockingDirect ? 1.8 : 2}
          strokeDasharray={blockingDirect ? "5 4" : undefined}
        />

        {/* Supported specular reflected path via North wall */}
        <polyline
          points="54,115 225,20 412,132"
          fill="none"
          stroke={blockingDirect ? "#10b981" : "#34d399"}
          strokeWidth={blockingDirect ? 2.4 : 1.2}
          strokeOpacity={blockingDirect ? 0.95 : 0.4}
          strokeDasharray={blockingDirect ? undefined : "4 4"}
        />

        {/* Wi-Fi AP_WEST */}
        <g transform="translate(54, 115)">
          <circle r="16" fill="rgba(16, 185, 129, 0.08)" stroke="rgba(16, 185, 129, 0.35)" />
          <rect x="-7" y="-7" width="14" height="14" rx="3" fill="#0d1b1e" stroke="#10b981" strokeWidth="1.6" />
          <text x="0" y="27" textAnchor="middle" fill="#94a3b8" fontSize="8.5" fontFamily="var(--font-mono)">
            AP_WEST
          </text>
        </g>

        {/* Backup AP_NORTH */}
        <g transform="translate(225, 36)">
          <circle r="11" fill="rgba(34, 211, 238, 0.08)" stroke="rgba(34, 211, 238, 0.35)" />
          <rect x="-6" y="-6" width="12" height="12" rx="2" fill="#0c1922" stroke="#22d3ee" strokeWidth="1.4" />
          <text x="0" y="22" textAnchor="middle" fill="#94a3b8" fontSize="8" fontFamily="var(--font-mono)">
            AP_NORTH
          </text>
        </g>

        {/* Client Device */}
        <g transform="translate(412, 132)">
          <circle r="9" fill="#0e1622" stroke="#60a5fa" strokeWidth="1.6" />
          <circle r="3" fill="#60a5fa" />
          <text x="0" y="22" textAnchor="middle" fill="#94a3b8" fontSize="8.5" fontFamily="var(--font-mono)">
            CLIENT
          </text>
        </g>

        {/* Moving Person */}
        <g transform={`translate(${personX}, ${personY})`}>
          <circle
            r="16"
            fill={blockingDirect ? "rgba(239, 68, 68, 0.14)" : "rgba(245, 158, 11, 0.12)"}
            stroke={blockingDirect ? "#ef4444" : "#f59e0b"}
            strokeWidth="1.2"
            strokeDasharray="3 2"
          />
          <circle r="6" fill={blockingDirect ? "#ef4444" : "#f59e0b"} />
          <rect x="-22" y="18" width="44" height="12" rx="2" fill="rgba(6,11,15,0.88)" stroke="rgba(148,163,184,0.22)" strokeWidth="0.6" />
          <text x="0" y="27" textAnchor="middle" fill="#e2e8f0" fontSize="7.5" fontFamily="var(--font-mono)">
            PERSON
          </text>
        </g>

        {/* Bottom CSI Mini-Strip */}
        <rect x="24" y="218" width="280" height="28" rx="3" fill="#0b1117" stroke="#1f2d3a" />
        <text x="34" y="236" fill={blockingDirect ? "#fbbf24" : "#34d399"} fontSize="9.5" fontFamily="var(--font-mono)">
          {blockingDirect
            ? "CSI DISTURBANCE · SWITCHING TO REFLECTED PATH"
            : "5 GHZ CSI NOMINAL · TRACKING MOVEMENT"}
        </text>
        <rect x="310" y="218" width="146" height="28" rx="3" fill="#0b1117" stroke="#1f2d3a" />
        <polyline points={pts.join(" ")} fill="none" stroke={blockingDirect ? "#fbbf24" : "#10b981"} strokeWidth="1.6" />
      </svg>
    </div>
  );
}
