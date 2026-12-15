"""Audit 01: Complete Dataset Inventory & Environmental Sensing Verification.

Strictly read-only against project datasets/models; writes audit evidence JSON to audit_2026_12_15/.
"""

from __future__ import annotations

import json
import math
import pickle
import sys
import time
from pathlib import Path
from typing import Any, Dict, List

import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

OUT_DIR = Path(__file__).resolve().parent


def audit_all_datasets() -> Dict[str, Any]:
    ds_info: Dict[str, Any] = {}

    csv_files = [
        ("phase1_static_baseline", "datasets/static_channel_baseline.csv"),
        ("phase2_multiposition", "datasets/multiposition_channel_dataset.csv"),
        ("phase2_multiposition_diffraction", "datasets/multiposition_channel_dataset_diffraction.csv"),
        ("phase2_nlos_power_analysis", "datasets/final_nlos_interaction_power_analysis.csv"),
        ("phase2_nlos_receiver_cmp", "datasets/final_nlos_receiver_comparison.csv"),
        ("phase3_dynamic", "datasets/dynamic_drone_channel_dataset.csv"),
        ("phase7_expanded_dynamic", "datasets/phase7/expanded_dynamic_dataset.csv"),
        ("phase8_1_ground_truth", "datasets/phase8/ground_truth/phase8_1_ground_truth.csv"),
        ("phase8_1_obs_summary", "datasets/phase8/observations/phase8_1_observations_summary.csv"),
        ("phase8_5_2_propagation", "simulation/outputs/phase8_5_2/propagation/propagation_dataset.csv"),
        ("phase8_6_propagation", "simulation/outputs/phase8_6/propagation_phase8_6_dataset.csv"),
    ]

    for key, rel in csv_files:
        p = PROJECT_ROOT / rel
        if not p.exists():
            ds_info[key] = {"exists": False, "path": rel}
            continue
        df = pd.read_csv(p)
        entry: Dict[str, Any] = {
            "exists": True,
            "path": rel,
            "rows": int(len(df)),
            "cols": int(len(df.columns)),
            "column_names": list(df.columns),
            "nan_cells_total": int(df.isna().sum().sum()),
        }
        if "trajectory_id" in df.columns:
            entry["unique_trajectories"] = int(df["trajectory_id"].nunique())
            entry["trajectory_ids"] = sorted(str(x) for x in df["trajectory_id"].unique())
        if "split" in df.columns:
            entry["split_row_counts"] = {str(k): int(v) for k, v in df["split"].value_counts().items()}
            if "trajectory_id" in df.columns:
                entry["split_trajectory_counts"] = {
                    str(k): int(v) for k, v in df.groupby("split")["trajectory_id"].nunique().items()
                }
        if "snr_proxy_db" in df.columns:
            s = pd.to_numeric(df["snr_proxy_db"], errors="coerce")
            entry["snr_proxy_db_stats"] = {
                "min": round(float(s.min()), 3),
                "median": round(float(s.median()), 3),
                "max": round(float(s.max()), 3),
                "mean": round(float(s.mean()), 3),
            }
        if "los_available" in df.columns:
            entry["los_fraction"] = round(float(df["los_available"].astype(bool).mean()), 4)
        ds_info[key] = entry

    # NPZ bundles
    for key, rel in [
        ("phase3_dynamic_npz", "datasets/dynamic_drone_channel_dataset.npz"),
        ("phase7_expanded_npz", "datasets/phase7/expanded_dynamic_dataset.npz"),
        ("phase8_5_2_munich_mesh_npz", "simulation/outputs/phase8_5_2/geometry/munich_mesh_geometry.npz"),
    ]:
        p = PROJECT_ROOT / rel
        if p.exists():
            d = np.load(p, allow_pickle=False)
            ds_info[key] = {
                "exists": True,
                "path": rel,
                "keys": {k: list(d[k].shape) for k in d.files},
            }

    # Pickle caches (Phase 8.3.1 / 8.4)
    obs_pkl = PROJECT_ROOT / "simulation/outputs/phase8_3_1/cached_sionna_obs.pkl"
    comm_pkl = PROJECT_ROOT / "simulation/outputs/phase8_4/cached_comm_scenarios.pkl"
    if obs_pkl.exists():
        with obs_pkl.open("rb") as f:
            oc = pickle.load(f)
        ds_info["phase8_3_1_cached_sionna_obs"] = {
            "exists": True,
            "path": "simulation/outputs/phase8_3_1/cached_sionna_obs.pkl",
            "scenarios": {k: {"gt_rows": int(len(v[0])), "obs_frames": int(len(v[1]))} for k, v in oc.items()},
        }
    if comm_pkl.exists():
        with comm_pkl.open("rb") as f:
            cc = pickle.load(f)
        ds_info["phase8_4_cached_comm_scenarios"] = {
            "exists": True,
            "path": "simulation/outputs/phase8_4/cached_comm_scenarios.pkl",
            "scenarios": {k: {"comm_rows": int(len(v[0])), "beam_snrs_shape": list(v[1].shape)} for k, v in cc.items()},
        }
    return ds_info


def verify_geometric_and_reflection_sensing() -> Dict[str, Any]:
    from network_intelligence.phase8_5.geometry import GeometricVisibilityKernel, ReflectionKernel, VisibilityStatus

    vis = GeometricVisibilityKernel()
    refl = ReflectionKernel(vis)
    gnb_p = (8.5, 21.0, 27.0)
    gnb_b = (-45.0, 105.0, 28.0)

    scenarios = {
        "clear_los_plaza": ("gNB_primary", gnb_p, "UAV_los", (20.0, 60.0, 22.0)),
        "physical_obstruction_behind_rathaus": ("gNB_primary", gnb_p, "UAV_nlos", (-26.0, 62.0, 8.0)),
        "courtyard_open_slot": ("gNB_primary", gnb_p, "UAV_court", (9.75, 73.5, 10.0)),
        "roof_clearance_low_nlos": ("gNB_primary", gnb_p, "UAV_low", (185.0, 25.0, 20.0)),
        "roof_clearance_high_los": ("gNB_primary", gnb_p, "UAV_high", (185.0, 25.0, 42.0)),
        "increasing_distance_far_los": ("gNB_primary", gnb_p, "UAV_far", (10.0, 180.0, 45.0)),
        "backup_los_when_primary_blocked": ("gNB_backup", gnb_b, "UAV_bk", (-26.0, 62.0, 8.0)),
        "corrupted_nan_target": ("gNB_primary", gnb_p, "UAV_nan", (float("nan"), 60.0, 15.0)),
        "corrupted_negative_z": ("gNB_primary", gnb_p, "UAV_negz", (20.0, 60.0, -3.0)),
        "missing_none_target": ("gNB_primary", gnb_p, "UAV_none", None),
    }

    geom_results = {}
    for name, (sid, spos, tid, tpos) in scenarios.items():
        r = vis.check_visibility(sid, spos, tid, tpos)
        cands = refl.generate_candidates(sid, spos, tid, tpos, max_candidates=4) if tpos is not None else []
        geom_results[name] = {
            "status": r.status.value,
            "blocker": r.obstructing_building_id,
            "dist_to_obstruction_m": r.distance_to_obstruction_m,
            "path_distance_m": r.path_distance_m,
            "reflection_candidates": len(cands),
        }

    # Moving target across shadow edge (y=68, z=10, x from 10 -> -30)
    sweep = []
    for x in [12.0, 4.0, -2.0, -8.0, -14.0, -20.0, -28.0]:
        r = vis.check_visibility("gNB_primary", gnb_p, "UAV_sweep", (x, 66.0, 10.0))
        sweep.append({"x_m": x, "status": r.status.value, "blocker": r.obstructing_building_id})

    return {
        "geometry_version": vis.geometry_version,
        "facade_count": len(vis.model.facades),
        "scenarios": geom_results,
        "shadow_edge_sweep": sweep,
    }


def verify_live_sionna_rt_execution() -> Dict[str, Any]:
    """Verify whether real Sionna RT ray tracing actually runs on this machine."""
    from network_intelligence.phase8_5.verification.sionna_verification_service import DefaultSionnaSinglePointRunner
    from network_intelligence.phase8_5.verification.verification_job import ImmutableVerificationInput

    t0 = time.perf_counter()
    runner = DefaultSionnaSinglePointRunner(reuse_cached_scene=True)
    res_los = runner(
        ImmutableVerificationInput.from_raw(
            session_id="audit_rt",
            source_sequence_id=1,
            simulation_time_s=0.25,
            drone_position=(12.0, 52.0, 18.0),
            drone_velocity=(4.0, 0.0, 0.0),
            gnb_positions={"gNB_primary": (8.5, 21.0, 27.0), "gNB_backup": (-45.0, 105.0, 28.0)},
            visibility_summary={"primary": "LOS", "backup": "LOS"},
            reason="audit_los_probe",
        )
    )
    t_cold = time.perf_counter() - t0

    t1 = time.perf_counter()
    res_nlos = runner(
        ImmutableVerificationInput.from_raw(
            session_id="audit_rt",
            source_sequence_id=2,
            simulation_time_s=0.50,
            drone_position=(-26.0, 62.0, 8.0),
            drone_velocity=(-4.0, 0.0, 0.0),
            gnb_positions={"gNB_primary": (8.5, 21.0, 27.0), "gNB_backup": (-45.0, 105.0, 28.0)},
            visibility_summary={"primary": "NLOS", "backup": "LOS"},
            reason="audit_nlos_probe",
        )
    )
    t_warm = time.perf_counter() - t1

    # Also test increasing distance (same radial direction, double distance in open plaza)
    res_near = runner(
        ImmutableVerificationInput.from_raw(
            session_id="audit_rt",
            source_sequence_id=3,
            simulation_time_s=0.75,
            drone_position=(12.0, 41.0, 27.0),
            drone_velocity=(0.0, 5.0, 0.0),
            gnb_positions={"gNB_primary": (8.5, 21.0, 27.0), "gNB_backup": (-45.0, 105.0, 28.0)},
            visibility_summary={"primary": "LOS"},
            reason="audit_near_probe",
        )
    )
    res_far = runner(
        ImmutableVerificationInput.from_raw(
            session_id="audit_rt",
            source_sequence_id=4,
            simulation_time_s=1.00,
            drone_position=(22.5, 81.0, 27.0),
            drone_velocity=(0.0, 5.0, 0.0),
            gnb_positions={"gNB_primary": (8.5, 21.0, 27.0), "gNB_backup": (-45.0, 105.0, 28.0)},
            visibility_summary={"primary": "LOS"},
            reason="audit_far_probe",
        )
    )
    runner.close()

    return {
        "cold_init_plus_solve_s": round(t_cold, 3),
        "warm_single_solve_s": round(t_warm, 3),
        "los_probe": res_los,
        "nlos_probe": res_nlos,
        "distance_near_20m": res_near,
        "distance_far_61m": res_far,
        "snr_drop_on_nlos_db": round(float(res_los["primary_snr_db"]) - float(res_nlos["primary_snr_db"]), 3),
        "snr_drop_on_distance_db": round(float(res_near["primary_snr_db"]) - float(res_far["primary_snr_db"]), 3),
    }


def verify_isac_dsp_and_tracker() -> Dict[str, Any]:
    """Run actual HardenedDualNodeDsp + HardenedMultiSensorTracker on cached Sionna RT frames + corrupted inputs."""
    from sensing.bistatic.bistatic_config import load_bistatic_config
    from sensing.phase8_3_1.hardened_cfar import HardenedDualNodeDsp
    from sensing.phase8_3_1.hardened_tracker import HardenedMultiSensorTracker, HardenedTrackerConfig
    from sensing.dsp.received_signal_model import NoiseAndClutterParams

    obs_pkl = PROJECT_ROOT / "simulation/outputs/phase8_3_1/cached_sionna_obs.pkl"
    with obs_pkl.open("rb") as f:
        oc = pickle.load(f)

    bi_cfg = load_bistatic_config(max_depth=2, include_static_clutter=True)
    dsp = HardenedDualNodeDsp(bi_cfg)
    tracker = HardenedMultiSensorTracker(
        bi_cfg.tx_gnb.position,
        bi_cfg.mono_rx_gnb.position,
        bi_cfg.bistatic_rx_gnb.position,
        HardenedTrackerConfig(confirm_m=4, confirm_n=5),
    )

    gt_df, obs_list = oc["p8_3_1_heldout_backup_viable_blockage"]
    pos_errors = []
    vel_errors = []
    mono_det_counts = []
    bi_det_counts = []
    track_statuses = []
    contrib_counts: Dict[str, int] = {}

    for idx, dual in enumerate(obs_list):
        m_ad = dsp.process_monostatic(dual.monostatic_obs)
        b_ad = dsp.process_bistatic(dual.bistatic_obs)
        mono_det_counts.append(len(m_ad))
        bi_det_counts.append(len(b_ad))
        tracks = tracker.step(dual.frame_id, dual.timestamp_s, m_ad, b_ad)
        gt_row = gt_df[gt_df["frame_id"] == dual.frame_id].iloc[0]
        gt_p = np.array([gt_row["pos_x_m"], gt_row["pos_y_m"], gt_row["pos_z_m"]], dtype=float)
        gt_v = np.array([gt_row["vel_x_mps"], gt_row["vel_y_mps"], gt_row["vel_z_mps"]], dtype=float)
        if tracks:
            best = max(tracks, key=lambda t: (t.status == "CONFIRMED", t.confidence))
            est_p = np.array([best.est_x_m, best.est_y_m, best.est_z_m], dtype=float)
            est_v = np.array([best.est_vx_mps, best.est_vy_mps, best.est_vz_mps], dtype=float)
            pos_errors.append(float(np.linalg.norm(est_p - gt_p)))
            vel_errors.append(float(np.linalg.norm(est_v - gt_v)))
            track_statuses.append(best.status)
            contrib_counts[best.sensor_contribution] = contrib_counts.get(best.sensor_contribution, 0) + 1
        else:
            track_statuses.append("NONE")

    # Stress test 1: High noise (+15 dB noise figure offset) on frame 0
    m_noisy = dsp.process_monostatic(
        obs_list[0].monostatic_obs,
        noise_clutter=NoiseAndClutterParams(tx_mode="boresight_beam", sic_attenuation_db=90.0, noise_figure_offset_db=15.0),
    )

    # Stress test 2: Sensor failure (empty detection lists passed to tracker for 5 consecutive frames)
    coast_statuses = []
    last_ts = obs_list[-1].timestamp_s
    for k in range(1, 6):
        trks_c = tracker.step(100 + k, last_ts + 0.25 * k, [], [])
        coast_statuses.append([t.status for t in trks_c])

    # Stress test 3: Out-of-order frame (timestamp < last_ts)
    trks_ooo = tracker.step(99, last_ts - 1.0, [], [])

    return {
        "scenario": "p8_3_1_heldout_backup_viable_blockage",
        "num_frames": len(obs_list),
        "mono_dets_per_frame_mean": round(float(np.mean(mono_det_counts)), 3),
        "bi_dets_per_frame_mean": round(float(np.mean(bi_det_counts)), 3),
        "tracked_frames": len(pos_errors),
        "pos_rmse_m": round(float(np.sqrt(np.mean(np.square(pos_errors)))), 4) if pos_errors else None,
        "pos_max_err_m": round(float(np.max(pos_errors)), 4) if pos_errors else None,
        "vel_rmse_mps": round(float(np.sqrt(np.mean(np.square(vel_errors)))), 4) if vel_errors else None,
        "track_statuses_by_frame": track_statuses,
        "sensor_contribution_counts": contrib_counts,
        "high_noise_15db_mono_dets": len(m_noisy),
        "sensor_failure_coasting_5frames": coast_statuses,
        "out_of_order_frame_tracks_returned": len(trks_ooo),
    }


def verify_multi_node_fusion_and_faults() -> Dict[str, Any]:
    """Verify Phase 8.8 CovarianceAwareMultiNodeFusion under normal, outage, degraded, and ghost conditions."""
    from network_intelligence.phase8_8 import MultiDroneNetworkSession, SensorNodeHealth

    mn = MultiDroneNetworkSession()
    snap_nom = mn.step(0.25, include_clutter_ghost=False)
    err_nom = []
    for gt in snap_nom["ground_truth_entities"]:
        trk = next((t for t in snap_nom["fused_tracks"] if t["track_id"] == f"TRK_{gt['entity_id']}"), None)
        if trk:
            err_nom.append(math.dist(gt["position"], trk["position_m"]))

    # Clutter ghost injection
    snap_ghost = mn.step(0.25, include_clutter_ghost=True)

    # All-sensor outage
    mn.set_gnb_health("gNB_primary", SensorNodeHealth.OUTAGE)
    mn.set_gnb_health("gNB_backup", SensorNodeHealth.OUTAGE)
    mn.set_gnb_health("gNB_east", SensorNodeHealth.OUTAGE)
    snap_all_out = mn.step(0.25, include_clutter_ghost=False)

    return {
        "nominal_tracks": len(snap_nom["fused_tracks"]),
        "nominal_pos_errs_m": [round(e, 3) for e in err_nom],
        "ghost_test_raw_obs": snap_ghost["metrics"]["raw_obs_count"],
        "ghost_test_fused_tracks": snap_ghost["metrics"]["fused_track_count"],
        "ghost_test_suppressed": snap_ghost["metrics"]["suppressed_ghost_or_dup_count"],
        "all_sensors_outage_raw_obs": snap_all_out["metrics"]["raw_obs_count"],
        "all_sensors_outage_fused_tracks": snap_all_out["metrics"]["fused_track_count"],
        "all_sensors_outage_assignments": len(snap_all_out["resource_assignments"]),
    }


def main() -> None:
    report = {
        "datasets": audit_all_datasets(),
        "geometric_and_reflection_sensing": verify_geometric_and_reflection_sensing(),
        "live_sionna_rt": verify_live_sionna_rt_execution(),
        "isac_dsp_and_tracker": verify_isac_dsp_and_tracker(),
        "multi_node_fusion_and_faults": verify_multi_node_fusion_and_faults(),
    }
    out_p = OUT_DIR / "evidence_01_datasets_and_sensing.json"
    out_p.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("Saved:", out_p)
    print("Live Sionna LoS vs NLoS SNR drop (dB):", report["live_sionna_rt"]["snr_drop_on_nlos_db"])
    print("Live Sionna near vs far SNR drop (dB):", report["live_sionna_rt"]["snr_drop_on_distance_db"])
    print("ISAC Tracker Pos RMSE (m):", report["isac_dsp_and_tracker"]["pos_rmse_m"])
    print("Multi-node all-outage tracks:", report["multi_node_fusion_and_faults"]["all_sensors_outage_fused_tracks"])


if __name__ == "__main__":
    main()
