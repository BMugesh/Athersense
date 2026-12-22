"""Phase 16 backend consolidation, lifecycle, WebSocket, and experiment-store tests."""

from __future__ import annotations

from fastapi.testclient import TestClient

from backend.main import app


client = TestClient(app)


def test_indoor_lifecycle_transitions_and_guards() -> None:
    # Start clean
    r = client.post("/api/indoor/reset", json={"layout_id": "SMART_OFFICE", "scenario_type": "SINGLE_PERSON_CROSSING", "horizon_s": 0.5, "seed": 2026})
    assert r.status_code == 200
    st = r.json()
    assert st["lifecycle_state"] == "INITIALIZED"
    assert st["ground_truth_accessed_in_control"] is False
    assert st["coverage_grid"]["provenance"] == "GROUND_TRUTH_SIMULATION_OVERLAY"
    assert st["sequence_id"] == 1

    # Pause/resume invalid before RUNNING
    assert client.post("/api/indoor/pause").status_code == 409
    assert client.post("/api/indoor/resume").status_code == 409

    # Valid transitions: INITIALIZED -> RUNNING -> PAUSED -> RUNNING -> STOPPED
    r_start = client.post("/api/indoor/start")
    assert r_start.status_code == 200
    assert r_start.json()["lifecycle_state"] == "RUNNING"

    assert client.post("/api/indoor/resume").status_code == 409

    r_pause = client.post("/api/indoor/pause")
    assert r_pause.status_code == 200
    assert r_pause.json()["lifecycle_state"] == "PAUSED"

    r_resume = client.post("/api/indoor/resume")
    assert r_resume.status_code == 200
    assert r_resume.json()["lifecycle_state"] == "RUNNING"

    r_metrics = client.get("/api/indoor/metrics")
    assert r_metrics.status_code == 200
    assert r_metrics.json()["ground_truth_accessed_in_control"] is False
    assert r_metrics.json()["lifecycle_state"] == "RUNNING"

    r_stop = client.post("/api/indoor/stop")
    assert r_stop.status_code == 200
    assert r_stop.json()["lifecycle_state"] == "STOPPED"
    assert client.post("/api/indoor/stop").status_code == 409

    # Restore clean state
    assert client.post("/api/indoor/reset", json={"layout_id": "SMART_OFFICE", "scenario_type": "SINGLE_PERSON_CROSSING", "horizon_s": 0.5, "seed": 2026}).status_code == 200


def test_indoor_phase13_scenarios_and_interference_over_api() -> None:
    r_door = client.post("/api/indoor/reset", json={"layout_id": "CONFERENCE_ROOM", "scenario_type": "DOOR_OBSTRUCTION", "total_steps": 24, "seed": 7})
    assert r_door.status_code == 200
    r_step = client.post("/api/indoor/step", json={"steps": 10})
    assert r_step.status_code == 200
    assert len(r_step.json()["dynamic_obstacles"]) == 1

    r_ap = client.post("/api/indoor/reset", json={"layout_id": "CORRIDOR_LAB", "scenario_type": "AP_DEGRADATION", "total_steps": 24, "seed": 7})
    assert r_ap.status_code == 200
    r_ap_step = client.post("/api/indoor/step", json={"steps": 12})
    assert r_ap_step.status_code == 200
    assert bool(r_ap_step.json()["ap_availability_override"])

    r_dense = client.post("/api/indoor/reset", json={"layout_id": "INDUSTRIAL_BAY", "scenario_type": "DENSE_OCCUPANCY", "seed": 7})
    assert r_dense.status_code == 200
    assert len(r_dense.json()["isolated_ground_truth_actors"]) == 5

    # Interference lowers serving SNR cleanly via config & reset
    r_clean = client.post("/api/indoor/reset", json={"layout_id": "LIVING_ROOM", "scenario_type": "EMPTY_ROOM", "seed": 1})
    snr_clean = r_clean.json()["links"][0]["current_snr_db"]
    r_intf = client.post("/api/indoor/reset", json={"layout_id": "LIVING_ROOM", "scenario_type": "EMPTY_ROOM", "seed": 1, "interference_dbm": -75.0})
    snr_intf = r_intf.json()["links"][0]["current_snr_db"]
    assert snr_intf < snr_clean - 5.0
    r_clr = client.post("/api/indoor/config", json={"clear_interference": True})
    assert r_clr.status_code == 200
    assert r_clr.json()["interference_dbm"] is None


def test_indoor_websocket_streams_initial_state() -> None:
    client.post("/api/indoor/reset", json={"layout_id": "SMART_OFFICE", "scenario_type": "SINGLE_PERSON_CROSSING", "seed": 2026})
    with client.websocket_connect("/api/indoor/ws") as ws:
        msg = ws.receive_json()
        assert msg["type"] == "indoor_state"
        assert msg["data"]["provenance"] == "SIMULATED_INDOOR_WIFI_CSI"
        assert msg["data"]["real_hardware"] is False
        assert msg["data"]["ground_truth_accessed_in_control"] is False


def test_experiment_store_crud_and_negative_validation() -> None:
    # Negative cases
    assert client.post("/api/research/experiments", json={"domain": "INVALID_DOMAIN", "scenario_id": "X"}).status_code == 400
    assert client.get("/api/research/experiments/..%2Fetc%2Fpasswd").status_code in (400, 404)
    assert client.get("/api/research/experiments/exp_doesnotexist").status_code == 404
    assert client.get("/api/research/experiments?domain=BAD").status_code == 400

    # Valid CRUD lifecycle
    r_create = client.post(
        "/api/research/experiments",
        json={
            "domain": "INDOOR_WIFI_5GHZ_CSI",
            "scenario_id": "DOOR_OBSTRUCTION",
            "seed": 4242,
            "policy": "FULL_INDOOR_AETHERSENSE",
            "model_version": "indoor_ekf_fresnel_risk_v1",
            "dataset_version": "phase13_catalogue_v1",
            "config": {"horizon_s": 0.5, "interference_dbm": -78.0},
            "metrics": {"mean_snr_db": 42.1, "outage_device_steps": 0},
            "notes": "Phase 16 automated verification record",
        },
    )
    assert r_create.status_code == 200
    exp = r_create.json()
    exp_id = exp["experiment_id"]
    assert exp["real_hardware"] is False
    assert exp["provenance"] == "SIMULATION_ONLY_STORED_EXPERIMENT"

    r_list = client.get("/api/research/experiments?domain=INDOOR_WIFI_5GHZ_CSI&limit=20")
    assert r_list.status_code == 200
    assert any(item["experiment_id"] == exp_id for item in r_list.json()["experiments"])

    r_get = client.get(f"/api/research/experiments/{exp_id}")
    assert r_get.status_code == 200
    assert r_get.json()["seed"] == 4242

    r_del = client.delete(f"/api/research/experiments/{exp_id}")
    assert r_del.status_code == 200
    assert r_del.json()["deleted"] is True
    assert client.get(f"/api/research/experiments/{exp_id}").status_code == 404


def test_research_phase12_19_endpoint_contract() -> None:
    r = client.get("/api/research/phase12-19")
    assert r.status_code == 200
    data = r.json()
    assert data["real_hardware"] is False
    assert data["phase12_tests"] is not None
    assert data["phase13_catalogue"] is not None
    assert data["phase14_model_comparison"] is not None
    assert data["phase14_calibration"] is not None
