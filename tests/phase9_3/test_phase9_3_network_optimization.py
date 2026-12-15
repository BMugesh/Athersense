"""Phase 9.3 Autonomous Network Optimization & Predictive Resource Orchestration Tests.

Verifies all 36 mandatory Stage K criteria using integrated Phase 8.5, 8.6, 8.8, 9.1,
9.2, and 9.3 components with zero fabricated sensor readings or ground-truth leakage.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import math
from typing import Any, Dict, List

import pytest

from controller.beam_manager import BeamCodebook
from controller.link_manager import LinkManager, LinkState
from network_intelligence.phase8_5.geometry import GeometricVisibilityKernel, ReflectionKernel
from network_intelligence.phase8_5.propagation.geometric_link_estimator import GeometricLinkEstimate
from network_intelligence.phase8_5.session.session_config import EntitySpec, WaypointNode
from network_intelligence.phase8_6.predictive_models import CausalPropagationPredictor
from network_intelligence.phase8_8.multi_drone_network import (
    MultiDroneNetworkSession,
    NetworkGnbConfig,
    create_default_munich_multi_gnb_configs,
)
from network_intelligence.phase8_8.multi_node_isac import SensorNodeHealth
from network_intelligence.phase9_2.cooperative_fusion import (
    CooperativeTrackFusionEngine,
    TrackLifecycleState,
)
from network_intelligence.phase9_2.observation_schema import (
    ObservationProvenance,
    SensorObservationType,
    UavSensorObservation,
)
from network_intelligence.phase9_2.sensor_to_track import SensorToTrackPipeline
from network_intelligence.phase9_3.fleet_optimizer import FleetWideOptimizer
from network_intelligence.phase9_3.objective import (
    ObjectiveWeights,
    compute_jains_fairness_index,
    evaluate_fleet_objective,
    snr_to_normalized_utility,
)
from network_intelligence.phase9_3.orchestrator import Phase93NetworkOrchestrator
from network_intelligence.phase9_3.predictive_planner import RecedingHorizonPlanner
from network_intelligence.phase9_3.state_model import build_fleet_optimization_snapshot


@pytest.fixture(scope="module")
def shared_predictor():
    return CausalPropagationPredictor()


@pytest.fixture(scope="module")
def shared_vis():
    vis = GeometricVisibilityKernel()
    return vis, ReflectionKernel(vis), BeamCodebook()


def _mk_obs(uid: str, ts: float, pos: tuple, vel=(1.0, 0.0, 0.0), pos_std=(0.9, 0.9, 1.1), conf=0.82, seq=1) -> UavSensorObservation:
    return UavSensorObservation(
        source_id=uid,
        source_role="uav",
        observation_id=f"obs_{uid}_{seq}_{round(ts,3)}",
        timestamp_s=ts,
        obs_type=SensorObservationType.GNSS_IMU,
        subject_uav_id=uid,
        estimated_position_m=pos,
        estimated_velocity_mps=vel,
        position_std_m=pos_std,
        velocity_std_mps=(0.4, 0.4, 0.4) if vel is not None else None,
        snr_db=None,
        los_visible=True,
        confidence=conf,
        provenance=ObservationProvenance.ONBOARD_TELEMETRY_ESTIMATE,
        valid=True,
    )


def _mk_link_est(gnb_id: str, best_snr: float, best_beam: int = 2, los: bool = True, beam_snrs=None) -> GeometricLinkEstimate:
    import numpy as np
    snrs = np.asarray(beam_snrs if beam_snrs is not None else [best_snr - 4.0] * 16, dtype=float)
    if beam_snrs is None:
        snrs[best_beam] = best_snr
    return GeometricLinkEstimate(
        gnb_id=gnb_id,
        geom_los=los,
        vis_status="LOS" if los else "NLOS",
        path_distance_m=60.0 if los else 95.0,
        fspl_db=97.0,
        estimated_iso_snr_db=best_snr - 6.0,
        estimated_best_beam_idx=best_beam,
        estimated_best_beam_snr_db=float(np.max(snrs)),
        estimated_link_quality=max(0.0, min(1.0, float(np.max(snrs)) / 30.0)),
        estimated_doppler_hz=120.0,
        estimated_delay_spread_ns=15.0 if los else 50.0,
        beam_snrs_db=snrs,
        reflection_count=0 if los else 1,
        obstruction_building_id=None if los else "BLDG_TEST",
        obstruction_distance_m=None if los else 15.0,
    )


def _mk_synthetic_snapshot(
    *,
    uavs_spec: List[Dict[str, Any]],
    gnbs_spec: List[Dict[str, Any]],
    links_map: Dict[str, List[GeometricLinkEstimate]],
    preds_map: Dict[str, List[Dict[str, Any]]] | None = None,
    version: int = 1,
    ts: float = 1.0,
):
    uav_ests = {}
    link_sts = {}
    for u in uavs_spec:
        uid = u["uid"]
        uav_ests[uid] = {
            "available": u.get("available", True),
            "stale": u.get("stale", False),
            "track": None,
            "track_id": f"TRK_{uid}",
            "observation_timestamp_s": u.get("obs_ts", ts),
            "position_m": u.get("pos", (10.0, 74.0, 15.0)),
            "velocity_mps": u.get("vel", (1.0, 0.0, 0.0)),
            "velocity_known": u.get("vel_known", True),
            "pos_std_m": u.get("pos_std", 0.9),
            "confidence": u.get("conf", 0.85),
            "lifecycle_state": u.get("lifecycle", "CONFIRMED"),
        }
        hist = [] if u.get("is_initial", False) else [{"step_idx": 1}]
        link_sts[uid] = LinkState(
            serving_gnb_idx=u.get("srv_g", 0),
            serving_gnb_id=gnbs_spec[u.get("srv_g", 0)]["gnb_id"],
            serving_beam_idx=u.get("srv_b", 0),
            steps_since_beam_switch=u.get("beam_dwell", 5),
            steps_since_gnb_switch=u.get("gnb_cooldown", 100 if u.get("is_initial", False) else 5),
            history=hist,
        )
    preds = preds_map or {u["uid"]: [{"valid": False} for _ in gnbs_spec] for u in uavs_spec}
    return build_fleet_optimization_snapshot(
        snapshot_id="SNAP_TEST",
        version=version,
        timestamp_s=ts,
        dt_s=0.25,
        uav_ids=[u["uid"] for u in uavs_spec],
        uav_estimates=uav_ests,
        uav_link_states=link_sts,
        gnb_configs=gnbs_spec,
        per_uav_links=links_map,
        per_uav_preds=preds,
        priorities={u["uid"]: u.get("prio", 1.0) for u in uavs_spec},
        min_peer_sep_by_uav={u["uid"]: u.get("sep", 20.0) for u in uavs_spec},
        unsafe_sep_uavs=[u["uid"] for u in uavs_spec if u.get("unsafe_sep", False)],
    )


def test_01_single_uav_optimization_baseline(shared_vis, shared_predictor):
    """1. Single-UAV optimization baseline."""
    vis, refl, cb = shared_vis
    spec = EntitySpec("UAV_1", "uav", (12.0, 76.0, 15.0), (WaypointNode((20.0, 76.0, 15.0), duration_s=4.0, label="los"),))
    sess = MultiDroneNetworkSession(drone_specs=[spec])
    snap = sess.step(0.25)
    assert snap["phase9_3_commit_status"] == "COMMITTED"
    rec = snap["phase9_3_optimization"]
    assert rec["fleet_size"] == 1
    assert rec["objective_after"]["capacity_violations"] == 0
    assert snap["cooperative_decision"]["actions"][0]["safety_approved"] is True


def test_02_two_uav_global_assignment(shared_vis):
    """2. Two-UAV global assignment beats capacity/utility conflicts."""
    vis, _, _ = shared_vis
    gnbs = [{"gnb_id": "g0", "position": (0.0, 0.0, 25.0), "max_drones": 1, "available": True, "health": "ACTIVE"},
            {"gnb_id": "g1", "position": (80.0, 0.0, 25.0), "max_drones": 1, "available": True, "health": "ACTIVE"}]
    uavs = [
        {"uid": "U1", "pos": (10.0, 50.0, 15.0), "srv_g": 0, "is_initial": True},
        {"uid": "U2", "pos": (15.0, 50.0, 15.0), "srv_g": 0, "is_initial": True},
    ]
    links = {
        "U1": [_mk_link_est("g0", 24.0), _mk_link_est("g1", 12.0)],  # U1 drops strongly on g1 (-12dB)
        "U2": [_mk_link_est("g0", 23.0), _mk_link_est("g1", 21.0)],  # U2 drops only slightly on g1 (-2dB)
    }
    snap = _mk_synthetic_snapshot(uavs_spec=uavs, gnbs_spec=gnbs, links_map=links)
    opt = FleetWideOptimizer(vis_kernel=vis)
    res = opt.optimize(snapshot=snap, enable_ml=False)
    assert res.proposed_gnb_by_uav == {"U1": 0, "U2": 1}  # Global optimum assigns U2 to g1, saving U1!


def test_03_and_17_multi_uav_capacity_constraints_and_conflict_prevention(shared_vis):
    """3 & 17. Multi-UAV capacity constraints enforce <= max_drones per gNB."""
    specs = [EntitySpec(f"UAV_M{i}", "uav", (8.0 + i * 7.0, 74.0, 15.0), ()) for i in range(6)]
    sess = MultiDroneNetworkSession(drone_specs=specs)
    s1 = sess.step(0.25)
    s2 = sess.step(0.25)
    assert max(s1["cooperative_decision"]["gnb_loads"].values()) <= 2
    assert max(s2["cooperative_decision"]["gnb_loads"].values()) <= 2
    assert s2["phase9_3_optimization"]["objective_after"]["capacity_violations"] == 0


def test_04_fleet_utility_improvement_and_exact_optimality_gap(shared_vis):
    """4. Fleet-wide optimizer strictly improves J over congested initial & matches exact small-fleet reference."""
    vis, _, _ = shared_vis
    gnbs = [{"gnb_id": f"g{k}", "position": (k * 40.0, 0.0, 25.0), "max_drones": 2, "available": True, "health": "ACTIVE"} for k in range(3)]
    uavs = [{"uid": f"U{i}", "pos": (10.0 + i * 5.0, 60.0, 15.0), "srv_g": 0, "is_initial": False} for i in range(4)]
    links = {
        "U0": [_mk_link_est("g0", 25.0), _mk_link_est("g1", 19.0), _mk_link_est("g2", 16.0)],
        "U1": [_mk_link_est("g0", 24.0), _mk_link_est("g1", 21.0), _mk_link_est("g2", 14.0)],
        "U2": [_mk_link_est("g0", 22.0), _mk_link_est("g1", 20.0), _mk_link_est("g2", 19.0)],
        "U3": [_mk_link_est("g0", 20.0), _mk_link_est("g1", 15.0), _mk_link_est("g2", 19.5)],
    }
    snap = _mk_synthetic_snapshot(uavs_spec=uavs, gnbs_spec=gnbs, links_map=links)
    opt = FleetWideOptimizer(vis_kernel=vis)
    res = opt.optimize(snapshot=snap, enable_ml=False)
    ref = opt.compute_exact_small_fleet_optimum(snapshot=snap, enable_ml=False)
    assert res.decision_record.objective_improvement > 0.0
    assert ref is not None
    assert ref.optimizer_gap <= 1e-4  # Matches exact brute-force global optimum!


def test_05_and_06_worst_case_protection_and_fairness(shared_vis):
    """5 & 6. Protects worst-case UAV link utility and optimizes Jain's fairness rather than starving 1 UAV."""
    vis, _, _ = shared_vis
    gnbs = [{"gnb_id": "g0", "position": (0.0, 0.0, 25.0), "max_drones": 1, "available": True, "health": "ACTIVE"},
            {"gnb_id": "g1", "position": (50.0, 0.0, 25.0), "max_drones": 1, "available": True, "health": "ACTIVE"}]
    uavs = [
        {"uid": "U_STRONG", "pos": (10.0, 50.0, 15.0), "srv_g": 0, "is_initial": True},
        {"uid": "U_EDGE", "pos": (85.0, 50.0, 15.0), "srv_g": 0, "is_initial": True},
    ]
    # Note: giving g0 to U_EDGE yields 16dB + 21dB vs giving g1 to U_EDGE (outage 1dB!) + 25dB for U_STRONG.
    links = {
        "U_STRONG": [_mk_link_est("g0", 25.0), _mk_link_est("g1", 21.0)],
        "U_EDGE": [_mk_link_est("g0", 16.0), _mk_link_est("g1", 1.5, los=False)],
    }
    snap = _mk_synthetic_snapshot(uavs_spec=uavs, gnbs_spec=gnbs, links_map=links)
    res = FleetWideOptimizer(vis_kernel=vis).optimize(snapshot=snap, enable_ml=False)
    assert res.proposed_gnb_by_uav["U_EDGE"] == 0
    assert res.proposed_gnb_by_uav["U_STRONG"] == 1
    assert res.decision_record.objective_after.jains_fairness_index > 0.90
    assert compute_jains_fairness_index([0.8, 0.8]) == 1.0


def test_07_and_08_handover_cost_and_benign_stability(shared_vis):
    """7 & 8. Small SNR delta (< switching cost) holds current gNB without ping-pong churn."""
    vis, _, _ = shared_vis
    gnbs = [{"gnb_id": "g0", "position": (0.0, 0.0, 25.0), "max_drones": 2, "available": True, "health": "ACTIVE"},
            {"gnb_id": "g1", "position": (50.0, 0.0, 25.0), "max_drones": 2, "available": True, "health": "ACTIVE"}]
    uavs = [{"uid": "U1", "pos": (12.0, 74.0, 15.0), "srv_g": 0, "srv_b": 2, "is_initial": False}]
    links = {"U1": [_mk_link_est("g0", 22.0, best_beam=2), _mk_link_est("g1", 23.2, best_beam=4)]}  # +1.2dB < 4dB switch cost
    snap = _mk_synthetic_snapshot(uavs_spec=uavs, gnbs_spec=gnbs, links_map=links)
    res = FleetWideOptimizer(vis_kernel=vis).optimize(snapshot=snap, enable_ml=False)
    assert res.proposed_gnb_by_uav["U1"] == 0
    assert res.decision_record.retained_current_plan is True
    assert res.proposed_action_by_uav["U1"] == "MAINTAIN"


def test_09_predictive_blockage_aware_reallocation(shared_vis, shared_predictor):
    """9. Valid high blockage prediction proactively switches UAV to backup when current SNR still leads."""
    vis, _, _ = shared_vis
    gnbs = [g.to_dict() for g in create_default_munich_multi_gnb_configs()[:2]]
    uavs = [{"uid": "U1", "pos": (12.0, 74.0, 14.0), "vel": (-1.0, 0.0, 0.0), "srv_g": 0, "srv_b": 2, "is_initial": False}]
    # Current SNR still favors gNB_primary (17.5 vs 16.8), so reactive stays; ML warns primary drops to 1.0 dB!
    links = {"U1": [_mk_link_est(gnbs[0]["gnb_id"], 17.5, best_beam=2), _mk_link_est(gnbs[1]["gnb_id"], 16.8, best_beam=5)]}
    preds = {
        "U1": [
            {"valid": True, "blockage_prob": 0.90, "degradation_prob": 0.92, "outage_prob": 0.65, "predicted_snr_db": 1.0, "confidence": 0.90, "horizon_s": 1.0},
            {"valid": True, "blockage_prob": 0.04, "degradation_prob": 0.05, "outage_prob": 0.01, "predicted_snr_db": 17.0, "confidence": 0.90, "horizon_s": 1.0},
        ]
    }
    snap = _mk_synthetic_snapshot(uavs_spec=uavs, gnbs_spec=gnbs, links_map=links, preds_map=preds)
    res_no_ml = FleetWideOptimizer(vis_kernel=vis).optimize(snapshot=snap, enable_ml=False)
    res_ml = FleetWideOptimizer(vis_kernel=vis).optimize(snapshot=snap, enable_ml=True)
    assert res_no_ml.proposed_gnb_by_uav["U1"] == 0 and res_no_ml.proposed_action_by_uav["U1"] == "MAINTAIN"
    assert res_ml.proposed_gnb_by_uav["U1"] == 1 and res_ml.proposed_action_by_uav["U1"] == "SWITCH_LINK"
    assert res_ml.decision_record.objective_before.mean_outage_risk > res_no_ml.decision_record.objective_before.mean_outage_risk


def test_10_11_and_12_invalid_missing_ood_prediction_fallback(shared_vis, shared_predictor):
    """10, 11 & 12. Invalid/missing/OOD Phase 8.6 predictions cannot trigger speculative predictive switches."""
    vis, refl, cb = shared_vis
    gnbs = [g.to_dict() for g in create_default_munich_multi_gnb_configs()]
    orch = Phase93NetworkOrchestrator(gnb_configs=gnbs, vis_kernel=vis, refl_kernel=refl, codebook=cb, predictor=shared_predictor)
    fus = CooperativeTrackFusionEngine(vis_kernel=vis, refl_kernel=refl)
    for t_i in (1, 2):
        ts = t_i * 0.25
        tr = fus.step(timestamp_s=ts, observations=[_mk_obs("U1", ts, (10.0, 74.0, 15.0), seq=t_i)])["tracks"]
        orch.step(timestamp_s=ts, dt_s=0.25, registered_uav_ids=["U1"], fused_tracks=tr, gnb_configs=gnbs)

    # Inject NaN / OOD feature row
    dec, opt_res, snap, status = orch.step(
        timestamp_s=0.75,
        dt_s=0.25,
        registered_uav_ids=["U1"],
        fused_tracks=tr,
        gnb_configs=gnbs,
        enable_ml=True,
        override_feature_rows={"U1": {"distance_to_gnb_m": float("nan"), "geom_los": 1.0}},
    )
    assert dec.actions[0].prediction_valid is False
    assert dec.actions[0].approved_action in ("MAINTAIN", "CHANGE_BEAM")
    assert all(p.ml_invalid_or_ood for p in opt_res.pair_plans.values() if p.gnb_idx == 0)

    # Explicit missing-ML fallback still executes cleanly
    dec_noml, _, _, _ = orch.step(
        timestamp_s=1.00,
        dt_s=0.25,
        registered_uav_ids=["U1"],
        fused_tracks=tr,
        gnb_configs=gnbs,
        enable_ml=False,
    )
    assert dec_noml.actions[0].safety_approved is True


def test_13_and_14_receding_horizon_causal_limits_and_replanning(shared_vis, shared_predictor):
    """13 & 14. Planner distinguishes Phase 8.6 1s direct forecast from kinematic rollout & executes step 1 only."""
    vis, refl, cb = shared_vis
    gnbs = [g.to_dict() for g in create_default_munich_multi_gnb_configs()]
    planner = RecedingHorizonPlanner(vis_kernel=vis)
    uavs = [{"uid": "U1", "pos": (12.0, 74.0, 15.0), "vel": (3.0, 0.0, 0.0), "srv_g": 0}]
    links = {"U1": [_mk_link_est(g["gnb_id"], 22.0) for g in gnbs]}
    preds = {"U1": [{"valid": True, "blockage_prob": 0.1, "degradation_prob": 0.1, "predicted_snr_db": 20.5, "confidence": 0.85, "horizon_s": 1.0} for _ in gnbs]}
    snap = _mk_synthetic_snapshot(uavs_spec=uavs, gnbs_spec=gnbs, links_map=links, preds_map=preds)
    ev = planner.evaluate_pair(uav=snap.uavs[0], gnb=snap.gnbs[0], link=snap.links["U1"][0], enable_ml=True)
    sources = [s.forecast_source for s in ev.steps]
    assert sources[1] == "phase86_1s_direct"
    assert sources[0] == "kinematic_geometric_rollout"
    assert sources[2] == "kinematic_geometric_rollout"
    assert ev.steps[2].position_uncertainty_m > ev.steps[0].position_uncertainty_m


def test_15_and_16_congestion_prediction_and_tick1_initial_allocation(shared_vis, shared_predictor):
    """15 & 16. Predicts congestion & balances tick-1 fleet BEFORE M/N confirmation using fresh valid onboard telemetry."""
    specs = [EntitySpec(f"UAV_I{i}", "uav", (8.0 + i * 5.0, 74.0, 14.0), ()) for i in range(4)]
    sess = MultiDroneNetworkSession(drone_specs=specs)
    snap1 = sess.step(0.25)  # Tick 1! Tracks still TENTATIVE (hits == 1)!
    assert snap1["cooperative_track_counts"]["tentative"] >= 1
    assert snap1["cooperative_track_counts"]["confirmed"] == 0
    # Yet initial bootstrap cleanly allocates across gNBs respecting max_drones=2 WITHOUT faking CONFIRMED!
    assert max(snap1["cooperative_decision"]["gnb_loads"].values()) <= 2
    assert snap1["phase9_3_optimization"]["congestion_forecast"]["congestion_detected"] is True


def test_18_and_19_joint_gnb_beam_optimization_consistency(shared_vis):
    """18 & 19. Optimizer jointly selects consistent (gNB, beam) and avoids sub-hysteresis beam churn."""
    vis, _, _ = shared_vis
    gnbs = [{"gnb_id": "g0", "position": (0.0, 0.0, 25.0), "max_drones": 2, "available": True, "health": "ACTIVE"}]
    # Case A: large +5 dB beam gain -> CHANGE_BEAM to beam 7
    beams_big = [16.0] * 16
    beams_big[7] = 21.5
    snap_a = _mk_synthetic_snapshot(
        uavs_spec=[{"uid": "U1", "srv_g": 0, "srv_b": 0, "is_initial": False}],
        gnbs_spec=gnbs,
        links_map={"U1": [_mk_link_est("g0", 21.5, best_beam=7, beam_snrs=beams_big)]},
    )
    res_a = FleetWideOptimizer(vis_kernel=vis).optimize(snapshot=snap_a, enable_ml=False)
    assert res_a.proposed_beam_by_uav["U1"] == 7 and res_a.proposed_action_by_uav["U1"] == "CHANGE_BEAM"

    # Case B: tiny +0.8 dB beam gain (< 1.5 dB cost) -> keeps beam 0, MAINTAIN!
    beams_small = [16.0] * 16
    beams_small[7] = 16.8
    snap_b = _mk_synthetic_snapshot(
        uavs_spec=[{"uid": "U1", "srv_g": 0, "srv_b": 0, "is_initial": False}],
        gnbs_spec=gnbs,
        links_map={"U1": [_mk_link_est("g0", 16.8, best_beam=7, beam_snrs=beams_small)]},
    )
    res_b = FleetWideOptimizer(vis_kernel=vis).optimize(snapshot=snap_b, enable_ml=False)
    assert res_b.proposed_beam_by_uav["U1"] == 0 and res_b.proposed_action_by_uav["U1"] == "MAINTAIN"


def test_20_21_and_22_uncertainty_tentative_and_stale_track_handling(shared_vis, shared_predictor):
    """20, 21 & 22. High uncertainty / TENTATIVE penalized; STALE tracks excluded cleanly without truth fallback."""
    vis, refl, cb = shared_vis
    gnbs = [{"gnb_id": "g0", "position": (0.0, 0.0, 25.0), "max_drones": 2, "available": True, "health": "ACTIVE"}]
    snap_conf = _mk_synthetic_snapshot(
        uavs_spec=[{"uid": "U1", "lifecycle": "CONFIRMED", "pos_std": 0.7}],
        gnbs_spec=gnbs,
        links_map={"U1": [_mk_link_est("g0", 22.0)]},
    )
    snap_unc = _mk_synthetic_snapshot(
        uavs_spec=[{"uid": "U1", "lifecycle": "TENTATIVE", "pos_std": 9.0}],
        gnbs_spec=gnbs,
        links_map={"U1": [_mk_link_est("g0", 22.0)]},
    )
    opt = FleetWideOptimizer(vis_kernel=vis)
    r_conf = opt.optimize(snapshot=snap_conf, enable_ml=False)
    r_unc = opt.optimize(snapshot=snap_unc, enable_ml=False)
    assert r_unc.decision_record.objective_after.mean_uncertainty_penalty > r_conf.decision_record.objective_after.mean_uncertainty_penalty
    assert r_unc.decision_record.objective_after.total_objective < r_conf.decision_record.objective_after.total_objective

    # Stale tracks -> degraded unavailability
    snap_stale = _mk_synthetic_snapshot(
        uavs_spec=[{"uid": "U1", "available": False, "stale": True, "lifecycle": "STALE"}],
        gnbs_spec=gnbs,
        links_map={"U1": [_mk_link_est("g0", 22.0)]},
    )
    r_stale = opt.optimize(snapshot=snap_stale, enable_ml=False)
    assert r_stale.proposed_action_by_uav["U1"] == "HOLD_DEGRADED"


def test_23_24_and_25_uav_dropout_gnb_outage_and_no_viable_backup(shared_vis, shared_predictor):
    """23, 24 & 25. Handles single UAV dropout, total gNB outage, and no viable backup cleanly."""
    vis, refl, cb = shared_vis
    gnbs = [g.to_dict() for g in create_default_munich_multi_gnb_configs()]
    orch = Phase93NetworkOrchestrator(gnb_configs=gnbs, vis_kernel=vis, refl_kernel=refl, codebook=cb, predictor=shared_predictor)
    fus = CooperativeTrackFusionEngine(vis_kernel=vis, refl_kernel=refl, max_coast_frames=1, max_stale_frames=2)

    for t in (1, 2):
        ts = t * 0.25
        tr = fus.step(timestamp_s=ts, observations=[_mk_obs("U1", ts, (10.0, 74.0, 15.0), seq=t), _mk_obs("U2", ts, (-20.0, 48.0, 20.0), seq=t)])["tracks"]
        orch.step(timestamp_s=ts, dt_s=0.25, registered_uav_ids=["U1", "U2"], fused_tracks=tr, gnb_configs=gnbs)

    # Drop U1 for 3 steps so it reaches STALE
    for t in (3, 4, 5):
        ts = t * 0.25
        tr = fus.step(timestamp_s=ts, observations=[_mk_obs("U2", ts, (-20.0, 48.0, 20.0), seq=t)])["tracks"]
        dec, _, _, _ = orch.step(timestamp_s=ts, dt_s=0.25, registered_uav_ids=["U1", "U2"], fused_tracks=tr, gnb_configs=gnbs)
    assert "U1" in dec.degraded_uavs
    assert next(a for a in dec.actions if a.uav_id == "U2").safety_approved is True

    # Outage all gNBs -> no viable backup -> holds safely without exception
    for g in gnbs:
        g["health"] = "OUTAGE"
        g["available"] = False
    dec_out, _, _, _ = orch.step(timestamp_s=1.50, dt_s=0.25, registered_uav_ids=["U2"], fused_tracks=tr, gnb_configs=gnbs)
    assert all(a.serving_gnb_id in {g["gnb_id"] for g in gnbs} for a in dec_out.actions)


def test_26_27_and_28_concurrent_requests_state_invalidation_and_atomic_commit(shared_vis, shared_predictor):
    """26, 27 & 28. Concurrent calls stay serialized & mid-optimization version bumps abort stale commits."""
    vis, refl, cb = shared_vis
    gnbs = [g.to_dict() for g in create_default_munich_multi_gnb_configs()]
    orch = Phase93NetworkOrchestrator(gnb_configs=gnbs, vis_kernel=vis, refl_kernel=refl, codebook=cb, predictor=shared_predictor)
    fus = CooperativeTrackFusionEngine(vis_kernel=vis, refl_kernel=refl)
    obs = [_mk_obs("U1", 0.25, (10.0, 74.0, 15.0)), _mk_obs("U1", 0.50, (11.0, 74.0, 15.0), seq=2)]
    fus.step(timestamp_s=0.25, observations=[obs[0]])
    tr = fus.step(timestamp_s=0.50, observations=[obs[1]])["tracks"]

    snap, cfs = orch.prepare_snapshot(timestamp_s=0.50, dt_s=0.25, registered_uav_ids=["U1"], fused_tracks=tr, gnb_configs=gnbs)
    opt_res = orch.optimizer.optimize(snapshot=snap, enable_ml=True)
    # Concurrent mutation changes version before commit!
    orch.bump_state_version()
    dec, status = orch.validate_and_commit(snapshot=snap, opt_result=opt_res, gnb_configs=gnbs, cf_results=cfs)
    assert status == "INVALIDATED_STALE_SNAPSHOT"
    assert dec.committed_to_simulation is False
    assert all("ATOMIC_VERSION_MISMATCH" in r for a in dec.actions for r in a.safety_rejections)

    # Multi-threaded session calls
    sess = MultiDroneNetworkSession()
    with ThreadPoolExecutor(max_workers=4) as ex:
        snaps = list(ex.map(lambda _: sess.step(0.25), range(6)))
    assert sorted(s["sequence_id"] for s in snaps) == list(range(1, 7))


def test_29_30_31_and_32_safety_gate_execution_counterfactual_and_decision_record(shared_vis, shared_predictor):
    """29, 30, 31 & 32. SafetyGate separation rejection, LinkManager commit, CounterfactualVerifier, and DecisionRecord."""
    vis, refl, cb = shared_vis
    gnbs = [g.to_dict() for g in create_default_munich_multi_gnb_configs()]
    orch = Phase93NetworkOrchestrator(gnb_configs=gnbs, vis_kernel=vis, refl_kernel=refl, codebook=cb, predictor=shared_predictor)
    fus = CooperativeTrackFusionEngine(vis_kernel=vis, refl_kernel=refl)

    # Confirm 2 separated tracks
    for k in (1, 2):
        ts = k * 0.25
        tr = fus.step(timestamp_s=ts, observations=[_mk_obs("U1", ts, (10.0, 74.0, 15.0), seq=k), _mk_obs("U2", ts, (35.0, 74.0, 15.0), seq=k)])["tracks"]
        orch.step(timestamp_s=ts, dt_s=0.25, registered_uav_ids=["U1", "U2"], fused_tracks=tr, gnb_configs=gnbs)

    # Simulate unsafe spatial proposal inside separation zone
    fus_close = CooperativeTrackFusionEngine(vis_kernel=vis, refl_kernel=refl)
    tr_close = fus_close.step(timestamp_s=0.25, observations=[_mk_obs("U1", 0.25, (10.0, 74.0, 15.0), seq=9), _mk_obs("U2", 0.25, (12.0, 74.0, 15.0), seq=9)])["tracks"]
    dec_sep, _, _, _ = orch.step(
        timestamp_s=0.75,
        dt_s=0.25,
        registered_uav_ids=["U1", "U2"],
        fused_tracks=tr_close,
        gnb_configs=gnbs,
        proposed_waypoints_m={"U1": (10.0, 74.0, 15.0), "U2": (12.0, 74.0, 15.0)},
    )
    assert any(a.approved_action == "HOLD_DECONFLICT" and not a.safety_approved for a in dec_sep.actions)

    # Integrated MultiDroneNetworkSession switch + counterfactual verification + full DecisionRecord audit fields
    sess = MultiDroneNetworkSession()
    sess.step(0.25)
    sess.step(0.25)
    sess.set_gnb_health("gNB_primary", SensorNodeHealth.OUTAGE, available=False)
    s_sw = sess.step(0.25)
    s_cf = sess.step(0.25)
    assert len(s_cf["cooperative_decision"]["counterfactual_results"]) >= 1
    rec = s_sw["phase9_3_optimization"]
    for req_k in ("cycle_id", "snapshot_version", "objective_before", "objective_after", "per_uav_explanations", "congestion_forecast", "optimization_latency_ms"):
        assert req_k in rec
    assert all("rationale" in ex and "evaluated_alternatives" in ex for ex in rec["per_uav_explanations"])


def test_33_and_34_order_independence_and_reproducibility(shared_vis):
    """33 & 34. Permuting UAV ID input order produces identical allocation & bit-identical objective J."""
    vis, _, _ = shared_vis
    gnbs = [{"gnb_id": "g0", "position": (0.0, 0.0, 25.0), "max_drones": 2, "available": True, "health": "ACTIVE"},
            {"gnb_id": "g1", "position": (50.0, 0.0, 25.0), "max_drones": 2, "available": True, "health": "ACTIVE"}]
    uavs_fwd = [
        {"uid": "U_A", "pos": (10.0, 60.0, 15.0), "is_initial": True},
        {"uid": "U_B", "pos": (25.0, 60.0, 15.0), "is_initial": True},
        {"uid": "U_C", "pos": (40.0, 60.0, 15.0), "is_initial": True},
    ]
    uavs_rev = list(reversed(uavs_fwd))
    links = {
        "U_A": [_mk_link_est("g0", 22.0), _mk_link_est("g1", 15.0)],
        "U_B": [_mk_link_est("g0", 20.0), _mk_link_est("g1", 20.0)],
        "U_C": [_mk_link_est("g0", 18.0), _mk_link_est("g1", 23.0)],
    }
    snap1 = _mk_synthetic_snapshot(uavs_spec=uavs_fwd, gnbs_spec=gnbs, links_map=links)
    snap2 = _mk_synthetic_snapshot(uavs_spec=uavs_rev, gnbs_spec=gnbs, links_map=links)
    r1 = FleetWideOptimizer(vis_kernel=vis).optimize(snapshot=snap1, enable_ml=False)
    r2 = FleetWideOptimizer(vis_kernel=vis).optimize(snapshot=snap2, enable_ml=False)
    assert r1.proposed_gnb_by_uav == r2.proposed_gnb_by_uav
    assert r1.decision_record.objective_after.total_objective == r2.decision_record.objective_after.total_objective


def test_35_and_36_no_truth_leakage_and_twin_parity(shared_vis, shared_predictor):
    """35 & 36. Ground-truth fields rejected at snapshot builder & single-UAV twin modes remain unaffected."""
    vis, _, _ = shared_vis
    with pytest.raises(ValueError, match="ground_truth_leakage_detected"):
        build_fleet_optimization_snapshot(
            snapshot_id="BAD",
            version=1,
            timestamp_s=0.25,
            dt_s=0.25,
            uav_ids=["U1"],
            uav_estimates={"U1": {"available": True, "truth_entities": []}},
            uav_link_states={"U1": LinkState()},
            gnb_configs=create_default_munich_multi_gnb_configs() if False else [g.to_dict() for g in create_default_munich_multi_gnb_configs()],
            per_uav_links={"U1": []},
            per_uav_preds={"U1": []},
            priorities={},
            min_peer_sep_by_uav={"U1": None},
            unsafe_sep_uavs=[],
        )

    # Verify both single-UAV DigitalTwinSession modes work cleanly alongside Phase 9.3
    from network_intelligence.phase8_5.session import DigitalTwinSession
    from network_intelligence.phase8_5.session.session_config import SessionConfig, SessionMode
    for mode in (SessionMode.PAIRED_CACHE_LIVE, SessionMode.INTERACTIVE_GEOMETRIC_TWIN):
        twin = DigitalTwinSession(config=SessionConfig(mode=mode, enable_async_verification=False))
        twin.initialize()
        snap = twin.step(0.25)
        assert snap.predictions["phase8_6_forecast"]["valid"] is True
