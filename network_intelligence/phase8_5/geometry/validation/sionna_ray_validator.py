"""Stage C Cross-Validation: Refined Pure-NumPy Geometry vs Live Sionna/Mitsuba 3D Rays."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import mitsuba as mi
import numpy as np

from network_intelligence.phase8_5.geometry import (
    GeometricVisibilityKernel,
    MunichFacadeModel,
    MultiPrismBuildingModel,
    VisibilityStatus,
)
from simulation.scene_utils import load_munich_scene
from simulation.simulation_config import PROJECT_ROOT, load_config

DEFAULT_OUT_DIR = PROJECT_ROOT / "simulation" / "outputs" / "phase8_5_2" / "geometry"


def _build_validation_ray_matrix() -> List[Dict[str, Any]]:
    """Deterministic documented validation ray matrix spanning all 10 Stage C topologies."""
    cfg = load_config()
    p_gnb = list(cfg.primary_gnb.position)   # [8.5, 21.0, 27.0]
    b_gnb = list(cfg.backup_gnbs[0].position) # [-45.0, 105.0, 28.0]

    rays: List[Dict[str, Any]] = [
        # 1. Primary gNB inside simplified outer convex hull on wing roof -> clear LoS northwards
        {"id": "c01_primary_courtyard_f1", "category": "primary_gnb_courtyard", "building_focus": "Neues_Rathaus", "p0": p_gnb, "p1": [9.75, 73.5, 10.0]},
        {"id": "c01_primary_courtyard_f16", "category": "primary_gnb_courtyard", "building_focus": "Neues_Rathaus", "p0": p_gnb, "p1": [-26.25, 65.5, 10.0]},
        {"id": "c01_primary_courtyard_east", "category": "primary_gnb_courtyard", "building_focus": "Neues_Rathaus", "p0": p_gnb, "p1": [45.0, 50.0, 28.0]},
        # 2. Clear outdoor LoS (primary & backup)
        {"id": "c02_outdoor_los_primary", "category": "clear_outdoor_los", "building_focus": "none", "p0": p_gnb, "p1": [22.0, 42.0, 22.0]},
        {"id": "c02_outdoor_los_backup", "category": "clear_outdoor_los", "building_focus": "none", "p0": b_gnb, "p1": [-20.0, 72.0, 22.0]},
        # 3. Drone behind building (blockage NLoS)
        {"id": "c03_behind_bldg_primary", "category": "behind_building_nlos", "building_focus": "Neues_Rathaus", "p0": p_gnb, "p1": [-35.0, -45.0, 10.0]},
        {"id": "c03_behind_bldg_backup", "category": "behind_building_nlos", "building_focus": "Marienplatz_block", "p0": b_gnb, "p1": [60.0, 10.0, 10.0]},
        # 4. Drone near building edge
        {"id": "c04_near_edge_low", "category": "building_edge", "building_focus": "Neues_Rathaus", "p0": p_gnb, "p1": [-50.0, 75.0, 14.0]},
        {"id": "c04_near_edge_high", "category": "building_edge", "building_focus": "Neues_Rathaus", "p0": p_gnb, "p1": [82.0, 35.0, 22.0]},
        # 5. Drone above roof (clears lower wings & towers)
        {"id": "c05_above_roof_wing", "category": "above_roof", "building_focus": "Neues_Rathaus", "p0": p_gnb, "p1": [-25.0, -30.0, 36.0]},
        {"id": "c05_above_tower_88m", "category": "above_roof", "building_focus": "Neues_Rathaus", "p0": p_gnb, "p1": [10.0, -60.0, 92.0]},
        # 6. Drone inside courtyard / low courtyard pocket
        {"id": "c06_inside_courtyard_low", "category": "inside_courtyard", "building_focus": "Neues_Rathaus", "p0": p_gnb, "p1": [25.0, -15.0, 8.0]},
        {"id": "c06_inside_courtyard_mid", "category": "inside_courtyard", "building_focus": "Neues_Rathaus", "p0": b_gnb, "p1": [25.0, -15.0, 12.0]},
        # 7. Drone near courtyard opening / street canyon entrance
        {"id": "c07_courtyard_opening_a", "category": "courtyard_opening", "building_focus": "Neues_Rathaus", "p0": p_gnb, "p1": [12.0, 38.0, 24.0]},
        {"id": "c07_courtyard_opening_b", "category": "courtyard_opening", "building_focus": "Neues_Rathaus", "p0": b_gnb, "p1": [12.0, 38.0, 24.0]},
        # 8. Grazing ray over rooftop parapet / facade wall
        {"id": "c08_grazing_rathaus_26m", "category": "grazing_ray", "building_focus": "Neues_Rathaus", "p0": p_gnb, "p1": [55.0, -10.0, 27.0]},
        {"id": "c08_grazing_backup_corridor", "category": "grazing_ray", "building_focus": "northern_block", "p0": b_gnb, "p1": [15.0, 105.0, 28.0]},
        # 9. Two-building obstruction (distant cross-city low-altitude rays)
        {"id": "c09_multi_bldg_south", "category": "two_building_obstruction", "building_focus": "city_core", "p0": b_gnb, "p1": [80.0, -80.0, 8.0]},
        {"id": "c09_multi_bldg_east", "category": "two_building_obstruction", "building_focus": "city_core", "p0": [-90.0, 10.0, 10.0], "p1": [110.0, 40.0, 10.0]},
        # 10. Second independent complex topology (Heilig_Geist / Frauenkirche area)
        {"id": "c10_heilig_geist_direct", "category": "complex_second_building", "building_focus": "Heilig_Geist", "p0": [95.0, -65.0, 22.0], "p1": [135.0, -95.0, 22.0]},
        {"id": "c10_heilig_geist_roof_clear", "category": "complex_second_building", "building_focus": "Heilig_Geist", "p0": [95.0, -65.0, 55.0], "p1": [135.0, -95.0, 55.0]},
        {"id": "c10_frauenkirche_low", "category": "complex_second_building", "building_focus": "Frauenkirche", "p0": [-120.0, -10.0, 18.0], "p1": [-40.0, 25.0, 18.0]},
    ]

    # Position and height sensitivity checks around primary corridor & edge
    for idx, dz in enumerate((-4.0, 0.0, +4.0, +10.0)):
        rays.append({
            "id": f"sens_height_{idx}",
            "category": "height_sensitivity",
            "building_focus": "Neues_Rathaus",
            "p0": p_gnb,
            "p1": [15.0, -25.0, 18.0 + dz],
        })
    for idx, dx in enumerate((-2.0, 0.0, +2.0)):
        rays.append({
            "id": f"sens_pos_{idx}",
            "category": "position_sensitivity",
            "building_focus": "Neues_Rathaus",
            "p0": p_gnb,
            "p1": [-18.0 + dx, 57.0, 15.0],
        })
    return rays


def _mitsuba_los(mi_scene: Any, p0: List[float], p1: List[float]) -> bool:
    a = np.asarray(p0, dtype=float)
    b = np.asarray(p1, dtype=float)
    d = b - a
    dist = float(np.linalg.norm(d))
    if dist < 1e-6:
        return True
    dir_u = d / dist
    o = mi.Point3f([float(a[0])], [float(a[1])], [float(a[2])])
    v = mi.Vector3f([float(dir_u[0])], [float(dir_u[1])], [float(dir_u[2])])
    si = mi_scene.ray_intersect(mi.Ray3f(o, v))
    t_val = float(np.asarray(si.t.numpy())[0])
    hit = bool(np.asarray(si.is_valid().numpy())[0]) and (0.05 < t_val < dist - 0.05)
    return not hit


def _score_predictions(rows: List[Dict[str, Any]], key: str) -> Dict[str, Any]:
    tp = tn = fp_los = fn_nlos = unk = 0
    per_bldg: Dict[str, Dict[str, int]] = {}
    for r in rows:
        gt_los = bool(r["sionna_los"])
        pred = r[key]
        b = str(r["building_focus"])
        st = per_bldg.setdefault(b, {"total": 0, "agree": 0})
        st["total"] += 1
        if pred == "UNKNOWN" or pred == "INVALID_GEOMETRY":
            unk += 1
            continue
        pred_los = pred == "LOS"
        if pred_los == gt_los:
            st["agree"] += 1
            if gt_los:
                tp += 1
            else:
                tn += 1
        elif pred_los and not gt_los:
            fp_los += 1  # False LoS (kernel says LoS, Sionna is NLoS)
        else:
            fn_nlos += 1  # False NLoS (kernel says NLoS, Sionna is LoS)

    n = max(1, len(rows))
    return {
        "total_rays": len(rows),
        "agreement_count": tp + tn,
        "agreement_pct": round(100.0 * (tp + tn) / n, 2),
        "false_los_rate": round(fp_los / n, 4),
        "false_nlos_rate": round(fn_nlos / n, 4),
        "unknown_rate": round(unk / n, 4),
        "confusion_matrix": {
            "true_los": tp,
            "true_nlos": tn,
            "false_los": fp_los,
            "false_nlos": fn_nlos,
            "unknown": unk,
        },
        "per_building": per_bldg,
    }


def run_sionna_geometry_validation(out_dir: Optional[Path] = None) -> Dict[str, Any]:
    target_dir = Path(out_dir) if out_dir else DEFAULT_OUT_DIR
    target_dir.mkdir(parents=True, exist_ok=True)

    scene = load_munich_scene(frequency_hz=28e9, merge_shapes=False)
    mi_scene = scene.mi_scene

    convex_kernel = GeometricVisibilityKernel(MunichFacadeModel.from_munich_json())
    refined_kernel = GeometricVisibilityKernel(MultiPrismBuildingModel.load_refined_munich())

    rays = _build_validation_ray_matrix()
    records: List[Dict[str, Any]] = []
    for item in rays:
        p0, p1 = item["p0"], item["p1"]
        gt_los = _mitsuba_los(mi_scene, p0, p1)
        res_conv = convex_kernel.check_visibility("src", p0, item["id"], p1)
        res_ref = refined_kernel.check_visibility("src", p0, item["id"], p1)
        records.append(
            {
                "id": item["id"],
                "category": item["category"],
                "building_focus": item["building_focus"],
                "p0": p0,
                "p1": p1,
                "sionna_los": gt_los,
                "convex_status": res_conv.status.value,
                "convex_bldg": res_conv.obstructing_building_id,
                "refined_status": res_ref.status.value,
                "refined_bldg": res_ref.obstructing_building_id,
                "refined_component": res_ref.obstructing_component_id,
                "refined_dist_obs_m": res_ref.distance_to_obstruction_m,
            }
        )

    convex_metrics = _score_predictions(records, "convex_status")
    refined_metrics = _score_predictions(records, "refined_status")
    disagreements = [
        r for r in records if (r["refined_status"] == "LOS") != bool(r["sionna_los"])
    ]
    report = {
        "refined_geometry_version": refined_kernel.geometry_version,
        "convex_geometry_version": convex_kernel.geometry_version,
        "convex_baseline_metrics": convex_metrics,
        "refined_geometry_metrics": refined_metrics,
        "primary_courtyard_rays_agree": all(
            (r["refined_status"] == "LOS") == bool(r["sionna_los"])
            for r in records
            if r["category"] == "primary_gnb_courtyard"
        ),
        "remaining_disagreements": disagreements,
        "records": records,
    }
    (target_dir / "sionna_validation_report.json").write_text(
        json.dumps(report, indent=2), encoding="utf-8"
    )
    return report


if __name__ == "__main__":
    rep = run_sionna_geometry_validation()
    print("CONVEX:", json.dumps(rep["convex_baseline_metrics"]))
    print("REFINED:", json.dumps(rep["refined_geometry_metrics"]))
    print("PRIMARY_COURTYARD_OK:", rep["primary_courtyard_rays_agree"])
    if rep["remaining_disagreements"]:
        print("DISAGREEMENTS:", json.dumps(rep["remaining_disagreements"], indent=2))
