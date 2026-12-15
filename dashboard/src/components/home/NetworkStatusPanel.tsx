import React, { useState } from "react";
import { ChevronDown, ChevronUp } from "lucide-react";
import type {
  CameraMode,
  ExecutionMode,
  ParticleTier,
  SimulationConfig,
  SimulationState,
} from "../../simulation/types";
import {
  controlSimulation,
  injectTwinFault,
  requestTwinVerification,
  resetMultiNetwork,
  resetTwinSession,
  sendTwinCommand,
  setMultiGnbHealth,
  setOrchestrationMode,
  spawnMultiDrone,
  stepMultiNetwork,
  stepTwinSession,
} from "../../api/backendAdapter";

interface NetworkStatusPanelProps {
  simState: SimulationState;
  config: SimulationConfig;
  backendAvailable: boolean;
  wsConnected: boolean;
  onRefreshBackend?: () => void;
  onChangeParticleTier: (tier: ParticleTier) => void;
  onFollowTarget: (mode: CameraMode, targetId: string) => void;
}

export const NetworkStatusPanel: React.FC<NetworkStatusPanelProps> = ({
  simState,
  config,
  backendAvailable,
  wsConnected,
  onRefreshBackend,
  onChangeParticleTier,
  onFollowTarget,
}) => {
  const [selectedEntity, setSelectedEntity] = useState<string>("UAV_01");
  const [selectedGnb, setSelectedGnb] = useState<string>("gNB_primary");
  const [showAdvanced, setShowAdvanced] = useState<boolean>(false);
  const [showEvents, setShowEvents] = useState<boolean>(false);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);

  const isBackend = config.dataSource === "backend";
  const orch = simState.orchestration;
  const twin = simState.twinSession;
  const multi = simState.multiNetwork;
  const fc = simState.phase86Forecast;
  const rec = simState.recoveryDecision;
  const agent = simState.agentReport;

  const activeGnbCount = isBackend && multi?.available
    ? multi.gnbs.filter((g) => g.available).length
    : simState.receivers.filter((r) => r.active).length + 1;

  const activeDroneCount = isBackend && multi?.available
    ? multi.drones.length
    : Math.max(1, orch?.tracks?.length ?? 1);

  const servingGnb = isBackend
    ? orch?.servingGnb ?? "gNB_primary"
    : simState.receivers[0]?.label ?? "TX → RX1";

  const blockageText = fc
    ? `${(fc.blockageProb * 100).toFixed(0)}%`
    : orch?.predictedBlockageProb != null
      ? `${(orch.predictedBlockageProb * 100).toFixed(0)}%`
      : "N/A (Demo / Clear)";

  const selectedDroneObj = multi?.drones.find((d) => d.entity_id === selectedEntity) ?? multi?.drones[0];
  const selectedGnbObj = multi?.gnbs.find((g) => g.gnb_id === selectedGnb) ?? multi?.gnbs[0];

  const particleTier: ParticleTier = config.particleTier ?? "full";

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
      {/* 1. NETWORK STATUS */}
      <section className="status-card" aria-label="Network status">
        <div className="status-card-head">
          <span>Network Status</span>
          <span className="tag-badge tag-observed">OBSERVED</span>
        </div>
        <div className="kv-grid">
          <div className="kv-item">
            <span className="kv-key">Active Base Stations (gNBs)</span>
            <span className="kv-val">{activeGnbCount}</span>
          </div>
          <div className="kv-item">
            <span className="kv-key">Active Drones (UAVs)</span>
            <span className="kv-val">{activeDroneCount}</span>
          </div>
          <div className="kv-item">
            <span className="kv-key">Simulation Mode</span>
            <span className="kv-val">{isBackend ? "Backend Sync" : "Demo Mode"}</span>
          </div>
          <div className="kv-item">
            <span className="kv-key">Backend Connection</span>
            <span className="kv-val">
              {!isBackend
                ? "Not Used (Demo)"
                : !backendAvailable
                  ? "Disconnected"
                  : wsConnected
                    ? "Connected (WS)"
                    : "Connected (REST)"}
            </span>
          </div>
          <div className="kv-item">
            <span className="kv-key">Serving Base Station</span>
            <span className="kv-val">{servingGnb}</span>
          </div>
          <div className="kv-item">
            <span className="kv-key">Signal SNR</span>
            <span className="kv-val">{simState.telemetry.snrDb.toFixed(1)} dB</span>
          </div>
          <div className="kv-item">
            <span className="kv-key">Blockage Risk (Pred)</span>
            <span className="kv-val">{blockageText}</span>
          </div>
          <div className="kv-item">
            <span className="kv-key">Data Freshness</span>
            <span className="kv-val">{simState.telemetry.stale ? "Stale" : "Current"}</span>
          </div>
        </div>
      </section>

      {/* 2. AI INTELLIGENCE */}
      <section className="status-card" aria-label="AI intelligence">
        <div className="status-card-head">
          <span>AI Intelligence</span>
          <span className="tag-badge tag-predicted">
            {isBackend ? "PREDICTED" : "DEMO N/A"}
          </span>
        </div>
        {isBackend ? (
          <div className="kv-grid">
            <div className="kv-item">
              <span className="kv-key">Blockage / Outage Prob</span>
              <span className="kv-val">
                {fc
                  ? `${(fc.blockageProb * 100).toFixed(0)}% / ${(fc.outageProb * 100).toFixed(0)}%`
                  : blockageText}
              </span>
            </div>
            <div className="kv-item">
              <span className="kv-key">Model Confidence</span>
              <span className="kv-val">
                {fc ? `${(fc.confidence * 100).toFixed(0)}%` : "--"}
              </span>
            </div>
            <div className="kv-item">
              <span className="kv-key">Selected Action <span className="tag-badge tag-executed" style={{ marginLeft: 4 }}>EXEC</span></span>
              <span className="kv-val">{rec?.selectedAction ?? orch?.selectedAction ?? "MAINTAIN"}</span>
            </div>
            <div className="kv-item">
              <span className="kv-key">Execution Status</span>
              <span className="kv-val">{orch?.executionStatus ?? "NOMINAL"}</span>
            </div>
            <div className="kv-item">
              <span className="kv-key">Agent Decision</span>
              <span className="kv-val">{agent?.approvedAction ?? "MONITOR"}</span>
            </div>
            <div className="kv-item">
              <span className="kv-key">Verification <span className="tag-badge tag-verified" style={{ marginLeft: 4 }}>VER</span></span>
              <span className="kv-val">
                {rec?.verification
                  ? `${rec.verification.outcome_label}${
                      rec.verification.counterfactual_gain_db != null
                        ? ` (+${rec.verification.counterfactual_gain_db.toFixed(1)} dB)`
                        : ""
                    }`
                  : "Monitoring"}
              </span>
            </div>
          </div>
        ) : (
          <p style={{ margin: 0, fontSize: 12.5, color: "var(--text-secondary)" }}>
            Demo Mode demonstrates geometric obstruction and dual-sensor tracking. Switch to
            <strong> Backend Sync</strong> to observe real Phase 8.6–9.0 AI predictions, agent
            decisions, and counterfactual verification.
          </p>
        )}
      </section>

      {/* 3. ISAC SENSING */}
      <section className="status-card" aria-label="ISAC sensing">
        <div className="status-card-head">
          <span>ISAC Sensing</span>
          <span className="tag-badge tag-observed">OBSERVED / TRACKED</span>
        </div>
        <div className="kv-grid">
          <div className="kv-item">
            <span className="kv-key">Active Receivers</span>
            <span className="kv-val">{simState.telemetry.activeSensors} RX</span>
          </div>
          <div className="kv-item">
            <span className="kv-key">Raw Detections / Tracks</span>
            <span className="kv-val">
              {multi?.available ? `${multi.rawObsCount} obs → ${multi.drones.length} tracks` : `${activeDroneCount} track`}
            </span>
          </div>
          <div className="kv-item">
            <span className="kv-key">Track Status &amp; Conf</span>
            <span className="kv-val">
              {simState.telemetry.trackingStatus} ({simState.telemetry.trackingConfidencePct}%)
            </span>
          </div>
          <div className="kv-item">
            <span className="kv-key">Est. Speed</span>
            <span className="kv-val">{simState.telemetry.estimatedVelocityMps.toFixed(2)} m/s</span>
          </div>
        </div>
      </section>

      {/* 4. ENTITY & LINK INSPECTOR (Backend multi-node or Demo object) */}
      {isBackend && multi?.available && (
        <section className="status-card" aria-label="Entity and link inspector">
          <div className="status-card-head">
            <span>Inspect Drones &amp; Base Stations</span>
          </div>
          <div style={{ display: "flex", gap: 6 }}>
            <select
              aria-label="Select drone to inspect"
              value={selectedEntity}
              onChange={(e) => setSelectedEntity(e.target.value)}
              className="mono"
              style={{
                flex: 1,
                background: "var(--surface-alt)",
                color: "var(--text-primary)",
                border: "1px solid var(--border)",
                borderRadius: 6,
                padding: "5px 6px",
                fontSize: 12,
              }}
            >
              {multi.drones.map((d) => (
                <option key={d.entity_id} value={d.entity_id}>
                  {d.entity_id} ({d.servingGnbId})
                </option>
              ))}
            </select>
            <button
              type="button"
              className="ctrl-btn"
              onClick={() => onFollowTarget("follow", selectedEntity)}
            >
              Follow Drone
            </button>
          </div>
          {selectedDroneObj && (
            <div className="mono" style={{ fontSize: 11, color: "var(--text-secondary)" }}>
              {selectedDroneObj.entity_id} · Serving: {selectedDroneObj.servingGnbId} ({selectedDroneObj.beamLabel}) · Margin{" "}
              {selectedDroneObj.estimatedMarginDb.toFixed(1)} dB · {selectedDroneObj.geomLos ? "LoS" : "NLoS"}
            </div>
          )}

          <div style={{ display: "flex", gap: 6, marginTop: 4 }}>
            <select
              aria-label="Select base station to inspect"
              value={selectedGnb}
              onChange={(e) => setSelectedGnb(e.target.value)}
              className="mono"
              style={{
                flex: 1,
                background: "var(--surface-alt)",
                color: "var(--text-primary)",
                border: "1px solid var(--border)",
                borderRadius: 6,
                padding: "5px 6px",
                fontSize: 12,
              }}
            >
              {multi.gnbs.map((g) => (
                <option key={g.gnb_id} value={g.gnb_id}>
                  {g.gnb_id} [{g.health}]
                </option>
              ))}
            </select>
            <button
              type="button"
              className="ctrl-btn"
              onClick={() => onFollowTarget("gnb_follow", selectedGnb)}
            >
              View gNB
            </button>
          </div>
          {selectedGnbObj && (
            <div className="mono" style={{ fontSize: 11, color: "var(--text-secondary)" }}>
              {selectedGnbObj.gnb_id} · Health: {selectedGnbObj.health} · Capacity: {selectedGnbObj.max_drones} UAVs
            </div>
          )}
        </section>
      )}

      {/* 5. EXPANDABLE ADVANCED CONTROLS & HISTORY */}
      <div className="status-card">
        <button
          type="button"
          className="ctrl-btn"
          style={{ width: "100%", justifyContent: "space-between" }}
          onClick={() => setShowAdvanced((v) => !v)}
          aria-expanded={showAdvanced}
        >
          <span>Advanced Simulation &amp; Rendering Controls</span>
          {showAdvanced ? <ChevronUp size={14} /> : <ChevronDown size={14} />}
        </button>

        {showAdvanced && (
          <div style={{ display: "flex", flexDirection: "column", gap: 8, marginTop: 4 }}>
            <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", fontSize: 12 }}>
              <span style={{ color: "var(--text-secondary)" }}>Particle Density Tier:</span>
              <div style={{ display: "flex", gap: 4 }}>
                {(["full", "balanced", "reduced"] as ParticleTier[]).map((t) => (
                  <button
                    key={t}
                    type="button"
                    className={`ctrl-btn mono ${particleTier === t ? "active" : ""}`}
                    onClick={() => onChangeParticleTier(t)}
                  >
                    {t === "full" ? "60k" : t === "balanced" ? "20k" : "6k"}
                  </button>
                ))}
              </div>
            </div>

            {isBackend && (
              <>
                <div style={{ display: "flex", flexWrap: "wrap", gap: 4 }}>
                  <button
                    type="button"
                    className="ctrl-btn"
                    onClick={async () => {
                      const running = simState.simulationControl?.running;
                      await controlSimulation(running ? "stop" : "start");
                      setStatusMsg(running ? "Backend simulation paused" : "Backend simulation started");
                      onRefreshBackend?.();
                    }}
                  >
                    {simState.simulationControl?.running ? "Pause Backend Loop" : "Start Backend Loop"}
                  </button>
                  <button
                    type="button"
                    className="ctrl-btn"
                    onClick={async () => {
                      const r = await stepTwinSession(0.25);
                      setStatusMsg(r.ok ? "Stepped Twin +0.25s" : "Twin step failed");
                      onRefreshBackend?.();
                    }}
                  >
                    Step Twin +0.25s
                  </button>
                  <button
                    type="button"
                    className="ctrl-btn"
                    onClick={async () => {
                      await resetTwinSession({ mode: "INTERACTIVE_GEOMETRIC_TWIN" });
                      setStatusMsg("Switched Twin -> INTERACTIVE_GEOMETRIC_TWIN");
                      onRefreshBackend?.();
                    }}
                  >
                    Interactive Twin
                  </button>
                  <button
                    type="button"
                    className="ctrl-btn"
                    onClick={async () => {
                      await resetTwinSession({ mode: "PAIRED_CACHE_LIVE" });
                      setStatusMsg("Switched Twin -> PAIRED_CACHE_LIVE");
                      onRefreshBackend?.();
                    }}
                  >
                    Paired Cache Twin
                  </button>
                </div>

                {orch?.available && (
                  <div style={{ display: "flex", gap: 4, flexWrap: "wrap" }}>
                    {(["dry_run", "advisory_only", "controlled_auto"] as ExecutionMode[]).map((m) => (
                      <button
                        key={m}
                        type="button"
                        className={`ctrl-btn mono ${orch.executionMode === m ? "active-green" : ""}`}
                        onClick={async () => {
                          await setOrchestrationMode(m);
                          onRefreshBackend?.();
                        }}
                      >
                        {m}
                      </button>
                    ))}
                  </div>
                )}

                <div style={{ display: "flex", flexWrap: "wrap", gap: 4 }}>
                  <button
                    type="button"
                    className="ctrl-btn"
                    onClick={async () => {
                      await stepMultiNetwork(0.25);
                      setStatusMsg("Stepped multi-node network +0.25s");
                      onRefreshBackend?.();
                    }}
                  >
                    Step Multi-Node
                  </button>
                  <button
                    type="button"
                    className="ctrl-btn"
                    onClick={async () => {
                      const nextIdx = (multi?.drones.length ?? 3) + 1;
                      await spawnMultiDrone(`UAV_0${nextIdx}`, "HIGH");
                      setStatusMsg(`Spawned UAV_0${nextIdx}`);
                      onRefreshBackend?.();
                    }}
                  >
                    Spawn UAV
                  </button>
                  <button
                    type="button"
                    className="ctrl-btn"
                    onClick={async () => {
                      const cur = multi?.gnbs.find((g) => g.gnb_id === "gNB_east")?.health;
                      await setMultiGnbHealth("gNB_east", cur === "OUTAGE" ? "ONLINE" : "OUTAGE");
                      setStatusMsg(`Toggled gNB_east health`);
                      onRefreshBackend?.();
                    }}
                  >
                    Toggle gNB_east Outage
                  </button>
                  <button
                    type="button"
                    className="ctrl-btn"
                    onClick={async () => {
                      await resetMultiNetwork();
                      setStatusMsg("Reset multi-node network");
                      onRefreshBackend?.();
                    }}
                  >
                    Reset Multi-Node
                  </button>
                </div>

                <div style={{ display: "flex", flexWrap: "wrap", gap: 4 }}>
                  <button
                    type="button"
                    className="ctrl-btn"
                    onClick={async () => {
                      const ok = await injectTwinFault("TELEMETRY_DROPOUT", "comm", simState.simTimeS, 4.0);
                      setStatusMsg(ok ? "Injected 4s Telemetry Dropout" : "Fault requires initialized Twin");
                      onRefreshBackend?.();
                    }}
                  >
                    Inject Telemetry Dropout
                  </button>
                  <button
                    type="button"
                    className="ctrl-btn"
                    onClick={async () => {
                      const ok = await requestTwinVerification("panel_button");
                      setStatusMsg(ok ? "Queued Sionna RT Verification" : "Verify unavailable");
                      onRefreshBackend?.();
                    }}
                  >
                    Verify w/ Sionna
                  </button>
                  <button
                    type="button"
                    className="ctrl-btn"
                    onClick={async () => {
                      await sendTwinCommand({ command_type: "CHANGE_SPEED", entity_id: selectedEntity, speed_mps: 12 });
                      setStatusMsg(`${selectedEntity} speed -> 12 m/s`);
                      onRefreshBackend?.();
                    }}
                  >
                    Set Speed 12 m/s
                  </button>
                </div>

                {twin?.initialized && (
                  <div className="mono" style={{ fontSize: 11, color: "var(--text-secondary)" }}>
                    Twin Seq #{twin.sequenceId ?? 0} · Mode: {twin.mode} · Verify: {twin.verificationStatus ?? "IDLE"}
                  </div>
                )}
              </>
            )}

            {statusMsg && (
              <div className="mono" style={{ fontSize: 11, color: "var(--sensing-green)" }}>
                {statusMsg}
              </div>
            )}
          </div>
        )}
      </div>

      {/* 6. EXPANDABLE HISTORICAL DECISIONS & AGENT EVIDENCE */}
      {isBackend && (
        <div className="status-card">
          <button
            type="button"
            className="ctrl-btn"
            style={{ width: "100%", justifyContent: "space-between" }}
            onClick={() => setShowEvents((v) => !v)}
            aria-expanded={showEvents}
          >
            <span>Historical Events &amp; Decision Evidence</span>
            {showEvents ? <ChevronUp size={14} /> : <ChevronDown size={14} />}
          </button>

          {showEvents && (
            <div style={{ display: "flex", flexDirection: "column", gap: 6, marginTop: 4, maxHeight: 280, overflowY: "auto" }}>
              {agent?.auditTrace && agent.auditTrace.length > 0 && (
                <div style={{ padding: 8, background: "var(--surface-alt)", borderRadius: 6, fontSize: 11 }} className="mono">
                  <div style={{ color: "var(--signal-cyan)", marginBottom: 4 }}>
                    Agent Hierarchy Trace ({agent.llmInCriticalLoop ? "LLM" : "Deterministic"})
                  </div>
                  {agent.auditTrace.map((t, i) => (
                    <div key={i} style={{ color: "var(--text-secondary)" }}>
                      L{t.level} {t.agent}: {t.action} [{t.status}]
                    </div>
                  ))}
                </div>
              )}

              {orch?.recentDecisions && orch.recentDecisions.length > 0 ? (
                [...orch.recentDecisions].reverse().slice(0, 6).map((d) => (
                  <div key={d.decision_id} style={{ padding: 8, background: "var(--surface-alt)", borderRadius: 6, fontSize: 11.5 }}>
                    <div className="mono" style={{ display: "flex", justifyContent: "space-between", color: "var(--signal-cyan)" }}>
                      <span>{d.decision_id} · {d.selected_action}</span>
                      <span>{d.execution_status} @ {d.timestamp_s.toFixed(2)}s</span>
                    </div>
                    {d.rationale_bullets.slice(0, 2).map((b, i) => (
                      <div key={i} style={{ color: "var(--text-secondary)", marginTop: 2 }}>{b}</div>
                    ))}
                  </div>
                ))
              ) : (
                <div style={{ fontSize: 12, color: "var(--text-muted)" }}>
                  No backend DecisionRecords recorded yet.
                </div>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
};
