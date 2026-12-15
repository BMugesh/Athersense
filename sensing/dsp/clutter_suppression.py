"""Clutter suppression baselines for OFDM monostatic radar."""

from __future__ import annotations

from typing import Optional

import numpy as np


def apply_clutter_suppression(
    channel_est: np.ndarray,
    method: str = "mti_mean_sub",
    empty_scene_clutter: Optional[np.ndarray] = None,
) -> np.ndarray:
    """Suppress static zero-Doppler environmental clutter on Z[n_rx, N_sc, M].

    Methods:
      - 'none': No clutter suppression baseline.
      - 'empty_scene_subtraction': Subtracts calibrated empty-scene static reference (preserves hovering targets!).
      - 'mti_mean_sub': Slow-time DC (mean across pulses M) subtraction. Attenuates zero-Doppler clutter
        by >40 dB, but also attenuates strictly stationary (v_r == 0) hovering targets.
      - 'mti_two_pulse': First-order two-pulse canceller Z[:,:,1:] - Z[:,:,:-1] (pads last pulse).
    """
    z = np.asarray(channel_est, dtype=np.complex64)
    if method == "none":
        return z.copy()
    if method == "empty_scene_subtraction":
        if empty_scene_clutter is None:
            raise ValueError("empty_scene_clutter array is required for 'empty_scene_subtraction'.")
        ref = np.asarray(empty_scene_clutter, dtype=np.complex64)
        if ref.ndim == 2:
            ref = ref[:, :, None]
        return z - ref
    if method == "mti_mean_sub":
        dc = np.mean(z, axis=2, keepdims=True)
        return z - dc
    if method == "mti_two_pulse":
        out = np.zeros_like(z)
        out[:, :, 1:] = z[:, :, 1:] - z[:, :, :-1]
        out[:, :, 0] = out[:, :, 1]
        return out
    raise ValueError(f"Unknown clutter suppression method: '{method}'")
