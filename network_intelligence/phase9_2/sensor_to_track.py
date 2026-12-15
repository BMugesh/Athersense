"""Sensor-to-track observation adapter with strict temporal & truth isolation."""

from __future__ import annotations

from dataclasses import dataclass, field
import math
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

import numpy as np

from network_intelligence.phase8_5.geometry import GeometricVisibilityKernel, VisibilityStatus
from network_intelligence.phase8_8.multi_node_isac import MultiNodeSensorObservation
from network_intelligence.phase9_2.observation_schema import (
    ObservationProvenance,
    ObservationValidationResult,
    SensorObservationType,
    UavSensorObservation,
    compute_calibrated_observation_confidence,
    validate_observation,
)


@dataclass
class TrackObservationBatch:
    timestamp_s: float
    accepted: List[UavSensorObservation] = field(default_factory=list)
    rejected: List[Tuple[UavSensorObservation, ObservationValidationResult]] = field(default_factory=list)
    out_of_order_count: int = 0
    stale_count: int = 0
    duplicate_count: int = 0
    malformed_count: int = 0

    def to_summary(self) -> Dict[str, Any]:
        return {
            "timestamp_s": round(float(self.timestamp_s), 4),
            "accepted_count": len(self.accepted),
            "rejected_count": len(self.rejected),
            "out_of_order_count": int(self.out_of_order_count),
            "stale_count": int(self.stale_count),
            "duplicate_count": int(self.duplicate_count),
            "malformed_count": int(self.malformed_count),
        }


class SensorToTrackPipeline:
    """Normalizes heterogeneous gNB ISAC, UAV onboard, and geometric observations.

    Does NOT access truth_entities during validation, deduplication, or normalization.
    """

    def __init__(
        self,
        *,
        max_staleness_s: float = 1.5,
        max_future_skew_s: float = 0.05,
        max_seen_cache: int = 4096,
    ) -> None:
        self.max_staleness_s = float(max_staleness_s)
        self.max_future_skew_s = float(max_future_skew_s)
        self.max_seen_cache = int(max_seen_cache)
        self._seen_ids: Set[str] = set()
        self._seen_order: List[str] = []
        self._last_source_ts: Dict[str, float] = {}

    def reset(self) -> None:
        self._seen_ids.clear()
        self._seen_order.clear()
        self._last_source_ts.clear()

    def from_multi_node_observation(
        self,
        raw: MultiNodeSensorObservation,
        *,
        preserve_velocity: bool = True,
    ) -> UavSensorObservation:
        """Convert phase8_8 MultiNodeSensorObservation without copying any oracle ID into track ID."""
        health_val = raw.sensor_health.value if hasattr(raw.sensor_health, "value") else str(raw.sensor_health)
        if health_val == "OUTAGE" or raw.measured_pos_m is None:
            return UavSensorObservation(
                source_id=str(raw.sensor_id),
                source_role="gnb",
                observation_id=str(raw.observation_id),
                timestamp_s=float(raw.timestamp_s),
                obs_type=SensorObservationType.RADAR_ISAC,
                valid=False,
                invalid_reason="sensor_node_no_valid_detection",
                provenance=ObservationProvenance.UNAVAILABLE,
            )

        cov_diag = raw.pos_cov_diag_m2 or (2.0, 2.0, 2.5)
        pos_std = (
            max(0.4, math.sqrt(max(0.01, float(cov_diag[0])))),
            max(0.4, math.sqrt(max(0.01, float(cov_diag[1])))),
            max(0.4, math.sqrt(max(0.01, float(cov_diag[2])))),
        )
        has_vel = (
            preserve_velocity
            and raw.measured_vel_mps is not None
            and len(raw.measured_vel_mps) >= 3
        )
        vel = tuple(float(v) for v in raw.measured_vel_mps[:3]) if has_vel else None
        vel_std = (1.2, 1.2, 1.0) if has_vel else None
        los_vis = bool(raw.los_to_sensor) if raw.los_to_sensor is not None else None
        conf = compute_calibrated_observation_confidence(
            position_std_m=pos_std,
            snr_db=raw.snr_db,
            has_velocity=has_vel,
            los_visible=los_vis,
        )
        return UavSensorObservation(
            source_id=str(raw.sensor_id),
            source_role="gnb",
            observation_id=str(raw.observation_id),
            timestamp_s=float(raw.timestamp_s),
            obs_type=SensorObservationType.RADAR_ISAC,
            subject_uav_id=None,  # Blind radar detection must not carry oracle UAV label
            estimated_position_m=tuple(float(x) for x in raw.measured_pos_m[:3]),
            estimated_velocity_mps=vel,
            position_std_m=pos_std,
            velocity_std_mps=vel_std,
            snr_db=float(raw.snr_db) if raw.snr_db is not None else None,
            los_visible=los_vis,
            confidence=conf,
            provenance=ObservationProvenance.SIMULATED_SENSOR_MEASUREMENT,
            valid=True,
            metadata={
                "sensor_health": health_val,
                "pos_cov_diag_m2": cov_diag,
            },
        )

    def generate_uav_onboard_observations(
        self,
        *,
        timestamp_s: float,
        uav_states: Sequence[Dict[str, Any]],
        vis_kernel: Optional[GeometricVisibilityKernel] = None,
        gnbs: Sequence[Dict[str, Any]] = (),
        rng: Optional[np.random.Generator] = None,
        pos_noise_std_m: float = 0.85,
        vel_noise_std_mps: Optional[float] = 0.45,
        dropout_uav_ids: Optional[Set[str]] = None,
        observation_seq: int = 0,
    ) -> List[UavSensorObservation]:
        """Generate realistic noisy UAV onboard GNSS/IMU + optional geometric LoS observations.

        Called only by simulator test harnesses to synthesize onboard telemetry with realistic noise.
        """
        r = rng if rng is not None else np.random.default_rng(9200 + int(observation_seq))
        dropouts = dropout_uav_ids or set()
        out: List[UavSensorObservation] = []

        for uav in uav_states:
            uid = str(uav["entity_id"])
            if uid in dropouts or not bool(uav.get("onboard_sensor_active", True)):
                out.append(
                    UavSensorObservation(
                        source_id=uid,
                        source_role="uav",
                        observation_id=f"uavobs_{uid}_{int(observation_seq)}",
                        timestamp_s=float(timestamp_s),
                        obs_type=SensorObservationType.GNSS_IMU,
                        subject_uav_id=uid,
                        valid=False,
                        invalid_reason="uav_onboard_sensor_dropout",
                        provenance=ObservationProvenance.UNAVAILABLE,
                    )
                )
                continue

            p_true = np.asarray(uav["position"][:3], dtype=np.float64)
            v_true = np.asarray(uav.get("velocity", (0.0, 0.0, 0.0))[:3], dtype=np.float64)
            p_meas = p_true + r.normal(0.0, pos_noise_std_m, size=3)
            p_meas[2] = max(2.0, float(p_meas[2]))

            if vel_noise_std_mps is not None:
                v_meas: Optional[Tuple[float, float, float]] = tuple(
                    round(float(x), 3) for x in (v_true + r.normal(0.0, vel_noise_std_mps, size=3))
                )
                v_std: Optional[Tuple[float, float, float]] = (
                    float(vel_noise_std_mps),
                    float(vel_noise_std_mps),
                    float(vel_noise_std_mps),
                )
            else:
                v_meas = None
                v_std = None

            p_std = (float(pos_noise_std_m), float(pos_noise_std_m), float(pos_noise_std_m) * 1.25)

            los_any: Optional[bool] = None
            if vis_kernel is not None and gnbs:
                vis_hits = [
                    vis_kernel.check_visibility(
                        str(g["gnb_id"]),
                        g["position"],
                        f"obs_{uid}_{g['gnb_id']}",
                        tuple(float(x) for x in p_meas),
                    ).status == VisibilityStatus.LOS
                    for g in gnbs
                    if str(g.get("health", "ACTIVE")) != "OUTAGE"
                ]
                los_any = any(vis_hits) if vis_hits else False

            conf = compute_calibrated_observation_confidence(
                position_std_m=p_std,
                snr_db=None,
                has_velocity=v_meas is not None,
                los_visible=los_any,
            )
            out.append(
                UavSensorObservation(
                    source_id=uid,
                    source_role="uav",
                    observation_id=f"uavobs_{uid}_{int(observation_seq)}_{round(float(timestamp_s), 3)}",
                    timestamp_s=float(timestamp_s),
                    obs_type=SensorObservationType.GNSS_IMU,
                    subject_uav_id=uid,
                    estimated_position_m=tuple(round(float(x), 3) for x in p_meas),
                    estimated_velocity_mps=v_meas,
                    position_std_m=p_std,
                    velocity_std_mps=v_std,
                    snr_db=None,
                    los_visible=los_any,
                    confidence=conf,
                    provenance=ObservationProvenance.ONBOARD_TELEMETRY_ESTIMATE,
                    valid=True,
                )
            )
        return out

    def ingest_batch(
        self,
        observations: Sequence[UavSensorObservation],
        *,
        current_time_s: float,
    ) -> TrackObservationBatch:
        """Validate, deduplicate, and chronologically sort observations for fusion."""
        batch = TrackObservationBatch(timestamp_s=float(current_time_s))
        for obs in observations:
            last_ts = self._last_source_ts.get(obs.source_id)
            res = validate_observation(
                obs,
                current_time_s=current_time_s,
                max_staleness_s=self.max_staleness_s,
                max_future_skew_s=self.max_future_skew_s,
                seen_obs_ids=self._seen_ids,
                last_source_timestamp_s=last_ts,
            )
            if not res.valid:
                batch.rejected.append((obs, res))
                if res.is_stale:
                    batch.stale_count += 1
                elif res.is_duplicate:
                    batch.duplicate_count += 1
                elif res.is_out_of_order:
                    batch.out_of_order_count += 1
                elif res.is_malformed:
                    batch.malformed_count += 1
                continue

            if res.is_out_of_order:
                batch.out_of_order_count += 1
            batch.accepted.append(obs)
            self._seen_ids.add(obs.observation_id)
            self._seen_order.append(obs.observation_id)
            if len(self._seen_order) > self.max_seen_cache:
                old = self._seen_order.pop(0)
                self._seen_ids.discard(old)
            if last_ts is None or obs.timestamp_s > last_ts:
                self._last_source_ts[obs.source_id] = float(obs.timestamp_s)

        # Deterministic chronological ordering so out-of-order arrivals process cleanly
        batch.accepted.sort(key=lambda o: (float(o.timestamp_s), o.source_id, o.observation_id))
        return batch
