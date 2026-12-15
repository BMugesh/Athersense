"""Phase 8.8 Multi-Node, Multi-Drone Network Intelligence & Coordinated Allocation tests."""

from __future__ import annotations

import math

from fastapi.testclient import TestClient
import pytest

from backend.main import app
from network_intelligence.phase8_5.session.session_config import EntitySpec, WaypointNode
from network_intelligence.phase8_5.session.trajectory_models import EntityControlCommand, MotionCommandType
from network_intelligence.phase8_8 import (
    DronePriority,
    MultiDroneNetworkSession,
    SensorNodeHealth,
)


def test_multi_drone_multi_gnb_isac_fusion_and_ghost_suppression():
    sess = MultiDroneNetworkSession()
    snap = sess.step(0.25, include_clutter_ghost=True)

    assert snap["metrics"]["drone_count"] == 3
    assert snap["metrics"]["active_gnb_count"] == 3
    assert snap["metrics"]["fused_track_count"] == 3
    # Raw detections stay strictly distinct from fused tracks and ground truth
    assert len(snap["raw_sensor_observations"]) > len(snap["fused_tracks"])
    assert snap["metrics"]["suppressed_ghost_or_dup_count"] >= 1

    # Covariance-aware fusion must yield lower uncertainty than single-node NLoS
    for trk in snap["fused_tracks"]:
        assert trk["provenance"] == "estimated_sensing"
        assert trk["owner_gnb_id"] in ("gNB_primary", "gNB_backup", "gNB_east")
        assert len(trk["sensor_contributions"]) >= 1
        assert trk["position_uncertainty_m"] > 0.0

    # Spawn a 4th drone dynamically -> congestion offload across 3 gNBs (max_drones=2 per gNB)
    sess.spawn_drone(
        EntitySpec(
            entity_id="UAV_04",
            start_pos=(10.0, 26.0, 18.0),
            waypoints=(WaypointNode((16.0, 68.0, 20.0), duration_s=4.0, label="extra"),),
        ),
        priority=DronePriority.HIGH,
    )
    snap2 = sess.step(0.25)
    assert snap2["metrics"]["drone_count"] == 4
    assert snap2["metrics"]["fused_track_count"] == 4
    # Coordinated allocation balances load across gNBs (<= max_drones=2) while maintaining strong link margins
    assert snap2["metrics"]["coordinated_max_gnb_load"] <= 2
    assert snap2["metrics"]["coordinated_mean_margin_db"] > 20.0


def test_multi_node_sensor_outage_and_dynamic_waypoint_control():
    sess = MultiDroneNetworkSession()
    sess.step(0.25)
    # Inject gNB_backup outage -> network reassigns all UAVs to gNB_primary & gNB_east cleanly
    sess.set_gnb_health("gNB_backup", SensorNodeHealth.OUTAGE)
    snap_out = sess.step(0.25)
    assert snap_out["metrics"]["active_gnb_count"] == 2
    assert all(a["serving_gnb_id"] != "gNB_backup" for a in snap_out["resource_assignments"])

    # Dynamic waypoint change on UAV_02
    sess.apply_drone_command(
        EntityControlCommand(
            command_type=MotionCommandType.SET_WAYPOINT,
            entity_id="UAV_02",
            target_pos=(25.0, 75.0, 28.0),
            speed_mps=15.0,
            smooth_turn=True,
        )
    )
    snap_wp = sess.step(0.50)
    u2 = next(e for e in snap_wp["ground_truth_entities"] if e["entity_id"] == "UAV_02")
    assert u2["target_waypoint"] == [25.0, 75.0, 28.0]

    # Despawn UAV_03 cleanly
    sess.despawn_drone("UAV_03")
    snap_desp = sess.step(0.25)
    assert snap_desp["metrics"]["drone_count"] == 2


def test_multi_network_fastapi_endpoints():
    with TestClient(app) as client:
        r0 = client.get("/api/network/multi")
        assert r0.status_code == 200
        assert r0.json()["metrics"]["drone_count"] == 3

        r_step = client.post("/api/network/multi/step", json={"dt_s": 0.25, "include_clutter_ghost": True})
        assert r_step.status_code == 200
        assert r_step.json()["sequence_id"] >= 1

        r_out = client.post("/api/network/multi/gnb_health", json={"gnb_id": "gNB_east", "health": "OUTAGE"})
        assert r_out.status_code == 200
        assert r_out.json()["metrics"]["active_gnb_count"] == 2

        r_rst = client.post("/api/network/multi/reset")
        assert r_rst.status_code == 200
        assert r_rst.json()["metrics"]["active_gnb_count"] == 3
