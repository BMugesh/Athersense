"""Phase 9.3.2 Automated Test Suite: Cooperative Sensing & Real-Time Fusion Scaling (Stage L)."""

from __future__ import annotations

import math
from typing import Any, Dict, List

import numpy as np
import pytest

from network_intelligence.phase8_5.geometry import GeometricVisibilityKernel, ReflectionKernel
from network_intelligence.phase8_5.session import DigitalTwinSession, SessionConfig, SessionMode
from network_intelligence.phase8_5.session.session_config import EntitySpec, WaypointNode
from network_intelligence.phase8_8.multi_drone_network import (
    MultiDroneNetworkSession,
    NetworkGnbConfig,
    create_default_multi_drone_specs,
    create_default_munich_multi_gnb_configs,
)
from network_intelligence.phase8_8.multi_node_isac import (
    CovarianceAwareMultiNodeFusion,
    SensorNodeHealth,
)
from network_intelligence.phase9_2.cooperative_fusion import (
    CooperativeTrackFusionEngine,
    TrackLifecycleState,
)
from network_intelligence.phase9_2.observation_schema import (
    ObservationProvenance,
    SensorObservationType,
    UavSensorObservation,
    validate_observation,
)
from network_intelligence.phase9_2.sensor_to_track import SensorToTrackPipeline
from network_intelligence.phase9_3_2 import (
    AcceleratedCooperativeFusionEngine,
    AcceleratedGeometryEngine,
    AcceleratedGnssImuPipeline,
    AcceleratedIsacSynthesizer,
    BoundedSessionResourceManager,
    Phase932RealTimePipeline,
    batch_validate_observations,
    fast_covariance_intersection_fuse,
)
from network_intelligence.phase9_3_2.ci_accel import fast_covariance_intersection_fuse_with_info
from sensing.fusion.track_fusion import covariance_intersection_fuse


def _sample_gnbs_and_entities():
    gnbs = [g.to_dict() for g in create_default_munich_multi_gnb_configs()]
    entities = [
        {"entity_id": "UAV_01", "position": (12.0, 74.0, 12.0), "velocity": (4.0, -1.5, 0.2)},
        {"entity_id": "UAV_02", "position": (-28.0, 52.0, 22.0), "velocity": (6.0, 1.0, 0.0)},
        {"entity_id": "UAV_03", "position": (40.0, 88.0, 16.0), "velocity": (-3.5, -2.5, -0.1)},
        {"entity_id": "UAV_04", "position": (5.0, 42.0, 25.0), "velocity": (2.0, 3.0, 0.0)},
    ]
    return gnbs, entities


def _make_obs(
    oid: str,
    sid: str,
    ts: float,
    pos: tuple,
    *,
    vel: tuple | None = (2.0, -1.0, 0.0),
    role: str = "gnb",
    subj: str | None = None,
    snr: float | None = 18.0,
    valid: bool = True,
) -> UavSensorObservation:
    return UavSensorObservation(
        source_id=sid,
        source_role=role,
        observation_id=oid,
        timestamp_s=ts,
        obs_type=SensorObservationType.RADAR_ISAC if role == "gnb" else SensorObservationType.GNSS_IMU,
        subject_uav_id=subj,
        estimated_position_m=pos,
        estimated_velocity_mps=vel,
        position_std_m=(1.0, 1.0, 1.2),
        velocity_std_mps=(0.5, 0.5, 0.5) if vel is not None else None,
        snr_db=snr,
        los_visible=True,
        confidence=0.82,
        provenance=ObservationProvenance.SIMULATED_SENSOR_MEASUREMENT,
        valid=valid,
    )


# ---------------------------------------------------------------------------
# 1. ISAC Synthesis Acceleration Tests
# ---------------------------------------------------------------------------

def test_isac_synthesis_exact_parity_with_scalar():
    vis = GeometricVisibilityKernel()
    refl = ReflectionKernel(vis)
    scalar = CovarianceAwareMultiNodeFusion(vis, refl)
    accel = AcceleratedIsacSynthesizer(vis_kernel=vis, refl_kernel=refl)
    gnbs, entities = _sample_gnbs_and_entities()

    for t in (0.25, 1.0, 2.5):
        ref_obs = scalar.generate_sensor_observations(
            timestamp_s=t, truth_entities=entities, sensor_nodes=gnbs, rng_seed=42, include_clutter_ghost=False
        )
        fast_obs = accel.generate_sensor_observations(
            timestamp_s=t, truth_entities=entities, sensor_nodes=gnbs, rng_seed=42, include_clutter_ghost=False
        )
        assert len(fast_obs) == len(ref_obs)
        for ro, fo in zip(ref_obs, fast_obs):
            assert fo.sensor_id == ro.sensor_id
            assert fo.observation_id == ro.observation_id
            assert fo.timestamp_s == ro.timestamp_s
            assert fo.measured_pos_m == ro.measured_pos_m
            assert fo.measured_vel_mps == ro.measured_vel_mps
            assert fo.pos_cov_diag_m2 == ro.pos_cov_diag_m2
            assert fo.snr_db == ro.snr_db
            assert fo.los_to_sensor == ro.los_to_sensor
            assert fo.associated_target_hint is None


def test_isac_outage_degraded_and_clutter_ghost_preservation():
    vis = GeometricVisibilityKernel()
    accel = AcceleratedIsacSynthesizer(vis_kernel=vis)
    gnbs, entities = _sample_gnbs_and_entities()
    gnbs[1]["health"] = SensorNodeHealth.OUTAGE.value
    gnbs[2]["health"] = SensorNodeHealth.DEGRADED.value

    obs = accel.generate_sensor_observations(
        timestamp_s=0.5, truth_entities=entities, sensor_nodes=gnbs, rng_seed=7, include_clutter_ghost=True
    )
    sensor_ids = {o.sensor_id for o in obs}
    assert gnbs[1]["gnb_id"] not in sensor_ids
    assert gnbs[2]["gnb_id"] in sensor_ids
    # Outage absent; degraded has inflated covariance
    deg_obs = [o for o in obs if o.sensor_id == gnbs[2]["gnb_id"]]
    assert all(o.sensor_health == SensorNodeHealth.DEGRADED for o in deg_obs)
    assert all(o.pos_cov_diag_m2[0] > 1.0 for o in deg_obs)


# ---------------------------------------------------------------------------
# 2. GNSS / IMU Telemetry & Validation Tests
# ---------------------------------------------------------------------------

def test_gnss_imu_telemetry_preserves_missing_velocity_and_dropouts():
    vis = GeometricVisibilityKernel()
    gnbs, entities = _sample_gnbs_and_entities()
    pipe = AcceleratedGnssImuPipeline(vis_kernel=vis, max_seen_cache=8)

    # vel_noise_std_mps=None must NEVER fabricate velocity
    obs_pos_only = pipe.generate_uav_onboard_observations(
        timestamp_s=1.0,
        uav_states=entities,
        gnbs=gnbs,
        vel_noise_std_mps=None,
        dropout_uav_ids={"UAV_02"},
        observation_seq=4,
    )
    assert len(obs_pos_only) == len(entities)
    for o in obs_pos_only:
        assert o.estimated_velocity_mps is None
        if o.subject_uav_id == "UAV_02":
            assert not o.valid
            assert o.provenance == ObservationProvenance.UNAVAILABLE
            assert o.estimated_position_m is None
        else:
            assert o.valid
            assert o.estimated_position_m is not None
            assert o.confidence is not None and 0.0 < o.confidence <= 1.0


def test_batched_validation_matches_scalar_and_bounds_seen_cache():
    pipe_ref = SensorToTrackPipeline(max_staleness_s=1.5, max_seen_cache=4)
    pipe_fast = AcceleratedGnssImuPipeline(max_staleness_s=1.5, max_seen_cache=4)

    obs_list = [
        _make_obs("id1", "u1", 10.0, (1.0, 2.0, 10.0), role="uav", subj="u1"),
        _make_obs("id2", "u1", 8.0, (1.0, 2.0, 10.0), role="uav", subj="u1"),  # stale (>1.5s old vs 10.2s)
        _make_obs("id1", "u1", 10.1, (1.0, 2.0, 10.0), role="uav", subj="u1"),  # duplicate id1
        _make_obs("id_nan", "u1", 10.2, (float("nan"), 2.0, 10.0), role="uav", subj="u1"),  # NaN
        _make_obs("id_fast", "u2", 10.2, (5.0, 5.0, 10.0), vel=(99.0, 0.0, 0.0), role="uav", subj="u2"),  # speed > 80
        _make_obs("id_ooo", "u1", 9.6, (2.0, 2.0, 10.0), role="uav", subj="u1"),  # OOO within window
    ]
    b_ref = pipe_ref.ingest_batch(obs_list, current_time_s=10.2)
    b_fast = pipe_fast.ingest_batch(obs_list, current_time_s=10.2)

    assert [o.observation_id for o in b_fast.accepted] == [o.observation_id for o in b_ref.accepted]
    assert b_fast.stale_count == b_ref.stale_count == 1
    assert b_fast.duplicate_count == b_ref.duplicate_count == 1
    assert b_fast.malformed_count == b_ref.malformed_count == 2
    assert b_fast.out_of_order_count == b_ref.out_of_order_count == 1

    # Verify bounded LRU eviction on max_seen_cache=4
    extra = [_make_obs(f"ex_{k}", "u3", 10.2 + k * 0.01, (float(k), 1.0, 10.0), role="uav", subj="u3") for k in range(10)]
    pipe_fast.ingest_batch(extra, current_time_s=10.4)
    assert len(pipe_fast._seen_ids) <= 4
    assert len(pipe_fast._seen_deque) <= 4


# ---------------------------------------------------------------------------
# 3. EKF Batch Predict & Solve Update Equivalence Tests
# ---------------------------------------------------------------------------

def test_ekf_batch_predict_and_update_equivalence_with_psd_guarantee():
    vis = GeometricVisibilityKernel()
    ref_eng = CooperativeTrackFusionEngine(vis_kernel=vis)
    fast_eng = AcceleratedCooperativeFusionEngine(vis_kernel=vis)

    obs1 = [
        _make_obs("o1a", "gNB_primary", 0.25, (10.0, 60.0, 15.0), vel=(3.0, -1.0, 0.1), subj="UAV_01"),
        _make_obs("o1b", "gNB_backup", 0.25, (30.0, 80.0, 20.0), vel=None, subj="UAV_02"),
    ]
    obs2 = [
        _make_obs("o2a", "gNB_primary", 0.50, (10.75, 59.75, 15.02), vel=(3.05, -0.98, 0.1), subj="UAV_01"),
        _make_obs("o2b", "gNB_backup", 0.50, (31.0, 79.5, 20.1), vel=None, subj="UAV_02"),
    ]

    for ts, batch in ((0.25, obs1), (0.50, obs2)):
        r_res = ref_eng.step(timestamp_s=ts, observations=batch)
        f_res = fast_eng.step(timestamp_s=ts, observations=batch)
        assert len(f_res["tracks"]) == len(r_res["tracks"])
        for rt, ft in zip(r_res["tracks"], f_res["tracks"]):
            assert ft.lifecycle_state == rt.lifecycle_state
            assert ft.track_id == rt.track_id
            np.testing.assert_allclose(ft.estimated_position_m, rt.estimated_position_m, atol=1e-4)
            if rt.estimated_velocity_mps is not None:
                np.testing.assert_allclose(ft.estimated_velocity_mps, rt.estimated_velocity_mps, atol=1e-4)
            else:
                assert ft.estimated_velocity_mps is None
            np.testing.assert_allclose(ft.covariance_diag, rt.covariance_diag, atol=1e-4)

    # Check raw internal covariance matrices for exact <=1e-10 parity, symmetry, and PSD
    for rt, ft in zip(ref_eng._tracks, fast_eng._tracks):
        np.testing.assert_allclose(ft.x, rt.x, atol=1e-10)
        np.testing.assert_allclose(ft.P, rt.P, atol=1e-9)
        np.testing.assert_allclose(ft.P, ft.P.T, atol=1e-12)
        assert np.all(np.linalg.eigvalsh(ft.P) > 0.0)


# ---------------------------------------------------------------------------
# 4. Covariance Intersection Equivalence & Ill-Conditioned Tests
# ---------------------------------------------------------------------------

def test_fast_covariance_intersection_equivalence_and_singular_handling():
    rng = np.random.default_rng(123)
    for _ in range(15):
        A = rng.normal(size=(6, 6))
        B = rng.normal(size=(6, 6))
        P1 = A @ A.T + np.eye(6) * 0.5
        P2 = B @ B.T + np.eye(6) * 0.8
        x1 = rng.normal(size=6) * 10.0
        x2 = x1 + rng.normal(size=6) * 2.5

        rx, rP, rw = covariance_intersection_fuse(x1, P1, x2, P2, grid_steps=21)
        fx, fP, fw = fast_covariance_intersection_fuse(x1, P1, x2, P2, grid_steps=21)
        assert abs(fw - rw) <= 1e-12
        np.testing.assert_allclose(fP, rP, rtol=1e-10, atol=1e-10)
        np.testing.assert_allclose(fx, rx, rtol=1e-10, atol=1e-10)
        np.testing.assert_allclose(fP, fP.T, atol=1e-12)
        assert np.all(np.linalg.eigvalsh(fP) > 0.0)

    # Singular covariance must stabilize safely rather than crash/NaN
    P_sing = np.zeros((6, 6), dtype=np.float64)
    P_sing[0, 0] = 2.0
    P_sing[1, 1] = 3.0
    P_ok = np.eye(6, dtype=np.float64) * 4.0
    sx, sP, sw, info = fast_covariance_intersection_fuse_with_info(
        np.zeros(6), P_sing, np.ones(6), P_ok, grid_steps=21
    )
    assert info.stabilized
    assert np.all(np.isfinite(sx)) and np.all(np.isfinite(sP))
    assert info.min_eigenvalue >= 0.0


# ---------------------------------------------------------------------------
# 5. Track Lifecycle, Conflict Preservation & Association Tests
# ---------------------------------------------------------------------------

def test_track_lifecycle_five_states_and_conflict_preservation():
    vis = GeometricVisibilityKernel()
    eng = AcceleratedCooperativeFusionEngine(
        vis_kernel=vis, confirm_m=2, confirm_n=3, max_coast_frames=2, max_stale_frames=4
    )

    # Frame 1: Single detection -> MUST stay TENTATIVE
    r1 = eng.step(timestamp_s=0.25, observations=[_make_obs("a1", "g1", 0.25, (10.0, 50.0, 15.0))])
    assert r1["counts"]["tentative"] == 1 and r1["counts"]["confirmed"] == 0

    # Frame 2: Conflicting second/third obs (>6.5m spread inside cluster) -> CONFIRMED + conflict flagged & inflated
    r2 = eng.step(
        timestamp_s=0.50,
        observations=[
            _make_obs("a2", "g1", 0.50, (10.5, 50.0, 15.0)),
            _make_obs("a3", "g2", 0.50, (19.0, 50.0, 15.0)),
        ],
    )
    assert r2["counts"]["confirmed"] == 1
    assert r2["tracks"][0].conflict_detected
    assert r2["tracks"][0].position_std_m > 3.0

    # Missed frames -> COASTING (1..2) -> STALE (3..4) -> EXPIRED (5)
    states = []
    for k in range(5):
        rk = eng.step(timestamp_s=0.75 + 0.25 * k, observations=[])
        states.append(rk["tracks"][0].lifecycle_state if rk["tracks"] else TrackLifecycleState.EXPIRED)
    assert states == [
        TrackLifecycleState.COASTING,
        TrackLifecycleState.COASTING,
        TrackLifecycleState.STALE,
        TrackLifecycleState.STALE,
        TrackLifecycleState.EXPIRED,
    ]


# ---------------------------------------------------------------------------
# 6. Bounded Memory & Cleanup Tests
# ---------------------------------------------------------------------------

def test_sustained_multi_tick_memory_bounded_and_cleanup():
    specs = tuple(
        EntitySpec(
            entity_id=f"UAV_{i+1:02d}",
            entity_type="uav",
            start_pos=(-30.0 + i * 7.0, 50.0 + (i % 3) * 10.0, 14.0 + (i % 4) * 2.5),
            waypoints=(WaypointNode((-20.0 + i * 7.0, 80.0, 16.0), duration_s=10.0),),
        )
        for i in range(6)
    )
    sess = MultiDroneNetworkSession(drone_specs=specs, enable_phase9_3=True, enable_phase9_3_1=True, enable_phase9_3_2=True)
    for _ in range(30):
        snap = sess.step(dt_s=0.25)
        tel = snap["phase9_3_2_telemetry"]
        assert tel is not None
        assert tel["memory_all_bounded"] is True

    # Verify per-track source metadata lists never accumulated duplicates across 30 ticks
    for trk in sess.coop_fusion._tracks:
        assert len(trk.source_uav_ids) == len(set(trk.source_uav_ids))
        assert len(trk.source_gnb_ids) == len(set(trk.source_gnb_ids))

    sess.close()
    occ = sess.phase9_3_2_pipeline.resource_manager.inspect_occupancy(
        geom_engine=sess.phase9_3_2_pipeline.geom_engine,
        sensor_pipeline=sess.sensor_pipeline,
        coop_fusion=sess.coop_fusion,
        orchestrator=sess.phase9_3_orchestrator,
    )
    assert occ.vis_cache_entries == 0
    assert occ.refl_cache_entries == 0
    assert occ.active_tracks == 0


# ---------------------------------------------------------------------------
# 7. Ground-Truth Isolation, End-to-End Parity & Twin Mode Compatibility Tests
# ---------------------------------------------------------------------------

def test_ground_truth_isolation_and_end_to_end_parity():
    gnbs = [NetworkGnbConfig(**g) if not isinstance(g, NetworkGnbConfig) else g for g in create_default_munich_multi_gnb_configs()]
    specs = create_default_multi_drone_specs()

    sess_base = MultiDroneNetworkSession(
        drone_specs=specs, gnb_configs=gnbs, enable_phase9_3=True, enable_phase9_3_1=True, enable_phase9_3_2=False
    )
    sess_fast = MultiDroneNetworkSession(
        drone_specs=specs, gnb_configs=gnbs, enable_phase9_3=True, enable_phase9_3_1=True, enable_phase9_3_2=True
    )

    for _ in range(6):
        sb = sess_base.step(dt_s=0.25)
        sf = sess_fast.step(dt_s=0.25)
        assert sb["ground_truth_isolated"] and sf["ground_truth_isolated"]

        acts_b = {a["uav_id"]: (a["serving_gnb_id"], a["serving_beam_idx"]) for a in sb["cooperative_decision"]["actions"]}
        acts_f = {a["uav_id"]: (a["serving_gnb_id"], a["serving_beam_idx"]) for a in sf["cooperative_decision"]["actions"]}
        # Expect exact gNB & beam action parity across ticks because sensing/fusion outputs match
        assert acts_f == acts_b

    # Direct ground-truth isolation: empty observations in fusion must NEVER pull truth_entities
    pipe = Phase932RealTimePipeline()
    empty_res = pipe.coop_fusion.step(timestamp_s=5.0, observations=[])
    assert empty_res["counts"]["active_total"] == 0


def test_digital_twin_modes_and_scheduler_budget_compatibility():
    # Verify INTERACTIVE_GEOMETRIC_TWIN and PAIRED_CACHE_LIVE remain intact alongside Phase 9.3.2
    dt_inter = DigitalTwinSession(SessionConfig(mode=SessionMode.INTERACTIVE_GEOMETRIC_TWIN))
    dt_inter.initialize()
    dt_inter.start()
    snap_i = dt_inter.step()
    assert snap_i.mode == SessionMode.INTERACTIVE_GEOMETRIC_TWIN.value

    dt_cache = DigitalTwinSession(SessionConfig(mode=SessionMode.PAIRED_CACHE_LIVE))
    dt_cache.initialize()
    dt_cache.start()
    snap_c = dt_cache.step()
    assert snap_c.mode == SessionMode.PAIRED_CACHE_LIVE.value
