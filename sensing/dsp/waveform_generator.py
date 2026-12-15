"""OFDM ISAC sensing waveform generator and physical parameter validation."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict

import numpy as np

from sensing.config import C_LIGHT, SensingWaveformConfig


@dataclass
class OfdmWaveformFrame:
    """Transmitted OFDM sensing resource grid X[k, m] and frequency axis."""

    subcarrier_offsets_hz: np.ndarray  # shape (N_sc,)
    pulse_times_s: np.ndarray          # shape (M,)
    tx_symbols: np.ndarray             # shape (N_sc, M), complex64, unit mean power |X|^2 = 1
    tx_power_total_w: float
    tx_power_per_subcarrier_w: float
    occupied_bandwidth_hz: float


class OfdmWaveformGenerator:
    """Generates unit-power deterministic QPSK OFDM pilot grids for monostatic ISAC."""

    def __init__(self, config: SensingWaveformConfig, tx_power_dbm: float = 30.0, seed: int = 42) -> None:
        self.config = config
        self.tx_power_dbm = float(tx_power_dbm)
        self.seed = int(seed)
        self.validate_parameters()

    def validate_parameters(self) -> Dict[str, float]:
        """Validate sampling, occupied bandwidth, range, and velocity ambiguity bounds."""
        wf = self.config
        occupied_bw = wf.num_subcarriers * wf.subcarrier_spacing_hz
        if occupied_bw > wf.bandwidth_hz * 1.05:
            raise ValueError(
                f"Occupied bandwidth {occupied_bw/1e6:.2f} MHz exceeds configured bandwidth {wf.bandwidth_hz/1e6:.2f} MHz."
            )
        if wf.pri_s <= (1.0 / wf.subcarrier_spacing_hz):
            raise ValueError("PRI must exceed useful OFDM symbol duration 1/delta_f.")

        return {
            "occupied_bandwidth_hz": occupied_bw,
            "useful_symbol_duration_s": 1.0 / wf.subcarrier_spacing_hz,
            "min_nyquist_fs_hz": occupied_bw,
            "range_resolution_m": wf.range_resolution_m,
            "unambiguous_range_m": wf.unambiguous_range_m,
            "velocity_resolution_mps": wf.velocity_resolution_mps,
            "unambiguous_velocity_mps": wf.unambiguous_velocity_mps,
            "cpi_duration_s": wf.cpi_duration_s,
        }

    def generate(self, frame_seed_offset: int = 0) -> OfdmWaveformFrame:
        """Create deterministic unit-power QPSK OFDM symbol grid X[k, m] of shape (N_sc, M)."""
        wf = self.config
        rng = np.random.default_rng(self.seed + int(frame_seed_offset))
        n_sc = int(wf.num_subcarriers)
        m_pulses = int(wf.num_pulses)

        # Centered baseband subcarrier offsets f_k in [-B/2, +B/2)
        subcarrier_offsets = (np.arange(n_sc, dtype=np.float64) - (n_sc / 2.0)) * wf.subcarrier_spacing_hz
        pulse_times = np.arange(m_pulses, dtype=np.float64) * wf.pri_s

        # Unit-power QPSK constellation: {(±1 ± j)/sqrt(2)}
        bits_i = rng.integers(0, 2, size=(n_sc, m_pulses)) * 2 - 1
        bits_q = rng.integers(0, 2, size=(n_sc, m_pulses)) * 2 - 1
        tx_sym = ((bits_i + 1j * bits_q) / np.sqrt(2.0)).astype(np.complex64)

        tx_power_w = 10.0 ** ((self.tx_power_dbm - 30.0) / 10.0)
        tx_power_sc_w = tx_power_w / float(n_sc)

        return OfdmWaveformFrame(
            subcarrier_offsets_hz=subcarrier_offsets,
            pulse_times_s=pulse_times,
            tx_symbols=tx_sym,
            tx_power_total_w=tx_power_w,
            tx_power_per_subcarrier_w=tx_power_sc_w,
            occupied_bandwidth_hz=float(n_sc * wf.subcarrier_spacing_hz),
        )
