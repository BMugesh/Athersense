"""Bistatic observation and localization data models (strictly distinct from monostatic)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional

import numpy as np

from sensing.observation_models import SensingFrameObservation, SensingPathRecord


@dataclass
class DualNodeFrameObservation:
    """Simultaneous monostatic (gNB_primary) and bistatic (gNB_backup) raw observations."""

    frame_id: int
    timestamp_s: float
    monostatic_obs: SensingFrameObservation
    bistatic_obs: SensingFrameObservation
    tx_pos: List[float]
    mono_rx_pos: List[float]
    bistatic_rx_pos: List[float]
    solver_elapsed_s: float = 0.0


@dataclass
class BistaticDetectionRecord:
    """Localized bistatic detection from gNB_backup RX (zero GT IDs)."""

    detection_id: str
    frame_id: int
    timestamp_s: float
    rx_node_id: str
    est_bistatic_path_length_m: float  # c * tau_bi (NOT 0.5*c*tau!)
    est_bistatic_doppler_hz: float
    est_bistatic_range_rate_mps: float  # -lambda * f_d_bi
    est_zenith_theta_deg: float
    est_azimuth_phi_deg: float
    est_elevation_deg: float
    est_x_m: Optional[float]
    est_y_m: Optional[float]
    est_z_m: Optional[float]
    snr_db: float
    confidence: float
    aoa_method: str
    quality_flags: List[str] = field(default_factory=list)
