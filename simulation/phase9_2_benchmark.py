"""Phase 9.2 Multi-UAV Cooperative Sensor Fusion & Network Intelligence Benchmark.

Evaluates 4 operational policies (Independent Reactive, Independent Predictive,
Cooperative No-ML, Cooperative + Phase 8.6 ML) plus an isolated evaluation-only
Oracle upper-bound across multiple fleet sizes and seeds.
"""

from __future__ import annotations

import json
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
    MultiDroneNetworkSession,
    create_default_munich_multi_gnb_configs,
)
from network_intelligence.phase8_8.multi_node_isac import CovarianceAwareMultiNodeFusion
from network_intelligence.phase9_2.cooperative_coordinator import CooperativeNetworkCoordinator
from network_intelligence.phase9_2.cooperative_fusion import (
    CooperativeTrackFusionEngine,
    TrackLifecycleState,
)
from network_intelligence.phase9_2.evaluation_harness import (
    OracleReferenceAllocator,
    evaluate_fusion_and_network_against_truth,
)
from network_intelligence.phase9_2.sensor_to_track import SensorToTrackPipeline

PROJECT_ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = PROJECT_ROOT / "simulation" / "outputs" / "phase9_2"


def _build_fleet_specs(fleet_size: int) -> List[EntitySpec]:
    """Deterministic multi-UAV Munich urban trajectories crossing LoS & building shadow edges."""
    templates = [
        EntitySpec(
            "UAV_01",
            "uav",
            (12.0, 74.0, 11.0),
            (
                WaypointNode((-26.0, 64.0, 12.0), duration_s=4.0, mode="linear", label="west_shadow"),
                WaypointNode((28.0, 84.0, 15.0), duration_s=4.0, mode="linear", label="plaza_return"),
            ),
        ),
        EntitySpec(
            "UAV_02",
            "uav",
            (-30.0, 48.0, 21.0),
            (
                WaypointNode((38.0, 62.0, 22.0), duration_s=4.5, mode="linear", label="east_corridor"),
                WaypointNode((18.0, 96.0, 19.0), duration_s=3.5, mode="linear", label="north_climb"),
            ),
        ),
        EntitySpec(
            "UAV_03",
            "uav",
            (42.0, 90.0, 16.0),
            (
                WaypointNode((4.0, 52.0, 17.0), duration_s=4.5, mode="linear", label="diag_sweep"),
                WaypointNode((-24.0, 86.0, 15.0), duration_s=3.5, mode="linear", label="west_hold"),
            ),
        ),
        EntitySpec(
            "UAV_04",
            "uav",
            (2.0, 82.0, 14.0),
            (
                WaypointNode((48.0, 70.0, 16.0), duration_s=4.0, mode="linear", label="east_shadow"),
                WaypointNode((8.0, 48.0, 14.0), duration_s=4.0, mode="linear", label="south_return"),
            ),
        ),
        EntitySpec(
            "UAV_05",
            "uav",
            (-18.0, 92.0, 18.0),
            (
                WaypointNode((26.0, 58.0, 15.0), duration_s=4.5, mode="linear", label="plaza_cross"),
                WaypointNode((-12.0, 72.0, 18.0), duration_s=3.5, mode="linear", label="west_back"),
            ),
        ),
        EntitySpec(
            "UAV_06",
            "uav",
            (28.0, 52.0, 12.0),
            (
                WaypointNode((-10.0, 86.0, 14.0), duration_s=4.0, mode="linear", label="nw_traverse"),
                WaypointNode((36.0, 84.0, 16.0), duration_s=4.0, mode="linear", label="ne_recover"),
            ),
        ),
    ]
    return templates[:fleet_size]


def run_single_benchmark_episode(
    *,
    fleet_size: int,
    seed: int,
    cooperative: bool,
    enable_ml: bool,
    steps: int = 32,
    dt_s: float = 0.25,
    dropout_uav_tick_window: Optional[Tuple[str, int, int]] = None,
    vis_kernel: Optional[GeometricVisibilityKernel] = None,
    refl_kernel: Optional[ReflectionKernel] = None,
    predictor: Optional[CausalPropagationPredictor] = None,
) -> Dict[str, Any]:
    vis = vis_kernel or GeometricVisibilityKernel()
    refl = refl_kernel or ReflectionKernel(vis)
    pred_model = predictor or CausalPropagationPredictor()
    rng = np.random.default_rng(int(seed))

    specs = _build_fleet_specs(fleet_size)
    gnbs = [g.to_dict() for g in create_default_munich_multi_gnb_configs()]
    entity_ctrl = InteractiveEntityController(specs)
    isac_gen = CovarianceAwareMultiNodeFusion(vis, refl)
    pipe = SensorToTrackPipeline()
    fusion = CooperativeTrackFusionEngine(vis_kernel=vis, refl_kernel=refl)
    codebook = BeamCodebook()
    coordinator = CooperativeNetworkCoordinator(
        gnb_configs=gnbs,
        vis_kernel=vis,
        refl_kernel=refl,
        codebook=codebook,
        predictor=pred_model,
    )
    oracle = OracleReferenceAllocator(vis_kernel=vis, refl_kernel=refl, codebook=codebook)

    sensor_positions = {str(g["gnb_id"]): tuple(float(x) for x in g["position"]) for g in gnbs}
    registered_ids = [s.entity_id for s in specs]

    precisions: List[float] = []
    recalls: List[float] = []
    pos_rmses: List[float] = []
    vel_rmses: List[float] = []
    dup_rates: List[float] = []
    stale_rates: List[float] = []
    id_switches_total = 0
    first_confirm_tick: Optional[int] = None

    true_snrs: List[float] = []
    true_min_snrs: List[float] = []
    oracle_snrs: List[float] = []
    outage_events = 0
    handovers = 0
    conflicts_resolved = 0
    max_gnb_load_observed = 0
    cf_gains: List[float] = []
    fusion_ms_list: List[float] = []
    alloc_ms_list: List[float] = []
    tick_ms_list: List[float] = []

    prev_assignments: Dict[str, str] = {}
    prev_eval_matches: Dict[str, str] = {}
    degraded_steps = 0

    for tick in range(1, steps + 1):
        t_tick0 = time.perf_counter()
        sim_ts = round(tick * dt_s, 4)

        # Truth progression (isolated to simulator physics + post-hoc evaluation)
        truth_objs = entity_ctrl.step_all(dt_s)
        truth_dicts = [s.to_dict() for s in truth_objs]

        # Synthesize noisy sensor observations
        raw_isac = isac_gen.generate_sensor_observations(
            timestamp_s=sim_ts,
            truth_entities=truth_dicts,
            sensor_nodes=gnbs,
            rng_seed=int(seed) * 1000 + tick,
            include_clutter_ghost=(tick % 4 == 0),
        )
        drop_ids = set()
        if dropout_uav_tick_window is not None:
            duid, t_start, t_end = dropout_uav_tick_window
            if t_start <= tick <= t_end:
                drop_ids.add(duid)
                raw_isac = [
                    o
                    for o in raw_isac
                    if float(
                        np.linalg.norm(
                            np.asarray(o.measured_pos_m)
                            - np.asarray(next(t["position"] for t in truth_dicts if t["entity_id"] == duid))
                        )
                    )
                    > 6.0
                ]

        uav_obs = pipe.generate_uav_onboard_observations(
            timestamp_s=sim_ts,
            uav_states=truth_dicts,
            vis_kernel=vis,
            gnbs=gnbs,
            rng=rng,
            dropout_uav_ids=drop_ids,
            observation_seq=tick,
        )
        p92_obs = [pipe.from_multi_node_observation(r) for r in raw_isac] + list(uav_obs)
        batch = pipe.ingest_batch(p92_obs, current_time_s=sim_ts)

        t_fus0 = time.perf_counter()
        fus_out = fusion.step(
            timestamp_s=sim_ts,
            observations=batch.accepted,
            sensor_positions=sensor_positions,
        )
        fusion_ms = (time.perf_counter() - t_fus0) * 1000.0
        fusion_ms_list.append(fusion_ms)

        tracks = fus_out["tracks"]
        if first_confirm_tick is None and fus_out["counts"]["confirmed"] > 0:
            first_confirm_tick = tick

        # Operational cooperative/independent decision (zero truth access!)
        dec = coordinator.step(
            timestamp_s=sim_ts,
            dt_s=dt_s,
            registered_uav_ids=registered_ids,
            fused_tracks=tracks,
            gnb_configs=gnbs,
            recent_uav_observations=batch.accepted,
            enable_ml=enable_ml,
            cooperative=cooperative,
            commit_to_simulation=True,
        )
        alloc_ms_list.append(dec.allocation_latency_ms)
        conflicts_resolved += dec.resource_conflicts_resolved
        max_gnb_load_observed = max(max_gnb_load_observed, max(dec.gnb_loads.values(), default=0))
        if dec.degraded_uavs:
            degraded_steps += 1
        for cf in dec.counterfactual_results:
            if cf.counterfactual_gain_db is not None:
                cf_gains.append(float(cf.counterfactual_gain_db))

        op_assign = {a.uav_id: a.serving_gnb_id for a in dec.actions}
        for uid, gid in op_assign.items():
            if uid in prev_assignments and prev_assignments[uid] != gid:
                handovers += 1
            prev_assignments[uid] = gid

        # Strictly isolated evaluation against simulation truth
        ev, prev_eval_matches = evaluate_fusion_and_network_against_truth(
            timestamp_s=sim_ts,
            truth_entities=truth_dicts,
            fused_tracks=tracks,
            operational_assignments=op_assign,
            gnb_configs=gnbs,
            vis_kernel=vis,
            refl_kernel=refl,
            codebook=codebook,
            prev_entity_to_track=prev_eval_matches,
        )
        ora = oracle.evaluate_upper_bound(truth_entities=truth_dicts, gnb_configs=gnbs)

        precisions.append(ev.track_precision)
        recalls.append(ev.track_recall)
        if ev.position_rmse_m is not None:
            pos_rmses.append(ev.position_rmse_m)
        if ev.velocity_rmse_mps is not None:
            vel_rmses.append(ev.velocity_rmse_mps)
        dup_rates.append(ev.duplicate_track_rate)
        stale_rates.append(ev.stale_track_rate)
        id_switches_total += ev.identity_switch_count
        if ev.true_mean_snr_db is not None:
            true_snrs.append(ev.true_mean_snr_db)
        if ev.true_min_snr_db is not None:
            true_min_snrs.append(ev.true_min_snr_db)
        if ora["oracle_mean_snr_db"] is not None:
            oracle_snrs.append(float(ora["oracle_mean_snr_db"]))
        outage_events += ev.true_outage_count
        tick_ms_list.append((time.perf_counter() - t_tick0) * 1000.0)

    return {
        "fleet_size": fleet_size,
        "seed": seed,
        "policy": (
            "COOP_WITH_PHASE86_ML"
            if (cooperative and enable_ml)
            else ("COOP_NO_ML" if cooperative else ("INDEP_PREDICTIVE_ML" if enable_ml else "INDEP_REACTIVE"))
        ),
        "steps": steps,
        "dt_s": dt_s,
        "fusion_metrics": {
            "track_precision_mean": round(float(np.mean(precisions)), 4),
            "track_recall_mean": round(float(np.mean(recalls)), 4),
            "pos_rmse_m_mean": round(float(np.mean(pos_rmses)), 4) if pos_rmses else None,
            "vel_rmse_mps_mean": round(float(np.mean(vel_rmses)), 4) if vel_rmses else None,
            "duplicate_track_rate": round(float(np.mean(dup_rates)), 4),
            "stale_track_rate": round(float(np.mean(stale_rates)), 4),
            "confirmation_latency_ticks": first_confirm_tick,
            "identity_switch_total": id_switches_total,
        },
        "network_metrics": {
            "true_mean_snr_db": round(float(np.mean(true_snrs)), 3) if true_snrs else None,
            "true_min_snr_db": round(float(np.min(true_min_snrs)), 3) if true_min_snrs else None,
            "oracle_eval_mean_snr_db": round(float(np.mean(oracle_snrs)), 3) if oracle_snrs else None,
            "outage_entity_ticks": outage_events,
            "handover_count": handovers,
            "mean_counterfactual_gain_db": round(float(np.mean(cf_gains)), 3) if cf_gains else None,
        },
        "cooperation_metrics": {
            "resource_conflicts_resolved": conflicts_resolved,
            "max_gnb_load_observed": max_gnb_load_observed,
            "gnb_capacity_cap": 2,
            "degraded_uav_ticks": degraded_steps,
        },
        "runtime_metrics": {
            "fusion_ms_mean": round(float(np.mean(fusion_ms_list)), 3),
            "allocation_ms_mean": round(float(np.mean(alloc_ms_list)), 3),
            "total_tick_ms_mean": round(float(np.mean(tick_ms_list)), 3),
            "total_tick_ms_p95": round(float(np.percentile(tick_ms_list, 95)), 3),
        },
    }


def run_full_phase9_2_benchmarks() -> Dict[str, Any]:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    vis = GeometricVisibilityKernel()
    refl = ReflectionKernel(vis)
    predictor = CausalPropagationPredictor()

    fleet_sizes = [2, 3, 4, 6]
    seeds = [101, 202]
    steps = 20
    policies = [
        ("INDEP_REACTIVE", False, False),
        ("INDEP_PREDICTIVE_ML", False, True),
        ("COOP_NO_ML", True, False),
        ("COOP_WITH_PHASE86_ML", True, True),
    ]

    episodes: List[Dict[str, Any]] = []
    for n in fleet_sizes:
        for pname, coop, ml in policies:
            for sd in seeds:
                ep = run_single_benchmark_episode(
                    fleet_size=n,
                    seed=sd,
                    cooperative=coop,
                    enable_ml=ml,
                    steps=steps,
                    vis_kernel=vis,
                    refl_kernel=refl,
                    predictor=predictor,
                )
                episodes.append(ep)
        print(f"Completed fleet_size={n}", flush=True)

    # Drone dropout resilience episode (N=3, UAV_01 drops out ticks 8..13)
    dropout_ep = run_single_benchmark_episode(
        fleet_size=3,
        seed=404,
        cooperative=True,
        enable_ml=True,
        steps=steps,
        dropout_uav_tick_window=("UAV_01", 8, 13),
        vis_kernel=vis,
        refl_kernel=refl,
        predictor=predictor,
    )

    # Isolated peak-allocation measurement on representative N=6 episode (not inside timed loop)
    tracemalloc.start()
    run_single_benchmark_episode(
        fleet_size=6,
        seed=909,
        cooperative=True,
        enable_ml=True,
        steps=6,
        vis_kernel=vis,
        refl_kernel=refl,
        predictor=predictor,
    )
    _, peak_bytes = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    # Aggregate summary by (fleet_size, policy)
    summary_rows: List[Dict[str, Any]] = []
    for n in fleet_sizes:
        for pname, _, _ in policies:
            sub = [e for e in episodes if e["fleet_size"] == n and e["policy"] == pname]
            summary_rows.append(
                {
                    "fleet_size": n,
                    "policy": pname,
                    "track_precision": round(float(np.mean([e["fusion_metrics"]["track_precision_mean"] for e in sub])), 4),
                    "track_recall": round(float(np.mean([e["fusion_metrics"]["track_recall_mean"] for e in sub])), 4),
                    "pos_rmse_m": round(float(np.mean([e["fusion_metrics"]["pos_rmse_m_mean"] for e in sub])), 3),
                    "vel_rmse_mps": round(float(np.mean([e["fusion_metrics"]["vel_rmse_mps_mean"] for e in sub])), 3),
                    "true_mean_snr_db": round(float(np.mean([e["network_metrics"]["true_mean_snr_db"] for e in sub])), 3),
                    "oracle_mean_snr_db": round(float(np.mean([e["network_metrics"]["oracle_eval_mean_snr_db"] for e in sub])), 3),
                    "outage_entity_ticks": int(sum(e["network_metrics"]["outage_entity_ticks"] for e in sub)),
                    "handover_count_mean": round(float(np.mean([e["network_metrics"]["handover_count"] for e in sub])), 2),
                    "max_gnb_load": int(max(e["cooperation_metrics"]["max_gnb_load_observed"] for e in sub)),
                    "conflicts_resolved_mean": round(float(np.mean([e["cooperation_metrics"]["resource_conflicts_resolved"] for e in sub])), 2),
                    "tick_ms_mean": round(float(np.mean([e["runtime_metrics"]["total_tick_ms_mean"] for e in sub])), 3),
                }
            )

    payload = {
        "benchmark_version": "phase9_2_v1",
        "fleet_sizes": fleet_sizes,
        "seeds": seeds,
        "steps_per_episode": steps,
        "dt_s": 0.25,
        "peak_memory_mb": round(peak_bytes / (1024 * 1024), 3),
        "summary_table": summary_rows,
        "dropout_resilience_episode": dropout_ep,
        "episodes": episodes,
    }
    out_path = OUT_DIR / "phase9_2_benchmark_results.json"
    out_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return payload


if __name__ == "__main__":
    res = run_full_phase9_2_benchmarks()
    print(f"Benchmark saved. Peak mem: {res['peak_memory_mb']} MB")
    for row in res["summary_table"]:
        print(row)
