"""Discrete 16-beam codebook and Sionna RT array steering evaluation."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Sequence, Tuple

import numpy as np


@dataclass
class BeamEntry:
    beam_id: int
    label: str
    azimuth_deg: float
    zenith_deg: float
    steering_vector: np.ndarray  # shape (num_tx_ant,), complex128, unit norm


class BeamCodebook:
    """2D planar-array DFT/steered beamforming codebook matching Sionna RT PlanarArray."""

    def __init__(
        self,
        num_rows: int = 4,
        num_cols: int = 4,
        vertical_spacing_lam: float = 0.5,
        horizontal_spacing_lam: float = 0.5,
        num_azimuth_beams: int = 8,
        num_elevation_beams: int = 2,
        azimuth_span_deg: Sequence[float] = (-70.0, 70.0),
        zenith_angles_deg: Sequence[float] = (84.0, 96.0),
        antenna_positions_wavelengths: np.ndarray | None = None,
    ) -> None:
        self.num_rows = num_rows
        self.num_cols = num_cols
        self.num_antennas = num_rows * num_cols

        if antenna_positions_wavelengths is not None:
            pos_lam = np.asarray(antenna_positions_wavelengths, dtype=np.float64)
            if pos_lam.shape == (3, self.num_antennas):
                pos_lam = pos_lam.T
        else:
            # Match Sionna RT PlanarArray ordering: y-z plane, column-first from top-left (+z) to bottom-right (-z)
            y_coords = (np.arange(num_cols) - (num_cols - 1) / 2.0) * horizontal_spacing_lam
            z_coords = ((num_rows - 1) / 2.0 - np.arange(num_rows)) * vertical_spacing_lam
            pts = []
            for y in y_coords:
                for z in z_coords:
                    pts.append([0.0, y, z])
            pos_lam = np.asarray(pts, dtype=np.float64)

        self.positions_wavelengths = pos_lam  # shape (N_ant, 3)

        az_grid = np.linspace(float(azimuth_span_deg[0]), float(azimuth_span_deg[1]), num_azimuth_beams)
        if len(zenith_angles_deg) == num_elevation_beams:
            el_grid = np.asarray(zenith_angles_deg, dtype=float)
        else:
            el_grid = np.linspace(82.0, 98.0, num_elevation_beams)

        self.beams: List[BeamEntry] = []
        beam_id = 0
        for el_deg in el_grid:
            theta = np.deg2rad(el_deg)
            for az_deg in az_grid:
                phi = np.deg2rad(az_deg)
                u_hat = np.array(
                    [
                        np.sin(theta) * np.cos(phi),
                        np.sin(theta) * np.sin(phi),
                        np.cos(theta),
                    ],
                    dtype=np.float64,
                )
                # Phase convention verified against Sionna RT 2.2.1 PlanarArray
                phases = 2.0 * np.pi * (self.positions_wavelengths @ u_hat)
                w = np.exp(1j * phases) / np.sqrt(self.num_antennas)
                self.beams.append(
                    BeamEntry(
                        beam_id=beam_id,
                        label=f"B{beam_id:02d}(az={az_deg:+.0f}°,el={90.0-el_deg:+.0f}°)",
                        azimuth_deg=float(az_deg),
                        zenith_deg=float(el_deg),
                        steering_vector=w,
                    )
                )
                beam_id += 1

        self.W = np.vstack([b.steering_vector for b in self.beams])  # shape (num_beams, num_ant)

    @property
    def num_beams(self) -> int:
        return len(self.beams)

    def evaluate_cfr(self, cfr_ant_subcarriers: np.ndarray) -> np.ndarray:
        """Compute wideband mean channel gain per beam from antenna-resolved CFR.

        Args:
            cfr_ant_subcarriers: Complex array of shape (num_tx_ant, num_subcarriers)

        Returns:
            Real array of shape (num_beams,) containing mean |w^H H(f)|^2 across subcarriers.
        """
        # H_beam[b, f] = sum_n conj(W[b, n]) * H[n, f]
        h_beam = np.conj(self.W) @ cfr_ant_subcarriers  # (num_beams, num_subcarriers)
        return np.mean(np.abs(h_beam) ** 2, axis=1)

    def evaluate_cir_incoherent(self, cir_ant_paths: np.ndarray) -> np.ndarray:
        """Compute incoherent sum of beamformed path powers sum_p |w^H a_p|^2.

        Args:
            cir_ant_paths: Complex array of shape (num_tx_ant, num_paths)
        """
        if cir_ant_paths.shape[1] == 0:
            return np.zeros(self.num_beams, dtype=np.float64)
        a_beam = np.conj(self.W) @ cir_ant_paths  # (num_beams, num_paths)
        return np.sum(np.abs(a_beam) ** 2, axis=1)

    def to_metadata(self) -> List[Dict[str, float | int | str]]:
        return [
            {
                "beam_id": b.beam_id,
                "label": b.label,
                "azimuth_deg": b.azimuth_deg,
                "zenith_deg": b.zenith_deg,
                "elevation_deg": round(90.0 - b.zenith_deg, 2),
            }
            for b in self.beams
        ]
