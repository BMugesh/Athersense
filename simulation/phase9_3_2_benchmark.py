"""Phase 9.3.2 Multi-Fleet Scaling, Component Breakdown, Tracking Accuracy, Memory & Ablation Benchmark (Stage M).

Reproduces the exact Phase 9.3 / 9.3.1 evaluation workload across:
- Fleet sizes: N = 2, 3, 4, 6, 8, 10
- Scenarios: mixed_urban, gnb_outage
- Seeds: [101, 202] (12 steps at dt=0.25 s per episode)
- Ablations: ORIGINAL, ISAC_ONLY, GNSS_IMU_ONLY, EKF_ONLY, CI_ONLY, ASSOC_ONLY, COMBINED_OPTIMIZED

Outputs to simulation/outputs/phase9_3_2/:
1. phase9_3_2_optimized_profile.json
2. phase9_3_2_benchmark_results.json
3. phase9_3_2_ablation_results.json
4. phase9_3_2_tracking_accuracy.json
5. phase9_3_2_memory_profile.json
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
from network_intelligence.phase8_8.multi_drone_network import MultiDroneNetworkSession
from network_intelligence.phase9_2.evaluation_harness import evaluate_fusion_and_network_against_truth
from network_intelligence.phase9_3.objective import compute_jains_fairness_index, snr_to_normalized_utility
from network_intelligence.phase9_3_1.accelerated_orchestrator import AcceleratedPhase93Orchestrator
from network_intelligence.phase9_3_1.telemetry import summarize_latencies
from network_intelligence.phase9_3_2.phase9_3_2_pipeline import Phase932RealTimePipeline
from simulation.phase9_3_benchmark import _build_gnbs, _build_uav_specs
from simulation.simulation_config import LinkBudgetConfig

PROJECT_ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = PROJECT_ROOT / "simulation" / "outputs" / "phase9_3_2"


def _stats(vals: Sequence[float]) -> Dict[str, float]:
    s = summarize_latencies(list(vals))
    return s.to_dict()


def _make_pipeline_and_orch(
    config_name: str,
    *,
    gnbs: Sequence[Dict[str, Any]],
    vis: GeometricVisibilityKernel,
    refl: ReflectionKernel,
    codebook: BeamCodebook,
    predictor: CausalPropagationPredictor,
) -> Tuple[Phase932RealTimePipeline, AcceleratedPhase93Orchestrator]:
    cfg_flags: Dict[str, Any] = {
        "enable_isac_accel": False,
        "enable_telemetry_accel": False,
        "enable_fusion_accel": False,
        "enable_orch_geom_accel": False,
        "use_fast_ekf": False,
        "use_fast_ci": False,
        "use_fast_assoc": False,
    }
    if config_name == "ORIGINAL":
        pass
    elif config_name == "ISAC_ONLY":
        cfg_flags["enable_isac_accel"] = True
    elif config_name == "GNSS_IMU_ONLY":
        cfg_flags["enable_telemetry_accel"] = True
    elif config_name == "EKF_ONLY":
        cfg_flags["use_fast_ekf"] = True
    elif config_name == "CI_ONLY":
        cfg_flags["use_fast_ci"] = True
    elif config_name == "ASSOC_ONLY":
        cfg_flags["use_fast_assoc"] = True
    elif config_name == "COMBINED_OPTIMIZED":
        cfg_flags.update(
            enable_isac_accel=True,
            enable_telemetry_accel=True,
            enable_fusion_accel=True,
            enable_orch_geom_accel=True,
            use_fast_ekf=True,
            use_fast_ci=True,
            use_fast_assoc=True,
        )
    else:
        raise ValueError(f"Unknown Phase 9.3.2 config: {config_name}")

    pipe = Phase932RealTimePipeline(vis_kernel=vis, refl_kernel=refl, **cfg_flags)
    orch = AcceleratedPhase93Orchestrator(
        gnb_configs=gnbs,
        vis_kernel=vis,
        refl_kernel=refl,
        codebook=codebook,
        predictor=predictor,
        ml_top_k_gnbs=2,
    )
    if cfg_flags["enable_orch_geom_accel"]:
        pipe.attach_orchestrator(orch)
    return pipe, orch


def run_episode(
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
    pipe, orch = _make_pipeline_and_orch(
        config_name, gnbs=gnbs, vis=vis, refl=refl, codebook=codebook, predictor=predictor
    )
    reg_ids = [s.entity_id for s in specs]
    s_pos = {g["gnb_id"]: tuple(float(x) for x in g["position"]) for g in gnbs}

    isac_ms_l: List[float] = []
    gnss_ms_l: List[float] = []
    s2t_ms_l: List[float] = []
    val_ms_l: List[float] = []
    fus_ms_l: List[float] = []
    orch_ms_l: List[float] = []
    full_ms_l: List[float] = []
    obs_counts: List[int] = []
    trk_counts: List[int] = []

    all_snrs: List[float] = []
    jains: List[float] = []
    cap_violations = 0
    handovers = 0
    outage_ticks = 0
    cf_gains: List[float] = []
    pos_errors_m: List[float] = []
    cov_ratios: List[float] = []
    id_switches = 0
    ghost_count = 0
    prev_gnb: Dict[str, str] = {}
    prev_matches: Dict[str, str] = {}
    mem_bounded_all = True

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

        t_tick0 = time.perf_counter()
        td = [s.to_dict() for s in ctrl.step_all(dt_s)]
        up = pipe.step_upstream(
            timestamp_s=ts,
            sequence_id=int(seed) * 1000 + tick,
            truth_entities=td,
            gnb_list=gnbs,
            sensor_positions=s_pos,
            include_clutter_ghost=False,
        )
        t_orch0 = time.perf_counter()
        dec, opt_res, _, _ = orch.step(
            timestamp_s=ts,
            dt_s=dt_s,
            registered_uav_ids=reg_ids,
            fused_tracks=up.coop_res["tracks"],
            gnb_configs=gnbs,
            recent_uav_observations=up.accepted_obs,
            enable_ml=True,
        )
        orch_ms = (time.perf_counter() - t_orch0) * 1000.0
        full_ms = (time.perf_counter() - t_tick0) * 1000.0

        tel = pipe.finalize_tick_telemetry(
            timestamp_s=ts,
            fleet_size=fleet_size,
            gnb_count=len(gnbs),
            upstream=up,
            orchestrator=orch,
            orchestrator_ms=orch_ms,
        )
        mem_bounded_all = mem_bounded_all and tel.memory_all_bounded

        tm = up.timings_ms
        isac_ms_l.append(tm["isac_ms"])
        gnss_ms_l.append(tm["gnss_imu_ms"])
        s2t_ms_l.append(tm["sensor_to_track_ms"])
        val_ms_l.append(tm["validation_ms"])
        fus_ms_l.append(tm["fusion_total_ms"])
        orch_ms_l.append(orch_ms)
        full_ms_l.append(full_ms)
        obs_counts.append(tel.observation_count)
        trk_counts.append(tel.track_count)

        cap_violations += opt_res.decision_record.objective_after.capacity_violations
        for cf in dec.counterfactual_results:
            if cf.counterfactual_gain_db is not None:
                cf_gains.append(float(cf.counterfactual_gain_db))

        for act in dec.actions:
            if act.uav_id in prev_gnb and prev_gnb[act.uav_id] != act.serving_gnb_id:
                handovers += 1
            prev_gnb[act.uav_id] = act.serving_gnb_id

        # Isolated read-only evaluation metrics (NEVER feeds back to operational pipeline)
        op_map = {a.uav_id: a.serving_gnb_id for a in dec.actions}
        eval_rep, prev_matches = evaluate_fusion_and_network_against_truth(
            timestamp_s=ts,
            truth_entities=td,
            fused_tracks=up.coop_res["tracks"],
            operational_assignments=op_map,
            gnb_configs=gnbs,
            vis_kernel=vis,
            refl_kernel=refl,
            codebook=codebook,
            prev_entity_to_track=prev_matches,
        )
        if eval_rep.position_rmse_m is not None:
            pos_errors_m.append(float(eval_rep.position_rmse_m))
        cov_ratios.append(float(eval_rep.track_recall))
        id_switches += int(eval_rep.identity_switch_count)
        ghost_count += int(round(float(eval_rep.duplicate_track_rate) * max(1, int(eval_rep.active_track_count))))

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

    pipe.close()

    return {
        "config": config_name,
        "fleet_size": fleet_size,
        "seed": seed,
        "scenario": scenario,
        "complete_tick_latency": _stats(full_ms_l),
        "orchestrator_latency": _stats(orch_ms_l),
        "components": {
            "isac_synthesis": _stats(isac_ms_l),
            "gnss_imu_generation": _stats(gnss_ms_l),
            "sensor_to_track": _stats(s2t_ms_l),
            "validation": _stats(val_ms_l),
            "cooperative_fusion_total": _stats(fus_ms_l),
        },
        "mean_observation_count": round(float(np.mean(obs_counts)), 2),
        "mean_track_count": round(float(np.mean(trk_counts)), 2),
        "memory_all_bounded": mem_bounded_all,
        "tracking_accuracy": {
            "mean_position_error_m": round(float(np.mean(pos_errors_m)), 4) if pos_errors_m else None,
            "mean_coverage_ratio": round(float(np.mean(cov_ratios)), 4),
            "id_switches_total": id_switches,
            "ghost_tracks_total": ghost_count,
        },
        "network_quality": {
            "mean_snr_db": round(float(np.mean(all_snrs)), 3),
            "min_snr_db": round(float(np.min(all_snrs)), 3),
            "p10_snr_db": round(float(np.percentile(all_snrs, 10)), 3),
            "outage_rate": round(outage_ticks / max(1, len(all_snrs)), 4),
            "handovers": handovers,
            "capacity_violations": cap_violations,
            "jains_fairness_mean": round(float(np.mean(jains)), 4),
            "mean_counterfactual_gain_db": round(float(np.mean(cf_gains)), 3) if cf_gains else None,
        },
    }


def run_memory_lifecycle_profile(vis: GeometricVisibilityKernel, refl: ReflectionKernel, cb: BeamCodebook, pred: CausalPropagationPredictor) -> Dict[str, Any]:
    try:
        import psutil
        proc = psutil.Process(os.getpid())
        get_rss = lambda: round(proc.memory_info().rss / (1024 * 1024), 3)
    except Exception:
        get_rss = lambda: None

    gnbs = _build_gnbs(10)
    specs = _build_uav_specs(10)
    reg_ids = [s.entity_id for s in specs]
    s_pos = {g["gnb_id"]: tuple(float(x) for x in g["position"]) for g in gnbs}

    out: Dict[str, Any] = {}
    for label, combined in (("ORIGINAL", False), ("COMBINED_OPTIMIZED", True)):
        tracemalloc.start()
        rss_init = get_rss()
        ctrl = InteractiveEntityController(specs)
        pipe, orch = _make_pipeline_and_orch(
            "COMBINED_OPTIMIZED" if combined else "ORIGINAL",
            gnbs=gnbs, vis=vis, refl=refl, codebook=cb, predictor=pred,
        )
        cur_init, pk_init = tracemalloc.get_traced_memory()

        def _run_ticks(start_tick: int, end_tick: int) -> None:
            for tk in range(start_tick, end_tick + 1):
                ts = round(tk * 0.25, 4)
                td = [s.to_dict() for s in ctrl.step_all(0.25)]
                up = pipe.step_upstream(timestamp_s=ts, sequence_id=9000 + tk, truth_entities=td, gnb_list=gnbs, sensor_positions=s_pos)
                orch_t0 = time.perf_counter()
                orch.step(timestamp_s=ts, dt_s=0.25, registered_uav_ids=reg_ids, fused_tracks=up.coop_res["tracks"], gnb_configs=gnbs, recent_uav_observations=up.accepted_obs, enable_ml=True)
                pipe.finalize_tick_telemetry(timestamp_s=ts, fleet_size=10, gnb_count=len(gnbs), upstream=up, orchestrator=orch, orchestrator_ms=(time.perf_counter() - orch_t0) * 1000.0)

        _run_ticks(1, 5)
        cur_warm, pk_warm = tracemalloc.get_traced_memory()
        _run_ticks(6, 40)
        cur_sust, pk_sust = tracemalloc.get_traced_memory()
        occ_sust = pipe.resource_manager.inspect_occupancy(
            geom_engine=pipe.geom_engine, sensor_pipeline=pipe.sensor_pipeline, coop_fusion=pipe.coop_fusion, orchestrator=orch
        ).to_dict()

        pipe.close()
        orch.reset()
        cur_close, pk_close = tracemalloc.get_traced_memory()
        occ_close = pipe.resource_manager.inspect_occupancy(
            geom_engine=pipe.geom_engine, sensor_pipeline=pipe.sensor_pipeline, coop_fusion=pipe.coop_fusion, orchestrator=orch
        ).to_dict()
        rss_end = get_rss()
        tracemalloc.stop()

        out[label] = {
            "init_current_mb": round(cur_init / (1024 * 1024), 4),
            "warmup_current_mb": round(cur_warm / (1024 * 1024), 4),
            "sustained_40ticks_current_mb": round(cur_sust / (1024 * 1024), 4),
            "sustained_40ticks_peak_mb": round(pk_sust / (1024 * 1024), 4),
            "shutdown_current_mb": round(cur_close / (1024 * 1024), 4),
            "rss_init_mb": rss_init,
            "rss_end_mb": rss_end,
            "sustained_occupancy": occ_sust,
            "post_shutdown_occupancy": occ_close,
        }
    return out


def run_all_phase9_3_2_benchmarks() -> Dict[str, Any]:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    vis = GeometricVisibilityKernel()
    refl = ReflectionKernel(vis)
    cb = BeamCodebook()
    pred = CausalPropagationPredictor()
    lb = LinkBudgetConfig()

    fleet_sizes = [2, 3, 4, 6, 8, 10]
    ablation_cfgs = [
        "ORIGINAL",
        "ISAC_ONLY",
        "GNSS_IMU_ONLY",
        "EKF_ONLY",
        "CI_ONLY",
        "ASSOC_ONLY",
        "COMBINED_OPTIMIZED",
    ]
    seeds = [101, 202]
    scenarios = ["mixed_urban", "gnb_outage"]

    episodes: List[Dict[str, Any]] = []
    for n in fleet_sizes:
        cfgs_here = ablation_cfgs if n in (4, 6, 10) else ["ORIGINAL", "COMBINED_OPTIMIZED"]
        for cfg in cfgs_here:
            for sc in scenarios:
                for sd in seeds:
                    episodes.append(
                        run_episode(
                            config_name=cfg, fleet_size=n, seed=sd, scenario=sc, steps=12, dt_s=0.25,
                            vis=vis, refl=refl, codebook=cb, predictor=pred, lb=lb,
                        )
                    )
        print(f"Completed Phase 9.3.2 scaling & ablation suite for N={n}", flush=True)

    # Build fleet scaling comparison table
    scaling_table: List[Dict[str, Any]] = []
    opt_profile: List[Dict[str, Any]] = []
    accuracy_table: List[Dict[str, Any]] = []
    for n in fleet_sizes:
        row: Dict[str, Any] = {"fleet_size": n}
        acc_row: Dict[str, Any] = {"fleet_size": n}
        for cfg in ("ORIGINAL", "COMBINED_OPTIMIZED"):
            sub = [e for e in episodes if e["fleet_size"] == n and e["config"] == cfg]
            row[cfg] = {
                "tick_mean_ms": round(float(np.mean([e["complete_tick_latency"]["mean_ms"] for e in sub])), 3),
                "tick_p50_ms": round(float(np.mean([e["complete_tick_latency"]["p50_ms"] for e in sub])), 3),
                "tick_p95_ms": round(float(np.max([e["complete_tick_latency"]["p95_ms"] for e in sub])), 3),
                "tick_p99_ms": round(float(np.max([e["complete_tick_latency"]["p99_ms"] for e in sub])), 3),
                "tick_max_ms": round(float(np.max([e["complete_tick_latency"]["max_ms"] for e in sub])), 3),
                "orch_mean_ms": round(float(np.mean([e["orchestrator_latency"]["mean_ms"] for e in sub])), 3),
                "orch_p95_ms": round(float(np.max([e["orchestrator_latency"]["p95_ms"] for e in sub])), 3),
                "isac_mean_ms": round(float(np.mean([e["components"]["isac_synthesis"]["mean_ms"] for e in sub])), 3),
                "gnss_imu_mean_ms": round(float(np.mean([e["components"]["gnss_imu_generation"]["mean_ms"] for e in sub])), 3),
                "fusion_mean_ms": round(float(np.mean([e["components"]["cooperative_fusion_total"]["mean_ms"] for e in sub])), 3),
            }
            acc_row[cfg] = {
                "mean_pos_error_m": round(float(np.mean([e["tracking_accuracy"]["mean_position_error_m"] for e in sub if e["tracking_accuracy"]["mean_position_error_m"] is not None])), 4),
                "mean_coverage_ratio": round(float(np.mean([e["tracking_accuracy"]["mean_coverage_ratio"] for e in sub])), 4),
                "id_switches_total": int(sum(e["tracking_accuracy"]["id_switches_total"] for e in sub)),
                "ghost_tracks_total": int(sum(e["tracking_accuracy"]["ghost_tracks_total"] for e in sub)),
                "mean_snr_db": round(float(np.mean([e["network_quality"]["mean_snr_db"] for e in sub])), 3),
                "min_snr_db": round(float(np.min([e["network_quality"]["min_snr_db"] for e in sub])), 3),
                "p10_snr_db": round(float(np.mean([e["network_quality"]["p10_snr_db"] for e in sub])), 3),
                "jains_fairness": round(float(np.mean([e["network_quality"]["jains_fairness_mean"] for e in sub])), 4),
                "capacity_violations": int(sum(e["network_quality"]["capacity_violations"] for e in sub)),
                "handovers_total": int(sum(e["network_quality"]["handovers"] for e in sub)),
            }
        row["complete_tick_speedup_mean"] = round(row["ORIGINAL"]["tick_mean_ms"] / max(1e-6, row["COMBINED_OPTIMIZED"]["tick_mean_ms"]), 3)
        row["complete_tick_p95_meets_250ms"] = row["COMBINED_OPTIMIZED"]["tick_p95_ms"] <= 250.0
        scaling_table.append(row)
        accuracy_table.append(acc_row)

        sub_opt = [e for e in episodes if e["fleet_size"] == n and e["config"] == "COMBINED_OPTIMIZED"]
        opt_profile.append({
            "fleet_size": n,
            "isac_synthesis_mean_ms": round(float(np.mean([e["components"]["isac_synthesis"]["mean_ms"] for e in sub_opt])), 3),
            "gnss_imu_mean_ms": round(float(np.mean([e["components"]["gnss_imu_generation"]["mean_ms"] for e in sub_opt])), 3),
            "sensor_to_track_mean_ms": round(float(np.mean([e["components"]["sensor_to_track"]["mean_ms"] for e in sub_opt])), 3),
            "validation_mean_ms": round(float(np.mean([e["components"]["validation"]["mean_ms"] for e in sub_opt])), 3),
            "fusion_total_mean_ms": round(float(np.mean([e["components"]["cooperative_fusion_total"]["mean_ms"] for e in sub_opt])), 3),
            "orchestrator_mean_ms": round(float(np.mean([e["orchestrator_latency"]["mean_ms"] for e in sub_opt])), 3),
            "complete_tick_mean_ms": round(float(np.mean([e["complete_tick_latency"]["mean_ms"] for e in sub_opt])), 3),
            "complete_tick_p95_ms": round(float(np.max([e["complete_tick_latency"]["p95_ms"] for e in sub_opt])), 3),
            "complete_tick_max_ms": round(float(np.max([e["complete_tick_latency"]["max_ms"] for e in sub_opt])), 3),
            "mean_observation_count": round(float(np.mean([e["mean_observation_count"] for e in sub_opt])), 2),
            "mean_track_count": round(float(np.mean([e["mean_track_count"] for e in sub_opt])), 2),
        })

    # Ablation summary table for N=4, 6, 10
    ablation_summary: List[Dict[str, Any]] = []
    for n in (4, 6, 10):
        for cfg in ablation_cfgs:
            sub = [e for e in episodes if e["fleet_size"] == n and e["config"] == cfg]
            ablation_summary.append({
                "fleet_size": n,
                "config": cfg,
                "tick_mean_ms": round(float(np.mean([e["complete_tick_latency"]["mean_ms"] for e in sub])), 3),
                "tick_p95_ms": round(float(np.max([e["complete_tick_latency"]["p95_ms"] for e in sub])), 3),
                "isac_mean_ms": round(float(np.mean([e["components"]["isac_synthesis"]["mean_ms"] for e in sub])), 3),
                "gnss_imu_mean_ms": round(float(np.mean([e["components"]["gnss_imu_generation"]["mean_ms"] for e in sub])), 3),
                "fusion_mean_ms": round(float(np.mean([e["components"]["cooperative_fusion_total"]["mean_ms"] for e in sub])), 3),
                "orch_mean_ms": round(float(np.mean([e["orchestrator_latency"]["mean_ms"] for e in sub])), 3),
                "mean_snr_db": round(float(np.mean([e["network_quality"]["mean_snr_db"] for e in sub])), 3),
            })

    mem_profile = run_memory_lifecycle_profile(vis, refl, cb, pred)

    (OUT_DIR / "phase9_3_2_optimized_profile.json").write_text(json.dumps({"optimized_profile": opt_profile}, indent=2), encoding="utf-8")
    (OUT_DIR / "phase9_3_2_benchmark_results.json").write_text(
        json.dumps({"scaling_table": scaling_table, "episodes": episodes}, indent=2), encoding="utf-8"
    )
    (OUT_DIR / "phase9_3_2_ablation_results.json").write_text(json.dumps({"ablation_summary": ablation_summary}, indent=2), encoding="utf-8")
    (OUT_DIR / "phase9_3_2_tracking_accuracy.json").write_text(json.dumps({"accuracy_table": accuracy_table}, indent=2), encoding="utf-8")
    (OUT_DIR / "phase9_3_2_memory_profile.json").write_text(json.dumps(mem_profile, indent=2), encoding="utf-8")
    return {
        "scaling_table": scaling_table,
        "ablation_summary": ablation_summary,
        "accuracy_table": accuracy_table,
        "memory_profile": mem_profile,
    }


if __name__ == "__main__":
    summary = run_all_phase9_3_2_benchmarks()
    print(json.dumps(summary["scaling_table"], indent=2))
