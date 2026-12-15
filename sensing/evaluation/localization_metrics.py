"""Independent localization and Doppler/radial-velocity RMSE metrics."""

from __future__ import annotations

from typing import Any, Dict, List

import numpy as np


def _wrap_deg(err_deg: np.ndarray) -> np.ndarray:
    return (err_deg + 180.0) % 360.0 - 180.0


def compute_localization_metrics(matched_pairs: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Compute Range, Azimuth, Elevation, 3D Position, Doppler, and Radial Velocity RMSEs."""
    if not matched_pairs:
        return {
            "n_matched": 0,
            "range_rmse_m": None,
            "azimuth_rmse_deg": None,
            "elevation_rmse_deg": None,
            "pos_3d_rmse_m": None,
            "pos_3d_mae_m": None,
            "doppler_rmse_hz": None,
            "radial_vel_rmse_mps": None,
        }

    r_err = np.array([m["det"].est_range_m - m["gt"]["gt_range_m"] for m in matched_pairs], dtype=np.float64)
    az_err = _wrap_deg(np.array([m["det"].est_azimuth_phi_deg - m["gt"]["gt_azimuth_phi_deg"] for m in matched_pairs], dtype=np.float64))
    el_err = np.array([m["det"].est_elevation_deg - m["gt"]["gt_elevation_deg"] for m in matched_pairs], dtype=np.float64)
    pos_err = np.array([m["match_dist_m"] for m in matched_pairs], dtype=np.float64)
    dopp_err = np.array([m["det"].est_doppler_hz - m["gt"]["gt_expected_doppler_hz"] for m in matched_pairs], dtype=np.float64)
    vr_err = np.array([m["det"].est_radial_velocity_mps - m["gt"]["gt_radial_vel_mps"] for m in matched_pairs], dtype=np.float64)

    return {
        "n_matched": int(len(matched_pairs)),
        "range_rmse_m": round(float(np.sqrt(np.mean(r_err ** 2))), 4),
        "azimuth_rmse_deg": round(float(np.sqrt(np.mean(az_err ** 2))), 3),
        "elevation_rmse_deg": round(float(np.sqrt(np.mean(el_err ** 2))), 3),
        "pos_3d_rmse_m": round(float(np.sqrt(np.mean(pos_err ** 2))), 4),
        "pos_3d_mae_m": round(float(np.mean(pos_err)), 4),
        "doppler_rmse_hz": round(float(np.sqrt(np.mean(dopp_err ** 2))), 3),
        "radial_vel_rmse_mps": round(float(np.sqrt(np.mean(vr_err ** 2))), 4),
    }
