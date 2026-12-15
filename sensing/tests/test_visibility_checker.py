"""Tests for independent Mitsuba geometric visibility checking."""

from __future__ import annotations

import numpy as np

from sensing.ground_truth.visibility_checker import VisibilityChecker


def test_visibility_checker_los_and_obstructed():
    vc = VisibilityChecker()
    sensor = [8.5, 21.0, 27.0]

    # Open plaza (known LoS) vs behind Neues Rathaus (known obstructed)
    pts = np.array([
        [34.0, 85.0, 10.0],   # open plaza LoS
        [-26.0, 61.5, 2.5],   # deep shadow behind Neues Rathaus
    ])
    res = vc.check_visibility_batch(sensor, pts)
    assert res[0]["gt_los_visible"] is True
    assert res[0]["obstruction_detected"] is False
    assert res[1]["gt_los_visible"] is False
    assert res[1]["obstruction_detected"] is True
    assert res[1]["obstruction_distance_m"] is not None
