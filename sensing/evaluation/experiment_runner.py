"""Phase 8.2 end-to-end DSP, Detection, Localization, Tracking Evaluation & Visualizations."""

from __future__ import annotations

import json
import logging
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from sensing.config import C_LIGHT, SensingConfig, load_sensing_config
from sensing.detection.cfar import CfarConfig, CfarDetector2D
from sensing.detection.detection_models import DetectionRecord
from sensing.dsp.clutter_suppression import apply_clutter_suppression
from sensing.dsp.range_doppler_processor import RangeDopplerMap, RangeDopplerProcessor
from sensing.dsp.received_signal_model import NoiseAndClutterParams, ReceivedSignalModel
from sensing.dsp.waveform_generator import OfdmWaveformGenerator
from sensing.evaluation.detection_metrics import compute_detection_metrics
from sensing.evaluation.localization_metrics import compute_localization_metrics
from sensing.evaluation.tracking_metrics import compute_tracking_metrics
from sensing.localization.aoa_estimator import (
    ArrayAoaEstimator,
    build_sionna_4x4_world_positions_wavelengths,
)
from sensing.localization.cartesian_localizer import CartesianLocalizer3D
from sensing.observation_models import SensingFrameObservation
from sensing.tracking.ekf_tracker import RadarEkf6State, RadarEkf9StateCA
from sensing.tracking.track_manager import MultiTargetTracker, TrackFrameSnapshot
from sensing.utils.coordinate_utils import (
    cartesian_to_spherical,
    compute_radial_velocity_and_doppler,
    spherical_to_cartesian,
)
from sensing.utils.validation_utils import query_cpu_memory_mb
from simulation.scene_utils import extract_2d_map_geometry, load_munich_scene

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger("phase8_2_experiments")


def _load_episode_frames(tid: str, config: SensingConfig) -> List[SensingFrameObservation]:
    npz = np.load(PROJECT_ROOT / "datasets" / "phase8" / "observations" / f"{tid}_observations.npz")
    p_fid = npz["path_frame_id"]
    n_f = len(npz["frame_timestamps_s"])
    frames: List[SensingFrameObservation] = []
    for fid in range(n_f):
        idx = np.where(p_fid == fid)[0]
        c_f = np.transpose(npz["cir_ant_coeffs"][idx], (1, 2, 0)) if len(idx) else np.zeros((16, 16, 0), dtype=np.complex64)
        frames.append(
            SensingFrameObservation(
                frame_id=fid,
                timestamp_s=float(npz["frame_timestamps_s"][fid]),
                sensing_node_id=config.sensing_gnb.gnb_id,
                sensing_node_pos=list(config.sensing_gnb.position),
                carrier_frequency_hz=config.waveform.carrier_frequency_hz,
                num_tx_ant=16,
                num_rx_ant=16,
                num_valid_paths=len(idx),
                paths=[],
                cir_ant_coeffs=c_f,
                path_delays_s=npz["path_delays_s"][idx],
                path_dopplers_hz=npz["path_dopplers_hz"][idx],
                path_theta_r_deg=npz["path_theta_r_deg"][idx],
                path_phi_r_deg=npz["path_phi_r_deg"][idx],
                clutter_path_count=len(npz["clutter_delays_s"]),
                clutter_delays_s=npz["clutter_delays_s"],
                clutter_cir_ant_coeffs=npz["clutter_cir_ant_coeffs"],
            )
        )
    return frames


def run_pipeline_on_episode(
    tid: str,
    gt_df: pd.DataFrame,
    config: SensingConfig,
    noise_clutter: NoiseAndClutterParams,
    clutter_method: str = "mti_mean_sub",
    cfar_method: str = "os_cfar",
    pfa: float = 1e-5,
    aoa_method: str = "bartlett",
    ekf_kind: str = "cv_6state",
    save_debug_frame: Optional[int] = None,
) -> Dict[str, Any]:
    """Run full DSP -> CFAR -> AoA -> 3D Loc -> EKF Tracker on one episode (zero GT access)."""
    frames = _load_episode_frames(tid, config)
    ep_gt = gt_df[gt_df["trajectory_id"] == tid].copy()

    wf_gen = OfdmWaveformGenerator(config.waveform, tx_power_dbm=config.sensing_gnb.tx_power_dbm, seed=config.seed)
    rsm = ReceivedSignalModel(config.waveform, seed=config.seed)
    rdp = RangeDopplerProcessor(config.waveform, range_oversample=2, doppler_oversample=2, window="hann")
    det_engine = CfarDetector2D(CfarConfig(method=cfar_method, pfa=pfa, cluster_detections=True))

    pos_lam = build_sionna_4x4_world_positions_wavelengths(config.sensing_gnb.position, config.sensing_gnb.look_at)
    aoa_est = ArrayAoaEstimator(pos_lam)
    localizer = CartesianLocalizer3D(config.sensing_gnb.position, aoa_est, aoa_method=aoa_method)

    ekf = RadarEkf9StateCA(config.sensing_gnb.position) if ekf_kind == "ca_9state" else RadarEkf6State(config.sensing_gnb.position)
    tracker = MultiTargetTracker(config.sensing_gnb.position, ekf=ekf)

    # Precompute deterministic empty-scene clutter reference if requested
    empty_ref = None
    if clutter_method == "empty_scene_subtraction" and frames:
        empty_obs = SensingFrameObservation(
            0, 0.0, config.sensing_gnb.gnb_id, list(config.sensing_gnb.position),
            config.waveform.carrier_frequency_hz, 16, 16, 0, [],
            np.zeros((16, 16, 0), dtype=np.complex64), np.zeros(0), np.zeros(0), np.zeros(0), np.zeros(0),
            frames[0].clutter_path_count, frames[0].clutter_delays_s, frames[0].clutter_cir_ant_coeffs,
        )
        p_clean = NoiseAndClutterParams(
            include_noise=False,
            include_static_clutter=noise_clutter.include_static_clutter,
            sic_attenuation_db=noise_clutter.sic_attenuation_db,
            clutter_gain_db=noise_clutter.clutter_gain_db,
            tx_mode=noise_clutter.tx_mode,
        )
        empty_cube = rsm.synthesize(empty_obs, wf_gen.generate(0), p_clean, frame_seed_offset=0)
        empty_ref = np.mean(empty_cube.channel_est, axis=2, keepdims=True)

    per_frame_dets: Dict[int, List[DetectionRecord]] = {}
    per_frame_tracks: Dict[int, List[TrackFrameSnapshot]] = {}
    stage_ms = {"synth": [], "rd": [], "cfar": [], "aoa_loc": [], "track": []}
    debug_data: Dict[str, Any] = {}

    for obs in frames:
        fid = obs.frame_id
        wf = wf_gen.generate(fid)

        t0 = time.perf_counter()
        cube = rsm.synthesize(obs, wf, noise_clutter, frame_seed_offset=fid)
        t1 = time.perf_counter()

        z_sup = apply_clutter_suppression(cube.channel_est, method=clutter_method, empty_scene_clutter=empty_ref)
        rd_map = rdp.process(z_sup, noise_var_re_channel=cube.noise_power_per_re_w / max(cube.tx_power_per_re_w, 1e-18))
        t2 = time.perf_counter()

        cfar_dets, noise_est, thresh_map = det_engine.detect(rd_map, dof_per_cell=32)
        t3 = time.perf_counter()

        loc_recs = localizer.localize_frame(fid, obs.timestamp_s, cfar_dets)
        t4 = time.perf_counter()

        trk_snaps = tracker.step(fid, obs.timestamp_s, loc_recs)
        t5 = time.perf_counter()

        stage_ms["synth"].append((t1 - t0) * 1000.0)
        stage_ms["rd"].append((t2 - t1) * 1000.0)
        stage_ms["cfar"].append((t3 - t2) * 1000.0)
        stage_ms["aoa_loc"].append((t4 - t3) * 1000.0)
        stage_ms["track"].append((t5 - t4) * 1000.0)

        per_frame_dets[fid] = loc_recs
        per_frame_tracks[fid] = trk_snaps

        if save_debug_frame is not None and fid == save_debug_frame:
            rd_raw = rdp.process(cube.channel_est)
            spec_b = aoa_est.estimate_bartlett(cfar_dets[0].spatial_snapshot, return_spectrum=True) if cfar_dets else None
            spec_m = aoa_est.estimate_music_2d(cfar_dets[0].spatial_snapshot, return_spectrum=True) if cfar_dets else None
            debug_data = {
                "rd_raw": rd_raw,
                "rd_sup": rd_map,
                "thresh_map": thresh_map,
                "cfar_dets": cfar_dets,
                "spec_bartlett": spec_b,
                "spec_music": spec_m,
                "aoa_est": aoa_est,
            }

    det_m = compute_detection_metrics(per_frame_dets, ep_gt, gate_radius_m=10.0)
    loc_m = compute_localization_metrics(det_m["matched_pairs"])
    trk_m = compute_tracking_metrics(per_frame_tracks, ep_gt, gate_radius_m=12.0)

    det_clean = {k: v for k, v in det_m.items() if k != "matched_pairs"}
    return {
        "trajectory_id": tid,
        "split": str(ep_gt["split"].iloc[0]),
        "scenario_type": str(ep_gt["scenario_type"].iloc[0]),
        "detection": det_clean,
        "localization": loc_m,
        "tracking": trk_m,
        "mean_stage_ms": {k: round(float(np.mean(v)), 2) for k, v in stage_ms.items()},
        "per_frame_dets": per_frame_dets,
        "per_frame_tracks": per_frame_tracks,
        "debug_data": debug_data,
    }


def run_controlled_synthetic_experiments(config: SensingConfig) -> Dict[str, Any]:
    """Run empirical Pfa, Pd-vs-SNR, and RMSE-vs-range controlled experiments."""
    wf_gen = OfdmWaveformGenerator(config.waveform, config.sensing_gnb.tx_power_dbm, config.seed)
    rsm = ReceivedSignalModel(config.waveform, config.seed)
    rdp = RangeDopplerProcessor(config.waveform, 2, 2)
    pos_lam = build_sionna_4x4_world_positions_wavelengths(config.sensing_gnb.position, config.sensing_gnb.look_at)
    aoa_est = ArrayAoaEstimator(pos_lam)
    localizer = CartesianLocalizer3D(config.sensing_gnb.position, aoa_est, "bartlett")

    # 1. Empirical Pfa over 6 noise-only frames
    det_pfa = CfarDetector2D(CfarConfig(method="os_cfar", pfa=1e-4, cluster_detections=False))
    empty_obs = SensingFrameObservation(
        0, 0.0, config.sensing_gnb.gnb_id, list(config.sensing_gnb.position),
        config.waveform.carrier_frequency_hz, 16, 16, 0, [],
        np.zeros((16, 16, 0), dtype=np.complex64), np.zeros(0), np.zeros(0), np.zeros(0), np.zeros(0),
    )
    false_cells = 0
    total_cells = 0
    for seed_i in range(6):
        cube = rsm.synthesize(empty_obs, wf_gen.generate(seed_i), NoiseAndClutterParams(include_static_clutter=False), seed_i)
        rd = rdp.process(cube.channel_est)
        d_l, _, _ = det_pfa.detect(rd, dof_per_cell=32)
        false_cells += len(d_l)
        n_r_valid = int(np.sum((rd.range_axis_m >= 4.0) & (rd.range_axis_m <= 300.0)))
        total_cells += n_r_valid * rd.power_map.shape[1]
    emp_pfa = float(false_cells / max(total_cells, 1))

    # 2. Controlled Range & Speed sweep (30, 60, 90, 120 m) using physical free-space radar equation + small-UAV RCS (-12.81 dBsm)
    det_c = CfarDetector2D(CfarConfig(method="os_cfar", pfa=1e-5, cluster_detections=True))
    lam = config.waveform.wavelength_m
    sigma_m2 = 10.0 ** (-12.81 / 10.0)  # TR38901 uav-small-size mean RCS
    range_sweep = []
    for rng_m, speed_mps in ((30.0, 5.0), (60.0, 10.0), (90.0, 18.0), (120.0, 28.0)):
        gt_pos = spherical_to_cartesian(config.sensing_gnb.position, rng_m, 105.0, 72.0)
        u_hat = (gt_pos - np.array(config.sensing_gnb.position)) / rng_m
        gt_vel = -speed_mps * u_hat  # approaching
        vr, fd = compute_radial_velocity_and_doppler(config.sensing_gnb.position, gt_pos, gt_vel, config.waveform.carrier_frequency_hz)
        # Monostatic radar path power gain: G = sigma * lam^2 / ((4*pi)^3 * R^4)
        p_gain = sigma_m2 * (lam ** 2) / (((4.0 * np.pi) ** 3) * (rng_m ** 4))
        th_rad, ph_rad = np.deg2rad(105.0), np.deg2rad(72.0)
        u_w = np.array([np.sin(th_rad) * np.cos(ph_rad), np.sin(th_rad) * np.sin(ph_rad), np.cos(th_rad)])
        sv = np.exp(1j * 2.0 * np.pi * (pos_lam @ u_w))
        cir_mat = np.sqrt(p_gain) * np.outer(sv, sv)[:, :, None].astype(np.complex64)
        obs_s = SensingFrameObservation(
            0, 0.0, config.sensing_gnb.gnb_id, list(config.sensing_gnb.position),
            config.waveform.carrier_frequency_hz, 16, 16, 1, [], cir_mat,
            np.array([2.0 * rng_m / C_LIGHT]), np.array([fd]), np.array([105.0]), np.array([72.0]),
        )
        hits = 0
        pos_errs = []
        rng_errs = []
        n_trials = 5
        for tr in range(n_trials):
            cube = rsm.synthesize(obs_s, wf_gen.generate(tr), NoiseAndClutterParams(include_static_clutter=False, tx_mode="boresight_beam"), tr)
            rd = rdp.process(cube.channel_est)
            d2, _, _ = det_c.detect(rd, dof_per_cell=32)
            recs = localizer.localize_frame(tr, 0.0, d2)
            if recs:
                best = min(recs, key=lambda r: np.linalg.norm(np.array([r.est_x_m, r.est_y_m, r.est_z_m]) - gt_pos))
                err = float(np.linalg.norm(np.array([best.est_x_m, best.est_y_m, best.est_z_m]) - gt_pos))
                if err < 15.0:
                    hits += 1
                    pos_errs.append(err)
                    rng_errs.append(abs(best.est_range_m - rng_m))
        range_sweep.append({
            "range_m": rng_m,
            "speed_mps": speed_mps,
            "pd": round(hits / n_trials, 3),
            "range_rmse_m": round(float(np.sqrt(np.mean(np.square(rng_errs)))), 4) if rng_errs else None,
            "pos_3d_rmse_m": round(float(np.sqrt(np.mean(np.square(pos_errs)))), 4) if pos_errs else None,
        })

    return {
        "empirical_pfa_target_1e4": {"false_cells": false_cells, "total_cells": total_cells, "empirical_pfa": emp_pfa},
        "controlled_range_speed_sweep": range_sweep,
    }


def _generate_plots(
    ep_results: Dict[str, Any],
    pd_snr_curve: List[Dict[str, Any]],
    ctrl_synth: Dict[str, Any],
    gt_df: pd.DataFrame,
    config: SensingConfig,
    out_dir: Path,
) -> List[str]:
    out_dir.mkdir(parents=True, exist_ok=True)
    saved: List[str] = []

    # 1 & 2. Range-Doppler Heatmaps + 1D CFAR Threshold Profile (from p8_traj_06 frame 5)
    dbg = ep_results["p8_traj_06_multi_drone_crossing"]["debug_data"]
    if dbg:
        rd_raw = dbg["rd_raw"]
        rd_sup = dbg["rd_sup"]
        thresh = dbg["thresh_map"]
        cfar_dets = dbg["cfar_dets"]
        r_mask = rd_sup.range_axis_m <= 150.0
        r_ax = rd_sup.range_axis_m[r_mask]
        d_ax = rd_sup.doppler_axis_hz

        fig, axes = plt.subplots(1, 2, figsize=(13, 5))
        p_raw_db = 10.0 * np.log10(np.maximum(rd_raw.power_map[r_mask, :], 1e-24))
        p_sup_db = 10.0 * np.log10(np.maximum(rd_sup.power_map[r_mask, :], 1e-24))
        im0 = axes[0].imshow(p_raw_db, aspect="auto", origin="lower", extent=[d_ax[0], d_ax[-1], r_ax[0], r_ax[-1]], cmap="inferno")
        axes[0].set_title("Raw Range-Doppler Map (Before Clutter Suppression)")
        axes[0].set_xlabel("Doppler (Hz)"); axes[0].set_ylabel("Range (m)")
        fig.colorbar(im0, ax=axes[0], label="Power (dB)")

        im1 = axes[1].imshow(p_sup_db, aspect="auto", origin="lower", extent=[d_ax[0], d_ax[-1], r_ax[0], r_ax[-1]], cmap="inferno")
        for dt in cfar_dets:
            if dt.range_m <= 150.0:
                axes[1].scatter(dt.doppler_hz, dt.range_m, s=110, facecolors="none", edgecolors="#22d3ee", linewidths=2)
        axes[1].set_title("MTI Suppressed Range-Doppler + OS-CFAR Detections")
        axes[1].set_xlabel("Doppler (Hz)"); axes[1].set_ylabel("Range (m)")
        fig.colorbar(im1, ax=axes[1], label="Power (dB)")
        p1 = out_dir / "01_range_doppler_heatmaps.png"
        fig.tight_layout(); fig.savefig(p1, dpi=180); plt.close(fig); saved.append(str(p1))

        # 2. 1D Range Cut at strongest detection Doppler bin
        if cfar_dets:
            d_bin = cfar_dets[0].doppler_bin
            fig, ax = plt.subplots(figsize=(10, 4.5))
            ax.plot(r_ax, p_sup_db[:, d_bin], label="RD Power Cut (dB)", color="#2563eb")
            th_db = 10.0 * np.log10(np.maximum(thresh[r_mask, d_bin], 1e-24))
            ax.plot(r_ax, th_db, "--", label="OS-CFAR Threshold (dB)", color="#dc2626")
            ax.scatter([cfar_dets[0].range_m], [10.0 * np.log10(max(cfar_dets[0].peak_power, 1e-24))], c="#10b981", s=80, zorder=5, label="CFAR Peak")
            ax.set_xlabel("Range (m)"); ax.set_ylabel("Power (dB)")
            ax.set_title(f"2D OS-CFAR Range Cut at f_D = {d_ax[d_bin]:.1f} Hz")
            ax.legend(); ax.grid(True, alpha=0.25)
            p2 = out_dir / "02_cfar_threshold_profile.png"
            fig.tight_layout(); fig.savefig(p2, dpi=180); plt.close(fig); saved.append(str(p2))

        # 3. AoA Spectra (Bartlett vs 2D MUSIC)
        if dbg.get("spec_bartlett") and dbg.get("spec_music"):
            aoa_e = dbg["aoa_est"]
            fig, axes = plt.subplots(1, 2, figsize=(12, 4.5))
            sb = 10.0 * np.log10(np.maximum(dbg["spec_bartlett"].spectrum_2d, 1e-12))
            sm = 10.0 * np.log10(np.maximum(dbg["spec_music"].spectrum_2d, 1e-12))
            ext = [aoa_e.phi_grid_deg[0], aoa_e.phi_grid_deg[-1], aoa_e.theta_grid_deg[0], aoa_e.theta_grid_deg[-1]]
            axes[0].imshow(sb, aspect="auto", origin="lower", extent=ext, cmap="viridis")
            axes[0].set_title(f"Bartlett 2D Spectrum (theta={dbg['spec_bartlett'].theta_deg:.1f}°, phi={dbg['spec_bartlett'].phi_deg:.1f}°)")
            axes[0].set_xlabel("Azimuth phi (deg)"); axes[0].set_ylabel("Zenith theta (deg)")
            axes[1].imshow(sm, aspect="auto", origin="lower", extent=ext, cmap="viridis")
            axes[1].set_title(f"FB-Smoothed 2D MUSIC (theta={dbg['spec_music'].theta_deg:.1f}°, phi={dbg['spec_music'].phi_deg:.1f}°)")
            axes[1].set_xlabel("Azimuth phi (deg)"); axes[1].set_ylabel("Zenith theta (deg)")
            p3 = out_dir / "03_aoa_angle_spectra.png"
            fig.tight_layout(); fig.savefig(p3, dpi=180); plt.close(fig); saved.append(str(p3))

    # 4. GT vs Estimated Positions & Confirmed Tracks on Munich 2D Map
    scene = load_munich_scene(frequency_hz=config.waveform.carrier_frequency_hz, merge_shapes=False)
    map_geo = extract_2d_map_geometry(scene)
    fig, ax = plt.subplots(figsize=(11, 8.5))
    for b in map_geo["buildings"]:
        poly = np.asarray(b["polygon"])
        ax.fill(poly[:, 0], poly[:, 1], color="#cbd5e1", edgecolor="#64748b", linewidth=0.5, alpha=0.55)
    gpos = config.sensing_gnb.position
    ax.scatter(gpos[0], gpos[1], marker="^", s=150, c="#1d4ed8", zorder=7, label="gNB_primary (Monostatic)")

    for tid in ("p8_traj_01_single_approach", "p8_traj_05_los_to_nlos", "p8_traj_06_multi_drone_crossing"):
        sub_gt = gt_df[gt_df["trajectory_id"] == tid]
        for _, g in sub_gt.groupby("target_id"):
            ax.plot(g["pos_x_m"], g["pos_y_m"], "k--", lw=1.4, alpha=0.7)
        tracks = [s for lst in ep_results[tid]["per_frame_tracks"].values() for s in lst]
        if tracks:
            t_df = pd.DataFrame([s.__dict__ for s in tracks])
            for trk_id, tg in t_df.groupby("track_id"):
                ax.plot(tg["est_x_m"], tg["est_y_m"], lw=2.2, label=f"{tid[:10]}:{trk_id}")
    ax.set_xlim(-35, 75); ax.set_ylim(15, 115)
    ax.set_xlabel("X (m)"); ax.set_ylabel("Y (m)")
    ax.set_title("Phase 8.2 Ground-Truth (Dashed) vs. Confirmed EKF Radar Tracks (Solid)")
    ax.legend(loc="best", fontsize=8); ax.grid(True, alpha=0.25)
    p4 = out_dir / "04_gt_vs_estimated_positions_2d.png"
    fig.tight_layout(); fig.savefig(p4, dpi=180); plt.close(fig); saved.append(str(p4))

    # 5. 3D Trajectory Comparison on p8_traj_06_multi_drone_crossing
    fig = plt.figure(figsize=(10, 7))
    ax3 = fig.add_subplot(111, projection="3d")
    gt6 = gt_df[gt_df["trajectory_id"] == "p8_traj_06_multi_drone_crossing"]
    for tgt, g in gt6.groupby("target_id"):
        ax3.plot(g["pos_x_m"], g["pos_y_m"], g["pos_z_m"], "--", lw=2, label=f"GT {tgt}")
    tr6 = pd.DataFrame([s.__dict__ for lst in ep_results["p8_traj_06_multi_drone_crossing"]["per_frame_tracks"].values() for s in lst])
    for trk_id, tg in tr6.groupby("track_id"):
        ax3.plot(tg["est_x_m"], tg["est_y_m"], tg["est_z_m"], lw=2.4, label=f"EKF {trk_id}")
    ax3.set_xlabel("X (m)"); ax3.set_ylabel("Y (m)"); ax3.set_zlabel("Z (m)")
    ax3.set_title("3D Multi-Target EKF Tracking vs. Ground Truth (p8_traj_06)")
    ax3.legend(); fig.tight_layout()
    p5 = out_dir / "05_3d_trajectory_comparison.png"
    fig.savefig(p5, dpi=180); plt.close(fig); saved.append(str(p5))

    # 6. Multi-Target Tracking Timeline (X, Y, Speed)
    fig, axes = plt.subplots(3, 1, figsize=(10, 8), sharex=True)
    for tgt, g in gt6.groupby("target_id"):
        axes[0].plot(g["timestamp_s"], g["pos_x_m"], "--", label=f"GT {tgt}")
        axes[1].plot(g["timestamp_s"], g["pos_y_m"], "--")
        axes[2].plot(g["timestamp_s"], g["speed_mps"], "--")
    for trk_id, tg in tr6.groupby("track_id"):
        axes[0].plot(tg["timestamp_s"], tg["est_x_m"], lw=2, label=f"EKF {trk_id}")
        axes[1].plot(tg["timestamp_s"], tg["est_y_m"], lw=2)
        axes[2].plot(tg["timestamp_s"], tg["est_speed_mps"], lw=2)
    axes[0].set_ylabel("X (m)"); axes[0].legend(); axes[0].set_title("Multi-Target EKF State Convergence (p8_traj_06)")
    axes[1].set_ylabel("Y (m)"); axes[2].set_ylabel("Speed (m/s)"); axes[2].set_xlabel("Time (s)")
    for a in axes: a.grid(True, alpha=0.25)
    p6 = out_dir / "06_multi_target_tracking_timeline.png"
    fig.tight_layout(); fig.savefig(p6, dpi=180); plt.close(fig); saved.append(str(p6))

    # 7. Pd vs Noise Figure / RCS Sweep
    fig, ax = plt.subplots(figsize=(8.5, 4.5))
    ax.plot([x["label"] for x in pd_snr_curve], [x["pd_overall"] for x in pd_snr_curve], "o-", lw=2, color="#2563eb")
    ax.set_ylim(0, 1.05); ax.set_ylabel("Probability of Detection (Pd)")
    ax.set_title("Phase 8.2 Detection Probability Under Noise & RCS Sweeps (p8_traj_01)")
    ax.tick_params(axis="x", rotation=20); ax.grid(True, alpha=0.25)
    p7 = out_dir / "07_pd_vs_snr.png"
    fig.tight_layout(); fig.savefig(p7, dpi=180); plt.close(fig); saved.append(str(p7))

    # 8. Localization RMSE vs Range
    sw = [r for r in ctrl_synth["controlled_range_speed_sweep"] if r["pos_3d_rmse_m"] is not None]
    if sw:
        fig, ax = plt.subplots(figsize=(8.5, 4.5))
        ax.plot([r["range_m"] for r in sw], [r["range_rmse_m"] for r in sw], "o-", label="Range RMSE (m)", color="#10b981")
        ax.plot([r["range_m"] for r in sw], [r["pos_3d_rmse_m"] for r in sw], "s-", label="3D Pos RMSE (m)", color="#f97316")
        ax.set_xlabel("Target Range (m)"); ax.set_ylabel("RMSE (m)")
        ax.set_title("Controlled Localization RMSE vs. Target Range (uav-small-size)")
        ax.legend(); ax.grid(True, alpha=0.25)
        p8 = out_dir / "08_localization_rmse_vs_range.png"
        fig.tight_layout(); fig.savefig(p8, dpi=180); plt.close(fig); saved.append(str(p8))

    return saved


def run_all_phase8_2_experiments() -> Dict[str, Any]:
    config = load_sensing_config()
    gt_df = pd.read_csv(PROJECT_ROOT / "datasets" / "phase8" / "ground_truth" / "phase8_1_ground_truth.csv")
    out_dir = PROJECT_ROOT / "simulation" / "outputs" / "phase8_2"
    out_dir.mkdir(parents=True, exist_ok=True)

    t_all = time.perf_counter()
    trajectories = list(gt_df["trajectory_id"].unique())

    # 1. Baseline pipeline across all 6 Phase 8.1 scenarios
    baseline_nc = NoiseAndClutterParams(tx_mode="boresight_beam", sic_attenuation_db=90.0)
    ep_results: Dict[str, Any] = {}
    csv_rows: List[Dict[str, Any]] = []

    for tid in trajectories:
        logger.info("Evaluating baseline Phase 8.2 pipeline on %s...", tid)
        dbg_f = 5 if tid == "p8_traj_06_multi_drone_crossing" else None
        res = run_pipeline_on_episode(tid, gt_df, config, baseline_nc, save_debug_frame=dbg_f)
        ep_results[tid] = res
        csv_rows.append({
            "trajectory_id": tid,
            "split": res["split"],
            "scenario_type": res["scenario_type"],
            **res["detection"],
            **{f"loc_{k}": v for k, v in res["localization"].items()},
            **{f"trk_{k}": v for k, v in res["tracking"].items() if k != "unique_confirmed_track_ids"},
        })

    pd.DataFrame(csv_rows).to_csv(out_dir / "phase8_2_scenario_metrics.csv", index=False)

    # 2. Comparative ablation studies (TX mode, AoA method, CFAR method, Clutter suppression on hover, CA-EKF vs CV-EKF)
    comparisons = {
        "tx_mode_broad_vs_boresight_traj01": {
            "boresight_beam": {k: v for k, v in ep_results["p8_traj_01_single_approach"].items() if k in ("detection", "localization", "tracking")},
            "broad_tx_element": {k: v for k, v in run_pipeline_on_episode("p8_traj_01_single_approach", gt_df, config, NoiseAndClutterParams(tx_mode="broad_tx_element")).items() if k in ("detection", "localization", "tracking")},
        },
        "aoa_bartlett_vs_music2d_traj06": {
            "bartlett": ep_results["p8_traj_06_multi_drone_crossing"]["localization"],
            "music_2d": run_pipeline_on_episode("p8_traj_06_multi_drone_crossing", gt_df, config, baseline_nc, aoa_method="music_2d")["localization"],
        },
        "cfar_os_vs_ca_traj06": {
            "os_cfar": ep_results["p8_traj_06_multi_drone_crossing"]["detection"],
            "ca_cfar": run_pipeline_on_episode("p8_traj_06_multi_drone_crossing", gt_df, config, baseline_nc, cfar_method="ca_cfar")["detection"],
        },
        "clutter_suppression_hover_traj04": {
            m: run_pipeline_on_episode("p8_traj_04_hovering_drone", gt_df, config, baseline_nc, clutter_method=m)["detection"]
            for m in ("none", "mti_mean_sub", "empty_scene_subtraction")
        },
        "ekf_cv6_vs_ca9_traj06": {
            "cv_6state": ep_results["p8_traj_06_multi_drone_crossing"]["tracking"],
            "ca_9state": run_pipeline_on_episode("p8_traj_06_multi_drone_crossing", gt_df, config, baseline_nc, ekf_kind="ca_9state")["tracking"],
        },
    }

    # 3. Stress sweeps (Noise, Weak RCS, SIC Leakage, Strong Clutter)
    pd_snr_curve = []
    for label, p_cfg in (
        ("HighSNR (+6dB RCS)", NoiseAndClutterParams(tx_mode="boresight_beam", target_rcs_offset_db=6.0)),
        ("Nominal (NF+0dB)", NoiseAndClutterParams(tx_mode="boresight_beam", noise_figure_offset_db=0.0)),
        ("MedSNR (NF+6dB)", NoiseAndClutterParams(tx_mode="boresight_beam", noise_figure_offset_db=6.0)),
        ("LowSNR (NF+12dB)", NoiseAndClutterParams(tx_mode="boresight_beam", noise_figure_offset_db=12.0)),
        ("WeakTarget (-6dB RCS)", NoiseAndClutterParams(tx_mode="boresight_beam", target_rcs_offset_db=-6.0)),
        ("StrongClutter (+20dB)", NoiseAndClutterParams(tx_mode="boresight_beam", clutter_gain_db=20.0)),
        ("HighSICLeak (30dB SIC)", NoiseAndClutterParams(tx_mode="boresight_beam", sic_attenuation_db=30.0)),
    ):
        r = run_pipeline_on_episode("p8_traj_01_single_approach", gt_df, config, p_cfg)
        pd_snr_curve.append({"label": label, **r["detection"], "pos_3d_rmse_m": r["localization"]["pos_3d_rmse_m"]})

    # 4. Controlled Pfa & range/speed sweep
    ctrl_synth = run_controlled_synthetic_experiments(config)

    # 5. Visualizations
    plots = _generate_plots(ep_results, pd_snr_curve, ctrl_synth, gt_df, config, out_dir)

    report = {
        "phase": "8.2",
        "baseline_config": {
            "tx_mode": "boresight_beam",
            "clutter_method": "mti_mean_sub",
            "cfar_method": "os_cfar",
            "cfar_pfa": 1e-5,
            "aoa_method": "bartlett",
            "ekf_model": "cv_6state",
        },
        "per_episode_baseline": {
            tid: {
                "split": r["split"],
                "scenario_type": r["scenario_type"],
                "detection": r["detection"],
                "localization": r["localization"],
                "tracking": r["tracking"],
                "mean_stage_ms": r["mean_stage_ms"],
            }
            for tid, r in ep_results.items()
        },
        "comparisons": comparisons,
        "stress_sweeps_traj01": pd_snr_curve,
        "controlled_experiments": ctrl_synth,
        "total_runtime_s": round(time.perf_counter() - t_all, 2),
        "cpu_rss_mb": query_cpu_memory_mb(),
        "plots_saved": plots,
    }
    with (out_dir / "phase8_2_evaluation_report.json").open("w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)

    logger.info("Phase 8.2 full evaluation complete in %.2fs -> %s", report["total_runtime_s"], out_dir)
    return report


if __name__ == "__main__":
    run_all_phase8_2_experiments()
