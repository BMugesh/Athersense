"""Phase 8.3.1 comprehensive Stage B-E experiment & stress-test runner."""

from __future__ import annotations

import json
import logging
import pickle
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from models.degradation_predictor import predict_with_candidate
from models.feature_engineering import build_causal_dataset
from models.model_registry import load_saved_predictor
from sensing.bistatic.bistatic_config import BistaticConfig, load_bistatic_config
from sensing.bistatic.bistatic_dsp import BistaticDspPipeline
from sensing.bistatic.bistatic_geometry import compute_bistatic_doppler, compute_bistatic_path_length_and_delay
from sensing.bistatic.bistatic_observation_models import BistaticDetectionRecord, DualNodeFrameObservation
from sensing.bistatic.bistatic_simulator import DualNodeIsacSimulator
from sensing.bistatic.bistatic_validation import build_phase8_3_scenarios
from sensing.config import SensingConfig, SensingTargetSpec, load_sensing_config
from sensing.detection.cfar import CfarConfig, CfarDetector2D
from sensing.detection.detection_models import DetectionRecord
from sensing.dsp.clutter_suppression import apply_clutter_suppression
from sensing.dsp.range_doppler_processor import RangeDopplerProcessor
from sensing.dsp.received_signal_model import NoiseAndClutterParams, ReceivedSignalModel
from sensing.dsp.waveform_generator import OfdmWaveformGenerator
from sensing.evaluation.detection_metrics import compute_detection_metrics
from sensing.evaluation.localization_metrics import compute_localization_metrics
from sensing.fusion.track_fusion import FusedTrackSnapshot, MultiSensorFusionTracker
from sensing.ground_truth.ground_truth_manager import GroundTruthManager
from sensing.ground_truth.trajectory_generator import MotionSegment, MultiTargetScenarioSpec, TargetMotionSpec
from sensing.localization.aoa_estimator import ArrayAoaEstimator, build_sionna_4x4_world_positions_wavelengths
from sensing.localization.cartesian_localizer import CartesianLocalizer3D
from sensing.phase8_3_1.hardened_advisory import (
    HardenedBlockageAdvisoryGenerator,
    evaluate_three_comm_policies,
)
from sensing.phase8_3_1.hardened_cfar import (
    AnnotatedDetection,
    HardenedCfarConfig,
    HardenedDualNodeDsp,
)
from sensing.phase8_3_1.hardened_tracker import (
    CovarianceIntersectionFusionRunner,
    HardenedMultiSensorTracker,
    HardenedTrackerConfig,
    evaluate_stage_b_tracking_purity,
)
from sensing.tracking.track_manager import MultiTargetTracker
from sensing.utils.validation_utils import query_cpu_memory_mb, query_gpu_memory_mb
from simulation.dynamic_channel_simulator import DynamicChannelSimulator
from simulation.scene_utils import extract_2d_map_geometry, load_munich_scene
from simulation.simulation_config import PROJECT_ROOT, load_config
from simulation.trajectory_generator import TrajectorySpec, WaypointSegment

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger("phase8_3_1")


def build_phase8_3_1_scenarios() -> Dict[str, MultiTargetScenarioSpec]:
    """Fixed Phase 8.3 demos + additional held-out high-mobility & backup-viable scenarios."""
    p83 = {s.trajectory_id: s for s in build_phase8_3_scenarios()}
    scns = {
        "p8_3_demo1_obstructed_drone": p83["p8_3_demo1_obstructed_drone"],
        "p8_3_demo2_two_node_crossing": p83["p8_3_demo2_two_node_crossing"],
        "p8_3_demo3_blockage_advisory": p83["p8_3_demo3_blockage_advisory"],
        # Held-out tight fast crossing (12 m/s, 2.0 m vertical separation)
        "p8_3_1_tight_crossing_fast": MultiTargetScenarioSpec(
            scenario_id="SCN_P831_FAST_CROSS",
            trajectory_id="p8_3_1_tight_crossing_fast",
            split="test",
            scenario_type="fast_tight_crossing",
            description="Two fast crossing drones (~11.5 m/s) with closer spatial separation (2 m vertical offset).",
            targets=[
                TargetMotionSpec(
                    target_spec=SensingTargetSpec("uav_01", "uav-small-size"),
                    start_pos=[14.0, 68.0, 11.0],
                    segments=[MotionSegment([54.0, 96.0, 12.0], duration_s=4.0, mode="linear", label="fast_ne")],
                    trajectory_type="multiple_crossing_drones",
                ),
                TargetMotionSpec(
                    target_spec=SensingTargetSpec("uav_02", "uav-large-size"),
                    start_pos=[54.0, 70.0, 13.0],
                    segments=[MotionSegment([14.0, 98.0, 14.0], duration_s=4.0, mode="linear", label="fast_nw")],
                    trajectory_type="multiple_crossing_drones",
                ),
            ],
        ),
        # Held-out transition where Primary is occluded at x=-15..-19 while Backup remains clear NW LoS!
        "p8_3_1_heldout_backup_viable_blockage": MultiTargetScenarioSpec(
            scenario_id="SCN_P831_BACKUP_VIABLE",
            trajectory_id="p8_3_1_heldout_backup_viable_blockage",
            split="test",
            scenario_type="backup_viable_los_to_nlos",
            description="Drone flies from plaza behind Neues Rathaus corner where gNB_primary loses LoS while gNB_backup retains clear LoS.",
            targets=[
                TargetMotionSpec(
                    target_spec=SensingTargetSpec("uav_01", "uav-large-size"),
                    start_pos=[12.0, 74.0, 10.0],
                    segments=[
                        MotionSegment([-15.0, 68.0, 10.0], duration_s=3.0, mode="linear", label="approach_corner"),
                        MotionSegment([-18.0, 76.0, 10.0], duration_s=2.0, mode="linear", label="backup_clear_corridor"),
                    ],
                    trajectory_type="los_to_nlos_transition",
                )
            ],
        ),
    }
    return scns


def _simulate_cached_observations(
    scns: Dict[str, MultiTargetScenarioSpec],
    sim: DualNodeIsacSimulator,
    bi_cfg: BistaticConfig,
    gt_mgr: GroundTruthManager,
    cache_path: Optional[Path] = None,
) -> Dict[str, Tuple[pd.DataFrame, List[DualNodeFrameObservation]]]:
    if cache_path is not None and cache_path.exists():
        logger.info("Loading cached Sionna observations from %s", cache_path)
        with cache_path.open("rb") as f:
            return pickle.load(f)

    cached: Dict[str, Tuple[pd.DataFrame, List[DualNodeFrameObservation]]] = {}
    for idx, (tid, scn) in enumerate(scns.items(), 1):
        logger.info("[%d/%d] Caching Sionna dual-node observations: %s", idx, len(scns), tid)
        gt_df = gt_mgr.generate_scenario_ground_truth(
            scn, dt_s=bi_cfg.dt_s, sensor_pos=bi_cfg.mono_rx_gnb.position, carrier_hz=bi_cfg.waveform.carrier_frequency_hz
        )
        pts_all = gt_df[["pos_x_m", "pos_y_m", "pos_z_m"]].to_numpy(dtype=float)
        dual_vis = sim.check_dual_leg_visibility(pts_all)
        for k in ("gt_tx_los_visible", "gt_mono_los_visible", "gt_backup_rx_los_visible", "gt_bistatic_direct_visible"):
            gt_df[k] = [v[k] for v in dual_vis]

        specs = [t.target_spec for t in scn.targets]
        fids = sorted(gt_df["frame_id"].unique())
        f0 = gt_df[gt_df["frame_id"] == fids[0]]
        init_pos = {r["target_id"]: [r["pos_x_m"], r["pos_y_m"], r["pos_z_m"]] for _, r in f0.iterrows()}
        init_vel = {r["target_id"]: [r["vel_x_mps"], r["vel_y_mps"], r["vel_z_mps"]] for _, r in f0.iterrows()}

        if not sim.is_initialized:
            sim.initialize_scene(specs, init_pos, init_vel)
        else:
            sim.reset_targets(specs, init_pos, init_vel)

        obs_list: List[DualNodeFrameObservation] = []
        for fid in fids:
            fdf = gt_df[gt_df["frame_id"] == fid]
            ts = float(fdf["timestamp_s"].iloc[0])
            pos_map = {r["target_id"]: [r["pos_x_m"], r["pos_y_m"], r["pos_z_m"]] for _, r in fdf.iterrows()}
            vel_map = {r["target_id"]: [r["vel_x_mps"], r["vel_y_mps"], r["vel_z_mps"]] for _, r in fdf.iterrows()}
            obs_list.append(sim.step(int(fid), ts, pos_map, vel_map))
        cached[tid] = (gt_df, obs_list)
    if cache_path is not None:
        with cache_path.open("wb") as f:
            pickle.dump(cached, f)
    return cached


def _run_legacy_baseline(
    gt_df: pd.DataFrame,
    obs_list: List[DualNodeFrameObservation],
    bi_cfg: BistaticConfig,
    mono_cfg: SensingConfig,
) -> Dict[str, Any]:
    wf_gen = OfdmWaveformGenerator(mono_cfg.waveform, tx_power_dbm=mono_cfg.sensing_gnb.tx_power_dbm, seed=mono_cfg.seed)
    rsm = ReceivedSignalModel(mono_cfg.waveform, seed=mono_cfg.seed)
    rdp = RangeDopplerProcessor(mono_cfg.waveform, 2, 2, "hann")
    det_m = CfarDetector2D(CfarConfig(method="os_cfar", pfa=1e-5, cluster_detections=True))
    pos_m = build_sionna_4x4_world_positions_wavelengths(mono_cfg.sensing_gnb.position, mono_cfg.sensing_gnb.look_at)
    loc_m = CartesianLocalizer3D(mono_cfg.sensing_gnb.position, ArrayAoaEstimator(pos_m), "bartlett")
    bi_dsp = BistaticDspPipeline(bi_cfg, pfa=1e-5, aoa_method="bartlett")

    fused_trk = MultiSensorFusionTracker(bi_cfg.tx_gnb.position, bi_cfg.mono_rx_gnb.position, bi_cfg.bistatic_rx_gnb.position)
    nc_m = NoiseAndClutterParams(tx_mode="boresight_beam", sic_attenuation_db=90.0)
    nc_b = NoiseAndClutterParams(tx_mode="boresight_beam", sic_attenuation_db=0.0)

    mono_by_f, bi_by_f, trk_by_f = {}, {}, {}
    for dual in obs_list:
        fid, ts = dual.frame_id, dual.timestamp_s
        wf = wf_gen.generate(fid)
        cm = rsm.synthesize(dual.monostatic_obs, wf, nc_m, frame_seed_offset=fid)
        rd = rdp.process(apply_clutter_suppression(cm.channel_est, "mti_mean_sub"))
        d2, _, _ = det_m.detect(rd, dof_per_cell=32)
        mr = loc_m.localize_frame(fid, ts, d2)
        br = bi_dsp.process_frame(dual.bistatic_obs, noise_clutter=nc_b)
        mono_by_f[fid] = mr
        bi_by_f[fid] = br
        trk_by_f[fid] = fused_trk.step(fid, ts, mr, br)

    md = compute_detection_metrics(mono_by_f, gt_df, gate_radius_m=12.0)
    purity = evaluate_stage_b_tracking_purity(trk_by_f, gt_df, gate_radius_m=12.0)
    return {
        "mono_detection": {k: v for k, v in md.items() if k != "matched_pairs"},
        "fused_tracking": purity,
        "tracks_by_f": trk_by_f,
    }


def _evaluate_bistatic_geometry_errors(
    bi_dets_by_f: Dict[int, List[BistaticDetectionRecord]],
    gt_df: pd.DataFrame,
    bi_cfg: BistaticConfig,
    gate_radius_m: float = 15.0,
) -> Dict[str, Any]:
    """Compute exact bistatic polar (L_bi, fd_bi) and 3D world RMSE without primary-frame mismatch."""
    det_wrap = {
        fid: [
            DetectionRecord(
                d.detection_id, d.frame_id, d.timestamp_s, d.est_bistatic_path_length_m,
                d.est_bistatic_doppler_hz, d.est_bistatic_range_rate_mps,
                d.est_zenith_theta_deg, d.est_azimuth_phi_deg, d.est_elevation_deg,
                d.est_x_m, d.est_y_m, d.est_z_m, d.snr_db, d.confidence, d.aoa_method,
            )
            for d in lst if d.est_x_m is not None
        ]
        for fid, lst in bi_dets_by_f.items()
    }
    dm = compute_detection_metrics(det_wrap, gt_df, gate_radius_m=gate_radius_m)
    l_errs, fd_errs, p_errs = [], [], []
    tx_p = bi_cfg.tx_gnb.position
    rx_p = bi_cfg.bistatic_rx_gnb.position
    fc = bi_cfg.waveform.carrier_frequency_hz
    for pair in dm["matched_pairs"]:
        det = pair["det"]
        gt_r = pair["gt"]
        pos = np.array([gt_r["pos_x_m"], gt_r["pos_y_m"], gt_r["pos_z_m"]], dtype=np.float64)
        vel = np.array([gt_r["vel_x_mps"], gt_r["vel_y_mps"], gt_r["vel_z_mps"]], dtype=np.float64)
        l_gt, _ = compute_bistatic_path_length_and_delay(tx_p, rx_p, pos)
        _, fd_gt = compute_bistatic_doppler(tx_p, rx_p, pos, vel, carrier_hz=fc)
        l_errs.append(det.est_range_m - l_gt)
        fd_errs.append(det.est_doppler_hz - fd_gt)
        p_errs.append(float(np.linalg.norm([det.est_x_m - pos[0], det.est_y_m - pos[1], det.est_z_m - pos[2]])))
    return {
        "detection": {k: v for k, v in dm.items() if k != "matched_pairs"},
        "bistatic_path_sum_rmse_m": round(float(np.sqrt(np.mean(np.square(l_errs)))), 4) if l_errs else None,
        "bistatic_doppler_rmse_hz": round(float(np.sqrt(np.mean(np.square(fd_errs)))), 4) if fd_errs else None,
        "pos_3d_rmse_m": round(float(np.sqrt(np.mean(np.square(p_errs)))), 4) if p_errs else None,
    }


def run_hardened_pipeline(
    gt_df: pd.DataFrame,
    obs_list: List[DualNodeFrameObservation],
    bi_cfg: BistaticConfig,
    cfar_method: str = "os_cfar",
    cfar_pfa: float = 1e-6,
    tracker_cfg: Optional[HardenedTrackerConfig] = None,
    rcs_offset_db: float = 0.0,
    clutter_gain_db: float = 0.0,
    nf_offset_db: float = 0.0,
    drop_mono_frames: Tuple[int, int] = (-1, -1),
    drop_bi_frames: Tuple[int, int] = (-1, -1),
    random_det_drop_prob: float = 0.0,
    inject_out_of_order: bool = False,
    seed: int = 42,
) -> Dict[str, Any]:
    t0 = time.perf_counter()
    dsp = HardenedDualNodeDsp(
        bi_cfg,
        mono_cfar_cfg=HardenedCfarConfig(method=cfar_method, pfa=cfar_pfa, min_range_m=4.0, max_range_m=240.0),
        bi_cfar_cfg=HardenedCfarConfig(method=cfar_method, pfa=cfar_pfa, min_range_m=55.0, max_range_m=240.0),
    )
    tcfg = tracker_cfg or HardenedTrackerConfig()
    trk_seq = HardenedMultiSensorTracker(bi_cfg.tx_gnb.position, bi_cfg.mono_rx_gnb.position, bi_cfg.bistatic_rx_gnb.position, tcfg)
    trk_prim = HardenedMultiSensorTracker(bi_cfg.tx_gnb.position, bi_cfg.mono_rx_gnb.position, bi_cfg.bistatic_rx_gnb.position, tcfg)
    trk_back = HardenedMultiSensorTracker(bi_cfg.tx_gnb.position, bi_cfg.mono_rx_gnb.position, bi_cfg.bistatic_rx_gnb.position, tcfg)
    trk_ci = CovarianceIntersectionFusionRunner(bi_cfg.tx_gnb.position, bi_cfg.mono_rx_gnb.position, bi_cfg.bistatic_rx_gnb.position, tcfg)

    nc_m = NoiseAndClutterParams(tx_mode="boresight_beam", sic_attenuation_db=90.0, target_rcs_offset_db=rcs_offset_db, clutter_gain_db=clutter_gain_db, noise_figure_offset_db=nf_offset_db)
    nc_b = NoiseAndClutterParams(tx_mode="boresight_beam", sic_attenuation_db=0.0, target_rcs_offset_db=rcs_offset_db, clutter_gain_db=clutter_gain_db, noise_figure_offset_db=nf_offset_db)
    rng = np.random.default_rng(seed)

    mono_recs_f, bi_recs_f = {}, {}
    seq_by_f, prim_by_f, back_by_f, ci_by_f = {}, {}, {}, {}
    ci_traces_all: List[float] = []
    fusion_ms: List[float] = []

    frame_seq = list(obs_list)
    # Optional delayed / out-of-sequence frame test (swap a middle frame backward transiently)
    if inject_out_of_order and len(frame_seq) > 8:
        frame_seq = frame_seq[:7] + [frame_seq[6]] + frame_seq[7:]

    for step_k, dual in enumerate(frame_seq):
        fid, ts = dual.frame_id, dual.timestamp_s
        m_adets = [] if (drop_mono_frames[0] <= fid <= drop_mono_frames[1]) else dsp.process_monostatic(dual.monostatic_obs, nc_m)
        b_adets = [] if (drop_bi_frames[0] <= fid <= drop_bi_frames[1]) else dsp.process_bistatic(dual.bistatic_obs, nc_b)

        if random_det_drop_prob > 0.0:
            m_adets = [a for a in m_adets if rng.random() >= random_det_drop_prob]
            b_adets = [a for a in b_adets if rng.random() >= random_det_drop_prob]

        mono_recs_f[fid] = [a.record for a in m_adets]  # type: ignore[misc]
        bi_recs_f[fid] = [a.record for a in b_adets]    # type: ignore[misc]

        tf0 = time.perf_counter()
        s_snaps = trk_seq.step(fid, ts, m_adets, b_adets)
        p_snaps = trk_prim.step(fid, ts, m_adets, [])
        bk_snaps = trk_back.step(fid, ts, [], b_adets)
        ci_snaps, c_tr = trk_ci.step(fid, ts, m_adets, b_adets)
        fusion_ms.append((time.perf_counter() - tf0) * 1000.0)
        ci_traces_all.extend(c_tr)

        if fid not in seq_by_f:
            seq_by_f[fid] = s_snaps
            prim_by_f[fid] = p_snaps
            back_by_f[fid] = bk_snaps
            ci_by_f[fid] = ci_snaps

    md = compute_detection_metrics(mono_recs_f, gt_df, gate_radius_m=12.0)
    ml = compute_localization_metrics(md["matched_pairs"])
    bi_eval = _evaluate_bistatic_geometry_errors(bi_recs_f, gt_df, bi_cfg)

    p_seq = evaluate_stage_b_tracking_purity(seq_by_f, gt_df, gate_radius_m=12.0)
    p_prim = evaluate_stage_b_tracking_purity(prim_by_f, gt_df, gate_radius_m=12.0)
    p_back = evaluate_stage_b_tracking_purity(back_by_f, gt_df, gate_radius_m=14.0)
    p_ci = evaluate_stage_b_tracking_purity(ci_by_f, gt_df, gate_radius_m=12.0)

    # Sensor contributions & NEES calibration on sequential fused tracks
    contrib_counts: Dict[str, int] = {}
    nees_vals: List[float] = []
    for fid, snaps in seq_by_f.items():
        fdf = gt_df[gt_df["frame_id"] == fid]
        g_pts = fdf[["pos_x_m", "pos_y_m", "pos_z_m"]].to_numpy(dtype=np.float64)
        for s in snaps:
            contrib_counts[s.sensor_contribution] = contrib_counts.get(s.sensor_contribution, 0) + 1
            if len(g_pts) > 0:
                d2 = np.min(np.sum((g_pts - np.array([s.est_x_m, s.est_y_m, s.est_z_m])) ** 2, axis=1))
                nees_vals.append(float(d2 / max(s.pos_std_m ** 2, 0.25)))

    return {
        "mono_detection": {k: v for k, v in md.items() if k != "matched_pairs"},
        "mono_localization": ml,
        "bi_evaluation": bi_eval,
        "primary_only_tracking": p_prim,
        "backup_only_tracking": p_back,
        "fused_seq_tracking": p_seq,
        "fused_ci_tracking": p_ci,
        "sensor_contributions": contrib_counts,
        "mean_pos_nees": round(float(np.mean(nees_vals)), 3) if nees_vals else None,
        "mean_ci_cov_trace": round(float(np.mean(ci_traces_all)), 3) if ci_traces_all else None,
        "mean_fusion_ms_per_frame": round(float(np.mean(fusion_ms)), 3),
        "total_cpu_dsp_s": round(time.perf_counter() - t0, 3),
        "seq_tracks_by_f": seq_by_f,
        "ci_tracks_by_f": ci_by_f,
    }


def _run_comm_eval_for_scenario(
    scn: MultiTargetScenarioSpec,
    tracks_by_f: Dict[int, List[FusedTrackSnapshot]],
) -> Dict[str, Any]:
    comm_cfg = load_config()
    t_spec = TrajectorySpec(
        scenario_id=scn.scenario_id, trajectory_id=scn.trajectory_id, split=scn.split,
        start_pos=scn.targets[0].start_pos,
        segments=[WaypointSegment(s.target_pos, s.duration_s, mode=s.mode, label=s.label) for s in scn.targets[0].segments],
    )
    comm_sim = DynamicChannelSimulator(comm_cfg, batch_size=48)
    comm_df, comm_arr, _ = comm_sim.simulate_trajectory(t_spec, dt_s=0.25, cache_dir=None)
    beam_snrs = comm_arr["beam_snrs_db"]
    gnb_ids = [g.gnb_id for g in comm_cfg.gnbs]

    deg_c, prep, deg_meta = load_saved_predictor("degradation")
    out_c, _, _ = load_saved_predictor("outage")
    lq_c, _, _ = load_saved_predictor("link_quality")
    los_c, _, _ = load_saved_predictor("los_to_nlos")
    snr_c, _, _ = load_saved_predictor("future_snr_db")

    bundle = build_causal_dataset(
        comm_df, history_steps=comm_cfg.ml.history_steps, horizon_steps=1,
        tx_pos=comm_cfg.primary_gnb.position, projection_horizon_steps=int(deg_meta.get("horizon_steps", 1)),
    )
    Xt, Xs = prep.transform_tabular(bundle.X_tabular), prep.transform_sequence(bundle.X_seq)
    _, dp, _ = predict_with_candidate(deg_c, bundle.X_tabular, Xt, Xs)
    _, op, _ = predict_with_candidate(out_c, bundle.X_tabular, Xt, Xs)
    lp, _, _ = predict_with_candidate(lq_c, bundle.X_tabular, Xt, Xs)
    _, losp, _ = predict_with_candidate(los_c, bundle.X_tabular, Xt, Xs)
    sp, _, _ = predict_with_candidate(snr_c, bundle.X_tabular, Xt, Xs)
    ml_by_sid = {
        int(m["sample_id"]): {
            "deg_prob": float(dp[i]), "out_prob": float(op[i]),
            "lq_pred": float(lp[i]), "los_loss_prob": float(losp[i]), "pred_snr_db": float(sp[i]),
        }
        for i, m in bundle.meta_df.iterrows()
    }
    adv_gen = HardenedBlockageAdvisoryGenerator(comm_cfg.gnbs[0].position, comm_cfg.gnbs[1].position)
    return evaluate_three_comm_policies(comm_df, beam_snrs, gnb_ids, ml_by_sid, tracks_by_f, comm_cfg, adv_gen, dt_s=0.25)


def run_all_phase8_3_1() -> Dict[str, Any]:
    t_all = time.perf_counter()
    bi_cfg = load_bistatic_config(max_depth=2, include_static_clutter=True)
    mono_cfg = load_sensing_config(include_static_clutter=True)
    sim = DualNodeIsacSimulator(bi_cfg)
    gt_mgr = GroundTruthManager(clearance_m=bi_cfg.min_clearance_m)
    scns = build_phase8_3_1_scenarios()

    out_dir = PROJECT_ROOT / "simulation" / "outputs" / "phase8_3_1"
    out_dir.mkdir(parents=True, exist_ok=True)

    # Stage E step 1: Single scene-load Sionna simulation caching
    cached = _simulate_cached_observations(scns, sim, bi_cfg, gt_mgr, cache_path=out_dir / "cached_sionna_obs.pkl")

    # 2. Baseline vs Hardened Default (4/5 M/N, OS-CFAR pfa=1e-6)
    baseline_res = {}
    hardened_res = {}
    for tid in scns:
        gt_df, obs_list = cached[tid]
        if tid in ("p8_3_demo1_obstructed_drone", "p8_3_demo2_two_node_crossing", "p8_3_demo3_blockage_advisory"):
            baseline_res[tid] = _run_legacy_baseline(gt_df, obs_list, bi_cfg, mono_cfg)
        hardened_res[tid] = run_hardened_pipeline(gt_df, obs_list, bi_cfg)

    # 3. Stage B CFAR (OS vs CA) & M/N (3/4, 4/5, 5/7) Ablation on Demo 1 & Demo 2
    mn_ablation = []
    for cfar_m, cfar_p in (("os_cfar", 1e-6), ("ca_cfar", 1e-6), ("os_cfar", 1e-5)):
        for m_val, n_val in ((3, 4), (4, 5), (5, 7)):
            if cfar_m != "os_cfar" and (m_val, n_val) != (4, 5):
                continue
            if cfar_p == 1e-5 and (m_val, n_val) != (4, 5):
                continue
            tcfg = HardenedTrackerConfig(confirm_m=m_val, confirm_n=n_val)
            for tid in ("p8_3_demo1_obstructed_drone", "p8_3_demo2_two_node_crossing"):
                gt_df, obs_list = cached[tid]
                r = run_hardened_pipeline(gt_df, obs_list, bi_cfg, cfar_method=cfar_m, cfar_pfa=cfar_p, tracker_cfg=tcfg)
                ft = r["fused_seq_tracking"]
                mn_ablation.append({
                    "scenario": tid, "cfar": f"{cfar_m}@{cfar_p:.0e}", "mn_policy": f"{m_val}/{n_val}",
                    "mono_fp_per_fr": r["mono_detection"]["false_alarms_per_frame"],
                    "mono_pd": r["mono_detection"]["pd_overall"],
                    "unique_confirmed": ft["unique_confirmed_tracks_count"],
                    "false_confirmed_tracks": ft["false_confirmed_tracks_count"],
                    "fp_track_frames": ft["fp_tracks"],
                    "mean_false_dur": ft["mean_false_track_duration_frames"],
                    "mota": ft["mota"], "motp_m": ft["motp_m"], "idf1": ft["idf1"],
                    "id_switches": ft["id_switches"], "continuity": ft["track_continuity"],
                    "pos_rmse_m": ft["tracked_pos_3d_rmse_m"], "vel_rmse_mps": ft["tracked_vel_3d_rmse_mps"],
                })

    # 4. Stage E Stress Tests on Demo 2 (Two-Node Crossing) & Demo 1
    stress_configs = [
        ("nominal", {}),
        ("low_rcs_-6dB", {"rcs_offset_db": -6.0}),
        ("high_rcs_+6dB", {"rcs_offset_db": 6.0}),
        ("high_clutter_+12dB", {"clutter_gain_db": 12.0}),
        ("noise_stress_+6dB", {"nf_offset_db": 6.0}),
        ("noise_stress_+10dB", {"nf_offset_db": 10.0}),
        ("primary_sensor_loss_f7_10", {"drop_mono_frames": (7, 10)}),
        ("backup_sensor_loss_f12_15", {"drop_bi_frames": (12, 15)}),
        ("missing_dets_20pct", {"random_det_drop_prob": 0.20}),
        ("out_of_order_frame", {"inject_out_of_order": True}),
    ]
    stress_rows = []
    gt2, obs2 = cached["p8_3_demo2_two_node_crossing"]
    for s_name, kw in stress_configs:
        r = run_hardened_pipeline(gt2, obs2, bi_cfg, **kw)
        ft = r["fused_seq_tracking"]
        stress_rows.append({
            "stress_condition": s_name,
            "mono_pd": r["mono_detection"]["pd_overall"],
            "bi_pd": r["bi_evaluation"]["detection"]["pd_overall"],
            "false_confirmed_tracks": ft["false_confirmed_tracks_count"],
            "mota": ft["mota"], "idf1": ft["idf1"], "id_switches": ft["id_switches"],
            "continuity": ft["track_continuity"], "pos_rmse_m": ft["tracked_pos_3d_rmse_m"],
            "vel_rmse_mps": ft["tracked_vel_3d_rmse_mps"],
        })

    # 5. Stage D Three Communication Policies on Demo 3 AND Backup-Viable Scenario
    comm_demo3 = _run_comm_eval_for_scenario(scns["p8_3_demo3_blockage_advisory"], hardened_res["p8_3_demo3_blockage_advisory"]["seq_tracks_by_f"])
    comm_bk_viable = _run_comm_eval_for_scenario(scns["p8_3_1_heldout_backup_viable_blockage"], hardened_res["p8_3_1_heldout_backup_viable_blockage"]["seq_tracks_by_f"])

    # Save CSV summaries
    pd.DataFrame(mn_ablation).to_csv(out_dir / "stage_b_cfar_mn_ablation.csv", index=False)
    pd.DataFrame(stress_rows).to_csv(out_dir / "stage_e_stress_benchmarks.csv", index=False)

    # Comparison figure: Before vs After Ghost Suppression + Stress Resilience + 3 Comm Policies
    fig, axes = plt.subplots(1, 3, figsize=(15, 4.6))
    demos = ["p8_3_demo1_obstructed_drone", "p8_3_demo2_two_node_crossing", "p8_3_demo3_blockage_advisory"]
    lbls = ["Demo 1", "Demo 2", "Demo 3"]
    base_fc = [baseline_res[d]["fused_tracking"]["false_confirmed_tracks_count"] for d in demos]
    hard_fc = [hardened_res[d]["fused_seq_tracking"]["false_confirmed_tracks_count"] for d in demos]
    x = np.arange(3)
    axes[0].bar(x - 0.18, base_fc, 0.35, label="Phase 8.3 Baseline", color="#ef4444")
    axes[0].bar(x + 0.18, hard_fc, 0.35, label="Phase 8.3.1 Hardened (4/5)", color="#10b981")
    axes[0].set_xticks(x); axes[0].set_xticklabels(lbls)
    axes[0].set_ylabel("Unique False Confirmed Tracks")
    axes[0].set_title("Ghost Track Suppression (Before vs. After)")
    axes[0].legend(fontsize=8); axes[0].grid(True, axis="y", alpha=0.25)

    base_mota = [baseline_res[d]["fused_tracking"]["mota"] for d in demos]
    hard_mota = [hardened_res[d]["fused_seq_tracking"]["mota"] for d in demos]
    axes[1].bar(x - 0.18, base_mota, 0.35, label="Phase 8.3 MOTA", color="#f59e0b")
    axes[1].bar(x + 0.18, hard_mota, 0.35, label="Phase 8.3.1 MOTA", color="#2563eb")
    axes[1].axhline(0, color="k", lw=0.8)
    axes[1].set_xticks(x); axes[1].set_xticklabels(lbls)
    axes[1].set_ylabel("MOTA")
    axes[1].set_title("Tracking MOTA Improvement")
    axes[1].legend(fontsize=8); axes[1].grid(True, axis="y", alpha=0.25)

    p_names = ["Comm-Only", "Adv-No-HO", "Gated-Sensing"]
    p_keys = ["comm_only_predictive", "sensing_advisory_no_handover", "confidence_gated_sensing_predictive"]
    axes[2].bar(np.arange(3) - 0.18, [comm_demo3[k]["mean_snr_db"] for k in p_keys], 0.35, label="Demo 3 (No Backup LoS)", color="#64748b")
    axes[2].bar(np.arange(3) + 0.18, [comm_bk_viable[k]["mean_snr_db"] for k in p_keys], 0.35, label="Held-Out (Backup Viable)", color="#7c3aed")
    axes[2].set_xticks(np.arange(3)); axes[2].set_xticklabels(p_names)
    axes[2].set_ylabel("Mean SNR (dB)")
    axes[2].set_title("Three-State Advisory Comm Benchmark")
    axes[2].legend(fontsize=8); axes[2].grid(True, axis="y", alpha=0.25)

    fig_path = out_dir / "phase8_3_1_comparison.png"
    fig.tight_layout(); fig.savefig(fig_path, dpi=180); plt.close(fig)

    # Strip non-serializable snapshots before JSON export
    def _clean(d: Dict[str, Any]) -> Dict[str, Any]:
        return {k: v for k, v in d.items() if k not in ("tracks_by_f", "seq_tracks_by_f", "ci_tracks_by_f")}

    report = {
        "phase": "8.3.1",
        "scene_loads_count": sim.scene_loads_count,
        "total_runtime_s": round(time.perf_counter() - t_all, 2),
        "cpu_rss_mb": query_cpu_memory_mb(),
        "gpu_memory_mb": query_gpu_memory_mb(),
        "baseline_reproduced": {k: _clean(v) for k, v in baseline_res.items()},
        "hardened_results": {k: _clean(v) for k, v in hardened_res.items()},
        "stage_b_cfar_mn_ablation": mn_ablation,
        "stage_d_comm_policies": {
            "p8_3_demo3_blockage_advisory": {k: {kk: vv for kk, vv in v.items() if kk != "advisories"} for k, v in comm_demo3.items()},
            "p8_3_1_heldout_backup_viable_blockage": {k: {kk: vv for kk, vv in v.items() if kk != "advisories"} for k, v in comm_bk_viable.items()},
        },
        "stage_e_stress_demo2": stress_rows,
        "figure_path": str(fig_path),
    }
    with (out_dir / "phase8_3_1_validation_report.json").open("w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    logger.info("Phase 8.3.1 suite finished in %.2fs -> %s", report["total_runtime_s"], out_dir)
    return report


if __name__ == "__main__":
    run_all_phase8_3_1()
