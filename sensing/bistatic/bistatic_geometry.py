"""Exact bistatic radar geometry, delay, Doppler, ray-ellipsoid inversion, and 4x6 Jacobian."""

from __future__ import annotations

from typing import Optional, Sequence, Tuple

import numpy as np

from sensing.config import C_LIGHT


def compute_bistatic_path_length_and_delay(
    tx_pos: Sequence[float],
    rx_pos: Sequence[float],
    target_pos: Sequence[float],
) -> Tuple[float, float]:
    """Return (bistatic_path_length_m = R_tx + R_rx, bistatic_delay_s = L_bi / c)."""
    p_tx = np.asarray(tx_pos, dtype=np.float64)
    p_rx = np.asarray(rx_pos, dtype=np.float64)
    p_t = np.asarray(target_pos, dtype=np.float64)
    r_tx = float(np.linalg.norm(p_t - p_tx))
    r_rx = float(np.linalg.norm(p_t - p_rx))
    l_bi = r_tx + r_rx
    return l_bi, l_bi / C_LIGHT


def compute_bistatic_doppler(
    tx_pos: Sequence[float],
    rx_pos: Sequence[float],
    target_pos: Sequence[float],
    target_vel: Sequence[float],
    carrier_hz: float = 28.0e9,
) -> Tuple[float, float]:
    """Return (bistatic_range_rate_mps, bistatic_doppler_hz).

    Conventions (verified against Sionna RT 2.2.1 RCSSolver):
      u_tx = (p_t - p_tx) / ||p_t - p_tx||
      u_rx = (p_t - p_rx) / ||p_t - p_rx||
      v_bi = v . (u_tx + u_rx)   [rate of change of bistatic path length R_tx + R_rx]
      f_d_bi = -(f_c / c) * v_bi
    """
    p_tx = np.asarray(tx_pos, dtype=np.float64)
    p_rx = np.asarray(rx_pos, dtype=np.float64)
    p_t = np.asarray(target_pos, dtype=np.float64)
    v = np.asarray(target_vel, dtype=np.float64)

    d_tx = p_t - p_tx
    d_rx = p_t - p_rx
    r_tx = max(float(np.linalg.norm(d_tx)), 1e-9)
    r_rx = max(float(np.linalg.norm(d_rx)), 1e-9)
    u_tx = d_tx / r_tx
    u_rx = d_rx / r_rx

    v_bi = float(np.dot(v, u_tx + u_rx))
    f_d = float(-(carrier_hz / C_LIGHT) * v_bi)
    return v_bi, f_d


def invert_bistatic_ray_ellipsoid(
    tx_pos: Sequence[float],
    rx_pos: Sequence[float],
    bistatic_path_length_m: float,
    theta_rx_deg: float,
    phi_rx_deg: float,
) -> Optional[np.ndarray]:
    """Intersect RX AoA ray u_rx(theta, phi) with direct bistatic ellipsoid R_tx + R_rx = L_bi.

    R_rx = (L_bi^2 - ||b||^2) / (2 * (L_bi - b . u_rx)), where b = p_tx - p_rx.
    Returns None if L_bi <= ||b|| (physically invalid for direct propagation).
    """
    p_tx = np.asarray(tx_pos, dtype=np.float64)
    p_rx = np.asarray(rx_pos, dtype=np.float64)
    b = p_tx - p_rx
    b_norm2 = float(np.dot(b, b))
    b_norm = float(np.sqrt(b_norm2))

    if bistatic_path_length_m <= b_norm + 0.1:
        return None

    th = np.deg2rad(theta_rx_deg)
    ph = np.deg2rad(phi_rx_deg)
    u_rx = np.array([np.sin(th) * np.cos(ph), np.sin(th) * np.sin(ph), np.cos(th)], dtype=np.float64)

    denom = 2.0 * (bistatic_path_length_m - float(np.dot(b, u_rx)))
    if denom <= 1e-6:
        return None

    r_rx = (bistatic_path_length_m ** 2 - b_norm2) / denom
    if r_rx <= 0.5:
        return None
    return p_rx + r_rx * u_rx


def bistatic_h_and_jacobian(
    x: np.ndarray,
    tx_pos: Sequence[float],
    rx_pos: Sequence[float],
) -> Tuple[np.ndarray, np.ndarray]:
    """Compute predicted bistatic measurement [L_bi, theta_rx, phi_rx, v_bi] and 4x6 Jacobian H.

    State x = [x, y, z, vx, vy, vz]^T.
    """
    p_tx = np.asarray(tx_pos, dtype=np.float64)
    p_rx = np.asarray(rx_pos, dtype=np.float64)
    p_t = x[:3]
    v = x[3:]

    r_t = p_t - p_tx
    r_r = p_t - p_rx
    rt_norm = max(float(np.linalg.norm(r_t)), 1e-6)
    rr_norm = max(float(np.linalg.norm(r_r)), 1e-6)
    u_t = r_t / rt_norm
    u_r = r_r / rr_norm

    dx, dy, dz = r_r
    rho2 = max(dx * dx + dy * dy, 1e-8)
    rho = np.sqrt(rho2)
    rr2 = rr_norm * rr_norm
    rt2 = rt_norm * rt_norm

    l_bi = rt_norm + rr_norm
    theta_r = float(np.arccos(np.clip(dz / rr_norm, -1.0, 1.0)))
    phi_r = float(np.arctan2(dy, dx))
    v_bi = float(np.dot(v, u_t + u_r))
    z_pred = np.array([l_bi, theta_r, phi_r, v_bi], dtype=np.float64)

    H = np.zeros((4, 6), dtype=np.float64)
    # d(L_bi)/dp = u_t + u_r
    H[0, :3] = u_t + u_r

    # d(theta_r)/dp
    H[1, 0] = (dx * dz) / (rr2 * rho)
    H[1, 1] = (dy * dz) / (rr2 * rho)
    H[1, 2] = -rho / rr2

    # d(phi_r)/dp
    H[2, 0] = -dy / rho2
    H[2, 1] = dx / rho2

    # d(v_bi)/dp = d(v.u_t)/dp + d(v.u_r)/dp
    du_t_dp = (np.eye(3) - np.outer(u_t, u_t)) / rt_norm
    du_r_dp = (np.eye(3) - np.outer(u_r, u_r)) / rr_norm
    H[3, :3] = v @ (du_t_dp + du_r_dp)
    # d(v_bi)/dv = u_t + u_r
    H[3, 3:] = u_t + u_r
    return z_pred, H
