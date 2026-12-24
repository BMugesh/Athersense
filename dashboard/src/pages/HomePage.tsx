import { ArrowRight, CheckCircle2, Radio, ShieldAlert, Wifi } from "lucide-react";
import { Hero2DNetworkPreview } from "../components/home/Hero2DNetworkPreview";
import { HeroIndoorPreview } from "../components/home/HeroIndoorPreview";
import type { FullSnapshotResponse, HealthResponse, PrimaryRoute } from "../types/aethersense";

interface HomePageProps {
  onNavigate: (route: PrimaryRoute) => void;
  backendAvailable: boolean;
  healthProbed: boolean;
  health: HealthResponse | null;
  snapshot: FullSnapshotResponse | null;
}

export function HomePage({
  onNavigate,
  backendAvailable,
  healthProbed,
  health,
  snapshot,
}: HomePageProps) {
  const multi = snapshot?.multi_network;

  return (
    <main>
      {/* Simulation Transparency Strip */}
      <div className="mode-transparency-strip">
        <div className="container" style={{ display: "flex", flexWrap: "wrap", justifyContent: "space-between", gap: 8, width: "100%" }}>
          <span>
            SIMULATION MODE · SIMULATED RF ENVIRONMENT · SIMULATED CSI · HARDWARE NOT CONNECTED
          </span>
          <span>PHYSICAL VALIDATION NOT COMPLETED</span>
        </div>
      </div>

      {/* Hero Section */}
      <section className="section-block tech-grid-bg" style={{ paddingTop: 44, paddingBottom: 46 }}>
        <div className="container" style={{ maxWidth: 1180 }}>
          <div style={{ maxWidth: 880, marginBottom: 26 }}>
            <div className="section-kicker">UNIFIED DUAL-DOMAIN WIRELESS INTELLIGENCE PLATFORM</div>
            <h1
              style={{
                margin: "0 0 14px",
                fontSize: "clamp(28px, 4vw, 44px)",
                fontWeight: 700,
                letterSpacing: "-0.025em",
                lineHeight: 1.12,
              }}
            >
              AetherSense — Predictive, Environment-Aware Wireless Intelligence
            </h1>
            <p className="section-lead" style={{ maxWidth: 800, fontSize: 15.5 }}>
              When buildings, moving walls, or people block high-frequency wireless signals,
              connections can suddenly drop. AetherSense is a software-simulated research platform
              that watches the environment, predicts disruptions before they happen, compares backup
              towers or Wi-Fi paths, and proactively adapts links under deterministic safety rules.
            </p>
          </div>

          {/* Core Operating Principle */}
          <div className="principle-strip" style={{ justifyContent: "flex-start", marginBottom: 24 }}>
            <span className="mono" style={{ fontSize: 11, color: "var(--text-muted)", marginRight: 6 }}>
              OPERATING PRINCIPLE:
            </span>
            <span className="principle-pill">PREDICT</span>
            <ArrowRight size={14} color="var(--text-muted)" aria-hidden="true" />
            <span className="principle-pill">OPTIMIZE</span>
            <ArrowRight size={14} color="var(--text-muted)" aria-hidden="true" />
            <span className="principle-pill">ADAPT</span>
            <ArrowRight size={14} color="var(--text-muted)" aria-hidden="true" />
            <span className="principle-pill">VERIFY</span>
          </div>

          <div style={{ display: "flex", flexWrap: "wrap", gap: 10 }}>
            <button type="button" className="btn btn-primary" onClick={() => onNavigate("/uav")}>
              <Radio size={15} />
              <span>Explore UAV Intelligence</span>
              <ArrowRight size={14} />
            </button>
            <button
              type="button"
              className="btn"
              style={{ borderColor: "rgba(16, 185, 129, 0.55)", color: "#a7f3d0", background: "rgba(16, 185, 129, 0.1)" }}
              onClick={() => onNavigate("/indoor")}
            >
              <Wifi size={15} />
              <span>Explore Indoor Intelligence</span>
              <ArrowRight size={14} />
            </button>
            <button type="button" className="btn" onClick={() => onNavigate("/research")}>
              <span>View Research &amp; Validation</span>
            </button>
          </div>
        </div>
      </section>

      {/* Two Independent Research Domains */}
      <section className="section-block">
        <div className="container">
          <div className="section-kicker">TWO INDEPENDENT RESEARCH DOMAINS</div>
          <h2 className="section-title">Choose an Intelligence Experience</h2>
          <p className="section-lead" style={{ marginBottom: 24 }}>
            AetherSense applies the same predict-optimize-adapt-verify philosophy to two distinct
            wireless domains, each with its own simulation physics, sensing inputs, models, backend
            pipeline, and validation benchmarks.
          </p>

          <div className="grid-2" style={{ gap: 22 }}>
            {/* Experience A: UAV Intelligence */}
            <article className="domain-entry-card uav">
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
                <span className="badge badge-domain-uav">
                  <Radio size={12} /> EXPERIENCE A · 28 GHZ URBAN
                </span>
                <span className="badge">SIMULATED RF</span>
              </div>

              <div>
                <h3 style={{ margin: "0 0 8px", fontSize: 21, fontWeight: 650 }}>
                  UAV Intelligence
                </h3>
                <p style={{ margin: 0, fontSize: 13.5, color: "var(--text-secondary)", lineHeight: 1.6 }}>
                  Predictive wireless connectivity for autonomous aerial networks operating in
                  dynamic urban environments.
                </p>
              </div>

              <Hero2DNetworkPreview />

              <ul
                style={{
                  margin: 0,
                  paddingLeft: 18,
                  color: "var(--text-secondary)",
                  fontSize: 12.5,
                  display: "grid",
                  gridTemplateColumns: "repeat(2, minmax(0, 1fr))",
                  gap: "6px 14px",
                }}
              >
                <li>Munich 3D urban building mesh</li>
                <li>Multiple ground base stations (gNBs)</li>
                <li>Cooperative radar &amp; sensor fusion (EKF/CI)</li>
                <li>Dynamic obstacle mutations</li>
                <li>1.0 s causal link-risk forecasting</li>
                <li>Capacity- &amp; fairness-aware fleet optimizer</li>
              </ul>

              <div style={{ marginTop: "auto", display: "flex", alignItems: "center", justifyContent: "space-between", gap: 10 }}>
                <button
                  type="button"
                  className="btn btn-primary"
                  onClick={() => onNavigate("/uav")}
                >
                  <span>Explore UAV Intelligence</span>
                  <ArrowRight size={15} />
                </button>
                <span className="mono" style={{ fontSize: 10.5, color: "var(--text-muted)", whiteSpace: "nowrap" }}>
                  Separate UAV pipeline
                </span>
              </div>
            </article>

            {/* Experience B: Indoor Intelligence */}
            <article className="domain-entry-card indoor">
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
                <span className="badge badge-domain-indoor">
                  <Wifi size={12} /> EXPERIENCE B · 5 GHZ WI-FI CSI
                </span>
                <span className="badge">SIMULATED CSI</span>
              </div>

              <div>
                <h3 style={{ margin: "0 0 8px", fontSize: 21, fontWeight: 650 }}>
                  Indoor Intelligence
                </h3>
                <p style={{ margin: 0, fontSize: 13.5, color: "var(--text-secondary)", lineHeight: 1.6 }}>
                  Environment-aware Wi-Fi intelligence that uses Channel State Information to detect
                  movement, forecast obstruction risks, and adapt communication configurations.
                </p>
              </div>

              <HeroIndoorPreview />

              <ul
                style={{
                  margin: 0,
                  paddingLeft: 18,
                  color: "var(--text-secondary)",
                  fontSize: 12.5,
                  display: "grid",
                  gridTemplateColumns: "repeat(2, minmax(0, 1fr))",
                  gap: "6px 14px",
                }}
              >
                <li>5 selectable room layouts</li>
                <li>3 train vs. 2 held-out layouts</li>
                <li>30-subcarrier OFDM CSI plots</li>
                <li>Direct + reflected wall paths</li>
                <li>Multi-person EKF tracking</li>
                <li>Deterministic SafetyGate control</li>
              </ul>

              <div style={{ marginTop: "auto", display: "flex", alignItems: "center", justifyContent: "space-between", gap: 10 }}>
                <button
                  type="button"
                  className="btn"
                  style={{ borderColor: "rgba(16, 185, 129, 0.55)", color: "#a7f3d0", background: "rgba(16, 185, 129, 0.12)" }}
                  onClick={() => onNavigate("/indoor")}
                >
                  <span>Explore Indoor Intelligence</span>
                  <ArrowRight size={15} />
                </button>
                <span className="mono" style={{ fontSize: 10.5, color: "var(--text-muted)", whiteSpace: "nowrap" }}>
                  Independent Indoor Pipeline
                </span>
              </div>
            </article>
          </div>
        </div>
      </section>

      {/* Platform Architecture Summary */}
      <section className="section-block">
        <div className="container">
          <div className="grid-3">
            <div className="eng-card">
              <div className="eng-card-header">
                <span>Backend Connectivity</span>
                <span
                  className={`badge ${
                    !healthProbed ? "badge-amber" : backendAvailable ? "badge-emerald" : "badge-red"
                  }`}
                >
                  {!healthProbed ? "CHECKING" : backendAvailable ? "ONLINE" : "DISCONNECTED"}
                </span>
              </div>
              {!backendAvailable ? (
                <p style={{ margin: 0, fontSize: 12.5, color: "var(--text-secondary)" }}>
                  Start the FastAPI backend (<code className="inline-code">python run_aethersense.py serve</code>)
                  to interact with live UAV and Indoor simulations. No fabricated telemetry is ever shown.
                </p>
              ) : (
                <div className="kv-list">
                  <span className="kv-k">UAV Dataset / Models</span>
                  <span className="kv-v">
                    {health?.dataset_loaded ? "LOADED" : "NO"} / {health?.models_loaded ? "LOADED" : "NO"}
                  </span>
                  <span className="kv-k">Active Multi-UAV Fleet</span>
                  <span className="kv-v">{multi?.metrics?.drone_count ?? 0} UAVs</span>
                  <span className="kv-k">Indoor Wi-Fi API</span>
                  <span className="kv-v">/api/indoor/*</span>
                </div>
              )}
            </div>

            <div className="eng-card">
              <div className="eng-card-header">
                <span>Scientific Separation</span>
                <CheckCircle2 size={14} color="var(--accent-cyan)" />
              </div>
              <p style={{ margin: 0, fontSize: 12.5, color: "var(--text-secondary)", lineHeight: 1.6 }}>
                UAV Intelligence and Indoor Intelligence do <strong>not</strong> share trained models,
                datasets, simulation engines, or validation claims. Each experience reports its own
                provenance and benchmark evidence independently.
              </p>
            </div>

            <div className="eng-card">
              <div className="eng-card-header">
                <span>Simulation Disclosure</span>
                <ShieldAlert size={14} color="var(--accent-amber)" />
              </div>
              <p style={{ margin: 0, fontSize: 12.5, color: "var(--text-secondary)", lineHeight: 1.6 }}>
                All sensing returns, RF channels, CSI waveforms, and controller executions in this
                demonstrator are software-simulated. No physical UAVs, SDRs, or Wi-Fi NICs are
                connected, and physical hardware validation has not been completed.
              </p>
            </div>
          </div>
          <details className="eng-card" style={{ marginTop: 18 }}>
            <summary
              className="mono"
              style={{
                cursor: "pointer",
                fontSize: 11.5,
                letterSpacing: "0.06em",
                color: "var(--accent-cyan)",
                fontWeight: 600,
              }}
            >
              NEW TO WIRELESS TERMS? QUICK PLAIN-ENGLISH GLOSSARY (RF, CSI, gNB, SNR, EKF, SAFETYGATE)
            </summary>
            <div className="grid-3" style={{ marginTop: 14, fontSize: 12.5, color: "var(--text-secondary)", lineHeight: 1.55 }}>
              <div>
                <strong style={{ color: "var(--text-primary)" }}>RF (Radio Frequency):</strong>{" "}
                Wireless radio waves (28 GHz outdoors for drones; 5 GHz indoors for Wi-Fi).
              </div>
              <div>
                <strong style={{ color: "var(--text-primary)" }}>SNR (dB):</strong>{" "}
                Signal-to-Noise Ratio — higher decibels (dB) mean a clearer, stronger link; values below 5 dB indicate outage risk.
              </div>
              <div>
                <strong style={{ color: "var(--text-primary)" }}>gNB:</strong>{" "}
                A 5G ground cellular base station / tower that connects to drones.
              </div>
              <div>
                <strong style={{ color: "var(--text-primary)" }}>CSI (Wi-Fi):</strong>{" "}
                Channel State Information — measurements of how Wi-Fi waves change across 30 sub-channels (OFDM) when people move.
              </div>
              <div>
                <strong style={{ color: "var(--text-primary)" }}>EKF / CI:</strong>{" "}
                Filtering algorithms that merge noisy radar/ranging detections to track moving objects with uncertainty bounds.
              </div>
              <div>
                <strong style={{ color: "var(--text-primary)" }}>SafetyGate:</strong>{" "}
                A fixed, rule-based checker (no LLM) that approves or blocks AI-proposed link switches based on confidence and cooldowns.
              </div>
            </div>
          </details>
        </div>
      </section>
    </main>
  );
}
