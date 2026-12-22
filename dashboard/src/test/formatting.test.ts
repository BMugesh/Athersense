import { describe, expect, it } from "vitest";
import {
  buildAuditableEntriesFromMulti,
  buildPredictionExplanation,
  classifySnrTier,
  fmtNum,
  fmtPct,
} from "../utils/formatting";
import type { MultiNetworkSnapshot } from "../types/aethersense";

describe("formatting and causal explanation utilities", () => {
  it("formats numbers and percentages safely without fabricating missing values", () => {
    expect(fmtNum(null, 2, "dB")).toBe("—");
    expect(fmtNum(undefined, 1)).toBe("—");
    expect(fmtNum(Number.NaN, 1)).toBe("—");
    expect(fmtNum(25.346, 2, "dB")).toBe("25.35 dB");
    expect(fmtPct(null)).toBe("—");
    expect(fmtPct(0.842, 1)).toBe("84.2%");
  });

  it("classifies SNR visualization states consistently", () => {
    expect(classifySnrTier(25, true)).toBe("healthy");
    expect(classifySnrTier(11, true)).toBe("degrading");
    expect(classifySnrTier(2, false)).toBe("poor");
    expect(classifySnrTier(20, true, { available: false })).toBe("inactive");
    expect(classifySnrTier(20, true, { isAlternative: true })).toBe("alternative");
  });

  it("builds causal explanation strictly from provided inputs", () => {
    const res = buildPredictionExplanation({
      losAvailable: false,
      obstructingBuildingId: "Alter_Hof",
      blockageProb: 0.92,
      currentSnrDb: 24.5,
      predictedSnrDb: 4.1,
      predictionValid: true,
    });
    expect(res.headline).toContain("Elevated link degradation risk");
    expect(res.evidence.some((e) => e.includes("Alter_Hof"))).toBe(true);
    expect(res.evidence.some((e) => e.includes("92.0%"))).toBe(true);

    const invalidRes = buildPredictionExplanation({
      predictionValid: false,
      invalidReason: "stale_observation",
    });
    expect(invalidRes.headline).toContain("Prediction unavailable or invalid");
    expect(invalidRes.evidence.some((e) => e.includes("stale_observation"))).toBe(true);
  });

  it("extracts auditable 10-stage timeline from multi-network snapshot", () => {
    const mockSnap = {
      sequence_id: 7,
      simulation_time_s: 1.75,
      coord_frame: "munich_enu_m",
      environment_version: "munich-v1",
      gnbs: [],
      ground_truth_entities: [],
      visibility_matrix: {},
      raw_sensor_observations: [{}],
      uav_onboard_observations: [{}],
      suppressed_observation_ids: ["GHOST_1"],
      fused_tracks: [],
      cooperative_fused_tracks: [
        {
          track_id: "FTRK_1",
          lifecycle_state: "CONFIRMED",
          estimated_position_m: [10, 70, 14],
          pos_std_m: 1.2,
          confidence: 0.95,
          valid: true,
        },
      ],
      cooperative_track_counts: { confirmed: 1, coasting: 0 },
      cooperative_decision: {
        timestamp_s: 1.75,
        policy_mode: "phase9_3",
        actions: [
          {
            uav_id: "UAV_01",
            track_id: "FTRK_1",
            lifecycle_state: "CONFIRMED",
            serving_gnb_id: "gNB_backup",
            serving_beam_idx: 4,
            proposed_action: "SWITCH_LINK",
            approved_action: "SWITCH_LINK",
            safety_approved: true,
            safety_rejections: [],
            estimated_snr_db: 22.0,
            predicted_snr_1s_db: 12.0,
            predicted_blockage_prob: 0.72,
            predicted_degradation_prob: 0.65,
            prediction_valid: true,
            prediction_confidence: 0.91,
            utility_score: 0.8,
            priority_weight: 1.0,
            action_applied: true,
            provenance: "sensor_derived",
          },
        ],
        gnb_loads: { gNB_backup: 1 },
        resource_conflicts_resolved: 0,
        separation_warnings: [],
        degraded_uavs: [],
        counterfactual_results: [
          {
            action_id: "UAV_01_1750",
            action_type: "SWITCH_LINK",
            issued_at_s: 1.5,
            verified_at_s: 1.75,
            expected_snr_db: 22.0,
            actual_snr_db: 23.1,
            counterfactual_snr_db: 6.4,
            pre_action_snr_db: 24.0,
            snr_change_db: -0.9,
            counterfactual_gain_db: 16.7,
            environmental_shift_db: -17.6,
            helped: true,
            outcome_label: "IMPROVED",
            failure_attribution: "CONTROLLER_SUCCESS",
            summary: "Handover improved SNR by +16.7 dB.",
          },
        ],
        fusion_latency_ms: 1.2,
        allocation_latency_ms: 2.1,
        committed_to_simulation: true,
      },
      phase9_3_commit_status: "COMMITTED",
      resource_assignments: [],
      baseline_assignments: [],
      metrics: {
        drone_count: 1,
        active_gnb_count: 2,
        raw_obs_count: 1,
        fused_track_count: 1,
        suppressed_ghost_or_dup_count: 1,
        coordinated_mean_margin_db: 14,
        baseline_mean_margin_db: 10,
        coordinated_max_gnb_load: 1,
        baseline_max_gnb_load: 1,
        congestion_offload_count: 1,
        tick_latency_ms: 4.5,
      },
    } as unknown as MultiNetworkSnapshot;

    const entries = buildAuditableEntriesFromMulti(mockSnap);
    const types = entries.map((e) => e.eventType);
    expect(types).toContain("OBSERVATION_RECEIVED");
    expect(types).toContain("SENSOR_FUSION_UPDATED");
    expect(types).toContain("TRACK_STATE_UPDATED");
    expect(types).toContain("PREDICTIVE_INFERENCE_COMPLETED");
    expect(types).toContain("DEGRADATION_IDENTIFIED");
    expect(types).toContain("ALTERNATIVE_PROPOSED");
    expect(types).toContain("SAFETY_GATE_EVALUATED");
    expect(types).toContain("ACTION_COMMITTED_OR_REJECTED");
    expect(types).toContain("COUNTERFACTUAL_VERIFIED");
    expect(types).toContain("DIGITAL_TWIN_UPDATED");
  });
});
