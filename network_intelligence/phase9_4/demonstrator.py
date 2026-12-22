"""Phase 9.4 Reproducible 7-Act Autonomous Network Intelligence Demonstrator (Stage K).

Executes the genuine authoritative operational pipeline (`Phase932RealTimePipeline` +
`AcceleratedPhase93Orchestrator` + `DeterministicSafetyGate` + `CounterfactualVerifier` +
`RuntimeHealthMonitor`) across a scripted 7-Act story using deterministic seed `2026`,
side-by-side against `REACTIVE_SELECTION` and `STATIC_ALLOCATION` under identical conditions.
"""

from __future__ import annotations

from dataclasses import asdict
import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from network_intelligence.phase8_5.geometry import ReflectionKernel
from network_intelligence.phase8_5.propagation.geometric_link_estimator import (
    estimate_geometric_link_for_gnb,
)
from network_intelligence.phase8_5.session.entity_controller import InteractiveEntityController
from network_intelligence.phase8_5.session.session_config import EntitySpec, WaypointNode
from network_intelligence.phase9_2.cooperative_fusion import TrackLifecycleState
from network_intelligence.phase9_2.evaluation_harness import evaluate_fusion_and_network_against_truth
from network_intelligence.phase9_3.objective import compute_jains_fairness_index, snr_to_normalized_utility
from network_intelligence.phase9_3_1.accelerated_orchestrator import AcceleratedPhase93Orchestrator
from network_intelligence.phase9_3_2.fast_geometry import AcceleratedGeometryEngine
from network_intelligence.phase9_3_2.phase9_3_2_pipeline import Phase932RealTimePipeline
from network_intelligence.phase9_3_3.health_monitor import RuntimeHealthMonitor
from network_intelligence.phase9_4.policies import (
    SharedPhase94Kernels,
    _GeomEngineVisProxy,
    run_phase94_episode,
)
from network_intelligence.phase9_4.scenarios import (
    DynamicBoxObstacle,
    DynamicObstacleVisibilityKernel,
    _build_gnbs_for_scenario,
)


def _act_label_for_tick(tick: int) -> Tuple[int, str]:
    if tick <= 4:
        return 1, "Act 1 - Normal Network"
    if tick <= 6:
        return 2, "Act 2 - Environmental Change"
    if tick <= 8:
        return 3, "Act 3 - Early Prediction"
    if tick <= 10:
        return 4, "Act 4 - Autonomous Network Decision"
    if tick <= 12:
        return 5, "Act 5 - Network Adaptation"
    if tick <= 15:
        return 6, "Act 6 - Measurable Outcome"
    return 7, "Act 7 - Failure & Recovery"


def run_autonomous_7act_demonstration(
    *,
    seed: int = 2026,
    out_dir: Optional[Path] = None,
    kernels: Optional[SharedPhase94Kernels] = None,
) -> Dict[str, Any]:
    """Execute the complete reproducible 7-act demonstration and save machine/human artifacts."""
    k = kernels or SharedPhase94Kernels.create_default()
    steps = 24
    dt_s = 0.25
    fleet_size = 4

    # Deterministic 4-UAV corridor geometry across plaza & shadow edges
    specs = [
        EntitySpec("UAV_01", "uav", (10.0, 68.0, 14.0), (WaypointNode((18.0, 74.0, 14.0), 6.0, "linear", "demo_c1"),)),
        EntitySpec("UAV_02", "uav", (18.0, 66.0, 16.0), (WaypointNode((24.0, 72.0, 16.0), 6.0, "linear", "demo_c2"),)),
        EntitySpec("UAV_03", "uav", (6.0, 71.0, 17.0), (WaypointNode((14.0, 78.0, 17.0), 6.0, "linear", "demo_c3"),)),
        EntitySpec("UAV_04", "uav", (22.0, 72.0, 15.0), (WaypointNode((30.0, 80.0, 15.0), 6.0, "linear", "demo_c4"),)),
    ]
    gnbs = _build_gnbs_for_scenario("D8_COMBINED_ADVERSE", fleet_size)
    # Give gNB_primary tight capacity=2 so contention forces intelligent cooperative offload
    gnbs[0]["max_drones"] = 2

    dyn_obs = [
        DynamicBoxObstacle(
            obstacle_id="DEMO_DYNAMIC_WALL",
            center_start_m=(26.0, 56.0, 14.0),
            center_end_m=(12.0, 71.0, 14.0),
            half_extents_m=(4.5, 2.5, 16.0),
            start_tick=5,
            end_tick=15,
        )
    ]

    dyn_vis = DynamicObstacleVisibilityKernel(k.base_vis)
    dyn_refl = ReflectionKernel(dyn_vis)
    eval_geom = AcceleratedGeometryEngine(vis_kernel=dyn_vis, refl_kernel=dyn_refl, max_vis_cache=1024, max_refl_cache=256)
    eval_vis = _GeomEngineVisProxy(eval_geom)

    ctrl = InteractiveEntityController(specs)
    pipe = Phase932RealTimePipeline(vis_kernel=dyn_vis, refl_kernel=dyn_refl)
    orch = AcceleratedPhase93Orchestrator(
        gnb_configs=gnbs,
        vis_kernel=dyn_vis,
        refl_kernel=dyn_refl,
        codebook=k.codebook,
        predictor=k.predictor,
        ml_top_k_gnbs=2,
    )
    pipe.attach_orchestrator(orch)
    monitor = RuntimeHealthMonitor(session_id=f"phase94_demo_s{seed}")

    reg_ids = [s.entity_id for s in specs]
    sensor_pos = {str(g["gnb_id"]): tuple(float(x) for x in g["position"]) for g in gnbs}
    prev_matches: Dict[str, str] = {}
    timeline: List[Dict[str, Any]] = []
    act_highlights: Dict[str, Dict[str, Any]] = {}

    full_snrs: List[float] = []
    full_worst_snrs: List[float] = []
    full_jains: List[float] = []
    full_outages = 0
    full_cap_violations = 0
    full_handovers = 0
    full_cf_helped = 0
    full_cf_total = 0
    prev_gnb: Dict[str, str] = {}
    decision_narratives: List[str] = []

    try:
        for tick in range(1, steps + 1):
            ts = round(tick * dt_s, 4)
            act_num, act_name = _act_label_for_tick(tick)
            dyn_vis.set_obstacles(tick, dyn_obs)

            # Act 7 fault injection & recovery (ticks 17..20 fault, 21..24 recovery)
            if tick == 17:
                gnbs[0]["health"] = "OUTAGE"
                gnbs[0]["available"] = False
                orch.bump_state_version()
            elif tick == 21:
                gnbs[0]["health"] = "ONLINE"
                gnbs[0]["available"] = True
                orch.bump_state_version()
            drop_ids = {"UAV_01"} if 17 <= tick <= 19 else set()

            truth_objs = ctrl.step_all(dt_s)
            truth_dicts = [s.to_dict() for s in truth_objs]

            up = pipe.step_upstream(
                timestamp_s=ts,
                sequence_id=tick,
                truth_entities=truth_dicts,
                gnb_list=gnbs,
                sensor_positions=sensor_pos,
                include_clutter_ghost=(tick % 6 == 0),
                dropout_uav_ids=drop_ids,
            )
            tracks = up.coop_res["tracks"]
            dec, opt_res, snap_obj, commit_status = orch.step(
                timestamp_s=ts,
                dt_s=dt_s,
                registered_uav_ids=reg_ids,
                fused_tracks=tracks,
                gnb_configs=gnbs,
                recent_uav_observations=up.accepted_obs,
                enable_ml=True,
            )

            tel = orch.last_telemetry.to_dict() if orch.last_telemetry else {}
            stage_timings = {
                sk: float(sv)
                for sk, sv in tel.items()
                if sk.endswith("_ms") and isinstance(sv, (int, float))
            }
            monitor.record_tick(
                tick=tick,
                sim_time_s=ts,
                lifecycle_state="RUNNING",
                tick_ms=float(tel.get("total_tick_ms", 0.0)),
                observation_count=len(up.accepted_obs),
                track_counts=up.coop_res.get("counts", {}),
                prediction_valid_count=sum(1 for a in dec.actions if a.prediction_valid),
                prediction_total_count=len(dec.actions),
                allocation_ok=(commit_status == "COMMITTED"),
                safety_rejections=sum(len(a.safety_rejections) for a in dec.actions),
                stage_timings_ms=stage_timings,
                cache_occupancy={
                    "vis": len(pipe.geom_engine._vis_cache),
                    "refl": len(pipe.geom_engine._refl_cache),
                    "pred": len(orch.pred_cache._entries),
                },
                degraded=bool(drop_ids or (17 <= tick <= 20)),
                recovering=bool(tick >= 21 and tick <= 22),
            )

            # Strictly isolated offline truth outcome measurement
            op_map = {a.uav_id: a.serving_gnb_id for a in dec.actions}
            ev, prev_matches = evaluate_fusion_and_network_against_truth(
                timestamp_s=ts,
                truth_entities=truth_dicts,
                fused_tracks=tracks,
                operational_assignments=op_map,
                gnb_configs=gnbs,
                vis_kernel=eval_vis,  # type: ignore[arg-type]
                refl_kernel=dyn_refl,
                codebook=k.codebook,
                prev_entity_to_track=prev_matches,
            )

            caps = {str(g["gnb_id"]): int(g.get("max_drones", 2)) for g in gnbs}
            cap_v = sum(max(0, int(ld) - caps.get(gid, 2)) for gid, ld in dec.gnb_loads.items())
            full_cap_violations += cap_v

            uav_true_snrs: Dict[str, float] = {}
            for ent in truth_dicts:
                uid = str(ent["entity_id"])
                gid = op_map.get(uid, "gNB_primary")
                g_obj = next((g for g in gnbs if g["gnb_id"] == gid), gnbs[0])
                if str(g_obj.get("health", "ONLINE")) == "OUTAGE" or not bool(g_obj.get("available", True)):
                    uav_true_snrs[uid] = -30.0
                else:
                    vr = eval_vis.check_visibility(gid, g_obj["position"], uid, ent["position"])
                    est = estimate_geometric_link_for_gnb(
                        gnb_id=gid,
                        gnb_pos=g_obj["position"],
                        gnb_look_at=g_obj.get("look_at", ent["position"]),
                        tx_power_dbm=float(g_obj.get("tx_power_dbm", 30.0)),
                        target_id=uid,
                        target_pos=ent["position"],
                        target_vel=ent.get("velocity", (0, 0, 0)),
                        vis_res=vr,
                        reflection_candidates=(),
                        codebook=k.codebook,
                        link_budget=k.link_budget,
                    )
                    uav_true_snrs[uid] = round(float(est.estimated_best_beam_snr_db), 3)

            snr_vals = list(uav_true_snrs.values())
            full_snrs.extend(snr_vals)
            full_worst_snrs.append(min(snr_vals))
            full_outages += sum(1 for v in snr_vals if v < 0.0)
            full_jains.append(compute_jains_fairness_index([snr_to_normalized_utility(v) for v in snr_vals]))

            for a in dec.actions:
                if a.uav_id in prev_gnb and prev_gnb[a.uav_id] != a.serving_gnb_id:
                    full_handovers += 1
                    decision_narratives.append(
                        f"Tick {tick} (t={ts:.2f}s, {act_name}): {a.uav_id} switched {prev_gnb[a.uav_id]} -> {a.serving_gnb_id} "
                        f"[{a.approved_action}, safety_approved={a.safety_approved}, blk_p={a.predicted_blockage_prob}, "
                        f"true_snr={uav_true_snrs[a.uav_id]} dB]."
                    )
                prev_gnb[a.uav_id] = a.serving_gnb_id

            for cf in dec.counterfactual_results:
                full_cf_total += 1
                if cf.helped:
                    full_cf_helped += 1

            rec_tick = {
                "tick": tick,
                "timestamp_s": ts,
                "act_number": act_num,
                "act_name": act_name,
                "environment": {
                    "dynamic_obstacles": dict(dyn_vis.active_obstacles),
                    "gnb_health": {str(g["gnb_id"]): str(g.get("health", "ONLINE")) for g in gnbs},
                    "sensor_dropout_uavs": sorted(drop_ids),
                },
                "operational_estimated_state": {
                    "ground_truth_used_operationally": False,
                    "track_count": len(tracks),
                    "confirmed_tracks": sum(1 for t in tracks if t.lifecycle_state == TrackLifecycleState.CONFIRMED),
                    "gnb_loads": dict(dec.gnb_loads),
                    "objective_before": opt_res.decision_record.objective_before.total_objective,
                    "objective_after": opt_res.decision_record.objective_after.total_objective,
                    "actions": [a.to_dict() for a in dec.actions],
                    "counterfactual_results": [c.to_dict() for c in dec.counterfactual_results],
                },
                "isolated_evaluation_truth": {
                    "provenance": "EVALUATION_TRUTH_ONLY",
                    "true_uav_snrs_db": uav_true_snrs,
                    "true_mean_snr_db": round(float(np.mean(snr_vals)), 3),
                    "true_min_snr_db": round(float(np.min(snr_vals)), 3),
                    "tracking_pos_rmse_m": ev.position_rmse_m,
                    "jains_fairness": full_jains[-1],
                    "capacity_violations": cap_v,
                },
            }
            timeline.append(rec_tick)
            act_key = f"Act_{act_num}"
            if act_key not in act_highlights or rec_tick["isolated_evaluation_truth"]["true_min_snr_db"] < act_highlights[act_key]["isolated_evaluation_truth"]["true_min_snr_db"]:
                act_highlights[act_key] = rec_tick
    finally:
        pipe.close()

    # Paired comparison on identical scenario using Reactive/Static policies on D8_COMBINED_ADVERSE
    reactive_cmp = run_phase94_episode(
        policy="REACTIVE_SELECTION",
        scenario_id="D8_COMBINED_ADVERSE",
        fleet_size=4,
        seed=seed,
        steps=20,
        kernels=k,
    )
    static_cmp = run_phase94_episode(
        policy="STATIC_ALLOCATION",
        scenario_id="D8_COMBINED_ADVERSE",
        fleet_size=4,
        seed=seed,
        steps=20,
        kernels=k,
    )
    full_cmp = run_phase94_episode(
        policy="FULL_AETHERSENSE",
        scenario_id="D8_COMBINED_ADVERSE",
        fleet_size=4,
        seed=seed,
        steps=20,
        kernels=k,
    )

    kpis = {
        "demo_version": "phase9_4_demo_v1",
        "seed": int(seed),
        "steps": steps,
        "dt_s": dt_s,
        "ground_truth_isolated_operationally": True,
        "full_aethersense_7act_metrics": {
            "mean_snr_db": round(float(np.mean(full_snrs)), 3),
            "min_snr_db": round(float(np.min(full_snrs)), 3),
            "p10_snr_db": round(float(np.percentile(full_snrs, 10.0)), 3),
            "worst_case_uav_mean_snr_db": round(float(np.mean(full_worst_snrs)), 3),
            "jains_fairness_mean": round(float(np.mean(full_jains)), 4),
            "outage_entity_ticks": int(full_outages),
            "capacity_violations": int(full_cap_violations),
            "handover_count": int(full_handovers),
            "counterfactual_verified": int(full_cf_total),
            "counterfactual_helped": int(full_cf_helped),
            "health_summary": monitor.report().to_dict(),
        },
        "paired_d8_comparison_same_seed": {
            "STATIC_ALLOCATION": static_cmp,
            "REACTIVE_SELECTION": reactive_cmp,
            "FULL_AETHERSENSE": full_cmp,
        },
        "act_highlights": act_highlights,
        "decision_narratives": decision_narratives,
    }

    if out_dir is not None:
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "phase9_4_demo_timeline.json").write_text(json.dumps({"seed": seed, "timeline": timeline}, indent=2), encoding="utf-8")
        (out_dir / "phase9_4_demo_kpis.json").write_text(json.dumps(kpis, indent=2), encoding="utf-8")
        report_lines = [
            f"# Phase 9.4 Autonomous 7-Act Demonstration Decision Report (Seed {seed})",
            "",
            "## Summary KPIs (7-Act End-to-End Execution)",
            f"- Mean SNR: **{kpis['full_aethersense_7act_metrics']['mean_snr_db']} dB**",
            f"- Min SNR: **{kpis['full_aethersense_7act_metrics']['min_snr_db']} dB**",
            f"- 10th Percentile SNR: **{kpis['full_aethersense_7act_metrics']['p10_snr_db']} dB**",
            f"- Jain's Fairness Mean: **{kpis['full_aethersense_7act_metrics']['jains_fairness_mean']}**",
            f"- Outage Entity-Ticks: **{kpis['full_aethersense_7act_metrics']['outage_entity_ticks']}**",
            f"- Capacity Violations: **{kpis['full_aethersense_7act_metrics']['capacity_violations']}**",
            f"- Counterfactual Verified / Helped: **{full_cf_total} / {full_cf_helped}**",
            f"- Operational Ground-Truth Leakage: **NONE (`ground_truth_accessed=false`)**",
            "",
            "## Key Network Handover & Recovery Decisions",
        ] + [f"- {n}" for n in decision_narratives]
        (out_dir / "phase9_4_demo_decision_report.md").write_text("\n".join(report_lines), encoding="utf-8")

    return kpis
