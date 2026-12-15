"""Phase 8.3.1 automated tests: hardened CFAR, M/N ghost suppression, CI fusion & 3-state advisory."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from controller.predictive_controller import PredictiveController
from sensing.bistatic.bistatic_geometry import compute_bistatic_doppler, compute_bistatic_path_length_and_delay
from sensing.bistatic.bistatic_observation_models import BistaticDetectionRecord
from sensing.config import C_LIGHT, load_sensing_config
from sensing.detection.detection_models import DetectionRecord
from sensing.dsp.clutter_suppression import apply_clutter_suppression
from sensing.dsp.range_doppler_processor import RangeDopplerProcessor
from sensing.dsp.received_signal_model import NoiseAndClutterParams, ReceivedSignalModel
from sensing.dsp.waveform_generator import OfdmWaveformGenerator
from sensing.fusion.track_fusion import FusedTrackSnapshot
from sensing.observation_models import SensingFrameObservation, SensingPathRecord
from sensing.phase8_3_1.hardened_advisory import HardenedBlockageAdvisoryGenerator, step_controller_stage_d
from sensing.phase8_3_1.hardened_cfar import (
    AnnotatedDetection,
    HardenedCfarConfig,
    HardenedCfarDetector,
    compute_adaptive_meas_stds,
)
from sensing.phase8_3_1.hardened_tracker import (
    CovarianceIntersectionFusionRunner,
    HardenedMultiSensorTracker,
    HardenedTrackerConfig,
)
from simulation.simulation_config import load_config


TX_POS = np.array([8.5, 21.0, 27.0], dtype=np.float64)
MONO_RX = np.array([8.5, 21.0, 27.0], dtype=np.float64)
BI_RX = np.array([-45.0, 105.0, 28.0], dtype=np.float64)


class _StubVis:
    def __init__(self, prim_vis: bool, back_vis: bool) -> None:
        self.prim_vis = prim_vis
        self.back_vis = back_vis

    def check_visibility_batch(self, origin, pts: np.ndarray):
        is_prim = float(origin[0]) > 0.0
        v = self.prim_vis if is_prim else self.back_vis
        return [{"gt_los_visible": v} for _ in range(len(pts))]


def test_hardened_cfar_noise_suppression_and_adaptive_covariance() -> None:
    cfg = load_sensing_config()
    wf = OfdmWaveformGenerator(cfg.waveform, seed=42).generate(0)
    rsm = ReceivedSignalModel(cfg.waveform, seed=101)
    rdp = RangeDopplerProcessor(cfg.waveform, 2, 2, "hann")
    det = HardenedCfarDetector(HardenedCfarConfig(method="os_cfar", pfa=1e-6))

    # Pure calibrated thermal noise -> zero false alarms
    obs0 = SensingFrameObservation(
        0, 0.0, "gNB_primary", list(MONO_RX), 28e9, 16, 16, 0, [],
        np.zeros((16, 16, 0), np.complex64), np.zeros(0), np.zeros(0), np.zeros(0), np.zeros(0), 0, None, None,
    )
    cube0 = rsm.synthesize(obs0, wf, NoiseAndClutterParams(include_noise=True, include_static_clutter=False), frame_seed_offset=3)
    nvar = cube0.noise_power_per_re_w / cube0.tx_power_per_re_w
    rd0 = rdp.process(apply_clutter_suppression(cube0.channel_est, "mti_mean_sub"), noise_var_re_channel=nvar)
    c0, _, _ = det.detect(rd0, dof_per_cell=32)
    assert len(c0) == 0

    # Adaptive uncertainty strictly shrinks as SNR rises
    sr_low, sa_low, sv_low = compute_adaptive_meas_stds(snr_db=6.0, aoa_peak_ratio=1.8)
    sr_hi, sa_hi, sv_hi = compute_adaptive_meas_stds(snr_db=18.0, aoa_peak_ratio=4.5)
    assert sr_hi <= sr_low and sa_hi < sa_low and sv_hi <= sv_low


def _mk_annotated_mono(fid: int, ts: float, p: np.ndarray, v: np.ndarray, snr: float) -> AnnotatedDetection:
    rel = p - MONO_RX
    rng = max(float(np.linalg.norm(rel)), 1e-6)
    th = float(np.degrees(np.arccos(np.clip(rel[2] / rng, -1.0, 1.0))))
    ph = float(np.degrees(np.arctan2(rel[1], rel[0])))
    vr = float(np.dot(v, rel / rng))
    rec = DetectionRecord(
        f"m_{fid}", fid, ts, rng, -2.0 * vr * 28e9 / C_LIGHT, vr, th, ph, 90.0 - th,
        float(p[0]), float(p[1]), float(p[2]), snr, 0.9, "bartlett",
    )
    sr, sa, sv = compute_adaptive_meas_stds(snr, 3.5, is_bistatic=False)
    return AnnotatedDetection("gNB_primary", "monostatic", rec, sr, sa, sv, 3.5)


def _mk_annotated_bi(fid: int, ts: float, p: np.ndarray, v: np.ndarray, snr: float) -> AnnotatedDetection:
    l_bi, _ = compute_bistatic_path_length_and_delay(TX_POS, BI_RX, p)
    v_bi, fd_bi = compute_bistatic_doppler(TX_POS, BI_RX, p, v, 28e9)
    rel = p - BI_RX
    rng = max(float(np.linalg.norm(rel)), 1e-6)
    th = float(np.degrees(np.arccos(np.clip(rel[2] / rng, -1.0, 1.0))))
    ph = float(np.degrees(np.arctan2(rel[1], rel[0])))
    rec = BistaticDetectionRecord(
        f"b_{fid}", fid, ts, "gNB_backup", l_bi, fd_bi, v_bi, th, ph, 90.0 - th,
        float(p[0]), float(p[1]), float(p[2]), snr, 0.9, "bartlett",
    )
    sr, sa, sv = compute_adaptive_meas_stds(snr, 3.2, is_bistatic=True)
    return AnnotatedDetection("gNB_backup", "bistatic", rec, sr, sa, sv, 3.2)


def test_ghost_track_suppression_single_node_confirmation_and_coasting_limit() -> None:
    for (m, n) in ((3, 4), (4, 5), (5, 7)):
        trk = HardenedMultiSensorTracker(TX_POS, MONO_RX, BI_RX, HardenedTrackerConfig(confirm_m=m, confirm_n=n))
        dt = 0.25
        pub_ids = set()

        # Feed real single-node (BACKUP_ONLY!) UAV + underground ghosts + erratic jump clutter
        for f in range(12):
            ts = f * dt
            p_real = np.array([-10.0 + 2.0 * ts, 70.0 + 3.0 * ts, 12.0], dtype=np.float64)
            v_real = np.array([2.0, 3.0, 0.0], dtype=np.float64)

            # Underground persistent noise ghost at z=-15m (must NEVER confirm)
            m_ghost_ug = _mk_annotated_mono(f, ts, np.array([-30.0, 130.0, -15.0]), np.zeros(3), snr=7.0)
            # Weak sub-floor sporadic clutter
            m_ghost_wk = _mk_annotated_mono(f, ts, np.array([30.0, 50.0, 10.0]), np.zeros(3), snr=4.6)
            # Single-node legitimate backup-only drone
            b_real = _mk_annotated_bi(f, ts, p_real, v_real, snr=12.5)

            snaps = trk.step(f, ts, [m_ghost_ug, m_ghost_wk], [b_real])
            for s in snaps:
                pub_ids.add(s.track_id)
                assert s.status != "TENTATIVE"
                assert s.est_z_m > 0.0

        # Real backup-only drone confirms under all M/N policies with zero ghost IDs
        assert len(pub_ids) == 1

        # Coasting publication stops after publish_lost_max_frames (2 frames)
        lost_counts = 0
        for f in range(12, 18):
            snaps = trk.step(f, f * dt, [], [])
            if snaps:
                lost_counts += 1
        assert lost_counts <= 2


def test_out_of_order_frame_and_ci_track_fusion() -> None:
    ci_runner = CovarianceIntersectionFusionRunner(TX_POS, MONO_RX, BI_RX, HardenedTrackerConfig(confirm_m=3, confirm_n=4))
    dt = 0.25
    seen_cids = set()
    traces = []
    for f in range(8):
        ts = f * dt
        p = np.array([22.0 + 4.0 * ts, 74.0 + 2.0 * ts, 12.0])
        v = np.array([4.0, 2.0, 0.0])
        snaps, tr = ci_runner.step(f, ts, [_mk_annotated_mono(f, ts, p, v, 14.0)], [_mk_annotated_bi(f, ts, p, v, 13.0)])
        traces.extend(tr)
        for s in snaps:
            seen_cids.add(s.track_id)
    assert len(seen_cids) == 1
    assert len(traces) > 0 and all(t > 0.0 for t in traces)

    # Delayed out-of-sequence frame safely ignored without negative-dt crash
    delayed_snaps, _ = ci_runner.step(99, 0.5, [], [])
    assert delayed_snaps == []


def test_three_state_advisory_decouples_caution_from_handover() -> None:
    trk = FusedTrackSnapshot(
        10, 2.5, "HFUS_001", "CONFIRMED", 0.0, 66.0, 8.0, -5.0, -1.0, 0.0, 5.1, 3.0,
        1.2, 2.5, 0.90, "BOTH", 10, 10, 0,
    )
    # 1. Path clear -> NORMAL, handover False
    adv_norm = HardenedBlockageAdvisoryGenerator(TX_POS, BI_RX, visibility_checker=_StubVis(True, True)).evaluate(
        trk, primary_deg_forecast=0.1, serving_snr_db=22.0, backup_snr_db=14.0
    )
    assert adv_norm.advisory_state == "NORMAL"
    assert adv_norm.handover_recommended is False

    # 2. Primary blocked AND backup ALSO blocked -> CAUTION, NEVER handover!
    adv_caut_nobk = HardenedBlockageAdvisoryGenerator(TX_POS, BI_RX, visibility_checker=_StubVis(False, False)).evaluate(
        trk, primary_deg_forecast=0.8, serving_snr_db=12.0, backup_snr_db=2.0
    )
    assert adv_caut_nobk.advisory_state == "CAUTION"
    assert adv_caut_nobk.handover_recommended is False

    # 3. Primary blocked, backup clear, but during cooldown -> CAUTION, NEVER handover!
    adv_caut_cd = HardenedBlockageAdvisoryGenerator(TX_POS, BI_RX, visibility_checker=_StubVis(False, True)).evaluate(
        trk, primary_deg_forecast=0.8, serving_snr_db=11.0, backup_snr_db=18.0, cooldown_remaining_s=0.5
    )
    assert adv_caut_cd.advisory_state == "CAUTION"
    assert adv_caut_cd.handover_recommended is False

    # 4. Primary blocked, backup clear, high conf, zero cooldown, clear advantage -> CRITICAL, handover True
    adv_crit = HardenedBlockageAdvisoryGenerator(TX_POS, BI_RX, visibility_checker=_StubVis(False, True)).evaluate(
        trk, primary_deg_forecast=0.85, serving_snr_db=10.0, backup_snr_db=18.0, cooldown_remaining_s=0.0
    )
    assert adv_crit.advisory_state == "CRITICAL"
    assert adv_crit.handover_recommended is True
    assert adv_crit.estimated_time_to_blockage_s == 0.25

    # Controller wrapper: CAUTION & advisory_no_handover produce exact comm-only action
    cfg = load_config()
    beam_snrs = np.full((2, 16), 9.0)
    beam_snrs[1, :] = 15.0
    d_comm = step_controller_stage_d(
        PredictiveController(["gNB_primary", "gNB_backup"], cfg.controller),
        PredictiveController(["gNB_primary", "gNB_backup"], cfg.controller).link_manager.init_state(0, 0),
        10, 2.5, beam_snrs, None, 0.1, 0.05, 0.8, 0.1, None, None, None, "comm_only_predictive"
    )
    d_noho = step_controller_stage_d(
        PredictiveController(["gNB_primary", "gNB_backup"], cfg.controller),
        PredictiveController(["gNB_primary", "gNB_backup"], cfg.controller).link_manager.init_state(0, 0),
        10, 2.5, beam_snrs, None, 0.1, 0.05, 0.8, 0.1, None, None, adv_crit, "sensing_advisory_no_handover"
    )
    d_caut = step_controller_stage_d(
        PredictiveController(["gNB_primary", "gNB_backup"], cfg.controller),
        PredictiveController(["gNB_primary", "gNB_backup"], cfg.controller).link_manager.init_state(0, 0),
        10, 2.5, beam_snrs, None, 0.1, 0.05, 0.8, 0.1, None, None, adv_caut_nobk, "confidence_gated_sensing_predictive"
    )
    assert d_noho.action == d_comm.action
    assert d_caut.action == d_comm.action


def test_phase8_3_1_report_meets_hardening_targets() -> None:
    rep_path = Path("simulation/outputs/phase8_3_1/phase8_3_1_validation_report.json")
    assert rep_path.exists()
    rep = json.loads(rep_path.read_text(encoding="utf-8"))
    assert rep["phase"] == "8.3.1"
    assert rep["scene_loads_count"] == 1
    for demo in ("p8_3_demo1_obstructed_drone", "p8_3_demo2_two_node_crossing"):
        b_fc = rep["baseline_reproduced"][demo]["fused_tracking"]["false_confirmed_tracks_count"]
        h_fc = rep["hardened_results"][demo]["fused_seq_tracking"]["false_confirmed_tracks_count"]
        assert h_fc <= 0.5 * b_fc
        assert rep["hardened_results"][demo]["fused_seq_tracking"]["mota"] > rep["baseline_reproduced"][demo]["fused_tracking"]["mota"]
    d2_h = rep["hardened_results"]["p8_3_demo2_two_node_crossing"]["fused_seq_tracking"]
    assert d2_h["id_switches"] == 0
    assert d2_h["tracked_pos_3d_rmse_m"] < 0.9
