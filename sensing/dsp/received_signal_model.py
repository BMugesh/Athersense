"""Physically calibrated OFDM received-signal synthesizer (echoes, static clutter, SIC, thermal noise)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import numpy as np

from sensing.config import SensingWaveformConfig
from sensing.dsp.waveform_generator import OfdmWaveformFrame
from sensing.observation_models import SensingFrameObservation


@dataclass
class NoiseAndClutterParams:
    """Explicit physical parameters for noise, clutter, and self-interference."""

    include_noise: bool = True
    include_static_clutter: bool = True
    # Self-interference cancellation attenuation applied to direct near-field TX->RX leakage (tau < 15 ns)
    sic_attenuation_db: float = 90.0
    # Additional clutter scaling (0 dB = nominal cached PathSolver clutter)
    clutter_gain_db: float = 0.0
    # Target RCS amplitude scaling in dB (0 dB = nominal TR 38.901 / Sionna RCS)
    target_rcs_offset_db: float = 0.0
    # Optional additive noise figure offset (dB) for stress testing
    noise_figure_offset_db: float = 0.0
    # Optional slow-time phase noise std (rad per pulse)
    phase_noise_std_rad: float = 0.0
    # TX excitation mode: "broad_tx_element" (uniform 360-deg pilot) | "boresight_beam" (16-ant coherent TX)
    tx_mode: str = "broad_tx_element"
    # Optional custom TX weights (16,)
    tx_weights: Optional[np.ndarray] = None


@dataclass
class SynthesizedRadarCube:
    """Noisy calibrated OFDM received grid Y[n_rx, N_sc, M] and zero-forced channel Z[n_rx, N_sc, M]."""

    rx_symbols: np.ndarray           # shape (N_rx, N_sc, M), complex64, units sqrt(W)
    channel_est: np.ndarray          # shape (N_rx, N_sc, M), complex64, dimensionless transfer H_eff
    noise_power_per_re_w: float      # sigma_n^2 per (subcarrier, pulse, rx_ant) in Watts
    tx_power_per_re_w: float         # P_tx / N_sc in Watts
    signal_amp_scale: float          # sqrt(tx_power_per_re_w)
    emp_noise_power_per_re_w: float  # empirically measured noise variance on synthesized W


class ReceivedSignalModel:
    """Synthesizes calibrated noisy OFDM sensing data cubes from compact Sionna observations."""

    def __init__(self, waveform_cfg: SensingWaveformConfig, seed: int = 42) -> None:
        self.wf_cfg = waveform_cfg
        self.seed = int(seed)

    def compute_noise_power_per_re_w(self, noise_figure_offset_db: float = 0.0) -> float:
        """Compute thermal noise variance k_B * T * delta_f * NF * L_impl in Watts."""
        wf = self.wf_cfg
        noise_dbm = (
            wf.thermal_noise_dbm_per_hz
            + 10.0 * np.log10(wf.subcarrier_spacing_hz)
            + wf.noise_figure_db
            + noise_figure_offset_db
            + wf.implementation_loss_db
        )
        return float(10.0 ** ((noise_dbm - 30.0) / 10.0))

    def _get_tx_weights(self, num_tx_ant: int, params: NoiseAndClutterParams) -> np.ndarray:
        if params.tx_weights is not None:
            w = np.asarray(params.tx_weights, dtype=np.complex128)
            return w / max(np.linalg.norm(w), 1e-12)
        if params.tx_mode == "boresight_beam":
            return np.ones(num_tx_ant, dtype=np.complex128) / np.sqrt(num_tx_ant)
        if params.tx_mode == "broad_tx_element":
            w = np.zeros(num_tx_ant, dtype=np.complex128)
            w[0] = 1.0
            return w
        raise ValueError(f"Unsupported tx_mode: {params.tx_mode}")

    def synthesize(
        self,
        obs: SensingFrameObservation,
        waveform: OfdmWaveformFrame,
        params: Optional[NoiseAndClutterParams] = None,
        frame_seed_offset: int = 0,
    ) -> SynthesizedRadarCube:
        """Synthesize Y[n_rx, k, m] = sqrt(P_re) * H_eff[n_rx, k, m] * X[k, m] + W[n_rx, k, m]."""
        p = params or NoiseAndClutterParams()
        rng = np.random.default_rng(self.seed + int(frame_seed_offset))

        n_rx = obs.num_rx_ant
        n_sc = len(waveform.subcarrier_offsets_hz)
        m_pulses = len(waveform.pulse_times_s)
        w_tx = self._get_tx_weights(obs.num_tx_ant, p)

        h_eff = np.zeros((n_rx, n_sc, m_pulses), dtype=np.complex64)
        freqs = waveform.subcarrier_offsets_hz
        t_m = waveform.pulse_times_s

        # 1. Target echoes (delay across subcarriers, Doppler progression across slow-time pulses)
        if obs.num_valid_paths > 0:
            rcs_lin = 10.0 ** (p.target_rcs_offset_db / 20.0)
            # a_bf: (N_rx, P)
            a_bf = np.einsum("t,rtp->rp", np.conj(w_tx), obs.cir_ant_coeffs) * rcs_lin
            # Delay phase: (P, N_sc)
            ph_tau = np.exp(-1j * 2.0 * np.pi * obs.path_delays_s[:, None] * freqs[None, :]).astype(np.complex64)
            # Doppler phase: (P, M)
            ph_dopp = np.exp(1j * 2.0 * np.pi * obs.path_dopplers_hz[:, None] * t_m[None, :]).astype(np.complex64)

            for p_idx in range(obs.num_valid_paths):
                # Outer product across (N_rx, N_sc, M) for path p_idx
                term_rk = a_bf[:, p_idx : p_idx + 1] * ph_tau[p_idx : p_idx + 1, :]  # (N_rx, N_sc)
                h_eff += term_rk[:, :, None] * ph_dopp[p_idx : p_idx + 1, None, :]

        # 2. Static environmental clutter & attenuated near-field self-interference
        if p.include_static_clutter and obs.clutter_cir_ant_coeffs is not None and obs.clutter_delays_s is not None and len(obs.clutter_delays_s) > 0:
            clutter_scale = 10.0 ** (p.clutter_gain_db / 20.0)
            sic_scale = 10.0 ** (-p.sic_attenuation_db / 20.0)
            c_bf = np.einsum("t,rtp->rp", np.conj(w_tx), obs.clutter_cir_ant_coeffs)  # (N_rx, P_c)
            for c_idx, tau_c in enumerate(obs.clutter_delays_s):
                # Direct near-field self-interference (< 15 ns) receives SIC attenuation; far building bounces receive clutter_scale
                gain = sic_scale if tau_c < 15e-9 else clutter_scale
                c_rk = (gain * c_bf[:, c_idx : c_idx + 1]) * np.exp(-1j * 2.0 * np.pi * tau_c * freqs[None, :])
                h_eff += c_rk[:, :, None].astype(np.complex64)

        # Optional slow-time phase noise
        if p.phase_noise_std_rad > 0.0:
            pn = np.exp(1j * rng.normal(0.0, p.phase_noise_std_rad, size=(1, 1, m_pulses))).astype(np.complex64)
            h_eff *= pn

        # 3. Multiply by transmitted OFDM symbols & calibrated physical amplitude
        amp_scale = float(np.sqrt(waveform.tx_power_per_subcarrier_w))
        y_clean = amp_scale * h_eff * waveform.tx_symbols[None, :, :]

        # 4. Calibrated thermal complex Gaussian noise W ~ CN(0, sigma_n^2)
        noise_var_w = self.compute_noise_power_per_re_w(p.noise_figure_offset_db)
        if p.include_noise:
            std_comp = np.sqrt(noise_var_w / 2.0)
            w_noise = (
                rng.normal(0.0, std_comp, size=(n_rx, n_sc, m_pulses))
                + 1j * rng.normal(0.0, std_comp, size=(n_rx, n_sc, m_pulses))
            ).astype(np.complex64)
            emp_noise = float(np.mean(np.abs(w_noise) ** 2))
            y_rx = y_clean + w_noise
        else:
            emp_noise = 0.0
            y_rx = y_clean

        # Zero-forcing reciprocal filtering: Z = Y / (amp_scale * X)
        # Since |X[k,m]| == 1 (QPSK), division by X is unitary (conj(X)) and introduces zero noise enhancement!
        z_est = (y_rx * np.conj(waveform.tx_symbols)[None, :, :]) / max(amp_scale, 1e-18)

        return SynthesizedRadarCube(
            rx_symbols=y_rx,
            channel_est=z_est.astype(np.complex64),
            noise_power_per_re_w=noise_var_w,
            tx_power_per_re_w=waveform.tx_power_per_subcarrier_w,
            signal_amp_scale=amp_scale,
            emp_noise_power_per_re_w=emp_noise,
        )
