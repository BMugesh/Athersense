export function ProblemComparison2D() {
  return (
    <div className="grid-2">
      <div className="eng-card">
        <div className="eng-card-header">
          <span>Conventional Reactive Network</span>
          <span className="badge badge-red">Observe → React → Recover</span>
        </div>
        <svg
          viewBox="0 0 380 155"
          style={{ width: "100%", height: "auto", background: "#06090f", borderRadius: 4, marginBottom: 10 }}
          role="img"
          aria-label="Conventional reactive network diagram showing delayed response after outage"
        >
          <rect x="145" y="45" width="75" height="58" fill="#141d29" stroke="#334155" />
          <text x="182" y="78" textAnchor="middle" fill="#64748b" fontSize="8.5" fontFamily="var(--font-mono)">
            BUILDING
          </text>
          <circle cx="46" cy="122" r="7" fill="#0e1622" stroke="#22d3ee" strokeWidth="1.5" />
          <text x="46" y="142" textAnchor="middle" fill="#94a3b8" fontSize="8.5" fontFamily="var(--font-mono)">
            gNB_1
          </text>
          <line x1="46" y1="122" x2="258" y2="54" stroke="#ef4444" strokeWidth="2" strokeDasharray="4 4" />
          <circle cx="258" cy="54" r="7" fill="#ef4444" />
          <text x="258" y="39" textAnchor="middle" fill="#fca5a5" fontSize="8.5" fontFamily="var(--font-mono)">
            SNR DROP / OUTAGE
          </text>
          <text x="190" y="18" textAnchor="middle" fill="#f87171" fontSize="9.5" fontFamily="var(--font-mono)">
            Reacts only AFTER link collapses
          </text>
        </svg>
        <p style={{ margin: 0, fontSize: 13, color: "var(--text-secondary)" }}>
          Monitors instantaneous RSSI/SNR without geometry awareness or causal lookahead. By the time
          threshold triggers fire, building blockage and multipath attenuation have already caused packet loss or outage.
        </p>
      </div>

      <div className="eng-card">
        <div className="eng-card-header">
          <span>AetherSense Predictive Twin</span>
          <span className="badge badge-cyan">Observe → Fuse → Predict → Optimize → Verify → Adapt</span>
        </div>
        <svg
          viewBox="0 0 380 155"
          style={{ width: "100%", height: "auto", background: "#06090f", borderRadius: 4, marginBottom: 10 }}
          role="img"
          aria-label="AetherSense predictive network diagram showing early handover to backup station"
        >
          <rect x="145" y="45" width="75" height="58" fill="#141d29" stroke="#334155" />
          <text x="182" y="78" textAnchor="middle" fill="#64748b" fontSize="8.5" fontFamily="var(--font-mono)">
            BUILDING
          </text>
          <circle cx="46" cy="122" r="7" fill="#0e1622" stroke="#64748b" strokeWidth="1.5" />
          <text x="46" y="142" textAnchor="middle" fill="#94a3b8" fontSize="8.5" fontFamily="var(--font-mono)">
            gNB_1
          </text>
          <circle cx="332" cy="122" r="7" fill="#0e1622" stroke="#10b981" strokeWidth="1.5" />
          <text x="332" y="142" textAnchor="middle" fill="#94a3b8" fontSize="8.5" fontFamily="var(--font-mono)">
            gNB_2
          </text>
          <line x1="46" y1="122" x2="210" y2="54" stroke="#f59e0b" strokeWidth="1.5" strokeDasharray="3 3" />
          <line x1="332" y1="122" x2="210" y2="54" stroke="#10b981" strokeWidth="2.3" />
          <circle cx="210" cy="54" r="7" fill="#10b981" />
          <text x="210" y="39" textAnchor="middle" fill="#6ee7b7" fontSize="8.5" fontFamily="var(--font-mono)">
            PRE-EMPTIVE HANDOVER
          </text>
          <text x="190" y="18" textAnchor="middle" fill="#22d3ee" fontSize="9.5" fontFamily="var(--font-mono)">
            Fuses tracks, forecasts blockage, validates safety
          </text>
        </svg>
        <p style={{ margin: 0, fontSize: 13, color: "var(--text-secondary)" }}>
          Combines simulated ISAC + GNSS/IMU tracking with 3D Munich visibility geometry and Phase 8.6 causal ML
          to anticipate blockage ~1.0 s ahead, verify safety constraints, and reallocate across gNBs cleanly.
        </p>
      </div>
    </div>
  );
}
