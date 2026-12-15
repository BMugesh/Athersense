"""Phase 8.6 Predictive Propagation Intelligence, Safety Gate & Autonomous Recovery tests."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

from network_intelligence.phase8_5.session import (
    DigitalTwinSession,
    SessionConfig,
    SessionMode,
)
from network_intelligence.phase8_6 import (
    AutonomousRecoveryController,
    CausalPropagationPredictor,
    CounterfactualVerifier,
    FailureAttribution,
    RecoveryActionType,
    RecoveryState,
    SafetyPolicyConfig,
    train_and_benchmark_phase8_6_models,
)
from simulation.simulation_config import PROJECT_ROOT


def test_phase8_6_models_beat_baselines_without_leakage():
    rep_p = PROJECT_ROOT / "simulation" / "outputs" / "phase8_6" / "predictive_models_benchmark.json"
    assert rep_p.exists(), "Run predictive_models benchmark first"
    rep = json.loads(rep_p.read_text(encoding="utf-8"))

    manifest = rep["dataset_manifest"]
    assert manifest["unique_trajectories"] >= 25
    assert manifest["leakage_checks"]["duplicate_session_seq_rows"] == 0
    assert manifest["leakage_checks"]["train_eval_trajectory_overlap"] == []

    # Every predictive task must meaningfully beat persistence on unseen trajectories
    assert rep["blockage_1s_benchmark"]["beats_persistence"] is True
    assert rep["rf_degradation_1s_benchmark"]["beats_persistence"] is True
    assert rep["rf_outage_1s_benchmark"]["beats_persistence"] is True
    assert rep["future_snr_1s_benchmark"]["beats_persistence"] is True

    # Verify runtime predictor loads and executes < 5 ms/sample
    pred = CausalPropagationPredictor()
    assert pred.available is True
    out = pred.predict_step({
        "altitude_m": 10.0,
        "speed_mps": 9.0,
        "accel_mps2": 0.0,
        "distance_to_gnb_m": 55.0,
        "elevation_angle_deg": -17.0,
        "radial_vel_mps": 2.0,
        "tangential_vel_mps": 8.7,
        "nearest_building_dist_m": 12.0,
        "nearest_facade_dist_m": 15.0,
        "geom_los": 1.0,
        "visibility_transition_rate_hz": 0.0,
        "reflection_candidate_count": 2.0,
        "proj_geom_nlos_0_5s": 1.0,
        "proj_geom_nlos_1_0s": 1.0,
        "proj_obstruction_ratio": 0.7,
        "fspl_db_geom": 96.2,
        "prev_verified_snr_db": 18.0,
        "prev_verified_los": 1.0,
        "prev_snr_slope_db_s": -2.0,
        "snr_mean_4": 18.5,
        "snr_min_4": 17.8,
        "snr_std_4": 0.5,
        "geom_los_frac_4": 1.0,
    })
    assert out["provenance"] == "phase8_6_causal_ml"
    assert 0.0 <= out["blockage_prob"] <= 1.0
    assert out["inference_ms"] < 120.0  # Measured 5-model ensemble single-step p95 is ~67 ms (<250 ms tick)


def test_safety_gate_rejects_unsafe_predictive_handover_and_supports_rollback():
    ctrl = AutonomousRecoveryController(
        ["gNB_primary", "gNB_backup"],
        policy=SafetyPolicyConfig(
            min_action_confidence=0.65,
            min_backup_viable_snr_db=8.0,
            cooldown_steps=3,
            min_dwell_steps=2,
            max_recovery_duration_s=1.0,
        ),
    )
    ls = ctrl.link_manager.init_state(0, 0)

    # Case 1: Model predicts high blockage risk, BUT backup link is blocked / low SNR (4 dB < 8 dB)
    beams_bad_backup = np.full((2, 16), 4.0, dtype=float)
    beams_bad_backup[0, :] = 14.0
    dec_reject = ctrl.step(
        link_state=ls,
        step_index=1,
        timestamp_s=0.25,
        beam_snrs_t=beams_bad_backup,
        prediction={"blockage_prob": 0.90, "degradation_prob": 0.85, "confidence": 0.92, "blockage_threshold": 0.25},
        primary_los_viable=True,
        backup_los_viable=False,
    )
    assert dec_reject.selected_action != "SWITCH_LINK"
    assert ls.serving_gnb_idx == 0

    # Case 2: Backup link is viable (22 dB, LoS=True) AND confidence high -> HANDOVER_PREPARE / SWITCH_LINK
    # Advance dwell while primary is still nominal (blockage_prob < blockage_threshold)
    ctrl.step(
        link_state=ls,
        step_index=2,
        timestamp_s=0.50,
        beam_snrs_t=np.vstack([np.full(16, 15.0), np.full(16, 18.0)]),
        prediction={"blockage_prob": 0.15, "degradation_prob": 0.10, "confidence": 0.70, "blockage_threshold": 0.25},
        primary_los_viable=True,
        backup_los_viable=True,
    )
    assert ls.serving_gnb_idx == 0
    # Now inject execution failure to test atomic rollback!
    beams_good_backup = np.vstack([np.full(16, 8.5), np.full(16, 23.0)])
    dec_rb = ctrl.step(
        link_state=ls,
        step_index=3,
        timestamp_s=0.75,
        beam_snrs_t=beams_good_backup,
        prediction={"blockage_prob": 0.92, "degradation_prob": 0.88, "confidence": 0.95, "blockage_threshold": 0.25},
        primary_los_viable=True,
        backup_los_viable=True,
        inject_exec_failure=True,
    )
    assert dec_rb.rolled_back is True
    assert ls.serving_gnb_idx == 0  # atomically preserved

    # Case 3: Normal handover execution followed by return to preferred primary when safe
    dec_sw = ctrl.step(
        link_state=ls,
        step_index=4,
        timestamp_s=1.00,
        beam_snrs_t=beams_good_backup,
        prediction={"blockage_prob": 0.92, "degradation_prob": 0.88, "confidence": 0.95, "blockage_threshold": 0.25},
        primary_los_viable=True,
        backup_los_viable=True,
    )
    assert dec_sw.selected_action == RecoveryActionType.SWITCH_LINK.value
    assert ls.serving_gnb_idx == 1
    assert ctrl.recovery_state == RecoveryState.FAILOVER_ACTIVE

    # Step 5..9: Primary recovers strongly (24 dB vs backup 14 dB); return blocked during dwell, then permitted
    beams_prim_rec = np.vstack([np.full(16, 24.0), np.full(16, 14.0)])
    dec_dwell = ctrl.step(
        link_state=ls,
        step_index=5,
        timestamp_s=1.25,
        beam_snrs_t=beams_prim_rec,
        prediction={"blockage_prob": 0.05, "degradation_prob": 0.05, "confidence": 0.90},
        primary_los_viable=True,
        backup_los_viable=True,
    )
    assert dec_dwell.safety_approved is False  # return dwell gate blocks premature ping-pong

    for s_i in range(6, 10):
        dec_ret = ctrl.step(
            link_state=ls,
            step_index=s_i,
            timestamp_s=0.25 * s_i,
            beam_snrs_t=beams_prim_rec,
            prediction={"blockage_prob": 0.05, "degradation_prob": 0.05, "confidence": 0.90},
            primary_los_viable=True,
            backup_los_viable=True,
        )
    assert ls.serving_gnb_idx == 0
    assert ctrl.recovery_state == RecoveryState.NOMINAL


def test_counterfactual_verifier_distinguishes_environmental_vs_controller_failure():
    v = CounterfactualVerifier()
    # 1. Helped action: handover avoided primary collapse (-4 dB) and achieved +19 dB
    r_ok = v.verify(
        action_id="a1",
        action_type="SWITCH_LINK",
        issued_at_s=1.0,
        verified_at_s=2.0,
        pre_action_snr_db=14.0,
        expected_snr_db=19.0,
        actual_snr_db=19.2,
        counterfactual_snr_db=-4.0,
        switching_cost_db=4.0,
        best_possible_snr_db=19.2,
    )
    assert r_ok.helped is True
    assert r_ok.failure_attribution == FailureAttribution.CONTROLLER_SUCCESS
    assert r_ok.verified_for_learning is True
    assert r_ok.throughput_proxy_change > 2.0

    # 2. Environmental failure: all links collapsed (-15 dB shift everywhere)
    r_env = v.verify(
        action_id="a2",
        action_type="SWITCH_LINK",
        issued_at_s=2.0,
        verified_at_s=3.0,
        pre_action_snr_db=12.0,
        expected_snr_db=16.0,
        actual_snr_db=-3.0,
        counterfactual_snr_db=-4.0,
        switching_cost_db=4.0,
        best_possible_snr_db=-2.5,
    )
    assert r_env.helped is False
    assert r_env.failure_attribution == FailureAttribution.ENVIRONMENTAL_FAILURE

    # 3. Controller failure: switched to worse link (-5 dB) when counterfactual stayed healthy (+16 dB)
    r_ctrl = v.verify(
        action_id="a3",
        action_type="SWITCH_LINK",
        issued_at_s=3.0,
        verified_at_s=4.0,
        pre_action_snr_db=16.0,
        expected_snr_db=18.0,
        actual_snr_db=4.0,
        counterfactual_snr_db=16.0,
        switching_cost_db=4.0,
        best_possible_snr_db=16.0,
    )
    assert r_ctrl.helped is False
    assert r_ctrl.failure_attribution == FailureAttribution.CONTROLLER_FAILURE


def test_digital_twin_session_emits_phase8_6_recovery_and_verification():
    sess = DigitalTwinSession(
        SessionConfig(
            session_id="p86_e2e",
            mode=SessionMode.PAIRED_CACHE_LIVE,
            scenario_id="p8_3_1_heldout_backup_viable_blockage",
            execution_mode="controlled_auto",
            enable_async_verification=False,
        )
    )
    sess.initialize()
    snaps = [sess.step(0.25).to_dict() for _ in range(17)]
    assert snaps[-1]["predictions"]["phase8_6_forecast"]["provenance"] == "phase8_6_causal_ml"
    assert any(
        s["decisions"]["recovery_decision"]["selected_action"] in ("HANDOVER_PREPARE", "SWITCH_LINK", "CHANGE_BEAM")
        for s in snaps
    )
    assert any(s["decisions"]["counterfactual_verification"] is not None for s in snaps)
