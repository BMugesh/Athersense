import React from "react";
import type { AppRoute } from "../components/layout/Header";

interface PageNavProps {
  onNavigate: (route: AppRoute) => void;
}

export const ResearchPage: React.FC<PageNavProps> = ({ onNavigate }) => {
  return (
    <main className="page-shell">
      <div className="page-container">
        <header>
          <span className="tag-badge tag-observed" style={{ marginBottom: 8 }}>
            Research Methodology &amp; Validation
          </span>
          <h1 className="page-title">
            Simulated evidence and honest bounds.
          </h1>
          <p className="page-lead">
            AetherSense is an experimental ray-tracing and algorithmic prototype studying 28 GHz
            integrated sensing, causal channel forecasting, and deterministic predictive network
            control in a stylized urban Munich environment.
          </p>
        </header>

        <div className="disclaimer-banner">
          <strong style={{ color: "#E8BB70" }}>Scientific Scope Notice:</strong> All
          experiments reported here were executed in software simulation (NVIDIA Sionna RT
          2.2.1 ray tracing and NumPy/SciPy/PyTorch pipelines). AetherSense does not claim
          physical 28 GHz RF hardware validation, field deployment, or certified UAV flight
          control.
        </div>

        <section className="section-grid">
          <article className="info-card">
            <span className="mono" style={{ fontSize: 11, color: "#55D9E8" }}>
              OBJECTIVES
            </span>
            <h3>Core Research Questions</h3>
            <p>
              Can causal machine learning forecast urban millimeter-wave degradation before
              blockage occurs? And can multistatic wireless sensing fuse monostatic and bistatic
              observations to track moving UAVs through urban shadow zones?
            </p>
          </article>

          <article className="info-card">
            <span className="mono" style={{ fontSize: 11, color: "#568DFF" }}>
              SIMULATION METHODOLOGY
            </span>
            <h3>Sionna RT 28 GHz Ray Tracing</h3>
            <p>
              Simulations run on the built-in Munich 3D mesh at 28 GHz (100 MHz bandwidth, 64
              OFDM subcarriers) with dual 4×4 planar-array base stations. Dedicated LoS checks
              (max_depth=0) run separately from depth-2 specular reflection and diffraction
              passes to prevent false LoS classifications near building corners.
            </p>
          </article>

          <article className="info-card">
            <span className="mono" style={{ fontSize: 11, color: "#71E6AE" }}>
              CAUSAL INTEGRITY
            </span>
            <h3>Zero Future Data Leakage</h3>
            <p>
              All predictive models consume strictly causal sliding windows (1.0 s lookback at
              dt = 0.25 s), train-only median imputation and scaling, and trajectory-grouped
              train/validation/test splits so unseen flight corridors test true generalization.
            </p>
          </article>
        </section>

        {/* Real Phase 4 ML & Phase 5 Controller Metrics from docs */}
        <section style={{ display: "flex", flexDirection: "column", gap: 14 }}>
          <div>
            <span className="mono" style={{ fontSize: 11, color: "#55D9E8", letterSpacing: "0.1em" }}>
              SIMULATION BENCHMARKS · CHANNEL FORECASTING (+250 ms)
            </span>
            <h2 style={{ margin: "6px 0 0", fontSize: 22, fontWeight: 500 }}>
              Held-Out Test Trajectory Evaluation
            </h2>
          </div>

          <div className="data-table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Forecasting Task</th>
                  <th>Selected Model</th>
                  <th>Test Performance (Simulated)</th>
                  <th>Persistence Baseline</th>
                </tr>
              </thead>
              <tbody>
                <tr>
                  <td style={{ color: "#F1F2EF" }}>Degradation Prediction</td>
                  <td className="mono">Random Forest</td>
                  <td className="mono" style={{ color: "#71E6AE" }}>
                    F1 0.9615 · ROC-AUC 0.9952
                  </td>
                  <td className="mono">F1 0.9615 · AUC 0.9615</td>
                </tr>
                <tr>
                  <td style={{ color: "#F1F2EF" }}>LoS-to-NLoS Transition</td>
                  <td className="mono">Logistic Regression</td>
                  <td className="mono" style={{ color: "#71E6AE" }}>
                    ROC-AUC 0.9755 · FPR 0.0392
                  </td>
                  <td className="mono">F1 0.0000</td>
                </tr>
                <tr>
                  <td style={{ color: "#F1F2EF" }}>Link Quality Proxy</td>
                  <td className="mono">Ridge Regression</td>
                  <td className="mono" style={{ color: "#55D9E8" }}>
                    RMSE 0.0680 · R² 0.9106
                  </td>
                  <td className="mono">RMSE 0.0715</td>
                </tr>
                <tr>
                  <td style={{ color: "#F1F2EF" }}>Outage Risk</td>
                  <td className="mono">Random Forest</td>
                  <td className="mono" style={{ color: "#55D9E8" }}>
                    ROC-AUC 0.9507 · Recall 0.8929
                  </td>
                  <td className="mono">ROC-AUC 0.8778</td>
                </tr>
                <tr>
                  <td style={{ color: "#F1F2EF" }}>Future Delay Spread</td>
                  <td className="mono">PyTorch GRU</td>
                  <td className="mono" style={{ color: "#E8BB70" }}>
                    RMSE 55.71 ns · R² -0.4738
                  </td>
                  <td className="mono">RMSE 31.86 ns</td>
                </tr>
              </tbody>
            </table>
          </div>
        </section>

        {/* Phase 8.3.1 Hardened Multistatic Sensing Results */}
        <section style={{ display: "flex", flexDirection: "column", gap: 14 }}>
          <div>
            <span className="mono" style={{ fontSize: 11, color: "#71E6AE", letterSpacing: "0.1em" }}>
              SIMULATION BENCHMARKS · MULTISTATIC SENSING &amp; FUSION
            </span>
            <h2 style={{ margin: "6px 0 0", fontSize: 22, fontWeight: 500 }}>
              Hardened OS-CFAR + 4/5 M/N Tracking Summary
            </h2>
          </div>

          <div className="data-table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Simulated Scenario</th>
                  <th>False Track Reduction</th>
                  <th>MOTA</th>
                  <th>IDF1</th>
                  <th>3D Pos RMSE</th>
                </tr>
              </thead>
              <tbody>
                <tr>
                  <td style={{ color: "#F1F2EF" }}>Obstructed Drone (Demo 1)</td>
                  <td className="mono" style={{ color: "#71E6AE" }}>-66.7% (3 → 1)</td>
                  <td className="mono">+0.4815</td>
                  <td className="mono">0.6222</td>
                  <td className="mono">1.798 m</td>
                </tr>
                <tr>
                  <td style={{ color: "#F1F2EF" }}>Two-Node Crossing (Demo 2)</td>
                  <td className="mono" style={{ color: "#71E6AE" }}>-66.7% (3 → 1)</td>
                  <td className="mono">+0.5263</td>
                  <td className="mono">0.7692</td>
                  <td className="mono">0.696 m (0 IDSW)</td>
                </tr>
                <tr>
                  <td style={{ color: "#F1F2EF" }}>Blockage Advisory (Demo 3)</td>
                  <td className="mono" style={{ color: "#71E6AE" }}>-50.0% (4 → 2)</td>
                  <td className="mono">+0.2000</td>
                  <td className="mono">0.6000</td>
                  <td className="mono">0.411 m</td>
                </tr>
              </tbody>
            </table>
          </div>
        </section>

        {/* Honest Scientific Limitations */}
        <section className="info-card">
          <span className="mono" style={{ fontSize: 11, color: "#E57D78" }}>
            DOCUMENTED LIMITATIONS
          </span>
          <h3>Where Simulation Diverges from Reality</h3>
          <p>
            1. <strong>Link-Budget Abstraction:</strong> Sionna RT outputs dimensionless complex
            gains; operational SNR and outage thresholds depend on assumed TX power, 100 MHz
            bandwidth, and 7 dB noise figure.
            <br />
            2. <strong>Solver Depth Bounds:</strong> Ray tracing uses max_depth=2 without diffuse
            scattering, foliage, weather attenuation, or dynamic street vehicles.
            <br />
            3. <strong>Strong-RCS Multipath Ghosts:</strong> Under +6 dB elevated target radar
            cross-section stress tests, two-bounce wall echoes spawn ghost tracks unless explicit
            wall-reflection geometry filtering is added.
            <br />
            4. <strong>Continuity vs. False-Alarm Trade-off:</strong> Strict 4/5 M/N track
            confirmation cut false track frames by 70–94%, while introducing startup lag during
            brief shadow transitions.
          </p>
        </section>

        <div style={{ display: "flex", flexWrap: "wrap", gap: 12 }}>
          <button type="button" className="btn-primary" onClick={() => onNavigate("/technology")}>
            Inspect Technical Architecture
          </button>
          <button type="button" className="btn-secondary" onClick={() => onNavigate("/simulations")}>
            Back to Simulations
          </button>
        </div>
      </div>
    </main>
  );
};
