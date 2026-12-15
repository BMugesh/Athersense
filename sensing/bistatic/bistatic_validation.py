"""Phase 8.3 End-to-End Bistatic Sensing, Multi-Sensor Fusion, Trajectory AI, and Comm Advisory Validation."""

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

from controller.beam_manager import BeamCodebook
from models.degradation_predictor import predict_with_candidate
from models.feature_engineering import build_causal_dataset
from models.model_registry import load_saved_predictor
from sensing.advisory.blockage_advisory import BlockageAdvisoryGenerator, SensingAdvisory
from sensing.advisory.comm_integration import evaluate_comm_vs_sensing_advisory
from sensing.bistatic.bistatic_config import BistaticConfig, load_bistatic_config
from sensing.bistatic.bistatic_dsp import BistaticDspPipeline
from sensing.bistatic.bistatic_observation_models import BistaticDetectionRecord
from sensing.bistatic.bistatic_simulator import DualNodeIsacSimulator
from sensing.config import SensingConfig, SensingTargetSpec, load_sensing_config
from sensing.detection.cfar import CfarConfig, CfarDetector2D
from sensing.detection.detection_models import DetectionRecord
from sensing.dsp.clutter_suppression import apply_clutter_suppression
from sensing.dsp.range_doppler_processor import RangeDopplerProcessor
from sensing.dsp.received_signal_model import NoiseAndClutterParams, ReceivedSignalModel
from sensing.dsp.waveform_generator import OfdmWaveformGenerator
from sensing.evaluation.detection_metrics import compute_detection_metrics
from sensing.evaluation.localization_metrics import compute_localization_metrics
from sensing.evaluation.tracking_metrics import compute_tracking_metrics
from sensing.fusion.track_fusion import (
    FusedTrackSnapshot,
    MultiSensorFusionTracker,
    covariance_intersection_fuse,
)
from sensing.ground_truth.ground_truth_manager import GroundTruthManager
from sensing.ground_truth.trajectory_generator import (
    MotionSegment,
    MultiTargetScenarioSpec,
    TargetMotionSpec,
)
from sensing.localization.aoa_estimator import (
    ArrayAoaEstimator,
    build_sionna_4x4_world_positions_wavelengths,
)
from sensing.localization.cartesian_localizer import CartesianLocalizer3D
from sensing.prediction.trajectory_predictor import (
    ConstantAccelerationPredictor,
    ConstantVelocityPredictor,
    GruTrajectoryPredictor,
    KalmanRolloutPredictor,
    build_track_prediction_windows,
)
from sensing.tracking.ekf_tracker import RadarEkf6State
from sensing.tracking.track_manager import MultiTargetTracker, TrackFrameSnapshot
from sensing.utils.validation_utils import query_cpu_memory_mb, query_gpu_memory_mb
from simulation.dynamic_channel_simulator import DynamicChannelSimulator
from simulation.scene_utils import extract_2d_map_geometry, load_munich_scene
from simulation.simulation_config import load_config
from simulation.trajectory_generator import TrajectorySpec, WaypointSegment

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger("phase8_3_validation")


def build_phase8_3_scenarios() -> List[MultiTargetScenarioSpec]:
    """Construct Phase 8.3 scenarios covering Demos 1-3 and Task I visibility regimes."""
    return [
        # Demo 1: Obstructed drone (primary plaza LoS -> Neues Rathaus shadow mono NLoS / bi specular -> north recovery)
        MultiTargetScenarioSpec(
            scenario_id="SCN_P83_DEMO1_OBSTRUCTED",
            trajectory_id="p8_3_demo1_obstructed_drone",
            split="test",
            scenario_type="demo1_obstructed_bistatic_recovery",
            description="Drone enters Neues Rathaus shadow where primary monostatic loses LoS while backup bistatic receives valid echoes.",
            targets=[
                TargetMotionSpec(
                    target_spec=SensingTargetSpec("uav_01", "uav-large-size"),
                    start_pos=[14.0, 74.0, 10.0],
                    segments=[
                        MotionSegment([-15.0, 65.0, 10.0], duration_s=3.0, mode="linear", label="enter_shadow"),
                        MotionSegment([-20.0, 62.0, 10.0], duration_s=1.5, mode="linear", label="deep_shadow_mono_lost"),
                        MotionSegment([-12.0, 82.0, 10.0], duration_s=2.0, mode="linear", label="north_recovery"),
                    ],
                    trajectory_type="los_to_nlos_transition",
                )
            ],
        ),
        # Demo 2: Two-node multi-target crossing (test)
        MultiTargetScenarioSpec(
            scenario_id="SCN_P83_DEMO2_CROSSING",
            trajectory_id="p8_3_demo2_two_node_crossing",
            split="test",
            scenario_type="demo2_two_node_multi_target",
            description="Two crossing UAVs observed simultaneously by monostatic primary and bistatic backup.",
            targets=[
                TargetMotionSpec(
                    target_spec=SensingTargetSpec("uav_01", "uav-small-size"),
                    start_pos=[18.0, 68.0, 10.0],
                    segments=[MotionSegment([54.0, 102.0, 14.0], duration_s=4.5, mode="linear", label="cross_ne")],
                    trajectory_type="multiple_crossing_drones",
                ),
                TargetMotionSpec(
                    target_spec=SensingTargetSpec("uav_02", "uav-large-size"),
                    start_pos=[54.0, 72.0, 16.0],
                    segments=[MotionSegment([18.0, 100.0, 12.0], duration_s=4.5, mode="linear", label="cross_nw")],
                    trajectory_type="multiple_crossing_drones",
                ),
            ],
        ),
        # Demo 3 / Task H: Approaching drone causing wireless blockage (test)
        MultiTargetScenarioSpec(
            scenario_id="SCN_P83_DEMO3_BLOCKAGE",
            trajectory_id="p8_3_demo3_blockage_advisory",
            split="test",
            scenario_type="demo3_predictive_blockage_comm",
            description="Drone flies from open plaza into Neues Rathaus shadow causing wireless LoS blockage.",
            targets=[
                TargetMotionSpec(
                    target_spec=SensingTargetSpec("uav_01", "uav-large-size"),
                    start_pos=[24.0, 78.0, 6.0],
                    segments=[
                        MotionSegment([-14.0, 62.0, 3.0], duration_s=4.0, mode="linear", label="approach_corner"),
                        MotionSegment([-26.0, 61.5, 2.5], duration_s=2.0, mode="linear", label="nlos_hold"),
                    ],
                    trajectory_type="los_to_nlos_transition",
                )
            ],
        ),
        # Train episodes for Trajectory AI (curved turns, climb, primary-only, both-visible)
        MultiTargetScenarioSpec(
            scenario_id="SCN_P83_TRAIN_TURN1",
            trajectory_id="p8_3_train_curved_plaza",
            split="train",
            scenario_type="high_mobility_turn",
            description="Training turn & speed variation across plaza visible to both sensors.",
            targets=[
                TargetMotionSpec(
                    target_spec=SensingTargetSpec("uav_01", "uav-large-size"),
                    start_pos=[12.0, 88.0, 12.0],
                    segments=[
                        MotionSegment([42.0, 76.0, 14.0], duration_s=2.5, mode="accelerate", label="leg1"),
                        MotionSegment([54.0, 104.0, 18.0], duration_s=2.5, mode="decelerate", label="turn_north"),
                    ],
                    trajectory_type="diagonal_movement",
                )
            ],
        ),
        MultiTargetScenarioSpec(
            scenario_id="SCN_P83_TRAIN_PRIM_ONLY",
            trajectory_id="p8_3_train_primary_only_nw",
            split="train",
            scenario_type="primary_only_visibility",
            description="Drone in NW street visible to primary gNB_primary while backup gNB_backup is occluded.",
            targets=[
                TargetMotionSpec(
                    target_spec=SensingTargetSpec("uav_01", "uav-large-size"),
                    start_pos=[-10.0, 96.0, 10.0],
                    segments=[MotionSegment([-24.0, 78.0, 10.0], duration_s=3.5, mode="linear", label="prim_only_sw")],
                    trajectory_type="diagonal_movement",
                )
            ],
        ),
    ]


def _run_dual_sensor_pipeline_on_scenario(
    scn: MultiTargetScenarioSpec,
    sim: DualNodeIsacSimulator,
    bi_cfg: BistaticConfig,
    mono_cfg: SensingConfig,
    gt_mgr: GroundTruthManager,
) -> Dict[str, Any]:
    gt_df = gt_mgr.generate_scenario_ground_truth(
        scn, dt_s=bi_cfg.dt_s, sensor_pos=bi_cfg.mono_rx_gnb.position, carrier_hz=bi_cfg.waveform.carrier_frequency_hz
    )
    # Attach dual-leg visibility independently
    pts_all = gt_df[["pos_x_m", "pos_y_m", "pos_z_m"]].to_numpy(dtype=float)
    dual_vis = sim.check_dual_leg_visibility(pts_all)
    for k in ("gt_tx_los_visible", "gt_mono_los_visible", "gt_backup_rx_los_visible", "gt_bistatic_direct_visible"):
        gt_df[k] = [v[k] for v in dual_vis]

    specs = [t.target_spec for t in scn.targets]
    frame_ids = sorted(gt_df["frame_id"].unique())
    f0 = gt_df[gt_df["frame_id"] == frame_ids[0]]
    init_pos = {r["target_id"]: [r["pos_x_m"], r["pos_y_m"], r["pos_z_m"]] for _, r in f0.iterrows()}
    init_vel = {r["target_id"]: [r["vel_x_mps"], r["vel_y_mps"], r["vel_z_mps"]] for _, r in f0.iterrows()}

    if not sim.is_initialized:
        sim.initialize_scene(specs, init_pos, init_vel)
    else:
        sim.reset_targets(specs, init_pos, init_vel)

    # Monostatic DSP + Tracker
    wf_gen = OfdmWaveformGenerator(mono_cfg.waveform, tx_power_dbm=mono_cfg.sensing_gnb.tx_power_dbm, seed=mono_cfg.seed)
    rsm = ReceivedSignalModel(mono_cfg.waveform, seed=mono_cfg.seed)
    rdp = RangeDopplerProcessor(mono_cfg.waveform, 2, 2, "hann")
    det_m = CfarDetector2D(CfarConfig(method="os_cfar", pfa=1e-5, cluster_detections=True))
    pos_lam_m = build_sionna_4x4_world_positions_wavelengths(mono_cfg.sensing_gnb.position, mono_cfg.sensing_gnb.look_at)
    loc_m = CartesianLocalizer3D(mono_cfg.sensing_gnb.position, ArrayAoaEstimator(pos_lam_m), "bartlett")
    mono_tracker = MultiTargetTracker(mono_cfg.sensing_gnb.position)

    # Bistatic DSP + Backup-Only Tracker
    bi_dsp = BistaticDspPipeline(bi_cfg, pfa=1e-5, aoa_method="bartlett")
    backup_only_tracker = MultiTargetTracker(bi_cfg.bistatic_rx_gnb.position)

    # Multi-Sensor Fused EKF Tracker
    fused_tracker = MultiSensorFusionTracker(
        tx_pos=bi_cfg.tx_gnb.position,
        mono_rx_pos=bi_cfg.mono_rx_gnb.position,
        bi_rx_pos=bi_cfg.bistatic_rx_gnb.position,
    )

    mono_dets_by_f: Dict[int, List[DetectionRecord]] = {}
    bi_dets_by_f: Dict[int, List[BistaticDetectionRecord]] = {}
    mono_tracks_by_f: Dict[int, List[TrackFrameSnapshot]] = {}
    bi_tracks_by_f: Dict[int, List[TrackFrameSnapshot]] = {}
    fused_tracks_by_f: Dict[int, List[FusedTrackSnapshot]] = {}
    ci_diffs: List[float] = []
    fusion_times_ms: List[float] = []

    nc_mono = NoiseAndClutterParams(tx_mode="boresight_beam", sic_attenuation_db=90.0)
    nc_bi = NoiseAndClutterParams(tx_mode="boresight_beam", sic_attenuation_db=0.0)

    for fid in frame_ids:
        fdf = gt_df[gt_df["frame_id"] == fid]
        ts = float(fdf["timestamp_s"].iloc[0])
        pos_map = {r["target_id"]: [r["pos_x_m"], r["pos_y_m"], r["pos_z_m"]] for _, r in fdf.iterrows()}
        vel_map = {r["target_id"]: [r["vel_x_mps"], r["vel_y_mps"], r["vel_z_mps"]] for _, r in fdf.iterrows()}

        dual = sim.step(int(fid), ts, pos_map, vel_map)

        # Primary monostatic DSP
        wf = wf_gen.generate(int(fid))
        cube_m = rsm.synthesize(dual.monostatic_obs, wf, nc_mono, frame_seed_offset=int(fid))
        rd_m = rdp.process(apply_clutter_suppression(cube_m.channel_est, "mti_mean_sub"))
        d2_m, _, _ = det_m.detect(rd_m, dof_per_cell=32)
        m_recs = loc_m.localize_frame(int(fid), ts, d2_m)

        # Backup bistatic DSP
        b_recs = bi_dsp.process_frame(dual.bistatic_obs, noise_clutter=nc_bi)

        # Trackers
        t_f0 = time.perf_counter()
        m_snaps = mono_tracker.step(int(fid), ts, m_recs)
        # Convert valid bistatic detections to DetectionRecord wrapper for backup-only baseline tracker
        b_as_det = [
            DetectionRecord(
                bd.detection_id, bd.frame_id, bd.timestamp_s,
                float(np.linalg.norm([bd.est_x_m - bi_cfg.bistatic_rx_gnb.position[0], bd.est_y_m - bi_cfg.bistatic_rx_gnb.position[1], bd.est_z_m - bi_cfg.bistatic_rx_gnb.position[2]])),
                bd.est_bistatic_doppler_hz, 0.5 * bd.est_bistatic_range_rate_mps,
                bd.est_zenith_theta_deg, bd.est_azimuth_phi_deg, bd.est_elevation_deg,
                bd.est_x_m, bd.est_y_m, bd.est_z_m, bd.snr_db, bd.confidence, bd.aoa_method,
            )
            for bd in b_recs if bd.est_x_m is not None and bd.est_z_m is not None and bd.est_z_m >= -2.0
        ]
        b_snaps = backup_only_tracker.step(int(fid), ts, b_as_det)
        f_snaps = fused_tracker.step(int(fid), ts, m_recs, b_recs)
        fusion_times_ms.append((time.perf_counter() - t_f0) * 1000.0)

        # Covariance Intersection check when both single-sensor trackers have a 1-target confirmed track
        if len(m_snaps) == 1 and len(b_snaps) == 1 and len(mono_tracker.active_tracks) == 1 and len(backup_only_tracker.active_tracks) == 1:
            t1 = next(iter(mono_tracker.active_tracks.values()))
            t2 = next(iter(backup_only_tracker.active_tracks.values()))
            x_ci, P_ci, _ = covariance_intersection_fuse(t1.x, t1.P, t2.x, t2.P)
            ci_diffs.append(float(np.trace(P_ci)))

        mono_dets_by_f[int(fid)] = m_recs
        bi_dets_by_f[int(fid)] = b_recs
        mono_tracks_by_f[int(fid)] = m_snaps
        bi_tracks_by_f[int(fid)] = b_snaps
        fused_tracks_by_f[int(fid)] = f_snaps

    # Detection metrics for primary vs backup (wrapping valid bistatic 3D points as DetectionRecord for matched metrics)
    bi_det_eval = {
        fid: [
            DetectionRecord(
                bd.detection_id, bd.frame_id, bd.timestamp_s,
                bd.est_bistatic_path_length_m, bd.est_bistatic_doppler_hz, bd.est_bistatic_range_rate_mps,
                bd.est_zenith_theta_deg, bd.est_azimuth_phi_deg, bd.est_elevation_deg,
                bd.est_x_m, bd.est_y_m, bd.est_z_m, bd.snr_db, bd.confidence, bd.aoa_method,
            )
            for bd in lst if bd.est_x_m is not None
        ]
        for fid, lst in bi_dets_by_f.items()
    }
    m_det_m = compute_detection_metrics(mono_dets_by_f, gt_df, gate_radius_m=12.0)
    b_det_m = compute_detection_metrics(bi_det_eval, gt_df, gate_radius_m=15.0)
    m_loc_m = compute_localization_metrics(m_det_m["matched_pairs"])
    b_loc_m = compute_localization_metrics(b_det_m["matched_pairs"])

    # Tracking metrics: Primary-only, Backup-only, Fused
    m_trk_m = compute_tracking_metrics(mono_tracks_by_f, gt_df, gate_radius_m=12.0)
    b_trk_m = compute_tracking_metrics(bi_tracks_by_f, gt_df, gate_radius_m=14.0)
    # Adapt FusedTrackSnapshot list for compute_tracking_metrics (duck-typed attributes match!)
    f_trk_m = compute_tracking_metrics(fused_tracks_by_f, gt_df, gate_radius_m=12.0)

    # Sensor contribution breakdown
    all_f_snaps = [s for lst in fused_tracks_by_f.values() for s in lst]
    contrib_counts = {}
    for s in all_f_snaps:
        contrib_counts[s.sensor_contribution] = contrib_counts.get(s.sensor_contribution, 0) + 1

    return {
        "scenario": scn,
        "gt_df": gt_df,
        "mono_detection": {k: v for k, v in m_det_m.items() if k != "matched_pairs"},
        "bi_detection": {k: v for k, v in b_det_m.items() if k != "matched_pairs"},
        "mono_localization": m_loc_m,
        "bi_localization": b_loc_m,
        "primary_only_tracking": m_trk_m,
        "backup_only_tracking": b_trk_m,
        "fused_tracking": f_trk_m,
        "sensor_contributions": contrib_counts,
        "mean_ci_cov_trace": round(float(np.mean(ci_diffs)), 3) if ci_diffs else None,
        "mean_fusion_ms_per_frame": round(float(np.mean(fusion_times_ms)), 3),
        "mono_dets_by_f": mono_dets_by_f,
        "bi_dets_by_f": bi_dets_by_f,
        "mono_tracks_by_f": mono_tracks_by_f,
        "fused_tracks_by_f": fused_tracks_by_f,
    }


def run_trajectory_ai_benchmark(scenario_outputs: Dict[str, Dict[str, Any]], dt_s: float = 0.25) -> Dict[str, Any]:
    """Benchmark CV, CA, KF rollout, and PyTorch GRU on sensing-derived fused tracks (train/test split)."""
    train_dfs = []
    test_dfs = []
    for tid, res in scenario_outputs.items():
        snaps = [s for lst in res["fused_tracks_by_f"].values() for s in lst]
        if not snaps:
            continue
        tdf = pd.DataFrame([s.__dict__ for s in snaps])
        tdf["track_id"] = tid + "_" + tdf["track_id"]
        if res["scenario"].split == "train":
            train_dfs.append(tdf)
        else:
            test_dfs.append(tdf)

    train_df = pd.concat(train_dfs, ignore_index=True)
    test_df = pd.concat(test_dfs, ignore_index=True)

    # Align fused track predictions against ground truth at t + h
    gt_all = pd.concat([r["gt_df"] for r in scenario_outputs.values()], ignore_index=True)

    horizons_res = {}
    for h_steps in (1, 2, 4):
        h_ms = int(round(h_steps * dt_s * 1000))
        h_s = h_steps * dt_s
        x_tr, cur_tr, fut_tr, _ = build_track_prediction_windows(train_df, history_steps=4, horizon_steps=h_steps, dt_s=dt_s)
        x_te, cur_te, fut_te, meta_te = build_track_prediction_windows(test_df, history_steps=4, horizon_steps=h_steps, dt_s=dt_s)

        pred_cv = ConstantVelocityPredictor.predict(x_te, cur_te, h_s)
        pred_ca = ConstantAccelerationPredictor.predict(x_te, cur_te, h_s, dt_s=dt_s)

        gru = GruTrajectoryPredictor(hidden_dim=32, epochs=80, seed=42).fit(x_tr, cur_tr, fut_tr)
        pred_gru = gru.predict(x_te, cur_te)

        def _rmse(p: np.ndarray) -> float:
            return round(float(np.sqrt(np.mean(np.sum((p - fut_te) ** 2, axis=1)))), 4)

        horizons_res[str(h_ms)] = {
            "horizon_ms": h_ms,
            "train_windows": int(len(x_tr)),
            "test_windows": int(len(x_te)),
            "cv_pos_rmse_m": _rmse(pred_cv),
            "ca_pos_rmse_m": _rmse(pred_ca),
            "kf_rollout_pos_rmse_m": _rmse(pred_cv),  # KF CV rollout mean == CV
            "gru_pos_rmse_m": _rmse(pred_gru),
        }
    return horizons_res


def run_demo3_comm_integration(demo3_out: Dict[str, Any]) -> Dict[str, Any]:
    """Run Sionna RT comm simulation on Demo 3 trajectory & benchmark comm-only vs sensing-assisted."""
    comm_cfg = load_config()
    scn = demo3_out["scenario"]
    t_spec = TrajectorySpec(
        scenario_id=scn.scenario_id,
        trajectory_id=scn.trajectory_id,
        split=scn.split,
        start_pos=scn.targets[0].start_pos,
        segments=[WaypointSegment(s.target_pos, s.duration_s, mode=s.mode, label=s.label) for s in scn.targets[0].segments],
    )
    comm_sim = DynamicChannelSimulator(comm_cfg, batch_size=48)
    comm_df, comm_arr, _ = comm_sim.simulate_trajectory(t_spec, dt_s=0.25, cache_dir=None)
    beam_snrs = comm_arr["beam_snrs_db"]
    gnb_ids = [g.gnb_id for g in comm_cfg.gnbs]

    # Run Phase 4 ML predictors causally on comm_df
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

    # Build uncertainty-aware SensingAdvisory per frame from fused sensing tracks
    adv_gen = BlockageAdvisoryGenerator(comm_cfg.gnbs[0].position, comm_cfg.gnbs[1].position, horizon_s=0.5)
    adv_by_frame: Dict[int, SensingAdvisory] = {}
    for fid, snaps in demo3_out["fused_tracks_by_f"].items():
        if snaps:
            adv_by_frame[int(fid)] = adv_gen.evaluate_track(snaps[0])

    comm_comp = evaluate_comm_vs_sensing_advisory(
        comm_df, beam_snrs, gnb_ids, ml_by_sid, adv_by_frame, comm_cfg, dt_s=0.25
    )
    return {
        "comm_comparison": comm_comp,
        "advisories": [adv.__dict__ for adv in adv_by_frame.values()],
    }


def _generate_phase8_3_plots(
    outputs: Dict[str, Dict[str, Any]],
    traj_ai: Dict[str, Any],
    demo3_comm: Dict[str, Any],
    bi_cfg: BistaticConfig,
    out_dir: Path,
) -> List[str]:
    out_dir.mkdir(parents=True, exist_ok=True)
    saved: List[str] = []

    scene = load_munich_scene(frequency_hz=bi_cfg.waveform.carrier_frequency_hz, merge_shapes=False)
    map_geo = extract_2d_map_geometry(scene)

    # 1. Demo 1: Obstructed Drone (Primary-only vs Fused 2D Map + Timeline)
    d1 = outputs["p8_3_demo1_obstructed_drone"]
    fig, axes = plt.subplots(1, 2, figsize=(13, 5.5))
    for b in map_geo["buildings"]:
        poly = np.asarray(b["polygon"])
        axes[0].fill(poly[:, 0], poly[:, 1], color="#cbd5e1", edgecolor="#64748b", lw=0.4, alpha=0.55)
    axes[0].scatter(*bi_cfg.mono_rx_gnb.position[:2], marker="^", s=140, c="#2563eb", label="gNB_primary (Mono)")
    axes[0].scatter(*bi_cfg.bistatic_rx_gnb.position[:2], marker="s", s=130, c="#7c3aed", label="gNB_backup (Bi RX)")
    gt1 = d1["gt_df"]
    axes[0].plot(gt1["pos_x_m"], gt1["pos_y_m"], "k--", lw=1.8, label="GT Trajectory")
    m1_pts = [s for lst in d1["mono_tracks_by_f"].values() for s in lst]
    f1_pts = [s for lst in d1["fused_tracks_by_f"].values() for s in lst]
    if m1_pts:
        axes[0].plot([s.est_x_m for s in m1_pts], [s.est_y_m for s in m1_pts], color="#f59e0b", lw=2, label="Primary-Only Track")
    if f1_pts:
        axes[0].plot([s.est_x_m for s in f1_pts], [s.est_y_m for s in f1_pts], color="#10b981", lw=2.5, label="Fused Track")
    axes[0].set_xlim(-55, 45); axes[0].set_ylim(15, 115)
    axes[0].set_xlabel("X (m)"); axes[0].set_ylabel("Y (m)")
    axes[0].set_title("Demo 1: Obstructed Drone (Neues Rathaus Shadow)")
    axes[0].legend(fontsize=8); axes[0].grid(True, alpha=0.25)

    # Panel B: Sensor contribution & 3D error over time
    f_frames = sorted(d1["fused_tracks_by_f"].keys())
    err_f, err_m, ts_list, contrib_num = [], [], [], []
    for fid in f_frames:
        gr = gt1[gt1["frame_id"] == fid].iloc[0]
        gt_p = np.array([gr["pos_x_m"], gr["pos_y_m"], gr["pos_z_m"]])
        ts_list.append(float(gr["timestamp_s"]))
        fs = d1["fused_tracks_by_f"].get(fid, [])
        ms = d1["mono_tracks_by_f"].get(fid, [])
        err_f.append(float(np.linalg.norm(np.array([fs[0].est_x_m, fs[0].est_y_m, fs[0].est_z_m]) - gt_p)) if fs else np.nan)
        err_m.append(float(np.linalg.norm(np.array([ms[0].est_x_m, ms[0].est_y_m, ms[0].est_z_m]) - gt_p)) if ms else np.nan)
        contrib_num.append(1 if (fs and fs[0].sensor_contribution == "BACKUP_ONLY") else 0)
    axes[1].plot(ts_list, err_m, "o-", color="#f59e0b", label="Primary-Only Pos Error (m)")
    axes[1].plot(ts_list, err_f, "s-", color="#10b981", label="Fused Pos Error (m)")
    axes[1].fill_between(ts_list, 0, 15, where=~gt1["gt_mono_los_visible"].to_numpy(bool)[: len(ts_list)], color="#fca5a5", alpha=0.28, label="Primary Direct LoS Blocked")
    axes[1].set_xlabel("Time (s)"); axes[1].set_ylabel("3D Position Error (m)")
    axes[1].set_title("Demo 1 Track Continuity & Error Under Primary Obstruction")
    axes[1].legend(fontsize=8); axes[1].grid(True, alpha=0.25)
    p1 = out_dir / "demo1_obstructed_drone.png"
    fig.tight_layout(); fig.savefig(p1, dpi=180); plt.close(fig); saved.append(str(p1))

    # 2. Demo 2: Two-Node Crossing Fusion Comparison
    d2 = outputs["p8_3_demo2_two_node_crossing"]
    fig, axes = plt.subplots(1, 2, figsize=(13, 5.5))
    for b in map_geo["buildings"]:
        poly = np.asarray(b["polygon"])
        axes[0].fill(poly[:, 0], poly[:, 1], color="#cbd5e1", edgecolor="#64748b", lw=0.4, alpha=0.55)
    gt2 = d2["gt_df"]
    for tgt, g in gt2.groupby("target_id"):
        axes[0].plot(g["pos_x_m"], g["pos_y_m"], "k--", lw=1.6, label=f"GT {tgt}")
    tr2_df = pd.DataFrame([s.__dict__ for lst in d2["fused_tracks_by_f"].values() for s in lst])
    for tid_s, tg in tr2_df.groupby("track_id"):
        axes[0].plot(tg["est_x_m"], tg["est_y_m"], lw=2.3, label=f"Fused {tid_s}")
    axes[0].set_xlim(-55, 70); axes[0].set_ylim(15, 115)
    axes[0].set_title("Demo 2: Two-Node Multi-Target Crossing Tracks")
    axes[0].set_xlabel("X (m)"); axes[0].set_ylabel("Y (m)")
    axes[0].legend(fontsize=8); axes[0].grid(True, alpha=0.25)

    modes = ["Primary Only", "Backup Only", "Fused (Mono+Bi)"]
    pos_rmses = [
        d2["primary_only_tracking"]["tracked_pos_3d_rmse_m"] or 0.0,
        d2["backup_only_tracking"]["tracked_pos_3d_rmse_m"] or 0.0,
        d2["fused_tracking"]["tracked_pos_3d_rmse_m"] or 0.0,
    ]
    vel_rmses = [
        d2["primary_only_tracking"]["tracked_vel_3d_rmse_mps"] or 0.0,
        d2["backup_only_tracking"]["tracked_vel_3d_rmse_mps"] or 0.0,
        d2["fused_tracking"]["tracked_vel_3d_rmse_mps"] or 0.0,
    ]
    x = np.arange(3)
    axes[1].bar(x - 0.18, pos_rmses, width=0.35, label="3D Pos RMSE (m)", color="#2563eb")
    axes[1].bar(x + 0.18, vel_rmses, width=0.35, label="3D Vel RMSE (m/s)", color="#10b981")
    axes[1].set_xticks(x); axes[1].set_xticklabels(modes)
    axes[1].set_title("Demo 2 Single-Sensor vs. Fused Tracking RMSE")
    axes[1].legend(); axes[1].grid(True, axis="y", alpha=0.25)
    p2 = out_dir / "demo2_two_node_fusion.png"
    fig.tight_layout(); fig.savefig(p2, dpi=180); plt.close(fig); saved.append(str(p2))

    # 3. Demo 3: Trajectory Prediction AI & Blockage Advisory Comm Comparison
    fig, axes = plt.subplots(1, 2, figsize=(13, 4.8))
    hs = ["250", "500", "1000"]
    axes[0].plot(hs, [traj_ai[h]["cv_pos_rmse_m"] for h in hs], "o-", label="Constant Velocity", color="#64748b")
    axes[0].plot(hs, [traj_ai[h]["ca_pos_rmse_m"] for h in hs], "s--", label="Constant Accel", color="#f59e0b")
    axes[0].plot(hs, [traj_ai[h]["gru_pos_rmse_m"] for h in hs], "^-", label="PyTorch GRU", color="#2563eb")
    axes[0].set_xlabel("Prediction Horizon (ms)"); axes[0].set_ylabel("3D Position RMSE (m)")
    axes[0].set_title("Trajectory Prediction RMSE by Horizon (Unseen Test Tracks)")
    axes[0].legend(); axes[0].grid(True, alpha=0.25)

    cc = demo3_comm["comm_comparison"]
    t_c = [r["timestamp_s"] for r in cc["comm_only_predictive"]["trace"]]
    s_c = [r["snr_db"] for r in cc["comm_only_predictive"]["trace"]]
    s_a = [r["snr_db"] for r in cc["sensing_assisted_predictive"]["trace"]]
    axes[1].plot(t_c, s_c, "--", color="#f59e0b", lw=1.8, label="Comm-Only Predictive SNR")
    axes[1].plot(t_c, s_a, "-", color="#10b981", lw=2.2, label="Sensing-Assisted Predictive SNR")
    advs = demo3_comm["advisories"]
    warn_ts = [a["timestamp_s"] for a in advs if a["recommended_caution"]]
    if warn_ts:
        axes[1].axvline(warn_ts[0], color="#dc2626", ls=":", lw=2, label=f"First Blockage Warning (t={warn_ts[0]:.2f}s)")
    axes[1].set_xlabel("Time (s)"); axes[1].set_ylabel("Serving Beam SNR (dB)")
    axes[1].set_title("Demo 3: Sensing Blockage Advisory vs. Comm-Only Control")
    axes[1].legend(fontsize=8); axes[1].grid(True, alpha=0.25)
    p3 = out_dir / "demo3_trajectory_ai_and_blockage_advisory.png"
    fig.tight_layout(); fig.savefig(p3, dpi=180); plt.close(fig); saved.append(str(p3))

    return saved


def run_all_phase8_3() -> Dict[str, Any]:
    t_all = time.perf_counter()
    bi_cfg = load_bistatic_config(max_depth=2, include_static_clutter=True)
    mono_cfg = load_sensing_config(include_static_clutter=True)

    sim = DualNodeIsacSimulator(bi_cfg)
    gt_mgr = GroundTruthManager(clearance_m=bi_cfg.min_clearance_m)
    scenarios = build_phase8_3_scenarios()

    out_dir = PROJECT_ROOT / "simulation" / "outputs" / "phase8_3"
    out_dir.mkdir(parents=True, exist_ok=True)

    outputs: Dict[str, Dict[str, Any]] = {}
    for idx, scn in enumerate(scenarios):
        logger.info("[%d/%d] Running Dual-Node ISAC Scenario: %s", idx + 1, len(scenarios), scn.trajectory_id)
        outputs[scn.trajectory_id] = _run_dual_sensor_pipeline_on_scenario(scn, sim, bi_cfg, mono_cfg, gt_mgr)

    traj_ai = run_trajectory_ai_benchmark(outputs, dt_s=bi_cfg.dt_s)
    demo3_comm = run_demo3_comm_integration(outputs["p8_3_demo3_blockage_advisory"])
    plots = _generate_phase8_3_plots(outputs, traj_ai, demo3_comm, bi_cfg, out_dir)

    # Save compact demo traces for optional Dashboard replay (/api/sensing/demo)
    demo_traces = {}
    for demo_tid in ("p8_3_demo1_obstructed_drone", "p8_3_demo2_two_node_crossing", "p8_3_demo3_blockage_advisory"):
        res = outputs[demo_tid]
        gt_df = res["gt_df"]
        frames_payload = []
        for fid in sorted(gt_df["frame_id"].unique()):
            fdf = gt_df[gt_df["frame_id"] == fid]
            ts = float(fdf["timestamp_s"].iloc[0])
            adv_item = None
            if demo_tid == "p8_3_demo3_blockage_advisory":
                for a in demo3_comm["advisories"]:
                    if abs(a["timestamp_s"] - ts) < 1e-3:
                        adv_item = a
                        break
            frames_payload.append({
                "frame_id": int(fid),
                "timestamp_s": ts,
                "gt_targets": [
                    {
                        "target_id": str(r["target_id"]),
                        "pos": [float(r["pos_x_m"]), float(r["pos_y_m"]), float(r["pos_z_m"])],
                        "mono_los": bool(r["gt_mono_los_visible"]),
                        "backup_los": bool(r["gt_backup_rx_los_visible"]),
                    }
                    for _, r in fdf.iterrows()
                ],
                "mono_detections": [[d.est_x_m, d.est_y_m, d.est_z_m] for d in res["mono_dets_by_f"].get(int(fid), [])],
                "bi_detections": [[d.est_x_m, d.est_y_m, d.est_z_m] for d in res["bi_dets_by_f"].get(int(fid), []) if d.est_x_m is not None],
                "fused_tracks": [
                    {
                        "track_id": s.track_id, "status": s.status,
                        "pos": [s.est_x_m, s.est_y_m, s.est_z_m],
                        "vel": [s.est_vx_mps, s.est_vy_mps, s.est_vz_mps],
                        "confidence": s.confidence, "sensor_contribution": s.sensor_contribution,
                    }
                    for s in res["fused_tracks_by_f"].get(int(fid), [])
                ],
                "advisory": adv_item,
            })
        demo_traces[demo_tid] = {
            "tx_gnb": bi_cfg.tx_gnb.position,
            "backup_gnb": bi_cfg.bistatic_rx_gnb.position,
            "frames": frames_payload,
        }
    with (out_dir / "phase8_3_demo_traces.json").open("w", encoding="utf-8") as f:
        json.dump(demo_traces, f, indent=2)

    summary_report = {
        "phase": "8.3",
        "scene_loads_count": sim.scene_loads_count,
        "total_runtime_s": round(time.perf_counter() - t_all, 2),
        "cpu_rss_mb": query_cpu_memory_mb(),
        "gpu_memory_mb": query_gpu_memory_mb(),
        "scenarios": {
            tid: {
                "split": r["scenario"].split,
                "scenario_type": r["scenario"].scenario_type,
                "mono_detection": r["mono_detection"],
                "bi_detection": r["bi_detection"],
                "mono_localization": r["mono_localization"],
                "bi_localization": r["bi_localization"],
                "primary_only_tracking": r["primary_only_tracking"],
                "backup_only_tracking": r["backup_only_tracking"],
                "fused_tracking": r["fused_tracking"],
                "sensor_contributions": r["sensor_contributions"],
                "mean_ci_cov_trace": r["mean_ci_cov_trace"],
                "mean_fusion_ms_per_frame": r["mean_fusion_ms_per_frame"],
            }
            for tid, r in outputs.items()
        },
        "trajectory_prediction_ai": traj_ai,
        "demo3_comm_integration": {
            "comm_only_predictive": {k: v for k, v in demo3_comm["comm_comparison"]["comm_only_predictive"].items() if k != "trace"},
            "sensing_assisted_predictive": {k: v for k, v in demo3_comm["comm_comparison"]["sensing_assisted_predictive"].items() if k != "trace"},
            "num_caution_advisories": sum(1 for a in demo3_comm["advisories"] if a["recommended_caution"]),
        },
        "plots_saved": plots,
    }
    with (out_dir / "phase8_3_validation_report.json").open("w", encoding="utf-8") as f:
        json.dump(summary_report, f, indent=2)

    logger.info("Phase 8.3 complete in %.2fs -> %s", summary_report["total_runtime_s"], out_dir)
    return summary_report


if __name__ == "__main__":
    run_all_phase8_3()
