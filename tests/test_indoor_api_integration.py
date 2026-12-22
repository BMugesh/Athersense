"""Integration tests for the independent Indoor Wi-Fi CSI and Research Artifacts FastAPI routes."""

from __future__ import annotations

from fastapi.testclient import TestClient

from backend.main import app


client = TestClient(app)


def test_indoor_catalog_and_state_contracts() -> None:
    cat_res = client.get("/api/indoor/catalog")
    assert cat_res.status_code == 200
    cat = cat_res.json()
    assert cat["provenance"] == "SIMULATED_INDOOR_WIFI_CSI"
    assert cat["real_hardware"] is False
    layout_ids = {l["layout_id"] for l in cat["layouts"]}
    assert {"LIVING_ROOM", "SMART_OFFICE", "INDUSTRIAL_BAY", "CONFERENCE_ROOM", "CORRIDOR_LAB"}.issubset(layout_ids)
    heldout = {l["layout_id"] for l in cat["layouts"] if l["is_heldout_layout"]}
    assert heldout == {"CONFERENCE_ROOM", "CORRIDOR_LAB"}
    scen_ids = {s["scenario_id"] for s in cat["scenarios"]}
    # Preserves original 5 scenarios plus 3 Phase 13 scenarios (DOOR_OBSTRUCTION, AP_DEGRADATION, DENSE_OCCUPANCY).
    assert {
        "EMPTY_ROOM",
        "SINGLE_PERSON_CROSSING",
        "MULTI_PERSON",
        "STATIONARY_PERSON",
        "SUDDEN_BLOCKAGE",
        "DOOR_OBSTRUCTION",
        "AP_DEGRADATION",
        "DENSE_OCCUPANCY",
    } == scen_ids

    st_res = client.get("/api/indoor/state")
    assert st_res.status_code == 200
    st = st_res.json()
    assert st["provenance"] == "SIMULATED_INDOOR_WIFI_CSI"
    assert st["real_hardware"] is False
    assert "isolated_ground_truth_actors" in st
    assert len(st["csi_frames"]) >= 1
    assert len(st["links"]) >= 1
    assert "coverage_grid" in st


def test_indoor_lifecycle_reset_step_config_and_negative_cases() -> None:
    r_bad_layout = client.post("/api/indoor/reset", json={"layout_id": "INVALID_ROOM"})
    assert r_bad_layout.status_code == 400

    r_bad_scen = client.post("/api/indoor/reset", json={"scenario_type": "FLYING_DRAGON"})
    assert r_bad_scen.status_code == 400

    r_bad_h = client.post("/api/indoor/config", json={"horizon_s": 99.0})
    assert r_bad_h.status_code == 400

    r_reset = client.post(
        "/api/indoor/reset",
        json={"layout_id": "CONFERENCE_ROOM", "scenario_type": "MULTI_PERSON", "horizon_s": 1.0, "seed": 2026},
    )
    assert r_reset.status_code == 200
    st0 = r_reset.json()
    assert st0["is_heldout_layout"] is True
    assert st0["tick"] == 0
    assert len(st0["isolated_ground_truth_actors"]) == 3

    r_step = client.post("/api/indoor/step", json={"steps": 4})
    assert r_step.status_code == 200
    st1 = r_step.json()
    assert st1["tick"] == 4
    assert len(st1["history"]) == 5

    # Ensure config toggle works without resetting tick
    r_cfg = client.post("/api/indoor/config", json={"horizon_s": 0.25, "enable_safety_gate": True})
    assert r_cfg.status_code == 200
    assert r_cfg.json()["horizon_s"] == 0.25
    assert r_cfg.json()["tick"] == 4

    # Restore clean default session
    r_restore = client.post(
        "/api/indoor/reset",
        json={"layout_id": "SMART_OFFICE", "scenario_type": "SINGLE_PERSON_CROSSING", "horizon_s": 0.5, "seed": 2026},
    )
    assert r_restore.status_code == 200


def test_indoor_benchmark_and_uav_research_artifacts() -> None:
    b_res = client.get("/api/indoor/benchmark")
    assert b_res.status_code == 200
    b = b_res.json()
    assert b["provenance"] == "SIMULATED_INDOOR_WIFI_CSI"
    assert b["real_hardware"] is False
    assert b["control_summary_by_policy"]["STATIC"]["total_outage_device_steps"] == 0
    assert "forecasting" in b and "sensing_and_tracking" in b

    u_res = client.get("/api/research/uav-artifacts")
    assert u_res.status_code == 200
    u = u_res.json()
    assert u["real_hardware"] is False
    assert u["phase8_6"] is not None
    assert u["phase9_4_stats"] is not None
    assert len(u["phase9_4_stats"]["primary_n4_rows"]) >= 1
    assert any("domain_calibration.py" in c for c in u["caveats"])

    # Verify UAV health endpoint still works alongside indoor routes
    h_res = client.get("/api/health")
    assert h_res.status_code == 200
    assert h_res.json()["status"] == "ok"
