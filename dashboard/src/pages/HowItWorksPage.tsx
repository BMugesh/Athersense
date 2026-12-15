import React, { useState } from "react";
import { ArrowRight, ChevronLeft, ChevronRight, RotateCcw } from "lucide-react";
import type { AppRoute } from "../components/layout/Header";
import type { SimulationConfig, SimulationState } from "../simulation/types";

interface HowItWorksPageProps {
  simState: SimulationState;
  config: SimulationConfig;
  backendAvailable: boolean;
  onNavigate: (route: AppRoute) => void;
  onStepBackendTwin: () => void;
}

const STEPS = [
  {
    step: 1,
    name: "STEP 1 — NORMAL COMMUNICATION",
    infoType: "OBSERVED" as const,
    summary: "The device is connected to a nearby base station and exchanging wireless signals.",
    detail:
      "In normal Line-of-Sight (LoS) flight, UAV_01 exchanges high-frequency (28 GHz) signals directly with gNB_primary while monostatic and bistatic sensors observe its position and speed.",
  },
  {
    step: 2,
    name: "STEP 2 — ENVIRONMENTAL OBSTRUCTION",
    infoType: "OBSERVED" as const,
    summary: "Buildings and other obstacles can weaken or block a wireless signal.",
    detail:
      "When the drone moves behind an urban building in Munich, the direct ray is intercepted. Measured SNR drops sharply and channel delay spread rises.",
  },
  {
    step: 3,
    name: "STEP 3 — AI PREDICTION",
    infoType: "PREDICTED" as const,
    summary: "AetherSense predicts whether the current connection is likely to become unreliable.",
    detail:
      "The causal prediction model looks at recent channel trends and forward-ray geometry (1.0 s lookahead) to estimate blockage probability. This forecast is strictly labeled PREDICTED—not yet an observed failure or executed handover.",
  },
  {
    step: 4,
    name: "STEP 4 — INTELLIGENT DECISION",
    infoType: "EXECUTED" as const,
    summary: "The system evaluates alternative connections and selects a suitable option.",
    detail:
      "Level 1–3 hierarchical agents and the deterministic Safety Gate inspect candidate base stations (e.g., gNB_backup). Handover is authorized only if the alternative link is viable; otherwise the controller safely holds.",
  },
  {
    step: 5,
    name: "STEP 5 — SIGNAL REDIRECTION",
    infoType: "EXECUTED" as const,
    summary: "The network switches the device to an alternative base station to maintain connectivity.",
    detail:
      "Once the Safety Gate approves and executes SWITCH_LINK, the serving base station changes (confirmed by controller state) and traffic routes through gNB_backup instead of waiting for a full dropout.",
  },
  {
    step: 6,
    name: "STEP 6 — VERIFICATION",
    infoType: "VERIFIED" as const,
    summary: "AetherSense checks whether the decision actually improved connectivity.",
    detail:
      "The Counterfactual Verifier compares the observed post-action SNR against the estimated no-switch counterfactual SNR to confirm real recovery before updating adaptive margins.",
  },
];

export const HowItWorksPage: React.FC<HowItWorksPageProps> = ({
  simState,
  config,
  backendAvailable,
  onNavigate,
  onStepBackendTwin,
}) => {
  const [activeStep, setActiveStep] = useState<number>(1);
  const current = STEPS[activeStep - 1];

  const isBackend = config.dataSource === "backend" && backendAvailable;
  const serving = simState.orchestration?.servingGnb ?? (isBackend ? "gNB_primary" : "TX → RX1");
  const handedOverToBackup = serving === "gNB_backup" || serving === "gNB_east";
  const fc = simState.phase86Forecast;
  const rec = simState.recoveryDecision;
  const ver = rec?.verification;

  return (
    <main className="page-shell">
      <div className="page-container">
        <header>
          <span className="tag-badge tag-observed" style={{ marginBottom: 8 }}>
            How AetherSense Works
          </span>
          <h1 className="page-title">HOW AETHERSENSE KEEPS A CONNECTION ALIVE</h1>
          <p className="page-lead">
            Step through the six stages below to see how AetherSense observes its environment,
            predicts obstruction, selects an alternative base station, and checks whether the
            decision improved connectivity. Stepping preserves any running simulation underneath.
          </p>
        </header>

        {/* Interactive 6-Step Selector */}
        <section className="info-card" aria-label="Six-step AI redirection walkthrough">
          <div style={{ display: "flex", flexWrap: "wrap", gap: 6 }}>
            {STEPS.map((s) => (
              <button
                key={s.step}
                type="button"
                className={`ctrl-btn ${activeStep === s.step ? "active" : ""}`}
                onClick={() => setActiveStep(s.step)}
              >
                <span>Step {s.step}</span>
              </button>
            ))}
            <button
              type="button"
              className="ctrl-btn"
              style={{ marginLeft: "auto" }}
              onClick={() => setActiveStep(1)}
              title="Replay story from Step 1"
            >
              <RotateCcw size={13} />
              <span>Replay</span>
            </button>
          </div>

          <div
            style={{
              marginTop: 8,
              padding: 16,
              borderRadius: 8,
              background: "var(--surface-alt)",
              border: "1px solid var(--border-strong)",
              display: "flex",
              flexDirection: "column",
              gap: 10,
            }}
          >
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 8 }}>
              <strong style={{ fontSize: 16 }}>{current.name}</strong>
              <span
                className={`tag-badge ${
                  current.infoType === "OBSERVED"
                    ? "tag-observed"
                    : current.infoType === "PREDICTED"
                      ? "tag-predicted"
                      : current.infoType === "EXECUTED"
                        ? "tag-executed"
                        : "tag-verified"
                }`}
              >
                {current.infoType}
              </span>
            </div>

            <p style={{ fontSize: 15, color: "var(--text-primary)", fontWeight: 500 }}>
              {current.summary}
            </p>
            <p style={{ fontSize: 13.5, color: "var(--text-secondary)" }}>
              {current.detail}
            </p>

            {/* Step-specific honest live readouts */}
            <div className="two-col-grid" style={{ marginTop: 6 }}>
              <div className="status-card">
                <div className="status-card-head">
                  <span>Current Backend / Live Status</span>
                  <span className="tag-badge tag-observed">
                    {isBackend ? "BACKEND LIVE" : "NOT CONNECTED"}
                  </span>
                </div>
                {isBackend ? (
                  <div className="kv-grid">
                    <div className="kv-item">
                      <span className="kv-key">Serving Base Station</span>
                      <span className="kv-val">{serving}</span>
                    </div>
                    <div className="kv-item">
                      <span className="kv-key">Measured SNR (OBSERVED)</span>
                      <span className="kv-val">{simState.telemetry.snrDb.toFixed(1)} dB</span>
                    </div>
                    <div className="kv-item">
                      <span className="kv-key">Blockage Risk (PREDICTED)</span>
                      <span className="kv-val">
                        {fc ? `${(fc.blockageProb * 100).toFixed(0)}%` : "N/A"}
                      </span>
                    </div>
                    <div className="kv-item">
                      <span className="kv-key">Controller Action (EXECUTED)</span>
                      <span className="kv-val">
                        {rec?.selectedAction ?? simState.orchestration?.selectedAction ?? "MAINTAIN"}
                      </span>
                    </div>
                    <div className="kv-item">
                      <span className="kv-key">Handover Confirmed?</span>
                      <span className="kv-val">
                        {handedOverToBackup ? `Yes (${serving})` : "Not Yet Executed"}
                      </span>
                    </div>
                    <div className="kv-item">
                      <span className="kv-key">Outcome (VERIFIED)</span>
                      <span className="kv-val">{ver ? ver.outcome_label : "Pending / Monitoring"}</span>
                    </div>
                  </div>
                ) : (
                  <p style={{ fontSize: 12.5 }}>
                    No live backend state loaded here yet. Open <strong>Simulations → Backend Sync</strong> to step real telemetry through steps 1–6.
                  </p>
                )}
              </div>

              <div className="status-card">
                <div className="status-card-head">
                  <span>Illustrative Engineering Example (Docs Only)</span>
                  <span className="tag-badge tag-predicted">EXAMPLE</span>
                </div>
                <div className="kv-grid" style={{ fontSize: 11.5 }}>
                  <div className="kv-item">
                    <span className="kv-key">OBSERVED Measurement</span>
                    <span className="kv-val">Primary SNR drops to 6.8 dB</span>
                  </div>
                  <div className="kv-item">
                    <span className="kv-key">PREDICTED Risk (Future)</span>
                    <span className="kv-val">Blockage probability 0.92</span>
                  </div>
                  <div className="kv-item">
                    <span className="kv-key">EXECUTED Action</span>
                    <span className="kv-val">Switch to gNB_backup (ack)</span>
                  </div>
                  <div className="kv-item">
                    <span className="kv-key">VERIFIED Result</span>
                    <span className="kv-val">Post-switch SNR +4.0 dB gain</span>
                  </div>
                </div>
              </div>
            </div>

            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 8, marginTop: 6 }}>
              <div style={{ display: "flex", gap: 8 }}>
                <button
                  type="button"
                  className="btn-secondary"
                  disabled={activeStep === 1}
                  onClick={() => setActiveStep((s) => Math.max(1, s - 1))}
                >
                  <ChevronLeft size={14} />
                  <span>Previous</span>
                </button>
                <button
                  type="button"
                  className="btn-primary"
                  onClick={() => setActiveStep((s) => (s < 6 ? s + 1 : 1))}
                >
                  <span>{activeStep < 6 ? "Next Step" : "Restart Sequence"}</span>
                  <ChevronRight size={14} />
                </button>
              </div>

              {isBackend && (
                <button
                  type="button"
                  className="ctrl-btn active-green"
                  onClick={onStepBackendTwin}
                >
                  Step Live Backend Twin (+0.25s)
                </button>
              )}
            </div>
          </div>
        </section>

        {/* Step 6 Before vs After Verification Summary */}
        <section className="info-card">
          <h2>Before vs. After Verification Record (Live Backend Evidence)</h2>
          <p>
            When a recovery handover executes in Backend Sync, CounterfactualVerifier compares
            conditions before and after the switch:
          </p>
          <div style={{ overflowX: "auto" }}>
            <table className="data-table">
              <thead>
                <tr>
                  <th>Metric</th>
                  <th>Before / Counterfactual</th>
                  <th>After / Observed</th>
                  <th>Information Type</th>
                </tr>
              </thead>
              <tbody>
                <tr>
                  <td>Serving Base Station</td>
                  <td className="mono">gNB_primary</td>
                  <td className="mono">{isBackend ? serving : "--"}</td>
                  <td><span className="tag-badge tag-executed">EXECUTED</span></td>
                </tr>
                <tr>
                  <td>Signal Quality (SNR)</td>
                  <td className="mono">
                    {ver?.counterfactual_snr_db != null ? `${ver.counterfactual_snr_db.toFixed(1)} dB (CF baseline)` : "--"}
                  </td>
                  <td className="mono">
                    {ver?.actual_snr_db != null ? `${ver.actual_snr_db.toFixed(1)} dB` : isBackend ? `${simState.telemetry.snrDb.toFixed(1)} dB` : "--"}
                  </td>
                  <td><span className="tag-badge tag-observed">OBSERVED</span></td>
                </tr>
                <tr>
                  <td>Link State</td>
                  <td className="mono">Primary approaching NLoS / degraded</td>
                  <td className="mono">{simState.channelMetrics?.losAvailable ? "LoS" : "NLoS / Backup"}</td>
                  <td><span className="tag-badge tag-observed">OBSERVED</span></td>
                </tr>
                <tr>
                  <td>Predicted vs. Verified Outcome</td>
                  <td className="mono">{fc ? `Pred Block ${(fc.blockageProb * 100).toFixed(0)}%` : "Nominal"}</td>
                  <td className="mono">
                    {ver
                      ? `${ver.outcome_label} (${ver.failure_attribution}, gain ${
                          ver.counterfactual_gain_db != null ? `+${ver.counterfactual_gain_db.toFixed(2)} dB` : "N/A"
                        })`
                      : "No handover verification event yet"}
                  </td>
                  <td><span className="tag-badge tag-verified">VERIFIED</span></td>
                </tr>
              </tbody>
            </table>
          </div>
        </section>

        <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
          <button type="button" className="btn-primary" onClick={() => onNavigate("/simulations")}>
            <span>Try Both Simulation Modes</span>
            <ArrowRight size={15} />
          </button>
          <button type="button" className="btn-secondary" onClick={() => onNavigate("/network-intelligence")}>
            Inspect Network Intelligence
          </button>
        </div>
      </div>
    </main>
  );
};
