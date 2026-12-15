"""Phase 8.4 tests: UnifiedNetworkState missingness, staleness & AdaptiveDecisionEngine."""

from __future__ import annotations

import numpy as np

from controller.beam_manager import BeamCodebook
from network_intelligence.phase8_4.decision_engine import AdaptiveDecisionEngine
from network_intelligence.phase8_4.decision_log import DecisionAuditLog
from network_intelligence.phase8_4.state_estimator import StateEstimator
from sensing.fusion.track_fusion import FusedTrackSnapshot
from sensing.phase8_3_1.hardened_advisory import HardenedSensingAdvisory
from simulation.simulation_config import load_config


def _make_track(unc_m: float = 1.4, conf: float = 0.90, status: str = "CONFIRMED") -> FusedTrackSnapshot:
    return FusedTrackSnapshot(
        frame_id=10, timestamp_s=2.5, track_id="HFUS_001", status=status,
        est_x_m=15.0, est_y_m=70.0, est_z_m=10.0,
        est_vx_mps=-3.0, est_vy_mps=1.5, est_vz_mps=0.0,
        est_speed_mps=3.35, est_heading_rad=2.67,
        pos_std_m=unc_m, cov_trace=unc_m ** 2, confidence=conf,
        sensor_contribution="BOTH", age_frames=10, hits=10, missed_streak=0,
    )


def test_unified_state_explicit_missingness_and_staleness_decay() -> None:
    est = StateEstimator(max_staleness_s=0.50)
    # Missing comm_obs, missing backup SNR, and missing ml_forecast must remain None
    u_none = est.estimate(timestamp_s=2.5, frame_id=10, trajectory_id="t1", source_mode="CLOSED_LOOP_SIM")
    assert u_none.comm_state is None
    assert u_none.forecast_state is None
    assert u_none.comm_age_s is None
    assert u_none.sensing_age_s is None
    assert u_none.tracks == []

    # Missing backup_snr_db stays None (never coerced to 0.0)
    u_partial = est.estimate(
        timestamp_s=2.5, frame_id=10, trajectory_id="t1", source_mode="CLOSED_LOOP_SIM",
        comm_obs={"primary_snr_db": 18.2, "primary_link_quality": 0.9, "los_available": True},
        comm_timestamp_s=2.5,
    )
    assert u_partial.comm_state is not None
    assert u_partial.comm_state.primary_snr_db == 18.2
    assert u_partial.comm_state.backup_snr_db is None

    # Stale sensing > 0.50 s decays track confidence & disables CRITICAL handover recommendation
    trk = _make_track(unc_m=1.2, conf=0.90)
    adv_crit = HardenedSensingAdvisory(
        2.5, "HFUS_001", "CRITICAL", [12.0, 71.0, 10.0], 0.5, 0.85, 1.5, 0.5, 0.7, 0.9, 17.0, 4.0, 0.0, 0.9, "BOTH", True, "test"
    )
    u_stale = est.estimate(
        timestamp_s=4.5, frame_id=18, trajectory_id="t1", source_mode="CLOSED_LOOP_SIM",
        fused_tracks=[trk], sensing_timestamp_s=2.5, advisory=adv_crit,
    )
    assert u_stale.sensing_age_s == 2.0
    assert u_stale.tracks[0].track_confidence < 0.30
    assert u_stale.advisory_state is not None
    assert u_stale.advisory_state.handover_recommended is False
    # Trajectory rollouts at 250/500/1000 ms populated cleanly
    assert set(u_stale.tracks[0].predicted_trajectory_m.keys()) == {250, 500, 1000}


def test_decision_engine_blocks_caution_missing_backup_and_cooldown() -> None:
    cfg = load_config()
    cb = BeamCodebook(
        num_rows=cfg.primary_gnb.array_rows,
        num_cols=cfg.primary_gnb.array_cols,
        num_azimuth_beams=cfg.codebook.num_azimuth_beams,
        num_elevation_beams=cfg.codebook.num_elevation_beams,
        azimuth_span_deg=cfg.codebook.azimuth_span_deg,
        zenith_angles_deg=tuple(cfg.codebook.elevation_angles_deg),
    )
    engine = AdaptiveDecisionEngine([g.gnb_id for g in cfg.gnbs], cfg.controller, [g.position for g in cfg.gnbs], cb)
    est = StateEstimator()
    log = DecisionAuditLog()

    # 1. Backup SNR missing (nan beam row for backup) -> blocks speculative SWITCH_LINK
    l_state = engine.link_manager.init_state(0, 0)
    beam_snrs_nobk = np.full((2, 16), 9.0)
    beam_snrs_nobk[1, :] = np.nan
    u1 = est.estimate(
        2.5, 10, "t1", "CLOSED_LOOP_SIM",
        fused_tracks=[_make_track()], sensing_timestamp_s=2.5,
        comm_obs={"primary_snr_db": 9.0, "backup_snr_db": None, "los_available": False},
        comm_timestamp_s=2.5, ml_forecast={"deg_prob": 0.9, "out_prob": 0.6, "los_loss_prob": 0.95},
        link_state=l_state, link_manager=engine.link_manager,
    )
    dec1, rej1 = engine.decide(u1, l_state, beam_snrs_nobk, None, log)
    assert dec1.selected_action != "SWITCH_LINK"
    assert dec1.recommended_sensing_cadence == "NOMINAL_4HZ"

    # 2. CAUTION advisory logged as rejected trigger even if blockage prob elevated
    adv_caut = HardenedSensingAdvisory(
        2.5, "HFUS_001", "CAUTION", [12.0, 71.0, 10.0], 0.5, 0.75, 4.5, 0.75, 0.2, 0.0, None, None, 0.0, 0.6, "BOTH", False, "backup blocked"
    )
    u2 = est.estimate(
        2.5, 10, "t1", "CLOSED_LOOP_SIM",
        fused_tracks=[_make_track(unc_m=4.5)], sensing_timestamp_s=2.5,
        comm_obs={"primary_snr_db": 18.0, "backup_snr_db": 8.0, "los_available": True},
        comm_timestamp_s=2.5, ml_forecast={"deg_prob": 0.1, "out_prob": 0.0, "los_loss_prob": 0.0},
        link_state=l_state, link_manager=engine.link_manager, advisory=adv_caut,
    )
    beam_ok = np.full((2, 16), 18.0)
    beam_ok[1, :] = 8.0
    dec2, _ = engine.decide(u2, l_state, beam_ok, None, log)
    assert dec2.selected_action == "MAINTAIN"
    assert dec2.recommended_sensing_cadence == "PRIORITY_HIGH_CONF"
    assert dec2.sensing_overhead_fraction > 0.0
    assert any(r["action"] == "SENSING_TRIGGERED_HANDOVER" for r in dec2.rejected_alternatives)

    # 3. Non-emergency Cooldown active -> SWITCH_LINK blocked & counted as unsafe rejection
    l_state.steps_since_gnb_switch = 1  # cooldown_steps = 3
    beam_ho = np.full((2, 16), 8.0)
    beam_ho[1, :] = 22.0
    u3 = est.estimate(
        2.5, 10, "t1", "CLOSED_LOOP_SIM",
        fused_tracks=[_make_track()], sensing_timestamp_s=2.5,
        comm_obs={"primary_snr_db": 8.0, "backup_snr_db": 22.0, "los_available": True},
        comm_timestamp_s=2.5, ml_forecast={"deg_prob": 0.45, "out_prob": 0.1, "los_loss_prob": 0.1, "pred_snr_db": 7.5},
        link_state=l_state, link_manager=engine.link_manager,
    )
    dec3, rej3 = engine.decide(u3, l_state, beam_ho, None, log)
    assert dec3.selected_action != "SWITCH_LINK"
    assert rej3 >= 1
