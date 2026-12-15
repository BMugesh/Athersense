"""Phase 9.3 Comparative Policy & Multi-Scale Fleet Optimization Benchmark.

Evaluates all 6 required policies on identical seeds, initial states, and observations:
1. INDEPENDENT_REACTIVE
2. INDEPENDENT_PREDICTIVE
3. COOPERATIVE_NO_ML
4. COOPERATIVE_PHASE86_ML
5. FLEET_WIDE_OPTIMIZATION_REACTIVE
6. FLEET_WIDE_OPTIMIZATION_PREDICTIVE

Also evaluates fleet scaling across N = 2, 3, 4, 6, 8, 10 UAVs and diverse operational scenarios.
Simulation ground truth remains strictly isolated to evaluation metrics.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
import time
import tracemalloc
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

from controller.beam_manager import BeamCodebook
from network_intelligence.phase8_5.geometry import GeometricVisibilityKernel, ReflectionKernel
from network_intelligence.phase8_5.session.entity_controller import InteractiveEntityController
from network_intelligence.phase8_5.session.session_config import EntitySpec, WaypointNode
from network_intelligence.phase8_6.predictive_models import CausalPropagationPredictor
from network_intelligence.phase8_8.multi_drone_network import (
    NetworkGnbConfig,
    create_default_munich_multi_gnb_configs,
)
from network_intelligence.phase8_8.multi_node_isac import (
    CovarianceAwareMultiNodeFusion,
    SensorNodeHealth,
)
from network_intelligence.phase9_2.cooperative_coordinator import CooperativeNetworkCoordinator
from network_intelligence.phase9_2.cooperative_fusion import CooperativeTrackFusionEngine
from network_intelligence.phase9_2.evaluation_harness import evaluate_fusion_and_network_against_truth
from network_intelligence.phase9_2.sensor_to_track import SensorToTrackPipeline
from network_intelligence.phase9_3.objective import compute_jains_fairness_index, snr_to_normalized_utility
from network_intelligence.phase9_3.orchestrator import Phase93NetworkOrchestrator

PROJECT_ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = PROJECT_ROOT / "simulation" / "outputs" / "phase9_3"


def _build_uav_specs(fleet_size: int) -> List[EntitySpec]:
    """Deterministic urban flight paths crossing plaza LoS, shadow edges, and corridors."""
    pool = [
        EntitySpec("UAV_01", "uav", (12.0, 74.0, 11.0), (WaypointNode((-28.0, 62.0, 11.0), 4.0, "linear", "w1"), WaypointNode((28.0, 84.0, 15.0), 4.0, "linear", "w2"))),
        EntitySpec("UAV_02", "uav", (-28.0, 48.0, 21.0), (WaypointNode((38.0, 62.0, 21.0), 4.5, "linear", "e1"), WaypointNode((18.0, 96.0, 19.0), 3.5, "linear", "n1"))),
        EntitySpec("UAV_03", "uav", (42.0, 90.0, 16.0), (WaypointNode((4.0, 52.0, 17.0), 4.5, "linear", "d1"), WaypointNode((-24.0, 86.0, 15.0), 3.5, "linear", "h1"))),
        EntitySpec("UAV_04", "uav", (4.0, 82.0, 14.0), (WaypointNode((50.0, 70.0, 14.0), 4.0, "linear", "e2"), WaypointNode((8.0, 48.0, 14.0), 4.0, "linear", "s2"))),
        EntitySpec("UAV_05", "uav", (-18.0, 92.0, 18.0), (WaypointNode((26.0, 58.0, 15.0), 4.5, "linear", "c1"), WaypointNode((-12.0, 72.0, 18.0), 3.5, "linear", "b1"))),
        EntitySpec("UAV_06", "uav", (28.0, 52.0, 12.0), (WaypointNode((-10.0, 86.0, 14.0), 4.0, "linear", "nw"), WaypointNode((36.0, 84.0, 16.0), 4.0, "linear", "ne"))),
        EntitySpec("UAV_07", "uav", (18.0, 66.0, 13.0), (WaypointNode((-16.0, 56.0, 13.0), 4.0, "linear", "sw"), WaypointNode((24.0, 78.0, 14.0), 4.0, "linear", "pl"))),
        EntitySpec("UAV_08", "uav", (-10.0, 54.0, 16.0), (WaypointNode((34.0, 78.0, 16.0), 4.5, "linear", "ne2"), WaypointNode((6.0, 88.0, 16.0), 3.5, "linear", "n2"))),
        EntitySpec("UAV_09", "uav", (34.0, 74.0, 19.0), (WaypointNode((-8.0, 78.0, 17.0), 4.0, "linear", "w3"), WaypointNode((30.0, 60.0, 18.0), 4.0, "linear", "e3"))),
        EntitySpec("UAV_10", "uav", (2.0, 62.0, 15.0), (WaypointNode((44.0, 82.0, 15.0), 4.5, "linear", "e4"), WaypointNode((14.0, 70.0, 15.0), 3.5, "linear", "pl2"))),
    ]
    return pool[:fleet_size]


def _build_gnbs(fleet_size: int) -> List[Dict[str, Any]]:
    base = [g.to_dict() for g in create_default_munich_multi_gnb_configs()]
    if fleet_size <= 6:
        return base
    # Add 2 metropolitan sector towers for N=8, 10 scaling tests so max_drones=2 per gNB scales cleanly (cap=10)
    extra = [
        NetworkGnbConfig("gNB_north", (14.0, 118.0, 30.0), (14.0, 74.0, 14.0), tx_power_dbm=30.0, max_drones=2).to_dict(),
        NetworkGnbConfig("gNB_west", (-54.0, 74.0, 30.0), (10.0, 74.0, 14.0), tx_power_dbm=30.0, max_drones=2).to_dict(),
    ]
    return base + extra


def run_policy_episode(
    *,
    policy: str,
    fleet_size: int,
    seed: int,
    scenario: str = "mixed_urban",
    steps: int = 20,
    dt_s: float = 0.25,
    vis: GeometricVisibilityKernel,
    refl: ReflectionKernel,
    codebook: BeamCodebook,
    predictor: CausalPropagationPredictor,
) -> Dict[str, Any]:
    rng = np.random.default_rng(int(seed))
    if scenario == "healthy_plaza":
        specs = [
            EntitySpec(f"UAV_{i+1:02d}", "uav", (8.0 + (i % 3) * 8.0, 72.0 + (i // 3) * 6.0, 15.0 + i * 2.0), ())
            for i in range(fleet_size)
        ]
    else:
        specs = _build_uav_specs(fleet_size)
    gnbs = _build_gnbs(fleet_size)
    ctrl = InteractiveEntityController(specs)
    isac = CovarianceAwareMultiNodeFusion(vis, refl)
    pipe = SensorToTrackPipeline()
    fusion = CooperativeTrackFusionEngine(vis_kernel=vis, refl_kernel=refl)

    is_opt = policy.startswith("FLEET_WIDE_OPTIMIZATION")
    enable_ml = ("PREDICTIVE" in policy) or ("PHASE86_ML" in policy)
    cooperative = ("COOPERATIVE" in policy) or is_opt

    if is_opt:
        orch = Phase93NetworkOrchestrator(
            gnb_configs=gnbs, vis_kernel=vis, refl_kernel=refl, codebook=codebook, predictor=predictor, ml_top_k_gnbs=2
        )
        coord = None
    else:
        orch = None
        coord = CooperativeNetworkCoordinator(
            gnb_configs=gnbs, vis_kernel=vis, refl_kernel=refl, codebook=codebook, predictor=predictor
        )

    reg_ids = [s.entity_id for s in specs]
    sensor_pos = {g["gnb_id"]: tuple(float(x) for x in g["position"]) for g in gnbs}

    all_uav_snrs: List[float] = []
    worst_per_tick_snrs: List[float] = []
    jains_per_tick: List[float] = []
    cap_violations = 0
    conflicts_resolved = 0
    handovers = 0
    unnecessary_handovers = 0
    beam_switches = 0
    outage_entity_ticks = 0
    opt_latencies: List[float] = []
    tick_latencies: List[float] = []
    obj_values: List[float] = []
    pre_event_switches = 0
    recovery_latencies: List[int] = []

    prev_gnb: Dict[str, str] = {}
    prev_beam: Dict[str, int] = {}
    prev_matches: Dict[str, str] = {}
    outage_start_tick: Optional[int] = None

    for tick in range(1, steps + 1):
        t0 = time.perf_counter()
        ts = round(tick * dt_s, 4)

        # Scenario events (applied symmetrically across every policy)
        if scenario == "alt_gnb_failure":
            if tick == 7:
                gnbs[0]["health"] = "OUTAGE"
                gnbs[0]["available"] = False
                outage_start_tick = tick
                if orch:
                    orch.bump_state_version()
            elif tick == 13:
                gnbs[0]["health"] = "ONLINE"
                gnbs[0]["available"] = True
                if orch:
                    orch.bump_state_version()

        truth_objs = ctrl.step_all(dt_s)
        truth_dicts = [s.to_dict() for s in truth_objs]
        raw_isac = isac.generate_sensor_observations(
            timestamp_s=ts,
            truth_entities=truth_dicts,
            sensor_nodes=gnbs,
            rng_seed=int(seed) * 1000 + tick,
            include_clutter_ghost=(tick % 5 == 0),
        )
        drop_ids = {"UAV_01"} if (scenario == "sensor_dropout" and 8 <= tick <= 13) else set()
        if drop_ids:
            p_drop = np.asarray(next(t["position"] for t in truth_dicts if t["entity_id"] == "UAV_01"))
            raw_isac = [o for o in raw_isac if float(np.linalg.norm(np.asarray(o.measured_pos_m) - p_drop)) > 6.0]

        uav_obs = pipe.generate_uav_onboard_observations(
            timestamp_s=ts, uav_states=truth_dicts, vis_kernel=vis, gnbs=gnbs, rng=rng, dropout_uav_ids=drop_ids, observation_seq=tick
        )
        batch = pipe.ingest_batch([pipe.from_multi_node_observation(r) for r in raw_isac] + list(uav_obs), current_time_s=ts)
        tracks = fusion.step(timestamp_s=ts, observations=batch.accepted, sensor_positions=sensor_pos)["tracks"]

        if is_opt and orch is not None:
            dec, opt_res, _, _ = orch.step(
                timestamp_s=ts, dt_s=dt_s, registered_uav_ids=reg_ids, fused_tracks=tracks, gnb_configs=gnbs, recent_uav_observations=batch.accepted, enable_ml=enable_ml
            )
            opt_latencies.append(opt_res.decision_record.optimization_latency_ms)
            obj_values.append(opt_res.decision_record.objective_after.total_objective)
            cap_violations += opt_res.decision_record.objective_after.capacity_violations
        else:
            assert coord is not None
            dec = coord.step(
                timestamp_s=ts, dt_s=dt_s, registered_uav_ids=reg_ids, fused_tracks=tracks, gnb_configs=gnbs, recent_uav_observations=batch.accepted, enable_ml=enable_ml, cooperative=cooperative
            )
            opt_latencies.append(dec.allocation_latency_ms)
            caps = {g["gnb_id"]: int(g.get("max_drones", 2)) for g in gnbs}
            cap_violations += sum(max(0, ld - caps.get(gid, 2)) for gid, ld in dec.gnb_loads.items())

        conflicts_resolved += dec.resource_conflicts_resolved
        for act in dec.actions:
            if act.uav_id in prev_gnb and prev_gnb[act.uav_id] != act.serving_gnb_id:
                handovers += 1
                if scenario == "healthy_plaza":
                    unnecessary_handovers += 1
                if act.predicted_blockage_prob is not None and act.predicted_blockage_prob >= 0.45:
                    pre_event_switches += 1
            if act.uav_id in prev_beam and prev_beam[act.uav_id] != act.serving_beam_idx and prev_gnb.get(act.uav_id) == act.serving_gnb_id:
                beam_switches += 1
            prev_gnb[act.uav_id] = act.serving_gnb_id
            prev_beam[act.uav_id] = act.serving_beam_idx

        op_map = {a.uav_id: a.serving_gnb_id for a in dec.actions}
        ev, prev_matches = evaluate_fusion_and_network_against_truth(
            timestamp_s=ts, truth_entities=truth_dicts, fused_tracks=tracks, operational_assignments=op_map, gnb_configs=gnbs, vis_kernel=vis, refl_kernel=refl, codebook=codebook, prev_entity_to_track=prev_matches
        )
        # Reconstruct per-UAV achieved SNRs from evaluation assignments (honest ground-truth eval)
        gnb_map = {g["gnb_id"]: g for g in gnbs}
        tick_snrs: List[float] = []
        for ent in truth_dicts:
            gid = op_map.get(ent["entity_id"])
            g_obj = gnb_map.get(gid) if gid else None
            if g_obj is None or not g_obj.get("available", True):
                tick_snrs.append(-30.0)
            else:
                from network_intelligence.phase8_5.propagation.geometric_link_estimator import estimate_geometric_link_for_gnb
                vr = vis.check_visibility(gid, g_obj["position"], ent["entity_id"], ent["position"])
                est = estimate_geometric_link_for_gnb(
                    gnb_id=gid, gnb_pos=g_obj["position"], gnb_look_at=g_obj.get("look_at", ent["position"]), tx_power_dbm=float(g_obj.get("tx_power_dbm", 30.0)), target_id=ent["entity_id"], target_pos=ent["position"], target_vel=ent.get("velocity", (0, 0, 0)), vis_res=vr, reflection_candidates=(), codebook=codebook, link_budget=orch.link_budget if orch else coord.safety_policy and __import__("simulation.simulation_config", fromlist=["LinkBudgetConfig"]).LinkBudgetConfig()
                )
                tick_snrs.append(float(est.estimated_best_beam_snr_db))
        all_uav_snrs.extend(tick_snrs)
        worst_per_tick_snrs.append(min(tick_snrs))
        jains_per_tick.append(compute_jains_fairness_index([snr_to_normalized_utility(s) for s in tick_snrs]))
        outage_entity_ticks += sum(1 for s in tick_snrs if s < 0.0)
        if outage_start_tick is not None and min(tick_snrs) >= 8.0:
            recovery_latencies.append(tick - outage_start_tick)
            outage_start_tick = None
        tick_latencies.append((time.perf_counter() - t0) * 1000.0)

    return {
        "policy": policy,
        "fleet_size": fleet_size,
        "seed": seed,
        "scenario": scenario,
        "mean_snr_db": round(float(np.mean(all_uav_snrs)), 3),
        "median_snr_db": round(float(np.median(all_uav_snrs)), 3),
        "min_snr_db": round(float(np.min(all_uav_snrs)), 3),
        "p10_snr_db": round(float(np.percentile(all_uav_snrs, 10)), 3),
        "worst_case_mean_snr_db": round(float(np.mean(worst_per_tick_snrs)), 3),
        "jains_fairness_mean": round(float(np.mean(jains_per_tick)), 4),
        "outage_entity_ticks": int(outage_entity_ticks),
        "capacity_violations": int(cap_violations),
        "conflicts_resolved": int(conflicts_resolved),
        "handovers": int(handovers),
        "unnecessary_handovers": int(unnecessary_handovers),
        "beam_switches": int(beam_switches),
        "pre_event_switches": int(pre_event_switches),
        "recovery_latency_ticks_mean": round(float(np.mean(recovery_latencies)), 2) if recovery_latencies else None,
        "mean_objective_j": round(float(np.mean(obj_values)), 4) if obj_values else None,
        "opt_latency_mean_ms": round(float(np.mean(opt_latencies)), 3),
        "opt_latency_p95_ms": round(float(np.percentile(opt_latencies, 95)), 3),
        "tick_latency_mean_ms": round(float(np.mean(tick_latencies)), 3),
        "tick_latency_p95_ms": round(float(np.percentile(tick_latencies, 95)), 3),
    }


def run_full_phase9_3_benchmarks() -> Dict[str, Any]:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    vis = GeometricVisibilityKernel()
    refl = ReflectionKernel(vis)
    codebook = BeamCodebook()
    predictor = CausalPropagationPredictor()

    policies = [
        "INDEPENDENT_REACTIVE",
        "INDEPENDENT_PREDICTIVE",
        "COOPERATIVE_NO_ML",
        "COOPERATIVE_PHASE86_ML",
        "FLEET_WIDE_OPTIMIZATION_REACTIVE",
        "FLEET_WIDE_OPTIMIZATION_PREDICTIVE",
    ]
    fleet_sizes_comp = [2, 3, 4, 6]
    seeds = [101, 202]
    scenarios = ["mixed_urban", "alt_gnb_failure", "sensor_dropout", "healthy_plaza"]

    raw_episodes: List[Dict[str, Any]] = []
    for n in fleet_sizes_comp:
        for sc in scenarios:
            for sd in seeds:
                for pol in policies:
                    raw_episodes.append(
                        run_policy_episode(
                            policy=pol, fleet_size=n, seed=sd, scenario=sc, steps=14, vis=vis, refl=refl, codebook=codebook, predictor=predictor
                        )
                    )
        print(f"Completed comparative fleet N={n}", flush=True)

    # Large-fleet scaling test (N = 2, 3, 4, 6, 8, 10) for Fleet-Wide Predictive Optimizer
    scaling_rows: List[Dict[str, Any]] = []
    for n in (2, 3, 4, 6, 8, 10):
        ep = run_policy_episode(
            policy="FLEET_WIDE_OPTIMIZATION_PREDICTIVE", fleet_size=n, seed=303, scenario="mixed_urban", steps=12, vis=vis, refl=refl, codebook=codebook, predictor=predictor
        )
        scaling_rows.append(ep)
        print(f"Completed scaling N={n}: tick_mean={ep['tick_latency_mean_ms']}ms, opt_mean={ep['opt_latency_mean_ms']}ms", flush=True)

    # Isolated incremental memory footprint over N=10
    tracemalloc.start()
    run_policy_episode(
        policy="FLEET_WIDE_OPTIMIZATION_PREDICTIVE", fleet_size=10, seed=999, scenario="mixed_urban", steps=4, vis=vis, refl=refl, codebook=codebook, predictor=predictor
    )
    _, peak_bytes = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    # Aggregate summary by policy
    policy_summary: List[Dict[str, Any]] = []
    for pol in policies:
        sub = [e for e in raw_episodes if e["policy"] == pol]
        policy_summary.append(
            {
                "policy": pol,
                "mean_snr_db": round(float(np.mean([e["mean_snr_db"] for e in sub])), 3),
                "min_snr_db_overall": round(float(np.min([e["min_snr_db"] for e in sub])), 3),
                "p10_snr_db_mean": round(float(np.mean([e["p10_snr_db"] for e in sub])), 3),
                "worst_case_mean_snr_db": round(float(np.mean([e["worst_case_mean_snr_db"] for e in sub])), 3),
                "jains_fairness_mean": round(float(np.mean([e["jains_fairness_mean"] for e in sub])), 4),
                "total_outage_entity_ticks": int(sum(e["outage_entity_ticks"] for e in sub)),
                "total_capacity_violations": int(sum(e["capacity_violations"] for e in sub)),
                "handovers_mean": round(float(np.mean([e["handovers"] for e in sub])), 2),
                "opt_latency_mean_ms": round(float(np.mean([e["opt_latency_mean_ms"] for e in sub])), 3),
                "tick_latency_mean_ms": round(float(np.mean([e["tick_latency_mean_ms"] for e in sub])), 3),
            }
        )

    payload = {
        "benchmark_version": "phase9_3_v1",
        "policies": policies,
        "comparative_fleet_sizes": fleet_sizes_comp,
        "scaling_fleet_sizes": [2, 3, 4, 6, 8, 10],
        "seeds": seeds,
        "scenarios": scenarios,
        "peak_memory_mb_n10": round(peak_bytes / (1024 * 1024), 3),
        "policy_summary": policy_summary,
        "scaling_summary": scaling_rows,
        "episodes": raw_episodes,
    }
    out_path = OUT_DIR / "phase9_3_benchmark_results.json"
    out_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return payload


if __name__ == "__main__":
    res = run_full_phase9_3_benchmarks()
    print(f"Phase 9.3 benchmark saved. Peak N=10 mem: {res['peak_memory_mb_n10']} MB")
    for r in res["policy_summary"]:
        print(r)
