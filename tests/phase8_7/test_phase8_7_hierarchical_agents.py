"""Phase 8.7 Hierarchical Multi-Agent Network Intelligence & Conflict Resolution tests."""

from __future__ import annotations

import pytest

from agents.coordinator import coordinate_specialists
from agents.workflows import SupervisoryAgentWorkflow


def _base_state(**overrides) -> dict:
    st = {
        "request_id": "req_default",
        "scenario_id": "P87_CONFLICT",
        "trajectory_id": "traj_p87",
        "timestamp_s": 2.5,
        "channel_snapshot": {
            "los_available": True,
            "multipath_detected": True,
            "path_count": 6,
            "diffraction_path_count": 1,
            "snr_proxy_db": 15.0,
            "rms_delay_spread_ns": 65.0,
            "doppler_hz": -40.0,
            "backup_los_available": True,
            "backup_best_beam_snr_db": 20.0,
            "backup_best_beam_idx": 3,
        },
        "recent_history": [{"los_available": True}, {"los_available": True}],
        "prediction_snapshot": {
            "degradation_prob": 0.12,
            "outage_prob": 0.04,
            "los_to_nlos_prob": 0.10,
            "predicted_link_quality": 0.85,
            "predicted_snr_db": 14.5,
            "horizon_ms": 250,
            "model_name": "phase8_6_ensemble",
        },
        "controller_state": {
            "serving_gnb_id": "gNB_primary",
            "serving_beam_idx": 2,
            "measured_snr_db": 15.0,
            "last_action": "MAINTAIN",
        },
        "recent_decisions": [{"action": "MAINTAIN"}],
        "beam_candidates": [{"beam_id": 2, "snr_db": 15.0}, {"beam_id": 5, "snr_db": 16.0}],
        "sensing_tracks": [
            {"track_id": "FUS_001", "status": "CONFIRMED", "track_confidence": 0.90, "position_uncertainty_m": 0.9}
        ],
        "three_state_advisory": {"advisory_state": "NORMAL", "handover_recommended": False, "backup_los_prob": 0.95},
        "sensing_meta": {"radar_available": True, "sensing_stale": False},
    }
    st.update(overrides)
    return st


def test_hierarchy_all_three_levels_execute_deterministically():
    wf = SupervisoryAgentWorkflow()
    out = wf.run(_base_state(request_id="req_hier_1"))
    assert len(out["specialist_reports"]) == 5
    assert out["coordination_report"]["status"] == "OK"
    assert out["supervisory_decision"]["llm_in_critical_loop"] is False
    assert len(out["supervisory_decision"]["audit_trace"]) == 7  # 5 L1 + 1 L2 + 1 L3
    # Idempotency check
    out2 = wf.run(_base_state(request_id="req_hier_1"))
    assert out2["supervisory_decision"] == out["supervisory_decision"]


def test_conflict_prediction_wants_switch_but_backup_blocked():
    wf = SupervisoryAgentWorkflow()
    st = _base_state(
        request_id="req_bk_blocked",
        channel_snapshot={
            "los_available": False,
            "multipath_detected": True,
            "path_count": 4,
            "diffraction_path_count": 2,
            "snr_proxy_db": 8.5,
            "backup_los_available": False,
            "backup_best_beam_snr_db": 3.0,
        },
        prediction_snapshot={"degradation_prob": 0.88, "outage_prob": 0.72, "los_to_nlos_prob": 0.85, "predicted_link_quality": 0.2},
    )
    out = wf.run(st)
    coord = out["coordination_report"]
    assert coord["status"] == "CONFLICT_RESOLVED"
    assert any(c["type"] == "UNSAFE_HANDOVER_VETOED" for c in coord["conflicts_detected"])
    assert out["supervisory_decision"]["approved_action"] != "SWITCH_LINK"


def test_conflict_low_sensing_confidence_and_beam_disagreement():
    # 1. Low sensing confidence defers sensing-only handover
    wf = SupervisoryAgentWorkflow()
    st_low = _base_state(
        request_id="req_low_sens",
        sensing_tracks=[{"track_id": "FUS_001", "status": "TENTATIVE", "track_confidence": 0.40, "position_uncertainty_m": 4.5}],
        three_state_advisory={"advisory_state": "CRITICAL", "handover_recommended": True, "backup_los_prob": 0.90},
    )
    out_low = wf.run(st_low)
    assert out_low["sensing_report"]["status"] in ("OK", "DEGRADED")
    assert out_low["supervisory_decision"]["approved_action"] != "SWITCH_LINK"

    # 2. Direct Level 2 beam disagreement resolution
    res_beam = coordinate_specialists({
        "channel_report": {"status": "OK", "recommended_action": "CHANGE_BEAM", "target_beam_idx": 4, "confidence": 0.72},
        "sensing_report": {"status": "OK", "recommended_action": "MAINTAIN", "confidence": 0.85},
        "prediction_report": {"status": "OK", "recommended_action": "CHANGE_BEAM", "target_beam_idx": 7, "confidence": 0.91},
        "strategy_report": {"status": "OK", "recommended_action": "MAINTAIN", "confidence": 0.70},
        "recovery_report": {"status": "OK", "recommended_action": "MAINTAIN", "confidence": 0.85},
        "channel_snapshot": {"snr_proxy_db": 15.0, "backup_los_available": True, "backup_best_beam_snr_db": 18.0},
        "controller_state": {"serving_gnb_id": "gNB_primary", "serving_beam_idx": 2, "measured_snr_db": 15.0},
    })
    coord = res_beam["coordination_report"]
    assert coord["selected_action"] == "CHANGE_BEAM"
    assert coord["target_beam_idx"] == 7
    assert any(c["type"] == "BEAM_DISAGREEMENT_RESOLVED" for c in coord["conflicts_detected"])


def test_agent_timeout_retry_cancellation_and_verification_failure_escalation():
    wf = SupervisoryAgentWorkflow(timeout_ms=250.0, max_retries=1)

    # 1. Transient failure recovers via automatic retry
    out_retry = wf.run(_base_state(request_id="req_retry", injected_faults={"PredictionAgent": "TRANSIENT_ONCE"}))
    assert out_retry["coordination_report"]["failed_agents"] == []

    # 2. Timeout isolates PredictionAgent and invokes deterministic fallback
    out_to = wf.run(_base_state(request_id="req_timeout", injected_faults={"PredictionAgent": "TIMEOUT"}))
    assert "PredictionAgent" in out_to["coordination_report"]["failed_agents"]
    sup = out_to["supervisory_decision"]
    assert sup["deterministic_fallback_used"] is True
    assert sup["escalation_required"] is True

    # 3. Verification failure triggers supervisory escalation
    out_ver = wf.run(_base_state(request_id="req_ver_fail", outcome_verification={"outcome_label": "RECOVERY_FAILED"}))
    assert out_ver["supervisory_decision"]["escalation_required"] is True

    # 4. Cancellation short-circuits specialists cleanly
    out_can = wf.run(_base_state(request_id="req_cancel", cancelled=True))
    assert all(s["status"] == "CANCELLED" for s in out_can["specialist_reports"])
