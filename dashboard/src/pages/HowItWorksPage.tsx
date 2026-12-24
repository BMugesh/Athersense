import { useEffect } from "react";
import { ArrowRight } from "lucide-react";
import { ProblemComparison2D } from "../components/explainer/ProblemComparison2D";
import type {
  FullSnapshotResponse,
  Phase94DemonstratorResponse,
  PrimaryRoute,
} from "../types/aethersense";
import { fmtNum, fmtPct, fmtVec3, getOptFairness, getOptObjective } from "../utils/formatting";

interface HowItWorksPageProps {
  onNavigate: (route: PrimaryRoute) => void;
  backendAvailable: boolean;
  snapshot: FullSnapshotResponse | null;
  demonstrator: Phase94DemonstratorResponse | null;
  experimentsSummary: Record<string, unknown> | null;
  onLoadDemonstrator: () => Promise<void>;
  onLoadExperiments: () => Promise<void>;
}

export function HowItWorksPage({
  onNavigate,
  backendAvailable,
  snapshot,
  demonstrator,
  experimentsSummary,
  onLoadDemonstrator,
  onLoadExperiments,
}: HowItWorksPageProps) {
  useEffect(() => {
    if (backendAvailable) {
      if (!demonstrator) void onLoadDemonstrator();
      if (!experimentsSummary) void onLoadExperiments();
    }
  }, [backendAvailable, demonstrator, experimentsSummary, onLoadDemonstrator, onLoadExperiments]);

  const multi = snapshot?.multi_network;
  const tracks = multi?.cooperative_fused_tracks ?? [];
  const actions = multi?.cooperative_decision?.actions ?? [];
  const predLatest =
    snapshot?.prediction && "degradation_prob" in snapshot.prediction ? snapshot.prediction : null;
  const twinPred = snapshot?.twin?.predictions?.phase8_6_forecast ?? null;
  const twinRec = snapshot?.twin?.decisions?.recovery_decision ?? null;
  const paired = demonstrator?.demonstrator_kpis?.paired_d8_comparison_same_seed;

  return (
    <main className="container" style={{ paddingTop: 32, paddingBottom: 64 }}>
      <div style={{ marginBottom: 28 }}>
        <div className="section-kicker">SHARED PHILOSOPHY &amp; DUAL-DOMAIN ARCHITECTURE</div>
        <h1 className="section-title">How It Works</h1>
        <p className="section-lead">
          AetherSense applies one unified predictive wireless intelligence philosophy across two
          independent simulation-based research domains. Each domain uses its own physics model,
          sensing inputs, trained models, control pipeline, and validation benchmark.
        </p>
      </div>

      {/* Shared Philosophy Pipeline */}
      <section style={{ marginBottom: 34 }}>
        <div className="eng-card" style={{ borderColor: "rgba(34, 211, 238, 0.35)" }}>
          <div className="eng-card-header">
            <span>Shared AetherSense Operating Architecture</span>
            <span className="badge badge-amber">SIMULATION-ONLY PLATFORM</span>
          </div>
          <div
            style={{
              display: "flex",
              flexWrap: "wrap",
              alignItems: "center",
              gap: "8px 10px",
              fontFamily: "var(--font-mono)",
              fontSize: 11.5,
            }}
          >
            {[
              "ENVIRONMENTAL OBSERVATION",
              "MOVEMENT / OBSTACLE UNDERSTANDING",
              "TRAJECTORY PREDICTION",
              "COMMUNICATION-RISK FORECASTING",
              "CONFIGURATION OPTIMIZATION",
              "SAFETY-CONTROLLED ADAPTATION",
              "EXECUTION",
              "VERIFICATION (PREDICT → OPTIMIZE → ADAPT → VERIFY)",
            ].map((stage, i, arr) => (
              <span key={stage} style={{ display: "inline-flex", alignItems: "center", gap: 8 }}>
                <span className="principle-pill" style={{ fontSize: 10.5, padding: "4px 8px" }}>
                  {String(i + 1).padStart(2, "0")} · {stage}
                </span>
                {i < arr.length - 1 && <ArrowRight size={12} color="var(--text-muted)" aria-hidden="true" />}
              </span>
            ))}
          </div>
        </div>
      </section>

      {/* Two Domains Implement This Differently */}
      <section style={{ marginBottom: 40 }}>
        <div className="section-kicker">TWO INDEPENDENT IMPLEMENTATIONS</div>
        <h2 className="section-title" style={{ fontSize: 22 }}>
          UAV Domain vs. Indoor Wi-Fi CSI Domain
        </h2>
        <div className="grid-2" style={{ marginBottom: 14 }}>
          <div className="eng-card" style={{ borderColor: "rgba(59, 130, 246, 0.4)" }}>
            <div className="eng-card-header">
              <span>UAV Domain (Urban 28 GHz)</span>
              <span className="badge badge-domain-uav">EXPERIENCE A</span>
            </div>
            <ul style={{ margin: 0, paddingLeft: 18, fontSize: 13, color: "var(--text-secondary)", lineHeight: 1.7 }}>
              <li>Urban 28 GHz multi-UAV communication over Munich 3D mesh</li>
              <li>Simulated ISAC monostatic/bistatic radar + GNSS/IMU telemetry</li>
              <li>Cooperative EKF + Covariance Intersection tracking</li>
              <li>Phase 8.6 causal ML predictors (1.0 s horizon)</li>
              <li>Phase 9.3 fleet-wide Hungarian/swap optimizer &amp; gNB capacity limits</li>
              <li>Alternative gNB and directional beam configuration selection</li>
            </ul>
            <button type="button" className="btn btn-sm btn-primary" style={{ marginTop: 14 }} onClick={() => onNavigate("/uav")}>
              Open UAV Intelligence
            </button>
          </div>
          <div className="eng-card" style={{ borderColor: "rgba(16, 185, 129, 0.4)" }}>
            <div className="eng-card-header">
              <span>Indoor Domain (5 GHz Wi-Fi CSI)</span>
              <span className="badge badge-domain-indoor">EXPERIENCE B</span>
            </div>
            <ul style={{ margin: 0, paddingLeft: 18, fontSize: 13, color: "var(--text-secondary)", lineHeight: 1.7 }}>
              <li>Indoor 5 GHz OFDM Wi-Fi (30 subcarriers, 20 MHz) across 5 room layouts</li>
              <li>Simulated CSI amplitude/phase/RSSI + noisy ranging detections</li>
              <li>Causal movement disturbance detector &amp; 2D multi-object EKF tracker</li>
              <li>Independent Random Forest &amp; PyTorch GRU benchmarks (250/500/1000 ms)</li>
              <li>Direct + single-bounce specular wall-reflection path evaluation</li>
              <li>Deterministic indoor SafetyGate, atomic rollback &amp; counterfactual check</li>
            </ul>
            <button
              type="button"
              className="btn btn-sm"
              style={{ marginTop: 14, borderColor: "rgba(16, 185, 129, 0.55)", color: "#a7f3d0", background: "rgba(16, 185, 129, 0.1)" }}
              onClick={() => onNavigate("/indoor")}
            >
              Open Indoor Intelligence
            </button>
          </div>
        </div>
        <div className="caveat-box">
          <strong>Domain Independence Notice:</strong> UAV Intelligence and Indoor Intelligence do{" "}
          <strong>not</strong> share trained machine learning models, datasets, or simulation engines.
          Benchmark evidence from the urban 28 GHz UAV pipeline does not validate the 5 GHz indoor
          Wi-Fi CSI pipeline, and vice versa.
        </div>
      </section>

      <div className="section-kicker" style={{ marginBottom: 6 }}>
        DEEP DIVE · UAV 28 GHZ PIPELINE REFERENCE
      </div>

      {/* Section A — Why Conventional Networks Struggle */}
      <section style={{ marginBottom: 40 }}>
        <div className="section-kicker">SECTION A · LIMITATIONS OF CONVENTIONAL NETWORKS</div>
        <h2 className="section-title" style={{ fontSize: 22 }}>
          Why Conventional Networks Struggle
        </h2>
        <p className="section-lead" style={{ marginBottom: 16 }}>
          As a UAV navigates dense urban canyons, direct 28 GHz Line-of-Sight paths intersect building
          facades, congestion rises on primary gNBs, and reactive controllers respond only after SNR
          degrades past outage thresholds.
        </p>
        <ProblemComparison2D />
      </section>

      {/* Section B — Environmental Observation */}
      <section style={{ marginBottom: 40 }}>
        <div className="section-kicker">SECTION B · SYNTHETIC SENSING LAYER</div>
        <h2 className="section-title" style={{ fontSize: 22 }}>
          Environmental Observation (Simulated vs. Physical Hardware)
        </h2>
        <div className="eng-card" style={{ marginBottom: 14, borderColor: "rgba(245, 158, 11, 0.4)" }}>
          <strong className="mono" style={{ fontSize: 12, color: "#fbbf24" }}>
            RESEARCH PROVENANCE NOTICE:
          </strong>{" "}
          <span style={{ fontSize: 13, color: "var(--text-secondary)" }}>
            AetherSense does not connect to physical RF transceivers, radar arrays, or real UAVs.
            Observations are generated from cached NVIDIA Sionna RT simulations, synthetic OFDM DSP
            returns, and 3D Munich mesh visibility ray-casting with explicit measurement noise and timestamps.
          </span>
        </div>
        <div className="grid-3">
          <div className="eng-card">
            <div className="eng-card-header">
              <span>Simulated ISAC Radar</span>
              <span className="badge badge-cyan">SYNTHETIC</span>
            </div>
            <p style={{ margin: 0, fontSize: 13, color: "var(--text-secondary)" }}>
              Monostatic and bistatic gNB nodes emit simulated range/Doppler/azimuth detections with
              realistic false-alarm clutter returns and NLOS masking.
            </p>
            <div className="mono" style={{ marginTop: 10, fontSize: 11.5, color: "var(--text-primary)" }}>
              Active ISAC returns: {backendAvailable ? (multi?.raw_sensor_observations?.length ?? 0) : "Disconnected"}
            </div>
          </div>
          <div className="eng-card">
            <div className="eng-card-header">
              <span>Simulated GNSS / IMU</span>
              <span className="badge badge-blue">TELEMETRY</span>
            </div>
            <p style={{ margin: 0, fontSize: 13, color: "var(--text-secondary)" }}>
              Provides onboard kinematic position and velocity observations stamped with observation
              timestamps and subject to scheduled sensor dropout faults.
            </p>
            <div className="mono" style={{ marginTop: 10, fontSize: 11.5, color: "var(--text-primary)" }}>
              Onboard frames: {backendAvailable ? (multi?.uav_onboard_observations?.length ?? 0) : "Disconnected"}
            </div>
          </div>
          <div className="eng-card">
            <div className="eng-card-header">
              <span>Quality &amp; Uncertainty</span>
              <span className="badge badge-violet">COVARIANCE</span>
            </div>
            <p style={{ margin: 0, fontSize: 13, color: "var(--text-secondary)" }}>
              Every observation carries explicit covariance/uncertainty and timestamp age so stale
              or degraded measurements are attenuated rather than trusted blindly.
            </p>
            <div className="mono" style={{ marginTop: 10, fontSize: 11.5, color: "var(--text-primary)" }}>
              Latest tick: {backendAvailable && multi ? `${multi.simulation_time_s.toFixed(2)} s` : "Disconnected"}
            </div>
          </div>
        </div>
      </section>

      {/* Section C — Cooperative Sensor Fusion */}
      <section style={{ marginBottom: 40 }}>
        <div className="section-kicker">SECTION C · PHASE 9.2 / 9.3.2 TRACKING</div>
        <h2 className="section-title" style={{ fontSize: 22 }}>
          Cooperative Sensor Fusion
        </h2>
        <div className="grid-2">
          <div className="eng-card">
            <div className="eng-card-header">
              <span>Track Association &amp; Lifecycle</span>
              <span className="badge badge-cyan">EKF + COVARIANCE INTERSECTION</span>
            </div>
            <p style={{ margin: "0 0 12px", fontSize: 13, color: "var(--text-secondary)" }}>
              Raw ISAC detections and onboard UAV observations are associated into consistent tracks
              (<code className="inline-code">TENTATIVE</code> →{" "}
              <code className="inline-code">CONFIRMED</code> →{" "}
              <code className="inline-code">COASTING</code> →{" "}
              <code className="inline-code">STALE</code>/
              <code className="inline-code">EXPIRED</code>). Clutter ghosts and
              duplicate detections are suppressed before reaching the optimizer. Ground truth is
              strictly isolated from operational fusion.
            </p>
            <div className="kv-list">
              <span className="kv-k">Suppressed Clutter / Duplicates</span>
              <span className="kv-v">
                {backendAvailable ? (multi?.suppressed_observation_ids?.length ?? 0) : "Disconnected"}
              </span>
              <span className="kv-k">Active Fused Tracks</span>
              <span className="kv-v">{backendAvailable ? tracks.length : "Disconnected"}</span>
              <span className="kv-k">Fusion Latency</span>
              <span className="kv-v">
                {backendAvailable ? fmtNum(multi?.cooperative_decision?.fusion_latency_ms, 2, "ms") : "—"}
              </span>
            </div>
          </div>

          <div className="eng-card">
            <div className="eng-card-header">
              <span>Live Backend Fused Tracks</span>
              <span className="badge">{backendAvailable ? "LIVE SNAPSHOT" : "DISCONNECTED"}</span>
            </div>
            {!backendAvailable ? (
              <p className="mono" style={{ margin: 0, fontSize: 12, color: "var(--text-muted)" }}>
                Backend disconnected — no live track values displayed.
              </p>
            ) : tracks.length === 0 ? (
              <p className="mono" style={{ margin: 0, fontSize: 12, color: "var(--text-muted)" }}>
                No active cooperative tracks in current frame.
              </p>
            ) : (
              <table className="eng-table">
                <thead>
                  <tr>
                    <th>Track ID</th>
                    <th>State</th>
                    <th>Est Pos (m)</th>
                    <th>Std / Conf</th>
                  </tr>
                </thead>
                <tbody>
                  {tracks.map((t) => (
                    <tr key={t.track_id}>
                      <td className="mono">{t.track_id}</td>
                      <td>
                        <span className="badge badge-cyan">{t.lifecycle_state}</span>
                      </td>
                      <td className="mono">{fmtVec3(t.estimated_position_m, 1)}</td>
                      <td className="mono">
                        {fmtNum(t.position_std_m ?? t.pos_std_m, 2, "m")} / {fmtPct(t.confidence, 0)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        </div>
      </section>

      {/* Section D — AI Predictive Intelligence */}
      <section style={{ marginBottom: 40 }}>
        <div className="section-kicker">SECTION D · PHASE 8.6 CAUSAL ML</div>
        <h2 className="section-title" style={{ fontSize: 22 }}>
          AI Predictive Intelligence
        </h2>
        <div className="grid-2">
          <div className="eng-card">
            <div className="eng-card-header">
              <span>How Phase 8.6 Predicts Degradation</span>
              <span className="badge badge-violet">1.0 s HORIZON</span>
            </div>
            <p style={{ margin: "0 0 10px", fontSize: 13, color: "var(--text-secondary)" }}>
              Using causal features up to time <em>t</em> (line-of-sight state, distance to nearest
              building/facade, visibility transition rate, velocity/acceleration, and SNR history),
              trained models (<code className="inline-code">phase8_6_predictors.joblib</code>) estimate blockage probability,
              degradation risk, outage risk, and future 1.0 s SNR — returning explicit validity and
              confidence metadata.
            </p>
            <div className="eng-card" style={{ background: "var(--bg-panel)", padding: 12 }}>
              <div className="mono" style={{ fontSize: 11, color: "var(--text-muted)", marginBottom: 6 }}>
                CURRENT BACKEND PREDICTION OUTPUT
              </div>
              {!backendAvailable ? (
                <div className="mono" style={{ fontSize: 12, color: "var(--accent-red)" }}>
                  Backend disconnected — prediction unavailable.
                </div>
              ) : twinPred ? (
                <div className="kv-list">
                  <span className="kv-k">Model / Provenance</span>
                  <span className="kv-v">{twinPred.provenance ?? "phase8_6_causal_ml"}</span>
                  <span className="kv-k">Blockage Prob (1.0 s)</span>
                  <span className="kv-v">{fmtPct(twinPred.blockage_prob)}</span>
                  <span className="kv-k">Predicted SNR</span>
                  <span className="kv-v">{fmtNum(twinPred.predicted_snr_db, 2, "dB")}</span>
                  <span className="kv-k">Confidence / Valid</span>
                  <span className="kv-v">
                    {fmtPct(twinPred.confidence, 1)} / {String(twinPred.valid ?? true)}
                  </span>
                </div>
              ) : predLatest ? (
                <div className="kv-list">
                  <span className="kv-k">Model ({predLatest.horizon_ms} ms)</span>
                  <span className="kv-v">{predLatest.model_name}</span>
                  <span className="kv-k">Degradation Prob</span>
                  <span className="kv-v">{fmtPct(predLatest.degradation_prob)}</span>
                  <span className="kv-k">Predicted SNR</span>
                  <span className="kv-v">{fmtNum(predLatest.predicted_snr_db, 2, "dB")}</span>
                  <span className="kv-k">Confidence</span>
                  <span className="kv-v">{fmtPct(predLatest.confidence, 1)}</span>
                </div>
              ) : (
                <div className="mono" style={{ fontSize: 12, color: "var(--text-muted)" }}>
                  Step Twin or select a fleet UAV to observe live Phase 8.6 predictions.
                </div>
              )}
            </div>
          </div>

          <div className="eng-card">
            <div className="eng-card-header">
              <span>Fleet Per-UAV Causal Forecasts</span>
              <span className="badge">{backendAvailable ? "PHASE 9.3.1 BATCHED" : "DISCONNECTED"}</span>
            </div>
            {!backendAvailable ? (
              <p className="mono" style={{ margin: 0, fontSize: 12, color: "var(--text-muted)" }}>
                Backend disconnected — no forecasts displayed.
              </p>
            ) : (
              <table className="eng-table">
                <thead>
                  <tr>
                    <th>UAV</th>
                    <th>Est SNR</th>
                    <th>Pred 1s SNR</th>
                    <th>Blk Risk</th>
                    <th>Valid</th>
                  </tr>
                </thead>
                <tbody>
                  {actions.map((a) => (
                    <tr key={a.uav_id}>
                      <td className="mono">{a.uav_id}</td>
                      <td className="mono">{fmtNum(a.estimated_snr_db, 1, "dB")}</td>
                      <td className="mono">{fmtNum(a.predicted_snr_1s_db, 1, "dB")}</td>
                      <td className="mono">{fmtPct(a.predicted_blockage_prob)}</td>
                      <td className="mono">{a.prediction_valid ? "YES" : "NO"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        </div>
      </section>

      {/* Section E & F — Autonomous Network Optimization + Safety & Verification */}
      <section style={{ marginBottom: 40 }}>
        <div className="section-kicker">SECTION E &amp; F · OPTIMIZATION, SAFETY &amp; VERIFICATION</div>
        <h2 className="section-title" style={{ fontSize: 22 }}>
          Fleet-Wide Optimization &amp; Deterministic Safety Gate
        </h2>
        <div className="grid-2">
          <div className="eng-card">
            <div className="eng-card-header">
              <span>Phase 9.3 Fleet Optimization</span>
              <span className="badge badge-emerald">CAPACITY &amp; FAIRNESS</span>
            </div>
            <p style={{ margin: "0 0 10px", fontSize: 13, color: "var(--text-secondary)" }}>
              Rather than each UAV greedily crowding the strongest gNB,{" "}
              <code className="inline-code">FleetWideOptimizer</code> and{" "}
              <code className="inline-code">RecedingHorizonPlanner</code> balance link utility, worst-UAV SNR, Jain fairness, gNB
              capacity limits, track uncertainty, and handover switching cost (4.0 dB gNB / 1.5 dB beam).
            </p>
            {backendAvailable && multi?.phase9_3_optimization && (
              <div className="kv-list">
                <span className="kv-k">Solver Method</span>
                <span className="kv-v">
                  {multi.phase9_3_optimization.solver_method ??
                    multi.phase9_3_optimization.solver_status ??
                    "—"}
                </span>
                <span className="kv-k">Objective Before → After</span>
                <span className="kv-v">
                  {fmtNum(getOptObjective(multi.phase9_3_optimization.objective_before), 3)} →{" "}
                  {fmtNum(getOptObjective(multi.phase9_3_optimization.objective_after), 3)}
                </span>
                <span className="kv-k">Jain&apos;s Fairness</span>
                <span className="kv-v">{fmtNum(getOptFairness(multi.phase9_3_optimization), 4)}</span>
                <span className="kv-k">Policy / Retained</span>
                <span className="kv-v">
                  {multi.phase9_3_optimization.policy_mode ?? "—"} /{" "}
                  {String(multi.phase9_3_optimization.retained_current_plan ?? "—")}
                </span>
              </div>
            )}
          </div>

          <div className="eng-card">
            <div className="eng-card-header">
              <span>Safety Gate &amp; Counterfactual Verification</span>
              <span className="badge badge-amber">AUDIT SEQUENCE</span>
            </div>
            <p style={{ margin: "0 0 10px", fontSize: 13, color: "var(--text-secondary)" }}>
              Every proposed handover passes through{" "}
              <code className="inline-code">DeterministicSafetyGate</code> (checking confidence,
              min-dwell, cooldown, hysteresis, and backup LoS viability). Executed actions are later
              evaluated by <code className="inline-code">CounterfactualVerifier</code> against staying on the prior link.
            </p>
            <div className="mono" style={{ fontSize: 10.5, color: "var(--text-muted)", marginBottom: 6 }}>
              LIVE SNAPSHOT (&ldquo;—&rdquo; indicates no Live Twin Session is initialized yet; open UAV Intelligence → Live Twin Session to start one)
            </div>
            {backendAvailable && (
              <div className="kv-list">
                <span className="kv-k">Twin Proposed → Approved</span>
                <span className="kv-v">
                  {twinRec ? `${twinRec.proposed_action} → ${twinRec.selected_action}` : "—"}
                </span>
                <span className="kv-k">Twin Safety Approved</span>
                <span className="kv-v">{twinRec ? String(twinRec.safety_approved) : "—"}</span>
                <span className="kv-k">Multi-Net Actions Approved</span>
                <span className="kv-v">
                  {actions.filter((a) => a.safety_approved).length} / {actions.length}
                </span>
                <span className="kv-k">Commit Status</span>
                <span className="kv-v">{multi?.phase9_3_commit_status ?? "—"}</span>
              </div>
            )}
          </div>
        </div>
      </section>

      {/* Section G & H — Digital Twin & Why It Matters */}
      <section>
        <div className="section-kicker">SECTION G &amp; H · RESEARCH EVIDENCE</div>
        <h2 className="section-title" style={{ fontSize: 22 }}>
          The Digital Twin &amp; Measured Experimental Impact
        </h2>
        <p className="section-lead" style={{ marginBottom: 16 }}>
          The Digital Twin maintains a synchronized software state across environment geometry,
          observations, tracks, predictions, allocations, and performance metrics. Below are the
          verified paired comparison metrics from the Phase 9.4{" "}
          <code className="inline-code">D8_COMBINED_ADVERSE</code> evaluation (Seed 2026) served by{" "}
          <code className="inline-code">GET /api/phase9_4/demonstrator</code>:
        </p>

        {paired ? (
          <div className="eng-card" style={{ marginBottom: 20, overflowX: "auto" }}>
            <table className="eng-table">
              <thead>
                <tr>
                  <th>Policy (D8 Combined Adverse, Seed 2026)</th>
                  <th>Mean SNR</th>
                  <th>Min SNR</th>
                  <th>P10 SNR</th>
                  <th>Outage Ticks</th>
                  <th>Cap Violations</th>
                  <th>Jain Fairness</th>
                </tr>
              </thead>
              <tbody>
                {(["STATIC_ALLOCATION", "REACTIVE_SELECTION", "FULL_AETHERSENSE"] as const).map(
                  (pol) => {
                    const row = paired[pol];
                    if (!row) return null;
                    return (
                      <tr key={pol}>
                        <td className="mono" style={{ fontWeight: pol === "FULL_AETHERSENSE" ? 600 : 400 }}>
                          {pol}
                        </td>
                        <td className="mono">{fmtNum(Number(row.mean_snr_db), 2, "dB")}</td>
                        <td className="mono">{fmtNum(Number(row.min_snr_db), 2, "dB")}</td>
                        <td className="mono">{fmtNum(Number(row.p10_snr_db), 2, "dB")}</td>
                        <td className="mono">{String(row.outage_entity_ticks ?? "—")}</td>
                        <td className="mono">{String(row.capacity_violations ?? "—")}</td>
                        <td className="mono">{fmtNum(Number(row.jains_fairness_mean), 4)}</td>
                      </tr>
                    );
                  }
                )}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="eng-card" style={{ marginBottom: 20 }}>
            <span className="mono" style={{ fontSize: 12, color: "var(--text-muted)" }}>
              {backendAvailable
                ? "Loading Phase 9.4 experimental evidence from backend..."
                : "Connect to backend to view verified Phase 9.4 paired experimental metrics."}
            </span>
          </div>
        )}

        <button
          type="button"
          className="btn btn-primary"
          onClick={() => onNavigate("/uav")}
        >
          <span>Open Interactive 2D Simulation Workspace</span>
          <ArrowRight size={15} />
        </button>
      </section>
    </main>
  );
}
