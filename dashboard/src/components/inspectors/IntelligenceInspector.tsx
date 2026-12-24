import { useState } from "react";
import { MiniLineChart } from "../charts/MiniLineChart";
import type {
  CooperativeAllocationAction,
  CounterfactualResult,
  FullSnapshotResponse,
  MultiNetworkSnapshot,
  Phase94DemonstratorResponse,
  Phase94TimelineFrame,
  WorkspaceDataMode,
} from "../../types/aethersense";
import {
  buildPredictionExplanation,
  fmtNum,
  fmtPct,
  fmtVec3,
  getOptFairness,
} from "../../utils/formatting";

export interface TelemetryHistorySample {
  label: string;
  meanSnr: number | null;
  minSnr: number | null;
  jainsFairness: number | null;
  tickLatencyMs: number | null;
  trackRmseM: number | null;
  predSnr: number | null;
}

interface IntelligenceInspectorProps {
  mode: WorkspaceDataMode;
  selectedObject: { kind: "uav" | "gnb" | "obstacle"; id: string } | null;
  snapshot: FullSnapshotResponse | null;
  multiSnap: MultiNetworkSnapshot | null;
  demoFrame: Phase94TimelineFrame | null;
  demonstrator: Phase94DemonstratorResponse | null;
  telemetryHistory: TelemetryHistorySample[];
  showEvaluationTruth: boolean;
}

type InspectorTab = "entity" | "prediction" | "optimization" | "comparison";

export function IntelligenceInspector({
  mode,
  selectedObject,
  snapshot,
  multiSnap,
  demoFrame,
  demonstrator,
  telemetryHistory,
  showEvaluationTruth,
}: IntelligenceInspectorProps) {
  const [tab, setTab] = useState<InspectorTab>("entity");

  // Resolve active entities & metrics depending on active workspace mode
  const isMulti = mode === "LIVE_MULTI";
  const isTwin = mode === "LIVE_TWIN";
  const isReplay = mode === "RECORDED_REPLAY";
  const isDemo = mode === "GUIDED_DEMO";

  const multiActions = multiSnap?.cooperative_decision?.actions ?? [];
  const demoActions = demoFrame?.operational_estimated_state?.actions ?? [];
  const activeActions: CooperativeAllocationAction[] = isDemo
    ? demoActions
    : isMulti
      ? multiActions
      : [];

  const selectedUavId =
    selectedObject?.kind === "uav"
      ? selectedObject.id
      : activeActions[0]?.uav_id ?? "UAV_01";

  const selectedAction = activeActions.find((a) => a.uav_id === selectedUavId) ?? activeActions[0] ?? null;

  const selectedGnbId =
    selectedObject?.kind === "gnb" ? selectedObject.id : selectedAction?.serving_gnb_id ?? "gNB_primary";

  const multiGnb = multiSnap?.gnbs.find((g) => g.gnb_id === selectedGnbId) ?? null;
  const multiTrack =
    multiSnap?.cooperative_fused_tracks.find(
      (t) => t.associated_uav_label === selectedUavId || t.track_id === selectedAction?.track_id
    ) ?? null;
  const multiEntity =
    multiSnap?.ground_truth_entities.find((e) => e.entity_id === selectedUavId) ?? null;

  const twin = snapshot?.twin;
  const twinP86 = twin?.predictions?.phase8_6_forecast ?? null;
  const twinRec = twin?.decisions?.recovery_decision ?? null;
  const twinCf = twin?.decisions?.counterfactual_verification ?? null;
  const twinGeomEst = (twin?.link_states?.geometric_estimate ?? null) as Record<string, unknown> | null;
  const twinLinkState = twin?.link_states ?? {};

  const replayDrone = snapshot?.drone && "position" in snapshot.drone ? snapshot.drone : null;
  const replayChannel = snapshot?.channel && "link_quality_proxy" in snapshot.channel ? snapshot.channel : null;
  const replayPred = snapshot?.prediction && "degradation_prob" in snapshot.prediction ? snapshot.prediction : null;
  const replayCtrl = snapshot?.controller && "serving_gnb_id" in snapshot.controller ? snapshot.controller : null;

  // Build plain-language AI explanation from genuine backend values
  const predExplanation = (() => {
    if (isTwin) {
      return buildPredictionExplanation({
        losAvailable:
          (twinLinkState.los_available as boolean | null | undefined) ??
          (twinGeomEst?.primary_los_geometric as boolean | null | undefined) ??
          null,
        blockageProb: twinP86?.blockage_prob ?? null,
        degradationProb: twinP86?.degradation_prob ?? null,
        outageProb: twinP86?.outage_prob ?? null,
        currentSnrDb:
          (twinLinkState.primary_snr_db as number | null | undefined) ??
          (twinGeomEst?.primary_estimated_snr_db as number | null | undefined) ??
          null,
        predictedSnrDb: twinP86?.predicted_snr_db ?? null,
        obstructingBuildingId:
          (twinGeomEst?.primary_obstruction_building_id as string | null | undefined) ?? null,
        nearestBuildingDistM:
          ((twin?.sensing_state?.geometric_sensing as Record<string, unknown> | undefined)
            ?.nearest_building_dist_m as number | null | undefined) ?? null,
        predictionValid: twinP86?.valid ?? null,
        invalidReason: twinP86?.invalid_reason ?? null,
        rationale: twinRec?.rationale ?? [],
      });
    }
    if (isReplay) {
      return buildPredictionExplanation({
        losAvailable: replayChannel?.los_available ?? null,
        blockageProb: replayPred?.los_to_nlos_prob ?? null,
        degradationProb: replayPred?.degradation_prob ?? null,
        outageProb: replayPred?.outage_prob ?? null,
        currentSnrDb: replayChannel?.snr_proxy_db ?? replayCtrl?.measured_snr_db ?? null,
        predictedSnrDb: replayPred?.predicted_snr_db ?? null,
        rationale: replayCtrl?.last_reason ? [replayCtrl.last_reason] : [],
      });
    }
    // Multi or Guided Demo
    const visEntry = multiSnap?.visibility_matrix?.[selectedUavId]?.[selectedAction?.serving_gnb_id ?? "gNB_primary"];
    return buildPredictionExplanation({
      losAvailable: visEntry ? visEntry.status === "LOS" : null,
      obstructingBuildingId: visEntry?.obstructing_building_id ?? null,
      blockageProb: selectedAction?.predicted_blockage_prob ?? null,
      degradationProb: selectedAction?.predicted_degradation_prob ?? null,
      currentSnrDb: selectedAction?.estimated_snr_db ?? null,
      predictedSnrDb: selectedAction?.predicted_snr_1s_db ?? null,
      servingGnbHealth: isDemo
        ? demoFrame?.environment?.gnb_health?.[selectedAction?.serving_gnb_id ?? ""] ?? null
        : multiGnb?.health ?? null,
      predictionValid: selectedAction?.prediction_valid ?? null,
      rationale: selectedAction?.safety_rejections?.length
        ? selectedAction.safety_rejections
        : selectedAction?.degraded_reason
          ? [selectedAction.degraded_reason]
          : [],
      domainScaleOffsetExpected: isMulti || isDemo,
    });
  })();

  const allCfs: CounterfactualResult[] = isDemo
    ? demoFrame?.operational_estimated_state?.counterfactual_results ?? []
    : isMulti
      ? multiSnap?.cooperative_decision?.counterfactual_results ?? []
      : twinCf
        ? [twinCf]
        : [];

  return (
    <aside className="sim-side-panel" aria-label="Intelligence Inspector">
      <div className="panel-tabs" role="tablist">
        {(
          [
            { id: "entity", label: "Entity" },
            { id: "prediction", label: "AI Predict" },
            { id: "optimization", label: "Optimize" },
            { id: "comparison", label: "Before/After" },
          ] as Array<{ id: InspectorTab; label: string }>
        ).map((t) => (
          <button
            key={t.id}
            type="button"
            role="tab"
            aria-selected={tab === t.id}
            className={`panel-tab ${tab === t.id ? "active" : ""}`}
            onClick={() => setTab(t.id)}
          >
            {t.label}
          </button>
        ))}
      </div>

      {/* TAB 1: ENTITY / STATION INSPECTOR */}
      {tab === "entity" && (
        <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
          {selectedObject?.kind === "gnb" && (isMulti || isDemo) && (
            <div className="eng-card" style={{ padding: 12 }}>
              <div className="eng-card-header">
                <span>gNB Station · {selectedGnbId}</span>
                <span
                  className={`badge ${
                    (isDemo
                      ? demoFrame?.environment?.gnb_health?.[selectedGnbId]
                      : multiGnb?.health) === "ONLINE"
                      ? "badge-emerald"
                      : "badge-red"
                  }`}
                >
                  {isDemo
                    ? demoFrame?.environment?.gnb_health?.[selectedGnbId] ?? "ONLINE"
                    : multiGnb?.health ?? "UNKNOWN"}
                </span>
              </div>
              <div className="kv-list">
                <span className="kv-k">Assigned Load</span>
                <span className="kv-v">
                  {isDemo
                    ? demoFrame?.operational_estimated_state?.gnb_loads?.[selectedGnbId] ?? 0
                    : multiSnap?.cooperative_decision?.gnb_loads?.[selectedGnbId] ?? 0}{" "}
                  / {multiGnb?.max_drones ?? (selectedGnbId === "gNB_primary" && isDemo ? 2 : 2)}
                </span>
                {multiGnb && (
                  <>
                    <span className="kv-k">Position (m)</span>
                    <span className="kv-v">{fmtVec3(multiGnb.position, 1)}</span>
                    <span className="kv-k">Tx Power</span>
                    <span className="kv-v">{fmtNum(multiGnb.tx_power_dbm, 1, "dBm")}</span>
                  </>
                )}
              </div>
            </div>
          )}

          <div className="eng-card" style={{ padding: 12 }}>
            <div className="eng-card-header">
              <span>{isReplay ? "Replay UAV" : isTwin ? "Twin Entity" : `UAV · ${selectedUavId}`}</span>
              <span className="badge badge-cyan">
                {isTwin
                  ? twin?.lifecycle_state ?? "UNINITIALIZED"
                  : isReplay
                    ? snapshot?.simulation?.mode ?? "REPLAY"
                    : selectedAction?.approved_action ?? "ACTIVE"}
              </span>
            </div>

            {(isMulti || isDemo) && selectedAction && (
              <div className="kv-list">
                <span className="kv-k">Track ID / Lifecycle</span>
                <span className="kv-v">
                  {selectedAction.track_id ?? "—"} ({selectedAction.lifecycle_state})
                </span>
                <span className="kv-k">Fused Est Pos (m)</span>
                <span className="kv-v">
                  {multiTrack ? fmtVec3(multiTrack.estimated_position_m, 1) : "—"}
                </span>
                <span className="kv-k">Track Uncertainty</span>
                <span className="kv-v">
                  {multiTrack ? fmtNum(multiTrack.position_std_m ?? multiTrack.pos_std_m, 2, "m") : "—"}
                </span>
                <span className="kv-k">Serving Station</span>
                <span className="kv-v">
                  {selectedAction.serving_gnb_id} (B{selectedAction.serving_beam_idx})
                </span>
                <span className="kv-k">Est Link SNR</span>
                <span className="kv-v">{fmtNum(selectedAction.estimated_snr_db, 2, "dB")}</span>
                <span className="kv-k">Predicted 1s SNR</span>
                <span className="kv-v">{fmtNum(selectedAction.predicted_snr_1s_db, 2, "dB")}</span>
                <span className="kv-k">Safety Gate</span>
                <span className="kv-v">
                  {selectedAction.safety_approved ? "APPROVED" : "REJECTED"}
                </span>
                {multiEntity && showEvaluationTruth && (
                  <>
                    <span className="kv-k" style={{ color: "#c4b5fd" }}>
                      Eval Truth Pos (m)
                    </span>
                    <span className="kv-v" style={{ color: "#c4b5fd" }}>
                      {fmtVec3(multiEntity.position, 1)}
                    </span>
                  </>
                )}
              </div>
            )}

            {isTwin && (
              <div className="kv-list">
                <span className="kv-k">Session Mode</span>
                <span className="kv-v">{twin?.mode ?? "—"}</span>
                <span className="kv-k">Entity Pos (m)</span>
                <span className="kv-v">
                  {twin?.entity_states?.[0] ? fmtVec3(twin.entity_states[0].position, 1) : "—"}
                </span>
                <span className="kv-k">Serving gNB / Beam</span>
                <span className="kv-v">
                  {String(twinLinkState.serving_gnb_id ?? "—")} / B
                  {String(twinLinkState.serving_beam_idx ?? "—")}
                </span>
                <span className="kv-k">
                  {twin?.mode === "INTERACTIVE_GEOMETRIC_TWIN"
                    ? "Geometric Est SNR"
                    : "Cached RF SNR"}
                </span>
                <span className="kv-v">
                  {twin?.mode === "INTERACTIVE_GEOMETRIC_TWIN"
                    ? fmtNum(twinGeomEst?.primary_estimated_snr_db as number | null, 2, "dB")
                    : fmtNum(twinLinkState.primary_snr_db as number | null, 2, "dB")}
                </span>
                <span className="kv-k">Safety Decision</span>
                <span className="kv-v">
                  {twinRec
                    ? `${twinRec.selected_action} (${twinRec.safety_approved ? "SAFE" : "REJECTED"})`
                    : "—"}
                </span>
                <span className="kv-k">Sionna Verify Job</span>
                <span className="kv-v">
                  {String(
                    (twin?.verification_state?.active_job as Record<string, unknown> | undefined)?.state ??
                      (twin?.verification_state?.latest_result as Record<string, unknown> | undefined)?.status ??
                      twin?.verification_state?.mode ??
                      "IDLE"
                  )}
                </span>
              </div>
            )}

            {isReplay && (
              <div className="kv-list">
                <span className="kv-k">Trajectory</span>
                <span className="kv-v">{replayDrone?.trajectory_id ?? "—"}</span>
                <span className="kv-k">Position (m)</span>
                <span className="kv-v">
                  {replayDrone ? fmtVec3(replayDrone.position, 1) : "—"}
                </span>
                <span className="kv-k">Sionna RT SNR</span>
                <span className="kv-v">{fmtNum(replayChannel?.snr_proxy_db, 2, "dB")}</span>
                <span className="kv-k">Link Quality Proxy</span>
                <span className="kv-v">{fmtNum(replayChannel?.link_quality_proxy, 3)}</span>
                <span className="kv-k">Serving gNB / Beam</span>
                <span className="kv-v">
                  {replayCtrl ? `${replayCtrl.serving_gnb_id} (${replayCtrl.serving_beam_label})` : "—"}
                </span>
                <span className="kv-k">Policy / Last Action</span>
                <span className="kv-v">
                  {replayCtrl ? `${replayCtrl.policy_mode} / ${replayCtrl.last_action}` : "—"}
                </span>
              </div>
            )}
          </div>

          {isTwin && twin?.mode === "INTERACTIVE_GEOMETRIC_TWIN" && (
            <div className="eng-card" style={{ padding: 10, borderColor: "rgba(139, 92, 246, 0.35)" }}>
              <div className="mono" style={{ fontSize: 10.5, color: "#c4b5fd" }}>
                ANALYTICAL GEOMETRIC ESTIMATE · NOT SIONNA RT
              </div>
            <div style={{ fontSize: 12, color: "var(--text-secondary)", marginTop: 4 }}>
                Interactive Twin uses 3D Munich mesh visibility &amp; FSPL/beam formulas (
                <code className="inline-code">verified=false</code>). Queue Async Sionna Verify for
                full RT check.
              </div>
            </div>
          )}
        </div>
      )}

      {/* TAB 2: AI PREDICTION INSPECTOR */}
      {tab === "prediction" && (
        <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
          <div className="eng-card" style={{ padding: 12 }}>
            <div className="eng-card-header">
              <span>AI Prediction Inspector</span>
              <span className="badge badge-violet">
                {isReplay
                  ? `${replayPred?.horizon_ms ?? 250} ms`
                  : "1.0 s HORIZON"}
              </span>
            </div>

            {(isMulti || isDemo) && selectedAction && (
              <div className="kv-list">
                <span className="kv-k">Entity</span>
                <span className="kv-v">{selectedAction.uav_id}</span>
                <span className="kv-k">Current Est SNR (16-beam)</span>
                <span className="kv-v">{fmtNum(selectedAction.estimated_snr_db, 2, "dB")}</span>
                <span className="kv-k">Predicted 1s SNR (Sionna RT)</span>
                <span className="kv-v">
                  {fmtNum(selectedAction.predicted_snr_1s_db, 2, "dB")}{" "}
                  <span style={{ fontSize: 9.5, color: "#fcd34d" }}>(~11 dB scale offset)</span>
                </span>
                <span className="kv-k">Blockage Risk (1s)</span>
                <span className="kv-v">{fmtPct(selectedAction.predicted_blockage_prob)}</span>
                <span className="kv-k">Degradation Risk (1s)</span>
                <span className="kv-v">{fmtPct(selectedAction.predicted_degradation_prob)}</span>
                <span className="kv-k">Confidence / Valid</span>
                <span className="kv-v">
                  {fmtPct(selectedAction.prediction_confidence, 1)} /{" "}
                  {selectedAction.prediction_valid ? "VALID" : "INVALID"}
                </span>
                <span className="kv-k">Predictor</span>
                <span className="kv-v">Phase 8.6 Causal ML</span>
              </div>
            )}

            {(isMulti || isDemo) && selectedAction && (
              <div
                style={{
                  marginTop: 8,
                  padding: "6px 8px",
                  borderRadius: 4,
                  background: "rgba(245, 158, 11, 0.08)",
                  border: "1px solid rgba(245, 158, 11, 0.3)",
                  fontSize: 10.5,
                  color: "#fcd34d",
                  lineHeight: 1.45,
                }}
              >
                <strong>Scale Note (~11 dB offset):</strong> The frozen Phase 8.6 SNR regressor was trained on Sionna RT (~17 dB nominal) vs. the live 16-beam model (~28–29 dB). Compare blockage/degradation risk % alongside predicted dB.
              </div>
            )}

            {isTwin && (
              <div className="kv-list">
                <span className="kv-k">Model Identity</span>
                <span className="kv-v">
                  {twinP86?.model_identity ?? twinP86?.model_name ?? twinP86?.provenance ?? "—"}
                </span>
                <span className="kv-k">Horizon / Timestamp</span>
                <span className="kv-v">
                  {twinP86?.horizon_s != null ? `${twinP86.horizon_s.toFixed(2)} s` : "—"} @{" "}
                  {twinP86?.prediction_timestamp_s != null
                    ? `${twinP86.prediction_timestamp_s.toFixed(2)} s`
                    : "—"}
                </span>
                <span className="kv-k">Input Validity</span>
                <span className="kv-v">
                  {twinP86?.valid === false
                    ? `INVALID (${twinP86.invalid_reason ?? "stale/missing"})`
                    : twinP86
                      ? "VALID"
                      : "—"}
                </span>
                <span className="kv-k">Blockage Prob</span>
                <span className="kv-v">{fmtPct(twinP86?.blockage_prob)}</span>
                <span className="kv-k">Degradation Prob</span>
                <span className="kv-v">{fmtPct(twinP86?.degradation_prob)}</span>
                <span className="kv-k">Outage Prob</span>
                <span className="kv-v">{fmtPct(twinP86?.outage_prob)}</span>
                <span className="kv-k">Predicted SNR</span>
                <span className="kv-v">{fmtNum(twinP86?.predicted_snr_db, 2, "dB")}</span>
                <span className="kv-k">Confidence</span>
                <span className="kv-v">{fmtPct(twinP86?.confidence, 1)}</span>
              </div>
            )}

            {isReplay && replayPred && (
              <div className="kv-list">
                <span className="kv-k">Model</span>
                <span className="kv-v">
                  {replayPred.model_name} v{replayPred.model_version}
                </span>
                <span className="kv-k">Timestamp</span>
                <span className="kv-v">{replayPred.timestamp_s.toFixed(2)} s</span>
                <span className="kv-k">Degradation Prob</span>
                <span className="kv-v">{fmtPct(replayPred.degradation_prob)}</span>
                <span className="kv-k">Outage Prob</span>
                <span className="kv-v">{fmtPct(replayPred.outage_prob)}</span>
                <span className="kv-k">LoS → NLoS Prob</span>
                <span className="kv-v">{fmtPct(replayPred.los_to_nlos_prob)}</span>
                <span className="kv-k">Predicted SNR</span>
                <span className="kv-v">{fmtNum(replayPred.predicted_snr_db, 2, "dB")}</span>
                <span className="kv-k">Confidence</span>
                <span className="kv-v">{fmtPct(replayPred.confidence, 1)}</span>
              </div>
            )}
          </div>

          <div className="eng-card" style={{ padding: 12 }}>
            <div className="eng-card-header">
              <span>
                {predExplanation.isElevatedRisk
                  ? "Why Is This Link Expected to Degrade?"
                  : "Forecast Evidence & Interpretation"}
              </span>
              <span className="badge">CAUSAL EVIDENCE</span>
            </div>
            <p style={{ margin: "0 0 8px", fontSize: 12.5, fontWeight: 500 }}>
              {predExplanation.headline}
            </p>
            <ul style={{ margin: 0, paddingLeft: 16, fontSize: 12, color: "var(--text-secondary)" }}>
              {predExplanation.evidence.map((ev, i) => (
                <li key={i} style={{ marginBottom: 4 }}>
                  {ev}
                </li>
              ))}
            </ul>
          </div>

          <MiniLineChart
            title="Current vs Predicted SNR"
            unit="dB"
            xLabels={telemetryHistory.map((h) => h.label)}
            series={[
              {
                id: "cur",
                label: "Current Mean SNR",
                color: "#22d3ee",
                values: telemetryHistory.map((h) => h.meanSnr),
              },
              {
                id: "pred",
                label: "Predicted SNR",
                color: "#a78bfa",
                dashed: true,
                values: telemetryHistory.map((h) => h.predSnr),
              },
            ]}
            sourceLabel={mode}
          />
        </div>
      )}

      {/* TAB 3: NETWORK OPTIMIZATION INSPECTOR */}
      {tab === "optimization" && (
        <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
          <div className="eng-card" style={{ padding: 12 }}>
            <div className="eng-card-header">
              <span>Station Capacity &amp; Load</span>
              <span className="badge badge-emerald">
                {isDemo
                  ? "PHASE 9.4 DEMO"
                  : isMulti
                    ? multiSnap?.phase9_3_commit_status ?? "READY"
                    : "SINGLE TWIN"}
              </span>
            </div>

            {(isMulti || isDemo) && (
              <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                {Object.entries(
                  (isDemo
                    ? demoFrame?.operational_estimated_state?.gnb_loads
                    : multiSnap?.cooperative_decision?.gnb_loads) ?? {}
                ).map(([gid, load]) => {
                  const cap =
                    multiSnap?.gnbs.find((g) => g.gnb_id === gid)?.max_drones ??
                    (gid === "gNB_primary" && isDemo ? 2 : 2);
                  const overloaded = load > cap;
                  const pct = Math.min(100, (load / Math.max(1, cap)) * 100);
                  return (
                    <div key={gid}>
                      <div
                        className="mono"
                        style={{
                          display: "flex",
                          justifyContent: "space-between",
                          fontSize: 11,
                          marginBottom: 3,
                        }}
                      >
                        <span>{gid}</span>
                        <span style={{ color: overloaded ? "#f87171" : "var(--text-secondary)" }}>
                          {load} / {cap} UAVs
                        </span>
                      </div>
                      <div style={{ height: 5, background: "#141c27", borderRadius: 2 }}>
                        <div
                          style={{
                            width: `${pct}%`,
                            height: "100%",
                            borderRadius: 2,
                            background: overloaded ? "#ef4444" : "#22d3ee",
                          }}
                        />
                      </div>
                    </div>
                  );
                })}
              </div>
            )}

            {isTwin && (
              <div className="kv-list">
                <span className="kv-k">Serving gNB</span>
                <span className="kv-v">{String(twinLinkState.serving_gnb_id ?? "—")}</span>
                <span className="kv-k">Proposed → Approved</span>
                <span className="kv-v">
                  {twinRec ? `${twinRec.proposed_action} → ${twinRec.selected_action}` : "—"}
                </span>
                <span className="kv-k">Safety Gate / Exec</span>
                <span className="kv-v">
                  {twinRec
                    ? `${twinRec.safety_approved ? "APPROVED" : "REJECTED"} / ${
                        twinRec.executed ? "EXECUTED" : "HELD"
                      }`
                    : "—"}
                </span>
                <span className="kv-k">Rejected Unsafe</span>
                <span className="kv-v">{String(twin?.decisions?.rejected_unsafe_count ?? 0)}</span>
              </div>
            )}
          </div>

          {(isMulti || isDemo) && (
            <div className="eng-card" style={{ padding: 12 }}>
              <div className="eng-card-header">
                <span>Fleet Allocation Table</span>
                <span className="badge">
                  Fairness{" "}
                  {isDemo
                    ? fmtNum(demoFrame?.isolated_evaluation_truth?.jains_fairness, 3)
                    : fmtNum(getOptFairness(multiSnap?.phase9_3_optimization), 3)}
                </span>
              </div>
              <div style={{ fontSize: 11, color: "var(--text-muted)", marginBottom: 6 }}>
                Separates optimizer proposals (<code className="inline-code">Proposed</code>) from
                SafetyGate outputs (<code className="inline-code">Approved</code>) and execution
                (<code className="inline-code">EXEC</code> vs <code className="inline-code">HELD</code>).
              </div>
              <div className="table-scroll">
                <table className="eng-table fleet-alloc-table">
                  <thead>
                    <tr>
                      <th>UAV</th>
                      <th>gNB / Beam</th>
                      <th>Proposed</th>
                      <th>Approved</th>
                      <th>Gate / Exec</th>
                    </tr>
                  </thead>
                  <tbody>
                    {activeActions.map((a) => (
                      <tr key={a.uav_id}>
                        <td className="mono fleet-uav-cell">{a.uav_id}</td>
                        <td className="mono fleet-gnb-cell">
                          {a.serving_gnb_id} B{a.serving_beam_idx}
                        </td>
                        <td className="mono fleet-action-cell">{a.proposed_action}</td>
                        <td className="mono fleet-action-cell">{a.approved_action}</td>
                        <td className="mono">
                          <span className="fleet-gate-badges">
                            <span className={`badge ${a.safety_approved ? "badge-emerald" : "badge-red"}`}>
                              {a.safety_approved ? "APPROVED" : "REJECTED"}
                            </span>
                            <span className="badge">{a.action_applied ? "EXEC" : "HELD"}</span>
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              {activeActions.some((a) => !a.safety_approved && a.safety_rejections.length > 0) && (
                <div
                  style={{
                    marginTop: 8,
                    padding: 7,
                    borderRadius: 4,
                    background: "rgba(239, 68, 68, 0.08)",
                    border: "1px solid rgba(239, 68, 68, 0.35)",
                    fontSize: 11,
                    color: "#fecaca",
                  }}
                >
                  <strong className="mono">Safety Rejections:</strong>{" "}
                  {activeActions
                    .filter((a) => !a.safety_approved && a.safety_rejections.length > 0)
                    .map((a) => `${a.uav_id}: ${a.safety_rejections.join(", ")}`)
                    .join(" | ")}
                </div>
              )}
              {isMulti && (multiSnap?.phase9_3_optimization?.reason_summary ||
                (multiSnap?.phase9_3_optimization?.per_uav_explanations?.length ?? 0) > 0) && (
                <p style={{ margin: "10px 0 0", fontSize: 11.5, color: "var(--text-secondary)" }}>
                  <strong className="mono">Recorded Reason:</strong>{" "}
                  {multiSnap?.phase9_3_optimization?.reason_summary ??
                    multiSnap?.phase9_3_optimization?.per_uav_explanations
                      ?.map((e) => `${e.uav_id}: ${e.reason ?? e.rationale ?? e.selected_gnb_id ?? ""}`)
                      .join(" | ")}
                </p>
              )}
            </div>
          )}
        </div>
      )}

      {/* TAB 4: COUNTERFACTUAL ESTIMATES VS MODELED / EVALUATED COMPARISON */}
      {tab === "comparison" && (
        <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
          {allCfs.length > 0 && (
            <div className="eng-card" style={{ padding: 12 }}>
              <div className="eng-card-header">
                <span>Counterfactual Verification</span>
                <span className="badge badge-violet">COUNTERFACTUAL ESTIMATE</span>
              </div>
              <p style={{ margin: "0 0 8px", fontSize: 11.5, color: "var(--text-secondary)" }}>
                Compares post-action link SNR against an estimated counterfactual stay baseline (not
                a simultaneous physical measurement of the unchosen link).
              </p>
              {allCfs.map((cf) => (
                <div
                  key={cf.action_id}
                  style={{
                    background: "var(--bg-panel)",
                    border: "1px solid var(--border-subtle)",
                    borderRadius: 4,
                    padding: 9,
                    marginBottom: 8,
                  }}
                >
                  <div
                    className="mono"
                    style={{
                      display: "flex",
                      justifyContent: "space-between",
                      fontSize: 11,
                      marginBottom: 4,
                    }}
                  >
                    <span>
                      {cf.action_id} ({cf.action_type})
                    </span>
                    <span className={`badge ${cf.helped ? "badge-emerald" : "badge-amber"}`}>
                      {cf.outcome_label}
                    </span>
                  </div>
                  <div className="kv-list" style={{ fontSize: 11.5 }}>
                    <span className="kv-k">Pre-Action Est SNR</span>
                    <span className="kv-v">{fmtNum(cf.pre_action_snr_db, 2, "dB")}</span>
                    <span className="kv-k">Counterfactual (If Stayed)</span>
                    <span className="kv-v">{fmtNum(cf.counterfactual_snr_db, 2, "dB")}</span>
                    <span className="kv-k">Post-Action Link SNR</span>
                    <span className="kv-v">{fmtNum(cf.actual_snr_db, 2, "dB")}</span>
                    <span className="kv-k">Est. Counterfactual Gain</span>
                    <span
                      className="kv-v"
                      style={{
                        color: (cf.counterfactual_gain_db ?? 0) >= 0 ? "#34d399" : "#f87171",
                      }}
                    >
                      {cf.counterfactual_gain_db != null && cf.counterfactual_gain_db >= 0 ? "+" : ""}
                      {fmtNum(cf.counterfactual_gain_db, 2, "dB")}
                    </span>
                  </div>
                </div>
              ))}
            </div>
          )}

          <div className="eng-card" style={{ padding: 12 }}>
            <div className="eng-card-header">
              <span>Before vs After Optimization</span>
              <span
                className={`badge ${
                  isDemo
                    ? "badge-emerald"
                    : isReplay
                      ? "badge-amber"
                      : "badge-cyan"
                }`}
              >
                {isDemo
                  ? "PAIRED EVAL (SIM)"
                  : isReplay
                    ? "CACHED SIONNA RT"
                    : "MODELED FLEET ESTIMATE"}
              </span>
            </div>

            {isMulti && multiSnap?.metrics ? (
              <div className="kv-list">
                <span className="kv-k">Nearest Baseline Margin (Est.)</span>
                <span className="kv-v">{fmtNum(multiSnap.metrics.baseline_mean_margin_db, 2, "dB")}</span>
                <span className="kv-k">Coordinated Margin (Est.)</span>
                <span className="kv-v">{fmtNum(multiSnap.metrics.coordinated_mean_margin_db, 2, "dB")}</span>
                <span className="kv-k">Baseline Max gNB Load</span>
                <span className="kv-v">{multiSnap.metrics.baseline_max_gnb_load}</span>
                <span className="kv-k">Coordinated Max Load</span>
                <span className="kv-v">{multiSnap.metrics.coordinated_max_gnb_load}</span>
                <span className="kv-k">Congestion Offloads</span>
                <span className="kv-v">{multiSnap.metrics.congestion_offload_count}</span>
              </div>
            ) : isDemo && demoFrame ? (
              <div className="kv-list">
                <span className="kv-k">Tick Objective Before → After</span>
                <span className="kv-v">
                  {fmtNum(demoFrame.operational_estimated_state.objective_before, 3)} →{" "}
                  {fmtNum(demoFrame.operational_estimated_state.objective_after, 3)}
                </span>
                <span className="kv-k">7-Act Mean / P10 SNR (Sim)</span>
                <span className="kv-v">
                  {fmtNum(
                    Number(demonstrator?.demonstrator_kpis?.full_aethersense_7act_metrics?.mean_snr_db),
                    2,
                    "dB"
                  )}{" "}
                  /{" "}
                  {fmtNum(
                    Number(demonstrator?.demonstrator_kpis?.full_aethersense_7act_metrics?.p10_snr_db),
                    2,
                    "dB"
                  )}
                </span>
                <span className="kv-k">Outages / Cap Violations</span>
                <span className="kv-v">
                  {String(demonstrator?.demonstrator_kpis?.full_aethersense_7act_metrics?.outage_entity_ticks ?? 0)} /{" "}
                  {String(demonstrator?.demonstrator_kpis?.full_aethersense_7act_metrics?.capacity_violations ?? 0)}
                </span>
                <span className="kv-k">CF Verified / Est. Helped</span>
                <span className="kv-v">
                  {String(demonstrator?.demonstrator_kpis?.full_aethersense_7act_metrics?.counterfactual_verified ?? 0)} /{" "}
                  {String(demonstrator?.demonstrator_kpis?.full_aethersense_7act_metrics?.counterfactual_helped ?? 0)}
                </span>
              </div>
            ) : isReplay && replayCtrl && replayChannel ? (
              <div className="kv-list">
                <span className="kv-k">Reactive Counterpart SNR</span>
                <span className="kv-v">{fmtNum(replayCtrl.reactive_counterpart_snr_db, 2, "dB")}</span>
                <span className="kv-k">Predictive Controller SNR</span>
                <span className="kv-v">{fmtNum(replayCtrl.measured_snr_db, 2, "dB")}</span>
                <span className="kv-k">Reactive Action</span>
                <span className="kv-v">{replayCtrl.reactive_counterpart_action}</span>
                <span className="kv-k">Predictive Last Action</span>
                <span className="kv-v">{replayCtrl.last_action}</span>
              </div>
            ) : (
              <p className="mono" style={{ margin: 0, fontSize: 11.5, color: "var(--text-muted)" }}>
                Step simulation through a handover or blockage event to populate modeled and
                counterfactual before/after comparisons.
              </p>
            )}

            {isDemo && demonstrator?.demonstrator_kpis?.paired_d8_comparison_same_seed && (
              <div style={{ marginTop: 8, paddingTop: 8, borderTop: "1px solid var(--border-subtle)" }}>
                <div className="mono" style={{ fontSize: 10.5, color: "var(--text-muted)", marginBottom: 4 }}>
                  PAIRED D8 SAME-SEED BENCHMARK (20 STEPS, N=4 · MEASURED SIM EVAL)
                </div>
                <div className="kv-list" style={{ fontSize: 11.5 }}>
                  <span className="kv-k">Static Mean / P10 SNR</span>
                  <span className="kv-v">
                    {fmtNum(
                      Number(demonstrator.demonstrator_kpis.paired_d8_comparison_same_seed.STATIC_ALLOCATION?.mean_snr_db),
                      1,
                      "dB"
                    )}{" "}
                    /{" "}
                    {fmtNum(
                      Number(demonstrator.demonstrator_kpis.paired_d8_comparison_same_seed.STATIC_ALLOCATION?.p10_snr_db),
                      1,
                      "dB"
                    )}
                  </span>
                  <span className="kv-k">Reactive Mean / P10 SNR</span>
                  <span className="kv-v">
                    {fmtNum(
                      Number(demonstrator.demonstrator_kpis.paired_d8_comparison_same_seed.REACTIVE_SELECTION?.mean_snr_db),
                      1,
                      "dB"
                    )}{" "}
                    /{" "}
                    {fmtNum(
                      Number(demonstrator.demonstrator_kpis.paired_d8_comparison_same_seed.REACTIVE_SELECTION?.p10_snr_db),
                      1,
                      "dB"
                    )}
                  </span>
                  <span className="kv-k">Full AetherSense Mean / P10</span>
                  <span className="kv-v" style={{ color: "#34d399" }}>
                    {fmtNum(
                      Number(demonstrator.demonstrator_kpis.paired_d8_comparison_same_seed.FULL_AETHERSENSE?.mean_snr_db),
                      1,
                      "dB"
                    )}{" "}
                    /{" "}
                    {fmtNum(
                      Number(demonstrator.demonstrator_kpis.paired_d8_comparison_same_seed.FULL_AETHERSENSE?.p10_snr_db),
                      1,
                      "dB"
                    )}
                  </span>
                </div>
              </div>
            )}
          </div>

          <MiniLineChart
            title="Network SNR History"
            unit="dB"
            xLabels={telemetryHistory.map((h) => h.label)}
            series={[
              {
                id: "mean",
                label: "Mean SNR",
                color: "#22d3ee",
                values: telemetryHistory.map((h) => h.meanSnr),
              },
              {
                id: "min",
                label: "Min SNR",
                color: "#f59e0b",
                values: telemetryHistory.map((h) => h.minSnr),
              },
            ]}
            sourceLabel={mode}
          />

          <MiniLineChart
            title="Jain Fairness"
            unit="0–1"
            minY={0}
            maxY={1.05}
            height={115}
            xLabels={telemetryHistory.map((h) => h.label)}
            series={[
              {
                id: "fair",
                label: "Jain Fairness (1.0 = equal)",
                color: "#10b981",
                values: telemetryHistory.map((h) => h.jainsFairness),
              },
            ]}
            sourceLabel={mode}
          />

          <MiniLineChart
            title="Tick Latency"
            unit="ms"
            minY={0}
            height={115}
            xLabels={telemetryHistory.map((h) => h.label)}
            series={[
              {
                id: "lat",
                label: "Tick Latency (ms)",
                color: "#8b5cf6",
                values: telemetryHistory.map((h) => h.tickLatencyMs),
              },
            ]}
            sourceLabel={mode}
          />

          {showEvaluationTruth && (
            <MiniLineChart
              title="Track Estimation RMSE (Evaluation Truth Only)"
              unit="m"
              xLabels={telemetryHistory.map((h) => h.label)}
              series={[
                {
                  id: "rmse",
                  label: "Pos RMSE (m)",
                  color: "#c4b5fd",
                  values: telemetryHistory.map((h) => h.trackRmseM),
                },
              ]}
              sourceLabel="EVAL_TRUTH_ISOLATED"
            />
          )}
        </div>
      )}
    </aside>
  );
}
