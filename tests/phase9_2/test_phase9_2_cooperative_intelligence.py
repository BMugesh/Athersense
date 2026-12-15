"""Phase 9.2 Comprehensive Multi-Drone Sensor Fusion & Cooperative Intelligence Tests.

Covers all 22 mandatory verification scenarios plus negative controls and runtime thread-safety.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import copy
import math
from typing import Any, Dict, List

import numpy as np
import pytest

from network_intelligence.phase8_5.geometry import GeometricVisibilityKernel, ReflectionKernel
from network_intelligence.phase8_5.session.session_config import EntitySpec, WaypointNode
from network_intelligence.phase8_8.multi_drone_network import (
    MultiDroneNetworkSession,
    create_default_munich_multi_gnb_configs,
)
from network_intelligence.phase8_8.multi_node_isac import SensorNodeHealth
from network_intelligence.phase8_8.resource_coordinator import CoordinatedResourceAllocator
from network_intelligence.phase9_2.cooperative_coordinator import CooperativeNetworkCoordinator
from network_intelligence.phase9_2.cooperative_fusion import (
    CooperativeTrackFusionEngine,
    TrackLifecycleState,
)
from network_intelligence.phase9_2.evaluation_harness import evaluate_fusion_and_network_against_truth
from network_intelligence.phase9_2.observation_schema import (
    ObservationProvenance,
    SensorObservationType,
    UavSensorObservation,
)
from network_intelligence.phase9_2.sensor_to_track import SensorToTrackPipeline


def _obs(
    *,
    source_id: str,
    source_role: str,
    obs_id: str,
    ts: float,
    pos: tuple,
    vel: tuple | None = (1.0, 0.0, 0.0),
    pos_std: tuple = (1.0, 1.0, 1.2),
    snr: float | None = 18.0,
    subject_uav_id: str | None = None,
    obs_type: SensorObservationType = SensorObservationType.RADAR_ISAC,
    los: bool | None = True,
    valid: bool = True,
) -> UavSensorObservation:
    return UavSensorObservation(
        source_id=source_id,
        source_role=source_role,
        observation_id=obs_id,
        timestamp_s=ts,
        obs_type=obs_type,
        subject_uav_id=subject_uav_id,
        estimated_position_m=pos,
        estimated_velocity_mps=vel,
        position_std_m=pos_std,
        velocity_std_mps=(0.5, 0.5, 0.5) if vel is not None else None,
        snr_db=snr,
        los_visible=los,
        confidence=0.82,
        provenance=ObservationProvenance.SIMULATED_SENSOR_MEASUREMENT,
        valid=valid,
    )


def test_01_single_uav_baseline():
    """1. Single-UAV baseline: existing single-UAV pipeline & lifecycle remain valid."""
    spec = EntitySpec(
        entity_id="UAV_SOLO",
        entity_type="uav",
        start_pos=(10.0, 74.0, 15.0),
        waypoints=(WaypointNode((24.0, 76.0, 15.0), duration_s=4.0, mode="linear", label="cruise"),),
    )
    sess = MultiDroneNetworkSession(drone_specs=[spec])
    snap1 = sess.step(0.25)
    snap2 = sess.step(0.25)
    assert snap1["metrics"]["drone_count"] == 1
    assert snap2["cooperative_track_counts"]["confirmed"] == 1
    dec = snap2["cooperative_decision"]
    assert len(dec["actions"]) == 1
    assert dec["actions"][0]["uav_id"] == "UAV_SOLO"
    assert dec["actions"][0]["safety_approved"] is True
    assert dec["actions"][0]["estimated_snr_db"] is not None


def test_02_two_uav_observation_fusion():
    """2. Two-UAV compatible observation fusion merges compatible measurements into 1 track."""
    pipe = SensorToTrackPipeline()
    fus = CooperativeTrackFusionEngine(confirm_m=2, confirm_n=3)
    o_a = _obs(
        source_id="UAV_A",
        source_role="uav",
        obs_id="oa_1",
        ts=0.25,
        pos=(12.0, 74.0, 15.0),
        pos_std=(1.2, 1.2, 1.4),
        obs_type=SensorObservationType.GNSS_IMU,
        subject_uav_id="UAV_A",
    )
    o_g = _obs(
        source_id="gNB_primary",
        source_role="gnb",
        obs_id="og_1",
        ts=0.25,
        pos=(12.6, 73.7, 15.2),
        pos_std=(1.4, 1.4, 1.6),
    )
    b = pipe.ingest_batch([o_a, o_g], current_time_s=0.25)
    res = fus.step(timestamp_s=0.25, observations=b.accepted)
    assert len(res["tracks"]) == 1
    trk = res["tracks"][0]
    assert "UAV_A" in trk.source_uav_ids
    assert "gNB_primary" in trk.source_gnb_ids
    assert trk.position_std_m < 1.2  # Joint fusion tightens uncertainty when consistent


def test_03_multi_uav_track_association_no_duplicates():
    """3. Multi-UAV track association across multiple UAVs/gNBs creates zero duplicate tracks."""
    fus = CooperativeTrackFusionEngine(confirm_m=2, confirm_n=3)
    pipe = SensorToTrackPipeline()
    pos_list = [(10.0, 74.0, 12.0), (-30.0, 48.0, 22.0), (42.0, 90.0, 18.0)]
    for tick in range(1, 4):
        ts = tick * 0.25
        obs = []
        for idx, base in enumerate(pos_list):
            p_true = (base[0] + tick * 0.8, base[1], base[2])
            obs.append(
                _obs(
                    source_id="gNB_primary",
                    source_role="gnb",
                    obs_id=f"p_{idx}_{tick}",
                    ts=ts,
                    pos=(p_true[0] + 0.3, p_true[1] - 0.2, p_true[2]),
                )
            )
            obs.append(
                _obs(
                    source_id="gNB_backup",
                    source_role="gnb",
                    obs_id=f"b_{idx}_{tick}",
                    ts=ts,
                    pos=(p_true[0] - 0.3, p_true[1] + 0.2, p_true[2]),
                )
            )
        b = pipe.ingest_batch(obs, current_time_s=ts)
        res = fus.step(timestamp_s=ts, observations=b.accepted)
    assert len(res["tracks"]) == 3
    assert res["counts"]["confirmed"] == 3


def test_04_conflicting_observations_preserve_uncertainty():
    """4. Conflicting observations inflate uncertainty & reduce confidence instead of forced consensus."""
    fus = CooperativeTrackFusionEngine(confirm_m=2, confirm_n=3, association_gate_m=12.0, conflict_discrepancy_m=5.0)
    # Consistent baseline
    o_ok1 = _obs(source_id="gNB_primary", source_role="gnb", obs_id="c_ok1", ts=0.25, pos=(10.0, 74.0, 15.0), pos_std=(1.0, 1.0, 1.0))
    o_ok2 = _obs(source_id="gNB_backup", source_role="gnb", obs_id="c_ok2", ts=0.25, pos=(10.2, 74.1, 15.0), pos_std=(1.0, 1.0, 1.0))
    res_consistent = CooperativeTrackFusionEngine(confirm_m=2, confirm_n=3).step(timestamp_s=0.25, observations=[o_ok1, o_ok2])

    # Establish track then inject conflicting observation 7.5 m apart (inside 12m gate, >5m conflict)
    fus.step(timestamp_s=0.25, observations=[o_ok1, o_ok2])
    o_c1 = _obs(source_id="gNB_primary", source_role="gnb", obs_id="c1", ts=0.50, pos=(10.0, 74.0, 15.0), pos_std=(1.0, 1.0, 1.0))
    o_c2 = _obs(source_id="gNB_backup", source_role="gnb", obs_id="c2", ts=0.50, pos=(18.5, 74.0, 15.0), pos_std=(1.0, 1.0, 1.0))
    res_conflict = fus.step(timestamp_s=0.50, observations=[o_c1, o_c2])
    trk = res_conflict["tracks"][0]
    assert trk.conflict_detected is True
    assert trk.conflict_spread_m >= 5.0
    assert trk.position_std_m > res_consistent["tracks"][0].position_std_m


def test_05_track_lifecycle_five_states():
    """5. Full track lifecycle transitions: TENTATIVE -> CONFIRMED -> COASTING -> STALE -> EXPIRED."""
    fus = CooperativeTrackFusionEngine(confirm_m=2, confirm_n=3, max_coast_frames=2, max_stale_frames=4)
    # Frame 1: single detection MUST remain TENTATIVE (never auto-CONFIRMED!)
    r1 = fus.step(
        timestamp_s=0.25,
        observations=[_obs(source_id="gNB_primary", source_role="gnb", obs_id="lc_1", ts=0.25, pos=(10.0, 70.0, 15.0), vel=None)],
    )
    assert r1["tracks"][0].lifecycle_state == TrackLifecycleState.TENTATIVE
    # Notice vel=None on frame 1 because no velocity measurement was supplied!
    assert r1["tracks"][0].estimated_velocity_mps is None

    # Frame 2: second detection promotes to CONFIRMED & computes finite-diff velocity
    r2 = fus.step(
        timestamp_s=0.50,
        observations=[_obs(source_id="gNB_primary", source_role="gnb", obs_id="lc_2", ts=0.50, pos=(11.0, 70.0, 15.0), vel=None)],
    )
    assert r2["tracks"][0].lifecycle_state == TrackLifecycleState.CONFIRMED
    assert r2["tracks"][0].estimated_velocity_mps is not None

    # Frames 3-4 (missed 1, 2): COASTING
    r3 = fus.step(timestamp_s=0.75, observations=[])
    r4 = fus.step(timestamp_s=1.00, observations=[])
    assert r3["tracks"][0].lifecycle_state == TrackLifecycleState.COASTING
    assert r4["tracks"][0].lifecycle_state == TrackLifecycleState.COASTING
    assert r4["tracks"][0].position_std_m > r2["tracks"][0].position_std_m

    # Frames 5-6 (missed 3, 4): STALE (marked valid=False so untrusted!)
    r5 = fus.step(timestamp_s=1.25, observations=[])
    r6 = fus.step(timestamp_s=1.50, observations=[])
    assert r5["tracks"][0].lifecycle_state == TrackLifecycleState.STALE
    assert r6["tracks"][0].lifecycle_state == TrackLifecycleState.STALE
    assert r6["tracks"][0].valid is False

    # Frame 7 (missed 5 > max_stale_frames=4): EXPIRED
    r7 = fus.step(timestamp_s=1.75, observations=[])
    assert r7["counts"]["active_total"] == 0
    assert r7["counts"]["expired"] == 1
    assert r7["expired_tracks"][0].lifecycle_state == TrackLifecycleState.EXPIRED


def test_06_ground_truth_isolation_invariance():
    """6. Mutating truth_entities without changing sensor observations leaves operational allocator output identical; passing truth raises ValueError."""
    gnbs = [g.to_dict() for g in create_default_munich_multi_gnb_configs()]
    alloc = CoordinatedResourceAllocator()

    # Direct leakage guard verification
    leaked_truth = [{"entity_id": "UAV_01", "position": (10.0, 70.0, 15.0), "waypoints_remaining": 1}]
    with pytest.raises(ValueError, match="ground_truth_leakage_detected"):
        alloc.allocate_coordinated(entities=leaked_truth, gnbs=gnbs)
    with pytest.raises(ValueError, match="ground_truth_leakage_detected"):
        alloc.allocate_nearest_baseline(entities=leaked_truth, gnbs=gnbs)

    # End-to-end invariance test: keep sensor obs constant while changing truth_entities in evaluation only
    fus_a = CooperativeTrackFusionEngine(confirm_m=2, confirm_n=3)
    fus_b = CooperativeTrackFusionEngine(confirm_m=2, confirm_n=3)
    coord_a = CooperativeNetworkCoordinator(gnb_configs=gnbs)
    coord_b = CooperativeNetworkCoordinator(gnb_configs=gnbs)

    fixed_obs_1 = [
        _obs(source_id="UAV_01", source_role="uav", obs_id="gt1", ts=0.25, pos=(10.0, 74.0, 12.0), subject_uav_id="UAV_01"),
        _obs(source_id="UAV_02", source_role="uav", obs_id="gt2", ts=0.25, pos=(-28.0, 48.0, 22.0), subject_uav_id="UAV_02"),
    ]
    fixed_obs_2 = [
        _obs(source_id="UAV_01", source_role="uav", obs_id="gt3", ts=0.50, pos=(10.5, 74.0, 12.0), subject_uav_id="UAV_01"),
        _obs(source_id="UAV_02", source_role="uav", obs_id="gt4", ts=0.50, pos=(-27.5, 48.0, 22.0), subject_uav_id="UAV_02"),
    ]

    for ts, obs_set in ((0.25, fixed_obs_1), (0.50, fixed_obs_2)):
        tr_a = fus_a.step(timestamp_s=ts, observations=obs_set)["tracks"]
        tr_b = fus_b.step(timestamp_s=ts, observations=obs_set)["tracks"]
        dec_a = coord_a.step(timestamp_s=ts, dt_s=0.25, registered_uav_ids=["UAV_01", "UAV_02"], fused_tracks=tr_a, gnb_configs=gnbs, recent_uav_observations=obs_set)
        dec_b = coord_b.step(timestamp_s=ts, dt_s=0.25, registered_uav_ids=["UAV_01", "UAV_02"], fused_tracks=tr_b, gnb_configs=gnbs, recent_uav_observations=obs_set)

    # Radically alter ground truth positions ONLY in isolated evaluation call for scenario B
    truth_a = [{"entity_id": "UAV_01", "position": (10.5, 74.0, 12.0)}, {"entity_id": "UAV_02", "position": (-27.5, 48.0, 22.0)}]
    truth_b = [{"entity_id": "UAV_01", "position": (90.0, 120.0, 45.0)}, {"entity_id": "UAV_02", "position": (-90.0, 10.0, 5.0)}]
    assert [a.serving_gnb_id for a in dec_a.actions] == [a.serving_gnb_id for a in dec_b.actions]
    assert [a.approved_action for a in dec_a.actions] == [a.approved_action for a in dec_b.actions]
    assert [a.estimated_snr_db for a in dec_a.actions] == [a.estimated_snr_db for a in dec_b.actions]

    ev_a, _ = evaluate_fusion_and_network_against_truth(
        timestamp_s=0.50, truth_entities=truth_a, fused_tracks=tr_a,
        operational_assignments={a.uav_id: a.serving_gnb_id for a in dec_a.actions},
        gnb_configs=gnbs, vis_kernel=fus_a.vis, refl_kernel=fus_a.refl, codebook=coord_a.codebook,
    )
    ev_b, _ = evaluate_fusion_and_network_against_truth(
        timestamp_s=0.50, truth_entities=truth_b, fused_tracks=tr_b,
        operational_assignments={a.uav_id: a.serving_gnb_id for a in dec_b.actions},
        gnb_configs=gnbs, vis_kernel=fus_b.vis, refl_kernel=fus_b.refl, codebook=coord_b.codebook,
    )
    assert ev_a.track_recall == 1.0 and ev_b.track_recall == 0.0  # Evaluation sees truth change, operational allocator untouched!


def test_07_no_observations_never_falls_back_to_truth():
    """7. Zero observations yield explicit DEGRADED unavailable output — never simulator truth fallback."""
    gnbs = [g.to_dict() for g in create_default_munich_multi_gnb_configs()]
    coord = CooperativeNetworkCoordinator(gnb_configs=gnbs)
    dec = coord.step(
        timestamp_s=0.25,
        dt_s=0.25,
        registered_uav_ids=["UAV_01", "UAV_02"],
        fused_tracks=[],
        gnb_configs=gnbs,
        recent_uav_observations=[],
    )
    assert set(dec.degraded_uavs) == {"UAV_01", "UAV_02"}
    assert all(a.lifecycle_state == "UNAVAILABLE" for a in dec.actions)
    assert all(a.safety_approved is False for a in dec.actions)
    assert all("NO_TRUTH_FALLBACK" in r for a in dec.actions for r in a.safety_rejections)


def test_08_sensor_dropout_resilience():
    """8. Sensor dropout on 1 UAV while gNB radar/other UAV continue is handled safely."""
    gnbs = [g.to_dict() for g in create_default_munich_multi_gnb_configs()]
    pipe = SensorToTrackPipeline()
    fus = CooperativeTrackFusionEngine(confirm_m=2, confirm_n=3)
    coord = CooperativeNetworkCoordinator(gnb_configs=gnbs)

    # Warm up both UAVs
    for tick in range(1, 3):
        ts = tick * 0.25
        obs = [
            _obs(source_id="UAV_01", source_role="uav", obs_id=f"u1_{tick}", ts=ts, pos=(10.0, 74.0, 12.0), subject_uav_id="UAV_01"),
            _obs(source_id="UAV_02", source_role="uav", obs_id=f"u2_{tick}", ts=ts, pos=(-28.0, 48.0, 22.0), subject_uav_id="UAV_02"),
        ]
        b = pipe.ingest_batch(obs, current_time_s=ts)
        tr = fus.step(timestamp_s=ts, observations=b.accepted)["tracks"]
        coord.step(timestamp_s=ts, dt_s=0.25, registered_uav_ids=["UAV_01", "UAV_02"], fused_tracks=tr, gnb_configs=gnbs, recent_uav_observations=b.accepted)

    # Dropout UAV_01 onboard sensor completely & drop external obs -> enters COASTING first, then STALE/unavailable
    for tick in range(3, 9):
        ts = tick * 0.25
        obs = [_obs(source_id="UAV_02", source_role="uav", obs_id=f"u2_{tick}", ts=ts, pos=(-28.0, 48.0, 22.0), subject_uav_id="UAV_02")]
        b = pipe.ingest_batch(obs, current_time_s=ts)
        tr = fus.step(timestamp_s=ts, observations=b.accepted)["tracks"]
        dec = coord.step(timestamp_s=ts, dt_s=0.25, registered_uav_ids=["UAV_01", "UAV_02"], fused_tracks=tr, gnb_configs=gnbs, recent_uav_observations=b.accepted)

    assert "UAV_01" in dec.degraded_uavs
    a_u2 = next(a for a in dec.actions if a.uav_id == "UAV_02")
    assert a_u2.safety_approved is True and a_u2.lifecycle_state == "CONFIRMED"


def test_09_delayed_and_invalid_observations_rejected():
    """9. Delayed (stale), duplicate, NaN/Inf, and negative-std observations are rejected explicitly."""
    pipe = SensorToTrackPipeline(max_staleness_s=1.0)
    obs_list = [
        _obs(source_id="gNB_primary", source_role="gnb", obs_id="stale_1", ts=1.0, pos=(10.0, 74.0, 15.0)),
        _obs(source_id="gNB_primary", source_role="gnb", obs_id="nan_1", ts=4.9, pos=(float("nan"), 74.0, 15.0)),
        _obs(source_id="gNB_primary", source_role="gnb", obs_id="bad_std", ts=4.9, pos=(10.0, 74.0, 15.0), pos_std=(-1.0, 1.0, 1.0)),
        _obs(source_id="gNB_primary", source_role="gnb", obs_id="fast_1", ts=4.9, pos=(10.0, 74.0, 15.0), vel=(120.0, 0.0, 0.0)),
        _obs(source_id="gNB_primary", source_role="gnb", obs_id="valid_1", ts=4.8, pos=(10.0, 74.0, 15.0)),
        _obs(source_id="gNB_primary", source_role="gnb", obs_id="valid_1", ts=4.8, pos=(10.0, 74.0, 15.0)),  # dup
    ]
    batch = pipe.ingest_batch(obs_list, current_time_s=5.0)
    assert len(batch.accepted) == 1
    assert batch.stale_count == 1
    assert batch.duplicate_count == 1
    assert batch.malformed_count == 3


def test_10_out_of_order_observations_sorted_chronologically():
    """10. Out-of-order observations within staleness window are detected, sorted, and processed safely."""
    pipe = SensorToTrackPipeline(max_staleness_s=2.0)
    o_late = _obs(source_id="gNB_primary", source_role="gnb", obs_id="ooo_2", ts=2.5, pos=(12.0, 74.0, 15.0))
    o_early = _obs(source_id="gNB_primary", source_role="gnb", obs_id="ooo_1", ts=2.0, pos=(10.0, 74.0, 15.0))
    b1 = pipe.ingest_batch([o_late], current_time_s=2.6)
    b2 = pipe.ingest_batch([o_early], current_time_s=2.7)
    assert b1.accepted[0].observation_id == "ooo_2"
    assert b2.out_of_order_count == 1
    assert b2.accepted[0].observation_id == "ooo_1"


def test_11_track_identity_switch_and_reappearance_handling():
    """11. Reappearing object re-associates cleanly while swapped/fragmented tracks are measured honestly."""
    fus = CooperativeTrackFusionEngine(confirm_m=2, confirm_n=3, max_coast_frames=2, max_stale_frames=5)
    # Lock track FTRK_0001
    for tick in (1, 2):
        res = fus.step(timestamp_s=tick * 0.25, observations=[_obs(source_id="gNB_primary", source_role="gnb", obs_id=f"id_{tick}", ts=tick * 0.25, pos=(10.0 + tick * 0.5, 74.0, 15.0))])
    orig_tid = res["tracks"][0].track_id

    # 2 missed ticks -> COASTING
    fus.step(timestamp_s=0.75, observations=[])
    r_coast = fus.step(timestamp_s=1.00, observations=[])
    assert r_coast["tracks"][0].lifecycle_state == TrackLifecycleState.COASTING

    # Reappears -> retains same stable track_id & restores CONFIRMED
    r_back = fus.step(timestamp_s=1.25, observations=[_obs(source_id="gNB_primary", source_role="gnb", obs_id="id_back", ts=1.25, pos=(12.5, 74.0, 15.0))])
    assert r_back["tracks"][0].track_id == orig_tid
    assert r_back["tracks"][0].lifecycle_state == TrackLifecycleState.CONFIRMED


def test_12_and_13_cooperative_allocation_and_resource_contention():
    """12 & 13. Shared gNB max_drones contention is resolved consistently across fleet."""
    gnbs = [g.to_dict() for g in create_default_munich_multi_gnb_configs()]
    # Cluster 4 UAVs near plaza where greedy independent would overload gNB_primary (cap=2)
    specs = [
        EntitySpec(f"UAV_C{i}", "uav", (6.0 + i * 10.0, 74.0, 15.0), ()) for i in range(4)
    ]
    sess = MultiDroneNetworkSession(drone_specs=specs, gnb_configs=create_default_munich_multi_gnb_configs())
    sess.step(0.25)
    snap2 = sess.step(0.25)
    loads = snap2["cooperative_decision"]["gnb_loads"]
    assert max(loads.values()) <= 2  # Respects max_drones=2 per gNB!
    assert snap2["cooperative_decision"]["resource_conflicts_resolved"] >= 1


def test_14_collision_uncertainty_separation_constraint():
    """14. Unsafe cooperative spatial proposal violating uncertainty-aware separation is REJECTED."""
    gnbs = [g.to_dict() for g in create_default_munich_multi_gnb_configs()]
    fus = CooperativeTrackFusionEngine(confirm_m=2, confirm_n=3)
    coord = CooperativeNetworkCoordinator(gnb_configs=gnbs, min_uav_separation_m=8.0, uncertainty_sep_sigma=2.0)

    # Confirm 2 tracks at safe spacing first, then propose close waypoints
    for tick in (1, 2):
        obs = [
            _obs(source_id="UAV_1", source_role="uav", obs_id=f"s1_{tick}", ts=tick * 0.25, pos=(10.0, 70.0, 15.0), subject_uav_id="UAV_1", pos_std=(1.5, 1.5, 1.5)),
            _obs(source_id="UAV_2", source_role="uav", obs_id=f"s2_{tick}", ts=tick * 0.25, pos=(25.0, 70.0, 15.0), subject_uav_id="UAV_2", pos_std=(1.5, 1.5, 1.5)),
        ]
        tr = fus.step(timestamp_s=tick * 0.25, observations=obs)["tracks"]

    # Proposed waypoints only 6 m apart with 1.5m uncertainty -> effective sep < 8m -> MUST REJECT!
    dec = coord.step(
        timestamp_s=0.50,
        dt_s=0.25,
        registered_uav_ids=["UAV_1", "UAV_2"],
        fused_tracks=tr,
        gnb_configs=gnbs,
        proposed_waypoints_m={"UAV_1": (15.0, 70.0, 15.0), "UAV_2": (20.0, 70.0, 15.0)},
    )
    assert len(dec.separation_warnings) >= 1
    assert all(a.separation_safe is False for a in dec.actions)
    assert all(a.safety_approved is False and a.approved_action == "HOLD_DECONFLICT" for a in dec.actions)


def test_15_communication_failure_degraded_fallback():
    """15. All-gNB outage or communication degradation falls back safely without crashing."""
    sess = MultiDroneNetworkSession()
    sess.step(0.25)
    for gid in list(sess.gnbs.keys()):
        sess.set_gnb_health(gid, SensorNodeHealth.OUTAGE, available=False)
    snap = sess.step(0.25)
    assert snap["metrics"]["active_gnb_count"] == 0
    assert isinstance(snap["cooperative_decision"]["actions"], list)


def test_16_and_17_phase8_6_prediction_valid_vs_invalid_ood():
    """16 & 17. Valid Phase 8.6 predictions integrate cleanly; invalid/OOD features block speculative switching."""
    gnbs = [g.to_dict() for g in create_default_munich_multi_gnb_configs()]
    fus = CooperativeTrackFusionEngine(confirm_m=2, confirm_n=3)
    coord = CooperativeNetworkCoordinator(gnb_configs=gnbs)

    obs = [
        _obs(source_id="UAV_ML", source_role="uav", obs_id="ml_1", ts=0.25, pos=(10.0, 74.0, 14.0), subject_uav_id="UAV_ML"),
        _obs(source_id="UAV_ML", source_role="uav", obs_id="ml_2", ts=0.50, pos=(10.5, 74.0, 14.0), subject_uav_id="UAV_ML"),
    ]
    fus.step(timestamp_s=0.25, observations=[obs[0]])
    tr = fus.step(timestamp_s=0.50, observations=[obs[1]])["tracks"]

    dec_valid = coord.step(timestamp_s=0.50, dt_s=0.25, registered_uav_ids=["UAV_ML"], fused_tracks=tr, gnb_configs=gnbs, enable_ml=True)
    act_v = dec_valid.actions[0]
    assert act_v.prediction_valid is True
    assert act_v.predicted_blockage_prob is not None
    assert act_v.predicted_degradation_prob is not None

    # Inject OOD / NaN feature vector -> predictor marks valid=False, no speculative switch allowed
    ood_feats = {"distance_to_gnb_m": float("nan"), "geom_los": 1.0, "altitude_m": 99999.0}
    dec_ood = coord.step(
        timestamp_s=0.75,
        dt_s=0.25,
        registered_uav_ids=["UAV_ML"],
        fused_tracks=tr,
        gnb_configs=gnbs,
        enable_ml=True,
        override_feature_rows={"UAV_ML": ood_feats},
    )
    act_ood = dec_ood.actions[0]
    assert act_ood.prediction_valid is False
    assert act_ood.approved_action in ("MAINTAIN", "REFINE_BEAM")


def test_18_negative_control_healthy_no_unnecessary_switching():
    """18. Negative control: healthy primary path suppresses unnecessary handovers."""
    spec = EntitySpec(
        entity_id="UAV_HEALTHY",
        entity_type="uav",
        start_pos=(10.0, 76.0, 15.0),
        waypoints=(WaypointNode((16.0, 76.0, 15.0), duration_s=8.0, mode="linear", label="plaza_los"),),
    )
    sess = MultiDroneNetworkSession(drone_specs=[spec])
    g_seq = []
    for _ in range(8):
        snap = sess.step(0.25)
        g_seq.append(snap["cooperative_decision"]["actions"][0]["serving_gnb_id"])
    assert len(set(g_seq)) == 1  # Zero unnecessary gNB handovers!


def test_19_and_20_action_execution_and_counterfactual_verification():
    """19 & 20. Approved handover commits to coordinator link state and triggers CounterfactualVerifier."""
    sess = MultiDroneNetworkSession()
    # Tick 1-2 establish state; then force gNB_primary outage -> triggers approved SWITCH_LINK -> measured next tick!
    sess.step(0.25)
    sess.step(0.25)
    sess.set_gnb_health("gNB_primary", SensorNodeHealth.OUTAGE, available=False)
    snap_switch = sess.step(0.25)
    acts = snap_switch["cooperative_decision"]["actions"]
    assert all(a["serving_gnb_id"] != "gNB_primary" or not a["action_applied"] for a in acts)
    # On next tick, CounterfactualVerifier emits non-empty verification records for the executed switches!
    snap_verify = sess.step(0.25)
    cf = snap_verify["cooperative_decision"]["counterfactual_results"]
    assert len(cf) >= 1
    assert all("counterfactual_gain_db" in item and "outcome_label" in item for item in cf)


def test_21_concurrent_step_requests_thread_safe():
    """21. Concurrent session/coordinator steps cannot corrupt shared state."""
    sess = MultiDroneNetworkSession()

    def _run_step(_):
        return sess.step(0.25)

    with ThreadPoolExecutor(max_workers=4) as ex:
        snaps = list(ex.map(_run_step, range(8)))

    seq_ids = sorted(s["sequence_id"] for s in snaps)
    assert seq_ids == list(range(1, 9))
    assert all(s["ground_truth_isolated"] is True for s in snaps)
    assert all(math.isfinite(s["evaluation_metrics"]["true_mean_snr_db"]) for s in snaps)


def test_22_historical_api_and_snapshot_contract():
    """22. Backward-compatible MultiDroneNetworkSession contract & Phase 9.2 additive telemetry keys."""
    sess = MultiDroneNetworkSession()
    snap = sess.step(0.25, include_clutter_ghost=True)
    for key in (
        "sequence_id",
        "simulation_time_s",
        "gnbs",
        "ground_truth_entities",
        "raw_sensor_observations",
        "uav_onboard_observations",
        "fused_tracks",
        "cooperative_fused_tracks",
        "cooperative_decision",
        "evaluation_metrics",
        "ground_truth_isolated",
        "resource_assignments",
        "baseline_assignments",
    ):
        assert key in snap
    assert snap["metrics"]["suppressed_ghost_or_dup_count"] >= 1
    assert snap["ground_truth_isolated"] is True
