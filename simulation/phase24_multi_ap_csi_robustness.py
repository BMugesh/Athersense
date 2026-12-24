"""Phase 24 independent robustness sensitivity analysis for MULTI_AP_CSI_SENSING.

Preserves all Phase 20C artifacts intact (read-only baseline reference):
- Phase 20C MULTI_AP_CSI_SENSING: Movement F1 = 0.9008, FPR = 0.0115, Mean SNR = 51.3812 dB, 0 outages.

Evaluates sensitivity under explicitly modeled observation impairments with strict GT isolation:
1. Baseline parity check (reproducing Phase 20C conditions across 4 policies).
2. Sweep A1: CSI amplitude/RSSI observation noise (`noise_std_db`: 0.8 -> 6.0 dB).
3. Sweep A2: Carrier/LO phase jitter (`phase_jitter_rad`: 0.04 -> 0.60 rad).
4. Sweep B:  Random per-AP CSI frame dropout (`packet_drop_prob`: 0.03 -> 0.90).
5. Sweep C:  Reduced AP visibility (`ALL_3_AP`, `TWO_AP_NEAREST`, `TWO_AP_FARTHEST`,
             `ONE_AP_NON_SERVING_BEST`, `ONE_AP_PRIMARY_SERVING`).
6. Sweep D:  Imperfect multi-AP synchronization & backhaul skew (per-AP clock offset,
             timing jitter, stale-frame dropping, and phase drift).
7. Sweep E:  Combined observation availability & backhaul degradation (100% -> 10%
             effective report availability under realistic mild noise & skew).
8. Diagnostic F: OR-fusion vs. 2-of-3 quorum fusion under elevated observation noise.

All ground-truth movement labels (`gt_mov`) are strictly isolated inside the offline
scoring block after detector output is finalized. Nothing is sent back into the detector
or controller.
"""

from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor
import csv
from dataclasses import replace
import json
import math
import os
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

from indoor_wifi.contracts import AccessPointConfig, HumanActor, IndoorTrack
from indoor_wifi.control import (
    DeviceLinkState,
    SafetyConfig,
    apply_deterministic_safety_and_execute,
    optimize_indoor_candidates,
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

POLICIES: Tuple[str, ...] = (
    "STATIC",
    "FULL_COMM_PRIORITY",
    "SENSING_AWARE_BALANCED",
    "MULTI_AP_CSI_SENSING",
)

CASES: Tuple[Tuple[str, str, Optional[float]], ...] = (
    ("LIVING_ROOM", "EMPTY_ROOM", None),
    ("LIVING_ROOM", "SINGLE_PERSON_CROSSING", None),
    ("SMART_OFFICE", "MULTI_PERSON", None),
    ("INDUSTRIAL_BAY", "DENSE_OCCUPANCY", -80.0),
    ("CONFERENCE_ROOM", "DOOR_OBSTRUCTION", -78.0),
    ("CORRIDOR_LAB", "AP_DEGRADATION", -75.0),
)

SEEDS: Tuple[int, ...] = (301, 302, 303, 304, 305)
STEPS: int = 36
DT_S: float = 0.25


def _actors_at_continuous_time(
    actor_seq: Sequence[Sequence[HumanActor]],
    target_t_s: float,
    dt_s: float = DT_S,
) -> Tuple[HumanActor, ...]:
    """Return physically evaluated actor positions at a skewed AP observation time.

    Used strictly inside the channel simulator to model imperfect inter-AP clock sync
    (zero exposure to detector or controller).
    """
    max_t = (len(actor_seq) - 1) * dt_s
    t_clamped = max(0.0, min(max_t, target_t_s))
    idx_f = t_clamped / dt_s
    i0 = int(math.floor(idx_f))
    i1 = min(len(actor_seq) - 1, i0 + 1)
    alpha = idx_f - i0
    if i0 == i1 or alpha < 1e-9:
        return tuple(actor_seq[i0])

    a0_map = {a.actor_id: a for a in actor_seq[i0]}
    a1_map = {a.actor_id: a for a in actor_seq[i1]}
    out: List[HumanActor] = []
    for aid, a0 in a0_map.items():
        if aid in a1_map:
            a1 = a1_map[aid]
            pos = (
                a0.position_m[0] + alpha * (a1.position_m[0] - a0.position_m[0]),
                a0.position_m[1] + alpha * (a1.position_m[1] - a0.position_m[1]),
            )
            vel = (
                a0.velocity_mps[0] + alpha * (a1.velocity_mps[0] - a0.velocity_mps[0]),
                a0.velocity_mps[1] + alpha * (a1.velocity_mps[1] - a0.velocity_mps[1]),
            )
            out.append(replace(a0, position_m=pos, velocity_mps=vel))
        else:
            out.append(a0)
    return tuple(out)


def _select_visible_aps(
    layout_aps: Sequence[AccessPointConfig],
    client_pos: Tuple[float, float],
    serving_ap_id: str,
    visibility_mode: str,
) -> List[AccessPointConfig]:
    """Select which APs participate in passive multi-AP CSI observation."""
    if visibility_mode == "ALL_3_AP":
        return list(layout_aps)
    by_dist = sorted(
        layout_aps,
        key=lambda ap: math.hypot(ap.position_m[0] - client_pos[0], ap.position_m[1] - client_pos[1]),
    )
    if visibility_mode == "TWO_AP_NEAREST":
        return by_dist[:2]
    if visibility_mode == "TWO_AP_FARTHEST":
        return by_dist[-2:]
    if visibility_mode == "ONE_AP_PRIMARY_SERVING":
        return [ap for ap in layout_aps if ap.ap_id == serving_ap_id][:1]
    if visibility_mode == "ONE_AP_NON_SERVING_BEST":
        non_serv = [ap for ap in by_dist if ap.ap_id != serving_ap_id]
        return non_serv[:1] if non_serv else by_dist[:1]
    raise ValueError(f"Unknown visibility_mode: {visibility_mode}")


def _run_episode(
    *,
    layout_id: str,
    scenario_type: str,
    policy: str,
    seed: int,
    interference_dbm: Optional[float],
    noise_std_db: float = 0.8,
    phase_jitter_rad: float = 0.04,
    packet_drop_prob: float = 0.03,
    visibility_mode: str = "ALL_3_AP",
    sync_jitter_s: float = 0.0,
    static_clock_bias_max_s: float = 0.0,
    backhaul_stale_drop_prob: float = 0.0,
    fusion_rule: str = "OR",
    steps: int = STEPS,
    dt_s: float = DT_S,
) -> Dict[str, Any]:
    layout = get_room_layout(layout_id)
    det_tag = zlib.crc32(f"{layout_id}:{scenario_type}:{seed}".encode("utf-8")) % 10000
    # Use identical env_rng initialization to Phase 20C for exact baseline parity
    env_rng = np.random.default_rng(seed * 61 + det_tag)
    # Dedicated independent RNG for clock-sync / backhaul impairments so baseline parity is untouched
    imp_rng = np.random.default_rng(seed * 131 + det_tag + 997)

    actor_seq = generate_human_trajectory_sequence(
        layout=layout, scenario_type=scenario_type, num_steps=steps, dt_s=dt_s, seed=seed
    )
    dyn_obs_seq = generate_dynamic_obstacles_sequence(
        layout=layout, scenario_type=scenario_type, num_steps=steps
    )
    tx_off_seq, avail_seq = generate_ap_schedule(
        layout=layout, scenario_type=scenario_type, num_steps=steps
    )

    # Constant per-AP clock offset for imperfect synchronization model
    ap_clock_bias_s: Dict[str, float] = {}
    for ap in layout.access_points:
        if static_clock_bias_max_s > 0.0:
            ap_clock_bias_s[ap.ap_id] = float(imp_rng.uniform(-static_clock_bias_max_s, static_clock_bias_max_s))
        else:
            ap_clock_bias_s[ap.ap_id] = 0.0

    tracker = MultiObjectEkfTracker()
    primary_det = CsiMovementDetector()
    multi_det = CsiMovementDetector()
    base_cfg = SafetyConfig()

    ap_map = {ap.ap_id: ap for ap in layout.access_points}
    states: Dict[str, DeviceLinkState] = {}
    for cid, cpos in layout.client_positions:
        ap0 = layout.access_points[0]
        p0 = compute_room_paths(layout, ap0.position_m, cpos, actors=())
        states[cid] = DeviceLinkState(cid, ap0.ap_id, best_beam_for_path(p0[0], ap0.num_beams))

    snrs: List[float] = []
    outage_steps = 0
    switches = 0
    tp = fp = tn = fn = 0
    any_valid_ticks = 0
    eval_ticks = 0
    slot_valid = 0
    slot_total = 0
    sync_skew_samples_s: List[float] = []
    tr_hist: List[List[IndoorTrack]] = []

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
        est_actors = [
            HumanActor(tr.track_id, tr.position_m, tr.velocity_mps)
            for tr in tracks
            if tr.lifecycle_state in ("CONFIRMED", "COASTING")
        ]

        ap_loads: Dict[str, int] = {ap.ap_id: 0 for ap in layout.access_points}
        for st in states.values():
            ap_loads[st.serving_ap_id] = ap_loads.get(st.serving_ap_id, 0) + 1

        for idx, (cid, cpos) in enumerate(layout.client_positions):
            st = states[cid]
            pre_ap = ap_map[st.serving_ap_id]
            pre_tx = float(tx_off.get(pre_ap.ap_id, 0.0))
            pre_paths = compute_room_paths(layout, pre_ap.position_m, cpos, actors=actors, extra_obstacles=dyn_obs)
            pre_snr, _, _ = evaluate_link_snr_db(
                pre_ap, pre_paths, st.serving_beam_idx, interference_dbm=interference_dbm, tx_power_offset_db=pre_tx
            )

            if idx == 0:
                if policy == "MULTI_AP_CSI_SENSING":
                    visible_aps = _select_visible_aps(layout.access_points, cpos, st.serving_ap_id, visibility_mode)
                    det_votes = 0
                    valid_votes = 0
                    any_valid = False
                    for ap_s in visible_aps:
                        if not avail_ovr.get(ap_s.ap_id, ap_s.available):
                            continue
                        if k >= 2:
                            slot_total += 1
                        # Backhaul stale-frame drop (only applied when nonzero, leaving baseline RNG exact)
                        if backhaul_stale_drop_prob > 0.0 and imp_rng.random() < backhaul_stale_drop_prob:
                            continue

                        # Imperfect synchronization: clock bias + per-tick jitter shifts observed physical time
                        if sync_jitter_s > 0.0 or static_clock_bias_max_s > 0.0:
                            jitter = float(imp_rng.uniform(-sync_jitter_s, sync_jitter_s)) if sync_jitter_s > 0.0 else 0.0
                            total_skew = ap_clock_bias_s[ap_s.ap_id] + jitter
                            obs_t_s = max(0.0, min((steps - 1) * dt_s, t_s + total_skew))
                            obs_actors = _actors_at_continuous_time(actor_seq, obs_t_s, dt_s)
                            obs_k = int(round(obs_t_s / dt_s))
                            obs_dyn = dyn_obs_seq[max(0, min(steps - 1, obs_k))]
                            sync_skew_samples_s.append(abs(obs_t_s - t_s))
                        else:
                            obs_t_s = t_s
                            obs_actors = actors
                            obs_dyn = dyn_obs

                        ps_s = compute_room_paths(layout, ap_s.position_m, cpos, actors=())
                        b_s = best_beam_for_path(ps_s[0], ap_s.num_beams)
                        fr = simulate_csi_frame(
                            frame_id=f"{policy}_{seed}_{k}_{ap_s.ap_id}",
                            timestamp_s=obs_t_s,
                            layout=layout,
                            ap=ap_s,
                            client_id=cid,
                            client_pos=cpos,
                            beam_idx=b_s,
                            actors=obs_actors,
                            rng=env_rng,
                            extra_obstacles=obs_dyn,
                            noise_std_db=noise_std_db,
                            phase_jitter_rad=phase_jitter_rad,
                            packet_drop_prob=packet_drop_prob,
                            interference_dbm=interference_dbm,
                            tx_power_offset_db=float(tx_off.get(ap_s.ap_id, 0.0)),
                        )
                        if not fr.is_missing:
                            any_valid = True
                            valid_votes += 1
                            if k >= 2:
                                slot_valid += 1
                        if multi_det.process_frame(fr).disturbance_detected:
                            det_votes += 1

                    if fusion_rule == "OR":
                        det_hit = det_votes >= 1
                    elif fusion_rule == "QUORUM_2":
                        req = 2 if valid_votes >= 2 else 1
                        det_hit = (det_votes >= req) if valid_votes > 0 else False
                    elif fusion_rule == "STRICT_QUORUM_2":
                        det_hit = det_votes >= 2
                    else:
                        raise ValueError(f"Unknown fusion_rule: {fusion_rule}")

                    if k >= 2 and any_valid:
                        any_valid_ticks += 1
                else:
                    if k >= 2:
                        slot_total += 1
                    fr = simulate_csi_frame(
                        frame_id=f"{policy}_{seed}_{k}_prim",
                        timestamp_s=t_s,
                        layout=layout,
                        ap=pre_ap,
                        client_id=cid,
                        client_pos=cpos,
                        beam_idx=st.serving_beam_idx,
                        actors=actors,
                        rng=env_rng,
                        extra_obstacles=dyn_obs,
                        noise_std_db=noise_std_db,
                        phase_jitter_rad=phase_jitter_rad,
                        packet_drop_prob=packet_drop_prob,
                        interference_dbm=interference_dbm,
                        tx_power_offset_db=pre_tx,
                    )
                    det_hit = primary_det.process_frame(fr).disturbance_detected
                    if k >= 2 and not fr.is_missing:
                        any_valid_ticks += 1
                        slot_valid += 1

                # Strictly offline ground-truth scoring (GT isolated from detector & controller)
                if k >= 2:
                    eval_ticks += 1
                    gt_mov = any(math.hypot(a.velocity_mps[0], a.velocity_mps[1]) > 0.2 for a in actors)
                    if det_hit and gt_mov:
                        tp += 1
                    elif det_hit and not gt_mov:
                        fp += 1
                    elif not det_hit and not gt_mov:
                        tn += 1
                    else:
                        fn += 1

            if policy == "STATIC":
                dec_ap_id, dec_beam, did_sw = st.serving_ap_id, st.serving_beam_idx, False
            else:
                eff_cfg = base_cfg
                if policy == "SENSING_AWARE_BALANCED":
                    eff_cfg = SafetyConfig(switch_hysteresis_db=6.0, ap_switch_cost_db=6.0)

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
                    include_reflections=True,
                    use_prediction=True,
                    cur_actors_for_obs_snr=est_actors,
                    interference_dbm=interference_dbm,
                    ap_tx_power_offsets_db=tx_off,
                    ap_availability_override=avail_ovr,
                )
                if policy == "SENSING_AWARE_BALANCED" and idx == 0:
                    if avail_ovr.get(st.serving_ap_id, pre_ap.available) and pre_snr >= 24.0:
                        cands = [
                            c for c in cands if c.ap_id == st.serving_ap_id and c.beam_idx == st.serving_beam_idx
                        ] or cands

                dec, next_st = apply_deterministic_safety_and_execute(
                    decision_id=f"{policy}_{seed}_{k}_{cid}",
                    timestamp_s=t_s,
                    state=st,
                    candidates=cands,
                    risk=risk,
                    cfg=eff_cfg,
                    enable_safety_gate=True,
                )
                ap_loads[st.serving_ap_id] = max(0, ap_loads[st.serving_ap_id] - 1)
                ap_loads[next_st.serving_ap_id] = ap_loads.get(next_st.serving_ap_id, 0) + 1
                states[cid] = next_st
                dec_ap_id, dec_beam, did_sw = next_st.serving_ap_id, next_st.serving_beam_idx, dec.executed

            sel_ap = ap_map[dec_ap_id]
            sel_paths = compute_room_paths(layout, sel_ap.position_m, cpos, actors=actors, extra_obstacles=dyn_obs)
            act_snr, _, _ = evaluate_link_snr_db(
                sel_ap,
                sel_paths,
                dec_beam,
                interference_dbm=interference_dbm,
                tx_power_offset_db=float(tx_off.get(dec_ap_id, 0.0)),
            )
            snrs.append(act_snr)
            if act_snr < base_cfg.outage_snr_db:
                outage_steps += 1
            if did_sw:
                switches += 1

    trk = evaluate_tracking_against_truth(tr_hist, actor_seq) if scenario_type != "EMPTY_ROOM" else None
    return {
        "policy": policy,
        "layout_id": layout_id,
        "scenario": scenario_type,
        "seed": seed,
        "mean_snr_db": float(np.mean(snrs)),
        "p10_snr_db": float(np.percentile(snrs, 10)),
        "outage_steps": outage_steps,
        "switches": switches,
        "tp": tp,
        "fp": fp,
        "tn": tn,
        "fn": fn,
        "any_avail": any_valid_ticks / max(1, eval_ticks),
        "slot_valid": slot_valid,
        "slot_total": slot_total,
        "mean_abs_skew_s": float(np.mean(sync_skew_samples_s)) if sync_skew_samples_s else 0.0,
        "tracking_rmse_m": trk["position_rmse_m"] if trk else None,
    }


def _aggregate(rows: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    tp = sum(r["tp"] for r in rows)
    fp = sum(r["fp"] for r in rows)
    tn = sum(r["tn"] for r in rows)
    fn = sum(r["fn"] for r in rows)
    prec = tp / max(1, tp + fp)
    rec = tp / max(1, tp + fn)
    f1 = 2.0 * prec * rec / max(1e-9, prec + rec)
    fpr = fp / max(1, fp + tn)
    tot_slots = sum(r["slot_total"] for r in rows)
    val_slots = sum(r["slot_valid"] for r in rows)
    rmses = [r["tracking_rmse_m"] for r in rows if r["tracking_rmse_m"] is not None]
    skews = [r["mean_abs_skew_s"] for r in rows]
    return {
        "episodes": len(rows),
        "movement_f1": round(f1, 4),
        "precision": round(prec, 4),
        "recall": round(rec, 4),
        "fpr": round(fpr, 4),
        "mean_snr_db": round(float(np.mean([r["mean_snr_db"] for r in rows])), 4),
        "p10_snr_db": round(float(np.mean([r["p10_snr_db"] for r in rows])), 4),
        "outage_steps": int(sum(r["outage_steps"] for r in rows)),
        "mean_switches": round(float(np.mean([r["switches"] for r in rows])), 4),
        "any_ap_obs_availability": round(float(np.mean([r["any_avail"] for r in rows])), 4),
        "per_ap_slot_availability": round(val_slots / max(1, tot_slots), 4),
        "mean_abs_sync_skew_s": round(float(np.mean(skews)), 4),
        "tracking_rmse_m": round(float(np.mean(rmses)) if rmses else 0.0, 4),
        "tp": tp,
        "fp": fp,
        "tn": tn,
        "fn": fn,
    }


def _run_condition_worker(task: Tuple[str, str, str, str, Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Run all 30 matched episodes for one (sweep, condition, policy) deterministically."""
    sweep, condition_id, description, pol, kwargs = task
    ep_rows: List[Dict[str, Any]] = []
    for lid, sc, intf in CASES:
        for sd in SEEDS:
            ep_rows.append(
                _run_episode(
                    layout_id=lid,
                    scenario_type=sc,
                    policy=pol,
                    seed=sd,
                    interference_dbm=intf,
                    **kwargs,
                )
            )
    agg = _aggregate(ep_rows)
    return [
        {
            "sweep": sweep,
            "condition_id": condition_id,
            "description": description,
            "policy": pol,
            "params": kwargs,
            **agg,
        }
    ]


def _eval_condition(
    *,
    sweep: str,
    condition_id: str,
    description: str,
    policies: Sequence[str],
    kwargs: Dict[str, Any],
) -> List[Tuple[str, str, str, str, Dict[str, Any]]]:
    return [(sweep, condition_id, description, pol, kwargs) for pol in policies]


def main() -> None:
    t0 = time.perf_counter()
    tasks: List[Tuple[str, str, str, str, Dict[str, Any]]] = []

    # 1. Baseline parity check (must reproduce Phase 20C MULTI_AP_CSI_SENSING)
    tasks.extend(
        _eval_condition(
            sweep="BASELINE_PARITY",
            condition_id="phase20c_baseline",
            description="noise=0.8 dB, phase_jitter=0.04 rad, drop=0.03, all 3 APs, ideal sync, OR fusion",
            policies=POLICIES,
            kwargs={
                "noise_std_db": 0.8,
                "phase_jitter_rad": 0.04,
                "packet_drop_prob": 0.03,
                "visibility_mode": "ALL_3_AP",
                "sync_jitter_s": 0.0,
                "static_clock_bias_max_s": 0.0,
                "backhaul_stale_drop_prob": 0.0,
                "fusion_rule": "OR",
            },
        )
    )

    # 2. Sweep A1: CSI observation noise (noise_std_db)
    for ns in (1.5, 2.5, 4.0, 6.0):
        tasks.extend(
            _eval_condition(
                sweep="A1_CSI_NOISE_DB",
                condition_id=f"noise_{ns:.1f}dB",
                description=f"Additive CSI/RSSI noise std = {ns:.1f} dB (baseline phase jitter=0.04 rad, drop=0.03)",
                policies=POLICIES,
                kwargs={"noise_std_db": ns},
            )
        )

    # 3. Sweep A2: LO / carrier phase jitter (phase_jitter_rad)
    for pj in (0.15, 0.30, 0.60):
        tasks.extend(
            _eval_condition(
                sweep="A2_PHASE_JITTER_RAD",
                condition_id=f"phase_jitter_{pj:.2f}rad",
                description=f"Carrier/LO phase jitter std = {pj:.2f} rad (baseline noise=0.8 dB, drop=0.03)",
                policies=POLICIES,
                kwargs={"phase_jitter_rad": pj},
            )
        )

    # 4. Sweep B: Random per-AP CSI frame dropout
    for dp in (0.25, 0.50, 0.75, 0.90):
        tasks.extend(
            _eval_condition(
                sweep="B_RANDOM_AP_DROPOUT",
                condition_id=f"drop_{int(round(dp * 100))}pct",
                description=f"Independent per-AP CSI frame dropout = {int(round(dp * 100))}%",
                policies=POLICIES,
                kwargs={"packet_drop_prob": dp},
            )
        )

    # 5. Sweep C: Reduced AP visibility (only varies for MULTI_AP_CSI_SENSING; compare vs baselines)
    for vis in ("TWO_AP_NEAREST", "TWO_AP_FARTHEST", "ONE_AP_NON_SERVING_BEST", "ONE_AP_PRIMARY_SERVING"):
        tasks.extend(
            _eval_condition(
                sweep="C_REDUCED_AP_VISIBILITY",
                condition_id=vis.lower(),
                description=f"MULTI_AP_CSI_SENSING restricted to {vis}",
                policies=("MULTI_AP_CSI_SENSING",),
                kwargs={"visibility_mode": vis},
            )
        )

    # 6. Sweep D: Imperfect multi-AP synchronization & backhaul skew
    sync_cases = (
        ("sync_jitter_125ms", 0.125, 0.0, 0.0, 0.04, "Per-AP timing jitter ±125 ms (0.5 tick), 0% stale drop"),
        ("sync_jitter_250ms", 0.25, 0.0, 0.0, 0.04, "Per-AP timing jitter ±250 ms (1 tick), 0% stale drop"),
        ("sync_jitter_500ms_drop15", 0.50, 0.0, 0.15, 0.04, "Per-AP timing jitter ±500 ms (2 ticks) + 15% backhaul stale drop"),
        ("sync_jitter_1000ms_drop30", 1.00, 0.0, 0.30, 0.04, "Per-AP timing jitter ±1000 ms (4 ticks) + 30% backhaul stale drop"),
        ("clock_bias_500ms_drift_drop20", 0.125, 0.50, 0.20, 0.25, "Static per-AP clock offset ±500 ms + ±125 ms jitter + 20% stale drop + 0.25 rad phase jitter"),
    )
    for cid, sj, cb, bd, pj, desc in sync_cases:
        tasks.extend(
            _eval_condition(
                sweep="D_IMPERFECT_SYNC",
                condition_id=cid,
                description=desc,
                policies=("MULTI_AP_CSI_SENSING",),
                kwargs={
                    "sync_jitter_s": sj,
                    "static_clock_bias_max_s": cb,
                    "backhaul_stale_drop_prob": bd,
                    "phase_jitter_rad": pj,
                },
            )
        )

    # 7. Sweep E: Combined observation availability & realistic backhaul budget
    avail_levels = (
        ("avail_75pct_combined", 0.25, 1.5, 0.10, 0.125, 0.0, "Target ~75% slot avail + 1.5 dB noise + 0.10 rad jitter + ±125 ms sync skew"),
        ("avail_50pct_combined", 0.50, 1.5, 0.10, 0.125, 0.0, "Target ~50% slot avail + 1.5 dB noise + 0.10 rad jitter + ±125 ms sync skew"),
        ("avail_25pct_combined", 0.75, 1.5, 0.10, 0.125, 0.0, "Target ~25% slot avail + 1.5 dB noise + 0.10 rad jitter + ±125 ms sync skew"),
        ("avail_10pct_combined", 0.90, 1.5, 0.10, 0.125, 0.0, "Target ~10% slot avail + 1.5 dB noise + 0.10 rad jitter + ±125 ms sync skew"),
    )
    for cid, dp, ns, pj, sj, bd, desc in avail_levels:
        tasks.extend(
            _eval_condition(
                sweep="E_COMBINED_AVAILABILITY",
                condition_id=cid,
                description=desc,
                policies=POLICIES,
                kwargs={
                    "packet_drop_prob": dp,
                    "noise_std_db": ns,
                    "phase_jitter_rad": pj,
                    "sync_jitter_s": sj,
                    "backhaul_stale_drop_prob": bd,
                },
            )
        )

    # 8. Diagnostic F: Fusion rule comparison (OR vs QUORUM_2 vs STRICT_QUORUM_2) under noise & dropout
    for frule in ("QUORUM_2", "STRICT_QUORUM_2"):
        for cid, kwargs, desc in (
            ("baseline_0.8dB", {"noise_std_db": 0.8, "packet_drop_prob": 0.03}, "Baseline noise=0.8 dB, drop=3%"),
            ("noise_2.5dB", {"noise_std_db": 2.5, "packet_drop_prob": 0.03}, "Elevated noise=2.5 dB, drop=3%"),
            ("noise_4.0dB", {"noise_std_db": 4.0, "packet_drop_prob": 0.03}, "High noise=4.0 dB, drop=3%"),
            ("noise_6.0dB", {"noise_std_db": 6.0, "packet_drop_prob": 0.03}, "Severe noise=6.0 dB, drop=3%"),
            ("drop_50pct", {"noise_std_db": 0.8, "packet_drop_prob": 0.50}, "50% random AP dropout, noise=0.8 dB"),
        ):
            tasks.extend(
                _eval_condition(
                    sweep="F_FUSION_RULE_DIAGNOSTIC",
                    condition_id=f"{frule.lower()}__{cid}",
                    description=f"MULTI_AP_CSI_SENSING with {frule} fusion: {desc}",
                    policies=("MULTI_AP_CSI_SENSING",),
                    kwargs={**kwargs, "fusion_rule": frule},
                )
            )

    workers = max(1, min(8, (os.cpu_count() or 4) - 2))
    print(f"Running {len(tasks)} condition x policy groups ({len(tasks) * len(CASES) * len(SEEDS)} episodes) across {workers} workers...", flush=True)
    all_rows: List[Dict[str, Any]] = []
    with ProcessPoolExecutor(max_workers=workers) as ex:
        for i, res_list in enumerate(ex.map(_run_condition_worker, tasks), 1):
            all_rows.extend(res_list)
            if i % 10 == 0 or i == len(tasks):
                print(f"  Completed {i}/{len(tasks)} groups ({time.perf_counter() - t0:.1f}s)", flush=True)

    # Check exact parity with frozen Phase 20C JSON
    p20_path = PROJECT_ROOT / "PHASE_20_GENERALIZATION_BENCHMARK.json"
    p20 = json.loads(p20_path.read_text(encoding="utf-8"))
    p20_multi = p20["stage_20c_sensing_comm_tradeoff"]["summary_by_policy"]["MULTI_AP_CSI_SENSING"]
    base_multi = next(r for r in all_rows if r["sweep"] == "BASELINE_PARITY" and r["policy"] == "MULTI_AP_CSI_SENSING")

    parity_check = {
        "phase20c_frozen_multi_ap": {
            "movement_f1": p20_multi["movement_f1"],
            "movement_fpr": p20_multi["movement_fpr"],
            "mean_snr_db": p20_multi["mean_snr_db"],
            "p10_snr_db": p20_multi["p10_snr_db"],
            "total_outage_steps": p20_multi["total_outage_steps"],
            "movement_precision": p20_multi["movement_precision"],
            "movement_recall": p20_multi["movement_recall"],
            "tracking_rmse_m": p20_multi["tracking_rmse_m"],
        },
        "phase24_reproduced_multi_ap": {
            "movement_f1": base_multi["movement_f1"],
            "movement_fpr": base_multi["fpr"],
            "mean_snr_db": base_multi["mean_snr_db"],
            "p10_snr_db": base_multi["p10_snr_db"],
            "total_outage_steps": base_multi["outage_steps"],
            "movement_precision": base_multi["precision"],
            "movement_recall": base_multi["recall"],
            "tracking_rmse_m": base_multi["tracking_rmse_m"],
        },
        "exact_match": (
            base_multi["movement_f1"] == p20_multi["movement_f1"]
            and base_multi["fpr"] == p20_multi["movement_fpr"]
            and abs(base_multi["mean_snr_db"] - p20_multi["mean_snr_db"]) < 1e-4
            and base_multi["outage_steps"] == p20_multi["total_outage_steps"]
        ),
    }

    runtime_s = round(time.perf_counter() - t0, 3)

    # Save JSON
    out_json = {
        "experiment_id": "PHASE_24_MULTI_AP_CSI_ROBUSTNESS_SENSITIVITY_V1",
        "provenance": "SIMULATION_ONLY_INDEPENDENT_SENSITIVITY_EXPERIMENT",
        "real_hardware": False,
        "gt_isolation": "STRICT_OFFLINE_EVALUATION_ONLY",
        "deterministic_seeds": list(SEEDS),
        "cases": [{"layout_id": l, "scenario": s, "interference_dbm": i} for l, s, i in CASES],
        "steps_per_episode": STEPS,
        "dt_s": DT_S,
        "runtime_seconds": runtime_s,
        "phase20c_baseline_parity": parity_check,
        "assumptions_and_limits": [
            "Simulation-only 2D floor-plan model with direct + single-bounce specular wall reflections; no 3D diffraction/scattering.",
            "Synchronization skew is modeled via per-AP continuous-time actor/scene evaluation offsets and optional backhaul stale-frame dropping; real PTP/NTP/Wi-Fi TSF hardware protocol stacks are not simulated.",
            "Backhaul capacity/contention latency, MAC airtime overhead of passive CSI sounding, and cross-AP CSI compression loss are NOT modeled.",
            "All layouts contain exactly 3 APs; scaling behavior to dense enterprise deployments (10+ APs) is not measured.",
            "Static detector threshold (0.55) from Phase 20C is held fixed across sweeps to measure raw robustness without oracle retuning.",
            "Ground-truth movement indicator (`gt_mov`) is strictly isolated in the offline scorer and never fed to detectors or controllers.",
        ],
        "row_count": len(all_rows),
        "rows": all_rows,
    }
    json_path = PROJECT_ROOT / "PHASE_24_MULTI_AP_CSI_ROBUSTNESS_RESULTS.json"
    json_path.write_text(json.dumps(out_json, indent=2), encoding="utf-8")

    # Save CSV
    csv_path = PROJECT_ROOT / "PHASE_24_MULTI_AP_CSI_ROBUSTNESS_RESULTS.csv"
    fieldnames = [
        "sweep",
        "condition_id",
        "policy",
        "episodes",
        "movement_f1",
        "precision",
        "recall",
        "fpr",
        "mean_snr_db",
        "p10_snr_db",
        "outage_steps",
        "mean_switches",
        "any_ap_obs_availability",
        "per_ap_slot_availability",
        "mean_abs_sync_skew_s",
        "tracking_rmse_m",
        "tp",
        "fp",
        "tn",
        "fn",
        "description",
    ]
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        for r in all_rows:
            w.writerow({k: r.get(k) for k in fieldnames})

    print(json.dumps({"runtime_seconds": runtime_s, "rows": len(all_rows), "parity": parity_check}, indent=2))


if __name__ == "__main__":
    main()
