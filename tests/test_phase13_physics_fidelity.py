"""Phase 13 physics-fidelity, determinism, and scenario-catalogue verification tests."""

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pytest

from indoor_wifi.contracts import HumanActor, IndoorObstacle, IndoorTrack
from indoor_wifi.control import DeviceLinkState, SafetyConfig, optimize_indoor_candidates
from indoor_wifi.environments import MATERIALS_5GHZ, get_room_layout
from indoor_wifi.physics_csi import (
    SPEED_OF_LIGHT,
    best_beam_for_path,
    compute_room_paths,
    effective_noise_floor_dbm,
    evaluate_link_snr_db,
    simulate_csi_frame,
)
from indoor_wifi.trajectories import (
    generate_ap_schedule,
    generate_dynamic_obstacles_sequence,
    generate_human_trajectory_sequence,
)
from simulation.scenario_catalogue import build_scenario_catalogue

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def test_uav_config_link_budget_and_wavelength_consistency() -> None:
    cfg = json.loads((PROJECT_ROOT / "configs" / "default_config.json").read_text(encoding="utf-8"))
    f_hz = float(cfg["scene"]["frequency_hz"])
    bw_hz = float(cfg["link_budget"]["bandwidth_hz"])
    nf_db = float(cfg["link_budget"]["noise_figure_db"])
    kbt = float(cfg["link_budget"]["thermal_noise_dbm_per_hz"])
    wavelength = SPEED_OF_LIGHT / f_hz
    assert math.isclose(f_hz, 28e9, rel_tol=1e-9)
    assert 0.0106 < wavelength < 0.0108  # ~10.71 mm at 28 GHz
    noise_floor_dbm = kbt + 10.0 * math.log10(bw_hz) + nf_db
    assert math.isclose(noise_floor_dbm, -87.0, abs_tol=1e-6)
    assert cfg["solver"]["specular_reflection"] is True
    assert cfg["solver"]["diffuse_reflection"] is False
    assert cfg["solver"]["refraction"] is False


def test_indoor_friis_monotonicity_and_material_ordering() -> None:
    layout = get_room_layout("LIVING_ROOM")
    ap = layout.access_points[0]
    p_near = compute_room_paths(layout, ap.position_m, (ap.position_m[0] + 2.0, ap.position_m[1]), actors=(), include_reflections=False)
    p_far = compute_room_paths(layout, ap.position_m, (ap.position_m[0] + 6.0, ap.position_m[1]), actors=(), include_reflections=False)
    b_near = best_beam_for_path(p_near[0], ap.num_beams)
    b_far = best_beam_for_path(p_far[0], ap.num_beams)
    snr_near, _, _ = evaluate_link_snr_db(ap, p_near, b_near, include_reflections=False)
    snr_far, _, _ = evaluate_link_snr_db(ap, p_far, b_far, include_reflections=False)
    # 3x distance -> ~20*log10(3) = 9.54 dB free-space drop
    assert snr_near - snr_far == pytest.approx(20.0 * math.log10(3.0), abs=0.2)

    assert MATERIALS_5GHZ["metal_rack"].penetration_loss_db > MATERIALS_5GHZ["concrete"].penetration_loss_db
    assert MATERIALS_5GHZ["concrete"].penetration_loss_db > MATERIALS_5GHZ["wood"].penetration_loss_db
    assert MATERIALS_5GHZ["wood"].penetration_loss_db > MATERIALS_5GHZ["drywall"].penetration_loss_db
    assert MATERIALS_5GHZ["drywall"].penetration_loss_db > MATERIALS_5GHZ["glass"].penetration_loss_db


def test_indoor_single_bounce_reflection_law_and_multisegment_doppler() -> None:
    layout = get_room_layout("LIVING_ROOM")
    ap = layout.access_points[0]
    client_pos = (8.0, 4.0)
    paths = compute_room_paths(layout, ap.position_m, client_pos, actors=(), include_reflections=True)
    refl_n = next(p for p in paths if p.path_type == "REFLECT_N")
    assert refl_n.reflection_point_m is not None
    rx, ry = refl_n.reflection_point_m
    assert math.isclose(ry, layout.depth_m, abs_tol=1e-6)
    # Equal angle of incidence and reflection at horizontal north wall (y = depth_m)
    ang_in = math.atan2(abs(ry - ap.position_m[1]), abs(rx - ap.position_m[0]))
    ang_out = math.atan2(abs(ry - client_pos[1]), abs(client_pos[0] - rx))
    assert math.isclose(ang_in, ang_out, abs_tol=1e-5)

    # Moving actor placed near the SECOND bounce segment (reflection -> client) must alter CFR phases.
    seg2_mid = (0.5 * (rx + client_pos[0]), 0.5 * (ry + client_pos[1]))
    actor_static = HumanActor("H_S", seg2_mid, (0.0, 0.0))
    actor_moving = HumanActor("H_M", seg2_mid, (1.8, 0.0))
    f_static = simulate_csi_frame(
        frame_id="s", timestamp_s=0.35, layout=layout, ap=ap, client_id="C", client_pos=client_pos,
        beam_idx=0, actors=(actor_static,), rng=np.random.default_rng(1), noise_std_db=0.0, phase_jitter_rad=0.0,
    )
    f_moving = simulate_csi_frame(
        frame_id="m", timestamp_s=0.35, layout=layout, ap=ap, client_id="C", client_pos=client_pos,
        beam_idx=0, actors=(actor_moving,), rng=np.random.default_rng(1), noise_std_db=0.0, phase_jitter_rad=0.0,
    )
    assert not np.allclose(f_static.phases_rad, f_moving.phases_rad, atol=1e-4)


def test_indoor_interference_and_horizon_propagation() -> None:
    layout = get_room_layout("SMART_OFFICE")
    ap = layout.access_points[0]
    cid, cpos = layout.client_positions[0]
    paths = compute_room_paths(layout, ap.position_m, cpos, actors=())
    b = best_beam_for_path(paths[0], ap.num_beams)
    snr_clean, _, _ = evaluate_link_snr_db(ap, paths, b, interference_dbm=None)
    snr_intf, _, _ = evaluate_link_snr_db(ap, paths, b, interference_dbm=-75.0)
    assert snr_intf < snr_clean - 5.0
    assert effective_noise_floor_dbm(-90.0, -90.0) == pytest.approx(-86.9897, abs=1e-3)

    st = DeviceLinkState(cid, ap.ap_id, b)
    tr = IndoorTrack("T1", 0.0, (4.0, 5.0), (1.0, 0.0), position_std_m=0.25, lifecycle_state="CONFIRMED", missed_updates=0, age_steps=5)
    _, risk_025 = optimize_indoor_candidates(
        layout=layout, client_id=cid, client_pos=cpos, state=st, tracks=(tr,),
        ap_loads={a.ap_id: 1 for a in layout.access_points}, cfg=SafetyConfig(), timestamp_s=0.0, horizon_s=0.25,
    )
    _, risk_100 = optimize_indoor_candidates(
        layout=layout, client_id=cid, client_pos=cpos, state=st, tracks=(tr,),
        ap_loads={a.ap_id: 1 for a in layout.access_points}, cfg=SafetyConfig(), timestamp_s=0.0, horizon_s=1.0,
    )
    assert risk_025.horizon_s == pytest.approx(0.25)
    assert risk_100.horizon_s == pytest.approx(1.0)


def test_new_phase13_indoor_scenarios_and_catalogue() -> None:
    layout = get_room_layout("SMART_OFFICE")
    s_door = generate_human_trajectory_sequence(layout=layout, scenario_type="DOOR_OBSTRUCTION", num_steps=20, seed=7)
    obs_door = generate_dynamic_obstacles_sequence(layout=layout, scenario_type="DOOR_OBSTRUCTION", num_steps=20)
    assert len(s_door) == 20 and len(obs_door) == 20
    assert any(len(o) == 1 and o[0].is_dynamic for o in obs_door)

    offsets, avails = generate_ap_schedule(layout=layout, scenario_type="AP_DEGRADATION", num_steps=20)
    assert any(bool(a) and not next(iter(a.values())) for a in avails)
    assert any(bool(o) and next(iter(o.values())) <= -18.0 for o in offsets)

    s_dense = generate_human_trajectory_sequence(layout=layout, scenario_type="DENSE_OCCUPANCY", num_steps=20, seed=7)
    assert len(s_dense[0]) == 5

    cat = build_scenario_catalogue()
    assert cat["uav_scenario_count"] == 8
    assert cat["indoor_scenario_count"] == 8
    assert cat["indoor_layout_count"] == 5
    assert cat["real_hardware"] is False
