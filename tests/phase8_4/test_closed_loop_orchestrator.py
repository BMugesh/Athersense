"""Phase 8.4 tests: ClosedLoopOrchestrator modes, atomic rollback & VERIFY/ADAPT."""

from __future__ import annotations

import numpy as np

from controller.beam_manager import BeamCodebook
from network_intelligence.phase8_4.decision_engine import AdaptiveDecisionEngine
from network_intelligence.phase8_4.orchestrator import ClosedLoopOrchestrator
from simulation.simulation_config import load_config


def _build_engine():
    cfg = load_config()
    cb = BeamCodebook(
        num_rows=cfg.primary_gnb.array_rows,
        num_cols=cfg.primary_gnb.array_cols,
        num_azimuth_beams=cfg.codebook.num_azimuth_beams,
        num_elevation_beams=cfg.codebook.num_elevation_beams,
        azimuth_span_deg=cfg.codebook.azimuth_span_deg,
        zenith_angles_deg=tuple(cfg.codebook.elevation_angles_deg),
    )
    return cfg, AdaptiveDecisionEngine([g.gnb_id for g in cfg.gnbs], cfg.controller, [g.position for g in cfg.gnbs], cb)


def test_dry_run_and_advisory_only_do_not_mutate_link_state() -> None:
    cfg, engine = _build_engine()
    beam_ho = np.full((2, 16), 8.0)
    beam_ho[1, :] = 22.0

    for mode in ("dry_run", "advisory_only"):
        orch = ClosedLoopOrchestrator(engine, execution_mode=mode)
        st = engine.link_manager.init_state(0, 0)
        res = orch.step(
            frame_id=5, timestamp_s=1.25, link_state=st, beam_snrs_t=beam_ho, beam_snrs_prev=None,
            comm_obs={"trajectory_id": "t1", "primary_snr_db": 8.0, "backup_snr_db": 22.0, "los_available": False},
            ml_forecast={"deg_prob": 0.9, "out_prob": 0.6, "los_loss_prob": 0.95, "pred_snr_db": 2.0},
        )
        assert res.decision_record.selected_action == "SWITCH_LINK"
        assert res.decision_record.execution_status != "EXECUTED"
        assert st.serving_gnb_idx == 0
        assert st.gnb_switch_count == 0


def test_atomic_rollback_and_verify_adapt_loop() -> None:
    cfg, engine = _build_engine()
    orch = ClosedLoopOrchestrator(engine, execution_mode="controlled_auto")
    st = engine.link_manager.init_state(0, 0)
    beam_ho = np.full((2, 16), 8.0)
    beam_ho[1, :] = 22.0

    def _boom(_dec, _st):
        _st.serving_gnb_idx = 1  # partial mutation before exception
        raise RuntimeError("Simulated execution failure")

    # 1. Execution failure must atomically restore LinkState
    res_fail = orch.step(
        frame_id=5, timestamp_s=1.25, link_state=st, beam_snrs_t=beam_ho, beam_snrs_prev=None,
        comm_obs={"trajectory_id": "t1", "primary_snr_db": 8.0, "backup_snr_db": 22.0, "los_available": False},
        ml_forecast={"deg_prob": 0.9, "out_prob": 0.6, "los_loss_prob": 0.95, "pred_snr_db": 2.0},
        execute_hook=_boom,
    )
    assert res_fail.rolled_back is True
    assert res_fail.decision_record.execution_status == "ROLLED_BACK"
    assert st.serving_gnb_idx == 0

    # 2. Successful handover followed by regressed SNR triggers VERIFY=REGRESSED and ADAPT tightening
    res_ok = orch.step(
        frame_id=6, timestamp_s=1.50, link_state=st, beam_snrs_t=beam_ho, beam_snrs_prev=None,
        comm_obs={"trajectory_id": "t1", "primary_snr_db": 8.0, "backup_snr_db": 22.0, "los_available": False},
        ml_forecast={"deg_prob": 0.9, "out_prob": 0.6, "los_loss_prob": 0.95, "pred_snr_db": 2.0},
    )
    assert st.serving_gnb_idx == 1
    assert res_ok.decision_record.selected_action == "SWITCH_LINK"

    # Next step delivers lower SNR (2.0 dB < 3.0 dB outage) -> VERIFY marks REGRESSED & increases margin
    beam_drop = np.full((2, 16), 2.0)
    orch.step(
        frame_id=7, timestamp_s=1.75, link_state=st, beam_snrs_t=beam_drop, beam_snrs_prev=beam_ho,
        comm_obs={"trajectory_id": "t1", "primary_snr_db": 2.0, "backup_snr_db": 2.0, "los_available": False},
    )
    assert res_ok.decision_record.post_action_verification is not None
    assert res_ok.decision_record.post_action_verification.outcome_label == "REGRESSED"
    assert orch.adaptive_margin_offset_db == 0.75
