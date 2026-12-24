import { useEffect, useState } from "react";
import { AlertTriangle, FlaskConical, Radio, Wifi } from "lucide-react";
import {
  getIndoorBenchmark,
  getPhase12To19Artifacts,
  getUavResearchArtifacts,
  listStoredExperiments,
} from "../services/api/indoor";
import type {
  IndoorBenchmarkReport,
  Phase12To19Response,
  StoredExperimentRecord,
  UavResearchArtifactsResponse,
} from "../types/indoor";

type ResearchTab = "uav" | "indoor" | "phase12_19";

function fmt(v: unknown, digits = 2, suffix = ""): string {
  if (typeof v !== "number" || !Number.isFinite(v)) return "—";
  return `${v.toFixed(digits)}${suffix}`;
}

function readResearchTabFromHash(): ResearchTab {
  const hash = window.location.hash || "";
  const qIdx = hash.indexOf("?");
  if (qIdx >= 0) {
    const params = new URLSearchParams(hash.slice(qIdx + 1));
    const t = params.get("tab");
    if (t === "uav" || t === "indoor" || t === "phase12_19") return t;
  }
  return "uav";
}

export function ResearchValidationPage() {
  const [tab, setTab] = useState<ResearchTab>(readResearchTabFromHash);

  useEffect(() => {
    const onHash = () => setTab(readResearchTabFromHash());
    window.addEventListener("hashchange", onHash);
    window.addEventListener("popstate", onHash);
    return () => {
      window.removeEventListener("hashchange", onHash);
      window.removeEventListener("popstate", onHash);
    };
  }, []);
  const [uavData, setUavData] = useState<UavResearchArtifactsResponse | null>(null);
  const [indoorData, setIndoorData] = useState<IndoorBenchmarkReport | null>(null);
  const [p1219, setP1219] = useState<Phase12To19Response | null>(null);
  const [experiments, setExperiments] = useState<StoredExperimentRecord[]>([]);
  const [indoorHorizon, setIndoorHorizon] = useState<"250ms" | "500ms" | "1000ms">("500ms");
  const [uavScenarioFilter, setUavScenarioFilter] = useState("D8_COMBINED_ADVERSE");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let mounted = true;
    (async () => {
      setLoading(true);
      setError(null);
      const [uRes, iRes, pRes, eRes] = await Promise.allSettled([
        getUavResearchArtifacts(),
        getIndoorBenchmark(),
        getPhase12To19Artifacts(),
        listStoredExperiments(),
      ]);
      if (!mounted) return;
      if (uRes.status === "fulfilled") setUavData(uRes.value);
      if (iRes.status === "fulfilled") setIndoorData(iRes.value);
      if (pRes.status === "fulfilled") setP1219(pRes.value);
      if (eRes.status === "fulfilled") setExperiments(eRes.value.experiments);
      if (uRes.status === "rejected" && iRes.status === "rejected" && pRes.status === "rejected") {
        setError("Could not reach backend research artifact endpoints. Start the FastAPI server to inspect saved benchmark reports.");
      }
      setLoading(false);
    })();
    return () => {
      mounted = false;
    };
  }, []);

  const primaryScenarios = Array.from(
    new Set((uavData?.phase9_4_stats?.primary_n4_rows ?? []).map((r) => r.scenario_id))
  ).sort();
  const filteredUavRows = (uavData?.phase9_4_stats?.primary_n4_rows ?? []).filter(
    (r) => r.scenario_id === uavScenarioFilter
  );

  const horizonEval = indoorData?.forecasting?.horizons?.[indoorHorizon];

  return (
    <main className="container" style={{ paddingTop: 32, paddingBottom: 64 }}>
      <div style={{ marginBottom: 22 }}>
        <div className="section-kicker">SCIENTIFIC EVIDENCE &amp; DATA PROVENANCE</div>
        <h1 className="section-title">Research &amp; Validation</h1>
        <p className="section-lead">
          All metrics displayed below are loaded directly from saved, unmodified simulation benchmark
          artifacts. UAV (28 GHz urban) and Indoor (5 GHz Wi-Fi CSI) results are reported separately
          and must never be conflated.
        </p>
      </div>

      {/* Mandatory Global Scientific Caveats */}
      <div className="caveat-box" style={{ marginBottom: 24 }}>
        <div style={{ display: "flex", alignItems: "center", gap: 7, fontWeight: 600, color: "#fcd34d" }}>
          <AlertTriangle size={15} />
          <span>CRITICAL RESEARCH CAVEATS — SIMULATION-ONLY EVIDENCE</span>
        </div>
        <ul>
          <li>All current evidence is <strong>simulation-only</strong>. No physical UAV, SDR, or Wi-Fi hardware validation has been performed.</li>
          <li>Indoor experiments do <strong>not</strong> establish physical Wi-Fi NIC CSI performance.</li>
          <li><strong>Baseline</strong> indoor closed-loop SNR improvements (<code className="inline-code">Indoor Research</code> tab) must <strong>not</strong> be described as outage prevention because all policies recorded <strong>0 outages</strong> there. Under harder <strong>adverse-regime</strong> stress tests (<code className="inline-code">Phase 12–21 Evidence &amp; Runs</code>: Phase 15 &amp; Phase 20C with door + AP fault + interference), <code className="inline-code">STATIC</code> recorded <strong>128</strong> outage steps (<code className="inline-code">SENSING_PRIORITY</code>: 2) while <code className="inline-code">FULL_INDOOR_AETHERSENSE</code> recorded <strong>0</strong>.</li>
          <li>The Phase 8.6 SNR domain calibration adapter (<code className="inline-code">domain_calibration.py</code>) is a <strong>separate adapter</strong> and is <strong>not</strong> part of the default live Phase 9.4 predictor.</li>
          <li>Unfinished work: physical field/room validation, pure device-free CSI-only localization without auxiliary ranging detections, and 3D ceiling/diffraction indoor ray tracing.</li>
        </ul>
      </div>

      {/* Plain-English Metric Guide */}
      <details className="eng-card" style={{ marginBottom: 20 }}>
        <summary
          className="mono"
          style={{ cursor: "pointer", fontSize: 11.5, color: "var(--accent-cyan)", fontWeight: 600 }}
        >
          PLAIN-ENGLISH METRIC GUIDE (↑ HIGHER BETTER · ↓ LOWER BETTER)
        </summary>
        <div className="grid-3" style={{ marginTop: 12, fontSize: 12, color: "var(--text-secondary)", lineHeight: 1.55 }}>
          <div><strong style={{ color: "var(--text-primary)" }}>Mean / P10 / Min SNR (dB) ↑:</strong> Average, lower-10%, and worst-case link signal clarity.</div>
          <div><strong style={{ color: "var(--text-primary)" }}>Outages / Cap Violations ↓:</strong> Steps below outage threshold or exceeding station drone capacity.</div>
          <div><strong style={{ color: "var(--text-primary)" }}>Jain Fairness (0–1) ↑ &amp; PDR ↑:</strong> How evenly link quality is shared (1 = equal) and fraction of packets delivered.</div>
          <div><strong style={{ color: "var(--text-primary)" }}>F1 / ROC-AUC ↑:</strong> Classification accuracy balance for predicting obstructions or movement (1.0 = perfect).</div>
          <div><strong style={{ color: "var(--text-primary)" }}>Brier / ECE / MAE / RMSE ↓:</strong> Probability calibration error (Brier/ECE) and average prediction error in dB (MAE/RMSE).</div>
          <div><strong style={{ color: "var(--text-primary)" }}>Holm p ↓ / Cohen&apos;s d / ACI Cov:</strong> Statistical significance (adjusted for multiple tests), effect size, and conformal 90% interval coverage (UT = unseen trajectories, UL = unseen layouts).</div>
        </div>
      </details>

      {/* Domain Tabs */}
      <div className="research-tabs" role="tablist" aria-label="Research Domain Tabs" style={{ flexWrap: "wrap" }}>
        <button
          type="button"
          role="tab"
          aria-selected={tab === "uav"}
          className={`research-tab-btn ${tab === "uav" ? "active" : ""}`}
          onClick={() => setTab("uav")}
        >
          <Radio size={15} />
          <span>UAV Research (Phase 8.6 / 9.3 / 9.3.3 / 9.4)</span>
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={tab === "indoor"}
          className={`research-tab-btn indoor ${tab === "indoor" ? "active" : ""}`}
          onClick={() => setTab("indoor")}
        >
          <Wifi size={15} />
          <span>Indoor Research (5 GHz Wi-Fi CSI)</span>
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={tab === "phase12_19"}
          className={`research-tab-btn ${tab === "phase12_19" ? "active" : ""}`}
          onClick={() => setTab("phase12_19")}
        >
          <FlaskConical size={15} />
          <span>Phase 12–21 Evidence &amp; Runs</span>
        </button>
      </div>

      {loading && (
        <div className="eng-card mono" style={{ color: "var(--text-muted)", fontSize: 12.5 }}>
          Loading saved benchmark artifacts from backend...
        </div>
      )}

      {!loading && error && (
        <div className="eng-card" style={{ borderColor: "rgba(239, 68, 68, 0.45)", color: "#fecaca" }}>
          {error}
        </div>
      )}

      {/* TAB 1: UAV RESEARCH */}
      {!loading && tab === "uav" && uavData && (
        <div style={{ display: "flex", flexDirection: "column", gap: 24 }}>
          <div className="grid-4">
            <div className="eng-card">
              <div className="eng-card-header"><span>Primary Episodes</span><span className="badge badge-domain-uav">P9.4</span></div>
              <div className="mono" style={{ fontSize: 22, fontWeight: 700 }}>
                {uavData.phase9_4_stats?.episode_counts?.primary_n4 ?? "—"}
              </div>
              <div style={{ fontSize: 11.5, color: "var(--text-muted)" }}>N=4, 30 paired seeds, D1–D8</div>
            </div>
            <div className="eng-card">
              <div className="eng-card-header"><span>Ablation Episodes</span><span className="badge badge-domain-uav">P9.4</span></div>
              <div className="mono" style={{ fontSize: 22, fontWeight: 700 }}>
                {uavData.phase9_4_stats?.episode_counts?.ablations ?? "—"}
              </div>
              <div style={{ fontSize: 11.5, color: "var(--text-muted)" }}>Paired controlled removals</div>
            </div>
            <div className="eng-card">
              <div className="eng-card-header"><span>Fleet Scaling Runs</span><span className="badge badge-domain-uav">P9.4</span></div>
              <div className="mono" style={{ fontSize: 22, fontWeight: 700 }}>
                {uavData.phase9_4_stats?.episode_counts?.fleet_scale_new ??
                  uavData.phase9_4_stats?.episode_counts?.fleet_scaling ??
                  "—"}
              </div>
              <div style={{ fontSize: 11.5, color: "var(--text-muted)" }}>Fleet sizes N = 2..10</div>
            </div>
            <div className="eng-card">
              <div className="eng-card-header"><span>Hardware Status</span><span className="badge badge-amber">SIM ONLY</span></div>
              <div className="mono" style={{ fontSize: 16, fontWeight: 700, color: "#fbbf24" }}>
                NO HARDWARE
              </div>
              <div style={{ fontSize: 11.5, color: "var(--text-muted)" }}>Cached Sionna RT + 3D mesh</div>
            </div>
          </div>

          {/* Phase 8.6 Forecasting Models */}
          {uavData.phase8_6?.tasks && (
            <section className="eng-card">
              <div className="eng-card-header">
                <span>Phase 8.6 Causal Predictors (1.0 s Horizon — Saved Benchmark)</span>
                <span className="badge">CLASSIFICATION F1 vs SNR MAE/RMSE</span>
              </div>
              <p style={{ margin: "0 0 12px", fontSize: 12.5, color: "var(--text-secondary)" }}>
                Source: <code className="inline-code">simulation/outputs/phase8_6/predictive_models_benchmark.json</code>.
                Note: The separate domain calibration adapter (<code className="inline-code">domain_calibration.py</code>)
                is <strong>not</strong> enabled in the default live Phase 9.4 predictor.
              </p>
              <div className="grid-2">
                {Object.entries(uavData.phase8_6.tasks).map(([key, task]) => {
                  const isReg = key === "future_snr_1s_benchmark";
                  return (
                    <div key={key} style={{ border: "1px solid var(--border-subtle)", borderRadius: 6, padding: 12, background: "var(--bg-panel)" }}>
                      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 8 }}>
                        <span className="mono" style={{ fontSize: 11.5, fontWeight: 600 }}>{task.task}</span>
                        <span className="badge badge-cyan">Selected: {task.selected_model}</span>
                      </div>
                      <div className="table-scroll">
                        <table className="eng-table" style={{ fontSize: 11 }}>
                          <thead>
                            <tr>
                              <th>Model</th>
                              {isReg ? (
                                <>
                                  <th>MAE (dB)</th>
                                  <th>RMSE (dB)</th>
                                  <th>R²</th>
                                </>
                              ) : (
                                <>
                                  <th>F1</th>
                                  <th>ROC-AUC</th>
                                  <th>Brier</th>
                                </>
                              )}
                            </tr>
                          </thead>
                          <tbody>
                            {task.models.map((m) => (
                              <tr key={String(m.model)}>
                                <td className="mono">{String(m.model)}</td>
                                {isReg ? (
                                  <>
                                    <td className="mono">{fmt(m.mae_db, 3)}</td>
                                    <td className="mono">{fmt(m.rmse_db, 3)}</td>
                                    <td className="mono">{fmt(m.r2, 4)}</td>
                                  </>
                                ) : (
                                  <>
                                    <td className="mono">{fmt(m.f1, 4)}</td>
                                    <td className="mono">{fmt(m.roc_auc, 4)}</td>
                                    <td className="mono">{fmt(m.brier_score, 4)}</td>
                                  </>
                                )}
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    </div>
                  );
                })}
              </div>
            </section>
          )}

          {/* Phase 9.4 Primary N=4 Comparison */}
          {uavData.phase9_4_stats?.primary_n4_rows && (
            <section className="eng-card">
              <div className="eng-card-header">
                <span>Phase 9.4 Primary N=4 Policy Comparison (30 Paired Seeds)</span>
                <select
                  className="eng-select"
                  style={{ width: "auto", padding: "3px 8px", fontSize: 11 }}
                  value={uavScenarioFilter}
                  onChange={(e) => setUavScenarioFilter(e.target.value)}
                  aria-label="Filter UAV scenario"
                >
                  {primaryScenarios.map((s) => (
                    <option key={s} value={s}>{s}</option>
                  ))}
                </select>
              </div>
              <div style={{ fontSize: 11, color: "var(--text-muted)", marginBottom: 8 }}>
                &ldquo;—&rdquo; indicates a metric not emitted by the frozen Phase 9.4 summary table for that row. Paired ablation values are computed as <code className="inline-code">FULL_AETHERSENSE − ABL_*</code> (negative Δ SNR means removing the module scored higher on SNR; positive Δ latency means FULL took longer).
              </div>
              <div className="table-scroll">
                <table className="eng-table" style={{ fontSize: 11.5 }}>
                  <thead>
                    <tr>
                      <th>Policy</th>
                      <th>Mean SNR (dB)</th>
                      <th>P10 SNR (dB)</th>
                      <th>Min SNR (dB)</th>
                      <th>Worst-UAV (dB)</th>
                      <th>Jain Fairness</th>
                      <th>Outage Ticks</th>
                      <th>Cap Violations</th>
                      <th>Handovers</th>
                    </tr>
                  </thead>
                  <tbody>
                    {filteredUavRows.map((r) => (
                      <tr key={`${r.scenario_id}-${r.policy}`}>
                        <td className="mono" style={{ color: r.policy === "FULL_AETHERSENSE" ? "var(--accent-cyan)" : undefined }}>
                          {r.policy}
                        </td>
                        <td className="mono">{fmt(r.mean_snr_db, 2)}</td>
                        <td className="mono">{fmt(r.p10_snr_db, 2)}</td>
                        <td className="mono">{fmt(r.min_snr_db, 2)}</td>
                        <td className="mono">{fmt(r.worst_uav_snr_db, 2)}</td>
                        <td className="mono">{fmt(r.jains_fairness, 4)}</td>
                        <td className="mono">{fmt(r.outage_entity_ticks, 2)}</td>
                        <td className="mono">{fmt(r.capacity_violations, 2)}</td>
                        <td className="mono">{fmt(r.handovers, 2)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          )}

          {/* Phase 9.4 Ablation Studies */}
          {uavData.phase9_4_stats?.ablation_rows && (
            <section className="eng-card">
              <div className="eng-card-header">
                <span>Phase 9.4 Controlled Ablations (FULL_AETHERSENSE − ABL_*)</span>
                <span className="badge">PAIRED DIFFERENCES</span>
              </div>
              <div className="table-scroll">
                <table className="eng-table" style={{ fontSize: 11.5 }}>
                  <thead>
                    <tr>
                      <th>Comparison</th>
                      <th>n</th>
                      <th>Δ Mean SNR (dB)</th>
                      <th>Δ Min SNR (dB)</th>
                      <th>Δ Worst-UAV (dB)</th>
                      <th>Δ Cap Violations</th>
                      <th>Δ p95 Latency (ms)</th>
                    </tr>
                  </thead>
                  <tbody>
                    {uavData.phase9_4_stats.ablation_rows.map((r) => (
                      <tr key={r.comparison}>
                        <td className="mono">{r.comparison.replace("FULL_AETHERSENSE_minus_", "− ")}</td>
                        <td className="mono">{r.n_paired_runs ?? "—"}</td>
                        <td className="mono">{fmt(r.mean_snr_db?.mean_diff, 3)}</td>
                        <td className="mono">{fmt(r.min_snr_db?.mean_diff, 3)}</td>
                        <td className="mono">{fmt(r.worst_case_uav_mean_snr_db?.mean_diff, 3)}</td>
                        <td className="mono">{fmt(r.capacity_violations?.mean_diff, 3)}</td>
                        <td className="mono">{fmt(r.tick_latency_p95_ms?.mean_diff, 2)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          )}

          {/* Phase 9.3 Policy Summary & Phase 9.4 Runtime Readiness */}
          <div className="grid-2">
            {uavData.phase9_3?.policy_summary && uavData.phase9_3.policy_summary.length > 0 && (
              <section className="eng-card">
                <div className="eng-card-header">
                  <span>Phase 9.3 Fleet Optimization Summary</span>
                  <span className="badge">phase9_3_benchmark_results.json</span>
                </div>
                <div className="table-scroll">
                  <table className="eng-table" style={{ fontSize: 11 }}>
                    <thead>
                      <tr>
                        <th>Policy</th>
                        <th>Mean SNR</th>
                        <th>Min SNR</th>
                        <th>Cap Viol.</th>
                        <th>Jain</th>
                      </tr>
                    </thead>
                    <tbody>
                      {uavData.phase9_3.policy_summary.map((p, idx) => (
                        <tr key={idx}>
                          <td className="mono">{String(p.policy ?? "—")}</td>
                          <td className="mono">{fmt(p.mean_snr_db, 2)}</td>
                          <td className="mono">{fmt(p.min_snr_db_overall, 2)}</td>
                          <td className="mono">{String(p.total_capacity_violations ?? "—")}</td>
                          <td className="mono">{fmt(p.jains_fairness_mean, 4)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </section>
            )}

            {uavData.phase9_4_runtime_readiness?.fleet_readiness && (
              <section className="eng-card">
                <div className="eng-card-header">
                  <span>Phase 9.4 Uncontended Runtime Readiness (N=2..10)</span>
                  <span className="badge badge-amber">LAPTOP CPU</span>
                </div>
                <div className="table-scroll">
                  <table className="eng-table" style={{ fontSize: 11 }}>
                    <thead>
                      <tr>
                        <th>Fleet N</th>
                        <th>p50 (ms)</th>
                        <th>p95 (ms)</th>
                        <th>p99 (ms)</th>
                        <th>RSS Close (MB)</th>
                      </tr>
                    </thead>
                    <tbody>
                      {uavData.phase9_4_runtime_readiness.fleet_readiness.map((row, idx) => (
                        <tr key={idx}>
                          <td className="mono">N={String(row.fleet_size)}</td>
                          <td className="mono">{fmt(row.tick_p50_ms, 1)}</td>
                          <td className="mono" style={{ color: Number(row.tick_p95_ms) > 250 ? "#fbbf24" : undefined }}>
                            {fmt(row.tick_p95_ms, 1)}
                          </td>
                          <td className="mono">{fmt(row.tick_p99_ms, 1)}</td>
                          <td className="mono">{fmt(row.rss_after_close_mb, 1)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </section>
            )}
          </div>

          <section className="eng-card">
            <div className="eng-card-header">
              <span>UAV Limitations &amp; Hash Preservation</span>
              <span className="badge">PHASE 9.3.3 &amp; 9.4</span>
            </div>
            <ul style={{ margin: 0, paddingLeft: 18, fontSize: 12.5, color: "var(--text-secondary)", lineHeight: 1.65 }}>
              {uavData.caveats.map((c, i) => (
                <li key={i}>{c}</li>
              ))}
            </ul>
          </section>
        </div>
      )}

      {/* TAB 2: INDOOR RESEARCH */}
      {!loading && tab === "indoor" && indoorData && (
        <div style={{ display: "flex", flexDirection: "column", gap: 24 }}>
          <div className="grid-4">
            <div className="eng-card">
              <div className="eng-card-header"><span>Movement Detector F1</span><span className="badge badge-domain-indoor">CLF F1</span></div>
              <div className="mono" style={{ fontSize: 22, fontWeight: 700, color: "#34d399" }}>
                {indoorData.sensing_and_tracking.movement_detector.f1.toFixed(4)}
              </div>
              <div style={{ fontSize: 11.5, color: "var(--text-muted)" }}>
                Prec {indoorData.sensing_and_tracking.movement_detector.precision.toFixed(3)} · Rec {indoorData.sensing_and_tracking.movement_detector.recall.toFixed(3)}
              </div>
            </div>
            <div className="eng-card">
              <div className="eng-card-header"><span>EKF Tracking RMSE</span><span className="badge badge-domain-indoor">POSITION</span></div>
              <div className="mono" style={{ fontSize: 22, fontWeight: 700 }}>
                {indoorData.sensing_and_tracking.ekf_tracking.mean_position_rmse_m.toFixed(3)} m
              </div>
              <div style={{ fontSize: 11.5, color: "var(--text-muted)" }}>
                MAE {indoorData.sensing_and_tracking.ekf_tracking.mean_position_mae_m.toFixed(3)} m · Recall {(indoorData.sensing_and_tracking.ekf_tracking.mean_match_recall * 100).toFixed(1)}%
              </div>
            </div>
            <div className="eng-card">
              <div className="eng-card-header"><span>Train / Held-Out Splits</span><span className="badge">LAYOUTS</span></div>
              <div className="mono" style={{ fontSize: 20, fontWeight: 700 }}>
                {indoorData.forecasting.train_layouts.length} / {indoorData.forecasting.heldout_layouts.length}
              </div>
              <div style={{ fontSize: 11.5, color: "var(--text-muted)" }}>
                Held-out: {indoorData.forecasting.heldout_layouts.join(", ")}
              </div>
            </div>
            <div className="eng-card">
              <div className="eng-card-header"><span>Outages (All Policies)</span><span className="badge badge-amber">NOTE</span></div>
              <div className="mono" style={{ fontSize: 22, fontWeight: 700 }}>
                0
              </div>
              <div style={{ fontSize: 11.5, color: "var(--text-muted)" }}>
                <div>SNR gains ≠ outage prevention</div>
                <div style={{ fontSize: 10.5, marginTop: 2 }}>Baseline: 0 · Adverse P15/20C: STATIC 128</div>
              </div>
            </div>
          </div>

          {/* Sensing & Tracking Details */}
          <div className="grid-2">
            <section className="eng-card">
              <div className="eng-card-header">
                <span>CSI Movement Detection Confusion Matrix</span>
                <span className="badge">CLASSIFICATION</span>
              </div>
              <div className="kv-list">
                <span className="kv-k">TP / FP / TN / FN</span>
                <span className="kv-v">
                  {indoorData.sensing_and_tracking.movement_detector.tp} /{" "}
                  {indoorData.sensing_and_tracking.movement_detector.fp} /{" "}
                  {indoorData.sensing_and_tracking.movement_detector.tn} /{" "}
                  {indoorData.sensing_and_tracking.movement_detector.fn}
                </span>
                <span className="kv-k">Accuracy / F1</span>
                <span className="kv-v">
                  {indoorData.sensing_and_tracking.movement_detector.accuracy.toFixed(4)} /{" "}
                  {indoorData.sensing_and_tracking.movement_detector.f1.toFixed(4)}
                </span>
                <span className="kv-k">False Positive Rate (FPR)</span>
                <span className="kv-v">{(indoorData.sensing_and_tracking.movement_detector.fpr * 100).toFixed(2)}%</span>
                <span className="kv-k">False Negative Rate (FNR)</span>
                <span className="kv-v">{(indoorData.sensing_and_tracking.movement_detector.fnr * 100).toFixed(2)}%</span>
              </div>
            </section>

            <section className="eng-card">
              <div className="eng-card-header">
                <span>EKF Tracking Summary</span>
                <span className="badge">SIM_ISAC_ARRAY + CSI</span>
              </div>
              <div className="kv-list">
                <span className="kv-k">Mean Position RMSE</span>
                <span className="kv-v">{indoorData.sensing_and_tracking.ekf_tracking.mean_position_rmse_m.toFixed(4)} m</span>
                <span className="kv-k">Mean Position MAE</span>
                <span className="kv-v">{indoorData.sensing_and_tracking.ekf_tracking.mean_position_mae_m.toFixed(4)} m</span>
                <span className="kv-k">Match Recall</span>
                <span className="kv-v">{(indoorData.sensing_and_tracking.ekf_tracking.mean_match_recall * 100).toFixed(2)}%</span>
                <span className="kv-k">Mean False Confirmed Tracks</span>
                <span className="kv-v">{indoorData.sensing_and_tracking.ekf_tracking.mean_false_confirmed_tracks.toFixed(2)}</span>
              </div>
              <p style={{ margin: "10px 0 0", fontSize: 11.5, color: "var(--text-muted)" }}>
                Dedicated simulated ranging detections feed the EKF tracker alongside CSI disturbance detection. Pure device-free CSI-only localization is not claimed.
              </p>
            </section>
          </div>

          {/* Forecasting — Unseen Trajectories vs Unseen Layouts */}
          <section className="eng-card">
            <div className="eng-card-header">
              <span>Obstruction Classification (F1) &amp; SNR Regression (MAE/RMSE)</span>
              <div style={{ display: "flex", gap: 6 }}>
                {(["250ms", "500ms", "1000ms"] as const).map((h) => (
                  <button
                    key={h}
                    type="button"
                    className={`btn btn-xs ${indoorHorizon === h ? "btn-primary" : ""}`}
                    onClick={() => setIndoorHorizon(h)}
                  >
                    {h}
                  </button>
                ))}
              </div>
            </div>
            <p style={{ margin: "0 0 12px", fontSize: 12, color: "var(--text-secondary)" }}>
              Train layouts ({indoorData.forecasting.train_layouts.join(", ")}, n={indoorData.forecasting.split_sizes.train}) ·{" "}
              Unseen trajectories (n={indoorData.forecasting.split_sizes.unseen_trajectories}) ·{" "}
              Held-out unseen layouts ({indoorData.forecasting.heldout_layouts.join(", ")}, n={indoorData.forecasting.split_sizes.unseen_layouts}).
            </p>

            {horizonEval && (
              <div className="grid-2">
                {(["unseen_trajectories", "unseen_layouts"] as const).map((splitKey) => (
                  <div key={splitKey} style={{ border: "1px solid var(--border-subtle)", borderRadius: 6, padding: 12, background: "var(--bg-panel)" }}>
                    <div className="eng-card-header" style={{ marginBottom: 8 }}>
                      <span>{splitKey === "unseen_trajectories" ? "Unseen Trajectories" : "Unseen Held-Out Layouts"}</span>
                      <span className={`badge ${splitKey === "unseen_layouts" ? "badge-violet" : "badge-domain-indoor"}`}>
                        {indoorHorizon}
                      </span>
                    </div>

                    <div className="mono" style={{ fontSize: 10.5, color: "var(--text-muted)", marginBottom: 4 }}>
                      OBSTRUCTION CLASSIFICATION (F1 / ROC-AUC / Brier / ECE)
                    </div>
                    <div className="table-scroll" style={{ marginBottom: 12 }}>
                      <table className="eng-table" style={{ fontSize: 11 }}>
                        <thead>
                          <tr><th>Model</th><th>F1</th><th>ROC-AUC</th><th>Brier</th><th>ECE</th></tr>
                        </thead>
                        <tbody>
                          {Object.entries(horizonEval[splitKey].obstruction_classification).map(([m, v]) => (
                            <tr key={m}>
                              <td className="mono">{m}</td>
                              <td className="mono">{v.f1.toFixed(4)}</td>
                              <td className="mono">{v.roc_auc.toFixed(4)}</td>
                              <td className="mono">{v.brier.toFixed(4)}</td>
                              <td className="mono">{v.ece.toFixed(4)}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>

                    <div className="mono" style={{ fontSize: 10.5, color: "var(--text-muted)", marginBottom: 4 }}>
                      SNR REGRESSION (MAE dB / RMSE dB / R²)
                    </div>
                    <div className="table-scroll">
                      <table className="eng-table" style={{ fontSize: 11 }}>
                        <thead>
                          <tr><th>Model</th><th>MAE (dB)</th><th>RMSE (dB)</th><th>R²</th></tr>
                        </thead>
                        <tbody>
                          {Object.entries(horizonEval[splitKey].snr_regression).map(([m, v]) => (
                            <tr key={m}>
                              <td className="mono">{m}</td>
                              <td className="mono">{v.mae_db.toFixed(4)}</td>
                              <td className="mono">{v.rmse_db.toFixed(4)}</td>
                              <td className="mono">{v.r2.toFixed(4)}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </section>

          {/* Closed-Loop Control & Ablations */}
          <section className="eng-card">
            <div className="eng-card-header">
              <span>Closed-Loop Indoor Policy Comparison &amp; Ablations (30 Episodes Each)</span>
              <span className="badge">SNR / PDR / OUTAGES</span>
            </div>
            <div className="table-scroll">
              <table className="eng-table" style={{ fontSize: 11.5 }}>
                <thead>
                  <tr>
                    <th>Policy</th>
                    <th>Mean SNR (dB)</th>
                    <th>P10 SNR (dB)</th>
                    <th>Min SNR (dB)</th>
                    <th>PDR</th>
                    <th>Throughput (Mbps)</th>
                    <th>Jain Fairness</th>
                    <th>Outage Steps</th>
                    <th>Mean Switches</th>
                  </tr>
                </thead>
                <tbody>
                  {Object.entries(indoorData.control_summary_by_policy).map(([pol, v]) => (
                    <tr key={pol}>
                      <td className="mono" style={{ color: pol === "FULL_INDOOR_AETHERSENSE" ? "#34d399" : undefined }}>
                        {pol}
                      </td>
                      <td className="mono">{v.mean_snr_db.toFixed(2)}</td>
                      <td className="mono">{v.p10_snr_db.toFixed(2)}</td>
                      <td className="mono">{v.min_snr_db.toFixed(2)}</td>
                      <td className="mono">{v.pdr.toFixed(4)}</td>
                      <td className="mono">{v.mean_throughput_mbps.toFixed(2)}</td>
                      <td className="mono">{v.jains_fairness.toFixed(4)}</td>
                      <td className="mono">{v.total_outage_device_steps}</td>
                      <td className="mono">{v.mean_switches.toFixed(2)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          {/* Paired Statistical Comparisons */}
          <section className="eng-card">
            <div className="eng-card-header">
              <span>Paired Statistical Comparisons (Indoor Benchmark)</span>
              <span className="badge">WILCOXON + 95% CI</span>
            </div>
            <div className="table-scroll">
              <table className="eng-table" style={{ fontSize: 11.5 }}>
                <thead>
                  <tr>
                    <th>Comparison</th>
                    <th>Mean Diff (B − A)</th>
                    <th>95% CI</th>
                    <th>Wilcoxon p</th>
                    <th>Cohen&apos;s d</th>
                  </tr>
                </thead>
                <tbody>
                  {Object.entries(indoorData.paired_statistical_comparisons).map(([name, c]) => (
                    <tr key={name}>
                      <td className="mono">{name}</td>
                      <td className="mono">{c.mean_diff_b_minus_a >= 0 ? "+" : ""}{c.mean_diff_b_minus_a.toFixed(4)}</td>
                      <td className="mono">[{c.ci95_low.toFixed(4)}, {c.ci95_high.toFixed(4)}]</td>
                      <td className="mono">{c.wilcoxon_p < 0.001 ? c.wilcoxon_p.toExponential(2) : c.wilcoxon_p.toFixed(4)}</td>
                      <td className="mono">{c.cohens_d.toFixed(3)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          {/* Limitations from exact JSON */}
          <section className="eng-card">
            <div className="eng-card-header">
              <span>Indoor Research Limitations (Verbatim from Benchmark Report)</span>
              <span className="badge badge-amber">SIMULATION ONLY</span>
            </div>
            <ul style={{ margin: 0, paddingLeft: 18, fontSize: 12.5, color: "var(--text-secondary)", lineHeight: 1.65 }}>
              {indoorData.limitations.map((lim, i) => (
                <li key={i}>{lim}</li>
              ))}
            </ul>
          </section>
        </div>
      )}

      {/* TAB 3: PHASE 12–15 EVIDENCE & PERSISTED EXPERIMENT RUNS */}
      {!loading && tab === "phase12_19" && (
        <div style={{ display: "flex", flexDirection: "column", gap: 20 }}>
          {p1219 ? (
            <>
              <div className="grid-4">
                <div className="eng-card">
                  <div className="eng-card-header"><span>Baseline Tests</span><span className="badge badge-emerald">P12</span></div>
                  <div className="mono" style={{ fontSize: 20, fontWeight: 700 }}>
                    {p1219.phase12_tests?.backend_pytest?.passed ?? "—"} / {p1219.phase12_tests?.frontend?.vitest_tests_passed ?? "—"}
                  </div>
                  <div style={{ fontSize: 11.5, color: "var(--text-muted)" }}>pytest / vitest passed</div>
                </div>
                <div className="eng-card">
                  <div className="eng-card-header"><span>Scenario Catalogue</span><span className="badge badge-domain-uav">P13</span></div>
                  <div className="mono" style={{ fontSize: 20, fontWeight: 700 }}>
                    {p1219.phase13_catalogue?.uav_scenario_count ?? "—"} / {p1219.phase13_catalogue?.indoor_scenario_count ?? "—"}
                  </div>
                  <div style={{ fontSize: 11.5, color: "var(--text-muted)" }}>UAV / Indoor ({p1219.phase13_catalogue?.indoor_layout_count ?? 5} layouts)</div>
                </div>
                <div className="eng-card">
                  <div className="eng-card-header"><span>UAV Holm Family</span><span className="badge badge-cyan">P15</span></div>
                  <div className="mono" style={{ fontSize: 20, fontWeight: 700 }}>
                    {p1219.phase15_stats?.uav_family_size_corrected ?? "—"}
                  </div>
                  <div style={{ fontSize: 11.5, color: "var(--text-muted)" }}>Paired tests adjusted (p_holm)</div>
                </div>
                <div className="eng-card">
                  <div className="eng-card-header"><span>Stored Runs</span><span className="badge badge-violet">P16</span></div>
                  <div className="mono" style={{ fontSize: 20, fontWeight: 700 }}>
                    {experiments.length}
                  </div>
                  <div style={{ fontSize: 11.5, color: "var(--text-muted)" }}>Persisted simulation records</div>
                </div>
              </div>

              {p1219.phase14_model_comparison?.indoor?.horizons && (
                <section className="eng-card">
                  <div className="eng-card-header">
                    <span>Phase 14 — Indoor Generalization &amp; Conformal 90% Coverage (Zero Leakage)</span>
                    <span className="badge badge-emerald">SNR_DELTA_1 FIXED</span>
                  </div>
                  <div className="table-scroll">
                    <table className="eng-table" style={{ fontSize: 11.5 }}>
                      <thead>
                        <tr>
                          <th>Horizon</th>
                          <th>Unseen-Layout RF F1 (ECE)</th>
                          <th>Unseen-Layout Pers F1</th>
                          <th>Unseen-Layout RF SNR MAE (R²)</th>
                          <th>Conformal 90% Cov (UT / UL)</th>
                          <th>Width (dB)</th>
                        </tr>
                      </thead>
                      <tbody>
                        {(["250ms", "500ms", "1000ms"] as const).map((hk) => {
                          const h = p1219.phase14_model_comparison?.indoor?.horizons?.[hk];
                          const cut = p1219.phase14_calibration?.indoor_calibration_and_conformal?.[hk]?.rf_conformal_90pct_unseen_trajectories;
                          const cul = p1219.phase14_calibration?.indoor_calibration_and_conformal?.[hk]?.rf_conformal_90pct_unseen_layouts;
                          if (!h) return null;
                          const rfO = h.unseen_layouts.obstruction_classification.random_forest;
                          const pO = h.unseen_layouts.obstruction_classification.persistence_gt_cur;
                          const rfS = h.unseen_layouts.snr_regression.random_forest;
                          return (
                            <tr key={hk}>
                              <td className="mono">{hk}</td>
                              <td className="mono">{fmt(rfO?.f1, 4)} ({fmt(rfO?.ece, 4)})</td>
                              <td className="mono">{fmt(pO?.f1, 4)}</td>
                              <td className="mono">{fmt(rfS?.mae_db, 3, " dB")} ({fmt(rfS?.r2, 3)})</td>
                              <td className="mono">
                                {cut ? `${(cut.empirical_coverage * 100).toFixed(1)}%` : "—"} /{" "}
                                {cul ? `${(cul.empirical_coverage * 100).toFixed(1)}%` : "—"}
                              </td>
                              <td className="mono">{fmt(cul?.mean_interval_width_db, 2)}</td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                </section>
              )}

              {p1219.phase15_benchmark?.indoor_experiment?.policy_summary && (
                <section className="eng-card">
                  <div className="eng-card-header">
                    <span>Phase 15 — Adverse-Regime Indoor Benchmark (Zero GT in Control)</span>
                    <span className="badge badge-domain-indoor">DOOR + AP FAULT + INTERFERENCE</span>
                  </div>
                  <div className="table-scroll">
                    <table className="eng-table" style={{ fontSize: 11.5 }}>
                      <thead>
                        <tr>
                          <th>Policy</th>
                          <th>Mean SNR (dB)</th>
                          <th>P10 SNR (dB)</th>
                          <th>PDR</th>
                          <th>Throughput (Mbps)</th>
                          <th>Outage Steps</th>
                          <th>Mean Switches</th>
                        </tr>
                      </thead>
                      <tbody>
                        {Object.entries(p1219.phase15_benchmark.indoor_experiment.policy_summary).map(([pol, v]) => (
                          <tr key={pol}>
                            <td className="mono" style={{ color: pol === "FULL_INDOOR_AETHERSENSE" ? "#34d399" : undefined }}>{pol}</td>
                            <td className="mono">{fmt(v.mean_snr_db, 2)}</td>
                            <td className="mono">{fmt(v.p10_snr_db, 2)}</td>
                            <td className="mono">{fmt(v.pdr, 4)}</td>
                            <td className="mono">{fmt(v.mean_throughput_mbps, 2)}</td>
                            <td className="mono">{v.total_outage_device_steps}</td>
                            <td className="mono">{fmt(v.mean_switches, 2)}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </section>
              )}

              {p1219.phase15_stats?.indoor_paired_comparisons && (
                <section className="eng-card">
                  <div className="eng-card-header">
                    <span>Phase 15 — Indoor Paired Comparisons (Holm-Bonferroni Adjusted)</span>
                    <span className="badge">HOLM-BONFERRONI</span>
                  </div>
                  <div className="table-scroll">
                    <table className="eng-table" style={{ fontSize: 11.5 }}>
                      <thead>
                        <tr>
                          <th>Comparison</th>
                          <th>Mean Diff (B − A)</th>
                          <th>95% CI</th>
                          <th>Raw p</th>
                          <th>Holm p</th>
                          <th>Cohen&apos;s d</th>
                        </tr>
                      </thead>
                      <tbody>
                        {Object.entries(p1219.phase15_stats.indoor_paired_comparisons).map(([name, c]) => (
                          <tr key={name}>
                            <td className="mono">{name}</td>
                            <td className="mono">{c.mean_diff_b_minus_a >= 0 ? "+" : ""}{c.mean_diff_b_minus_a.toFixed(4)}</td>
                            <td className="mono">[{c.ci95_low.toFixed(3)}, {c.ci95_high.toFixed(3)}]</td>
                            <td className="mono">{c.wilcoxon_p_raw < 0.001 ? c.wilcoxon_p_raw.toExponential(2) : c.wilcoxon_p_raw.toFixed(4)}</td>
                            <td className="mono">{c.wilcoxon_p_holm_bonferroni < 0.001 ? c.wilcoxon_p_holm_bonferroni.toExponential(2) : c.wilcoxon_p_holm_bonferroni.toFixed(4)}</td>
                            <td className="mono">{c.paired_cohens_d.toFixed(3)}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </section>
              )}

              {p1219.phase20_generalization?.stage_20a_snr_generalization?.horizons && (
                <section className="eng-card">
                  <div className="eng-card-header">
                    <span>Phase 20A &amp; 20B — Shift-Invariant Delta-SNR &amp; Causal ACI Calibration</span>
                    <span className="badge badge-emerald">CONFORMAL 90.1–90.8%</span>
                  </div>
                  <p style={{ margin: "0 0 8px", fontSize: 12, color: "var(--text-secondary)" }}>
                    Absolute-SNR RF relies 76–94% on raw room signal level and collapses under <code className="inline-code">-82 dBm</code> interference.
                    Shift-invariant Delta-SNR eliminates the collapse while causal ACI restores nominal 90% coverage. On clean unseen rooms, observed persistence still leads scalar SNR MAE.
                  </p>
                  <div className="table-scroll">
                    <table className="eng-table" style={{ fontSize: 11.5 }}>
                      <thead>
                        <tr>
                          <th>Horizon</th>
                          <th>Pers MAE</th>
                          <th>Abs-RF MAE (Intf)</th>
                          <th>Delta-Ridge MAE (Intf)</th>
                          <th>Abs-RF Cov UL / Intf</th>
                          <th>Causal ACI Cov UL / Intf (Width)</th>
                        </tr>
                      </thead>
                      <tbody>
                        {(["250ms", "500ms", "1000ms"] as const).map((hk) => {
                          const ha = p1219.phase20_generalization?.stage_20a_snr_generalization?.horizons?.[hk];
                          const hb = p1219.phase20_generalization?.stage_20b_conformal_calibration?.horizons?.[hk];
                          if (!ha || !hb) return null;
                          return (
                            <tr key={hk}>
                              <td className="mono">{hk}</td>
                              <td className="mono">{fmt(ha.unseen_layouts.persistence?.mae_db, 3, " dB")}</td>
                              <td className="mono">
                                {fmt(ha.unseen_layouts.rf_absolute?.mae_db, 2)} ({fmt(ha["unseen_layouts_interference_-82dBm"].rf_absolute?.mae_db, 2)})
                              </td>
                              <td className="mono" style={{ color: "#34d399" }}>
                                {fmt(ha.unseen_layouts.ridge_delta_invariant?.mae_db, 2)} ({fmt(ha["unseen_layouts_interference_-82dBm"].ridge_delta_invariant?.mae_db, 2)})
                              </td>
                              <td className="mono">
                                {(hb.abs_rf_split_conformal.unseen_layouts.empirical_coverage * 100).toFixed(1)}% /{" "}
                                <span style={{ color: "#f87171" }}>
                                  {(hb.abs_rf_split_conformal.unseen_layouts_interference.empirical_coverage * 100).toFixed(1)}%
                                </span>
                              </td>
                              <td className="mono" style={{ color: "#34d399" }}>
                                {(hb.delta_rf_causal_aci.unseen_layouts.empirical_coverage * 100).toFixed(1)}% /{" "}
                                {(hb.delta_rf_causal_aci.unseen_layouts_interference.empirical_coverage * 100).toFixed(1)}% ({fmt(hb.delta_rf_causal_aci.unseen_layouts.mean_width_db, 2)} dB)
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                </section>
              )}

              {p1219.phase20_generalization?.stage_20c_sensing_comm_tradeoff?.summary_by_policy && (
                <section className="eng-card">
                  <div className="eng-card-header">
                    <span>Phase 20C — Sensing vs. Communication Pareto Frontier</span>
                    <span className="badge badge-domain-indoor">MULTI-AP PASSIVE SENSING</span>
                  </div>
                  <div className="table-scroll">
                    <table className="eng-table" style={{ fontSize: 11.5 }}>
                      <thead>
                        <tr>
                          <th>Policy</th>
                          <th>Mean SNR (dB)</th>
                          <th>P10 SNR (dB)</th>
                          <th>Outage Steps</th>
                          <th>Movement F1</th>
                          <th>FPR</th>
                          <th>Switches</th>
                        </tr>
                      </thead>
                      <tbody>
                        {Object.entries(p1219.phase20_generalization.stage_20c_sensing_comm_tradeoff.summary_by_policy).map(([pol, v]) => (
                          <tr key={pol}>
                            <td className="mono" style={{ color: pol === "MULTI_AP_CSI_SENSING" ? "#34d399" : undefined }}>{pol}</td>
                            <td className="mono">{fmt(v.mean_snr_db, 2)}</td>
                            <td className="mono">{fmt(v.p10_snr_db, 2)}</td>
                            <td className="mono">{v.total_outage_steps}</td>
                            <td className="mono" style={{ fontWeight: pol === "MULTI_AP_CSI_SENSING" ? 700 : 400 }}>{fmt(v.movement_f1, 4)}</td>
                            <td className="mono">{fmt(v.movement_fpr, 4)}</td>
                            <td className="mono">{fmt(v.mean_switches, 2)}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </section>
              )}

              {p1219.phase21_dataset_manifest && (
                <section className="eng-card">
                  <div className="eng-card-header">
                    <span>Phase 21 — Frozen Dataset Manifest &amp; Reproducibility</span>
                    <span className="badge badge-emerald">
                      {p1219.phase21_dataset_manifest.indoor_5ghz_csi?.layout_split_disjoint ? "SPLITS DISJOINT" : "CHECK SPLITS"}
                    </span>
                  </div>
                  <div className="mono" style={{ fontSize: 11.5, color: "var(--text-secondary)" }}>
                    Manifest: {p1219.phase21_dataset_manifest.manifest_version} · Frozen UAV datasets:{" "}
                    {p1219.phase21_dataset_manifest.uav_28ghz?.frozen_files?.length ?? 0} · Commit:{" "}
                    {p1219.phase21_dataset_manifest.git_commit?.slice(0, 8) ?? "—"}
                  </div>
                </section>
              )}

              <section className="eng-card">
                <div className="eng-card-header">
                  <span>Persisted Experiment Runs (/api/research/experiments)</span>
                  <span className="badge">{experiments.length} RECORDS</span>
                </div>
                {experiments.length === 0 ? (
                  <p style={{ margin: 0, fontSize: 12.5, color: "var(--text-muted)" }}>
                    All benchmark tables above are loaded from saved, unmodified simulation files. No custom user-submitted experiment runs have been persisted yet.{" "}
                    <span style={{ fontSize: 11.5 }}>
                      (Developers can store custom runs via <code className="inline-code">POST /api/research/experiments</code>.)
                    </span>
                  </p>
                ) : (
                  <div className="table-scroll">
                    <table className="eng-table" style={{ fontSize: 11.5 }}>
                      <thead>
                        <tr>
                          <th>ID</th>
                          <th>Domain</th>
                          <th>Scenario</th>
                          <th>Policy</th>
                          <th>Seed</th>
                          <th>Status</th>
                        </tr>
                      </thead>
                      <tbody>
                        {experiments.map((e) => (
                          <tr key={e.experiment_id}>
                            <td className="mono">{e.experiment_id}</td>
                            <td className="mono">{e.domain}</td>
                            <td className="mono">{e.scenario_id}</td>
                            <td className="mono">{e.policy}</td>
                            <td className="mono">{e.seed}</td>
                            <td><span className="badge">{e.status}</span></td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </section>
            </>
          ) : (
            <div className="eng-card mono" style={{ color: "var(--text-muted)", fontSize: 12.5 }}>
              Phase 12–15 artifacts unavailable from backend.
            </div>
          )}
        </div>
      )}
    </main>
  );
}
