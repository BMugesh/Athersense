"""Phase 8.4 backend API, LangGraph integration & benchmark artifact verification tests."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from agents.workflows import SupervisoryAgentWorkflow
from backend.main import app


def test_backend_phase8_4_orchestration_endpoints_and_agents() -> None:
    with TestClient(app) as client:
        r_state = client.get("/api/orchestration/state")
        assert r_state.status_code == 200
        body = r_state.json()
        assert "available" in body
        assert "execution_mode" in body
        assert "unified_state" in body

        r_decs = client.get("/api/orchestration/decisions?limit=10")
        assert r_decs.status_code == 200
        assert "decisions" in r_decs.json()

        r_mode = client.post("/api/orchestration/mode", json={"execution_mode": "advisory_only"})
        assert r_mode.status_code == 200
        assert r_mode.json()["execution_mode"] == "advisory_only"

        r_bad = client.post("/api/orchestration/mode", json={"execution_mode": "invalid_mode"})
        assert r_bad.status_code == 422

        # Restore default mode
        client.post("/api/orchestration/mode", json={"execution_mode": "controlled_auto"})

        snap = client.get("/api/snapshot")
        assert snap.status_code == 200
        assert "orchestration" in snap.json()

    # LangGraph 5-agent workflow accepts Phase 8.4 optional advisory/decision context cleanly
    wf = SupervisoryAgentWorkflow()
    out = wf.run(
        {
            "scenario_id": "SCN_TEST",
            "trajectory_id": "test_traj",
            "timestamp_s": 2.5,
            "drone_state": {"position": [10.0, 70.0, 10.0], "speed_mps": 4.0},
            "channel_snapshot": {"los_available": True, "snr_proxy_db": 18.0, "path_count": 2},
            "recent_history": [],
            "prediction_snapshot": {"degradation_prob": 0.65, "outage_prob": 0.1, "horizon_ms": 250},
            "controller_state": {"serving_gnb_id": "gNB_primary", "serving_beam_idx": 3, "measured_snr_db": 17.5, "last_action": "MAINTAIN"},
            "recent_decisions": [],
            "beam_candidates": [{"beam_id": 3, "snr_db": 17.5}],
            "three_state_advisory": {"advisory_state": "CAUTION", "predicted_blockage_prob": 0.6, "estimated_time_to_blockage_s": 0.75, "handover_recommended": False},
            "latest_decision_record": {"selected_action": "MAINTAIN", "execution_status": "EXECUTED"},
        }
    )
    assert "CAUTION" in out["strategy_report"]["summary"]
    assert "ClosedLoop: MAINTAIN" in out["supervisory_summary"]["unified_narrative"]


def test_phase8_4_benchmark_artifacts_valid() -> None:
    rep_path = Path("simulation/outputs/phase8_4/phase8_4_benchmark_report.json")
    csv_path = Path("simulation/outputs/phase8_4/phase8_4_policy_comparison.csv")
    tr_path = Path("simulation/outputs/phase8_4/phase8_4_orchestration_traces.json")
    assert rep_path.exists()
    assert csv_path.exists()
    assert tr_path.exists()

    rep = json.loads(rep_path.read_text(encoding="utf-8"))
    assert rep["phase"] == "8.4"
    for scn_id, scn_res in rep["scenarios"].items():
        pols = scn_res["policies"]
        assert set(pols.keys()) == {
            "comm_only_predictive",
            "comm_plus_sensing_advisory",
            "comm_plus_sensing_assisted",
            "closed_loop_orchestration",
        }
        assert pols["closed_loop_orchestration"]["orchestration"]["mean_decision_latency_ms"] < 15.0
