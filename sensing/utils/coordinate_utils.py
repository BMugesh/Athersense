"""World-frame coordinate, spherical angle, and Doppler geometry utilities.

Conventions (matching Sionna RT 2.2.1 Paths world-frame angles):
  - World frame: Munich scene Cartesian (X=East, Y=North, Z=Up) in meters.
  - Zenith angle `theta_deg` in [0, 180]: angle from +Z axis downward
    (`theta = arccos(dz / R)`). `elevation_deg = 90.0 - theta_deg`.
  - Azimuth angle `phi_deg` in [-180, 180]: angle in X-Y plane from +X toward +Y
    (`phi = atan2(dy, dx)`).
  - Radial velocity `v_r` (m/s): projection of target velocity onto unit vector
    `u_hat = (p_target - p_sensor) / R`.
    `v_r < 0` means approaching the sensing node (positive monostatic Doppler);
    `v_r > 0` means receding (negative monostatic Doppler).
  - Monostatic Doppler shift: `f_d = -2 * f_c * v_r / c`.
"""

from __future__ import annotations

from typing import Sequence, Tuple

import numpy as np

from sensing.config import C_LIGHT


def cartesian_to_spherical(
    sensor_pos: Sequence[float],
    target_pos: Sequence[float],
) -> Tuple[float, float, float]:
    """Convert target position relative to sensor into (range_m, zenith_theta_deg, azimuth_phi_deg)."""
    rel = np.asarray(target_pos, dtype=np.float64) - np.asarray(sensor_pos, dtype=np.float64)
    rng = float(np.linalg.norm(rel))
    if rng < 1e-9:
        return 0.0, 90.0, 0.0
    cos_theta = float(np.clip(rel[2] / rng, -1.0, 1.0))
    theta_deg = float(np.rad2deg(np.arccos(cos_theta)))
    phi_deg = float(np.rad2deg(np.arctan2(rel[1], rel[0])))
    return rng, theta_deg, phi_deg


def spherical_to_cartesian(
    sensor_pos: Sequence[float],
    range_m: float,
    theta_deg: float,
    phi_deg: float,
) -> np.ndarray:
    """Convert (range_m, zenith_theta_deg, azimuth_phi_deg) back to 3D Cartesian world coordinates."""
    th = np.deg2rad(theta_deg)
    ph = np.deg2rad(phi_deg)
    u = np.array(
        [np.sin(th) * np.cos(ph), np.sin(th) * np.sin(ph), np.cos(th)],
        dtype=np.float64,
    )
    return np.asarray(sensor_pos, dtype=np.float64) + float(range_m) * u


def compute_radial_velocity_and_doppler(
    sensor_pos: Sequence[float],
    target_pos: Sequence[float],
    target_vel: Sequence[float],
    carrier_hz: float = 28.0e9,
) -> Tuple[float, float]:
    """Return (radial_velocity_mps, expected_monostatic_doppler_hz)."""
    rel = np.asarray(target_pos, dtype=np.float64) - np.asarray(sensor_pos, dtype=np.float64)
    rng = float(np.linalg.norm(rel))
    if rng < 1e-9:
        return 0.0, 0.0
    u_hat = rel / rng
    v_r = float(np.dot(np.asarray(target_vel, dtype=np.float64), u_hat))
    f_d = float(-2.0 * carrier_hz * v_r / C_LIGHT)
    return v_r, f_d


def velocity_to_heading_rad(vx: float, vy: float, fallback: float = 0.0) -> float:
    """Compute horizontal heading angle in radians from X-Y velocity."""
    if np.hypot(vx, vy) > 1e-4:
        return float(np.arctan2(vy, vx))
    return float(fallback)
