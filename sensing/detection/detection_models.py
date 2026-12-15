"""Phase 8.2 radar detection and localization output structures (strictly free of GT IDs)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional, Tuple

import numpy as np


@dataclass
class CfarDetection2D:
    """Raw 2D Range-Doppler CFAR detection before angle/3D localization."""

    range_bin: int
    doppler_bin: int
    range_m: float
    doppler_hz: float
    radial_velocity_mps: float
    peak_power: float
    noise_estimate: float
    threshold_power: float
    snr_db: float
    spatial_snapshot: np.ndarray  # shape (N_rx_ant,), complex64


@dataclass
class DetectionRecord:
    """3D localized radar detection for one frame (no ground-truth target IDs!)."""

    detection_id: str
    frame_id: int
    timestamp_s: float
    est_range_m: float
    est_doppler_hz: float
    est_radial_velocity_mps: float
    est_zenith_theta_deg: float
    est_azimuth_phi_deg: float
    est_elevation_deg: float
    est_x_m: float
    est_y_m: float
    est_z_m: float
    snr_db: float
    confidence: float
    aoa_method: str
    quality_flags: List[str] = field(default_factory=list)
