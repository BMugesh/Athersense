"""Phase 9.3.1 Multi-Fleet Scaling & Ablation Benchmark (Stages J & 12).

Compares across fleet sizes N = 2, 3, 4, 6, 8, 10 and identical seeds/scenarios:
1. ORIGINAL_SCALAR (Phase 9.3 baseline)
2. BATCHED_ONLY
3. CACHE_ONLY
4. SCHEDULER_ONLY
5. COMBINED_OPTIMIZED (Phase 9.3.1 full stack)

Measures BOTH complete simulation control tick (entity step + ISAC/UAV obs + fusion +
orchestrator) and orchestrator-only control latency separately so 4 Hz (<= 250 ms p95)
compliance is reported with zero ambiguity or workload alteration.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import time
import tracemalloc
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

from controller.beam_manager import BeamCodebook
from network_intelligence.phase8_5.geometry import GeometricVisibilityKernel, ReflectionKernel
from network_intelligence.phase8_5.propagation.geometric_link_estimator import estimate_geometric_link_for_gnb
from network_intelligence.phase8_5.session.entity_controller import InteractiveEntityController
from network_intelligence.phase8_6.predictive_models import CausalPropagationPredictor
from network_intelligence.phase8_8.multi_node_isac import CovarianceAwareMultiNodeFusion
from network_intelligence.phase9_2.cooperative_fusion import CooperativeTrackFusionEngine
from network_intelligence.phase9_2.sensor_to_track import SensorToTrackPipeline
from network_intelligence.phase9_3.objective import compute_jains_fairness_index, snr_to_normalized_utility
from network_intelligence.phase9_3.orchestrator import Phase93NetworkOrchestrator
from network_intelligence.phase9_3_1.accelerated_orchestrator import AcceleratedPhase93Orchestrator
from network_intelligence.phase9_3_1.telemetry import summarize_latencies
from simulation.phase9_3_benchmark import _build_gnbs, _build_uav_specs
from simulation.simulation_config import LinkBudgetConfig

PROJECT_ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = PROJECT_ROOT / "simulation" / "outputs" / "phase9_3_1"


def _make_orchestrator(
    config_name: str,
    *,
    gnbs: Sequence[Dict[str, Any]],
    vis: GeometricVisibilityKernel,
    refl: ReflectionKernel,
    codebook: BeamCodebook,
    predictor: CausalPropagationPredictor,
) -> Any:
    if config_name == "ORIGINAL_SCALAR":
        return Phase93NetworkOrchestrator(
            gnb_configs=gnbs, vis_kernel=vis, refl_kernel=refl, codebook=codebook, predictor=predictor, ml_top_k_gnbs=2
        )
    kw: Dict[str, Any] = dict(
        gnb_configs=gnbs, vis_kernel=vis, refl_kernel=refl, codebook=codebook, predictor=predictor, ml_top_k_gnbs=2
    )
    if config_name == "BATCHED_ONLY":
        kw.update(enable_batching=True, enable_cache=False, enable_scheduler=False, enable_fast_features=False)
    elif config_name == "CACHE_ONLY":
        kw.update(enable_batching=False, enable_cache=True, enable_scheduler=False, enable_fast_features=False)
    elif config_name == "SCHEDULER_ONLY":
        kw.update(enable_batching=False, enable_cache=False, enable_scheduler=True, enable_fast_features=False)
    elif config_name == "COMBINED_OPTIMIZED":
        kw.update(enable_batching=True, enable_cache=True, enable_scheduler=True, enable_fast_features=True)
    else:
        raise ValueError(f"Unknown ablation config: {config_name}")
    return AcceleratedPhase93Orchestrator(**kw)


def run_ablation_episode(
    *,
    config_name: str,
    fleet_size: int,
    seed: int,
    scenario: str,
    steps: int,
    dt_s: float,
    vis: GeometricVisibilityKernel,
    refl: ReflectionKernel,
    codebook: BeamCodebook,
    predictor: CausalPropagationPredictor,
    lb: LinkBudgetConfig,
) -> Dict[str, Any]:
    specs = _build_uav_specs(fleet_size)
    gnbs = _build_gnbs(fleet_size)
    ctrl = InteractiveEntityController(specs)
    isac = CovarianceAwareMultiNodeFusion(vis, refl)
    pipe = SensorToTrackPipeline()
    fus = CooperativeTrackFusionEngine(vis_kernel=vis, refl_kernel=refl)
    orch = _make_orchestrator(config_name, gnbs=gnbs, vis=vis, refl=refl, codebook=codebook, predictor=predictor)

    reg_ids = [s.entity_id for s in specs]
    s_pos = {g["gnb_id"]: tuple(float(x) for x in g["position"]) for g in gnbs}
    rng = np.random.default_rng(int(seed))

    orch_latencies: List[float] = []
    full_tick_latencies: List[float] = []
    pred_ms_list: List[float] = []
    feat_ms_list: List[float] = []
    solv_ms_list: List[float] = []
    pred_calls_list: List[int] = []
    batch_sizes: List[float] = []
    cache_hits = 0
    cache_misses = 0

    all_snrs: List[float] = []
    jains: List[float] = []
    cap_violations = 0
    handovers = 0
    outage_ticks = 0
    cf_gains: List[float] = []
    pred_valid_cnt = 0
    pred_total_cnt = 0

    prev_gnb: Dict[str, str] = {}

    # Timed warmup excluded only for tick 1? No — measure ALL steady + initial ticks honestly (2..steps vs all ticks noted)
    for tick in range(1, steps + 1):
        ts = round(tick * dt_s, 4)

        if scenario == "gnb_outage":
            if tick == 6:
                gnbs[0]["health"] = "OUTAGE"
                gnbs[0]["available"] = False
                orch.bump_state_version()
            elif tick == 11:
                gnbs[0]["health"] = "ONLINE"
                gnbs[0]["available"] = True
                orch.bump_state_version()

        t_full0 = time.perf_counter()
        td = [s.to_dict() for s in ctrl.step_all(dt_s)]
        raw = isac.generate_sensor_observations(
            timestamp_s=ts, truth_entities=td, sensor_nodes=gnbs, rng_seed=int(seed) * 1000 + tick
        )
        uobs = pipe.generate_uav_onboard_observations(
            timestamp_s=ts, uav_states=td, vis_kernel=vis, gnbs=gnbs, rng=rng, observation_seq=tick
        )
        batch = pipe.ingest_batch([pipe.from_multi_node_observation(r) for r in raw] + list(uobs), current_time_s=ts)
        tr = fus.step(timestamp_s=ts, observations=batch.accepted, sensor_positions=s_pos)["tracks"]

        t_orch0 = time.perf_counter()
        dec, opt_res, _, _ = orch.step(
            timestamp_s=ts,
            dt_s=dt_s,
            registered_uav_ids=reg_ids,
            fused_tracks=tr,
            gnb_configs=gnbs,
            recent_uav_observations=batch.accepted,
            enable_ml=True,
        )
        orch_ms = (time.perf_counter() - t_orch0) * 1000.0
        full_ms = (time.perf_counter() - t_full0) * 1000.0

        orch_latencies.append(orch_ms)
        full_tick_latencies.append(full_ms)

        tel = getattr(orch, "last_telemetry", None)
        if tel is not None:
            pred_ms_list.append(tel.prediction_ms)
            feat_ms_list.append(tel.feature_build_ms)
            solv_ms_list.append(tel.solver_ms)
            pred_calls_list.append(tel.prediction_calls)
            if tel.mean_batch_size > 0:
                batch_sizes.append(tel.mean_batch_size)
            cache_hits += tel.cache_hits
            cache_misses += tel.cache_misses
        else:
            solv_ms_list.append(opt_res.decision_record.optimization_latency_ms)
            pred_calls_list.append(min(2 * fleet_size, fleet_size * len([g for g in gnbs if g["available"]])))

        cap_violations += opt_res.decision_record.objective_after.capacity_violations
        for cf in dec.counterfactual_results:
            if cf.counterfactual_gain_db is not None:
                cf_gains.append(float(cf.counterfactual_gain_db))

        for act in dec.actions:
            pred_total_cnt += 1
            if act.prediction_valid:
                pred_valid_cnt += 1
            if act.uav_id in prev_gnb and prev_gnb[act.uav_id] != act.serving_gnb_id:
                handovers += 1
            prev_gnb[act.uav_id] = act.serving_gnb_id

        # Ground-truth read-only evaluation of network quality
        op_map = {a.uav_id: a.serving_gnb_id for a in dec.actions}
        gmap = {g["gnb_id"]: g for g in gnbs}
        t_snrs: List[float] = []
        for ent in td:
            gid = op_map.get(ent["entity_id"])
            gobj = gmap.get(gid) if gid else None
            if gobj is None or not gobj.get("available", True):
                t_snrs.append(-30.0)
            else:
                vr = vis.check_visibility(gid, gobj["position"], ent["entity_id"], ent["position"])
                est = estimate_geometric_link_for_gnb(
                    gnb_id=gid, gnb_pos=gobj["position"], gnb_look_at=gobj.get("look_at", ent["position"]),
                    tx_power_dbm=float(gobj.get("tx_power_dbm", 30.0)), target_id=ent["entity_id"],
                    target_pos=ent["position"], target_vel=ent.get("velocity", (0, 0, 0)),
                    vis_res=vr, reflection_candidates=(), codebook=codebook, link_budget=lb,
                )
                t_snrs.append(float(est.estimated_best_beam_snr_db))
        all_snrs.extend(t_snrs)
        jains.append(compute_jains_fairness_index([snr_to_normalized_utility(s) for s in t_snrs]))
        outage_ticks += sum(1 for s in t_snrs if s < 0.0)

    o_stats = summarize_latencies(orch_latencies)
    f_stats = summarize_latencies(full_tick_latencies)
    return {
        "config": config_name,
        "fleet_size": fleet_size,
        "seed": seed,
        "scenario": scenario,
        "orchestrator_latency": o_stats.to_dict(),
        "complete_tick_latency": f_stats.to_dict(),
        "prediction_ms_mean": round(float(np.mean(pred_ms_list)), 3) if pred_ms_list else None,
        "feature_build_ms_mean": round(float(np.mean(feat_ms_list)), 3) if feat_ms_list else None,
        "solver_ms_mean": round(float(np.mean(solv_ms_list)), 3) if solv_ms_list else None,
        "prediction_calls_mean": round(float(np.mean(pred_calls_list)), 2) if pred_calls_list else None,
        "mean_batch_size": round(float(np.mean(batch_sizes)), 2) if batch_sizes else 1.0,
        "cache_hit_rate": round(cache_hits / max(1, cache_hits + cache_misses), 4) if (cache_hits + cache_misses) > 0 else 0.0,
        "network_quality": {
            "mean_snr_db": round(float(np.mean(all_snrs)), 3),
            "min_snr_db": round(float(np.min(all_snrs)), 3),
            "p10_snr_db": round(float(np.percentile(all_snrs, 10)), 3),
            "outage_rate": round(outage_ticks / max(1, len(all_snrs)), 4),
            "handovers": handovers,
            "capacity_violations": cap_violations,
            "jains_fairness_mean": round(float(np.mean(jains)), 4),
            "mean_counterfactual_gain_db": round(float(np.mean(cf_gains)), 3) if cf_gains else None,
            "prediction_validity_rate": round(pred_valid_cnt / max(1, pred_total_cnt), 4),
        },
    }


def run_full_phase9_3_1_benchmarks() -> Dict[str, Any]:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    vis = GeometricVisibilityKernel()
    refl = ReflectionKernel(vis)
    cb = BeamCodebook()
    pred = CausalPropagationPredictor()
    lb = LinkBudgetConfig()

    fleet_sizes = [2, 3, 4, 6, 8, 10]
    configs = ["ORIGINAL_SCALAR", "BATCHED_ONLY", "CACHE_ONLY", "SCHEDULER_ONLY", "COMBINED_OPTIMIZED"]
    seeds = [101, 202]
    scenarios = ["mixed_urban", "gnb_outage"]

    episodes: List[Dict[str, Any]] = []
    # Main scaling matrix across N=2..10 for ORIGINAL_SCALAR vs COMBINED_OPTIMIZED + ablations on N=4,6,10
    for n in fleet_sizes:
        cfgs_here = configs if n in (4, 6, 10) else ["ORIGINAL_SCALAR", "COMBINED_OPTIMIZED"]
        for cfg in cfgs_here:
            for sc in scenarios:
                for sd in seeds:
                    episodes.append(
                        run_ablation_episode(
                            config_name=cfg, fleet_size=n, seed=sd, scenario=sc, steps=12, dt_s=0.25, vis=vis, refl=refl, codebook=cb, predictor=pred, lb=lb
                        )
                    )
        print(f"Completed Phase 9.3.1 benchmark fleet N={n}", flush=True)

    # Peak incremental memory check at N=10
    mem_results: Dict[str, float] = {}
    for cfg in ("ORIGINAL_SCALAR", "COMBINED_OPTIMIZED"):
        tracemalloc.start()
        run_ablation_episode(
            config_name=cfg, fleet_size=10, seed=999, scenario="mixed_urban", steps=4, dt_s=0.25, vis=vis, refl=refl, codebook=cb, predictor=pred, lb=lb
        )
        _, pk = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        mem_results[cfg] = round(pk / (1024 * 1024), 3)

    # Build crisp baseline-vs-optimized table per fleet size
    scaling_table: List[Dict[str, Any]] = []
    for n in fleet_sizes:
        row: Dict[str, Any] = {"fleet_size": n}
        for cfg in ("ORIGINAL_SCALAR", "COMBINED_OPTIMIZED"):
            sub = [e for e in episodes if e["fleet_size"] == n and e["config"] == cfg]
            row[cfg] = {
                "orch_mean_ms": round(float(np.mean([e["orchestrator_latency"]["mean_ms"] for e in sub])), 3),
                "orch_p50_ms": round(float(np.mean([e["orchestrator_latency"]["p50_ms"] for e in sub])), 3),
                "orch_p95_ms": round(float(np.max([e["orchestrator_latency"]["p95_ms"] for e in sub])), 3),
                "orch_max_ms": round(float(np.max([e["orchestrator_latency"]["max_ms"] for e in sub])), 3),
                "tick_mean_ms": round(float(np.mean([e["complete_tick_latency"]["mean_ms"] for e in sub])), 3),
                "tick_p50_ms": round(float(np.mean([e["complete_tick_latency"]["p50_ms"] for e in sub])), 3),
                "tick_p95_ms": round(float(np.max([e["complete_tick_latency"]["p95_ms"] for e in sub])), 3),
                "tick_max_ms": round(float(np.max([e["complete_tick_latency"]["max_ms"] for e in sub])), 3),
                "mean_snr_db": round(float(np.mean([e["network_quality"]["mean_snr_db"] for e in sub])), 3),
                "min_snr_db": round(float(np.min([e["network_quality"]["min_snr_db"] for e in sub])), 3),
                "p10_snr_db": round(float(np.mean([e["network_quality"]["p10_snr_db"] for e in sub])), 3),
                "jains_fairness": round(float(np.mean([e["network_quality"]["jains_fairness_mean"] for e in sub])), 4),
                "capacity_violations": int(sum(e["network_quality"]["capacity_violations"] for e in sub)),
                "handovers_total": int(sum(e["network_quality"]["handovers"] for e in sub)),
                "prediction_calls_mean": round(float(np.mean([e["prediction_calls_mean"] for e in sub])), 2),
                "cache_hit_rate": round(float(np.mean([e["cache_hit_rate"] for e in sub])), 4),
                "mean_batch_size": round(float(np.mean([e["mean_batch_size"] for e in sub])), 2),
                "meets_4hz_orch_p95": bool(max(e["orchestrator_latency"]["p95_ms"] for e in sub) <= 250.0),
                "meets_4hz_full_tick_p95": bool(max(e["complete_tick_latency"]["p95_ms"] for e in sub) <= 250.0),
            }
        scaling_table.append(row)

    # Ablation summary on N = 4, 6, 10
    ablation_table: List[Dict[str, Any]] = []
    for n in (4, 6, 10):
        for cfg in configs:
            sub = [e for e in episodes if e["fleet_size"] == n and e["config"] == cfg]
            ablation_table.append(
                {
                    "fleet_size": n,
                    "config": cfg,
                    "orch_mean_ms": round(float(np.mean([e["orchestrator_latency"]["mean_ms"] for e in sub])), 3),
                    "orch_p95_ms": round(float(np.max([e["orchestrator_latency"]["p95_ms"] for e in sub])), 3),
                    "tick_mean_ms": round(float(np.mean([e["complete_tick_latency"]["mean_ms"] for e in sub])), 3),
                    "tick_p95_ms": round(float(np.max([e["complete_tick_latency"]["p95_ms"] for e in sub])), 3),
                    "prediction_ms_mean": round(float(np.mean([e["prediction_ms_mean"] for e in sub])), 3) if sub[0]["prediction_ms_mean"] is not None else None,
                    "feature_build_ms_mean": round(float(np.mean([e["feature_build_ms_mean"] for e in sub])), 3) if sub[0]["feature_build_ms_mean"] is not None else None,
                    "solver_ms_mean": round(float(np.mean([e["solver_ms_mean"] for e in sub])), 3),
                }
            )

    payload = {
        "benchmark_version": "phase9_3_1_v1",
        "fleet_sizes": fleet_sizes,
        "configs": configs,
        "seeds": seeds,
        "scenarios": scenarios,
        "steps_per_episode": 12,
        "peak_memory_mb_n10": mem_results,
        "scaling_table": scaling_table,
        "ablation_table": ablation_table,
        "episodes": episodes,
    }
    out_p = OUT_DIR / "phase9_3_1_benchmark_results.json"
    out_p.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return payload


if __name__ == "__main__":
    res = run_full_phase9_3_1_benchmarks()
    print("Peak mem N=10:", res["peak_memory_mb_n10"])
    for r in res["scaling_table"]:
        print(
            f"N={r['fleet_size']:2d} | Base orch_p95={r['ORIGINAL_SCALAR']['orch_p95_ms']:6.2f} tick_p95={r['ORIGINAL_SCALAR']['tick_p95_ms']:6.2f}"
            f" | Opt orch_p95={r['COMBINED_OPTIMIZED']['orch_p95_ms']:6.2f} tick_p95={r['COMBINED_OPTIMIZED']['tick_p95_ms']:6.2f}"
            f" | 4Hz_orch={r['COMBINED_OPTIMIZED']['meets_4hz_orch_p95']} 4Hz_full={r['COMBINED_OPTIMIZED']['meets_4hz_full_tick_p95']}"
        )
