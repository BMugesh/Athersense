import React from "react";
import type { AppRoute } from "../components/layout/Header";

interface AboutPageProps {
  onNavigate: (route: AppRoute) => void;
}

export const AboutPage: React.FC<AboutPageProps> = ({ onNavigate }) => {
  return (
    <main className="page-shell">
      <div className="page-container">
        <header>
          <span className="tag-badge tag-observed" style={{ marginBottom: 8 }}>
            About AetherSense
          </span>
          <h1 className="page-title">Architecture, Modes &amp; Research Scope</h1>
          <p className="page-lead">
            AetherSense is a simulation-based research and engineering demonstrator studying 28 GHz
            integrated sensing and communication (ISAC), causal propagation prediction, and
            safety-constrained network recovery over Munich 3D geometry.
          </p>
        </header>

        <div className="disclaimer-banner">
          <strong>Simulation-Only Research Scope:</strong> AetherSense runs on simulated 3D urban
          geometry, Sionna RT paired archives, and deterministic models. It is <strong>not</strong> a
          connection to deployed 5G/6G infrastructure or certified 3GPP hardware.
        </div>

        <section className="section-grid">
          <article className="info-card">
            <h2>Demo Mode (Internal Behavior)</h2>
            <p>
              Runs strictly inside browser TypeScript (`simulationEngine.ts` + `requestAnimationFrame`).
              Evaluates 4 `DEMO_BUILDINGS` blocks, stationary TX/RX1/RX2 positions, analytical
              Lissajous UAV motion, ray-AABB intersection, and deterministic sensor weighting.
            </p>
          </article>

          <article className="info-card">
            <h2>Backend Sync (Internal Behavior)</h2>
            <p>
              Streams FastAPI `/api/snapshot` and `/ws/telemetry` from the Python backend, rendering
              125 Munich buildings, 3 base stations (`gNB_primary`, `gNB_backup`, `gNB_east`), multi-UAV
              states, Phase 8.6 causal ML predictors, L1–L3 agents, Safety Gate, and Counterfactual Verifier.
            </p>
          </article>

          <article className="info-card">
            <h2>Reproducibility &amp; Preserved Artifacts</h2>
            <p>
              All 190 historical baseline datasets, saved models, and Stage 8.5.3–Phase 9.0
              validation pipelines remain preserved and tested alongside the web interface.
            </p>
          </article>
        </section>

        <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
          <button type="button" className="btn-primary" onClick={() => onNavigate("/simulations")}>
            Go to Simulations
          </button>
          <button type="button" className="btn-secondary" onClick={() => onNavigate("/research")}>
            View Research Metrics
          </button>
          <button type="button" className="btn-secondary" onClick={() => onNavigate("/technology")}>
            Engineering Stack Details
          </button>
        </div>
      </div>
    </main>
  );
};
