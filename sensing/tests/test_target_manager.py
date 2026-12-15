"""Unit tests for Phase 8.1 target management and target models."""

from __future__ import annotations

import numpy as np
import pytest

from sensing.config import SensingTargetSpec
from sensing.target_manager import TargetManager
from sensing.target_models import SUPPORTED_TARGET_MODELS, create_sionna_sensing_target


def test_supported_target_models_and_strict_rejection():
    assert "uav-small-size" in SUPPORTED_TARGET_MODELS
    assert "uav-large-size" in SUPPORTED_TARGET_MODELS
    assert "constant-rcs" in SUPPORTED_TARGET_MODELS

    t_small = create_sionna_sensing_target(SensingTargetSpec("d1", "uav-small-size"), [10, 20, 10], [1, 0, 0])
    t_large = create_sionna_sensing_target(SensingTargetSpec("d2", "uav-large-size"), [15, 25, 12], [-1, 0, 0])
    t_const = create_sionna_sensing_target(SensingTargetSpec("d3", "constant-rcs", sigma_m2=0.25), [20, 30, 15], [0, 1, 0])
    assert t_small.name == "d1" and t_large.name == "d2" and t_const.name == "d3"

    with pytest.raises(ValueError, match="Unsupported target_model"):
        create_sionna_sensing_target(SensingTargetSpec("bad", "fighter-jet"), [0, 0, 10], [0, 0, 0])


def test_target_manager_unique_ids_and_pose_updates():
    mgr = TargetManager()
    specs = [
        SensingTargetSpec("uav_01", "uav-small-size"),
        SensingTargetSpec("uav_02", "uav-large-size"),
    ]
    pos0 = {"uav_01": [20.0, 60.0, 10.0], "uav_02": [30.0, 70.0, 14.0]}
    vel0 = {"uav_01": [5.0, 0.0, 0.0], "uav_02": [-3.0, 2.0, 0.0]}

    mgr.register_targets(specs, pos0, vel0, scene=None)
    assert mgr.target_ids == ["uav_01", "uav_02"]
    assert np.allclose(mgr.get_target("uav_01").position, [20.0, 60.0, 10.0])

    # Duplicate ID rejected
    with pytest.raises(ValueError, match="Duplicate"):
        mgr.register_targets([SensingTargetSpec("uav_01", "uav-small-size")], {"uav_01": [0, 0, 5]}, {"uav_01": [0, 0, 0]})

    # Update pose and velocity
    mgr.update_all({"uav_01": [25.0, 60.0, 10.0], "uav_02": [27.0, 72.0, 14.0]}, {"uav_01": [6.0, 0.0, 0.0], "uav_02": [-4.0, 2.0, 0.0]})
    assert np.allclose(mgr.get_target("uav_01").position, [25.0, 60.0, 10.0])
    assert np.allclose(mgr.get_target("uav_02").velocity, [-4.0, 2.0, 0.0])
