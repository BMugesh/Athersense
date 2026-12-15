import React from "react";
import { ArrowRight } from "lucide-react";
import type { AppRoute } from "../components/layout/Header";

interface OverviewPageProps {
  onNavigate: (route: AppRoute) => void;
  onLaunchDemo: () => void;
  onLaunchBackend: () => void;
  backendAvailable: boolean;
}

export const OverviewPage: React.FC<OverviewPageProps> = ({
  onNavigate,
  onLaunchDemo,
  onLaunchBackend,
  backendAvailable,
}) => {
  return (
    <main className="page-shell">
      <div className="page-container">
        <header>
          <span className="tag-badge tag-observed" style={{ marginBottom: 10 }}>
            Overview · Simulation Demonstrator
          </span>
          <h1 className="page-title">AetherSense Intelligent Wireless Network Simulation</h1>
          <p className="page-lead">
            AetherSense is an intelligent wireless network simulation that observes its
            environment, predicts connectivity problems, selects alternative connections and
            verifies whether its decisions improve network performance.
          </p>
        </header>

        <div style={{ display: "flex", flexWrap: "wrap", gap: 10 }}>
          <button
            type="button"
            className="btn-primary"
            onClick={() => onNavigate("/simulations")}
          >
            <span>Open Simulations</span>
            <ArrowRight size={15} />
          </button>
          <button type="button" className="btn-secondary" onClick={onLaunchDemo}>
            Start Demo Mode
          </button>
          <button type="button" className="btn-secondary" onClick={onLaunchBackend}>
            {backendAvailable ? "Open Backend Sync" : "Inspect Backend Sync"}
          </button>
          <button
            type="button"
            className="btn-secondary"
            onClick={() => onNavigate("/how-it-works")}
          >
            How AetherSense Works (6 Steps)
          </button>
        </div>

        <section className="section-grid">
          <article className="info-card">
            <h2>1. What Problem It Addresses</h2>
            <p>
              High-frequency wireless links (such as 28 GHz mmWave) require clear paths to stay
              fast and stable. In a city with tall buildings and moving drones (UAVs), objects
              regularly block those direct paths, causing sudden signal drops.
            </p>
          </article>

          <article className="info-card">
            <h2>2. Why Reactive Connectivity Falls Short</h2>
            <p>
              A conventional reactive network waits until the signal has already degraded or
              dropped before switching base stations (gNBs). That delay causes avoidable packet
              loss and link outages while the handover completes.
            </p>
          </article>

          <article className="info-card">
            <h2>3. What AI Contributes</h2>
            <p>
              AetherSense pairs wireless sensing (ISAC) with causal forecasting models to predict
              blockage risk ahead of time, evaluates alternative base stations through a safety gate,
              and redirects the link before outage occurs.
            </p>
          </article>

          <article className="info-card">
            <h2>4. What the Simulation Demonstrates</h2>
            <p>
              You can explore either a controlled single-link obstacle demo (<strong>Demo Mode</strong>)
              or the full multi-drone, multi-gNB Munich simulation synchronized with the Python
              backend (<strong>Backend Sync</strong>), including before/after verification.
            </p>
          </article>
        </section>

        <section className="info-card">
          <h2>Four Clear Information States Used Throughout AetherSense</h2>
          <p>
            Every screen and timeline separates measurements from forecasts, actions, and checks:
          </p>
          <div className="two-col-grid" style={{ marginTop: 8 }}>
            <div style={{ display: "flex", gap: 8, alignItems: "flex-start" }}>
              <span className="tag-badge tag-observed">OBSERVED</span>
              <span style={{ fontSize: 13, color: "var(--text-secondary)" }}>
                Information received directly from simulation measurements or radar sensing.
              </span>
            </div>
            <div style={{ display: "flex", gap: 8, alignItems: "flex-start" }}>
              <span className="tag-badge tag-predicted">PREDICTED</span>
              <span style={{ fontSize: 13, color: "var(--text-secondary)" }}>
                Forecasted risk or future SNR about an upcoming condition—not an observed fact.
              </span>
            </div>
            <div style={{ display: "flex", gap: 8, alignItems: "flex-start" }}>
              <span className="tag-badge tag-executed">EXECUTED</span>
              <span style={{ fontSize: 13, color: "var(--text-secondary)" }}>
                A concrete action (beam change, handover, or hold) carried out by the controller.
              </span>
            </div>
            <div style={{ display: "flex", gap: 8, alignItems: "flex-start" }}>
              <span className="tag-badge tag-verified">VERIFIED</span>
              <span style={{ fontSize: 13, color: "var(--text-secondary)" }}>
                Post-action comparison checking whether connectivity actually improved vs baseline.
              </span>
            </div>
          </div>
        </section>
      </div>
    </main>
  );
};
