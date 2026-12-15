"""3D Cartesian localizer converting CFAR Range-Doppler + AoA estimates into DetectionRecords."""

from __future__ import annotations

from typing import List, Sequence

import numpy as np

from sensing.detection.detection_models import CfarDetection2D, DetectionRecord
from sensing.localization.aoa_estimator import ArrayAoaEstimator
from sensing.utils.coordinate_utils import spherical_to_cartesian


class CartesianLocalizer3D:
    """Converts Range-Doppler CFAR detections + array snapshots to 3D world coordinates."""

    def __init__(
        self,
        sensor_pos: Sequence[float],
        aoa_estimator: ArrayAoaEstimator,
        aoa_method: str = "bartlett",
    ) -> None:
        self.sensor_pos = np.asarray(sensor_pos, dtype=np.float64)
        self.aoa_estimator = aoa_estimator
        self.aoa_method = aoa_method

    def localize_frame(
        self,
        frame_id: int,
        timestamp_s: float,
        cfar_detections: List[CfarDetection2D],
    ) -> List[DetectionRecord]:
        """Estimate 3D position for every CFAR detection in a single frame (zero GT access)."""
        records: List[DetectionRecord] = []
        for idx, det in enumerate(cfar_detections):
            if self.aoa_method == "music_2d":
                aoa = self.aoa_estimator.estimate_music_2d(det.spatial_snapshot)
            elif self.aoa_method == "bartlett":
                aoa = self.aoa_estimator.estimate_bartlett(det.spatial_snapshot)
            else:
                raise ValueError(f"Unsupported aoa_method: '{self.aoa_method}'")

            xyz = spherical_to_cartesian(self.sensor_pos, det.range_m, aoa.theta_deg, aoa.phi_deg)
            flags: List[str] = []
            if det.snr_db < 10.0:
                flags.append("LOW_SNR")
            if abs(det.doppler_hz) < 100.0:
                flags.append("NEAR_ZERO_DOPPLER")
            if aoa.spectrum_peak_ratio < 3.0:
                flags.append("BROAD_ANGULAR_PEAK")

            conf = float(np.clip((det.snr_db - 4.0) / 20.0, 0.05, 0.99))
            records.append(
                DetectionRecord(
                    detection_id=f"det_f{frame_id:04d}_{idx:02d}",
                    frame_id=int(frame_id),
                    timestamp_s=float(timestamp_s),
                    est_range_m=float(det.range_m),
                    est_doppler_hz=float(det.doppler_hz),
                    est_radial_velocity_mps=float(det.radial_velocity_mps),
                    est_zenith_theta_deg=float(aoa.theta_deg),
                    est_azimuth_phi_deg=float(aoa.phi_deg),
                    est_elevation_deg=float(aoa.elevation_deg),
                    est_x_m=float(xyz[0]),
                    est_y_m=float(xyz[1]),
                    est_z_m=float(xyz[2]),
                    snr_db=float(det.snr_db),
                    confidence=conf,
                    aoa_method=aoa.method,
                    quality_flags=flags,
                )
            )
        return records
