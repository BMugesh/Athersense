"""Integration tests for Phase 6 LangGraph supervisory agents and FastAPI endpoints."""

from __future__ import annotations

from fastapi.testclient import TestClient

from agents.workflows import SupervisoryAgentWorkflow
from backend.main import app


def test_langgraph_supervisory_workflow_runs_offline() -> None:
    wf = SupervisoryAgentWorkflow()
    out = wf.run(
        {
            "scenario_id": "TEST_SCN",
            "trajectory_id": "traj_test",
            "timestamp_s": 4.5,
            "channel_snapshot": {
                "los_available": False,
                "multipath_detected": True,
                "path_count": 12,
                "diffraction_path_count": 9,
                "snr_proxy_db": 6.5,
                "rms_delay_spread_ns": 140.0,
                "doppler_hz": -115.0,
                "excess_first_arrival_ns": 0.02,
                "channel_variation": 7.5,
                "backup_best_beam_snr_db": 19.0,
                "backup_best_beam_idx": 4,
            },
            "recent_history": [{"los_available": True}, {"los_available": False}],
            "prediction_snapshot": {
                "degradation_prob": 0.82,
                "outage_prob": 0.41,
                "los_to_nlos_prob": 0.70,
                "predicted_link_quality": 0.25,
                "predicted_snr_db": 4.0,
                "horizon_ms": 250,
                "model_name": "hist_gradient_boosting",
            },
            "controller_state": {
                "serving_gnb_id": "gNB_primary",
                "serving_beam_idx": 2,
                "measured_snr_db": 6.5,
                "last_action": "CHANGE_BEAM",
            },
            "recent_decisions": [{"action": "CHANGE_BEAM"}],
            "beam_candidates": [{"beam_id": 2, "snr_db": 6.5}, {"beam_id": 4, "snr_db": 11.2}],
        }
    )
    assert out["channel_report"]["regime"] == "NLOS_SHADOW_BOUNDARY_DIFFRACTION"
    assert out["prediction_report"]["risk_tier"] == "CRITICAL"
    assert out["supervisory_summary"]["llm_in_critical_loop"] is False
    assert out["supervisory_summary"]["alert_level"] == "RED"


def test_fastapi_endpoints_and_websocket() -> None:
    client = TestClient(app)

    r_health = client.get("/api/health")
    assert r_health.status_code == 200
    assert r_health.json()["status"] == "ok"

    for endpoint in (
        "/api/simulation/status",
        "/api/drone/state",
        "/api/channel/current",
        "/api/channel/history",
        "/api/predictions/latest",
        "/api/controller/status",
        "/api/controller/decisions",
        "/api/network/events",
        "/api/agents/report",
        "/api/experiments/summary",
        "/api/map/geometry",
        "/api/trajectories",
    ):
        resp = client.get(endpoint)
        assert resp.status_code == 200, f"Endpoint {endpoint} failed: {resp.text}"

    start_resp = client.post(
        "/api/simulation/start",
        json={"mode": "predictive_control", "auto_advance": False},
    )
    assert start_resp.status_code == 200
    assert start_resp.json()["mode"] == "predictive_control"

    stop_resp = client.post("/api/simulation/stop")
    assert stop_resp.status_code == 200

    with client.websocket_connect("/ws/telemetry") as ws:
        frame = ws.receive_json()
        assert "simulation" in frame
        assert "drone" in frame
        assert "controller" in frame
        assert "agents" in frame
