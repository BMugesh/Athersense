"""Integration tests for additive REST endpoints supporting the 2D Digital Twin frontend."""

from __future__ import annotations

from fastapi.testclient import TestClient

from backend.main import app


def test_twin_lifecycle_endpoints_and_guards() -> None:
    with TestClient(app) as client:
        r_reset = client.post(
            "/api/twin/reset",
            json={"mode": "INTERACTIVE_GEOMETRIC_TWIN", "execution_mode": "controlled_auto"},
        )
        assert r_reset.status_code == 200
        assert r_reset.json()["lifecycle_state"] == "INITIALIZED"

        r_start = client.post("/api/twin/start")
        assert r_start.status_code == 200
        assert r_start.json()["lifecycle_state"] == "RUNNING"

        r_step = client.post("/api/twin/step", json={"dt_s": 0.25})
        assert r_step.status_code == 200
        assert r_step.json()["sequence_id"] == 1

        r_pause = client.post("/api/twin/pause")
        assert r_pause.status_code == 200
        assert r_pause.json()["lifecycle_state"] == "PAUSED"

        r_resume = client.post("/api/twin/resume")
        assert r_resume.status_code == 200
        assert r_resume.json()["lifecycle_state"] == "RUNNING"

        r_stop = client.post("/api/twin/stop")
        assert r_stop.status_code == 200
        assert r_stop.json()["lifecycle_state"] == "STOPPED"

        # Invalid transition from STOPPED to RUNNING must fail with 409
        r_bad = client.post("/api/twin/start")
        assert r_bad.status_code == 409

        # Restore clean reset
        assert client.post("/api/twin/reset", json={"mode": "PAIRED_CACHE_LIVE"}).status_code == 200


def test_multi_network_scenarios_and_obstacles_e2e() -> None:
    with TestClient(app) as client:
        r_cat = client.get("/api/network/multi/scenarios")
        assert r_cat.status_code == 200
        cat = r_cat.json()
        sids = {s["scenario_id"] for s in cat["scenarios"]}
        assert {
            "DEFAULT_MUNICH_3UAV",
            "D1_OPEN_ENVIRONMENT",
            "D2_URBAN_OBSTRUCTION",
            "D3_DYNAMIC_OBSTRUCTION",
            "D4_DENSE_NETWORK",
            "D6_GNB_OUTAGE",
        }.issubset(sids)

        # Load D3_DYNAMIC_OBSTRUCTION
        r_d3 = client.post(
            "/api/network/multi/reset",
            json={"scenario_id": "D3_DYNAMIC_OBSTRUCTION", "fleet_size": 4, "seed": 2026},
        )
        assert r_d3.status_code == 200
        d3 = r_d3.json()
        assert d3["scenario_id"] == "D3_DYNAMIC_OBSTRUCTION"
        assert len(d3["ground_truth_entities"]) == 4

        # Add user obstacle and verify geometry_version & dynamic_obstacles update
        v_before = d3["environment_version"]
        r_obs = client.post(
            "/api/network/multi/obstacles",
            json={
                "obstacle_id": "USER_TEST_WALL",
                "center_m": [10.0, 48.0, 14.0],
                "half_extents_m": [5.0, 3.0, 16.0],
            },
        )
        assert r_obs.status_code == 200
        obs_snap = r_obs.json()
        assert obs_snap["environment_version"] != v_before
        assert any(o["obstacle_id"] == "USER_TEST_WALL" for o in obs_snap["dynamic_obstacles"])
        assert obs_snap["phase9_3_commit_status"] in ("COMMITTED", "NO_OP", "DEGRADED_COMMIT")

        # Step simulation
        r_step = client.post("/api/network/multi/step", json={"dt_s": 0.25})
        assert r_step.status_code == 200
        assert r_step.json()["sequence_id"] > obs_snap["sequence_id"]

        # Remove user obstacle
        r_del = client.delete("/api/network/multi/obstacles/USER_TEST_WALL")
        assert r_del.status_code == 200
        assert not any(o["obstacle_id"] == "USER_TEST_WALL" for o in r_del.json()["dynamic_obstacles"])

        # Missing obstacle returns 404
        assert client.delete("/api/network/multi/obstacles/NONEXISTENT").status_code == 404

        # Restore default multi-network
        assert client.post("/api/network/multi/reset", json={}).status_code == 200


def test_phase9_4_demonstrator_includes_timeline() -> None:
    with TestClient(app) as client:
        r = client.get("/api/phase9_4/demonstrator")
        assert r.status_code == 200
        body = r.json()
        assert body["api_version"] == "phase9_4_v1"
        assert body["ground_truth_isolated_operationally"] is True
        tl = body.get("demonstrator_timeline")
        assert isinstance(tl, dict)
        assert len(tl.get("timeline", [])) == 24


def test_negative_invalid_commands_transitions_and_sync_errors() -> None:
    with TestClient(app) as client:
        # 1. Invalid simulation mode
        r_bad_sim = client.post("/api/simulation/start", json={"mode": "nonexistent_mode"})
        assert r_bad_sim.status_code == 400

        # 2. Invalid multi-network command / entity / obstacle extents
        r_bad_cmd = client.post(
            "/api/network/multi/command",
            json={"command_type": "FLY_TO_MOON", "entity_id": "UAV_01"},
        )
        assert r_bad_cmd.status_code == 400

        r_bad_obs = client.post(
            "/api/network/multi/obstacles",
            json={"obstacle_id": "BAD_OBS", "center_m": [10.0, 50.0, 14.0], "half_extents_m": [0.0, 0.0, 0.0]},
        )
        assert r_bad_obs.status_code == 400

        # 3. Invalid scenario preset reset
        r_bad_scen = client.post("/api/network/multi/reset", json={"scenario_id": "UNKNOWN_SCENARIO"})
        assert r_bad_scen.status_code == 400

        # 4. Invalid twin session transitions & invalid timestep
        assert client.post("/api/twin/reset", json={"mode": "INTERACTIVE_GEOMETRIC_TWIN"}).status_code == 200
        assert client.post("/api/twin/resume").status_code == 409  # cannot resume from INITIALIZED
        assert client.post("/api/twin/step", json={"dt_s": 99.0}).status_code == 400  # invalid dt_s
        assert client.post("/api/twin/pause").status_code == 200
        assert client.post("/api/twin/step", json={"dt_s": 0.25}).status_code == 400  # cannot step while PAUSED
        assert client.post("/api/twin/stop").status_code == 200
        assert client.post("/api/twin/start").status_code == 409  # cannot start from STOPPED

        # Clean restore
        assert client.post("/api/twin/reset", json={"mode": "PAIRED_CACHE_LIVE"}).status_code == 200
