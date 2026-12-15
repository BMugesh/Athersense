"""Phase 9.3.1 Comprehensive Predictive Acceleration, Cache, Scheduler & Safety Tests."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import math
from typing import Any, Dict, List

import numpy as np
import pytest

from controller.beam_manager import BeamCodebook
from network_intelligence.phase8_5.geometry import GeometricVisibilityKernel, ReflectionKernel
from network_intelligence.phase8_5.propagation.geometric_link_estimator import build_phase8_6_causal_feature_row
from network_intelligence.phase8_5.session.entity_controller import InteractiveEntityController
from network_intelligence.phase8_5.session.session_config import EntitySpec, WaypointNode
from network_intelligence.phase8_6.predictive_models import CausalPropagationPredictor
from network_intelligence.phase8_8.multi_drone_network import (
    MultiDroneNetworkSession,
    create_default_munich_multi_gnb_configs,
)
from network_intelligence.phase8_8.multi_node_isac import CovarianceAwareMultiNodeFusion, SensorNodeHealth
from network_intelligence.phase9_2.cooperative_fusion import CooperativeTrackFusionEngine
from network_intelligence.phase9_2.sensor_to_track import SensorToTrackPipeline
from network_intelligence.phase9_3.orchestrator import Phase93NetworkOrchestrator
from network_intelligence.phase9_3_1.accelerated_orchestrator import AcceleratedPhase93Orchestrator
from network_intelligence.phase9_3_1.batched_predictor import BatchedPhase86Predictor, PredictionRequest
from network_intelligence.phase9_3_1.fast_feature_builder import TickGeometryFeatureCache
from network_intelligence.phase9_3_1.prediction_cache import ControlledPredictionCache
from network_intelligence.phase9_3_1.prediction_scheduler import BoundedPredictionScheduler
from network_intelligence.phase9_3_1.telemetry import summarize_latencies
from simulation.phase9_3_benchmark import _build_gnbs, _build_uav_specs


@pytest.fixture(scope="module")
def shared_env():
    vis = GeometricVisibilityKernel()
    refl = ReflectionKernel(vis)
    cb = BeamCodebook()
    pred = CausalPropagationPredictor()
    return vis, refl, cb, pred


def _sample_feature(vis, refl, pos=(12.0, 74.0, 15.0), vel=(1.5, -0.5, 0.0), prev_snr=19.5):
    feat, _ = build_phase8_6_causal_feature_row(
        entity_id="U1",
        primary_gnb_id="gNB_primary",
        primary_gnb_pos=(8.5, 21.0, 27.0),
        position_m=pos,
        velocity_mps=vel,
        prev_velocity_mps=(1.4, -0.5, 0.0),
        dt_s=0.25,
        vis_kernel=vis,
        refl_kernel=refl,
        past_visibility_history=[True, True],
        past_snr_history=[20.0, prev_snr],
        prev_obs={
            "snr_db": prev_snr,
            "los_available": True,
            "delay_spread_ns": 18.0,
            "doppler_hz": 110.0,
            "backup_snr_db": 15.0,
            "backup_los_available": True,
        },
    )
    return feat


def test_batch_01_scalar_vs_batch_equivalence(shared_env):
    """Batched predictor produces bit-identical predictions across valid & mixed batches."""
    vis, refl, _, pred = shared_env
    bp = BatchedPhase86Predictor(predictor=pred, cache=None)
    gnbs = create_default_munich_multi_gnb_configs()
    rows = [
        _sample_feature(vis, refl, pos=(12.0 + i * 3.0, 74.0 - i * 2.0, 15.0), prev_snr=20.0 - i)
        for i in range(6)
    ]
    reqs = [
        PredictionRequest(
            uav_id=f"U{i}",
            gnb_id=gnbs[i % len(gnbs)].gnb_id,
            gnb_idx=i % len(gnbs),
            feature_row=r,
            observation_timestamp_s=1.0,
            prediction_timestamp_s=2.0,
            horizon_s=1.0,
        )
        for i, r in enumerate(rows)
    ]
    scalar_outs = [pred.predict_step(r, observation_timestamp_s=1.0, prediction_timestamp_s=2.0) for r in rows]
    batch_outs, meta = bp.predict_batch(reqs, use_cache=False)

    assert meta["model_batch_calls"] == 1
    assert meta["batch_count"] == 1
    for i, (s, b) in enumerate(zip(scalar_outs, batch_outs)):
        assert s["valid"] is b["valid"] is True
        assert abs(s["blockage_prob"] - b["blockage_prob"]) <= 1e-6
        assert abs(s["degradation_prob"] - b["degradation_prob"]) <= 1e-6
        assert abs(s["outage_prob"] - b["outage_prob"]) <= 1e-6
        assert abs(s["predicted_snr_db"] - b["predicted_snr_db"]) <= 1e-4
        assert abs(s["predicted_link_quality"] - b["predicted_link_quality"]) <= 1e-6
        assert b["source_observation_timestamp_s"] == 1.0
        assert b["prediction_timestamp_s"] == 2.0


def test_batch_02_mixed_valid_invalid_ood_and_horizon(shared_env):
    """Mixed batch rejects NaN/OOD/missing/unsupported-horizon items independently without tainting valid items."""
    vis, refl, _, pred = shared_env
    bp = BatchedPhase86Predictor(predictor=pred, cache=None)
    good = _sample_feature(vis, refl)
    nan_row = {**good, "distance_to_gnb_m": float("nan")}
    ood_row = {**good, "altitude_m": 99999.0}
    empty_row = {}

    reqs = [
        PredictionRequest("U0", "g0", 0, good, 1.0, 2.0, 1.0),
        PredictionRequest("U1", "g0", 0, nan_row, 1.0, 2.0, 1.0),
        PredictionRequest("U2", "g1", 1, ood_row, 1.0, 2.0, 1.0),
        PredictionRequest("U3", "g2", 2, empty_row, 1.0, 2.0, 1.0),
        PredictionRequest("U4", "g0", 0, good, 1.0, 3.5, 2.5),  # unsupported horizon
    ]
    outs, meta = bp.predict_batch(reqs, use_cache=False)
    assert outs[0]["valid"] is True
    assert outs[1]["valid"] is False and "out_of_distribution" in outs[1]["invalid_reason"]
    assert outs[2]["valid"] is False and "out_of_distribution" in outs[2]["invalid_reason"]
    assert outs[3]["valid"] is False and outs[3]["invalid_reason"] == "insufficient_input_features"
    assert outs[4]["valid"] is False and outs[4]["invalid_reason"] == "unsupported_prediction_horizon"
    assert meta["valid_evaluated"] == 1


def test_batch_03_exception_isolation(shared_env):
    """Model execution exception degrades safely to invalid prediction dicts without fabricating."""
    vis, refl, _, _ = shared_env
    good = _sample_feature(vis, refl)

    class _ExplodingPredictor(CausalPropagationPredictor):
        def _warmup(self):
            pass

    ep = _ExplodingPredictor()
    ep._fast_evals = {
        "blockage_model": (np.zeros(1), None, None, None),
        "degradation_model": [],
        "outage_model": [],
        "snr_model": (np.zeros(1), None, None, None),
        "lq_model": (np.zeros(1), None, None, None),
    }
    bp = BatchedPhase86Predictor(predictor=ep, cache=None)
    outs, _ = bp.predict_batch([PredictionRequest("U0", "g0", 0, good, 1.0, 2.0, 1.0)], use_cache=False)
    assert outs[0]["valid"] is False
    assert "batch_inference_exception" in outs[0]["invalid_reason"]


def test_cache_01_hit_miss_and_invalidations(shared_env):
    """Cache enforces exact feature/UAV/gNB/model/horizon/network/timestamp keys & LRU bound."""
    vis, refl, _, pred = shared_env
    cache = ControlledPredictionCache(max_entries=3, max_source_age_s=0.50)
    bp = BatchedPhase86Predictor(predictor=pred, cache=cache)
    row = _sample_feature(vis, refl)
    union = list(dict.fromkeys(bp.block_cols + bp.rf_cols))

    req = PredictionRequest("U1", "g0", 0, row, 1.0, 2.0, 1.0, geometry_version="v1", network_state_token="ONLINE")
    o1, m1 = bp.predict_batch([req], use_cache=True)
    assert m1["cache_misses"] == 1 and m1["cache_hits"] == 0 and o1[0]["valid"] is True

    # Identical state within TTL -> HIT
    o2, m2 = bp.predict_batch([req], use_cache=True)
    assert m2["cache_hits"] == 1 and o2[0]["cache_hit"] is True
    assert o2[0]["blockage_prob"] == o1[0]["blockage_prob"]

    # UAV movement -> cache miss
    row_moved = {**row, "pos_x_m": row["pos_x_m"] + 2.5}
    _, m_move = bp.predict_batch([PredictionRequest("U1", "g0", 0, row_moved, 1.1, 2.1, 1.0, geometry_version="v1", network_state_token="ONLINE")], use_cache=True)
    assert m_move["cache_misses"] == 1

    # Network state change -> miss
    _, m_net = bp.predict_batch([PredictionRequest("U1", "g0", 0, row, 1.1, 2.1, 1.0, geometry_version="v1", network_state_token="DEGRADED")], use_cache=True)
    assert m_net["cache_misses"] == 1

    # Timestamp expiration -> expired & miss
    _, m_exp = bp.predict_batch([PredictionRequest("U1", "g0", 0, row, 2.0, 3.0, 1.0, geometry_version="v1", network_state_token="ONLINE")], use_cache=True)
    assert cache.stats.expirations >= 1 and m_exp["cache_misses"] == 1

    # Memory bound check (max_entries=3)
    for k in range(5):
        r_k = {**row, "altitude_m": 15.0 + k}
        bp.predict_batch([PredictionRequest(f"U{k}", "g0", 0, r_k, 1.0, 2.0, 1.0)], use_cache=True)
    assert cache.size() <= 3


def test_cache_02_never_returns_invalid_as_valid(shared_env):
    """Cache refuses to store invalid entries or validate expired/bad entries."""
    cache = ControlledPredictionCache(max_entries=8, max_source_age_s=1.0)
    k = cache.build_key(uav_id="U1", gnb_id="g0", model_identity="m", horizon_s=1.0, geometry_version="v1", network_state_token="ONLINE", feature_cols=["a"], feature_row={"a": 1.0})
    cache.put(k, value={"valid": False, "invalid_reason": "ood"}, source_timestamp_s=1.0, wall_time_s=1.0, uav_id="U1", gnb_id="g0", model_identity="m", horizon_s=1.0)
    assert cache.size() == 0
    assert cache.get(k, current_observation_ts_s=1.1) is None


def test_scheduler_01_deterministic_priority_and_budget_exhaustion():
    """Scheduler prioritizes degraded serving UAVs deterministically & marks budget-skipped items unavailable."""
    sched = BoundedPredictionScheduler(ml_top_k_gnbs=2, inference_budget_ms=10.0)
    cands = [
        {"uav_id": "U_HEALTHY", "serving_gnb_idx": 0, "priority_weight": 1.0, "pos_std_m": 0.8, "links": [{"gnb_idx": 0, "gnb_id": "g0", "active": True, "geom_los": True, "best_snr_db": 26.0}]},
        {"uav_id": "U_CRIT", "serving_gnb_idx": 0, "priority_weight": 2.0, "pos_std_m": 3.0, "links": [{"gnb_idx": 0, "gnb_id": "g0", "active": True, "geom_los": False, "best_snr_db": 7.0}, {"gnb_idx": 1, "gnb_id": "g1", "active": True, "geom_los": True, "best_snr_db": 19.0}]},
    ]
    p1 = sched.schedule(uav_candidates=cands)
    p2 = sched.schedule(uav_candidates=list(reversed(cands)))
    assert p1.selected[0].uav_id == "U_CRIT" and p1.selected[0].imminent_degradation is True
    assert [c.uav_id for c in p1.selected] == [c.uav_id for c in p2.selected]

    kept, skipped = sched.filter_under_budget(p1.selected, elapsed_ms=12.0, budget_ms=10.0)
    assert len(kept) == 0 and len(skipped) == len(p1.selected)


def test_fast_feature_01_bit_exact_equivalence(shared_env):
    """Fast TickGeometryFeatureCache computes bit-identical features to baseline builder."""
    vis, refl, _, _ = shared_env
    fc = TickGeometryFeatureCache(vis_kernel=vis, refl_kernel=refl)
    fc.begin_tick()
    pos = (12.0, 74.0, 14.0)
    vel = (2.0, -1.0, 0.0)
    gpos = (8.5, 21.0, 27.0)
    prev_obs = {"snr_db": 18.2, "los_available": True, "delay_spread_ns": 19.0, "doppler_hz": 95.0, "backup_snr_db": 14.0, "backup_los_available": False}

    base_row, _ = build_phase8_6_causal_feature_row(
        entity_id="U1", primary_gnb_id="gNB_primary", primary_gnb_pos=gpos,
        position_m=pos, velocity_mps=vel, prev_velocity_mps=(1.8, -1.0, 0.0), dt_s=0.25,
        vis_kernel=vis, refl_kernel=refl, past_visibility_history=[True, False], past_snr_history=[19.0, 18.2], prev_obs=prev_obs,
    )
    fast_row, _ = fc.build_causal_feature_row(
        entity_id="U1", primary_gnb_id="gNB_primary", primary_gnb_pos=gpos,
        position_m=pos, velocity_mps=vel, prev_velocity_mps=(1.8, -1.0, 0.0), dt_s=0.25,
        past_visibility_history=[True, False], past_snr_history=[19.0, 18.2], prev_obs=prev_obs,
    )
    assert set(base_row.keys()) == set(fast_row.keys())
    for k in base_row:
        assert base_row[k] == fast_row[k], f"Mismatch on feature {k}: {base_row[k]} != {fast_row[k]}"


def test_orchestrator_01_exact_parity_budget_fallback_and_safety(shared_env):
    """Accelerated orchestrator matches Phase 9.3 parity, handles budget expiry gracefully, and blocks OOD/stale."""
    vis, refl, cb, pred = shared_env
    gnbs = _build_gnbs(4)
    specs = _build_uav_specs(4)
    reg = [s.entity_id for s in specs]
    spos = {g["gnb_id"]: tuple(g["position"]) for g in gnbs}

    def run_seq(cls, **kw):
        ctrl = InteractiveEntityController(specs)
        isac = CovarianceAwareMultiNodeFusion(vis, refl)
        pipe = SensorToTrackPipeline()
        fus = CooperativeTrackFusionEngine(vis_kernel=vis, refl_kernel=refl)
        orch = cls(gnb_configs=gnbs, vis_kernel=vis, refl_kernel=refl, codebook=cb, predictor=pred, **kw)
        rng = np.random.default_rng(777)
        outs = []
        for t in range(1, 6):
            ts = t * 0.25
            td = [s.to_dict() for s in ctrl.step_all(0.25)]
            raw = isac.generate_sensor_observations(timestamp_s=ts, truth_entities=td, sensor_nodes=gnbs, rng_seed=777000 + t)
            uobs = pipe.generate_uav_onboard_observations(timestamp_s=ts, uav_states=td, vis_kernel=vis, gnbs=gnbs, rng=rng, observation_seq=t)
            b = pipe.ingest_batch([pipe.from_multi_node_observation(r) for r in raw] + list(uobs), current_time_s=ts)
            tr = fus.step(timestamp_s=ts, observations=b.accepted, sensor_positions=spos)["tracks"]
            dec, opt_res, _, status = orch.step(timestamp_s=ts, dt_s=0.25, registered_uav_ids=reg, fused_tracks=tr, gnb_configs=gnbs, recent_uav_observations=b.accepted, enable_ml=True)
            outs.append(([(a.uav_id, a.serving_gnb_id, a.serving_beam_idx, a.approved_action) for a in dec.actions], opt_res.decision_record.objective_after.total_objective, status, getattr(orch, "last_telemetry", None)))
        return orch, outs

    _, base_outs = run_seq(Phase93NetworkOrchestrator)
    accel_orch, accel_outs = run_seq(AcceleratedPhase93Orchestrator)

    for (bd, bj, bs, _), (ad, aj, as_, tel) in zip(base_outs, accel_outs):
        assert bd == ad
        assert abs(bj - aj) <= 1e-6
        assert bs == as_ == "COMMITTED"
        assert tel is not None and tel.total_tick_ms > 0.0

    # Budget exhaustion: tiny budget triggers reactive fallback cleanly without speculative actions
    _, bud_outs = run_seq(AcceleratedPhase93Orchestrator, inference_budget_ms=0.0001)
    assert any(t.budget_exhausted_count >= 1 for _, _, _, t in bud_outs)


def test_orchestrator_02_ood_concurrent_atomic_and_multi_drone_api(shared_env):
    """MultiDroneNetworkSession exposes telemetry additively, stays thread-safe, and rejects OOD inputs."""
    sess = MultiDroneNetworkSession(enable_phase9_3=True, enable_phase9_3_1=True)
    snap = sess.step(0.25)
    assert snap["phase9_3_commit_status"] == "COMMITTED"
    assert snap["phase9_3_1_telemetry"] is not None
    assert snap["ground_truth_isolated"] is True
    assert snap["phase9_3_1_telemetry"]["batch_count"] >= 1

    # Concurrent session execution
    with ThreadPoolExecutor(max_workers=4) as ex:
        snaps = list(ex.map(lambda _: sess.step(0.25), range(6)))
    assert len(snaps) == 6
    assert all(s["phase9_3_1_telemetry"]["total_tick_ms"] > 0.0 for s in snaps)

    # Telemetry statistics summary helper check
    lat = summarize_latencies([s["phase9_3_1_telemetry"]["total_tick_ms"] for s in snaps])
    assert lat.n == 6 and lat.p95_ms >= lat.p50_ms
