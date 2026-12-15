"""Phase 9.2 validated observation schema for multi-UAV and multi-gNB sensing."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
import math
from typing import Any, Dict, Optional, Sequence, Set, Tuple


class SensorObservationType(str, Enum):
    RADAR_ISAC = "RADAR_ISAC"
    GNSS_IMU = "GNSS_IMU"
    GEOMETRIC_LOS = "GEOMETRIC_LOS"
    CHANNEL_EST = "CHANNEL_EST"


class ObservationProvenance(str, Enum):
    SIMULATED_SENSOR_MEASUREMENT = "simulated_sensor_measurement"
    DERIVED_GEOMETRIC_ESTIMATE = "derived_geometric_estimate"
    ONBOARD_TELEMETRY_ESTIMATE = "onboard_telemetry_estimate"
    UNAVAILABLE = "unavailable"


@dataclass(frozen=True)
class UavSensorObservation:
    """Explicitly typed, provenance-labeled sensor observation available at runtime."""

    source_id: str  # gNB ID or UAV ID producing the observation
    source_role: str  # "gnb" | "uav"
    observation_id: str
    timestamp_s: float
    obs_type: SensorObservationType
    subject_uav_id: Optional[str] = None  # Known for onboard self-telemetry; None for blind radar detections
    estimated_position_m: Optional[Tuple[float, float, float]] = None
    estimated_velocity_mps: Optional[Tuple[float, float, float]] = None  # Never fabricated if unavailable
    position_std_m: Optional[Tuple[float, float, float]] = None
    velocity_std_mps: Optional[Tuple[float, float, float]] = None
    snr_db: Optional[float] = None
    los_visible: Optional[bool] = None
    confidence: Optional[float] = None
    provenance: ObservationProvenance = ObservationProvenance.SIMULATED_SENSOR_MEASUREMENT
    valid: bool = True
    invalid_reason: Optional[str] = None
    track_association_id: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["obs_type"] = self.obs_type.value
        d["provenance"] = self.provenance.value
        return d


@dataclass(frozen=True)
class ObservationValidationResult:
    valid: bool
    reason: Optional[str]
    is_stale: bool = False
    is_out_of_order: bool = False
    is_duplicate: bool = False
    is_malformed: bool = False


def _finite_vec3(vec: Optional[Sequence[Any]]) -> bool:
    if vec is None or len(vec) < 3:
        return False
    return all(v is not None and math.isfinite(float(v)) for v in vec[:3])


def _positive_finite_vec3(vec: Optional[Sequence[Any]]) -> bool:
    if vec is None or len(vec) < 3:
        return False
    return all(v is not None and math.isfinite(float(v)) and float(v) > 0.0 for v in vec[:3])


def compute_calibrated_observation_confidence(
    *,
    position_std_m: Optional[Tuple[float, float, float]],
    snr_db: Optional[float],
    has_velocity: bool,
    los_visible: Optional[bool],
) -> Optional[float]:
    """Derive bounded calibrated confidence from uncertainty & RF SNR (no arbitrary high scores)."""
    if position_std_m is None or not _positive_finite_vec3(position_std_m):
        return None
    rms_std = math.sqrt(sum(float(s) ** 2 for s in position_std_m[:3]) / 3.0)
    geom_score = 1.0 / (1.0 + (rms_std / 6.0) ** 2)
    if snr_db is not None and math.isfinite(float(snr_db)):
        snr_score = 1.0 / (1.0 + math.exp(-(float(snr_db) - 5.0) / 4.5))
    else:
        snr_score = 0.55  # Missing RF SNR strictly caps certainty
    if los_visible is False:
        snr_score *= 0.72
    vel_bonus = 0.04 if has_velocity else 0.0
    conf = min(0.95, max(0.05, 0.55 * geom_score + 0.45 * snr_score + vel_bonus))
    if not has_velocity:
        conf = min(conf, 0.88)
    return round(float(conf), 4)


def validate_observation(
    obs: UavSensorObservation,
    *,
    current_time_s: float,
    max_staleness_s: float = 1.5,
    max_future_skew_s: float = 0.05,
    seen_obs_ids: Optional[Set[str]] = None,
    last_source_timestamp_s: Optional[float] = None,
    max_plausible_speed_mps: float = 80.0,
) -> ObservationValidationResult:
    """Validate observation timestamps, finiteness, physical plausibility, and deduplication."""
    if not obs.valid:
        return ObservationValidationResult(
            valid=False,
            reason=obs.invalid_reason or "marked_invalid_at_source",
            is_malformed=True,
        )
    if not obs.source_id or not obs.observation_id:
        return ObservationValidationResult(valid=False, reason="missing_identifier", is_malformed=True)
    if not math.isfinite(float(current_time_s)) or not math.isfinite(float(obs.timestamp_s)):
        return ObservationValidationResult(valid=False, reason="non_finite_timestamp", is_malformed=True)
    if obs.estimated_position_m is None or not _finite_vec3(obs.estimated_position_m):
        return ObservationValidationResult(valid=False, reason="missing_or_non_finite_position", is_malformed=True)

    px, py, pz = (float(obs.estimated_position_m[i]) for i in range(3))
    if abs(px) > 5000.0 or abs(py) > 5000.0 or pz < -5.0 or pz > 1500.0:
        return ObservationValidationResult(valid=False, reason="implausible_position_bounds", is_malformed=True)

    if obs.position_std_m is None or not _positive_finite_vec3(obs.position_std_m):
        return ObservationValidationResult(valid=False, reason="missing_or_invalid_position_std", is_malformed=True)

    if obs.estimated_velocity_mps is not None:
        if not _finite_vec3(obs.estimated_velocity_mps):
            return ObservationValidationResult(valid=False, reason="non_finite_velocity", is_malformed=True)
        speed = math.sqrt(sum(float(v) ** 2 for v in obs.estimated_velocity_mps[:3]))
        if speed > max_plausible_speed_mps:
            return ObservationValidationResult(valid=False, reason="implausible_velocity_magnitude", is_malformed=True)
        if obs.velocity_std_mps is not None and not _positive_finite_vec3(obs.velocity_std_mps):
            return ObservationValidationResult(valid=False, reason="invalid_velocity_std", is_malformed=True)

    if obs.snr_db is not None and (not math.isfinite(float(obs.snr_db)) or abs(float(obs.snr_db)) > 120.0):
        return ObservationValidationResult(valid=False, reason="invalid_snr_db", is_malformed=True)

    if obs.confidence is not None and (
        not math.isfinite(float(obs.confidence)) or float(obs.confidence) < 0.0 or float(obs.confidence) > 1.0
    ):
        return ObservationValidationResult(valid=False, reason="invalid_confidence_range", is_malformed=True)

    if seen_obs_ids is not None and obs.observation_id in seen_obs_ids:
        return ObservationValidationResult(valid=False, reason="duplicate_observation_id", is_duplicate=True)

    if float(obs.timestamp_s) > float(current_time_s) + float(max_future_skew_s):
        return ObservationValidationResult(
            valid=False,
            reason="future_observation_timestamp",
            is_out_of_order=True,
        )

    age_s = float(current_time_s) - float(obs.timestamp_s)
    if age_s > float(max_staleness_s):
        return ObservationValidationResult(valid=False, reason="stale_observation", is_stale=True)

    is_ooo = last_source_timestamp_s is not None and float(obs.timestamp_s) < float(last_source_timestamp_s) - 1e-6
    return ObservationValidationResult(
        valid=True,
        reason="out_of_order_within_window" if is_ooo else None,
        is_out_of_order=is_ooo,
    )
