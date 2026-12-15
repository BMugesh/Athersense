"""GPU integration tests for MonostaticSensingSimulator, RCSSolver observations, and memory discipline."""

from __future__ import annotations

import numpy as np
import pytest

from sensing.config import C_LIGHT, SensingTargetSpec, load_sensing_config
from sensing.sensing_simulator import MonostaticSensingSimulator


@pytest.mark.gpu
def test_monostatic_sensing_simulator_multi_step_and_multi_target():
    cfg = load_sensing_config()
    sim = MonostaticSensingSimulator(cfg)

    specs = [
        SensingTargetSpec("uav_01", "uav-small-size"),
        SensingTargetSpec("uav_02", "uav-large-size"),
    ]
    p0 = {"uav_01": [24.0, 75.0, 10.0], "uav_02": [48.0, 92.0, 15.0]}
    v0 = {"uav_01": [6.0, -2.0, 0.0], "uav_02": [-4.0, 3.0, 0.0]}

    sim.initialize_scene(specs, p0, v0)
    assert sim.scene_loads_count == 1
    assert sim.is_initialized

    obs1 = sim.step(0, 0.0, p0, v0)
    assert obs1.num_valid_paths >= 2
    assert obs1.cir_ant_coeffs.shape[0] == 16
    assert obs1.cir_ant_coeffs.shape[1] == 16
    assert np.isfinite(obs1.path_delays_s).all()
    assert np.isfinite(obs1.path_dopplers_hz).all()
    assert np.isfinite(obs1.cir_ant_coeffs).all()
    # Ensure no full 16x16x256x416 tensor is materialized in frame observation
    assert obs1.cir_ant_coeffs.nbytes < 1_000_000

    # Step 2: move targets in-place without reloading Munich
    p1 = {"uav_01": [25.5, 74.5, 10.0], "uav_02": [47.0, 92.75, 15.0]}
    v1 = {"uav_01": [6.0, -2.0, 0.0], "uav_02": [-4.0, 3.0, 0.0]}
    obs2 = sim.step(1, 0.25, p1, v1)
    assert sim.scene_loads_count == 1
    assert obs2.num_valid_paths >= 2
    assert not np.allclose(obs1.path_delays_s[:2], obs2.path_delays_s[:2], rtol=1e-6, atol=1e-12)

    # Verify delay matches physical round-trip range
    d_uav1 = float(np.linalg.norm(np.array(p1["uav_01"]) - np.array(cfg.sensing_gnb.position)))
    r_est = 0.5 * C_LIGHT * obs2.path_delays_s
    assert np.min(np.abs(r_est - d_uav1)) < 0.1

    # Verify on-demand compact CFR synthesis (TX-beamformed -> 16 x N_sc)
    w_tx = np.ones(16, dtype=np.complex128) / 4.0
    freqs = np.linspace(-50e6, 50e6, 416)
    h_f = obs2.synthesize_frame_cfr(freqs, tx_weights=w_tx, include_clutter=True)
    assert h_f.shape == (16, 416)
    assert np.isfinite(h_f).all()

    # Verify reset_targets replaces targets without reloading Munich
    sim.reset_targets([SensingTargetSpec("uav_only", "constant-rcs", sigma_m2=0.5)], {"uav_only": [30.0, 80.0, 12.0]}, {"uav_only": [0.0, 0.0, 0.0]})
    assert sim.scene_loads_count == 1
    obs3 = sim.step(0, 0.0, {"uav_only": [30.0, 80.0, 12.0]}, {"uav_only": [0.0, 0.0, 0.0]})
    assert obs3.num_valid_paths == 1
