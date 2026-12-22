"""Phase 18 end-to-end traceability, concurrency & negative-testing suite."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from fastapi.testclient import TestClient

from backend.main import app


client = TestClient(app)


def test_e2e_uav_traceability_and_ground_truth_isolation() -> None:
    r_reset = client.post("/api/network/multi/reset", json={"scenario_id": "D3_DYNAMIC_OBSTRUCTION", "fleet_size": 4, "seed": 2026})
    assert r_reset.status_code == 200
    r_step = client.post("/api/network/multi/step", json={"dt_s": 0.25})
    assert r_step.status_code == 200
    st = r_step.json()
    assert st["scenario_id"] == "D3_DYNAMIC_OBSTRUCTION"
    assert st["ground_truth_isolated"] is True
    assert len(st["ground_truth_entities"]) == 4
    assert len(st["fused_tracks"]) >= 1
    assert "phase9_3_optimization" in st
    assert "resource_assignments" in st

    with client.websocket_connect("/ws/telemetry?mode=full") as ws:
        frame = ws.receive_json()
        assert "multi_network" in frame
        assert frame["multi_network"]["scenario_id"] == "D3_DYNAMIC_OBSTRUCTION"
        assert frame["multi_network"]["sequence_id"] == st["sequence_id"]


def test_e2e_indoor_traceability_chain() -> None:
    r_reset = client.post(
        "/api/indoor/reset",
        json={
            "layout_id": "CONFERENCE_ROOM",
            "scenario_type": "DOOR_OBSTRUCTION",
            "horizon_s": 1.0,
            "seed": 2026,
            "total_steps": 24,
            "interference_dbm": -78.0,
        },
    )
    assert r_reset.status_code == 200
    r_step = client.post("/api/indoor/step", json={"steps": 12})
    assert r_step.status_code == 200
    st = r_step.json()
    assert st["is_heldout_layout"] is True
    assert st["ground_truth_accessed_in_control"] is False
    assert st["interference_dbm"] == -78.0
    assert len(st["dynamic_obstacles"]) == 1
    link = st["links"][0]
    assert link["risk_forecast"]["horizon_s"] == 1.0
    assert "decision_id" in link["decision"]
    assert link["counterfactual"]["decision_id"] == link["decision"]["decision_id"]
    assert link["decision"]["llm_in_critical_loop"] is False

    # Restore clean default
    client.post("/api/indoor/reset", json={"layout_id": "SMART_OFFICE", "scenario_type": "SINGLE_PERSON_CROSSING", "horizon_s": 0.5, "seed": 2026})


def test_negative_malformed_payloads_and_reset_during_execution() -> None:
    # Malformed / invalid API commands
    assert client.post("/api/indoor/reset", json={"layout_id": "NONEXISTENT"}).status_code == 400
    assert client.post("/api/indoor/step", json={"steps": "not-an-int"}).status_code == 400
    assert client.post("/api/indoor/config", json={"horizon_s": -5.0}).status_code == 400
    assert client.post("/api/network/multi/obstacles", json={"bad": "payload"}).status_code == 400
    assert client.delete("/api/network/multi/obstacles/DOES_NOT_EXIST").status_code == 404
    assert client.post("/api/simulation/start", json={"mode": "INVALID_MODE"}).status_code == 400

    # Concurrent read/step/reset stability check (thread safety)
    def _worker(i: int) -> int:
        if i % 3 == 0:
            return client.get("/api/indoor/state").status_code
        if i % 3 == 1:
            return client.post("/api/indoor/step", json={"steps": 1}).status_code
        return client.get("/api/indoor/metrics").status_code

    with ThreadPoolExecutor(max_workers=6) as ex:
        codes = list(ex.map(_worker, range(12)))
    assert all(c == 200 for c in codes)

    # Reset during active running state returns cleanly to INITIALIZED
    assert client.post("/api/indoor/start").status_code == 200
    r_mid_reset = client.post("/api/indoor/reset", json={"layout_id": "SMART_OFFICE", "scenario_type": "SINGLE_PERSON_CROSSING", "seed": 2026})
    assert r_mid_reset.status_code == 200
    assert r_mid_reset.json()["lifecycle_state"] == "INITIALIZED"
    assert r_mid_reset.json()["tick"] == 0
