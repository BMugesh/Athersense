"""2D OS-CFAR and CA-CFAR detectors with parabolic sub-bin refinement and clustering."""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Tuple

import numpy as np
from scipy import ndimage, signal

from sensing.config import C_LIGHT
from sensing.detection.detection_models import CfarDetection2D
from sensing.dsp.range_doppler_processor import RangeDopplerMap


@dataclass
class CfarConfig:
    """Configuration for 2D CFAR detection on Range-Doppler power maps."""

    method: str = "os_cfar"  # "os_cfar" | "ca_cfar"
    pfa: float = 1e-5
    guard_range: int = 2
    guard_doppler: int = 2
    train_range: int = 6
    train_doppler: int = 6
    train_stride: int = 2
    os_quantile: float = 0.75
    min_range_m: float = 4.0  # exclude near-field TX/RX leakage bin around 0 m
    max_range_m: float = 300.0
    cluster_detections: bool = True
    alpha_override: float | None = None  # optional explicit multiplier


def _parabolic_offset(y_m1: float, y_0: float, y_p1: float) -> float:
    denom = y_m1 - 2.0 * y_0 + y_p1
    if abs(denom) < 1e-18:
        return 0.0
    delta = 0.5 * (y_m1 - y_p1) / denom
    return float(np.clip(delta, -0.5, 0.5))


class CfarDetector2D:
    """2D Ordered-Statistic (OS-CFAR) and Cell-Averaging (CA-CFAR) detector."""

    def __init__(self, config: CfarConfig | None = None) -> None:
        self.cfg = config or CfarConfig()

    @staticmethod
    def _ca_alpha(n_train: int, pfa: float) -> float:
        return float(n_train * (pfa ** (-1.0 / max(n_train, 1)) - 1.0))

    @staticmethod
    def _os_alpha_from_k(n_train: int, k_order: int, pfa: float) -> float:
        """Exact numerical threshold factor alpha for exponential/chi2(2) OS-CFAR."""
        # P_fa(alpha) = prod_{i=0}^{k-1} (N - i) / (N - i + alpha)
        # Solve monotonically via bisection on log(P_fa)
        lo, hi = 0.1, 500.0
        target = np.log(max(pfa, 1e-12))
        indices = np.arange(k_order, dtype=np.float64)
        for _ in range(45):
            mid = 0.5 * (lo + hi)
            log_p = float(np.sum(np.log((n_train - indices) / (n_train - indices + mid))))
            if log_p > target:
                lo = mid
            else:
                hi = mid
        return float(0.5 * (lo + hi))

    def compute_threshold_map(
        self,
        power_map: np.ndarray,
        dof_per_cell: int = 2,
    ) -> Tuple[np.ndarray, np.ndarray]:
        """Compute (noise_estimate_map, threshold_map) of shape (N_r, N_d)."""
        pm = np.asarray(power_map, dtype=np.float64)
        gr, gd = self.cfg.guard_range, self.cfg.guard_doppler
        tr, td = self.cfg.train_range, self.cfg.train_doppler

        win_r = 2 * (gr + tr) + 1
        win_d = 2 * (gd + td) + 1
        stride = max(1, int(self.cfg.train_stride))
        kernel = np.zeros((win_r, win_d), dtype=np.float64)
        kernel[::stride, ::stride] = 1.0
        kernel[tr : tr + 2 * gr + 1, td : td + 2 * gd + 1] = 0.0
        n_train = int(np.sum(kernel))

        # Reflect-pad edges along range and wrap along Doppler (periodic Doppler spectrum)
        pad_r = gr + tr
        pad_d = gd + td
        pm_f32 = pm.astype(np.float32, copy=False)
        padded_r = np.pad(pm_f32, ((pad_r, pad_r), (0, 0)), mode="reflect")
        padded = np.pad(padded_r, ((0, 0), (pad_d, pad_d)), mode="wrap")

        if self.cfg.method == "ca_cfar":
            kernel_norm = kernel / max(n_train, 1)
            noise_est = signal.convolve2d(padded.astype(np.float64), kernel_norm, mode="valid")
            if self.cfg.alpha_override is not None:
                alpha = float(self.cfg.alpha_override)
            elif dof_per_cell == 2:
                alpha = self._ca_alpha(n_train, self.cfg.pfa)
            else:
                from scipy.stats import chi2

                alpha = float(chi2.ppf(1.0 - self.cfg.pfa, df=dof_per_cell) / float(dof_per_cell))
            thresh_map = alpha * noise_est
            return noise_est, thresh_map

        if self.cfg.method == "os_cfar":
            windows = np.lib.stride_tricks.sliding_window_view(padded, (win_r, win_d))
            mask_2d = kernel > 0.5
            # Directly index mask_2d on last two axes without reshaping full 289-cell window
            train_vals = windows[:, :, mask_2d]  # shape (N_r, N_d, n_train) float32
            k_idx = min(max(1, int(round(self.cfg.os_quantile * n_train))), n_train)
            part = np.partition(train_vals, k_idx - 1, axis=2)
            noise_est = part[:, :, k_idx - 1].astype(np.float64)
            if self.cfg.alpha_override is not None:
                alpha = float(self.cfg.alpha_override)
            elif dof_per_cell == 2:
                alpha = self._os_alpha_from_k(n_train, k_idx, self.cfg.pfa)
            else:
                from scipy.stats import chi2

                # Approximate scaled threshold for non-coherent sum
                q_emp = float(chi2.ppf(self.cfg.os_quantile, df=dof_per_cell))
                thresh_chi = float(chi2.ppf(1.0 - self.cfg.pfa, df=dof_per_cell))
                alpha = thresh_chi / max(q_emp, 1e-6)
            thresh_map = alpha * noise_est
            return noise_est, thresh_map

        raise ValueError(f"Unsupported CFAR method: '{self.cfg.method}'")

    def detect(
        self,
        rd_map: RangeDopplerMap,
        power_surface: np.ndarray | None = None,
        dof_per_cell: int = 2,
    ) -> Tuple[List[CfarDetection2D], np.ndarray, np.ndarray]:
        """Run 2D CFAR on `power_surface` (defaults to `rd_map.power_map`).

        Returns:
            (detections, noise_est_map, threshold_map)
        """
        pm_full = np.asarray(power_surface if power_surface is not None else rd_map.power_map, dtype=np.float64)
        # Slice range rows up to max_range_m + padding margin to save >50% compute & memory
        r_valid_idx = np.where(rd_map.range_axis_m <= self.cfg.max_range_m)[0]
        max_row = int(r_valid_idx[-1]) + 1 if len(r_valid_idx) > 0 else pm_full.shape[0]
        pad_margin = self.cfg.guard_range + self.cfg.train_range + 2
        row_end = min(pm_full.shape[0], max_row + pad_margin)

        pm = pm_full[:row_end, :]
        noise_sub, thresh_sub = self.compute_threshold_map(pm, dof_per_cell=dof_per_cell)
        noise_est = np.zeros_like(pm_full)
        thresh_map = np.full_like(pm_full, np.inf)
        noise_est[:row_end, :] = noise_sub
        thresh_map[:row_end, :] = thresh_sub

        r_mask = (rd_map.range_axis_m >= self.cfg.min_range_m) & (rd_map.range_axis_m <= self.cfg.max_range_m)
        binary = (pm_full > thresh_map) & r_mask[:, None]

        if not np.any(binary):
            return [], noise_est, thresh_map

        if self.cfg.cluster_detections:
            struct = np.ones((3, 3), dtype=int)
            labeled, n_comp = ndimage.label(binary, structure=struct)
            coords: List[Tuple[int, int]] = []
            for comp_id in range(1, n_comp + 1):
                pts = np.argwhere(labeled == comp_id)
                pvals = pm_full[pts[:, 0], pts[:, 1]]
                best = pts[int(np.argmax(pvals))]
                coords.append((int(best[0]), int(best[1])))
        else:
            pts = np.argwhere(binary)
            coords = [(int(r), int(d)) for r, d in pts]

        pm = pm_full
        n_r, n_d = pm.shape
        dr_step = float(rd_map.range_axis_m[1] - rd_map.range_axis_m[0]) if n_r > 1 else 0.0
        dd_step = float(rd_map.doppler_axis_hz[1] - rd_map.doppler_axis_hz[0]) if n_d > 1 else 0.0
        lam_m = C_LIGHT / 28.0e9  # overridden below via velocity_axis slope if available
        if n_d > 1 and abs(dd_step) > 0:
            slope_v_per_hz = float(rd_map.velocity_axis_mps[1] - rd_map.velocity_axis_mps[0]) / dd_step
        else:
            slope_v_per_hz = -0.5 * lam_m

        detections: List[CfarDetection2D] = []
        for r_i, d_i in coords:
            # Parabolic sub-bin refinement in range & Doppler
            if 0 < r_i < n_r - 1:
                dr_off = _parabolic_offset(pm[r_i - 1, d_i], pm[r_i, d_i], pm[r_i + 1, d_i])
            else:
                dr_off = 0.0
            dd_off = _parabolic_offset(pm[r_i, (d_i - 1) % n_d], pm[r_i, d_i], pm[r_i, (d_i + 1) % n_d])

            est_r = float(rd_map.range_axis_m[r_i] + dr_off * dr_step)
            est_fd = float(rd_map.doppler_axis_hz[d_i] + dd_off * dd_step)
            est_vr = float(est_fd * slope_v_per_hz)
            pk = float(pm[r_i, d_i])
            n_val = float(max(noise_est[r_i, d_i], 1e-30))
            snr_db = float(10.0 * np.log10(pk / n_val))

            detections.append(
                CfarDetection2D(
                    range_bin=r_i,
                    doppler_bin=d_i,
                    range_m=est_r,
                    doppler_hz=est_fd,
                    radial_velocity_mps=est_vr,
                    peak_power=pk,
                    noise_estimate=n_val,
                    threshold_power=float(thresh_map[r_i, d_i]),
                    snr_db=snr_db,
                    spatial_snapshot=rd_map.complex_cube[:, r_i, d_i].copy(),
                )
            )

        detections.sort(key=lambda d: d.snr_db, reverse=True)
        return detections, noise_est, thresh_map
