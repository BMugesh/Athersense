"""2D Angle-of-Arrival (Bartlett & Sub-Aperture Smoothed 2D MUSIC) for rotated Sionna PlanarArray."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Sequence, Tuple

import numpy as np

from sensing.config import C_LIGHT


@dataclass
class AoaEstimate:
    theta_deg: float
    phi_deg: float
    elevation_deg: float
    spectrum_peak_ratio: float
    method: str
    spectrum_2d: Optional[np.ndarray] = None


def build_sionna_4x4_world_positions_wavelengths(
    sensor_pos: Sequence[float] = (8.5, 21.0, 27.0),
    look_at_pos: Sequence[float] = (26.0, 75.0, 10.0),
    num_rows: int = 4,
    num_cols: int = 4,
    spacing_lam: float = 0.5,
) -> np.ndarray:
    """Compute exact 3D antenna element coordinates (in wavelengths) matching Sionna RT PlanarArray + look_at.

    Verified against Sionna RT 2.2.1 CIR phases (cosine similarity = 1.000000).
    """
    # Local PlanarArray coordinates (y-z plane, column-first from top-left +z to bottom-right -z)
    y_coords = (np.arange(num_cols) - (num_cols - 1) / 2.0) * spacing_lam
    z_coords = ((num_rows - 1) / 2.0 - np.arange(num_rows)) * spacing_lam
    pts = []
    for y in y_coords:
        for z in z_coords:
            pts.append([0.0, y, z])
    pos_local = np.asarray(pts, dtype=np.float64)  # (16, 3)

    # Sionna look_at orientation: local +x points along target - sensor, roll=0
    d = np.asarray(look_at_pos, dtype=np.float64) - np.asarray(sensor_pos, dtype=np.float64)
    d_norm = np.linalg.norm(d)
    if d_norm < 1e-9:
        return pos_local
    d_hat = d / d_norm
    alpha = np.arctan2(d_hat[1], d_hat[0])
    beta = -np.arcsin(np.clip(d_hat[2], -1.0, 1.0))  # elevation pitch

    # Rotation matrix R_z(alpha) @ R_y(beta) (matches rt.rotation_matrix([alpha, beta, 0]))
    ca, sa = np.cos(alpha), np.sin(alpha)
    cb, sb = np.cos(beta), np.sin(beta)
    rz = np.array([[ca, -sa, 0.0], [sa, ca, 0.0], [0.0, 0.0, 1.0]])
    ry = np.array([[cb, 0.0, sb], [0.0, 1.0, 0.0], [-sb, 0.0, cb]])
    r_mat = rz @ ry
    return pos_local @ r_mat.T


class ArrayAoaEstimator:
    """2D AoA estimator (Bartlett baseline & 2D spatial-smoothed MUSIC) in Munich world frame."""

    def __init__(
        self,
        ant_positions_wavelengths: np.ndarray,
        phi_grid_deg: np.ndarray | None = None,
        theta_grid_deg: np.ndarray | None = None,
        num_rows: int = 4,
        num_cols: int = 4,
    ) -> None:
        self.pos_lam = np.asarray(ant_positions_wavelengths, dtype=np.float64)  # (16, 3)
        self.num_rows = num_rows
        self.num_cols = num_cols

        # Default Munich surveillance angular grid (covers forward hemisphere around look_at)
        self.phi_grid_deg = phi_grid_deg if phi_grid_deg is not None else np.linspace(-20.0, 160.0, 91)
        self.theta_grid_deg = theta_grid_deg if theta_grid_deg is not None else np.linspace(65.0, 135.0, 36)

        # Precompute unit direction vectors & steering dictionary (N_grid, 16)
        ph_rad = np.deg2rad(self.phi_grid_deg)
        th_rad = np.deg2rad(self.theta_grid_deg)
        th_m, ph_m = np.meshgrid(th_rad, ph_rad, indexing="ij")  # (N_th, N_ph)
        u_grid = np.stack(
            [np.sin(th_m) * np.cos(ph_m), np.sin(th_m) * np.sin(ph_m), np.cos(th_m)],
            axis=-1,
        ).reshape(-1, 3)  # (N_grid, 3)

        phases = 2.0 * np.pi * (u_grid @ self.pos_lam.T)  # (N_grid, 16)
        # Positive phase convention verified against Sionna RT 2.2.1
        self.A_dict = (np.exp(1j * phases) / np.sqrt(self.pos_lam.shape[0])).astype(np.complex128)
        self.n_th = len(self.theta_grid_deg)
        self.n_ph = len(self.phi_grid_deg)

    def get_coarse_beam_matrix(self, num_phi: int = 9, num_theta: int = 4) -> np.ndarray:
        """Return a compact unit-norm beamformer dictionary (B, 16) for coherent beamspace RD detection."""
        phis = np.deg2rad(np.linspace(self.phi_grid_deg[0] + 10.0, self.phi_grid_deg[-1] - 10.0, num_phi))
        thetas = np.deg2rad(np.linspace(self.theta_grid_deg[0] + 5.0, self.theta_grid_deg[-1] - 5.0, num_theta))
        th_m, ph_m = np.meshgrid(thetas, phis, indexing="ij")
        u = np.stack([np.sin(th_m) * np.cos(ph_m), np.sin(th_m) * np.sin(ph_m), np.cos(th_m)], axis=-1).reshape(-1, 3)
        phases = 2.0 * np.pi * (u @ self.pos_lam.T)
        return (np.exp(1j * phases) / np.sqrt(self.pos_lam.shape[0])).astype(np.complex64)

    def estimate_bartlett(self, snapshot: np.ndarray, return_spectrum: bool = False) -> AoaEstimate:
        """Estimate (theta_deg, phi_deg) via 2D Bartlett conventional beamformer on a single snapshot."""
        z = np.asarray(snapshot, dtype=np.complex128)
        norm_z = np.linalg.norm(z)
        if norm_z < 1e-18:
            return AoaEstimate(90.0, 70.0, 0.0, 1.0, "bartlett")
        z = z / norm_z

        spec = np.abs(np.conj(self.A_dict) @ z) ** 2
        spec_2d = spec.reshape(self.n_th, self.n_ph)
        it, ip = np.unravel_index(int(np.argmax(spec_2d)), spec_2d.shape)
        peak_ratio = float(spec_2d[it, ip] / max(float(np.median(spec_2d)), 1e-12))

        th = float(self.theta_grid_deg[it])
        ph = float(self.phi_grid_deg[ip])
        return AoaEstimate(
            theta_deg=th,
            phi_deg=ph,
            elevation_deg=90.0 - th,
            spectrum_peak_ratio=peak_ratio,
            method="bartlett",
            spectrum_2d=spec_2d if return_spectrum else None,
        )

    def estimate_music_2d(
        self,
        snapshot: np.ndarray,
        num_sources: int = 1,
        subarray_size: Tuple[int, int] = (3, 3),
        return_spectrum: bool = False,
    ) -> AoaEstimate:
        """2D Forward-Backward Spatial-Smoothed MUSIC on a 4x4 planar array snapshot.

        Because a single Range-Doppler detection cell provides a rank-1 snapshot (16,),
        2D spatial smoothing across overlapping 3x3 sub-arrays (4 sub-arrays x 2 FB = rank up to 8)
        restores covariance rank for subspace orthogonality.
        """
        z = np.asarray(snapshot, dtype=np.complex128)
        if np.linalg.norm(z) < 1e-18:
            return AoaEstimate(90.0, 70.0, 0.0, 1.0, "music_2d")

        # Reshape into (col, row) matching Sionna column-first PlanarArray ordering
        z_grid = z.reshape(self.num_cols, self.num_rows)
        sr, sc = subarray_size
        n_sub_c = self.num_cols - sc + 1
        n_sub_r = self.num_rows - sr + 1
        sub_dim = sr * sc

        r_ss = np.zeros((sub_dim, sub_dim), dtype=np.complex128)
        j_mat = np.eye(sub_dim, dtype=np.complex128)[::-1]
        count = 0
        for c0 in range(n_sub_c):
            for r0 in range(n_sub_r):
                sub_v = z_grid[c0 : c0 + sc, r0 : r0 + sr].reshape(-1, 1)
                r_sub = sub_v @ sub_v.conj().T
                # Forward-backward averaging
                r_fb = 0.5 * (r_sub + j_mat @ np.conj(r_sub) @ j_mat)
                r_ss += r_fb
                count += 1
        r_ss /= max(count, 1)

        eigvals, eigvecs = np.linalg.eigh(r_ss)
        # eigh returns ascending eigenvalues; noise subspace = first (sub_dim - num_sources)
        k_sig = min(max(1, num_sources), sub_dim - 1)
        u_noise = eigvecs[:, : sub_dim - k_sig]
        proj_n = u_noise @ u_noise.conj().T

        # Sub-array positions (first 3x3 block in column-first order)
        sub_indices = [c * self.num_rows + r for c in range(sc) for r in range(sr)]
        pos_sub = self.pos_lam[sub_indices]  # (sub_dim, 3)

        ph_rad = np.deg2rad(self.phi_grid_deg)
        th_rad = np.deg2rad(self.theta_grid_deg)
        th_m, ph_m = np.meshgrid(th_rad, ph_rad, indexing="ij")
        u_grid = np.stack([np.sin(th_m) * np.cos(ph_m), np.sin(th_m) * np.sin(ph_m), np.cos(th_m)], axis=-1).reshape(-1, 3)
        a_sub = (np.exp(1j * 2.0 * np.pi * (u_grid @ pos_sub.T)) / np.sqrt(sub_dim)).astype(np.complex128)  # (N_grid, sub_dim)

        # MUSIC pseudo-spectrum: 1 / (a^H U_n U_n^H a)
        denom = np.real(np.sum(np.conj(a_sub) * (a_sub @ proj_n.T), axis=1))
        spec = 1.0 / np.maximum(denom, 1e-12)
        spec_2d = spec.reshape(self.n_th, self.n_ph)
        it, ip = np.unravel_index(int(np.argmax(spec_2d)), spec_2d.shape)
        peak_ratio = float(spec_2d[it, ip] / max(float(np.median(spec_2d)), 1e-12))

        th = float(self.theta_grid_deg[it])
        ph = float(self.phi_grid_deg[ip])
        return AoaEstimate(
            theta_deg=th,
            phi_deg=ph,
            elevation_deg=90.0 - th,
            spectrum_peak_ratio=peak_ratio,
            method="music_2d",
            spectrum_2d=spec_2d if return_spectrum else None,
        )
