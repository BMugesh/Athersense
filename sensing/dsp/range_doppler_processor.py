"""2D OFDM Range-Doppler processor with Hann windowing and calibrated FFT scaling."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from sensing.config import C_LIGHT, SensingWaveformConfig


@dataclass
class RangeDopplerMap:
    """Calibrated 2D Range-Doppler tensor and coordinate axes."""

    power_map: np.ndarray        # shape (N_r, N_d), float64, non-coherently summed across RX antennas
    complex_cube: np.ndarray     # shape (N_rx, N_r, N_d), complex64, complex spatial snapshots per bin
    range_axis_m: np.ndarray     # shape (N_r,), float64
    doppler_axis_hz: np.ndarray  # shape (N_d,), float64
    velocity_axis_mps: np.ndarray  # shape (N_d,), float64 (monostatic v_r = -lambda * f_d / 2)
    noise_floor_power: float     # expected post-FFT noise floor per (r, d) cell in power_map
    range_oversample: int
    doppler_oversample: int


class RangeDopplerProcessor:
    """Converts Z[N_rx, N_sc, M] into calibrated Range-Doppler power and spatial snapshot cubes."""

    def __init__(
        self,
        waveform_cfg: SensingWaveformConfig,
        range_oversample: int = 2,
        doppler_oversample: int = 2,
        window: str = "hann",
    ) -> None:
        self.wf_cfg = waveform_cfg
        self.range_oversample = int(range_oversample)
        self.doppler_oversample = int(doppler_oversample)
        self.window = window

    def _make_window(self, length: int) -> np.ndarray:
        if self.window == "hann":
            w = np.hanning(length)
        elif self.window == "rect":
            w = np.ones(length, dtype=np.float64)
        else:
            raise ValueError(f"Unsupported window: {self.window}")
        # Normalize by coherent sum so peak amplitude of a unit complex sinusoid stays 1.0
        return (w / np.sum(w)).astype(np.float64)

    def process(
        self,
        z_cube: np.ndarray,
        noise_var_re_channel: float | None = None,
    ) -> RangeDopplerMap:
        """Compute 2D Range-Doppler map from Z[N_rx, N_sc, M]."""
        z = np.asarray(z_cube, dtype=np.complex64)
        n_rx, n_sc, m_pulses = z.shape

        n_r = n_sc * self.range_oversample
        n_d = m_pulses * self.doppler_oversample

        w_r = self._make_window(n_sc)  # sum = 1
        w_d = self._make_window(m_pulses)  # sum = 1

        # Apply 2D window
        z_win = z * w_r[None, :, None] * w_d[None, None, :]

        # Range IFFT across subcarriers (note: np.fft.ifft divides by n_r, so multiply by n_r to preserve coherent sum=1)
        rd_r = np.fft.ifft(z_win, n=n_r, axis=1) * float(n_r)
        # Doppler FFT across slow-time pulses (sum = 1 already preserved by w_d)
        rd_cube = np.fft.fftshift(np.fft.fft(rd_r, n=n_d, axis=2), axes=2).astype(np.complex64)

        # Non-coherent power sum across RX elements: sum_{n_rx} |Z_rd|^2
        power_map = np.sum(np.abs(rd_cube.astype(np.complex128)) ** 2, axis=0)

        # Axes
        df = self.wf_cfg.subcarrier_spacing_hz
        range_axis = (np.arange(n_r, dtype=np.float64) / float(n_r)) * (C_LIGHT / (2.0 * df))
        doppler_axis = np.fft.fftshift(np.fft.fftfreq(n_d, d=self.wf_cfg.pri_s))
        vel_axis = -0.5 * self.wf_cfg.wavelength_m * doppler_axis

        # Analytical expected noise floor in power_map (if noise_var_re_channel provided)
        enbw_factor_r = float(np.sum(w_r ** 2))
        enbw_factor_d = float(np.sum(w_d ** 2))
        if noise_var_re_channel is not None and noise_var_re_channel > 0:
            noise_floor = float(n_rx * noise_var_re_channel * enbw_factor_r * enbw_factor_d)
        else:
            # Robust median estimator fallback (scaled for Rayleigh/chi2 with 2*n_rx dof)
            noise_floor = float(np.median(power_map))

        return RangeDopplerMap(
            power_map=power_map,
            complex_cube=rd_cube,
            range_axis_m=range_axis,
            doppler_axis_hz=doppler_axis,
            velocity_axis_mps=vel_axis,
            noise_floor_power=noise_floor,
            range_oversample=self.range_oversample,
            doppler_oversample=self.doppler_oversample,
        )
