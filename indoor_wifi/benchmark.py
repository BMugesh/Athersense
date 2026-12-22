"""Reproducible indoor Wi-Fi CSI sensing, tracking, forecasting & control benchmark.

Writes strictly simulated evidence (`provenance = "SIMULATED_INDOOR_WIFI_CSI"`,
`real_hardware = False`) to `indoor_wifi/outputs/indoor_wifi_benchmark_report.json`.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
import time
import zlib
from typing import Any, Dict, List, Sequence, Tuple

import numpy as np
from scipy import stats

from indoor_wifi.contracts import HumanActor, SIMULATION_PROVENANCE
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
from indoor_wifi.prediction import run_indoor_forecasting_benchmark
from indoor_wifi.sensing_tracking import (
    CsiMovementDetector,
    MultiObjectEkfTracker,
    evaluate_tracking_against_truth,
    synthesize_indoor_sensor_detections,
)
from indoor_wifi.trajectories import generate_human_trajectory_sequence

OUT_DIR = Path(__file__).resolve().parent / "outputs"


def _jains_fairness(values: Sequence[float]) -> float:
    arr = np.asarray([max(0.0, float(v)) for v in values], dtype=np.float64)
    if len(arr) == 0 or np.sum(arr ** 2) < 1e-12:
        return 1.0
    return float((np.sum(arr) ** 2) / (len(arr) * np.sum(arr ** 2)))


def _pdr_from_snr(snr_db: float) -> float:
    # Smooth logistic PER/PDR proxy for 5 GHz MCS-based Wi-Fi link
    return float(1.0 / (1.0 + math.exp(-(snr_db - 8.5) / 2.2)))


def _throughput_mbps_from_snr(snr_db: float, bw_mhz: float = 20.0) -> float:
    snr_lin = max(0.0, 10.0 ** (snr_db / 10.0))
    return float(min(120.0, 0.72 * bw_mhz * math.log2(1.0 + snr_lin)))


def run_sensing_and_tracking_benchmark(seeds: Sequence[int] = (101, 102, 103, 104, 105)) -> Dict[str, Any]:
    """Evaluate CSI movement detector FPR/FNR/F1 and EKF tracking RMSE/MAE."""
    tp = fp = tn = fn = 0
    track_results: List[Dict[str, float]] = []

    configs = (
        ("LIVING_ROOM", "EMPTY_ROOM"),
        ("LIVING_ROOM", "SINGLE_PERSON_CROSSING"),
        ("SMART_OFFICE", "MULTI_PERSON"),
        ("INDUSTRIAL_BAY", "SINGLE_PERSON_CROSSING"),
        ("CONFERENCE_ROOM", "SUDDEN_BLOCKAGE"),
    )
    for lid, sc in configs:
        layout = get_room_layout(lid)
        ap = layout.access_points[0]
        client_id, client_pos = layout.client_positions[0]
        base_paths = compute_room_paths(layout, ap.position_m, client_pos, actors=())
        beam_idx = best_beam_for_path(base_paths[0], ap.num_beams)

        for sd in seeds:
            det_tag = zlib.crc32(f"{lid}:{sc}".encode("utf-8")) % 1000
            rng = np.random.default_rng(sd * 31 + det_tag)
            actor_seq = generate_human_trajectory_sequence(
                layout=layout, scenario_type=sc, num_steps=32, dt_s=0.25, seed=sd
            )
            det = CsiMovementDetector()
            trk = MultiObjectEkfTracker()
            tr_hist = []
            for k, actors in enumerate(actor_seq):
                t_s = k * 0.25
                frame = simulate_csi_frame(
                    frame_id=f"{lid}_{sc}_{sd}_{k}",
                    timestamp_s=t_s,
                    layout=layout,
                    ap=ap,
                    client_id=client_id,
                    client_pos=client_pos,
                    beam_idx=beam_idx,
                    actors=actors,
                    rng=rng,
                    packet_drop_prob=0.05,
                    delay_prob=0.05,
                )
                out = det.process_frame(frame)
                if k >= 2:
                    # Positive label: any moving actor creating measurable dynamic impact in room
                    gt_moving = any(math.hypot(a.velocity_mps[0], a.velocity_mps[1]) > 0.2 for a in actors)
                    if out.disturbance_detected and gt_moving:
                        tp += 1
                    elif out.disturbance_detected and not gt_moving:
                        fp += 1
                    elif not out.disturbance_detected and not gt_moving:
                        tn += 1
                    else:
                        fn += 1

                s_dets = synthesize_indoor_sensor_detections(
                    timestamp_s=t_s, actors=actors, layout=layout, rng=rng, dropout_prob=0.08, clutter_prob=0.08
                )
                tr_hist.append(trk.step(t_s, s_dets))

            if sc != "EMPTY_ROOM":
                track_results.append(evaluate_tracking_against_truth(tr_hist, actor_seq))

    acc = (tp + tn) / max(1, tp + fp + tn + fn)
    prec = tp / max(1, tp + fp)
    rec = tp / max(1, tp + fn)
    f1 = 2 * prec * rec / max(1e-9, prec + rec)
    fpr = fp / max(1, fp + tn)
    fnr = fn / max(1, fn + tp)

    return {
        "movement_detector": {
            "tp": tp, "fp": fp, "tn": tn, "fn": fn,
            "accuracy": round(acc, 4),
            "precision": round(prec, 4),
            "recall": round(rec, 4),
            "f1": round(f1, 4),
            "fpr": round(fpr, 4),
            "fnr": round(fnr, 4),
        },
        "ekf_tracking": {
            "mean_position_rmse_m": round(float(np.mean([r["position_rmse_m"] for r in track_results])), 4),
            "mean_position_mae_m": round(float(np.mean([r["position_mae_m"] for r in track_results])), 4),
            "mean_match_recall": round(float(np.mean([r["match_recall"] for r in track_results])), 4),
            "mean_false_confirmed_tracks": round(float(np.mean([r["false_confirmed_tracks"] for r in track_results])), 4),
        },
    }


def _simulate_policy_episode(
    *,
    layout_id: str,
    scenario_type: str,
    policy: str,
    seed: int,
    steps: int = 36,
    dt_s: float = 0.25,
) -> Dict[str, Any]:
    layout = get_room_layout(layout_id)
    det_tag = zlib.crc32(f"{layout_id}:{scenario_type}:{policy}".encode("utf-8")) % 10000
    rng = np.random.default_rng(seed * 53 + det_tag)
    actor_seq = generate_human_trajectory_sequence(
        layout=layout, scenario_type=scenario_type, num_steps=steps, dt_s=dt_s, seed=seed
    )
    tracker = MultiObjectEkfTracker()
    cfg = SafetyConfig()

    states: Dict[str, DeviceLinkState] = {}
    ap_map = {ap.ap_id: ap for ap in layout.access_points}
    for cid, _ in layout.client_positions:
        ap0 = layout.access_points[0]
        paths0 = compute_room_paths(layout, ap0.position_m, dict(layout.client_positions)[cid], actors=())
        states[cid] = DeviceLinkState(cid, ap0.ap_id, best_beam_for_path(paths0[0], ap0.num_beams))

    snrs: List[float] = []
    rssis: List[float] = []
    pdrs: List[float] = []
    thrs: List[float] = []
    per_dev_thr: Dict[str, List[float]] = {cid: [] for cid, _ in layout.client_positions}
    outage_steps = 0
    switches = 0
    latencies_ms: List[float] = []
    cf_gains: List[float] = []
    cf_avoided = 0

    for k, actors in enumerate(actor_seq):
        t_s = k * dt_s
        s_dets = synthesize_indoor_sensor_detections(
            timestamp_s=t_s, actors=actors, layout=layout, rng=rng, dropout_prob=0.05, clutter_prob=0.05
        )
        tracks = tracker.step(t_s, s_dets)

        ap_loads: Dict[str, int] = {ap.ap_id: 0 for ap in layout.access_points}
        for st in states.values():
            ap_loads[st.serving_ap_id] = ap_loads.get(st.serving_ap_id, 0) + 1

        for cid, cpos in layout.client_positions:
            st = states[cid]
            pre_ap = ap_map[st.serving_ap_id]
            pre_paths = compute_room_paths(layout, pre_ap.position_m, cpos, actors=actors)
            pre_snr, _, _ = evaluate_link_snr_db(pre_ap, pre_paths, st.serving_beam_idx)

            if policy == "STATIC":
                dec_ap_id, dec_beam, did_switch = st.serving_ap_id, st.serving_beam_idx, False
                sw_lat = 0.0
                act_snr, act_rssi, _ = evaluate_link_snr_db(pre_ap, pre_paths, st.serving_beam_idx)
            else:
                use_pred = policy in ("FULL_INDOOR_AETHERSENSE", "ABL_NO_REFLECTIONS", "ABL_NO_SAFETY_GATE")
                incl_refl = policy != "ABL_NO_REFLECTIONS"
                enable_gate = policy != "ABL_NO_SAFETY_GATE"
                eff_cfg = (
                    SafetyConfig(load_penalty_per_device_db=0.0)
                    if policy == "GREEDY_NON_COOP"
                    else cfg
                )
                cands, risk = optimize_indoor_candidates(
                    layout=layout,
                    client_id=cid,
                    client_pos=cpos,
                    state=st,
                    tracks=tracks,
                    ap_loads=ap_loads,
                    cfg=eff_cfg,
                    timestamp_s=t_s,
                    include_reflections=incl_refl,
                    use_prediction=use_pred,
                    cur_actors_for_obs_snr=actors,
                )
                if policy == "REACTIVE":
                    # Reactive only switches after current SNR drops below threshold
                    if pre_snr >= 14.0:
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
                dec_ap_id, dec_beam, did_switch = next_st.serving_ap_id, next_st.serving_beam_idx, dec.executed
                sw_lat = dec.switching_latency_ms
                sel_ap = ap_map[dec_ap_id]
                sel_paths = compute_room_paths(layout, sel_ap.position_m, cpos, actors=actors, include_reflections=incl_refl)
                act_snr, act_rssi, _ = evaluate_link_snr_db(sel_ap, sel_paths, dec_beam, include_reflections=incl_refl)
                if did_switch:
                    cf = verify_counterfactual_outcome(
                        decision=dec,
                        pre_switch_snr_db=pre_snr,
                        actual_post_snr_db=act_snr,
                        expected_no_switch_snr_db=pre_snr,
                    )
                    cf_gains.append(cf.snr_gain_vs_stay_db)
                    if cf.outage_avoided:
                        cf_avoided += 1

            snrs.append(act_snr)
            rssis.append(act_rssi)
            pdrs.append(_pdr_from_snr(act_snr))
            thr = _throughput_mbps_from_snr(act_snr)
            thrs.append(thr)
            per_dev_thr[cid].append(thr)
            if act_snr < 5.0:
                outage_steps += 1
            if did_switch:
                switches += 1
                latencies_ms.append(sw_lat)

    dev_means = [float(np.mean(v)) for v in per_dev_thr.values()]
    return {
        "layout_id": layout_id,
        "scenario": scenario_type,
        "policy": policy,
        "seed": int(seed),
        "mean_snr_db": round(float(np.mean(snrs)), 4),
        "p10_snr_db": round(float(np.percentile(snrs, 10)), 4),
        "min_snr_db": round(float(np.min(snrs)), 4),
        "mean_rssi_dbm": round(float(np.mean(rssis)), 4),
        "pdr": round(float(np.mean(pdrs)), 4),
        "mean_throughput_mbps": round(float(np.mean(thrs)), 4),
        "jains_fairness": round(_jains_fairness(dev_means), 4),
        "outage_device_steps": outage_steps,
        "outage_duration_s": round(outage_steps * dt_s, 3),
        "switches": switches,
        "mean_switch_latency_ms": round(float(np.mean(latencies_ms)) if latencies_ms else 0.0, 3),
        "mean_cf_gain_db": round(float(np.mean(cf_gains)) if cf_gains else 0.0, 4),
        "cf_outages_avoided": cf_avoided,
    }


def _paired_ci_and_p(a: np.ndarray, b: np.ndarray, seed: int = 42) -> Dict[str, Any]:
    diff = b - a
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(diff), size=(2000, len(diff)))
    bm = np.mean(diff[idx], axis=1)
    p_val = 1.0 if np.allclose(diff, 0.0) else float(stats.wilcoxon(diff)[1])
    sd = float(np.std(diff, ddof=1)) if len(diff) > 1 else 0.0
    return {
        "mean_diff_b_minus_a": round(float(np.mean(diff)), 4),
        "ci95_low": round(float(np.percentile(bm, 2.5)), 4),
        "ci95_high": round(float(np.percentile(bm, 97.5)), 4),
        "wilcoxon_p": p_val,
        "cohens_d": round(float(np.mean(diff) / sd) if sd > 1e-9 else 0.0, 4),
    }


def run_full_indoor_benchmark(output_path: Path = OUT_DIR / "indoor_wifi_benchmark_report.json") -> Dict[str, Any]:
    """Execute full reproducible indoor Wi-Fi CSI sensing, forecasting & control benchmark."""
    t0 = time.perf_counter()
    sensing_trk = run_sensing_and_tracking_benchmark()
    forecast = run_indoor_forecasting_benchmark()

    policies = (
        "STATIC",
        "REACTIVE",
        "GREEDY_NON_COOP",
        "COOPERATIVE_REACTIVE",
        "FULL_INDOOR_AETHERSENSE",
        "ABL_NO_PREDICTION",
        "ABL_NO_REFLECTIONS",
        "ABL_NO_SAFETY_GATE",
    )
    eval_cases = (
        ("LIVING_ROOM", "EMPTY_ROOM"),
        ("LIVING_ROOM", "SINGLE_PERSON_CROSSING"),
        ("SMART_OFFICE", "MULTI_PERSON"),
        ("INDUSTRIAL_BAY", "MULTI_PERSON"),
        ("CONFERENCE_ROOM", "MULTI_PERSON"),
        ("CORRIDOR_LAB", "SUDDEN_BLOCKAGE"),
    )
    seeds = (201, 202, 203, 204, 205)

    episodes: List[Dict[str, Any]] = []
    for lid, sc in eval_cases:
        for sd in seeds:
            for pol in policies:
                episodes.append(
                    _simulate_policy_episode(layout_id=lid, scenario_type=sc, policy=pol, seed=sd)
                )

    summary_by_policy: Dict[str, Dict[str, float]] = {}
    for pol in policies:
        sub = [e for e in episodes if e["policy"] == pol]
        summary_by_policy[pol] = {
            "episodes": len(sub),
            "mean_snr_db": round(float(np.mean([e["mean_snr_db"] for e in sub])), 4),
            "p10_snr_db": round(float(np.mean([e["p10_snr_db"] for e in sub])), 4),
            "min_snr_db": round(float(np.mean([e["min_snr_db"] for e in sub])), 4),
            "pdr": round(float(np.mean([e["pdr"] for e in sub])), 4),
            "mean_throughput_mbps": round(float(np.mean([e["mean_throughput_mbps"] for e in sub])), 4),
            "jains_fairness": round(float(np.mean([e["jains_fairness"] for e in sub])), 4),
            "total_outage_device_steps": int(sum(e["outage_device_steps"] for e in sub)),
            "mean_switches": round(float(np.mean([e["switches"] for e in sub])), 4),
        }

    def _vec(pol: str, metric: str) -> np.ndarray:
        return np.asarray([e[metric] for e in episodes if e["policy"] == pol], dtype=np.float64)

    paired_stats = {
        "full_vs_static_mean_snr_db": _paired_ci_and_p(_vec("STATIC", "mean_snr_db"), _vec("FULL_INDOOR_AETHERSENSE", "mean_snr_db")),
        "full_vs_static_p10_snr_db": _paired_ci_and_p(_vec("STATIC", "p10_snr_db"), _vec("FULL_INDOOR_AETHERSENSE", "p10_snr_db")),
        "full_vs_reactive_p10_snr_db": _paired_ci_and_p(_vec("REACTIVE", "p10_snr_db"), _vec("FULL_INDOOR_AETHERSENSE", "p10_snr_db")),
        "full_vs_greedy_fairness": _paired_ci_and_p(_vec("GREEDY_NON_COOP", "jains_fairness"), _vec("FULL_INDOOR_AETHERSENSE", "jains_fairness")),
        "full_vs_no_reflections_mean_snr_db": _paired_ci_and_p(_vec("ABL_NO_REFLECTIONS", "mean_snr_db"), _vec("FULL_INDOOR_AETHERSENSE", "mean_snr_db")),
        "full_vs_no_safety_gate_switches": _paired_ci_and_p(_vec("ABL_NO_SAFETY_GATE", "switches"), _vec("FULL_INDOOR_AETHERSENSE", "switches")),
    }

    report: Dict[str, Any] = {
        "provenance": SIMULATION_PROVENANCE,
        "real_hardware": False,
        "runtime_seconds": round(time.perf_counter() - t0, 3),
        "sensing_and_tracking": sensing_trk,
        "forecasting": forecast,
        "control_summary_by_policy": summary_by_policy,
        "paired_statistical_comparisons": paired_stats,
        "limitations": [
            "All CSI waveforms, human shadowing, and AP handovers are physics-based software simulations (no real Wi-Fi NIC or SDR connected).",
            "2D floor-plan ray tracing models direct and single-bounce wall reflections only (no 3D ceiling/floor scattering or diffraction).",
            "Dedicated simulated ranging detections feed the EKF tracker alongside CSI disturbance detection; pure device-free CSI-only localization is not claimed.",
            "External human validation in physical rooms has not been performed.",
        ],
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


if __name__ == "__main__":
    res = run_full_indoor_benchmark()
    print(json.dumps(
        {
            "output": str(OUT_DIR / "indoor_wifi_benchmark_report.json"),
            "runtime_seconds": res["runtime_seconds"],
            "sensing_and_tracking": res["sensing_and_tracking"],
            "control_summary_by_policy": res["control_summary_by_policy"],
            "paired_statistical_comparisons": res["paired_statistical_comparisons"],
        },
        indent=2,
    ))
