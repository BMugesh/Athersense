"""Stage H tests: Concave polygon, courtyard hole, multi-prism, reflection, and Sionna agreement."""

from __future__ import annotations

import json
import math
from pathlib import Path

import pytest

from network_intelligence.phase8_5.geometry import (
    ConcaveComponentPrism,
    GeometricVisibilityKernel,
    MultiPrismBuildingModel,
    ReflectionKernel,
    VisibilityStatus,
)
from simulation.simulation_config import PROJECT_ROOT


def _courtyard_and_lwing_model() -> MultiPrismBuildingModel:
    # Building A: Hollow rectangular block around origin [-20..20] x [-20..20] with 12x12 courtyard hole,
    # outer walls z=[0..25], plus a taller tower wing attached on the south edge ([-20..20] x [-28..-20], z=[0..55])
    # Building B: Separate L-shaped concave wing at [35..65] x [-15..25] with height 20m
    return MultiPrismBuildingModel.from_buildings_dicts(
        [
            {
                "id": "bldg_courtyard",
                "components": [
                    {
                        "component_id": "main_hollow",
                        "outer_polygon": [[-20.0, -20.0], [20.0, -20.0], [20.0, 20.0], [-20.0, 20.0]],
                        "holes": [[[-8.0, -8.0], [8.0, -8.0], [8.0, 8.0], [-8.0, 8.0]]],
                        "min_z": 0.0,
                        "max_z": 25.0,
                    },
                    {
                        "component_id": "south_tower",
                        "outer_polygon": [[-20.0, -28.0], [20.0, -28.0], [20.0, -20.0], [-20.0, -20.0]],
                        "holes": [],
                        "min_z": 0.0,
                        "max_z": 55.0,
                    },
                ],
            },
            {
                "id": "bldg_l_shape",
                "outer_polygon": [
                    [35.0, -15.0],
                    [65.0, -15.0],
                    [65.0, -5.0],
                    [45.0, -5.0],
                    [45.0, 25.0],
                    [35.0, 25.0],
                ],
                "min_z": 0.0,
                "max_z": 20.0,
            },
        ],
        geometry_version="stage_8_5_2_concave_fixture",
    )


def test_courtyard_hole_concave_notch_roof_and_multi_component_visibility():
    model = _courtyard_and_lwing_model()
    vis = GeometricVisibilityKernel(model)

    # 1. Inside courtyard hole radiating vertically upward (z=10 -> z=60) MUST be LOS!
    r_hole_up = vis.check_visibility("gnb", (0.0, 0.0, 10.0), "uav_up", (0.0, 0.0, 60.0))
    assert r_hole_up.status == VisibilityStatus.LOS

    # 2. Vertical / sloped ray inside courtyard opening clearing 25m parapet wall -> LOS
    r_hole_out = vis.check_visibility("gnb", (0.0, 0.0, 27.0), "uav_n", (0.0, 40.0, 27.0))
    assert r_hole_out.status == VisibilityStatus.LOS

    # 3. Ray from courtyard crossing horizontal solid wall at z=12m -> NLOS
    r_hole_wall = vis.check_visibility("gnb", (0.0, 0.0, 12.0), "uav_e", (30.0, 0.0, 12.0))
    assert r_hole_wall.status == VisibilityStatus.NLOS
    assert r_hole_wall.obstructing_building_id == "bldg_courtyard"
    assert r_hole_wall.obstructing_component_id == "main_hollow"

    # 4. Ray over main_hollow roof (z=30m) hits south_tower (max_z=55m) -> distinguishes component!
    r_tower = vis.check_visibility("gnb", (0.0, 0.0, 30.0), "uav_s", (0.0, -40.0, 30.0))
    assert r_tower.status == VisibilityStatus.NLOS
    assert r_tower.obstructing_component_id == "south_tower"

    # 5. Concave L-shape notch at [55, 10] is OPEN air (would be falsely blocked by a convex hull!)
    r_notch = vis.check_visibility("uav_a", (50.0, 0.0, 10.0), "uav_b", (60.0, 20.0, 10.0))
    assert r_notch.status == VisibilityStatus.LOS

    # 6. Ray through stem of L-shape -> NLOS
    r_stem = vis.check_visibility("uav_c", (30.0, 10.0, 10.0), "uav_d", (50.0, 10.0, 10.0))
    assert r_stem.status == VisibilityStatus.NLOS
    assert r_stem.obstructing_building_id == "bldg_l_shape"

    # 7. Grazing corner touching edge with small chord flags GRAZING
    r_graze = vis.check_visibility("g1", (34.9, 25.05, 10.0), "g2", (35.1, 24.85, 10.0))
    assert r_graze.status == VisibilityStatus.NLOS
    assert r_graze.quality == "GRAZING"

    # 8. Two-building crossing checks nearest obstruction
    r_multi = vis.check_visibility("m1", (0.0, 0.0, 10.0), "m2", (70.0, 0.0, 10.0))
    assert r_multi.status == VisibilityStatus.NLOS
    assert r_multi.obstructing_building_id == "bldg_courtyard"


def test_concave_inner_hole_reflections_and_invalid_geometry():
    model = _courtyard_and_lwing_model()
    vis = GeometricVisibilityKernel(model)
    refl = ReflectionKernel(vis, max_facade_range_m=150.0, max_candidates_per_pair=6)

    # First-order reflection inside courtyard or off L-wing outer face
    cands = refl.generate_candidates("tx", (55.0, 5.0, 10.0), "rx", (55.0, 20.0, 10.0))
    assert any(c.building_id == "bldg_l_shape" and c.valid for c in cands)

    # Invalid degenerate ring & inverted heights rejected explicitly
    with pytest.raises(ValueError):
        ConcaveComponentPrism.from_raw(
            building_id="bad",
            component_id="bad0",
            outer_polygon=[[0.0, 0.0], [1.0, 0.0]],
            min_z=0.0,
            max_z=10.0,
        )
    with pytest.raises(ValueError):
        ConcaveComponentPrism.from_raw(
            building_id="bad_z",
            component_id="bad1",
            outer_polygon=[[0.0, 0.0], [10.0, 0.0], [10.0, 10.0]],
            min_z=20.0,
            max_z=10.0,
        )

    # Empty multi-prism returns UNKNOWN explicitly rather than fabricating LOS
    vis_empty = GeometricVisibilityKernel(MultiPrismBuildingModel(components=(), geometry_version="empty"))
    r_unk = vis_empty.check_visibility("a", (0.0, 0.0, 10.0), "b", (10.0, 10.0, 10.0))
    assert r_unk.status == VisibilityStatus.UNKNOWN


def test_refined_munich_geometry_resolves_primary_courtyard_and_meets_validation():
    vis = GeometricVisibilityKernel()  # loads munich_mesh_geometry.npz cleanly
    # Held-out primary gNB [8.5, 21.0, 27.0]: Frame 1 [9.75, 73.5, 10.0] is LOS in Sionna,
    # Frame 16 [-26.25, 65.5, 10.0] is NLOS in Sionna (obstructed at 35.16m by Neues_Rathaus)
    res_f1 = vis.check_visibility("gNB_primary", (8.5, 21.0, 27.0), "UAV_f1", (9.75, 73.5, 10.0))
    res_f16 = vis.check_visibility("gNB_primary", (8.5, 21.0, 27.0), "UAV_f16", (-26.25, 65.5, 10.0))
    assert res_f1.status == VisibilityStatus.LOS
    assert res_f16.status == VisibilityStatus.NLOS
    assert res_f16.obstructing_building_id == "Neues_Rathaus"

    rep_p = PROJECT_ROOT / "simulation" / "outputs" / "phase8_5_2" / "geometry" / "sionna_validation_report.json"
    if rep_p.exists():
        rep = json.loads(rep_p.read_text(encoding="utf-8"))
        assert rep["refined_geometry_metrics"]["agreement_pct"] >= 95.0
        assert rep["primary_courtyard_rays_agree"] is True
