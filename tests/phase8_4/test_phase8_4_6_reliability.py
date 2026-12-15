"""Phase 8.4.6 regression tests: integration reliability, edge cases, API/WS & mode fidelity."""

from __future__ import annotations

import json
import math

import numpy as np
from fastapi.testclient import TestClient

from backend.main import app
from controller.beam_manager import BeamCodebook
from network_intelligence.phase8_4.decision_engine import AdaptiveDecisionEngine
from network_intelligence.phase8_4.orchestrator import ClosedLoopOrchestrator
from network_intelligence.phase8_4.state_estimator import StateEstimator
from sensing.fusion.track_fusion import FusedTrackSnapshot
from sensing.phase8_3_1.hardened_advisory import HardenedSensingAdvisory
from simulation.simulation_config import load_config


def _make_track(
    tid: str = "HFUS_001",
    ts: float = 2.5,
    x: float = 15.0,
    y: float = 70.0,
    z: float = 10.0,
    unc: float = 1.4,
    conf: float = 0.90,
    status: str = "CONFIRMED",
) -> FusedTrackSnapshot:
    return FusedTrackSnapshot(
        frame_id=10,
        timestamp_s=ts,
        track_id=tid,
        status=status,
        est_x_m=x,
        est_y_m=y,
        est_z_m=z,
        est_vx_mps=-3.0,
        est_vy_mps=1.5,
        est_vz_mps=0.0,
        est_speed_mps=3.35,
        est_heading_rad=2.67,
        pos_std_m=unc,
        cov_trace=unc ** 2,
        confidence=conf,
        sensor_contribution="BOTH",
        age_frames=10,
        hits=10,
        missed_streak=0,
    )


def test_state_estimator_rejects_invalid_tracks_and_flags_ooo_telemetry() -> None:
    est = StateEstimator(max_staleness_s=0.50)

    bad_nan = _make_track(tid="BAD_NAN", x=float("nan"), unc=1.5)
    bad_neg_unc = _make_track(tid="BAD_NEG", unc=-2.0)
    good = _make_track(tid="GOOD_1", ts=2.5, unc=1.2, conf=0.9)

    u = est.estimate(
        timestamp_s=2.5,
        frame_id=10,
        trajectory_id="t_valid",
        source_mode="CLOSED_LOOP_SIM",
        fused_tracks=[bad_nan, bad_neg_unc, good],
        sensing_timestamp_s=2.5,
    )
    assert len(u.tracks) == 1
    assert u.tracks[0].track_id == "GOOD_1"
    payload = json.dumps(u.to_dict(), allow_nan=False)
    assert "GOOD_1" in payload

    # Out-of-order telemetry (future timestamp relative to state timestamp_s)
    adv_crit = HardenedSensingAdvisory(
        5.0, "GOOD_1", "CRITICAL", [12.0, 71.0, 10.0], 0.5, 0.85, 1.5, 0.5, 0.7, 0.9, 17.0, 4.0, 0.0, 0.9, "BOTH", True, "ooo"
    )
    u_ooo = est.estimate(
        timestamp_s=2.0,
        frame_id=8,
        trajectory_id="t_ooo",
        source_mode="CLOSED_LOOP_SIM",
        fused_tracks=[good],
        sensing_timestamp_s=5.0,
        comm_obs={"primary_snr_db": 18.0},
        comm_timestamp_s=5.0,
        advisory=adv_crit,
    )
    assert u_ooo.comm_age_s == -3.0
    assert u_ooo.sensing_age_s == -3.0
    assert u_ooo.tracks[0].track_confidence == 0.0
    assert u_ooo.advisory_state is not None
    assert u_ooo.advisory_state.handover_recommended is False


def test_orchestrator_all_modes_and_duplicate_timestamps() -> None:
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
    beam_snrs = np.full((2, 16), 19.0)
    trk = _make_track(ts=1.0)

    for mode in ("dry_run", "advisory_only", "controlled_auto"):
        orch = ClosedLoopOrchestrator(engine, execution_mode=mode)
        st = engine.link_manager.init_state(0, 0)
        r1 = orch.step(
            1, 1.0, st, beam_snrs, None,
            comm_obs={"trajectory_id": "t", "primary_snr_db": 19.0, "backup_snr_db": 19.0},
            comm_timestamp_s=1.0, fused_tracks=[trk], sensing_timestamp_s=1.0,
        )
        # Duplicate timestamp must not cause ZeroDivisionError in acceleration estimate
        r2 = orch.step(
            2, 1.0, st, beam_snrs, beam_snrs,
            comm_obs={"trajectory_id": "t", "primary_snr_db": 19.0, "backup_snr_db": 19.0},
            comm_timestamp_s=1.0, fused_tracks=[trk], sensing_timestamp_s=1.0,
        )
        assert math.isfinite(r2.decision_record.decision_latency_ms)
        assert r2.unified_state.tracks[0].accel_est_mps2 is None
        assert r1.decision_record.execution_mode == mode


def test_backend_mode_projection_and_ws_sequence_ids() -> None:
    with TestClient(app) as client:
        # Mode switch must project onto latest_decision.execution_status & policy_mode
        r_dry = client.post("/api/orchestration/mode", json={"execution_mode": "dry_run"})
        assert r_dry.status_code == 200
        body_dry = r_dry.json()
        assert body_dry["execution_mode"] == "dry_run"
        if body_dry.get("latest_decision"):
            assert body_dry["latest_decision"]["execution_status"] == "SKIPPED_DRY_RUN"
            assert body_dry["latest_decision"]["execution_mode"] == "dry_run"
        if body_dry.get("unified_state") and body_dry["unified_state"].get("controller_state"):
            assert body_dry["unified_state"]["controller_state"]["policy_mode"] == "closed_loop_dry_run"

        r_adv = client.post("/api/orchestration/mode", json={"execution_mode": "advisory_only"})
        assert r_adv.status_code == 200
        if r_adv.json().get("latest_decision"):
            assert r_adv.json()["latest_decision"]["execution_status"] == "ADVISORY_ONLY"

        # Switching scenario syncs matching sensing demo when present
        r_scn = client.post(
            "/api/orchestration/mode",
            json={"execution_mode": "controlled_auto", "scenario_id": "p8_3_demo3_blockage_advisory"},
        )
        assert r_scn.status_code == 200
        snap = client.get("/api/snapshot").json()
        assert snap["orchestration"]["active_scenario_id"] == "p8_3_demo3_blockage_advisory"
        assert snap["sensing"]["active_demo_id"] == "p8_3_demo3_blockage_advisory"

        # WebSocket frames have strictly monotonic sequence_id and valid JSON
        with client.websocket_connect("/ws/telemetry") as ws:
            f1 = ws.receive_json()
            f2 = ws.receive_json()
            assert f2["sequence_id"] > f1["sequence_id"]
            assert "server_timestamp_s" in f1
            assert "orchestration" in f1
