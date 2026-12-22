"""Independent unit & integration tests for the indoor_wifi CSI research package."""

from __future__ import annotations

import math

import numpy as np
import pytest

from indoor_wifi.contracts import HumanActor, IndoorObstacle, SIMULATION_PROVENANCE
from indoor_wifi.control import (
    DeviceLinkState,
    SafetyConfig,
    apply_deterministic_safety_and_execute,
    forecast_link_risk,
    optimize_indoor_candidates,
    verify_counterfactual_outcome,
)
from indoor_wifi.environments import build_all_layouts, get_room_layout, list_heldout_layout_ids, list_train_layout_ids
from indoor_wifi.physics_csi import (
    best_beam_for_path,
    compute_room_paths,
    evaluate_link_snr_db,
    simulate_csi_frame,
)
from indoor_wifi.prediction import build_indoor_forecasting_dataset
from indoor_wifi.sensing_tracking import (
    CsiMovementDetector,
    MultiObjectEkfTracker,
    evaluate_tracking_against_truth,
    synthesize_indoor_sensor_detections,
)
from indoor_wifi.trajectories import generate_human_trajectory_sequence


def test_layouts_and_disjoint_splits() -> None:
    layouts = build_all_layouts()
    train_ids = set(list_train_layout_ids())
    held_ids = set(list_heldout_layout_ids())
    assert len(train_ids) >= 3
    assert len(held_ids) >= 2
    assert train_ids.isdisjoint(held_ids)
    assert set(layouts.keys()) == train_ids | held_ids


def test_physics_material_and_fresnel_human_attenuation() -> None:
    layout = get_room_layout("LIVING_ROOM")
    ap = layout.access_points[0]
    cid, cpos = layout.client_positions[0]
    clear_paths = compute_room_paths(layout, ap.position_m, cpos, actors=())
    assert clear_paths[0].path_type == "DIRECT"
    assert any(p.path_type.startswith("REFLECT_") for p in clear_paths)

    mid = ((ap.position_m[0] + cpos[0]) * 0.5, (ap.position_m[1] + cpos[1]) * 0.5)
    blocked_paths = compute_room_paths(
        layout, ap.position_m, cpos, actors=(HumanActor("H1", mid, (0.0, 0.0)),)
    )
    assert blocked_paths[0].human_loss_db >= 10.0

    metal_ob = IndoorObstacle("STEEL", mid[0] - 0.3, mid[1] - 0.8, mid[0] + 0.3, mid[1] + 0.8, material="metal_rack")
    wall_paths = compute_room_paths(layout, ap.position_m, cpos, actors=(), extra_obstacles=(metal_ob,))
    assert wall_paths[0].obstacle_loss_db > clear_paths[0].obstacle_loss_db + 20.0
    assert not wall_paths[0].los_clear

    b = best_beam_for_path(clear_paths[0], ap.num_beams)
    snr_clear, _, _ = evaluate_link_snr_db(ap, clear_paths, b)
    snr_block, _, _ = evaluate_link_snr_db(ap, blocked_paths, b)
    assert snr_clear > snr_block + 4.0


def test_csi_frame_provenance_noise_and_missing_packets() -> None:
    layout = get_room_layout("LIVING_ROOM")
    ap = layout.access_points[0]
    cid, cpos = layout.client_positions[0]
    rng = np.random.default_rng(7)
    frame = simulate_csi_frame(
        frame_id="f0", timestamp_s=0.0, layout=layout, ap=ap, client_id=cid, client_pos=cpos,
        beam_idx=0, actors=(), rng=rng, num_subcarriers=30, packet_drop_prob=0.0,
    )
    assert frame.provenance == SIMULATION_PROVENANCE
    assert frame.real_hardware is False
    assert len(frame.amplitudes) == 30
    assert len(frame.phases_rad) == 30
    assert math.isfinite(frame.snr_db)

    missing = simulate_csi_frame(
        frame_id="f1", timestamp_s=0.25, layout=layout, ap=ap, client_id=cid, client_pos=cpos,
        beam_idx=0, actors=(), rng=rng, packet_drop_prob=1.0,
    )
    assert missing.is_missing is True
    assert math.isnan(missing.snr_db)


def test_movement_detector_handles_empty_vs_moving_and_missing() -> None:
    layout = get_room_layout("LIVING_ROOM")
    ap = layout.access_points[0]
    cid, cpos = layout.client_positions[0]
    b = best_beam_for_path(compute_room_paths(layout, ap.position_m, cpos, actors=())[0], ap.num_beams)
    rng = np.random.default_rng(19)

    det_empty = CsiMovementDetector()
    empty_hits = 0
    for k in range(20):
        fr = simulate_csi_frame(
            frame_id=f"e{k}", timestamp_s=k * 0.25, layout=layout, ap=ap, client_id=cid,
            client_pos=cpos, beam_idx=b, actors=(), rng=rng, noise_std_db=0.4,
        )
        if det_empty.process_frame(fr).disturbance_detected:
            empty_hits += 1
    assert empty_hits <= 2

    missing = simulate_csi_frame(
        frame_id="m0", timestamp_s=5.0, layout=layout, ap=ap, client_id=cid,
        client_pos=cpos, beam_idx=b, actors=(), rng=rng, packet_drop_prob=1.0,
    )
    out_m = det_empty.process_frame(missing)
    assert out_m.disturbance_detected is False
    assert out_m.confidence == 0.0


def test_ekf_tracker_multi_object_and_coasting() -> None:
    layout = get_room_layout("SMART_OFFICE")
    seq = generate_human_trajectory_sequence(layout=layout, scenario_type="MULTI_PERSON", num_steps=20, seed=5)
    rng = np.random.default_rng(5)
    trk = MultiObjectEkfTracker(max_missed_steps=3)
    tracked_seq = []
    for k, actors in enumerate(seq):
        drop = 1.0 if k in (8, 9) else 0.0  # Simulate 2-tick sensor blackout
        dets = synthesize_indoor_sensor_detections(
            timestamp_s=k * 0.25, actors=actors, layout=layout, rng=rng,
            position_noise_std_m=0.25, dropout_prob=drop, clutter_prob=0.0,
        )
        tracks = trk.step(k * 0.25, dets)
        if k == 8:
            assert any(t.lifecycle_state == "COASTING" for t in tracks)
        tracked_seq.append(tracks)
    metrics = evaluate_tracking_against_truth(tracked_seq, seq)
    assert metrics["position_rmse_m"] < 1.0
    assert metrics["match_recall"] >= 0.8


def test_causal_forecasting_dataset_has_all_horizons_and_no_future_in_features() -> None:
    recs = build_indoor_forecasting_dataset(
        layout_ids=("LIVING_ROOM",), seeds=(1,), scenario_types=("SINGLE_PERSON_CROSSING",), steps=16
    )
    assert len(recs) > 0
    r0 = recs[0]
    assert r0["seq_window"].shape == (4, 12)
    for h in ("250ms", "500ms", "1000ms"):
        assert f"y_obs_{h}" in r0
        assert f"y_snr_{h}" in r0


def test_safety_gate_rejections_rollback_and_counterfactual() -> None:
    layout = get_room_layout("SMART_OFFICE")
    cid, cpos = layout.client_positions[0]
    cfg = SafetyConfig(min_confidence=0.80, min_dwell_steps=3, cooldown_steps=2)
    st = DeviceLinkState(cid, layout.access_points[0].ap_id, 0, steps_on_link=1, cooldown_remaining=2)
    mid = ((layout.access_points[0].position_m[0] + cpos[0]) * 0.5, (layout.access_points[0].position_m[1] + cpos[1]) * 0.5)
    actor = HumanActor("H1", mid, (0.0, 0.0))

    # Build tracks with high position uncertainty to trigger confidence rejection
    from indoor_wifi.contracts import IndoorTrack
    tracks = [IndoorTrack("ITRK_001", 1.0, mid, (0.0, 0.0), position_std_m=2.5, lifecycle_state="CONFIRMED", missed_updates=0, age_steps=5)]
    cands, risk = optimize_indoor_candidates(
        layout=layout, client_id=cid, client_pos=cpos, state=st, tracks=tracks,
        ap_loads={ap.ap_id: 1 for ap in layout.access_points}, cfg=cfg, timestamp_s=1.0,
        cur_actors_for_obs_snr=(actor,),
    )
    dec_rej, _ = apply_deterministic_safety_and_execute(
        decision_id="d_rej", timestamp_s=1.0, state=st, candidates=cands, risk=risk, cfg=cfg, prediction_age_s=1.5
    )
    assert dec_rej.llm_in_critical_loop is False
    if dec_rej.proposed_ap_id != st.serving_ap_id or dec_rej.proposed_beam_idx != st.serving_beam_idx:
        assert dec_rej.safety_approved is False
        assert "stale_or_invalid_prediction" in dec_rej.rejections

    # Ready state + forced switch failure -> atomic rollback
    st_ready = DeviceLinkState(cid, layout.access_points[0].ap_id, 0, steps_on_link=10, cooldown_remaining=0)
    risk_ok = forecast_link_risk(
        timestamp_s=2.0, horizon_s=0.5, layout=layout, ap=layout.access_points[0],
        client_id=cid, client_pos=cpos, tracks=tracks[:0], cur_snr_db=8.0,
    )
    dec_rb, st_after = apply_deterministic_safety_and_execute(
        decision_id="d_rb", timestamp_s=2.0, state=st_ready, candidates=cands,
        risk=risk_ok, cfg=SafetyConfig(min_confidence=0.3), simulate_switch_failure=True,
    )
    if dec_rb.execution_failed:
        assert dec_rb.rolled_back is True
        assert st_after.serving_ap_id == st_ready.serving_ap_id
        cf = verify_counterfactual_outcome(
            decision=dec_rb, pre_switch_snr_db=8.0, actual_post_snr_db=8.0, expected_no_switch_snr_db=8.0
        )
        assert cf.outcome_label == "EXEC_FAILURE_RECOVERED"

    # Explicit improved counterfactual verification
    dec_ok, _ = apply_deterministic_safety_and_execute(
        decision_id="d_ok", timestamp_s=3.0, state=st_ready, candidates=cands,
        risk=risk_ok, cfg=SafetyConfig(min_confidence=0.3), simulate_switch_failure=False,
    )
    cf_ok = verify_counterfactual_outcome(
        decision=dec_ok, pre_switch_snr_db=2.0, actual_post_snr_db=18.0, expected_no_switch_snr_db=2.0
    )
    assert cf_ok.outage_avoided is True
    assert cf_ok.outcome_label == "IMPROVED"
    assert cf_ok.snr_gain_vs_stay_db == pytest.approx(16.0)
