import React from "react";
import type { AppRoute } from "../components/layout/Header";

interface PageNavProps {
  onNavigate: (route: AppRoute) => void;
}

export const TechnologyPage: React.FC<PageNavProps> = ({ onNavigate }) => {
  return (
    <main className="page-shell">
      <div className="page-container">
        <header>
          <span className="tag-badge tag-observed" style={{ marginBottom: 8 }}>
            System &amp; Algorithmic Architecture
          </span>
          <h1 className="page-title">
            Inside the sensing and control stack.
          </h1>
          <p className="page-lead">
            AetherSense separates physics simulation, signal processing, causal machine
            learning, and deterministic control into modular layers with strict fault isolation.
          </p>
        </header>

        <section className="section-grid">
          <article className="info-card">
            <span className="mono" style={{ fontSize: 11, color: "#55D9E8" }}>
              01 · CHANNEL MODELLING
            </span>
            <h3>Sionna RT &amp; Link-Budget Proxy</h3>
            <p>
              Computes complex Channel Impulse Response (CIR) and Channel Frequency Response (CFR)
              across 64 OFDM subcarriers at 28 GHz, preserving NaN metadata for zero-path shadow
              intervals rather than fabricating synthetic floor values.
            </p>
          </article>

          <article className="info-card">
            <span className="mono" style={{ fontSize: 11, color: "#55D9E8" }}>
              02 · SIGNAL PROCESSING
            </span>
            <h3>Clutter Suppression &amp; Range-Doppler</h3>
            <p>
              Separates static Munich building clutter (zero-Doppler) from moving targets via
              coherent OFDM delay-Doppler FFT processing and Ordered-Statistic CFAR (OS-CFAR)
              adaptive thresholding.
            </p>
          </article>

          <article className="info-card">
            <span className="mono" style={{ fontSize: 11, color: "#568DFF" }}>
              03 · SENSING ALGORITHMS
            </span>
            <h3>Monostatic + Bistatic Geometry</h3>
            <p>
              Monostatic echoes at gNB_primary resolve direct 3D polar coordinates (R, θ, φ) and
              radial velocity, while bistatic paths to gNB_backup measure range sum R₁ + R₂ and
              bistatic Doppler across a 99.9 m baseline.
            </p>
          </article>

          <article className="info-card">
            <span className="mono" style={{ fontSize: 11, color: "#71E6AE" }}>
              04 · SENSOR FUSION
            </span>
            <h3>Multi-Target EKF &amp; M/N Logic</h3>
            <p>
              An Extended Kalman Filter (EKF) with 4/5 M/N track confirmation and gated data
              association fuses monostatic and bistatic detections into unified 3D tracks at
              1.5–5.3 ms per frame on CPU.
            </p>
          </article>

          <article className="info-card">
            <span className="mono" style={{ fontSize: 11, color: "#E8BB70" }}>
              05 · CAUSAL AI MODELS
            </span>
            <h3>Multi-Horizon Forecasting</h3>
            <p>
              Benchmarks Persistence, Logistic/Ridge, Random Forest, HistGradientBoosting, and
              PyTorch GRU models across +250 ms, +500 ms, and +1000 ms horizons using strictly
              causal past telemetry and kinematics.
            </p>
          </article>

          <article className="info-card">
            <span className="mono" style={{ fontSize: 11, color: "#71E6AE" }}>
              06 · COMM + SENSING INTEGRATION
            </span>
            <h3>Decoupled Advisory Control</h3>
            <p>
              Real-time 16-beam steering and gNB handovers execute deterministically with dwell,
              cooldown, and hysteresis constraints. Sensing advisories and LangGraph supervisory
              agents operate strictly non-blockingly—eliminating premature handovers.
            </p>
          </article>
        </section>

        <div style={{ display: "flex", flexWrap: "wrap", gap: 12 }}>
          <button type="button" className="btn-primary" onClick={() => onNavigate("/digital-twin")}>
            Launch Digital Twin
          </button>
          <button
            type="button"
            className="btn-secondary"
            onClick={() => onNavigate("/research")}
          >
            View Benchmarks &amp; Limitations
          </button>
        </div>
      </div>
    </main>
  );
};
