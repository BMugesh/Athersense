"""Phase 8.4.7 regression tests: ghost safety, RF-geometry lag suppression, counterfactual VERIFY & ML blip gating."""

from __future__ import annotations

import numpy as np

from controller.beam_manager import BeamCodebook
from network_intelligence.phase8_4.decision_engine import AdaptiveDecisionEngine
from network_intelligence.phase8_4.orchestrator import ClosedLoopOrchestrator
from network_intelligence.phase8_4.safety_and_verification import (
    evaluate_warning_taxonomy,
    filter_and_rank_tracks,
)
from sensing.fusion.track_fusion import FusedTrackSnapshot
from sensing.phase8_3_1.hardened_advisory import HardenedBlockageAdvisoryGenerator
from simulation.simulation_config import load_config


class _StubVisibility:
    def __init__(self, vis_map: dict[tuple[float, float, float], bool]) -> None:
        self.vis_map = vis_map

    def check_visibility_batch(self, origin: np.ndarray, pts: np.ndarray):
        out = []
        for p in pts:
            key = (round(float(origin[0]), 1), round(float(p[0]), 1), round(float(p[1]), 1))
            out.append({"gt_los_visible": self.vis_map.get(key, True)})
        return out


def _make_track(tid: str, x: float, y: float, z: float, contrib: str, std_m: float = 1.5, conf: float = 0.85) -> FusedTrackSnapshot:
    return FusedTrackSnapshot(
        frame_id=10, timestamp_s=2.5, track_id=tid, status="CONFIRMED",
        est_x_m=x, est_y_m=y, est_z_m=z,
        est_vx_mps=-2.0, est_vy_mps=1.0, est_vz_mps=0.0,
        est_speed_mps=2.24, est_heading_rad=2.68,
        pos_std_m=std_m, cov_trace=std_m ** 2, confidence=conf,
        sensor_contribution=contrib, age_frames=6, hits=6, missed_streak=0,
    )


def test_ghost_filter_rejects_occluded_single_sensor_ghost_even_when_first() -> None:
    prim = np.array([8.5, 21.0, 27.0])
    back = np.array([-45.0, 105.0, 28.0])
    ghost = _make_track("HFUS_GHOST", 13.5, 3.9, 3.3, "BACKUP_ONLY", std_m=6.8, conf=0.59)
    real = _make_track("HFUS_REAL", 10.0, 72.0, 6.0, "BOTH", std_m=1.1, conf=0.90)
    vis = _StubVisibility({(-45.0, 13.5, 3.9): False, (8.5, 10.0, 72.0): True, (-45.0, 10.0, 72.0): True})

    assessment = filter_and_rank_tracks([ghost, real], vis_checker=vis, primary_pos=prim, backup_pos=back)
    assert [t.track_id for t in assessment.valid_tracks] == ["HFUS_REAL"]
    assert assessment.rejected_ghost_ids == ["HFUS_GHOST"]


def test_ml_blip_suppressed_when_sensing_normal_and_snr_high() -> None:
    cfg = load_config()
    cb = BeamCodebook(
        num_rows=cfg.primary_gnb.array_rows, num_cols=cfg.primary_gnb.array_cols,
        num_azimuth_beams=cfg.codebook.num_azimuth_beams, num_elevation_beams=cfg.codebook.num_elevation_beams,
        azimuth_span_deg=cfg.codebook.azimuth_span_deg, zenith_angles_deg=tuple(cfg.codebook.elevation_angles_deg),
    )
    engine = AdaptiveDecisionEngine([g.gnb_id for g in cfg.gnbs], cfg.controller, [g.position for g in cfg.gnbs], cb)
    adv_gen = HardenedBlockageAdvisoryGenerator(
        cfg.gnbs[0].position, cfg.gnbs[1].position,
        visibility_checker=_StubVisibility({}),
    )
    orch = ClosedLoopOrchestrator(engine, advisory_gen=adv_gen, execution_mode="controlled_auto")
    st = engine.link_manager.init_state(0, 13)

    # Strong primary link (29.6 dB), clear NORMAL sensing, isolated los_to_nlos blip (0.74)
    beam_snrs = np.full((2, 16), 24.0)
    beam_snrs[0, 13] = 29.62
    beam_snrs[1, 12] = 26.87
    real = _make_track("HFUS_001", 10.0, 72.0, 10.0, "BOTH", std_m=1.2, conf=0.90)

    res = orch.step(
        frame_id=5, timestamp_s=1.25, link_state=st, beam_snrs_t=beam_snrs, beam_snrs_prev=None,
        comm_obs={"trajectory_id": "test_blip", "primary_snr_db": 18.2, "backup_snr_db": 26.87, "los_available": True},
        comm_timestamp_s=1.25, fused_tracks=[real], sensing_timestamp_s=1.25,
        ml_forecast={"deg_prob": 0.08, "out_prob": 0.0, "los_loss_prob": 0.74, "pred_snr_db": 16.1, "lq_pred": 0.8},
    )
    assert res.decision_record.selected_action == "MAINTAIN"
    assert st.serving_gnb_idx == 0


def test_counterfactual_verify_does_not_penalize_beam_for_physical_blockage() -> None:
    cfg = load_config()
    cb = BeamCodebook(
        num_rows=cfg.primary_gnb.array_rows, num_cols=cfg.primary_gnb.array_cols,
        num_azimuth_beams=cfg.codebook.num_azimuth_beams, num_elevation_beams=cfg.codebook.num_elevation_beams,
        azimuth_span_deg=cfg.codebook.azimuth_span_deg, zenith_angles_deg=tuple(cfg.codebook.elevation_angles_deg),
    )
    engine = AdaptiveDecisionEngine([g.gnb_id for g in cfg.gnbs], cfg.controller, [g.position for g in cfg.gnbs], cb)
    orch = ClosedLoopOrchestrator(engine, execution_mode="controlled_auto")
    st = engine.link_manager.init_state(0, 12)

    # Step 15: CHANGE_BEAM 12 -> 13 (14.23 -> 27.20 dB)
    b15 = np.full((2, 16), 5.0)
    b15[0, 12] = 14.23
    b15[0, 13] = 27.20
    r15 = orch.step(
        15, 3.75, st, b15, None,
        comm_obs={"trajectory_id": "t", "primary_snr_db": 14.23, "backup_snr_db": 5.8, "los_available": True},
        ml_forecast={"deg_prob": 0.37, "out_prob": 0.0, "los_loss_prob": 0.96, "pred_snr_db": 15.1, "lq_pred": 0.6},
    )
    assert r15.decision_record.selected_action == "CHANGE_BEAM"

    # Step 16: sudden physical LoS->NLoS blockage hits prior beam B12 (-6.4 dB env shift) & B13 (-1.95 dB)
    b16 = np.full((2, 16), 1.0)
    b16[0, 12] = 7.79
    b16[0, 13] = -1.95
    b16[0, 4] = 12.17
    orch.step(
        16, 4.00, st, b16, b15,
        comm_obs={"trajectory_id": "t", "primary_snr_db": 1.0, "backup_snr_db": 3.3, "los_available": False},
    )
    ver = r15.decision_record.post_action_verification
    assert ver is not None
    assert ver.outcome_label == "NEUTRAL"
    assert ver.environmental_shift_db is not None and ver.environmental_shift_db <= -5.0


def test_warning_taxonomy_separates_pre_blockage_in_blockage_and_fp() -> None:
    raw_los = np.array([True, True, True, False, False, True, True])
    frames = [
        {"frame_id": 1, "advisory_state": "CAUTION", "backup_los_prob": 1.0},   # TP pre-blockage
        {"frame_id": 2, "advisory_state": "CRITICAL", "backup_los_prob": 1.0},  # duplicate pre-blockage
        {"frame_id": 3, "advisory_state": "CRITICAL", "backup_los_prob": 0.4},  # in-blockage + non-actionable
        {"frame_id": 5, "advisory_state": "CAUTION", "backup_los_prob": 1.0},   # FP post-exit
    ]
    tax = evaluate_warning_taxonomy(frames, raw_los, horizon_frames=4)
    assert tax["physical_blockage_episodes"] == 1
    assert tax["warned_episodes"] == 1
    assert tax["true_positive_pre_blockage_frames"] == 2
    assert tax["duplicate_pre_blockage_frames"] == 1
    assert tax["in_blockage_monitoring_frames"] == 1
    assert tax["false_positive_frames"] == 1


def test_proactive_switch_link_verified_over_horizon_window() -> None:
    cfg = load_config()
    cb = BeamCodebook(
        num_rows=cfg.primary_gnb.array_rows, num_cols=cfg.primary_gnb.array_cols,
        num_azimuth_beams=cfg.codebook.num_azimuth_beams, num_elevation_beams=cfg.codebook.num_elevation_beams,
        azimuth_span_deg=cfg.codebook.azimuth_span_deg, zenith_angles_deg=tuple(cfg.codebook.elevation_angles_deg),
    )
    engine = AdaptiveDecisionEngine([g.gnb_id for g in cfg.gnbs], cfg.controller, [g.position for g in cfg.gnbs], cb)
    orch = ClosedLoopOrchestrator(engine, execution_mode="controlled_auto")
    st = engine.link_manager.init_state(0, 13)

    # Frame 9: proactive switch 0->1 when primary=29.5, backup=26.5 ahead of imminent blockage
    b9 = np.full((2, 16), 24.0); b9[0, 13] = 29.5; b9[1, 12] = 26.5
    r9 = orch.step(
        9, 2.25, st, b9, None,
        comm_obs={"trajectory_id": "t", "primary_snr_db": 29.5, "backup_snr_db": 26.5, "los_available": True},
        ml_forecast={"deg_prob": 0.1, "out_prob": 0.0, "los_loss_prob": 0.85, "pred_snr_db": 15.0, "lq_pred": 0.7},
    )
    assert r9.decision_record.selected_action == "SWITCH_LINK"

    # Steps 10, 11 still LoS; Steps 12, 13 primary drops into NLoS (15.4 dB) while backup holds 24.5 dB!
    for f, p_s, b_s in [(10, 29.0, 26.0), (11, 28.4, 25.2), (12, 15.4, 24.1), (13, 17.7, 24.5)]:
        bf = np.full((2, 16), 10.0); bf[0, 13] = p_s; bf[1, 12] = b_s
        orch.step(f, f * 0.25, st, bf, None, comm_obs={"trajectory_id": "t", "primary_snr_db": p_s, "backup_snr_db": b_s})

    ver = r9.decision_record.post_action_verification
    assert ver is not None
    assert ver.outcome_label == "IMPROVED"
    assert ver.counterfactual_gain_db is not None and ver.counterfactual_gain_db > 8.0
    assert orch.adaptive_margin_offset_db == 0.0
