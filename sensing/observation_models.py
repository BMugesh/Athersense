"""Structured observation data models separating physical observables from ground truth.

CRITICAL DISTINCTION:
  - `SensingPathRecord` & `SensingFrameObservation` store simulated physical radar
    propagation observables returned by Sionna RT (`RCSSolver` / `PathSolver`).
  - `provenance_target_id` (from `Paths.objects`) is simulator metadata only and
    MUST NOT be treated as a radar detection or target-association output.
  - Actual detection, localization, and tracking will be implemented in Phase 8.2.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

import numpy as np


@dataclass
class SensingPathRecord:
    """Physical observables for a single simulated radar propagation path."""

    path_index: int
    delay_s: float
    doppler_hz: float
    theta_r_deg: float
    phi_r_deg: float
    theta_t_deg: float
    phi_t_deg: float
    interaction_chain: List[int]
    iso_complex_coeff: complex
    total_ant_power: float
    # Simulator provenance only (None if unmapped or multiple sensing bounces)
    provenance_target_id: Optional[str] = None


@dataclass
class SensingFrameObservation:
    """Compact per-frame physical sensing observation (no full 16x16x256x416 tensor saved)."""

    frame_id: int
    timestamp_s: float
    sensing_node_id: str
    sensing_node_pos: List[float]
    carrier_frequency_hz: float
    num_tx_ant: int
    num_rx_ant: int
    num_valid_paths: int
    paths: List[SensingPathRecord]
    # Compact antenna-resolved CIR coefficients: shape (num_rx_ant, num_tx_ant, num_valid_paths)
    cir_ant_coeffs: np.ndarray
    path_delays_s: np.ndarray
    path_dopplers_hz: np.ndarray
    path_theta_r_deg: np.ndarray
    path_phi_r_deg: np.ndarray
    # Cached static clutter summary (PathSolver background bounces)
    clutter_path_count: int = 0
    clutter_delays_s: Optional[np.ndarray] = None
    clutter_cir_ant_coeffs: Optional[np.ndarray] = None
    target_models_metadata: Dict[str, str] = field(default_factory=dict)
    solver_elapsed_s: float = 0.0

    def synthesize_frame_cfr(
        self,
        subcarrier_frequencies_hz: np.ndarray,
        tx_weights: Optional[np.ndarray] = None,
        include_clutter: bool = False,
    ) -> np.ndarray:
        """Synthesize frequency-domain response H(f) on-demand for one frame.

        Args:
            subcarrier_frequencies_hz: Baseband subcarrier offsets (N_sc,).
            tx_weights: Optional unit-norm TX beamformer (num_tx_ant,). If provided,
                collapses TX dimension to produce (num_rx_ant, N_sc) for memory efficiency.
            include_clutter: If True and clutter CIR is attached, adds static clutter CFR.

        Returns:
            Complex64 array of shape (num_rx_ant, N_sc) if `tx_weights` is given,
            else (num_rx_ant, num_tx_ant, N_sc).
        """
        freqs = np.asarray(subcarrier_frequencies_hz, dtype=np.float64)
        n_sc = len(freqs)

        if self.num_valid_paths == 0:
            if tx_weights is not None:
                h_out = np.zeros((self.num_rx_ant, n_sc), dtype=np.complex64)
            else:
                h_out = np.zeros((self.num_rx_ant, self.num_tx_ant, n_sc), dtype=np.complex64)
        else:
            # phase[p, f] = exp(-j * 2 * pi * f * tau_p)
            phase = np.exp(-1j * 2.0 * np.pi * self.path_delays_s[:, None] * freqs[None, :])
            if tx_weights is not None:
                w = np.asarray(tx_weights, dtype=np.complex128)
                # a_tx_bf: (num_rx_ant, P)
                a_bf = np.einsum("t,rtp->rp", np.conj(w), self.cir_ant_coeffs)
                h_out = (a_bf @ phase).astype(np.complex64)
            else:
                h_out = np.einsum("rtp,pf->rtf", self.cir_ant_coeffs, phase).astype(np.complex64)

        if include_clutter and self.clutter_cir_ant_coeffs is not None and self.clutter_delays_s is not None and len(self.clutter_delays_s) > 0:
            c_phase = np.exp(-1j * 2.0 * np.pi * self.clutter_delays_s[:, None] * freqs[None, :])
            if tx_weights is not None:
                w = np.asarray(tx_weights, dtype=np.complex128)
                c_bf = np.einsum("t,rtp->rp", np.conj(w), self.clutter_cir_ant_coeffs)
                h_out = h_out + (c_bf @ c_phase).astype(np.complex64)
            else:
                h_out = h_out + np.einsum("rtp,pf->rtf", self.clutter_cir_ant_coeffs, c_phase).astype(np.complex64)

        return h_out
