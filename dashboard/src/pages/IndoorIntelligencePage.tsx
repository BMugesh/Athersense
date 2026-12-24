import { useEffect, useState } from "react";
import {
  Activity,
  ArrowRight,
  Pause,
  Play,
  RotateCcw,
  ShieldAlert,
  ShieldCheck,
  SkipForward,
  Wifi,
} from "lucide-react";
import { CsiSubcarrierChart, IndoorHistoryChart } from "../components/indoor/CsiWaveformChart";
import { IndoorRoomCanvas } from "../components/indoor/IndoorRoomCanvas";
import { useIndoorBackend } from "../hooks/useIndoorBackend";
import type { PrimaryRoute } from "../types/aethersense";

interface IndoorIntelligencePageProps {
  onNavigate: (route: PrimaryRoute, query?: string) => void;
}

type IndoorInspectorTab = "csi" | "control" | "tracking";

export function IndoorIntelligencePage({ onNavigate }: IndoorIntelligencePageProps) {
  const indoor = useIndoorBackend(true);
  const { catalog, state, busy, available, probed, error } = indoor;

  const [playing, setPlaying] = useState(false);
  const [selectedClientId, setSelectedClientId] = useState("");
  const [activeTab, setActiveTab] = useState<IndoorInspectorTab>("csi");

  const [showCoverage, setShowCoverage] = useState(true);
  const [showReflections, setShowReflections] = useState(true);
  const [showGroundTruthActors, setShowGroundTruthActors] = useState(true);
  const [showDetections, setShowDetections] = useState(true);

  const effectiveClientId =
    selectedClientId && state?.links.some((l) => l.client_id === selectedClientId)
      ? selectedClientId
      : (state?.links.find((l) => l.risk_forecast.obstructed_prob >= 0.45)?.client_id ??
        state?.links[0]?.client_id ??
        "");

  // Clean interval playback with teardown
  useEffect(() => {
    if (!playing || !available) return;
    const id = window.setInterval(() => {
      if (!busy) {
        void indoor.step(1);
      }
    }, 650);
    return () => window.clearInterval(id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [playing, available, busy]);

  const selectedLink = state?.links.find((l) => l.client_id === effectiveClientId) ?? state?.links[0];
  const selectedCsiFrame =
    state?.csi_frames.find((f) => f.client_id === effectiveClientId) ?? state?.primary_csi_frame ?? null;
  const currentScenario = catalog?.scenarios.find((s) => s.scenario_id === state?.scenario_type);
  const riskHigh = Boolean(selectedLink && selectedLink.risk_forecast.obstructed_prob >= 0.45);
  const switchProposed = Boolean(
    selectedLink &&
      (selectedLink.decision.proposed_ap_id !== selectedLink.prev_ap_id ||
        selectedLink.decision.proposed_beam_idx !== selectedLink.prev_beam_idx)
  );

  return (
    <main className="indoor-workspace">
      {/* Simulation Transparency Strip */}
      <div className="mode-transparency-strip">
        <div style={{ display: "flex", flexWrap: "wrap", gap: 10, alignItems: "center" }}>
          <h1
            className="mono"
            style={{ margin: 0, fontSize: 11, fontWeight: 600, letterSpacing: "0.06em" }}
          >
            <Wifi size={12} style={{ verticalAlign: "-2px", marginRight: 5 }} />
            INDOOR 5 GHZ WI-FI CSI · SIMULATION MODE
          </h1>
          <span className="badge badge-amber">SIMULATED CSI</span>
          <span className="badge badge-amber">HARDWARE NOT CONNECTED</span>
          {state && state.ground_truth_accessed_in_control === false && (
            <span className="badge badge-emerald">ZERO-GT CONTROL</span>
          )}
          {state && (
            <span
              className={`badge ${state.is_heldout_layout ? "badge-violet" : "badge-domain-indoor"}`}
            >
              {state.is_heldout_layout ? "HELD-OUT EVALUATION LAYOUT" : "TRAINING / IN-DOMAIN LAYOUT"}
            </span>
          )}
          {state?.lifecycle_state && (
            <span className="badge">{state.lifecycle_state}</span>
          )}
        </div>
        <button
          type="button"
          className="btn btn-xs"
          onClick={() => onNavigate("/research", "tab=indoor")}
        >
          Indoor Research &amp; Benchmarks
        </button>
      </div>

      {/* Top Controls Toolbar */}
      <div className="sim-toolbar">
        <div className="sim-toolbar-group">
          <button
            type="button"
            className="btn btn-sm btn-primary"
            disabled={!available || busy}
            onClick={() => setPlaying((p) => !p)}
          >
            {playing ? <Pause size={14} /> : <Play size={14} />}
            <span>{playing ? "Pause" : "Start"}</span>
          </button>
          <button
            type="button"
            className="btn btn-sm"
            disabled={!available || busy}
            onClick={() => void indoor.step(1)}
          >
            <SkipForward size={14} />
            <span>Step</span>
          </button>
          <button
            type="button"
            className="btn btn-sm"
            disabled={!available || busy}
            onClick={() => {
              setPlaying(false);
              void indoor.reset({});
            }}
          >
            <RotateCcw size={14} />
            <span>Reset</span>
          </button>
          {state && (
            <span className="mono" style={{ fontSize: 11.5, color: "var(--text-secondary)", marginLeft: 4 }}>
              Tick {state.tick} / {state.total_steps - 1} · t = {state.timestamp_s.toFixed(2)} s
            </span>
          )}
        </div>

        <div className="sim-toolbar-group">
          <label className="mono" style={{ fontSize: 10.5, color: "var(--text-muted)" }}>
            Layout
            <select
              className="eng-select"
              style={{ width: "auto", marginLeft: 6, padding: "4px 8px", fontSize: 11.5 }}
              value={state?.layout_id ?? "SMART_OFFICE"}
              disabled={!available || busy}
              onChange={(e) => {
                setPlaying(false);
                void indoor.reset({ layout_id: e.target.value });
              }}
              aria-label="Indoor room layout"
            >
              {(catalog?.layouts ?? []).map((l) => (
                <option key={l.layout_id} value={l.layout_id}>
                  {l.layout_id} {l.is_heldout_layout ? "[HELD-OUT]" : "[TRAIN]"}
                </option>
              ))}
            </select>
          </label>

          <label className="mono" style={{ fontSize: 10.5, color: "var(--text-muted)" }}>
            Scenario
            <select
              className="eng-select"
              style={{ width: "auto", marginLeft: 6, padding: "4px 8px", fontSize: 11.5 }}
              value={state?.scenario_type ?? "SINGLE_PERSON_CROSSING"}
              disabled={!available || busy}
              onChange={(e) => {
                setPlaying(false);
                void indoor.reset({ scenario_type: e.target.value });
              }}
              aria-label="Human movement scenario"
            >
              {(catalog?.scenarios ?? []).map((s) => (
                <option key={s.scenario_id} value={s.scenario_id}>
                  {s.name}
                </option>
              ))}
            </select>
          </label>

          <label className="mono" style={{ fontSize: 10.5, color: "var(--text-muted)" }}>
            Horizon
            <select
              className="eng-select"
              style={{ width: "auto", marginLeft: 6, padding: "4px 8px", fontSize: 11.5 }}
              value={String(state?.horizon_s ?? 0.5)}
              disabled={!available || busy}
              onChange={(e) => void indoor.configure({ horizon_s: Number(e.target.value) })}
              aria-label="Prediction horizon"
            >
              {(catalog?.horizons_s ?? [0.25, 0.5, 1.0]).map((h) => (
                <option key={h} value={String(h)}>
                  {Math.round(h * 1000)} ms
                </option>
              ))}
            </select>
          </label>
        </div>
      </div>

      {/* Disconnected / Error Banner */}
      {error && (
        <div
          style={{
            padding: "8px 14px",
            background: "rgba(239, 68, 68, 0.12)",
            borderBottom: "1px solid rgba(239, 68, 68, 0.35)",
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            fontSize: 12.5,
            color: "#fecaca",
          }}
        >
          <span>Indoor API Error: {error}</span>
          <button type="button" className="btn btn-xs" onClick={indoor.clearError}>
            Dismiss
          </button>
        </div>
      )}

      {!available && probed ? (
        <div className="container" style={{ paddingTop: 48, paddingBottom: 48 }}>
          <div className="eng-card" style={{ borderColor: "rgba(239, 68, 68, 0.4)" }}>
            <div className="eng-card-header" style={{ color: "#fca5a5" }}>
              <span>Indoor Wi-Fi Backend Unavailable</span>
              <span className="badge badge-red">DISCONNECTED</span>
            </div>
            <p style={{ margin: "0 0 14px", fontSize: 13.5, color: "var(--text-secondary)" }}>
              Could not reach <code className="inline-code">/api/indoor/catalog</code> and{" "}
              <code className="inline-code">/api/indoor/state</code>. AetherSense never fabricates
              live indoor CSI data when disconnected. Start the backend server (
              <code className="inline-code">python run_aethersense.py serve</code>) and retry.
            </p>
            <button type="button" className="btn btn-primary btn-sm" onClick={() => void indoor.refresh()}>
              Retry Connection
            </button>
          </div>
        </div>
      ) : !state ? (
        <div className="container mono" style={{ padding: 48, color: "var(--text-muted)", fontSize: 13 }}>
          Loading simulated indoor Wi-Fi CSI environment...
        </div>
      ) : (
        <>
          {/* Main 3-Column Indoor Workspace */}
          <div className="indoor-body-grid">
            {/* Left Sidebar — Environment, Layers, Controller Policy & APs */}
            <aside className="sim-side-panel">
              <div className="eng-card" style={{ padding: 12 }}>
                <div className="eng-card-header" style={{ marginBottom: 8 }}>
                  <span>Sensing Pipeline Flow</span>
                  <Activity size={13} color="#34d399" />
                </div>
                <div className="mono" style={{ fontSize: 10.5, color: "var(--text-secondary)", lineHeight: 1.65 }}>
                  <div>1. Human Movement ({state.isolated_ground_truth_actors.length} actor)</div>
                  <div style={{ color: selectedLink?.disturbance.disturbance_detected ? "#fbbf24" : "#34d399" }}>
                    → 2. CSI Variation ({selectedLink?.disturbance.combined_score.toFixed(2) ?? "—"})
                  </div>
                  <div>
                    → 3. Movement Detection (
                    {selectedLink?.disturbance.disturbance_detected
                      ? "DETECTED"
                      : selectedLink?.risk_forecast.persistent_blockage
                        ? "QUIET · STATIONARY BLOCKER"
                        : "QUIET"}
                    )
                  </div>
                  <div>
                    → 4. EKF Tracking ({state.metrics_summary.confirmed_tracks} confirmed)
                  </div>
                  <div style={{ color: riskHigh ? "#fbbf24" : "var(--text-secondary)" }}>
                    → 5. Obstruction Risk ({selectedLink ? `${(selectedLink.risk_forecast.obstructed_prob * 100).toFixed(0)}%` : "—"})
                  </div>
                </div>
              </div>

              <div className="eng-card" style={{ padding: 12 }}>
                <div className="eng-card-header" style={{ marginBottom: 8 }}>
                  <span>Selected Client</span>
                </div>
                <select
                  className="eng-select"
                  value={effectiveClientId}
                  onChange={(e) => setSelectedClientId(e.target.value)}
                  aria-label="Inspect indoor client device"
                >
                  {state.links.map((l) => (
                    <option key={l.client_id} value={l.client_id}>
                      {l.client_id} ({l.serving_ap_id} · {l.serving_path_type})
                    </option>
                  ))}
                </select>
                {currentScenario && (
                  <p style={{ margin: "8px 0 0", fontSize: 11.5, color: "var(--text-muted)", lineHeight: 1.45 }}>
                    {currentScenario.description}
                  </p>
                )}
              </div>

              <div className="eng-card" style={{ padding: 12 }}>
                <div className="eng-card-header" style={{ marginBottom: 8 }}>
                  <span>Controller Toggles</span>
                </div>
                <div style={{ display: "flex", flexDirection: "column", gap: 7, fontSize: 12 }}>
                  <label style={{ display: "flex", alignItems: "center", gap: 8, cursor: "pointer" }}>
                    <input
                      type="checkbox"
                      checked={state.use_prediction}
                      onChange={(e) => void indoor.configure({ use_prediction: e.target.checked })}
                    />
                    <span>Predictive Risk Adaptation</span>
                  </label>
                  <label style={{ display: "flex", alignItems: "center", gap: 8, cursor: "pointer" }}>
                    <input
                      type="checkbox"
                      checked={state.enable_safety_gate}
                      onChange={(e) => void indoor.configure({ enable_safety_gate: e.target.checked })}
                    />
                    <span>Deterministic SafetyGate</span>
                  </label>
                  <label style={{ display: "flex", alignItems: "center", gap: 8, cursor: "pointer" }}>
                    <input
                      type="checkbox"
                      checked={state.include_reflections}
                      onChange={(e) => void indoor.reset({ include_reflections: e.target.checked })}
                    />
                    <span>Single-Bounce Wall Reflections</span>
                  </label>
                  <label style={{ display: "flex", alignItems: "center", gap: 8, cursor: "pointer" }}>
                    <input
                      type="checkbox"
                      checked={state.simulate_switch_failure}
                      onChange={(e) => void indoor.configure({ simulate_switch_failure: e.target.checked })}
                    />
                    <span>Inject Switch Failure (Rollback Test)</span>
                  </label>
                  <label style={{ display: "flex", flexDirection: "column", gap: 4, marginTop: 4 }}>
                    <span className="mono" style={{ fontSize: 10.5, color: "var(--text-muted)" }}>
                      Co-Channel Interference:{" "}
                      {state.interference_dbm != null ? `${state.interference_dbm.toFixed(0)} dBm` : "Off (Thermal Only)"}
                    </span>
                    <select
                      className="eng-select"
                      style={{ fontSize: 11.5, padding: "4px 6px" }}
                      value={state.interference_dbm != null ? String(Math.round(state.interference_dbm)) : "off"}
                      onChange={(e) => {
                        const val = e.target.value;
                        if (val === "off") {
                          void indoor.configure({ clear_interference: true });
                        } else {
                          void indoor.configure({ interference_dbm: Number(val) });
                        }
                      }}
                      aria-label="Co-channel interference level"
                    >
                      <option value="off">Off (Thermal Noise Only)</option>
                      <option value="-82">Moderate (-82 dBm)</option>
                      <option value="-78">Strong (-78 dBm)</option>
                      <option value="-72">Severe (-72 dBm)</option>
                    </select>
                  </label>
                </div>
              </div>

              <div className="eng-card" style={{ padding: 12 }}>
                <div className="eng-card-header" style={{ marginBottom: 8 }}>
                  <span>Canvas Layers</span>
                </div>
                <div style={{ display: "flex", flexDirection: "column", gap: 6, fontSize: 12 }}>
                  <label style={{ display: "flex", alignItems: "center", gap: 8, cursor: "pointer" }}>
                    <input type="checkbox" checked={showCoverage} onChange={(e) => setShowCoverage(e.target.checked)} />
                    <span>Signal Coverage Heatmap</span>
                  </label>
                  <label style={{ display: "flex", alignItems: "center", gap: 8, cursor: "pointer" }}>
                    <input type="checkbox" checked={showReflections} onChange={(e) => setShowReflections(e.target.checked)} />
                    <span>Reflected Wall Paths</span>
                  </label>
                  <label style={{ display: "flex", alignItems: "center", gap: 8, cursor: "pointer" }}>
                    <input type="checkbox" checked={showGroundTruthActors} onChange={(e) => setShowGroundTruthActors(e.target.checked)} />
                    <span>Simulated Ground-Truth People</span>
                  </label>
                  <label style={{ display: "flex", alignItems: "center", gap: 8, cursor: "pointer" }}>
                    <input type="checkbox" checked={showDetections} onChange={(e) => setShowDetections(e.target.checked)} />
                    <span>Ranging Detections &amp; Clutter</span>
                  </label>
                </div>
              </div>

              <div className="eng-card" style={{ padding: 12 }}>
                <div className="eng-card-header" style={{ marginBottom: 8 }}>
                  <span>Wi-Fi Access Points (5 GHz)</span>
                </div>
                <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
                  {state.layout.access_points.map((ap) => (
                    <div
                      key={ap.ap_id}
                      style={{
                        display: "flex",
                        justifyContent: "space-between",
                        fontSize: 11.5,
                        padding: "5px 7px",
                        borderRadius: 4,
                        background: "var(--bg-panel)",
                        border: "1px solid var(--border-subtle)",
                      }}
                    >
                      <span className="mono" style={{ color: "#34d399" }}>{ap.ap_id}</span>
                      <span className="mono" style={{ color: "var(--text-secondary)" }}>
                        Load {state.ap_loads[ap.ap_id] ?? 0}/{ap.max_devices} · {ap.tx_power_dbm} dBm
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            </aside>

            {/* Center 2D Top-Down Indoor Room Stage */}
            <section className="indoor-canvas-stage" aria-label="Indoor 2D Room Visualization">
              {selectedLink && (riskHigh || switchProposed) && (
                <div
                  style={{
                    padding: "7px 14px",
                    background: selectedLink.decision.safety_approved
                      ? "rgba(16, 185, 129, 0.1)"
                      : "rgba(139, 92, 246, 0.12)",
                    borderBottom: "1px solid var(--border-subtle)",
                    display: "flex",
                    flexWrap: "wrap",
                    justifyContent: "space-between",
                    alignItems: "center",
                    gap: 8,
                    fontSize: 11.5,
                  }}
                >
                  <span className="mono">
                    {riskHigh ? "OBSTRUCTION RISK" : "OPTIMIZATION PROPOSAL"} · {selectedLink.client_id}:{" "}
                    {selectedLink.prev_ap_id} B{selectedLink.prev_beam_idx}
                    <ArrowRight size={12} style={{ verticalAlign: "-2px", margin: "0 5px" }} />
                    {selectedLink.decision.proposed_ap_id} B{selectedLink.decision.proposed_beam_idx} (
                    {selectedLink.decision.selected_path_type})
                  </span>
                  <span
                    className={`badge ${
                      selectedLink.decision.safety_approved ? "badge-emerald" : "badge-violet"
                    }`}
                  >
                    SAFETYGATE: {selectedLink.decision.safety_approved ? "APPROVED" : "REJECTED"}
                  </span>
                </div>
              )}

              <div className="indoor-canvas-wrap">
                <IndoorRoomCanvas
                  state={state}
                  selectedClientId={effectiveClientId}
                  onSelectClient={setSelectedClientId}
                  showCoverage={showCoverage}
                  showReflections={showReflections}
                  showGroundTruthActors={showGroundTruthActors}
                  showDetections={showDetections}
                />
              </div>

              <div className="sim-canvas-legend">
                <div style={{ display: "flex", flexWrap: "wrap", gap: 12 }}>
                  <span><span style={{ color: "#22d3ee" }}>━</span> Direct LoS</span>
                  <span><span style={{ color: "#10b981" }}>━</span> Active / Reflected Path</span>
                  <span><span style={{ color: "#f59e0b" }}>●</span> Human (GT, Isolated)</span>
                  <span><span style={{ color: "#22d3ee" }}>□</span> EKF Track + Std</span>
                  <span><span style={{ color: "#f43f5e" }}>●</span> Clutter</span>
                </div>
                <span className="mono" style={{ fontSize: 10 }}>
                  Rays never bend arbitrarily — direct + single-bounce specular wall reflections only
                </span>
              </div>
            </section>

            {/* Right Inspector */}
            <aside className="sim-side-panel">
              <div className="panel-tabs" role="tablist" aria-label="Indoor inspector tabs">
                <button
                  type="button"
                  role="tab"
                  aria-selected={activeTab === "csi"}
                  className={`panel-tab ${activeTab === "csi" ? "active" : ""}`}
                  onClick={() => setActiveTab("csi")}
                >
                  CSI &amp; Sensing
                </button>
                <button
                  type="button"
                  role="tab"
                  aria-selected={activeTab === "control"}
                  className={`panel-tab ${activeTab === "control" ? "active" : ""}`}
                  onClick={() => setActiveTab("control")}
                >
                  Predict &amp; Control
                </button>
                <button
                  type="button"
                  role="tab"
                  aria-selected={activeTab === "tracking"}
                  className={`panel-tab ${activeTab === "tracking" ? "active" : ""}`}
                  onClick={() => setActiveTab("tracking")}
                >
                  Tracking &amp; Stats
                </button>
              </div>

              {activeTab === "csi" && (
                <>
                  <div className="eng-card" style={{ padding: 11, borderColor: "rgba(16, 185, 129, 0.3)" }}>
                    <div className="mono" style={{ fontSize: 10, color: "#34d399", marginBottom: 4 }}>
                      WHAT IS CSI? (SIMULATED)
                    </div>
                    <p style={{ margin: 0, fontSize: 11.5, color: "var(--text-secondary)", lineHeight: 1.5 }}>
                      Channel State Information (CSI) describes how a Wi-Fi wave changes across 30
                      OFDM sub-channels as it travels between transmitter and receiver. Amplitude
                      reflects signal strength, phase reflects timing shifts, and RMS delay spread
                      reflects multipath bouncing — together revealing nearby movement.
                    </p>
                  </div>

                  <div className="eng-card" style={{ padding: 11 }}>
                    <div className="eng-card-header" style={{ marginBottom: 8 }}>
                      <span>CSI Amplitude ({selectedCsiFrame?.ap_id ?? "—"})</span>
                      <span className="badge badge-amber">SIMULATED</span>
                    </div>
                    <CsiSubcarrierChart frame={selectedCsiFrame} mode="amplitude" />
                  </div>

                  <div className="eng-card" style={{ padding: 11 }}>
                    <div className="eng-card-header" style={{ marginBottom: 8 }}>
                      <span>CSI Unwrapped Phase (rad)</span>
                      <span className="badge">30 SUBC</span>
                    </div>
                    <CsiSubcarrierChart frame={selectedCsiFrame} mode="phase" />
                  </div>

                  <div className="eng-card" style={{ padding: 11 }}>
                    <div className="eng-card-header" style={{ marginBottom: 8 }}>
                      <span>Link Measurements &amp; Disturbance</span>
                    </div>
                    <div className="kv-list">
                      <span className="kv-k">RSSI</span>
                      <span className="kv-v">
                        {selectedCsiFrame?.rssi_dbm !== null && selectedCsiFrame?.rssi_dbm !== undefined
                          ? `${selectedCsiFrame.rssi_dbm.toFixed(1)} dBm`
                          : "MISSING"}
                      </span>
                      <span className="kv-k">SNR</span>
                      <span className="kv-v">
                        {selectedCsiFrame?.snr_db !== null && selectedCsiFrame?.snr_db !== undefined
                          ? `${selectedCsiFrame.snr_db.toFixed(1)} dB`
                          : "MISSING"}
                      </span>
                      <span className="kv-k">RMS Delay Spread</span>
                      <span className="kv-v">
                        {selectedCsiFrame?.rms_delay_spread_ns !== null && selectedCsiFrame?.rms_delay_spread_ns !== undefined
                          ? `${selectedCsiFrame.rms_delay_spread_ns.toFixed(1)} ns`
                          : "—"}
                      </span>
                      <span className="kv-k">Movement Detected</span>
                      <span
                        className="kv-v"
                        style={{ color: selectedLink?.disturbance.disturbance_detected ? "#fbbf24" : "#34d399" }}
                      >
                        {selectedLink?.disturbance.disturbance_detected ? "YES" : "NO"}
                      </span>
                      <span className="kv-k">Amp / Phase / RSSI Δ</span>
                      <span className="kv-v">
                        {selectedLink
                          ? `${selectedLink.disturbance.amplitude_var_score.toFixed(2)} / ${selectedLink.disturbance.phase_var_score.toFixed(2)} / ${selectedLink.disturbance.rssi_delta_db.toFixed(1)} dB`
                          : "—"}
                      </span>
                      <span className="kv-k" title="Simulated CSI frame arrival status (independent of SNR)">
                        Packet Status
                      </span>
                      <span className="kv-v" title={selectedCsiFrame?.is_delayed ? "Simulated frame arrived with extra latency" : undefined}>
                        {selectedCsiFrame?.is_missing
                          ? "DROPPED"
                          : selectedCsiFrame?.is_delayed
                            ? "DELAYED (latency)"
                            : "NOMINAL"}
                      </span>
                    </div>
                  </div>
                </>
              )}

              {activeTab === "control" && selectedLink && (
                <>
                  <div className="eng-card" style={{ padding: 11 }}>
                    <div className="eng-card-header" style={{ marginBottom: 8 }}>
                      <span>Obstruction Risk ({Math.round(selectedLink.risk_forecast.horizon_s * 1000)} ms)</span>
                      <span className={`badge ${riskHigh ? "badge-amber" : "badge-emerald"}`}>
                        {riskHigh ? "RISK ELEVATED" : "LOW RISK"}
                      </span>
                    </div>
                    <div className="kv-list">
                      <span className="kv-k">Model</span>
                      <span className="kv-v">{selectedLink.risk_forecast.model_name}</span>
                      <span className="kv-k">Obstruction Prob</span>
                      <span className="kv-v">{(selectedLink.risk_forecast.obstructed_prob * 100).toFixed(1)}%</span>
                      <span className="kv-k">Current → Predicted SNR</span>
                      <span className="kv-v">
                        {selectedLink.current_snr_db.toFixed(1)} → {selectedLink.risk_forecast.predicted_snr_db.toFixed(1)} dB
                      </span>
                      <span className="kv-k" title="Model-estimated horizon SNR drop (may differ slightly from rounded current minus predicted SNR)">
                        Expected Drop
                      </span>
                      <span className="kv-v">{selectedLink.risk_forecast.expected_snr_drop_db.toFixed(1)} dB</span>
                      <span className="kv-k">Confidence / Uncertainty</span>
                      <span className="kv-v">
                        {(selectedLink.risk_forecast.confidence * 100).toFixed(1)}% / ±{selectedLink.risk_forecast.uncertainty_db.toFixed(1)} dB
                      </span>
                      <span className="kv-k">Persistent Blockage</span>
                      <span className="kv-v">{selectedLink.risk_forecast.persistent_blockage ? "YES" : "NO"}</span>
                    </div>
                  </div>

                  <div className="eng-card" style={{ padding: 11 }}>
                    <div className="eng-card-header" style={{ marginBottom: 8 }}>
                      <span>SafetyGate &amp; Execution</span>
                      {selectedLink.decision.safety_approved ? (
                        <ShieldCheck size={14} color="#10b981" />
                      ) : (
                        <ShieldAlert size={14} color="#f59e0b" />
                      )}
                    </div>
                    <div className="kv-list" style={{ marginBottom: 8 }}>
                      <span className="kv-k">Action Type</span>
                      <span className="kv-v">{selectedLink.decision.action_type}</span>
                      <span className="kv-k">Current → Proposed</span>
                      <span className="kv-v">
                        {selectedLink.prev_ap_id} B{selectedLink.prev_beam_idx} → {selectedLink.decision.proposed_ap_id} B{selectedLink.decision.proposed_beam_idx}
                      </span>
                      <span className="kv-k">Selected Path</span>
                      <span className="kv-v">{selectedLink.decision.selected_path_type}</span>
                      <span className="kv-k">SafetyGate</span>
                      <span
                        className="kv-v"
                        style={{ color: selectedLink.decision.safety_approved ? "#34d399" : "#fbbf24" }}
                      >
                        {selectedLink.decision.safety_approved ? "APPROVED" : "REJECTED"}
                      </span>
                      <span className="kv-k">Executed / Rollback</span>
                      <span className="kv-v">
                        {selectedLink.decision.executed ? "YES" : "NO"} / {selectedLink.decision.rolled_back ? "ROLLED BACK" : "NO"}
                      </span>
                      <span className="kv-k">LLM in Control Loop</span>
                      <span className="kv-v">FALSE (DETERMINISTIC)</span>
                    </div>
                    {selectedLink.decision.rationale.map((r, i) => (
                      <div key={i} style={{ fontSize: 11.5, color: "var(--text-secondary)", marginTop: 4 }}>
                        {r}
                      </div>
                    ))}
                    {selectedLink.decision.rejections.length > 0 && (
                      <div className="mono" style={{ fontSize: 10.5, color: "#fbbf24", marginTop: 6 }}>
                        Rejections: {selectedLink.decision.rejections.join(", ")}
                      </div>
                    )}
                  </div>

                  <div className="eng-card" style={{ padding: 11 }}>
                    <div className="eng-card-header" style={{ marginBottom: 8 }}>
                      <span>Post-Action Verification</span>
                      <span className="badge badge-violet">COUNTERFACTUAL ESTIMATE</span>
                    </div>
                    <div className="kv-list">
                      <span className="kv-k">Outcome Label</span>
                      <span className="kv-v">{selectedLink.counterfactual.outcome_label}</span>
                      <span className="kv-k">Actual Post SNR</span>
                      <span className="kv-v">{selectedLink.counterfactual.actual_post_snr_db.toFixed(1)} dB</span>
                      <span className="kv-k">Est. Stay Baseline</span>
                      <span className="kv-v">{selectedLink.counterfactual.expected_no_switch_snr_db.toFixed(1)} dB</span>
                      <span className="kv-k">Est. Gain vs Stay</span>
                      <span className="kv-v">
                        {selectedLink.counterfactual.snr_gain_vs_stay_db >= 0 ? "+" : ""}
                        {selectedLink.counterfactual.snr_gain_vs_stay_db.toFixed(2)} dB
                      </span>
                    </div>
                  </div>

                  <div className="eng-card" style={{ padding: 11 }}>
                    <div className="eng-card-header" style={{ marginBottom: 8 }}>
                      <span>Primary SNR History</span>
                    </div>
                    <IndoorHistoryChart history={state.history} />
                  </div>

                  <div className="eng-card" style={{ padding: 11 }}>
                    <div className="eng-card-header" style={{ marginBottom: 8 }}>
                      <span>Evaluated Candidate Configs</span>
                    </div>
                    <div className="table-scroll">
                      <table className="eng-table" style={{ fontSize: 11 }}>
                        <thead>
                          <tr>
                            <th>AP / Beam</th>
                            <th>Path</th>
                            <th>Pred SNR</th>
                            <th>Utility</th>
                          </tr>
                        </thead>
                        <tbody>
                          {selectedLink.candidates.slice(0, 5).map((c) => (
                            <tr key={`${c.ap_id}-${c.beam_idx}`}>
                              <td className="mono">{c.ap_id} B{c.beam_idx}</td>
                              <td className="mono">{c.path_type}</td>
                              <td className="mono">{c.predicted_snr_db.toFixed(1)} dB</td>
                              <td className="mono">{c.utility_score.toFixed(1)}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>
                </>
              )}

              {activeTab === "tracking" && (
                <>
                  <div className="eng-card" style={{ padding: 11 }}>
                    <div className="eng-card-header" style={{ marginBottom: 8 }}>
                      <span>Session Summary Metrics</span>
                      <span className="badge">SIMULATION</span>
                    </div>
                    <div className="kv-list">
                      <span className="kv-k">Mean / P10 / Min SNR</span>
                      <span className="kv-v">
                        {state.metrics_summary.mean_snr_db ?? "—"} / {state.metrics_summary.p10_snr_db ?? "—"} / {state.metrics_summary.min_snr_db ?? "—"} dB
                      </span>
                      <span className="kv-k">AP / Beam Switches</span>
                      <span className="kv-v">
                        {state.metrics_summary.ap_switches} / {state.metrics_summary.beam_switches}
                      </span>
                      <span className="kv-k">SafetyGate Rejections</span>
                      <span className="kv-v">{state.metrics_summary.safety_rejections}</span>
                      <span className="kv-k">Switch Rollbacks</span>
                      <span className="kv-v">{state.metrics_summary.rollbacks}</span>
                      <span className="kv-k">Outages (&lt;5 dB)</span>
                      <span className="kv-v">{state.metrics_summary.outage_device_steps}</span>
                      <span className="kv-k">Ranging Valid / Clutter</span>
                      <span className="kv-v">
                        {state.metrics_summary.valid_detections_this_tick} / {state.metrics_summary.clutter_detections_this_tick}
                      </span>
                    </div>
                    <p style={{ margin: "10px 0 0", fontSize: 11, color: "var(--text-muted)", lineHeight: 1.45 }}>
                      Note: Simulated ranging detections feed the EKF tracker alongside CSI
                      disturbance detection. Pure device-free CSI-only localization is not claimed.
                    </p>
                  </div>

                  <div className="eng-card" style={{ padding: 11 }}>
                    <div className="eng-card-header" style={{ marginBottom: 8 }}>
                      <span>Active EKF Tracks ({state.tracks.length})</span>
                      <span className="mono" style={{ fontSize: 9.5, color: "var(--text-muted)" }}>(C) Conf · (T) Tent</span>
                    </div>
                    {state.tracks.length === 0 ? (
                      <div className="mono" style={{ fontSize: 11, color: "var(--text-muted)" }}>
                        No active EKF tracks in current frame.
                      </div>
                    ) : (
                      <div className="table-scroll">
                        <table className="eng-table" style={{ fontSize: 11 }}>
                          <thead>
                            <tr>
                              <th>Track</th>
                              <th>State</th>
                              <th>Pos (m)</th>
                              <th>Std</th>
                            </tr>
                          </thead>
                          <tbody>
                            {state.tracks.map((tr) => (
                              <tr key={tr.track_id}>
                                <td className="mono">{tr.track_id}</td>
                                <td className="mono">{tr.lifecycle_state}</td>
                                <td className="mono">
                                  ({tr.position_m[0].toFixed(1)}, {tr.position_m[1].toFixed(1)})
                                </td>
                                <td className="mono">±{tr.position_std_m.toFixed(2)} m</td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    )}
                  </div>
                </>
              )}
            </aside>
          </div>

          {/* Bottom Auditable Indoor Decision Log */}
          <section className="sim-bottom-panel">
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 8 }}>
              <span className="mono" style={{ fontSize: 11, color: "var(--accent-cyan)", letterSpacing: "0.08em" }}>
                AUDITABLE INDOOR DECISION &amp; VERIFICATION LOG ({state.decision_log.length})
              </span>
              <span className="mono" style={{ fontSize: 10.5, color: "var(--text-muted)" }}>
                Provenance: {state.provenance} · Real Hardware: FALSE
              </span>
            </div>
            <div className="table-scroll" style={{ maxHeight: 190, overflowY: "auto" }}>
              <table className="eng-table" style={{ fontSize: 10.5 }}>
                <thead>
                  <tr>
                    <th>Time</th>
                    <th>Client</th>
                    <th>Action</th>
                    <th>SafetyGate</th>
                    <th>Path</th>
                    <th>Counterfactual</th>
                    <th>Rationale / Rejections</th>
                  </tr>
                </thead>
                <tbody>
                  {state.decision_log.slice(0, 15).map((entry) => (
                    <tr key={entry.decision.decision_id}>
                      <td className="mono">{entry.decision.timestamp_s.toFixed(2)}s</td>
                      <td className="mono">{entry.decision.client_id}</td>
                      <td className="mono">{entry.decision.action_type}</td>
                      <td>
                        <span
                          className={`badge ${
                            entry.decision.rolled_back
                              ? "badge-amber"
                              : entry.decision.safety_approved
                                ? "badge-emerald"
                                : "badge-violet"
                          }`}
                        >
                          {entry.decision.rolled_back
                            ? "ROLLED BACK"
                            : entry.decision.safety_approved
                              ? "APPROVED"
                              : "REJECTED"}
                        </span>
                      </td>
                      <td className="mono">
                        {entry.decision.selected_ap_id} B{entry.decision.selected_beam_idx} ({entry.decision.selected_path_type})
                      </td>
                      <td className="mono">
                        {entry.counterfactual.outcome_label} ({entry.counterfactual.snr_gain_vs_stay_db >= 0 ? "+" : ""}
                        {entry.counterfactual.snr_gain_vs_stay_db.toFixed(1)} dB)
                      </td>
                      <td style={{ color: "var(--text-secondary)" }}>
                        {entry.decision.rationale[0]}
                        {entry.decision.rejections.length > 0 && (
                          <span className="mono" style={{ color: "#fbbf24", marginLeft: 6 }}>
                            [{entry.decision.rejections.join(", ")}]
                          </span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        </>
      )}
    </main>
  );
}
