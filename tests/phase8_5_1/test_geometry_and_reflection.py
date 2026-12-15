"""Stage 8.5.1 tests: Sionna-independent 3D visibility and 1st-order reflection kernel."""

from __future__ import annotations

import math
from pathlib import Path

import pytest

from network_intelligence.phase8_5.geometry import (
    GeometricVisibilityKernel,
    MunichFacadeModel,
    ReflectionKernel,
    VisibilityStatus,
)


def _synthetic_single_building_model() -> MunichFacadeModel:
    return MunichFacadeModel(
        buildings=[
            {
                "id": "box_01",
                "min_z": 0.0,
                "max_z": 35.0,
                "height_m": 35.0,
                "polygon": [[10.0, -15.0], [30.0, -15.0], [30.0, 15.0], [10.0, 15.0]],
            }
        ],
        geometry_version="test_box_v1",
    )


def test_geometry_kernel_has_no_sionna_or_mitsuba_dependency():
    import ast

    geom_dir = Path("network_intelligence/phase8_5/geometry")
    for py_file in geom_dir.glob("*.py"):
        tree = ast.parse(py_file.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert "sionna" not in alias.name.lower() and "mitsuba" not in alias.name.lower()
            elif isinstance(node, ast.ImportFrom) and node.module:
                assert "sionna" not in node.module.lower() and "mitsuba" not in node.module.lower()

    vis = GeometricVisibilityKernel(MunichFacadeModel.from_munich_json())
    res = vis.check_visibility("gNB_primary", (8.5, 21.0, 27.0), "uav", (50.0, 20.0, 22.0))
    assert res.status in (VisibilityStatus.LOS, VisibilityStatus.NLOS)
    assert len(vis.model.prisms) == 125


def test_visibility_los_nlos_height_grazing_and_invalid_geometry():
    vis = GeometricVisibilityKernel(_synthetic_single_building_model())

    # Clear LoS passing outside building box
    res_los = vis.check_visibility("tx", (0.0, 25.0, 20.0), "rx", (40.0, 25.0, 20.0))
    assert res_los.status == VisibilityStatus.LOS
    assert res_los.obstructing_building_id is None

    # Fully obstructed NLoS through middle of building
    res_nlos = vis.check_visibility("tx", (0.0, 0.0, 20.0), "rx", (40.0, 0.0, 20.0))
    assert res_nlos.status == VisibilityStatus.NLOS
    assert res_nlos.obstructing_building_id == "box_01"
    assert res_nlos.intersection_point_m is not None
    assert res_nlos.intersection_point_m[0] == pytest.approx(10.0, abs=1e-3)

    # Cleared above building height (max_z=35.0 -> z=40.0 clears)
    res_over = vis.check_visibility("tx", (0.0, 0.0, 40.0), "rx", (40.0, 0.0, 40.0))
    assert res_over.status == VisibilityStatus.LOS

    # Exact height intersection (z=20->40 passes through z=30 inside prism)
    res_climb = vis.check_visibility("tx", (0.0, 0.0, 20.0), "rx", (40.0, 0.0, 40.0))
    assert res_climb.status == VisibilityStatus.NLOS

    # Grazing boundary rays:
    # (a) 5 cm outside side wall clears cleanly
    res_graze_out = vis.check_visibility("tx", (0.0, 15.05, 20.0), "rx", (40.0, 15.05, 20.0))
    assert res_graze_out.status == VisibilityStatus.LOS

    # (b) Grazing top edge corner with <= 0.25m chord flags GRAZING quality
    res_graze_hit = vis.check_visibility("tx", (9.9, 15.05, 20.0), "rx", (10.1, 14.85, 20.0))
    assert res_graze_hit.status == VisibilityStatus.NLOS
    assert res_graze_hit.quality == "GRAZING"

    # Invalid coordinates return INVALID_GEOMETRY explicitly
    res_bad = vis.check_visibility("tx", (float("nan"), 0.0, 20.0), "rx", (40.0, 0.0, 20.0))
    assert res_bad.status == VisibilityStatus.INVALID_GEOMETRY


def test_first_order_image_source_reflection_and_secondary_occlusion():
    model = MunichFacadeModel(
        buildings=[
            {
                "id": "west_wall",
                "min_z": 0.0,
                "max_z": 40.0,
                "height_m": 40.0,
                "polygon": [[-10.0, -40.0], [0.0, -40.0], [0.0, 40.0], [-10.0, 40.0]],
            },
            {
                "id": "blocker",
                "min_z": 0.0,
                "max_z": 35.0,
                "height_m": 35.0,
                "polygon": [[10.0, -5.0], [20.0, -5.0], [20.0, 5.0], [10.0, 5.0]],
            },
        ],
        geometry_version="refl_test_v1",
    )
    vis = GeometricVisibilityKernel(model)
    refl = ReflectionKernel(vis, max_facade_range_m=150.0, max_candidates_per_pair=6)

    # Clear reflection across open space off east face (x = 0) of west_wall:
    cands = refl.generate_candidates("tx", (20.0, -20.0, 20.0), "rx", (20.0, 20.0, 20.0))
    west_cands = [c for c in cands if c.building_id == "west_wall"]
    assert len(west_cands) >= 1
    best = west_cands[0]
    assert best.reflection_point_m[0] == pytest.approx(0.0, abs=1e-3)
    assert best.reflection_point_m[1] == pytest.approx(0.0, abs=1e-3)
    assert best.reflection_point_m[2] == pytest.approx(20.0, abs=1e-3)
    expected_len = 2.0 * math.hypot(20.0, 20.0)
    assert best.path_length_m == pytest.approx(expected_len, abs=1e-3)
    assert best.excess_path_length_m > 0.0

    # Deterministic candidate IDs across repeated calls
    cands_2 = refl.generate_candidates("tx", (20.0, -20.0, 20.0), "rx", (20.0, 20.0, 20.0))
    assert [c.candidate_id for c in cands] == [c.candidate_id for c in cands_2]

    # Secondary occlusion check
    blocked_cands = refl.generate_candidates("tx", (0.5, -1.0, 20.0), "rx", (25.0, -1.0, 20.0))
    assert not any(c.building_id == "west_wall" for c in blocked_cands)
