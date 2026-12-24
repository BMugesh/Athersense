import type {
  AuditableTimelineEntry,
  CooperativeAllocationAction,
  CounterfactualResult,
  MultiNetworkSnapshot,
  TwinSessionSummary,
} from "../types/aethersense";

export function fmtNum(val: number | null | undefined, decimals = 2, unit = ""): string {
  if (val === null || val === undefined || typeof val !== "number" || !Number.isFinite(val)) {
    return "—";
  }
  const s = val.toFixed(decimals);
  return unit ? `${s} ${unit}` : s;
}

export function fmtVec3(vec: ReadonlyArray<number> | null | undefined, decimals = 1): string {
  if (!Array.isArray(vec) || vec.length === 0) return "—";
  return `(${vec.map((v) => (typeof v === "number" && Number.isFinite(v) ? v.toFixed(decimals) : "—")).join(", ")})`;
}

export function getOptObjective(val: unknown): number | null {
  if (typeof val === "number" && Number.isFinite(val)) return val;
  if (val && typeof val === "object" && "total_objective" in val) {
    const t = (val as { total_objective?: unknown }).total_objective;
    return typeof t === "number" && Number.isFinite(t) ? t : null;
  }
  return null;
}

export function getOptFairness(opt: {
  jains_fairness?: number;
  objective_after?: unknown;
} | null | undefined): number | null {
  if (!opt) return null;
  if (typeof opt.jains_fairness === "number" && Number.isFinite(opt.jains_fairness)) {
    return opt.jains_fairness;
  }
  if (opt.objective_after && typeof opt.objective_after === "object" && "jains_fairness_index" in opt.objective_after) {
    const j = (opt.objective_after as { jains_fairness_index?: unknown }).jains_fairness_index;
    return typeof j === "number" && Number.isFinite(j) ? j : null;
  }
  return null;
}

export function fmtPct(val: number | null | undefined, decimals = 1): string {
  if (val === null || val === undefined || !Number.isFinite(val)) {
    return "—";
  }
  return `${(val * 100).toFixed(decimals)}%`;
}

export type SignalVisualTier = "healthy" | "degrading" | "poor" | "alternative" | "inactive";

export function classifySnrTier(
  snrDb: number | null | undefined,
  los: boolean | null | undefined,
  opts?: { available?: boolean; isAlternative?: boolean; blockProb?: number | null }
): SignalVisualTier {
  if (opts?.available === false) return "inactive";
  if (opts?.isAlternative && (snrDb === null || snrDb === undefined || snrDb >= 10)) {
    return "alternative";
  }
  if (snrDb !== null && snrDb !== undefined) {
    if (snrDb < 5.0 || los === false) return "poor";
    if (snrDb < 14.0 || (opts?.blockProb != null && opts.blockProb >= 0.45)) return "degrading";
    return "healthy";
  }
  if (los === false) return "poor";
  if (opts?.blockProb != null && opts.blockProb >= 0.45) return "degrading";
  return "healthy";
}

export function signalColorForTier(tier: SignalVisualTier): string {
  switch (tier) {
    case "healthy":
      return "#22d3ee"; // Cyan
    case "degrading":
      return "#f59e0b"; // Amber/Yellow
    case "poor":
      return "#ef4444"; // Red
    case "alternative":
      return "#10b981"; // Green
    case "inactive":
    default:
      return "#64748b"; // Grey
  }
}

/**
 * Generates an evidence-based explanation strictly from actual backend prediction inputs,
 * model outputs, and decision records (never inventing unrecorded reasons).
 */
export function buildPredictionExplanation(params: {
  losAvailable?: boolean | null;
  blockageProb?: number | null;
  degradationProb?: number | null;
  outageProb?: number | null;
  currentSnrDb?: number | null;
  predictedSnrDb?: number | null;
  obstructingBuildingId?: string | null;
  nearestBuildingDistM?: number | null;
  servingGnbHealth?: string | null;
  predictionValid?: boolean | null;
  invalidReason?: string | null;
  rationale?: string[];
  domainScaleOffsetExpected?: boolean;
}): { headline: string; evidence: string[]; isElevatedRisk: boolean } {
  const evidence: string[] = [];

  if (params.predictionValid === false) {
    evidence.push(
      `Model marked prediction invalid${params.invalidReason ? ` (${params.invalidReason})` : ""}.`
    );
  }
  if (params.losAvailable === false) {
    evidence.push(
      params.obstructingBuildingId
        ? `Geometric LoS obstructed by ${params.obstructingBuildingId}.`
        : "Direct LoS is currently obstructed (NLoS)."
    );
  } else if (params.losAvailable === true) {
    evidence.push("Direct geometric LoS is currently clear.");
  }
  if (params.servingGnbHealth && params.servingGnbHealth !== "ONLINE") {
    evidence.push(`Serving station health reported as ${params.servingGnbHealth}.`);
  }
  if (params.blockageProb !== null && params.blockageProb !== undefined) {
    evidence.push(`Predicted blockage probability: ${(params.blockageProb * 100).toFixed(1)}%.`);
  }
  if (params.degradationProb !== null && params.degradationProb !== undefined) {
    evidence.push(`Predicted degradation probability: ${(params.degradationProb * 100).toFixed(1)}%.`);
  }
  if (params.outageProb !== null && params.outageProb !== undefined && params.outageProb >= 0.1) {
    evidence.push(`Predicted outage probability: ${(params.outageProb * 100).toFixed(1)}%.`);
  }
  if (
    params.currentSnrDb !== null &&
    params.currentSnrDb !== undefined &&
    params.predictedSnrDb !== null &&
    params.predictedSnrDb !== undefined
  ) {
    const delta = params.predictedSnrDb - params.currentSnrDb;
    evidence.push(
      `Forecast SNR shift: ${params.currentSnrDb.toFixed(1)} dB -> ${params.predictedSnrDb.toFixed(1)} dB (${delta >= 0 ? "+" : ""}${delta.toFixed(1)} dB).`
    );
  }
  if (params.nearestBuildingDistM !== null && params.nearestBuildingDistM !== undefined) {
    evidence.push(`Nearest building surface: ${params.nearestBuildingDistM.toFixed(1)} m.`);
  }
  if (params.rationale && params.rationale.length > 0) {
    evidence.push(`Controller record: ${params.rationale.slice(0, 2).join("; ")}`);
  }

  const genuineRisk =
    (params.blockageProb ?? 0) >= 0.45 ||
    (params.degradationProb ?? 0) >= 0.45 ||
    params.losAvailable === false ||
    (params.servingGnbHealth !== null && params.servingGnbHealth !== undefined && params.servingGnbHealth !== "ONLINE");

  const snrDrop =
    params.predictedSnrDb != null && params.currentSnrDb != null
      ? params.currentSnrDb - params.predictedSnrDb
      : 0;

  const hasScaleOffsetGap =
    Boolean(params.domainScaleOffsetExpected) && !genuineRisk && snrDrop > 3;

  const headline =
    params.predictionValid === false
      ? "Prediction unavailable or invalid — fallback/hold safety rules apply."
      : genuineRisk
        ? "Elevated link degradation risk detected from causal propagation & geometry features."
        : hasScaleOffsetGap
          ? "Direct geometry is clear and blockage risk is low — displayed SNR drop reflects the ~11 dB uncalibrated regressor scale offset."
          : snrDrop > 3
            ? "Predicted SNR is lower than current estimated SNR — monitor link margin closely."
            : "Link propagation forecast remains stable within nominal operating thresholds.";

  return {
    headline,
    evidence: evidence.length > 0 ? evidence : ["No causal degradation drivers reported in current backend frame."],
    isElevatedRisk: genuineRisk || (!hasScaleOffsetGap && snrDrop > 3),
  };
}

/**
 * Extracts the 10-stage auditable pipeline sequence from a real MultiNetworkSnapshot.
 */
export function buildAuditableEntriesFromMulti(
  snap: MultiNetworkSnapshot | null
): AuditableTimelineEntry[] {
  if (!snap) return [];
  const tickStr = `Tick #${snap.sequence_id} (${snap.simulation_time_s.toFixed(2)}s)`;
  const entries: AuditableTimelineEntry[] = [];
  const rawCount = snap.raw_sensor_observations?.length ?? 0;
  const onboardCount = snap.uav_onboard_observations?.length ?? 0;
  const tracks = snap.cooperative_fused_tracks ?? [];
  const actions: CooperativeAllocationAction[] = snap.cooperative_decision?.actions ?? [];
  const cfs: CounterfactualResult[] = snap.cooperative_decision?.counterfactual_results ?? [];

  entries.push({
    id: `${snap.sequence_id}-obs`,
    tickOrTime: tickStr,
    stageOrder: 1,
    eventType: "OBSERVATION_RECEIVED",
    entityId: `Fleet (${actions.length || snap.ground_truth_entities.length} UAVs)`,
    statusTag: "OBSERVED",
    resultSummary: `${rawCount} ISAC node returns + ${onboardCount} UAV GNSS/IMU frames ingested`,
    subsystem: "Phase 9.2 SensorToTrack",
  });

  entries.push({
    id: `${snap.sequence_id}-fus`,
    tickOrTime: tickStr,
    stageOrder: 2,
    eventType: "SENSOR_FUSION_UPDATED",
    entityId: "Cooperative EKF+CI",
    statusTag: "OBSERVED",
    resultSummary: `Suppressed ${snap.suppressed_observation_ids?.length ?? 0} clutter/dup returns; fusion ${snap.cooperative_decision?.fusion_latency_ms?.toFixed(2) ?? "—"} ms`,
    subsystem: "Phase 9.3.2 FastFusion",
  });

  const confirmed = snap.cooperative_track_counts?.confirmed ?? tracks.filter((t) => t.lifecycle_state === "CONFIRMED").length;
  entries.push({
    id: `${snap.sequence_id}-trk`,
    tickOrTime: tickStr,
    stageOrder: 3,
    eventType: "TRACK_STATE_UPDATED",
    entityId: `${tracks.length} tracks`,
    statusTag: "OBSERVED",
    resultSummary: `${confirmed} CONFIRMED / ${tracks.length} active tracks (${snap.cooperative_track_counts?.coasting ?? 0} coasting)`,
    subsystem: "Track Lifecycle",
  });

  for (const act of actions) {
    const validPred = act.prediction_valid;
    entries.push({
      id: `${snap.sequence_id}-pred-${act.uav_id}`,
      tickOrTime: tickStr,
      stageOrder: 4,
      eventType: "PREDICTIVE_INFERENCE_COMPLETED",
      entityId: act.uav_id,
      statusTag: validPred ? "OBSERVED" : "REJECTED",
      resultSummary: validPred
        ? `SNR_1s=${fmtNum(act.predicted_snr_1s_db, 1, "dB")}, blk_p=${fmtPct(act.predicted_blockage_prob)}, conf=${fmtPct(act.prediction_confidence, 0)}`
        : "Prediction marked invalid/unavailable",
      subsystem: "Phase 8.6 Batched Predictor",
    });

    if ((act.predicted_blockage_prob ?? 0) >= 0.45 || (act.predicted_degradation_prob ?? 0) >= 0.45 || act.degraded_reason) {
      entries.push({
        id: `${snap.sequence_id}-deg-${act.uav_id}`,
        tickOrTime: tickStr,
        stageOrder: 5,
        eventType: "DEGRADATION_IDENTIFIED",
        entityId: act.uav_id,
        statusTag: "OBSERVED",
        resultSummary: act.degraded_reason
          ? `Flagged: ${act.degraded_reason}`
          : `Blockage risk ${fmtPct(act.predicted_blockage_prob)} / deg risk ${fmtPct(act.predicted_degradation_prob)}`,
        subsystem: "Causal Predictor",
      });
    }

    if (act.proposed_action !== "MAINTAIN") {
      entries.push({
        id: `${snap.sequence_id}-prop-${act.uav_id}`,
        tickOrTime: tickStr,
        stageOrder: 6,
        eventType: "ALTERNATIVE_PROPOSED",
        entityId: act.uav_id,
        statusTag: "PROPOSED",
        resultSummary: `Proposed ${act.proposed_action} -> ${act.serving_gnb_id} (beam ${act.serving_beam_idx}, utility ${act.utility_score.toFixed(3)})`,
        subsystem: "Phase 9.3 FleetOptimizer",
      });

      entries.push({
        id: `${snap.sequence_id}-safe-${act.uav_id}`,
        tickOrTime: tickStr,
        stageOrder: 7,
        eventType: "SAFETY_GATE_EVALUATED",
        entityId: act.uav_id,
        statusTag: act.safety_approved ? "APPROVED" : "REJECTED",
        resultSummary: act.safety_approved
          ? `Approved ${act.approved_action}`
          : `Rejected (${act.safety_rejections.join(", ") || "policy constraint"}) -> ${act.approved_action}`,
        subsystem: "DeterministicSafetyGate",
      });

      entries.push({
        id: `${snap.sequence_id}-exec-${act.uav_id}`,
        tickOrTime: tickStr,
        stageOrder: 8,
        eventType: "ACTION_COMMITTED_OR_REJECTED",
        entityId: act.uav_id,
        statusTag: act.action_applied && act.safety_approved ? "EXECUTED" : "REJECTED",
        resultSummary: `${act.approved_action} on ${act.serving_gnb_id} (${snap.phase9_3_commit_status ?? "COMMITTED"})`,
        subsystem: "Phase 9.3 Orchestrator",
      });
    }
  }

  for (const cf of cfs) {
    entries.push({
      id: `${snap.sequence_id}-cf-${cf.action_id}`,
      tickOrTime: tickStr,
      stageOrder: 9,
      eventType: "COUNTERFACTUAL_VERIFIED",
      entityId: cf.action_id,
      statusTag: "VERIFIED",
      resultSummary: `${cf.outcome_label} (${cf.failure_attribution}): actual=${fmtNum(cf.actual_snr_db, 1, "dB")} vs cf=${fmtNum(cf.counterfactual_snr_db, 1, "dB")} (gain ${fmtNum(cf.counterfactual_gain_db, 1, "dB")})`,
      subsystem: "CounterfactualVerifier",
    });
  }

  entries.push({
    id: `${snap.sequence_id}-twin`,
    tickOrTime: tickStr,
    stageOrder: 10,
    eventType: "DIGITAL_TWIN_UPDATED",
    entityId: snap.scenario_id ?? "Multi-UAV Twin",
    statusTag: "EXECUTED",
    resultSummary: `Env ${snap.environment_version.slice(0, 22)}; tick latency ${fmtNum(snap.metrics?.tick_latency_ms, 2, "ms")}`,
    subsystem: "DigitalTwinState",
  });

  return entries;
}

export function buildAuditableEntriesFromTwin(
  twin: TwinSessionSummary | null
): AuditableTimelineEntry[] {
  if (!twin || !twin.session_id) return [];
  const tickStr = `Seq #${twin.sequence_id ?? 0} (${(twin.simulation_time_s ?? 0).toFixed(2)}s)`;
  const entries: AuditableTimelineEntry[] = [];
  const p86 = twin.predictions?.phase8_6_forecast;
  const rec = twin.decisions?.recovery_decision;
  const cf = twin.decisions?.counterfactual_verification;

  entries.push({
    id: `twin-${twin.sequence_id}-obs`,
    tickOrTime: tickStr,
    stageOrder: 1,
    eventType: "OBSERVATION_RECEIVED",
    entityId: "UAV_01",
    statusTag: "OBSERVED",
    resultSummary: `Mode ${twin.mode}; radar=${String(twin.sensing_state?.radar_available ?? false)}; env=${twin.environment_version?.slice(0, 18) ?? "munich"}`,
    subsystem: "DigitalTwinSession",
  });

  if (p86) {
    entries.push({
      id: `twin-${twin.sequence_id}-pred`,
      tickOrTime: tickStr,
      stageOrder: 4,
      eventType: "PREDICTIVE_INFERENCE_COMPLETED",
      entityId: "UAV_01",
      statusTag: p86.valid === false ? "REJECTED" : "OBSERVED",
      resultSummary: `blk_p=${fmtPct(p86.blockage_prob)}, deg_p=${fmtPct(p86.degradation_prob)}, pred_snr=${fmtNum(p86.predicted_snr_db, 1, "dB")}`,
      subsystem: "Phase 8.6 Predictor",
    });
  }

  if (rec) {
    entries.push({
      id: `twin-${twin.sequence_id}-prop`,
      tickOrTime: tickStr,
      stageOrder: 6,
      eventType: "ALTERNATIVE_PROPOSED",
      entityId: "UAV_01",
      statusTag: "PROPOSED",
      resultSummary: `Proposed ${rec.proposed_action ?? "MAINTAIN"} (${rec.serving_gnb_before ?? "?"} -> ${rec.serving_gnb_after ?? "?"})`,
      subsystem: "RecoveryController",
    });
    entries.push({
      id: `twin-${twin.sequence_id}-safe`,
      tickOrTime: tickStr,
      stageOrder: 7,
      eventType: "SAFETY_GATE_EVALUATED",
      entityId: "UAV_01",
      statusTag: rec.safety_approved ? "APPROVED" : "REJECTED",
      resultSummary: (rec.rationale ?? []).slice(0, 2).join("; ") || `Action ${rec.selected_action}`,
      subsystem: "DeterministicSafetyGate",
    });
  }

  if (cf) {
    entries.push({
      id: `twin-${twin.sequence_id}-cf`,
      tickOrTime: tickStr,
      stageOrder: 9,
      eventType: "COUNTERFACTUAL_VERIFIED",
      entityId: cf.action_id,
      statusTag: "VERIFIED",
      resultSummary: `${cf.outcome_label}: actual=${fmtNum(cf.actual_snr_db, 1, "dB")} vs cf=${fmtNum(cf.counterfactual_snr_db, 1, "dB")}`,
      subsystem: "CounterfactualVerifier",
    });
  }

  entries.push({
    id: `twin-${twin.sequence_id}-upd`,
    tickOrTime: tickStr,
    stageOrder: 10,
    eventType: "DIGITAL_TWIN_UPDATED",
    entityId: twin.session_id,
    statusTag: "EXECUTED",
    resultSummary: `Lifecycle=${twin.lifecycle_state}`,
    subsystem: "DigitalTwinSession",
  });

  return entries;
}
