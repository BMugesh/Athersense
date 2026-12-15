import React from "react";
import { ArrowRight } from "lucide-react";
import type { AppRoute } from "../components/layout/Header";
import type { SimulationConfig, SimulationState } from "../simulation/types";

interface NetworkIntelligencePageProps {
  simState: SimulationState;
  config: SimulationConfig;
  backendAvailable: boolean;
  onNavigate: (route: AppRoute) => void;
  onOpenDigitalTwin: () => void;
}

export const NetworkIntelligencePage: React.FC<NetworkIntelligencePageProps> = ({
  simState,
  config,
  backendAvailable,
  onNavigate,
  onOpenDigitalTwin,
}) => {
  const isBackend = config.dataSource === "backend" && backendAvailable;
  const fc = simState.phase86Forecast;
  const rec = simState.recoveryDecision;
  const agent = simState.agentReport;

  return (
    <main className="page-shell">
      <div className="page-container">
        <header>
          <span className="tag-badge tag-predicted" style={{ marginBottom: 8 }}>
            Network Intelligence Stack
          </span>
          <h1 className="page-title">Sensing, Prediction, Agents &amp; Verification</h1>
          <p className="page-lead">
            AetherSense connects physical wireless sensing, causal machine learning, a 3-level
            deterministic agent hierarchy, a deterministic safety gate, and counterfactual
            verification.
          </p>
        </header>

        <section className="section-grid">
          <article className="info-card">
            <span className="tag-badge tag-observed">1 · OBSERVE &amp; SENSE</span>
            <h2>ISAC Detection &amp; Track Fusion</h2>
            <p>
              Monostatic and bistatic OFDM radar echoes track UAVs in 3D, suppress clutter ghosts,
              and track confidence via inverse-covariance EKF fusion.
            </p>
            <div className="mono" style={{ fontSize: 12, color: "var(--signal-cyan)", marginTop: 6 }}>
              Status: {simState.telemetry.trackingStatus} ({simState.telemetry.trackingConfidencePct}%)
            </div>
          </article>

          <article className="info-card">
            <span className="tag-badge tag-predicted">2 · PREDICT (FUTURE)</span>
            <h2>Causal 1 s Channel Forecaster</h2>
            <p>
              Evaluates causal lookback RF telemetry plus forward-ray geometric clearance to output
              blockage, degradation, and future SNR probabilities.
            </p>
            <div className="mono" style={{ fontSize: 12, color: "var(--detection-amber)", marginTop: 6 }}>
              {isBackend && fc
                ? `Block Prob ${(fc.blockageProb * 100).toFixed(0)}% · Pred SNR ${fc.predictedSnrDb?.toFixed(1) ?? "--"} dB`
                : "Available in Backend Sync"}
            </div>
          </article>

          <article className="info-card">
            <span className="tag-badge tag-executed">3 · DECIDE &amp; EXECUTE</span>
            <h2>Hierarchical Agents &amp; Safety Gate</h2>
            <p>
              Five Level-1 specialists report to Level-2 Coordination and Level-3 Supervision
              (`llm_in_critical_loop = false`). The Safety Gate vetoes handovers if backup links
              are unviable.
            </p>
            <div className="mono" style={{ fontSize: 12, color: "var(--signal-blue)", marginTop: 6 }}>
              {isBackend
                ? `Agent: ${agent?.approvedAction ?? "MONITOR"} · Controller: ${rec?.selectedAction ?? simState.orchestration?.selectedAction ?? "MAINTAIN"}`
                : "Available in Backend Sync"}
            </div>
          </article>

          <article className="info-card">
            <span className="tag-badge tag-verified">4 · VERIFY OUTCOME</span>
            <h2>Counterfactual Audit</h2>
            <p>
              Every recovery action is audited after execution against a counterfactual no-switch
              baseline to separate controller wins from environmental drops.
            </p>
            <div className="mono" style={{ fontSize: 12, color: "var(--sensing-green)", marginTop: 6 }}>
              {isBackend
                ? `Verify: ${rec?.verification?.outcome_label ?? "Monitoring"}`
                : "Available in Backend Sync"}
            </div>
          </article>
        </section>

        <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
          <button type="button" className="btn-primary" onClick={onOpenDigitalTwin}>
            <span>Open Digital Twin</span>
            <ArrowRight size={15} />
          </button>
          <button type="button" className="btn-secondary" onClick={() => onNavigate("/how-it-works")}>
            Walk Through 6-Step Redirection
          </button>
        </div>
      </div>
    </main>
  );
};
