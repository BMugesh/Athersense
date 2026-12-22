"""Phase 15 reproducible dual-domain paired benchmarking & Holm-Bonferroni statistics.

Preserves frozen Phase 9.4 UAV artifacts and Phase 11 indoor_wifi baseline report intact.
Evaluates the upgraded Phase 13-14 Indoor Wi-Fi pipeline under BOTH standard and adverse
regimes (dynamic door, AP degradation/outage, dense occupancy, co-channel interference,
and held-out unseen layouts) using strictly causal EKF-derived estimates inside control.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
import sys
import time
import zlib
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
from scipy import stats

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from indoor_wifi.contracts import HumanActor, IndoorTrack, SIMULATION_PROVENANCE
from indoor_wifi.control import (
    DeviceLinkState,
    SafetyConfig,
    apply_deterministic_safety_and_execute,
    optimize_indoor_candidates,
    verify_counterfactual_outcome,
)
from indoor_wifi.environments import get_room_layout
from indoor_wifi.physics_csi import (
    best_beam_for_path,
    compute_room_paths,
    evaluate_link_snr_db,
    simulate_csi_frame,
)
from indoor_wifi.sensing_tracking import (
    CsiMovementDetector,
    MultiObjectEkfTracker,
    evaluate_tracking_against_truth,
    synthesize_indoor_sensor_detections,
)
from indoor_wifi.trajectories import (
    generate_ap_schedule,
    generate_dynamic_obstacles_sequence,
    generate_human_trajectory_sequence,
)


def _jains_fairness(values: Sequence[float]) -> float:
    arr = np.asarray([max(0.0, float(v)) for v in values], dtype=np.float64)
    if len(arr) == 0 or np.sum(arr ** 2) < 1e-12:
        return 1.0
    return float((np.sum(arr) ** 2) / (len(arr) * np.sum(arr ** 2)))


def _pdr_from_snr(snr_db: float) -> float:
    return float(1.0 / (1.0 + math.exp(-(snr_db - 8.5) / 2.2)))


def _throughput_mbps_from_snr(snr_db: float, bw_mhz: float = 20.0) -> float:
    snr_lin = max(0.0, 10.0 ** (snr_db / 10.0))
    return float(min(120.0, 0.72 * bw_mhz * math.log2(1.0 + snr_lin)))


def holm_bonferroni(p_values: Dict[str, float]) -> Dict[str, float]:
    """Apply Holm-Bonferroni step-down multiple-comparison adjustment."""
    items = sorted(p_values.items(), key=lambda kv: kv[1])
    m = len(items)
    adjusted: Dict[str, float] = {}
    running_max = 0.0
    for rank, (name, p) in enumerate(items):
        adj = min(1.0, p * (m - rank))
        running_max = max(running_max, adj)
        adjusted[name] = float(running_max)
    return adjusted


def _paired_stats(a: np.ndarray, b: np.ndarray, seed: int = 42, n_boot: int = 4000) -> Dict[str, Any]:
    diff = b - a
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(diff), size=(n_boot, len(diff)))
    boot_means = np.mean(diff[idx], axis=1)
    if np.allclose(diff, 0.0):
        p_val = 1.0
    else:
        p_val = float(stats.wilcoxon(diff)[1])
    sd = float(np.std(diff, ddof=1)) if len(diff) > 1 else 0.0
    return {
        "n_paired_episodes": int(len(diff)),
        "mean_a": round(float(np.mean(a)), 4),
        "mean_b": round(float(np.mean(b)), 4),
        "mean_diff_b_minus_a": round(float(np.mean(diff)), 4),
        "median_diff_b_minus_a": round(float(np.median(diff)), 4),
        "ci95_low": round(float(np.percentile(boot_means, 2.5)), 4),
        "ci95_high": round(float(np.percentile(boot_means, 97.5)), 4),
        "wilcoxon_p_raw": p_val,
        "paired_cohens_d": round(float(np.mean(diff) / sd) if sd > 1e-9 else 0.0, 4),
        "wins_b": int(np.sum(diff > 1e-9)),
        "ties": int(np.sum(np.abs(diff) <= 1e-9)),
        "losses_b": int(np.sum(diff < -1e-9)),
    }


def _tracks_to_est_actors(tracks: Sequence[IndoorTrack]) -> List[HumanActor]:
    """Convert causal EKF tracks to estimated actor surrogates (strictly zero GT access)."""
    return [
        HumanActor(actor_id=tr.track_id, position_m=tr.position_m, velocity_mps=tr.velocity_mps)
        for tr in tracks
        if tr.lifecycle_state in ("CONFIRMED", "COASTING")
    ]


def _run_indoor_episode(
    *,
    layout_id: str,
    scenario_type: str,
    policy: str,
    seed: int,
    interference_dbm: Optional[float],
    steps: int = 36,
    dt_s: float = 0.25,
) -> Dict[str, Any]:
    layout = get_room_layout(layout_id)
    det_tag = zlib.crc32(f"{layout_id}:{scenario_type}:{seed}".encode("utf-8")) % 10000
    # Matched environmental/sensing RNG across policies (fair paired comparison).
    env_rng = np.random.default_rng(seed * 53 + det_tag)
    actor_seq = generate_human_trajectory_sequence(
        layout=layout, scenario_type=scenario_type, num_steps=steps, dt_s=dt_s, seed=seed
    )
    dyn_obs_seq = generate_dynamic_obstacles_sequence(
        layout=layout, scenario_type=scenario_type, num_steps=steps
    )
    tx_off_seq, avail_seq = generate_ap_schedule(
        layout=layout, scenario_type=scenario_type, num_steps=steps
    )
    tracker = MultiObjectEkfTracker()
    detector = CsiMovementDetector()
    base_cfg = SafetyConfig()

    states: Dict[str, DeviceLinkState] = {}
    ap_map = {ap.ap_id: ap for ap in layout.access_points}
    client_map = dict(layout.client_positions)
    for cid, cpos in layout.client_positions:
        ap0 = layout.access_points[0]
        p0 = compute_room_paths(layout, ap0.position_m, cpos, actors=())
        states[cid] = DeviceLinkState(cid, ap0.ap_id, best_beam_for_path(p0[0], ap0.num_beams))

    snrs: List[float] = []
    pdrs: List[float] = []
    thrs: List[float] = []
    per_dev_thr: Dict[str, List[float]] = {cid: [] for cid, _ in layout.client_positions}
    outage_steps = 0
    switches = 0
    switch_lats: List[float] = []
    tr_hist: List[List[IndoorTrack]] = []
    det_tp = det_fp = det_tn = det_fn = 0

    for k, actors in enumerate(actor_seq):
        t_s = k * dt_s
        dyn_obs = dyn_obs_seq[k]
        tx_off = tx_off_seq[k]
        avail_ovr = avail_seq[k]
        s_dets = synthesize_indoor_sensor_detections(
            timestamp_s=t_s, actors=actors, layout=layout, rng=env_rng, dropout_prob=0.05, clutter_prob=0.06
        )
        tracks = tracker.step(t_s, s_dets)
        tr_hist.append(tracks)
        est_actors = _tracks_to_est_actors(tracks)

        ap_loads: Dict[str, int] = {ap.ap_id: 0 for ap in layout.access_points}
        for st in states.values():
            ap_loads[st.serving_ap_id] = ap_loads.get(st.serving_ap_id, 0) + 1

        for idx, (cid, cpos) in enumerate(layout.client_positions):
            st = states[cid]
            pre_ap = ap_map[st.serving_ap_id]
            pre_tx_off = float(tx_off.get(pre_ap.ap_id, 0.0))
            pre_paths = compute_room_paths(layout, pre_ap.position_m, cpos, actors=actors, extra_obstacles=dyn_obs)
            pre_snr, _, _ = evaluate_link_snr_db(
                pre_ap, pre_paths, st.serving_beam_idx,
                interference_dbm=interference_dbm, tx_power_offset_db=pre_tx_off,
            )

            # Evaluate CSI movement detector on client 0
            if idx == 0:
                frame = simulate_csi_frame(
                    frame_id=f"{layout_id}_{scenario_type}_{policy}_{seed}_{k}",
                    timestamp_s=t_s, layout=layout, ap=pre_ap, client_id=cid, client_pos=cpos,
                    beam_idx=st.serving_beam_idx, actors=actors, rng=env_rng,
                    extra_obstacles=dyn_obs, packet_drop_prob=0.03,
                    interference_dbm=interference_dbm, tx_power_offset_db=pre_tx_off,
                )
                d_out = detector.process_frame(frame)
                if k >= 2:
                    gt_mov = any(math.hypot(a.velocity_mps[0], a.velocity_mps[1]) > 0.2 for a in actors)
                    if d_out.disturbance_detected and gt_mov:
                        det_tp += 1
                    elif d_out.disturbance_detected and not gt_mov:
                        det_fp += 1
                    elif not d_out.disturbance_detected and not gt_mov:
                        det_tn += 1
                    else:
                        det_fn += 1

            if policy == "STATIC":
                dec_ap_id, dec_beam, did_switch, sw_lat = st.serving_ap_id, st.serving_beam_idx, False, 0.0
                incl_refl = True
            else:
                use_pred = policy in (
                    "FULL_INDOOR_AETHERSENSE",
                    "ABL_NO_REFLECTIONS",
                    "ABL_NO_SAFETY_GATE",
                    "ABL_NO_UNCERTAINTY_PENALTY",
                )
                incl_refl = policy != "ABL_NO_REFLECTIONS"
                enable_gate = policy != "ABL_NO_SAFETY_GATE"
                eff_cfg = base_cfg
                if policy == "GREEDY_NON_COOP":
                    eff_cfg = SafetyConfig(load_penalty_per_device_db=0.0)
                elif policy == "ABL_NO_UNCERTAINTY_PENALTY":
                    eff_cfg = SafetyConfig(uncertainty_penalty_weight=0.0)

                # STRICT CAUSAL SEPARATION: operational candidate scoring uses EKF `est_actors`, NEVER GT `actors`!
                cands, risk = optimize_indoor_candidates(
                    layout=layout,
                    client_id=cid,
                    client_pos=cpos,
                    state=st,
                    tracks=tracks,
                    ap_loads=ap_loads,
                    cfg=eff_cfg,
                    timestamp_s=t_s,
                    horizon_s=0.5,
                    extra_obstacles=dyn_obs,
                    include_reflections=incl_refl,
                    use_prediction=use_pred,
                    cur_actors_for_obs_snr=est_actors,
                    interference_dbm=interference_dbm,
                    ap_tx_power_offsets_db=tx_off,
                    ap_availability_override=avail_ovr,
                )
                if policy == "REACTIVE":
                    serving_avail = avail_ovr.get(st.serving_ap_id, pre_ap.available)
                    if serving_avail and pre_snr >= 14.0:
                        cands = [c for c in cands if c.ap_id == st.serving_ap_id and c.beam_idx == st.serving_beam_idx] or cands
                dec, next_st = apply_deterministic_safety_and_execute(
                    decision_id=f"{policy}_{seed}_{k}_{cid}",
                    timestamp_s=t_s,
                    state=st,
                    candidates=cands,
                    risk=risk,
                    cfg=eff_cfg,
                    enable_safety_gate=enable_gate,
                )
                ap_loads[st.serving_ap_id] = max(0, ap_loads[st.serving_ap_id] - 1)
                ap_loads[next_st.serving_ap_id] = ap_loads.get(next_st.serving_ap_id, 0) + 1
                states[cid] = next_st
                dec_ap_id, dec_beam, did_switch, sw_lat = next_st.serving_ap_id, next_st.serving_beam_idx, dec.executed, dec.switching_latency_ms

            sel_ap = ap_map[dec_ap_id]
            sel_tx_off = float(tx_off.get(dec_ap_id, 0.0))
            sel_paths = compute_room_paths(
                layout, sel_ap.position_m, cpos, actors=actors,
                extra_obstacles=dyn_obs, include_reflections=incl_refl,
            )
            act_snr, _, _ = evaluate_link_snr_db(
                sel_ap, sel_paths, dec_beam,
                include_reflections=incl_refl,
                interference_dbm=interference_dbm,
                tx_power_offset_db=sel_tx_off,
            )
            snrs.append(act_snr)
            pdrs.append(_pdr_from_snr(act_snr))
            thr = _throughput_mbps_from_snr(act_snr)
            thrs.append(thr)
            per_dev_thr[cid].append(thr)
            if act_snr < base_cfg.outage_snr_db:
                outage_steps += 1
            if did_switch:
                switches += 1
                switch_lats.append(sw_lat)

    trk_eval = evaluate_tracking_against_truth(tr_hist, actor_seq) if scenario_type != "EMPTY_ROOM" else None
    dev_means = [float(np.mean(v)) for v in per_dev_thr.values()]
    return {
        "layout_id": layout_id,
        "scenario": scenario_type,
        "interference_dbm": interference_dbm,
        "policy": policy,
        "seed": int(seed),
        "mean_snr_db": round(float(np.mean(snrs)), 4),
        "p10_snr_db": round(float(np.percentile(snrs, 10)), 4),
        "min_snr_db": round(float(np.min(snrs)), 4),
        "pdr": round(float(np.mean(pdrs)), 4),
        "mean_throughput_mbps": round(float(np.mean(thrs)), 4),
        "jains_fairness": round(_jains_fairness(dev_means), 4),
        "outage_device_steps": int(outage_steps),
        "switches": int(switches),
        "mean_switch_latency_ms": round(float(np.mean(switch_lats)) if switch_lats else 0.0, 3),
        "det_tp": det_tp,
        "det_fp": det_fp,
        "det_tn": det_tn,
        "det_fn": det_fn,
        "tracking_rmse_m": trk_eval["position_rmse_m"] if trk_eval else None,
        "tracking_recall": trk_eval["match_recall"] if trk_eval else None,
    }


def run_phase15() -> Tuple[Dict[str, Any], Dict[str, Any], Dict[str, Any]]:
    t0 = time.perf_counter()
    policies = (
        "STATIC",
        "REACTIVE",
        "GREEDY_NON_COOP",
        "COOPERATIVE_REACTIVE",
        "FULL_INDOOR_AETHERSENSE",
    )
    ablations = (
        "FULL_INDOOR_AETHERSENSE",
        "ABL_NO_PREDICTION",
        "ABL_NO_REFLECTIONS",
        "ABL_NO_SAFETY_GATE",
        "ABL_NO_UNCERTAINTY_PENALTY",
    )
    all_pols = list(dict.fromkeys(list(policies) + list(ablations)))

    eval_cases = (
        ("LIVING_ROOM", "EMPTY_ROOM", None),
        ("LIVING_ROOM", "SINGLE_PERSON_CROSSING", None),
        ("SMART_OFFICE", "MULTI_PERSON", None),
        ("INDUSTRIAL_BAY", "DENSE_OCCUPANCY", -80.0),
        ("CONFERENCE_ROOM", "DOOR_OBSTRUCTION", -78.0),
        ("CORRIDOR_LAB", "AP_DEGRADATION", -75.0),
    )
    seeds = (301, 302, 303, 304, 305)

    episodes: List[Dict[str, Any]] = []
    for lid, sc, intf in eval_cases:
        for sd in seeds:
            for pol in all_pols:
                episodes.append(
                    _run_indoor_episode(
                        layout_id=lid, scenario_type=sc, policy=pol, seed=sd, interference_dbm=intf
                    )
                )

    def _summarize(pol_list: Sequence[str]) -> Dict[str, Any]:
        out: Dict[str, Any] = {}
        for pol in pol_list:
            sub = [e for e in episodes if e["policy"] == pol]
            tp = sum(e["det_tp"] for e in sub)
            fp = sum(e["det_fp"] for e in sub)
            fn = sum(e["det_fn"] for e in sub)
            prec = tp / max(1, tp + fp)
            rec = tp / max(1, tp + fn)
            f1 = 2 * prec * rec / max(1e-9, prec + rec)
            rmses = [e["tracking_rmse_m"] for e in sub if e["tracking_rmse_m"] is not None]
            out[pol] = {
                "episodes": len(sub),
                "mean_snr_db": round(float(np.mean([e["mean_snr_db"] for e in sub])), 4),
                "p10_snr_db": round(float(np.mean([e["p10_snr_db"] for e in sub])), 4),
                "min_snr_db": round(float(np.mean([e["min_snr_db"] for e in sub])), 4),
                "pdr": round(float(np.mean([e["pdr"] for e in sub])), 4),
                "mean_throughput_mbps": round(float(np.mean([e["mean_throughput_mbps"] for e in sub])), 4),
                "jains_fairness": round(float(np.mean([e["jains_fairness"] for e in sub])), 4),
                "total_outage_device_steps": int(sum(e["outage_device_steps"] for e in sub)),
                "mean_switches": round(float(np.mean([e["switches"] for e in sub])), 4),
                "movement_f1": round(f1, 4),
                "tracking_rmse_m": round(float(np.mean(rmses)) if rmses else 0.0, 4),
            }
        return out

    indoor_policy_summary = _summarize(policies)
    indoor_ablation_summary = _summarize(ablations)

    def _vec(pol: str, metric: str) -> np.ndarray:
        return np.asarray([e[metric] for e in episodes if e["policy"] == pol], dtype=np.float64)

    indoor_paired: Dict[str, Dict[str, Any]] = {
        "full_vs_static_mean_snr_db": _paired_stats(_vec("STATIC", "mean_snr_db"), _vec("FULL_INDOOR_AETHERSENSE", "mean_snr_db")),
        "full_vs_static_p10_snr_db": _paired_stats(_vec("STATIC", "p10_snr_db"), _vec("FULL_INDOOR_AETHERSENSE", "p10_snr_db")),
        "full_vs_reactive_mean_snr_db": _paired_stats(_vec("REACTIVE", "mean_snr_db"), _vec("FULL_INDOOR_AETHERSENSE", "mean_snr_db")),
        "full_vs_reactive_p10_snr_db": _paired_stats(_vec("REACTIVE", "p10_snr_db"), _vec("FULL_INDOOR_AETHERSENSE", "p10_snr_db")),
        "full_vs_greedy_fairness": _paired_stats(_vec("GREEDY_NON_COOP", "jains_fairness"), _vec("FULL_INDOOR_AETHERSENSE", "jains_fairness")),
        "full_vs_coop_reactive_mean_snr_db": _paired_stats(_vec("COOPERATIVE_REACTIVE", "mean_snr_db"), _vec("FULL_INDOOR_AETHERSENSE", "mean_snr_db")),
        "full_vs_no_reflections_mean_snr_db": _paired_stats(_vec("ABL_NO_REFLECTIONS", "mean_snr_db"), _vec("FULL_INDOOR_AETHERSENSE", "mean_snr_db")),
        "full_vs_no_safety_gate_switches": _paired_stats(_vec("ABL_NO_SAFETY_GATE", "switches"), _vec("FULL_INDOOR_AETHERSENSE", "switches")),
        "full_vs_no_uncertainty_mean_snr_db": _paired_stats(_vec("ABL_NO_UNCERTAINTY_PENALTY", "mean_snr_db"), _vec("FULL_INDOOR_AETHERSENSE", "mean_snr_db")),
    }
    raw_p = {k: v["wilcoxon_p_raw"] for k, v in indoor_paired.items()}
    adj_p = holm_bonferroni(raw_p)
    for k, v in indoor_paired.items():
        v["wilcoxon_p_holm_bonferroni"] = adj_p[k]

    # Per-scenario breakdown for adverse regimes
    indoor_by_scenario: Dict[str, Dict[str, Any]] = {}
    for lid, sc, intf in eval_cases:
        key = f"{lid}:{sc}"
        indoor_by_scenario[key] = {
            "interference_dbm": intf,
            "policies": {
                pol: {
                    "mean_snr_db": round(float(np.mean([e["mean_snr_db"] for e in episodes if e["layout_id"] == lid and e["scenario"] == sc and e["policy"] == pol])), 3),
                    "p10_snr_db": round(float(np.mean([e["p10_snr_db"] for e in episodes if e["layout_id"] == lid and e["scenario"] == sc and e["policy"] == pol])), 3),
                    "outage_steps_sum": int(sum(e["outage_device_steps"] for e in episodes if e["layout_id"] == lid and e["scenario"] == sc and e["policy"] == pol)),
                    "switches_mean": round(float(np.mean([e["switches"] for e in episodes if e["layout_id"] == lid and e["scenario"] == sc and e["policy"] == pol])), 2),
                }
                for pol in policies
            },
        }

    # Read-only consolidation of frozen UAV Phase 9.4 paired statistical proofs + Holm-Bonferroni
    p94_stat = json.loads((PROJECT_ROOT / "simulation" / "outputs" / "phase9_4" / "phase9_4_statistical_analysis.json").read_text(encoding="utf-8"))
    uav_selected_p: Dict[str, float] = {}
    uav_family_details: Dict[str, Any] = {}
    for sc_id, sc_comps in (p94_stat.get("primary_n4_paired_comparisons") or {}).items():
        if not isinstance(sc_comps, dict):
            continue
        for comp_key, comp_val in sc_comps.items():
            metrics = comp_val.get("metrics") if isinstance(comp_val.get("metrics"), dict) else comp_val
            for mk in ("min_snr_db", "mean_snr_db", "capacity_violations"):
                mo = metrics.get(mk)
                if isinstance(mo, dict):
                    pv = mo.get("wilcoxon_p_value")
                    if pv is None:
                        pv = mo.get("wilcoxon_p")
                    if isinstance(pv, (int, float)):
                        label = f"{sc_id}::{comp_key}::{mk}"
                        uav_selected_p[label] = float(pv)
                        uav_family_details[label] = {
                            "mean_diff_a_minus_b": mo.get("mean_diff_a_minus_b", mo.get("mean_diff")),
                            "ci95": mo.get("bootstrap_95ci", mo.get("ci95")),
                            "cohens_d": mo.get("paired_cohens_d", mo.get("cohens_d")),
                            "wilcoxon_p_raw": float(pv),
                        }
    if uav_selected_p:
        uav_adj = holm_bonferroni(uav_selected_p)
        for k, val in uav_adj.items():
            uav_family_details[k]["wilcoxon_p_holm_bonferroni"] = val

    uav_ablation_summary = {}
    for comp_key, comp_val in (p94_stat.get("ablation_comparisons") or {}).items():
        ms = comp_val.get("metrics") or {}
        uav_ablation_summary[comp_key] = {
            "n_paired_runs": comp_val.get("n_paired_runs"),
            "mean_snr_diff_db": (ms.get("mean_snr_db") or {}).get("mean_diff_a_minus_b"),
            "min_snr_diff_db": (ms.get("min_snr_db") or {}).get("mean_diff_a_minus_b"),
            "cap_viol_diff": (ms.get("capacity_violations") or {}).get("mean_diff_a_minus_b"),
            "latency_p95_diff_ms": (ms.get("tick_latency_p95_ms") or {}).get("mean_diff_a_minus_b"),
        }

    runtime_s = round(time.perf_counter() - t0, 3)
    bench_out = {
        "phase": "PHASE_15_SCIENTIFIC_BENCHMARKING",
        "provenance": "SIMULATION_ONLY_PAIRED_BENCHMARK",
        "real_hardware": False,
        "runtime_seconds": runtime_s,
        "indoor_experiment": {
            "experimental_unit": "episode (matched layout, scenario, interference, seed)",
            "seeds": list(seeds),
            "cases": [{"layout_id": l, "scenario": s, "interference_dbm": i} for l, s, i in eval_cases],
            "strict_no_gt_in_control": True,
            "policy_summary": indoor_policy_summary,
            "by_scenario": indoor_by_scenario,
        },
        "uav_phase9_4_reference": {
            "frozen_source": "simulation/outputs/phase9_4/phase9_4_statistical_analysis.json",
            "episode_counts": p94_stat.get("episode_counts"),
            "frozen_artifacts_modified": False,
        },
    }
    ablation_out = {
        "phase": "PHASE_15_ABLATIONS",
        "provenance": "SIMULATION_ONLY",
        "real_hardware": False,
        "indoor_ablation_summary": indoor_ablation_summary,
        "uav_phase9_4_ablation_summary": uav_ablation_summary,
    }
    stat_out = {
        "phase": "PHASE_15_STATISTICAL_ANALYSIS",
        "multiple_comparison_method": "Holm-Bonferroni step-down",
        "indoor_paired_comparisons": indoor_paired,
        "uav_family_size_corrected": len(uav_family_details),
        "uav_pairwise_holm_bonferroni": uav_family_details,
    }

    (PROJECT_ROOT / "PHASE_15_BENCHMARK_RESULTS.json").write_text(json.dumps(bench_out, indent=2), encoding="utf-8")
    (PROJECT_ROOT / "PHASE_15_ABLATION_RESULTS.json").write_text(json.dumps(ablation_out, indent=2), encoding="utf-8")
    (PROJECT_ROOT / "PHASE_15_STATISTICAL_ANALYSIS.json").write_text(json.dumps(stat_out, indent=2), encoding="utf-8")
    return bench_out, ablation_out, stat_out


if __name__ == "__main__":
    b, a, s = run_phase15()
    print(
        json.dumps(
            {
                "runtime_seconds": b["runtime_seconds"],
                "indoor_policy_summary": b["indoor_experiment"]["policy_summary"],
                "indoor_paired_key_stats": {
                    k: {
                        "diff": v["mean_diff_b_minus_a"],
                        "p_raw": v["wilcoxon_p_raw"],
                        "p_holm": v["wilcoxon_p_holm_bonferroni"],
                        "d": v["paired_cohens_d"],
                    }
                    for k, v in s["indoor_paired_comparisons"].items()
                },
                "uav_family_size_corrected": s["uav_family_size_corrected"],
            },
            indent=2,
        )
    )
