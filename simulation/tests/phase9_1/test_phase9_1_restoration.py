"""Phase 9.1 Digital Twin Intelligence Pipeline Restoration automated test suite (Tests 1-12)."""

from __future__ import annotations

import math

import numpy as np
import pytest

from network_intelligence.phase8_5.adapters import DeltaSerializer
from network_intelligence.phase8_5.faults import FaultSpec, FaultType
from network_intelligence.phase8_5.session import (
    DigitalTwinSession,
    EntityControlCommand,
    EntitySpec,
    MotionCommandType,
    SessionConfig,
    SessionLifecycleState,
    SessionMode,
    WaypointNode,
)
from network_intelligence.phase8_6 import (
    AutonomousRecoveryController,
    CausalPropagationPredictor,
    DeterministicSafetyGate,
    SafetyPolicyConfig,
)


def _make_interactive_session(
    *,
    session_id: str,
    start_pos: tuple[float, float, float],
    waypoints: tuple[WaypointNode, ...] = (),
    fault_specs: tuple[FaultSpec, ...] = (),
    execution_mode: str = "controlled_auto",
) -> DigitalTwinSession:
    cfg = SessionConfig(
        session_id=session_id,
        mode=SessionMode.INTERACTIVE_GEOMETRIC_TWIN,
        execution_mode=execution_mode,
        enable_async_verification=False,
        entities=(EntitySpec(entity_id="UAV_01", start_pos=start_pos, waypoints=waypoints),),
    )
    sess = DigitalTwinSession(cfg, fault_specs=fault_specs)
    sess.initialize()
    sess.start()
    return sess


# Test 1 — Healthy Communication
def test_01_healthy_communication_interactive_twin():
    sess = _make_interactive_session(
        session_id="p91_t01",
        start_pos=(12.0, 52.0, 24.0),
        waypoints=(WaypointNode((16.0, 54.0, 24.0), duration_s=2.0, label="plaza_cruise"),),
    )
    snaps = [sess.step(0.25) for _ in range(6)]
    last = snaps[-1]

    # Geometry/sensing & explicit non-fabrication of real Sionna RF
    assert last.link_states["comm_available"] is False
    assert last.link_states["primary_snr_db"] is None
    assert last.link_states["geometric_estimate"]["source"] == "geometric_estimate"
    assert last.link_states["geometric_estimate"]["primary_los_geometric"] is True
    assert last.link_states["geometric_estimate"]["primary_estimated_snr_db"] > 15.0

    # Genuine sensing metadata (not hardcoded 15.0 m)
    gs = last.sensing_state["geometric_sensing"]
    assert gs["source"] == "geometric_3d_mesh_sensing"
    assert gs["nearest_building_dist_m"] is not None
    assert gs["nearest_building_dist_m"] != 15.0

    # Valid Phase 8.6 AI inference
    fc = last.predictions["phase8_6_forecast"]
    assert fc["valid"] is True
    assert fc["provenance"] == "phase8_6_causal_ml"
    assert fc["confidence"] >= 0.60
    assert fc["blockage_prob"] < 0.25

    # No unnecessary gNB handover on healthy path
    assert all(s.link_states["serving_gnb_id"] == "gNB_primary" for s in snaps)
    assert last.decisions["selected_action"] in ("MAINTAIN", "CHANGE_BEAM")


# Test 2 — Progressive Signal Degradation
def test_02_progressive_signal_degradation():
    sess = _make_interactive_session(
        session_id="p91_t02",
        start_pos=(12.0, 62.0, 12.0),
        waypoints=(WaypointNode((-28.0, 62.0, 12.0), duration_s=4.0, label="shadow_entry"),),
    )
    snaps = [sess.step(0.25) for _ in range(16)]
    first_est = snaps[1].link_states["geometric_estimate"]
    late_est = snaps[-1].link_states["geometric_estimate"]
    first_fc = snaps[1].predictions["phase8_6_forecast"]
    late_fc = snaps[-1].predictions["phase8_6_forecast"]

    assert first_est["primary_los_geometric"] is True
    assert late_est["primary_los_geometric"] is False
    assert late_est["primary_obstruction_building_id"] == "Neues_Rathaus"
    assert late_est["primary_estimated_snr_db"] < first_est["primary_estimated_snr_db"] - 10.0
    assert late_est["primary_estimated_link_quality"] < first_est["primary_estimated_link_quality"]
    assert late_fc["blockage_prob"] > first_fc["blockage_prob"] + 0.50
    assert late_fc["predicted_snr_db"] < first_fc["predicted_snr_db"] - 10.0


# Test 3 — Predictive Blockage Detection (Strictly Causal Lead Time)
def test_03_predictive_blockage_detection_before_onset():
    sess = _make_interactive_session(
        session_id="p91_t03",
        start_pos=(12.0, 62.0, 12.0),
        waypoints=(WaypointNode((-28.0, 62.0, 12.0), duration_s=4.0, label="shadow_entry"),),
    )
    snaps = [sess.step(0.25) for _ in range(16)]

    onset_seq = next(
        s.sequence_id for s in snaps if not s.link_states["geometric_estimate"]["primary_los_geometric"]
    )
    warn_seq = next(
        s.sequence_id
        for s in snaps
        if s.predictions["phase8_6_forecast"]["valid"]
        and s.predictions["phase8_6_forecast"]["blockage_prob"] >= s.predictions["phase8_6_forecast"]["blockage_threshold"]
    )
    # Causal warning MUST fire strictly before the LoS->NLoS transition
    assert warn_seq < onset_seq
    warn_snap = snaps[warn_seq - 1]
    assert warn_snap.link_states["geometric_estimate"]["primary_los_geometric"] is True
    fc = warn_snap.predictions["phase8_6_forecast"]
    assert fc["prediction_timestamp_s"] == pytest.approx(warn_snap.simulation_time_s)
    assert fc["source_observation_timestamp_s"] <= fc["prediction_timestamp_s"]


# Test 4 — Intelligent Alternative Path Selection
def test_04_intelligent_alternative_path_selection():
    sess = _make_interactive_session(
        session_id="p91_t04",
        start_pos=(12.0, 62.0, 12.0),
        waypoints=(WaypointNode((-24.0, 62.0, 12.0), duration_s=3.5, label="switch_path"),),
    )
    snaps = [sess.step(0.25) for _ in range(16)]
    switches = [s for s in snaps if s.decisions["selected_action"] == "SWITCH_LINK"]
    assert len(switches) >= 1
    sw = switches[0]
    rec = sw.decisions["recovery_decision"]
    assert rec["safety_approved"] is True
    assert rec["serving_gnb_after"] == "gNB_backup"
    assert sw.link_states["serving_gnb_id"] == "gNB_backup"
    assert sw.link_states["geometric_estimate"]["backup_los_geometric"] is True
    assert sw.link_states["geometric_estimate"]["backup_estimated_snr_db"] > 20.0


# Test 5 — Post-Rerouting Validation & Counterfactual Comparison
def test_05_post_rerouting_validation_and_counterfactual():
    sess = _make_interactive_session(
        session_id="p91_t05",
        start_pos=(12.0, 62.0, 12.0),
        waypoints=(
            WaypointNode((-24.0, 62.0, 12.0), duration_s=3.6, label="cross"),
            WaypointNode((-24.0, 62.0, 12.0), duration_s=2.0, mode="hover", label="hold"),
        ),
    )
    snaps = [sess.step(0.25) for _ in range(20)]
    sw_cfs = [
        s.decisions["counterfactual_verification"]
        for s in snaps
        if s.decisions.get("counterfactual_verification")
        and s.decisions["counterfactual_verification"]["action_type"] == "SWITCH_LINK"
    ]
    assert len(sw_cfs) >= 1
    cf = sw_cfs[-1]
    assert cf["outcome_label"] == "IMPROVED"
    assert cf["counterfactual_gain_db"] > 10.0
    assert cf["actual_snr_db"] > cf["counterfactual_snr_db"] + 10.0
    assert cf["switching_cost_db"] == pytest.approx(4.0)


# Test 6 — No Unnecessary Switching Under Minor Signal Fluctuations
def test_06_no_unnecessary_switching_with_minor_fluctuations():
    faults = (
        FaultSpec(
            fault_id="minor_jitter",
            fault_type=FaultType.LINK_QUALITY_DEGRADATION,
            start_time_s=0.5,
            duration_s=1.5,
            target_entity="gNB_primary",
            snr_penalty_db=2.0,
            seed=42,
        ),
    )
    sess = _make_interactive_session(
        session_id="p91_t06",
        start_pos=(12.0, 52.0, 24.0),
        waypoints=(WaypointNode((14.0, 54.0, 24.0), duration_s=3.0, label="healthy"),),
        fault_specs=faults,
    )
    snaps = [sess.step(0.25) for _ in range(12)]
    assert all(s.link_states["serving_gnb_id"] == "gNB_primary" for s in snaps)
    assert not any(s.decisions["selected_action"] == "SWITCH_LINK" for s in snaps)


# Test 7 — Missing Observation Handling
def test_07_missing_observation_handling_no_false_confidence():
    pred = CausalPropagationPredictor()
    empty_out = pred.predict_step({})
    assert empty_out["valid"] is False
    assert empty_out["confidence"] == 0.0
    assert empty_out["invalid_reason"] == "insufficient_input_features"
    assert empty_out["blockage_prob"] is None

    # Inside DigitalTwinSession, TELEMETRY_DROPOUT must mark telemetry missing and block speculative switch
    faults = (
        FaultSpec(
            fault_id="drop_1",
            fault_type=FaultType.TELEMETRY_DROPOUT,
            start_time_s=0.5,
            duration_s=1.0,
            target_entity="comm",
        ),
    )
    sess = _make_interactive_session(
        session_id="p91_t07",
        start_pos=(12.0, 62.0, 12.0),
        waypoints=(WaypointNode((-24.0, 62.0, 12.0), duration_s=3.5, label="drop_cross"),),
        fault_specs=faults,
    )
    drop_snaps = [sess.step(0.25) for _ in range(5)]
    mid = drop_snaps[2]  # t=0.75s, during dropout
    assert mid.sensing_state["sensing_stale"] is True
    assert mid.predictions["feature_meta"]["telemetry_available"] is False
    assert mid.predictions["phase8_6_forecast"]["feature_availability"]["missing_rf_features"] is True
    assert mid.decisions["selected_action"] != "SWITCH_LINK"


# Test 8 — Invalid / OOD Prediction Handling
def test_08_invalid_ood_prediction_cannot_trigger_autonomous_action():
    pred = CausalPropagationPredictor()
    ood = pred.predict_step(
        {
            "altitude_m": 25.0,
            "speed_mps": 10.0,
            "distance_to_gnb_m": -100.0,  # physically impossible
            "geom_los": 1.0,
            "nearest_building_dist_m": 1e6,
            "nearest_facade_dist_m": 20.0,
            "proj_geom_nlos_0_5s": 0.0,
            "proj_geom_nlos_1_0s": 0.0,
        }
    )
    assert ood["valid"] is False
    assert ood["confidence"] == 0.0
    assert ood["provenance"] == "invalid_out_of_distribution"

    ctrl = AutonomousRecoveryController(["gNB_primary", "gNB_backup"], SafetyPolicyConfig())
    ls = ctrl.link_manager.init_state(0, 0)
    # Borderline 9.5 dB would trigger HANDOVER_PREPARE/SWITCH_LINK if prediction were falsely trusted,
    # OR even with corrupted blockage_prob=0.95 & valid=False, SafetyGate must block predictive handover.
    beams = np.vstack([np.full(16, 14.0), np.full(16, 22.0)])
    bad_pred = dict(ood, blockage_prob=0.95, blockage_threshold=0.25)
    dec = ctrl.step(
        link_state=ls,
        step_index=3,
        timestamp_s=0.75,
        beam_snrs_t=beams,
        prediction=bad_pred,
        primary_los_viable=True,
        backup_los_viable=True,
    )
    assert dec.selected_action == "MAINTAIN"
    assert ls.serving_gnb_idx == 0


# Test 9 — SafetyGate Enforcement
def test_09_safety_gate_enforces_physical_viability_and_stale_blocks():
    gate = DeterministicSafetyGate(["gNB_primary", "gNB_backup"], SafetyPolicyConfig())
    ctrl = AutonomousRecoveryController(["gNB_primary", "gNB_backup"], SafetyPolicyConfig())
    ls = ctrl.link_manager.init_state(0, 0)
    ls.steps_since_gnb_switch = 10

    # Unsafe occluded low-SNR backup
    d1 = gate.evaluate(
        proposed_action="SWITCH_LINK",
        target_gnb_idx=1,
        target_beam_idx=0,
        link_state=ls,
        link_manager=ctrl.link_manager,
        cur_snr_db=11.0,
        target_snr_db=4.0,
        prediction_confidence=0.90,
        backup_los_viable=False,
        primary_los_viable=True,
        primary_best_snr_db=11.0,
        prediction_valid=True,
    )
    assert d1.approved is False
    assert d1.approved_action == "MAINTAIN"

    # Invalid prediction gate
    d2 = gate.evaluate(
        proposed_action="HANDOVER_PREPARE",
        target_gnb_idx=1,
        target_beam_idx=0,
        link_state=ls,
        link_manager=ctrl.link_manager,
        cur_snr_db=16.0,
        target_snr_db=22.0,
        prediction_confidence=0.90,
        backup_los_viable=True,
        primary_los_viable=True,
        primary_best_snr_db=16.0,
        prediction_valid=False,
    )
    assert d2.approved is False
    assert d2.rejections[0].gate_name == "PREDICTION_VALIDITY_GATE"


# Test 10 — Simulation Mode Parity (PAIRED_CACHE_LIVE vs INTERACTIVE_GEOMETRIC_TWIN)
def test_10_simulation_mode_parity_and_unified_pipeline():
    s_cached = DigitalTwinSession(
        SessionConfig(
            session_id="p91_t10_cached",
            mode=SessionMode.PAIRED_CACHE_LIVE,
            scenario_id="p8_3_1_heldout_backup_viable_blockage",
            enable_async_verification=False,
        )
    )
    s_cached.initialize()
    s_cached.start()
    c_snaps = [s_cached.step(0.25) for _ in range(18)]

    s_inter = _make_interactive_session(
        session_id="p91_t10_inter",
        start_pos=(12.0, 62.0, 12.0),
        waypoints=(WaypointNode((-28.0, 62.0, 12.0), duration_s=4.0, label="parity_cross"),),
    )
    i_snaps = [s_inter.step(0.25) for _ in range(18)]

    for snaps, mode_tag in ((c_snaps, "cached"), (i_snaps, "interactive")):
        # Both modes must run Phase 8.6 inference cleanly
        assert any(s.predictions.get("phase8_6_forecast", {}).get("valid") is True for s in snaps), mode_tag
        # Both modes must proactively switch cleanly with safety verification and CF evaluation
        assert any(s.decisions["selected_action"] in ("HANDOVER_PREPARE", "SWITCH_LINK") for s in snaps), mode_tag
        assert any(s.link_states["serving_gnb_id"] == "gNB_backup" for s in snaps), mode_tag
        assert any(s.decisions.get("counterfactual_verification") is not None for s in snaps), mode_tag
        # Single authoritative decision loop: top-level decisions must match recovery_decision
        for s in snaps:
            rec = s.decisions["recovery_decision"]
            assert s.decisions["selected_action"] == rec["selected_action"]
            assert s.link_states["serving_gnb_id"] == rec["serving_gnb_after"]

    # Specifically verify deg_prob * 0.0 defect is gone in PAIRED_CACHE_LIVE
    assert any(
        (s.predictions["ml_forecast"]["deg_prob"] or 0.0) > 0.10
        and s.predictions["ml_forecast"]["deg_prob"] == pytest.approx(s.predictions["phase8_6_forecast"]["degradation_prob"])
        for s in c_snaps
    )
    # Specifically verify no 15.0 hardcoded distances on cached trajectory where true min dist differs
    assert any(
        s.sensing_state["geometric_features"]["nearest_building_dist_m"] != 15.0
        for s in c_snaps
    )


# Test 11 — Temporal Consistency (Timestamps, Accel, Doppler, Visibility Transitions)
def test_11_temporal_consistency_and_state_history():
    sess = _make_interactive_session(
        session_id="p91_t11",
        start_pos=(10.0, 62.0, 12.0),
        waypoints=(WaypointNode((-26.0, 62.0, 12.0), duration_s=4.0, label="accel_cross"),),
    )
    sess.apply_command(
        EntityControlCommand(
            command_type=MotionCommandType.SET_ACCELERATION,
            entity_id="UAV_01",
            acceleration=(-4.0, 0.0, 0.0),
        )
    )
    snaps = [sess.step(0.25) for _ in range(14)]
    assert [s.sequence_id for s in snaps] == list(range(1, 15))
    for idx in range(1, len(snaps)):
        assert snaps[idx].simulation_time_s > snaps[idx - 1].simulation_time_s

    # Acceleration history populated (>0) and Doppler shifts respond dynamically as radial speed grows
    assert snaps[2].sensing_state["geometric_sensing"]["accel_mps2"] > 1.0
    dopp_early = snaps[2].link_states["geometric_estimate"]["estimated_doppler_hz"]
    dopp_late = snaps[-1].link_states["geometric_estimate"]["estimated_doppler_hz"]
    assert dopp_early is not None and abs(dopp_early) > 0.5
    assert dopp_late is not None and abs(dopp_late) > 100.0
    assert abs(dopp_late) > abs(dopp_early)

    # Visibility transition rate becomes positive once UAV crosses LoS -> NLoS shadow edge
    assert any(s.sensing_state["geometric_sensing"]["visibility_transition_rate_hz"] > 0.0 for s in snaps)


# Test 12 — Session Recovery (Pause / Resume / Delta Budget / No Duplicate Loops)
def test_12_session_pause_resume_and_delta_budget():
    sess = _make_interactive_session(
        session_id="p91_t12",
        start_pos=(12.0, 62.0, 12.0),
        waypoints=(WaypointNode((-24.0, 62.0, 12.0), duration_s=4.0, label="pause_test"),),
    )
    ser = DeltaSerializer()
    s1 = sess.step(0.25)
    _, bytes1, _ = ser.serialize_delta(s1, include_static_once=True)
    assert bytes1 < DeltaSerializer.PAYLOAD_BUDGET_BYTES

    assert sess.pause() == SessionLifecycleState.PAUSED
    assert sess.start() == SessionLifecycleState.RUNNING

    s2 = sess.step(0.25)
    _, bytes2, _ = ser.serialize_delta(s2, include_static_once=True)
    assert bytes2 < DeltaSerializer.PAYLOAD_BUDGET_BYTES
    assert s2.sequence_id == 2
    assert len(sess._recovery_ctrl.decision_history) == 2
    assert s2.decisions["selected_action"] == s2.decisions["recovery_decision"]["selected_action"]
