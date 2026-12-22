import { ArrowRight, Lock, Radio, ShieldCheck, Wifi } from "lucide-react";
import type { PrimaryRoute } from "../types/aethersense";

interface AboutPageProps {
  onNavigate: (route: PrimaryRoute) => void;
}

export function AboutPage({ onNavigate }: AboutPageProps) {
  return (
    <main className="container" style={{ paddingTop: 32, paddingBottom: 64 }}>
      <div style={{ maxWidth: 820, marginBottom: 30 }}>
        <div className="section-kicker">ABOUT THE PLATFORM</div>
        <h1 className="section-title">About AetherSense</h1>
        <p className="section-lead">
          AetherSense is an experimental, simulation-first wireless intelligence research platform
          exploring how environment sensing, causal forecasting, mathematical optimization, and
          deterministic safety validation can proactively maintain wireless connectivity before
          obstruction-induced degradation occurs.
        </p>
      </div>

      <div className="grid-2" style={{ marginBottom: 24 }}>
        <div className="eng-card">
          <div className="eng-card-header">
            <span>Design Principles</span>
            <ShieldCheck size={14} color="var(--accent-cyan)" />
          </div>
          <ul style={{ margin: 0, paddingLeft: 18, fontSize: 13, color: "var(--text-secondary)", lineHeight: 1.75 }}>
            <li><strong>Predict before reacting:</strong> Forecast link obstruction risk using strictly causal features available at decision time.</li>
            <li><strong>Deterministic SafetyGate:</strong> Keep ML advisory and enforce hard confidence, hysteresis, dwell, cooldown, and capacity rules deterministically (no LLM inside critical control loops).</li>
            <li><strong>Strict ground-truth isolation:</strong> Operational tracking, prediction, and optimization never read simulator ground truth.</li>
            <li><strong>Counterfactual verification:</strong> Audit post-action outcomes against estimated stay baselines without conflating estimates with physical measurements.</li>
          </ul>
        </div>

        <div className="eng-card">
          <div className="eng-card-header">
            <span>Honest Engineering Scope</span>
            <Lock size={14} color="var(--accent-amber)" />
          </div>
          <ul style={{ margin: 0, paddingLeft: 18, fontSize: 13, color: "var(--text-secondary)", lineHeight: 1.75 }}>
            <li><strong>Simulation-Only:</strong> All wireless channels, Sionna RT traces, OFDM CSI frames, and device movements are generated in software.</li>
            <li><strong>No Physical Hardware Connected:</strong> No real UAVs, phased-array base stations, SDRs, or Wi-Fi NICs are controlled by this platform.</li>
            <li><strong>Independent Research Domains:</strong> The urban 28 GHz UAV engine and the indoor 5 GHz Wi-Fi CSI engine maintain separate physics, models, APIs, and benchmarks.</li>
            <li><strong>Reproducible Artifacts:</strong> Research metrics are served directly from unmodified JSON benchmark files on disk.</li>
          </ul>
        </div>
      </div>

      <div className="grid-2" style={{ marginBottom: 28 }}>
        <div className="eng-card" style={{ borderColor: "rgba(59, 130, 246, 0.35)" }}>
          <div className="eng-card-header">
            <span>Domain A · UAV Intelligence</span>
            <Radio size={14} color="#60a5fa" />
          </div>
          <p style={{ margin: "0 0 12px", fontSize: 13, color: "var(--text-secondary)" }}>
            Urban 28 GHz multi-UAV communication over a 125-building Munich 3D mesh with cooperative
            ISAC/GNSS fusion, Phase 8.6 causal forecasting, Phase 9.3 fleet-wide optimization, and
            the 7-Act Phase 9.4 autonomous demonstrator.
          </p>
          <button type="button" className="btn btn-sm btn-primary" onClick={() => onNavigate("/uav")}>
            <span>Explore UAV Intelligence</span>
            <ArrowRight size={13} />
          </button>
        </div>

        <div className="eng-card" style={{ borderColor: "rgba(16, 185, 129, 0.35)" }}>
          <div className="eng-card-header">
            <span>Domain B · Indoor Intelligence</span>
            <Wifi size={14} color="#34d399" />
          </div>
          <p style={{ margin: "0 0 12px", fontSize: 13, color: "var(--text-secondary)" }}>
            5 GHz indoor Wi-Fi CSI sensing across five room layouts (three training, two held-out
            evaluation) with direct and single-bounce specular wall reflections, causal movement
            detection, multi-person EKF tracking, and deterministic AP/beam adaptation.
          </p>
          <button
            type="button"
            className="btn btn-sm"
            style={{ borderColor: "rgba(16, 185, 129, 0.55)", color: "#a7f3d0", background: "rgba(16, 185, 129, 0.1)" }}
            onClick={() => onNavigate("/indoor")}
          >
            <span>Explore Indoor Intelligence</span>
            <ArrowRight size={13} />
          </button>
        </div>
      </div>

      <div className="eng-card">
        <div className="eng-card-header">
          <span>Future Physical Validation Roadmap</span>
          <span className="badge badge-amber">NOT YET COMPLETED</span>
        </div>
        <p style={{ margin: 0, fontSize: 13, color: "var(--text-secondary)", lineHeight: 1.65 }}>
          Transitioning AetherSense from simulation demonstrator to physical testbed validation
          requires: (1) hardware Wi-Fi CSI capture (e.g., Linux 802.11n/ac/ax research NICs or SDRs)
          in controlled indoor rooms, (2) pure device-free CSI localization benchmarks without
          auxiliary ranging sensors, (3) 3D ceiling/floor and diffraction propagation modeling, and
          (4) outdoor RF/UAV field trials for the 28 GHz urban domain.
        </p>
      </div>
    </main>
  );
}
