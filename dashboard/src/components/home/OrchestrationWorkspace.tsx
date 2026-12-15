import React, { useState } from "react";
import { Activity, Camera, Cpu, Eye, Play, Pause, Radio, ShieldAlert, Sliders } from "lucide-react";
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

interface OrchestrationWorkspaceProps {
  simState: SimulationState;
  config: SimulationConfig;
  focusedMode: boolean;
  wsConnected: boolean;
  onChangeParticleTier: (tier: ParticleTier) => void;
  onUpdateConfig?: (patch: Partial<SimulationConfig>) => void;
  onRefreshBackend?: () => void;
  onFollowTarget?: (mode: CameraMode, targetId: string) => void;
}

type TabId = "advisory" | "decisions" | "tracks" | "beams" | "twin";

const STATE_BADGE_STYLE = (label: string): { color: string; bg: string } => {
  switch (label) {
    case "OBSERVED":
      return { color: "#55D9E8", bg: "rgba(85,217,232,0.12)" };
    case "ESTIMATED":
      return { color: "#568DFF", bg: "rgba(86,141,255,0.12)" };
    case "PREDICTED":
      return { color: "#E8BB70", bg: "rgba(232,187,112,0.12)" };
    case "EXECUTED":
      return { color: "#71E6AE", bg: "rgba(113,230,174,0.12)" };
    case "VERIFIED":
      return { color: "#8AD879", bg: "rgba(138,216,121,0.16)" };
    default:
      return { color: "#929A9B", bg: "rgba(146,154,155,0.12)" };
  }
};

export const OrchestrationWorkspace: React.FC<OrchestrationWorkspaceProps> = ({
  simState,
  config,
  focusedMode,
  wsConnected,
  onChangeParticleTier,
  onUpdateConfig,
  onRefreshBackend,
  onFollowTarget,
}) => {
  const [open, setOpen] = useState(false);
  const [tab, setTab] = useState<TabId>("advisory");
  const [selectedEntity, setSelectedEntity] = useState("UAV_01");
  const [traceExpanded, setTraceExpanded] = useState(false);
  const [cmdSpeed, setCmdSpeed] = useState(10);
  const [cmdAlt, setCmdAlt] = useState(22);
  const [wpX, setWpX] = useState(35);
  const [wpY, setWpY] = useState(40);
  const [twinMsg, setTwinMsg] = useState<string | null>(null);

  if (!focusedMode) return null;

  const orch = simState.orchestration;
  const twin = simState.twinSession;
  const advState = orch?.advisoryState ?? "NORMAL";
  const advColor =
    advState === "CRITICAL"
      ? "#E57D78"
      : advState === "CAUTION"
        ? "#E8BB70"
        : "#71E6AE";

  const particleTier: ParticleTier = config.particleTier ?? "full";

  const handleModeChange = async (mode: ExecutionMode) => {
    await setOrchestrationMode(mode);
    onRefreshBackend?.();
  };

  const handleScenarioChange = async (scenarioId: string) => {
    await setOrchestrationMode(undefined, scenarioId);
    onRefreshBackend?.();
  };

  if (!open) {
    return (
      <button
        type="button"
        className="glass-panel mono"
        onClick={() => setOpen(true)}
        style={{
          position: "fixed",
          top: 126,
          left: 28,
          zIndex: 25,
          padding: "7px 12px",
          borderRadius: 10,
          border: `1px solid ${advColor}55`,
          color: "#F1F2EF",
          fontSize: 11,
          display: "flex",
          alignItems: "center",
          gap: 8,
          cursor: "pointer",
        }}
      >
        <Sliders size={13} style={{ color: advColor }} />
        <span>Workspace · {orch?.available ? advState : "Particle World"}</span>
        <span style={{ color: "#929A9B", fontSize: 10 }}>
          {particleTier.toUpperCase()}
        </span>
      </button>
    );
  }

  return (
    <aside
      className="glass-panel"
      aria-label="Layer 2 Closed-Loop Intelligence Workspace"
      style={{
        position: "fixed",
        top: 126,
        left: 28,
        width: 365,
        maxHeight: "calc(100vh - 375px)",
        overflowY: "auto",
        zIndex: 26,
        borderRadius: 12,
        padding: 14,
        border: "1px solid rgba(132, 168, 178, 0.24)",
        display: "flex",
        flexDirection: "column",
        gap: 10,
      }}
    >
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
        <div style={{ display: "flex", alignItems: "center", gap: 7 }}>
          <Cpu size={14} style={{ color: "#55D9E8" }} />
          <span className="mono" style={{ fontSize: 11, letterSpacing: "0.1em", color: "#F1F2EF" }}>
            CLOSED-LOOP WORKSPACE
          </span>
        </div>
        <button
          type="button"
          className="ctrl-btn mono"
          style={{ padding: "3px 8px", fontSize: 10 }}
          onClick={() => setOpen(false)}
        >
          Collapse
        </button>
      </div>

      {/* Particle Budget & Source Telemetry Strip */}
      <div
        className="mono"
        style={{
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          fontSize: 10,
          color: "#929A9B",
          borderBottom: "1px solid rgba(255,255,255,0.08)",
          paddingBottom: 8,
        }}
      >
        <span>
          {config.dataSource === "backend"
            ? wsConnected
              ? "WS /ws/telemetry LIVE"
              : "REST FALLBACK"
            : "DEMO ENGINE"}
        </span>
        <div style={{ display: "flex", gap: 4 }}>
          {(["full", "balanced", "reduced"] as ParticleTier[]).map((t) => (
            <button
              key={t}
              type="button"
              className={`pov-btn ${particleTier === t ? "active" : ""}`}
              style={{ padding: "2px 6px", fontSize: 9.5 }}
              onClick={() => onChangeParticleTier(t)}
            >
              {t === "full" ? "60k" : t === "balanced" ? "20k" : "6k"}
            </button>
          ))}
        </div>
      </div>

      {/* Tab Bar */}
      <div style={{ display: "flex", gap: 4 }}>
        {(
          [
            ["advisory", "Overview"],
            ["decisions", "Timeline"],
            ["tracks", "Multi-Node"],
            ["beams", "Channel"],
            ["twin", "Twin Ctrl"],
          ] as Array<[TabId, string]>
        ).map(([id, label]) => (
          <button
            key={id}
            type="button"
            className={`ctrl-btn mono ${tab === id ? "active" : ""}`}
            style={{ flex: 1, justifyContent: "center", padding: "4px 5px", fontSize: 9.5 }}
            onClick={() => setTab(id)}
          >
            {label}
          </button>
        ))}
      </div>

      {/* Tab 1: Overview, Predictive Intelligence & Recovery Safety */}
      {tab === "advisory" && (
        <div style={{ display: "flex", flexDirection: "column", gap: 8, fontSize: 11.5 }}>
          {orch?.available ? (
            <>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                <span className="mono" style={{ color: "#929A9B", fontSize: 10 }}>NETWORK & ADVISORY</span>
                <span
                  className="mono"
                  style={{
                    color: advColor,
                    border: `1px solid ${advColor}55`,
                    borderRadius: 999,
                    padding: "2px 8px",
                    fontSize: 10,
                  }}
                >
                  {advState}
                </span>
              </div>

              <div className="mono" style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 6, fontSize: 10.5, color: "#D4DDE0" }}>
                <div>Serving: {orch.servingGnb ?? "--"} B{orch.servingBeamIdx ?? "--"}</div>
                <div>Action: {orch.selectedAction}</div>
                <div>Status: {orch.executionStatus ?? orch.executionMode.toUpperCase()}</div>
                <div>Mode: {orch.executionMode}</div>
                <div>Block Prob: {simState.phase86Forecast ? `${(simState.phase86Forecast.blockageProb * 100).toFixed(0)}%` : orch.predictedBlockageProb != null ? `${(orch.predictedBlockageProb * 100).toFixed(0)}%` : "N/A"}</div>
                <div>TTC: {orch.estimatedTimeToBlockageS != null ? `${orch.estimatedTimeToBlockageS.toFixed(2)} s` : "Clear"}</div>
                <div>Margin Off: {orch.adaptiveMarginDb != null ? `+${orch.adaptiveMarginDb} dB` : "0.0 dB"}</div>
                <div>Cadence: {orch.sensingCadence}</div>
              </div>

              {simState.phase86Forecast && (
                <div
                  className="mono"
                  style={{
                    borderTop: "1px solid rgba(132,168,178,0.16)",
                    paddingTop: 6,
                    fontSize: 10,
                    color: "#D4DDE0",
                    display: "flex",
                    flexDirection: "column",
                    gap: 3,
                  }}
                >
                  <div style={{ display: "flex", justifyContent: "space-between", color: "#E8BB70" }}>
                    <span>PREDICTION (1s HORIZON)</span>
                    <span style={{ fontSize: 9 }}>{simState.phase86Forecast.provenance.toUpperCase()} · {Math.round(simState.phase86Forecast.confidence * 100)}%</span>
                  </div>
                  <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 4, color: "#9DB5BE" }}>
                    <div>Degrad P: {(simState.phase86Forecast.degradationProb * 100).toFixed(0)}%</div>
                    <div>Outage P: {(simState.phase86Forecast.outageProb * 100).toFixed(0)}%</div>
                    <div>Pred SNR: {simState.phase86Forecast.predictedSnrDb != null ? `${simState.phase86Forecast.predictedSnrDb.toFixed(1)} dB` : "--"}</div>
                    <div>Quality: {(simState.phase86Forecast.predictedLinkQuality * 100).toFixed(0)}%</div>
                  </div>
                </div>
              )}

              {simState.recoveryDecision && (
                <div
                  className="mono"
                  style={{
                    borderTop: "1px solid rgba(132,168,178,0.16)",
                    paddingTop: 6,
                    fontSize: 10,
                    color: "#9DB5BE",
                    display: "flex",
                    flexDirection: "column",
                    gap: 3,
                  }}
                >
                  <div style={{ display: "flex", justifyContent: "space-between" }}>
                    <span style={{ color: simState.recoveryDecision.safetyApproved ? "#71E6AE" : "#E8BB70" }}>
                      SAFETY GATE · {simState.recoveryDecision.safetyApproved ? "APPROVED" : "CONSTRAINED"}
                    </span>
                    <span>{simState.recoveryDecision.state}</span>
                  </div>
                  {simState.recoveryDecision.verification && (
                    <div style={{ color: "#8AD879" }}>
                      Verify: {simState.recoveryDecision.verification.outcome_label}
                      {simState.recoveryDecision.verification.counterfactual_gain_db != null
                        ? ` (CF +${simState.recoveryDecision.verification.counterfactual_gain_db.toFixed(1)} dB)`
                        : ""}
                    </div>
                  )}
                </div>
              )}

              {twin && twin.initialized && (
                <div
                  className="mono"
                  style={{
                    borderTop: "1px solid rgba(132,168,178,0.16)",
                    paddingTop: 6,
                    fontSize: 10,
                    color: "#9DB5BE",
                    display: "grid",
                    gridTemplateColumns: "1fr 1fr",
                    gap: 4,
                  }}
                >
                  <div>Twin Seq: #{twin.sequenceId ?? 0}</div>
                  <div>Refl Cands: {twin.reflectionCandidateCount}</div>
                  <div>Verify: {twin.verificationStatus ?? "IDLE"}</div>
                  <div>Faults: {twin.activeFaults.length > 0 ? twin.activeFaults.length : "None"}</div>
                </div>
              )}

              {orch.availableScenarios.length > 0 && (
                <select
                  value={orch.activeScenarioId}
                  onChange={(e) => handleScenarioChange(e.target.value)}
                  className="mono"
                  style={{
                    background: "#0B1114",
                    color: "#D4DDE0",
                    border: "1px solid rgba(132,168,178,0.28)",
                    borderRadius: 6,
                    padding: "4px 6px",
                    fontSize: 10.5,
                  }}
                >
                  {orch.availableScenarios.map((sc) => (
                    <option key={sc} value={sc}>{sc}</option>
                  ))}
                </select>
              )}

              <div style={{ display: "flex", gap: 4 }}>
                {(["dry_run", "advisory_only", "controlled_auto"] as ExecutionMode[]).map((m) => (
                  <button
                    key={m}
                    type="button"
                    className={`ctrl-btn mono ${orch.executionMode === m ? "active-green" : ""}`}
                    style={{ flex: 1, justifyContent: "center", fontSize: 9.5, padding: "4px" }}
                    onClick={() => handleModeChange(m)}
                  >
                    {m.replace("_", " ")}
                  </button>
                ))}
              </div>
            </>
          ) : (
            <div style={{ color: "#929A9B", fontSize: 11, lineHeight: 1.45 }}>
              <ShieldAlert size={13} style={{ display: "inline", marginRight: 5, color: "#E8BB70" }} />
              Switch Controls to <strong style={{ color: "#F1F2EF" }}>Backend Sync</strong> when FastAPI is running to inspect live orchestration, causal predictions, hierarchical agents, and verification.
            </div>
          )}
        </div>
      )}

      {/* Tab 2: Intelligence & Decision Timeline (Observe -> Sense -> Predict -> Agent -> Execute -> Verify) */}
      {tab === "decisions" && (
        <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
          <div style={{ display: "flex", flexDirection: "column", gap: 4, padding: "7px 9px", borderRadius: 8, background: "rgba(10,16,20,0.72)", border: "1px solid rgba(132,168,178,0.16)", fontSize: 10 }} className="mono">
            {[
              { tag: "OBSERVED", text: `RF SNR ${simState.telemetry.snrDb.toFixed(1)} dB · ${simState.channelMetrics?.losAvailable ?? true ? "LoS" : "NLoS"}` },
              { tag: "ESTIMATED", text: `ISAC ${simState.telemetry.trackingStatus} (±${simState.fusedEstimate.uncertaintyRadiusM.toFixed(1)}m)` },
              { tag: "PREDICTED", text: simState.phase86Forecast ? `Block ${(simState.phase86Forecast.blockageProb * 100).toFixed(0)}% · 1s SNR ${simState.phase86Forecast.predictedSnrDb?.toFixed(1) ?? "--"} dB` : "Nominal horizon" },
              { tag: "EXECUTED", text: `${simState.recoveryDecision?.selectedAction ?? orch?.selectedAction ?? "MAINTAIN"} (${orch?.servingGnb ?? "gNB_primary"})` },
              { tag: "VERIFIED", text: simState.recoveryDecision?.verification ? `${simState.recoveryDecision.verification.outcome_label} (${simState.recoveryDecision.verification.failure_attribution})` : "Monitoring outcome" },
            ].map((step) => {
              const st = STATE_BADGE_STYLE(step.tag);
              return (
                <div key={step.tag} style={{ display: "flex", alignItems: "center", gap: 6 }}>
                  <span style={{ color: st.color, background: st.bg, padding: "1px 5px", borderRadius: 4, fontSize: 8.5, minWidth: 66, textAlign: "center" }}>
                    {step.tag}
                  </span>
                  <span style={{ color: "#D4DDE0", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{step.text}</span>
                </div>
              );
            })}
          </div>

          {simState.agentReport && (
            <div className="mono" style={{ padding: "7px 9px", borderRadius: 8, background: "rgba(10,16,20,0.72)", border: "1px solid rgba(85,217,232,0.22)", fontSize: 10 }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", color: "#55D9E8" }}>
                <span>AGENTS · {simState.agentReport.alertLevel}</span>
                <button
                  type="button"
                  className="ctrl-btn mono"
                  style={{ fontSize: 9, padding: "2px 6px" }}
                  onClick={() => setTraceExpanded((v) => !v)}
                >
                  {traceExpanded ? "Hide Trace" : `Trace (${simState.agentReport.auditTrace.length})`}
                </button>
              </div>
              <div style={{ color: "#D4DDE0", marginTop: 3 }}>
                Approved: {simState.agentReport.approvedAction} · Det Loop: {simState.agentReport.llmInCriticalLoop ? "LLM" : "Deterministic"}
              </div>
              {traceExpanded && simState.agentReport.auditTrace.map((row, idx) => (
                <div key={idx} style={{ color: "#9DB5BE", marginTop: 3, fontSize: 9.5, borderLeft: "2px solid rgba(85,217,232,0.35)", paddingLeft: 6 }}>
                  L{row.level} {row.agent}: {row.action} [{row.status}]{row.conf != null ? ` ${(row.conf * 100).toFixed(0)}%` : ""}
                </div>
              ))}
            </div>
          )}

          {orch?.recentDecisions && orch.recentDecisions.length > 0 ? (
            [...orch.recentDecisions].reverse().slice(0, 6).map((d) => (
              <div
                key={d.decision_id}
                style={{
                  padding: "7px 9px",
                  borderRadius: 8,
                  background: "rgba(10, 16, 20, 0.72)",
                  border: "1px solid rgba(132, 168, 178, 0.16)",
                  fontSize: 10.5,
                }}
              >
                <div className="mono" style={{ display: "flex", justifyContent: "space-between", color: "#55D9E8" }}>
                  <span>{d.decision_id} · {d.selected_action}</span>
                  <span style={{ color: "#929A9B" }}>{d.execution_status} · {d.timestamp_s.toFixed(2)}s</span>
                </div>
                {d.rationale_bullets.slice(0, 2).map((b, idx) => (
                  <div key={idx} style={{ color: "#D4DDE0", marginTop: 3 }}>{b}</div>
                ))}
                {d.rejected_alternatives.length > 0 && (
                  <div className="mono" style={{ color: "#E8BB70", marginTop: 3, fontSize: 9.5 }}>
                    Rejected: {d.rejected_alternatives[0].action} ({d.rejected_alternatives[0].reason})
                  </div>
                )}
              </div>
            ))
          ) : (
            <div className="mono" style={{ color: "#929A9B", fontSize: 10.5 }}>
              No backend DecisionRecords recorded yet.
            </div>
          )}
        </div>
      )}

      {/* Tab 3: Multi-Node & Multi-Drone Network + ISAC Tracks */}
      {tab === "tracks" && (
        <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
          {simState.multiNetwork?.available && (
            <div className="mono" style={{ padding: "7px 9px", borderRadius: 8, background: "rgba(10,16,20,0.72)", border: "1px solid rgba(85,217,232,0.2)", fontSize: 10, display: "flex", flexDirection: "column", gap: 5 }}>
              <div style={{ display: "flex", justifyContent: "space-between", color: "#55D9E8" }}>
                <span>MULTI-NODE ({simState.multiNetwork.drones.length} UAV · {simState.multiNetwork.gnbs.filter((g) => g.available).length}/{simState.multiNetwork.gnbs.length} gNB)</span>
                <span>Suppr: {simState.multiNetwork.suppressedCount}</span>
              </div>
              <div style={{ display: "flex", gap: 4 }}>
                <button type="button" className="ctrl-btn mono" style={{ flex: 1, fontSize: 9.5, justifyContent: "center" }} onClick={async () => { await stepMultiNetwork(0.25); onRefreshBackend?.(); }}>Step Multi</button>
                <button type="button" className="ctrl-btn mono" style={{ flex: 1, fontSize: 9.5, justifyContent: "center" }} onClick={async () => { const nextIdx = (simState.multiNetwork?.drones.length ?? 3) + 1; await spawnMultiDrone(`UAV_0${nextIdx}`, "HIGH"); onRefreshBackend?.(); }}>Spawn UAV</button>
                <button type="button" className="ctrl-btn mono" style={{ fontSize: 9.5, padding: "4px 6px" }} onClick={async () => { await resetMultiNetwork(); onRefreshBackend?.(); }}>Reset</button>
              </div>
              {simState.multiNetwork.gnbs.map((g) => (
                <div key={g.gnb_id} style={{ display: "flex", justifyContent: "space-between", alignItems: "center", color: g.health === "OUTAGE" ? "#E57D78" : "#D4DDE0" }}>
                  <span>{g.gnb_id} [{g.health}]</span>
                  <div style={{ display: "flex", gap: 4 }}>
                    <button
                      type="button"
                      className="ctrl-btn mono"
                      style={{ fontSize: 9, padding: "2px 6px" }}
                      onClick={() => onFollowTarget?.("gnb_follow", g.gnb_id)}
                      title="Focus gNB camera view"
                    >
                      <Camera size={10} />
                    </button>
                    {!g.is_primary && (
                      <button
                        type="button"
                        className="ctrl-btn mono"
                        style={{ fontSize: 9, padding: "2px 6px", color: g.health === "OUTAGE" ? "#71E6AE" : "#E57D78" }}
                        onClick={async () => {
                          await setMultiGnbHealth(g.gnb_id, g.health === "OUTAGE" ? "ONLINE" : "OUTAGE");
                          onRefreshBackend?.();
                        }}
                      >
                        {g.health === "OUTAGE" ? "Restore" : "Outage"}
                      </button>
                    )}
                  </div>
                </div>
              ))}
              {simState.multiNetwork.drones.map((md) => (
                <div key={md.entity_id} style={{ display: "flex", justifyContent: "space-between", alignItems: "center", borderTop: "1px solid rgba(255,255,255,0.06)", paddingTop: 3 }}>
                  <span style={{ color: md.geomLos ? "#71E6AE" : "#E8BB70" }}>
                    {md.entity_id} → {md.servingGnbId} ({md.estimatedMarginDb.toFixed(1)} dB){md.congestionOffloaded ? " · OFFLOAD" : ""}
                  </span>
                  <button
                    type="button"
                    className="ctrl-btn mono"
                    style={{ fontSize: 9, padding: "2px 6px" }}
                    onClick={() => onFollowTarget?.("follow", md.entity_id)}
                    title={`Follow ${md.entity_id}`}
                  >
                    Follow
                  </button>
                </div>
              ))}
            </div>
          )}

          {(orch?.tracks && orch.tracks.length > 0 ? orch.tracks : []).map((t) => (
            <div
              key={t.track_id}
              className="mono"
              style={{
                padding: "7px 9px",
                borderRadius: 8,
                background: "rgba(10, 16, 20, 0.72)",
                border: "1px solid rgba(113, 230, 174, 0.2)",
                fontSize: 10,
                color: "#D4DDE0",
              }}
            >
              <div style={{ display: "flex", justifyContent: "space-between", color: "#71E6AE" }}>
                <span>{t.track_id} ({t.status})</span>
                <span>{t.sensor_contribution}</span>
              </div>
              <div style={{ marginTop: 3 }}>
                Pos: [{t.position_m.map((v) => v.toFixed(1)).join(", ")}] m · Unc ±{t.position_uncertainty_m.toFixed(2)} m
              </div>
              <div style={{ color: "#929A9B" }}>
                Conf {(t.track_confidence * 100).toFixed(0)}% · Speed {Math.hypot(...t.velocity_mps).toFixed(1)} m/s
              </div>
            </div>
          ))}
          {(!orch?.tracks || orch.tracks.length === 0) && (
            <div className="mono" style={{ color: "#929A9B", fontSize: 10.5 }}>
              <Eye size={12} style={{ display: "inline", marginRight: 5 }} />
              Single fused estimate: [{simState.fusedEstimate.position.map((v) => v.toFixed(1)).join(", ")}] (±
              {simState.fusedEstimate.uncertaintyRadiusM.toFixed(1)} m)
            </div>
          )}
        </div>
      )}

      {/* Tab 4: Channel Intelligence & 16-Beam Codebook Spectrum */}
      {tab === "beams" && (
        <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
          {simState.channelMetrics && (
            <div className="mono" style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 4, fontSize: 10, color: "#D4DDE0", padding: "7px 9px", borderRadius: 8, background: "rgba(10,16,20,0.72)", border: "1px solid rgba(132,168,178,0.16)" }}>
              <div>SNR: {simState.channelMetrics.snrProxyDb?.toFixed(1) ?? "--"} dB</div>
              <div>Link: {simState.channelMetrics.losAvailable ? "LoS" : "NLoS"}</div>
              <div>Paths: {simState.channelMetrics.pathCount} (Diff {simState.channelMetrics.diffractionCount})</div>
              <div>DS: {simState.channelMetrics.rmsDelaySpreadNs?.toFixed(1) ?? "--"} ns</div>
              <div>Backup SNR: {simState.channelMetrics.backupSnrDb?.toFixed(1) ?? "--"} dB</div>
              <div>Backup LoS: {simState.channelMetrics.backupLosAvailable == null ? "--" : simState.channelMetrics.backupLosAvailable ? "YES" : "NO"}</div>
            </div>
          )}
          <div className="mono" style={{ fontSize: 10, color: "#929A9B", display: "flex", justifyContent: "space-between" }}>
            <span><Radio size={11} style={{ display: "inline", marginRight: 4 }} />16-Beam Serving Spectrum</span>
            <span><Activity size={11} style={{ display: "inline", marginRight: 4 }} />B{orch?.servingBeamIdx ?? "--"}</span>
          </div>
          {orch?.beamSnrsServing && orch.beamSnrsServing.length > 0 ? (
            <div style={{ display: "grid", gridTemplateColumns: "repeat(16, 1fr)", gap: 3, alignItems: "end", height: 74, paddingTop: 8 }}>
              {orch.beamSnrsServing.map((val, bi) => {
                const hPct = Math.max(8, Math.min(100, ((val + 5) / 35) * 100));
                const active = bi === orch.servingBeamIdx;
                return (
                  <div
                    key={bi}
                    title={`B${bi}: ${val.toFixed(1)} dB`}
                    style={{
                      height: `${hPct}%`,
                      background: active ? "#71E6AE" : "#55D9E866",
                      borderRadius: 2,
                    }}
                  />
                );
              })}
            </div>
          ) : (
            <div className="mono" style={{ color: "#929A9B", fontSize: 10.5 }}>
              Active Link SNR: {simState.telemetry.snrDb.toFixed(1)} dB (Backend Sync shows per-beam DFT SNRs).
            </div>
          )}
        </div>
      )}

      {/* Tab 5: Interactive Digital Twin Controls */}
      {tab === "twin" && (
        <div style={{ display: "flex", flexDirection: "column", gap: 8, fontSize: 11 }}>
          <div className="mono" style={{ display: "flex", justifyContent: "space-between", fontSize: 10, color: "#9DB5BE" }}>
            <span>Mode: {twin?.mode ?? "INTERACTIVE"}</span>
            <span>Seq: #{twin?.sequenceId ?? 0}</span>
          </div>

          <div style={{ display: "flex", gap: 4 }}>
            <button
              type="button"
              className={`ctrl-btn mono ${twin?.mode === "INTERACTIVE_GEOMETRIC_TWIN" ? "active-green" : ""}`}
              style={{ flex: 1, fontSize: 9.5, justifyContent: "center" }}
              onClick={async () => {
                await resetTwinSession({ mode: "INTERACTIVE_GEOMETRIC_TWIN" });
                setTwinMsg("Switched to INTERACTIVE_GEOMETRIC_TWIN");
                onRefreshBackend?.();
              }}
            >
              Interactive
            </button>
            <button
              type="button"
              className={`ctrl-btn mono ${twin?.mode === "PAIRED_CACHE_LIVE" ? "active-green" : ""}`}
              style={{ flex: 1, fontSize: 9.5, justifyContent: "center" }}
              onClick={async () => {
                await resetTwinSession({ mode: "PAIRED_CACHE_LIVE" });
                setTwinMsg("Switched to PAIRED_CACHE_LIVE");
                onRefreshBackend?.();
              }}
            >
              Paired Cache
            </button>
          </div>

          <div style={{ display: "flex", gap: 4, alignItems: "center" }}>
            <label className="mono" style={{ fontSize: 10, color: "#929A9B" }}>Drone</label>
            <select
              value={selectedEntity}
              onChange={(e) => setSelectedEntity(e.target.value)}
              className="mono"
              style={{ flex: 1, background: "#0B1114", color: "#D4DDE0", border: "1px solid rgba(132,168,178,0.28)", borderRadius: 6, padding: "3px 6px", fontSize: 10 }}
            >
              <option value="UAV_01">UAV_01</option>
              <option value="UAV_02">UAV_02</option>
            </select>
            <button
              type="button"
              className="ctrl-btn mono"
              style={{ fontSize: 9.5, padding: "4px 8px" }}
              onClick={async () => {
                const res = await stepTwinSession(0.25);
                setTwinMsg(res.ok ? "Stepped +0.25s" : "Step failed");
                onRefreshBackend?.();
              }}
            >
              Step +0.25s
            </button>
          </div>

          <div style={{ display: "flex", gap: 4 }}>
            <button
              type="button"
              className="ctrl-btn mono"
              style={{ flex: 1, fontSize: 9.5, justifyContent: "center" }}
              onClick={async () => {
                const r = await sendTwinCommand({ command_type: "PAUSE_ENTITY", entity_id: selectedEntity });
                setTwinMsg(r.ok ? "Paused" : r.error ?? "Failed");
                onRefreshBackend?.();
              }}
            >
              Pause
            </button>
            <button
              type="button"
              className="ctrl-btn mono"
              style={{ flex: 1, fontSize: 9.5, justifyContent: "center" }}
              onClick={async () => {
                const r = await sendTwinCommand({ command_type: "RESUME_ENTITY", entity_id: selectedEntity });
                setTwinMsg(r.ok ? "Resumed" : r.error ?? "Failed");
                onRefreshBackend?.();
              }}
            >
              Resume
            </button>
            <button
              type="button"
              className="ctrl-btn mono"
              style={{ flex: 1, fontSize: 9.5, justifyContent: "center" }}
              onClick={async () => {
                await resetTwinSession();
                setTwinMsg("Reset session");
                onRefreshBackend?.();
              }}
            >
              Reset
            </button>
          </div>

          <div className="mono" style={{ display: "grid", gridTemplateColumns: "1fr auto", gap: 4, alignItems: "center", fontSize: 10 }}>
            <span>Speed: {cmdSpeed} m/s
              <input type="range" min={1} max={25} value={cmdSpeed} onChange={(e) => setCmdSpeed(Number(e.target.value))} style={{ width: "100%" }} />
            </span>
            <button
              type="button"
              className="ctrl-btn mono"
              style={{ fontSize: 9.5, padding: "4px 6px" }}
              onClick={async () => {
                const r = await sendTwinCommand({ command_type: "CHANGE_SPEED", entity_id: selectedEntity, speed_mps: cmdSpeed });
                setTwinMsg(r.ok ? `Speed -> ${cmdSpeed} m/s` : r.error ?? "Err");
              }}
            >
              Apply
            </button>
            <span>Altitude: {cmdAlt} m
              <input type="range" min={4} max={60} value={cmdAlt} onChange={(e) => setCmdAlt(Number(e.target.value))} style={{ width: "100%" }} />
            </span>
            <button
              type="button"
              className="ctrl-btn mono"
              style={{ fontSize: 9.5, padding: "4px 6px" }}
              onClick={async () => {
                const r = await sendTwinCommand({ command_type: "SET_ALTITUDE", entity_id: selectedEntity, altitude_m: cmdAlt });
                setTwinMsg(r.ok ? `Alt -> ${cmdAlt} m` : r.error ?? "Err");
              }}
            >
              Apply
            </button>
          </div>

          <div className="mono" style={{ display: "flex", gap: 4, alignItems: "center", fontSize: 10 }}>
            <span>WP</span>
            <input type="number" value={wpX} onChange={(e) => setWpX(Number(e.target.value))} style={{ width: 46, background: "#0B1114", color: "#F1F2EF", border: "1px solid rgba(132,168,178,0.28)", borderRadius: 4, padding: "2px 4px", fontSize: 10 }} />
            <input type="number" value={wpY} onChange={(e) => setWpY(Number(e.target.value))} style={{ width: 46, background: "#0B1114", color: "#F1F2EF", border: "1px solid rgba(132,168,178,0.28)", borderRadius: 4, padding: "2px 4px", fontSize: 10 }} />
            <button
              type="button"
              className="ctrl-btn mono"
              style={{ flex: 1, fontSize: 9.5, justifyContent: "center" }}
              onClick={async () => {
                const r = await sendTwinCommand({ command_type: "SET_WAYPOINT", entity_id: selectedEntity, target_pos: [wpX, wpY, cmdAlt], speed_mps: cmdSpeed });
                setTwinMsg(r.ok ? `WP -> (${wpX}, ${wpY}, ${cmdAlt})` : r.error ?? "Err");
                onRefreshBackend?.();
              }}
            >
              Set WP
            </button>
          </div>

          <div style={{ display: "flex", gap: 4 }}>
            <button
              type="button"
              className={`ctrl-btn mono ${config.showGeometricVisibility !== false ? "active" : ""}`}
              style={{ flex: 1, fontSize: 9.5, justifyContent: "center" }}
              onClick={() => onUpdateConfig?.({ showGeometricVisibility: config.showGeometricVisibility === false })}
            >
              Geom Vis
            </button>
            <button
              type="button"
              className={`ctrl-btn mono ${config.showReflectionCandidates !== false ? "active" : ""}`}
              style={{ flex: 1, fontSize: 9.5, justifyContent: "center" }}
              onClick={() => onUpdateConfig?.({ showReflectionCandidates: config.showReflectionCandidates === false })}
            >
              Reflections
            </button>
          </div>

          <div style={{ display: "flex", gap: 4 }}>
            <button
              type="button"
              className={`ctrl-btn mono ${simState.simulationControl?.running ? "active-green" : ""}`}
              style={{ flex: 1, fontSize: 9.5, justifyContent: "center" }}
              onClick={async () => {
                const running = simState.simulationControl?.running;
                await controlSimulation(running ? "stop" : "start");
                setTwinMsg(running ? "Backend loop paused" : "Backend loop running");
                onRefreshBackend?.();
              }}
            >
              {simState.simulationControl?.running ? <Pause size={10} /> : <Play size={10} />}
              <span>{simState.simulationControl?.running ? "Pause Sim" : "Start Sim"}</span>
            </button>
            {[0.5, 0.25, 0.1].map((spd) => (
              <button
                key={spd}
                type="button"
                className={`ctrl-btn mono ${Math.abs((simState.simulationControl?.playbackIntervalS ?? 0.25) - spd) < 0.02 ? "active" : ""}`}
                style={{ fontSize: 9, padding: "4px 6px" }}
                onClick={async () => {
                  await controlSimulation("start", spd);
                  setTwinMsg(`Speed interval -> ${spd}s`);
                  onRefreshBackend?.();
                }}
              >
                {spd === 0.5 ? "0.5×" : spd === 0.25 ? "1×" : "2.5×"}
              </button>
            ))}
          </div>

          <div style={{ display: "flex", gap: 4 }}>
            {(
              [
                ["PRIMARY_GNB_LOSS", "gNB Loss", "gNB_primary"],
                ["SENSOR_CONFIDENCE_DEGRADATION", "Sens Degrad", "sensing"],
                ["TELEMETRY_DROPOUT", "Telem Drop", "comm"],
              ] as const
            ).map(([ft, label, target]) => {
              const activeFault = twin?.activeFaults?.some((f) => f.includes(ft)) ?? false;
              return (
                <button
                  key={ft}
                  type="button"
                  className={`ctrl-btn mono ${activeFault ? "active" : ""}`}
                  style={{ flex: 1, fontSize: 8.5, justifyContent: "center", color: activeFault ? "#E57D78" : undefined }}
                  onClick={async () => {
                    const ok = await injectTwinFault(ft, target, simState.simTimeS, 4.0);
                    setTwinMsg(ok ? `Injected ${label}` : `Twin fault rejected (init Twin first)`);
                    onRefreshBackend?.();
                  }}
                >
                  {label}
                </button>
              );
            })}
          </div>

          <button
            type="button"
            className="ctrl-btn mono active-green"
            style={{ fontSize: 10, justifyContent: "center" }}
            onClick={async () => {
              const ok = await requestTwinVerification("ui_workspace_button");
              setTwinMsg(ok ? "Queued ASYNC_SIONNA_VERIFY job" : "Verify request failed");
              onRefreshBackend?.();
            }}
          >
            Request Sionna Verification
          </button>

          {twinMsg && (
            <div className="mono" style={{ fontSize: 9.5, color: "#71E6AE" }}>
              {twinMsg}
            </div>
          )}
        </div>
      )}
    </aside>
  );
};
