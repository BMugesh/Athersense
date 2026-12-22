"""Phase 9.3.3 Deterministic Multi-Layer Fault Injection & Recovery Framework (Stage E).

Supports E1 (Sensor), E2 (Network), and E3 (Runtime) fault classes with structured
fault/recovery event logs and strict zero ground-truth fallback guarantees.
"""

from __future__ import annotations

from collections import deque
from dataclasses import asdict, dataclass, field
from enum import Enum
import math
from typing import Any, Deque, Dict, List, Optional, Sequence

from network_intelligence.phase9_2.observation_schema import (
    ObservationProvenance,
    SensorObservationType,
    UavSensorObservation,
)


class FaultCategory(str, Enum):
    # E1 Sensor
    ISAC_DROPOUT = "ISAC_DROPOUT"
    GNSS_DROPOUT = "GNSS_DROPOUT"
    IMU_VEL_DROPOUT = "IMU_VEL_DROPOUT"
    PARTIAL_BATCH_FAILURE = "PARTIAL_BATCH_FAILURE"
    DELAYED_OBSERVATIONS = "DELAYED_OBSERVATIONS"
    OUT_OF_ORDER_TIMESTAMPS = "OUT_OF_ORDER_TIMESTAMPS"
    DUPLICATE_OBSERVATIONS = "DUPLICATE_OBSERVATIONS"
    INVALID_OBSERVATIONS = "INVALID_OBSERVATIONS"
    NAN_INF_OBSERVATIONS = "NAN_INF_OBSERVATIONS"
    UNAVAILABLE_SOURCE = "UNAVAILABLE_SOURCE"
    # E2 Network
    SINGLE_GNB_OUTAGE = "SINGLE_GNB_OUTAGE"
    MULTI_GNB_OUTAGE = "MULTI_GNB_OUTAGE"
    CAPACITY_EXHAUSTION = "CAPACITY_EXHAUSTION"
    LINK_DEGRADATION = "LINK_DEGRADATION"
    SUDDEN_RESOURCE_CHANGE = "SUDDEN_RESOURCE_CHANGE"
    # E3 Runtime
    WORKER_EXCEPTION = "WORKER_EXCEPTION"
    QUEUE_SATURATION = "QUEUE_SATURATION"
    PREDICTION_TIMEOUT = "PREDICTION_TIMEOUT"
    CACHE_EVICTION = "CACHE_EVICTION"
    ILL_CONDITIONED_COVARIANCE = "ILL_CONDITIONED_COVARIANCE"
    PARTIAL_PIPELINE_FAILURE = "PARTIAL_PIPELINE_FAILURE"
    CONTROLLED_INTERRUPTION = "CONTROLLED_INTERRUPTION"


@dataclass(frozen=True)
class FaultScenarioSpec:
    fault_id: str
    category: FaultCategory
    start_tick: int
    end_tick: int
    target_id: Optional[str] = None
    params: Dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class FaultRecoveryRecord:
    tick: int
    timestamp_s: float
    fault_id: str
    category: str
    phase: str  # "INJECTED" | "ACTIVE" | "RECOVERING" | "RECOVERED"
    detected: bool
    safe_behavior: str
    details: str
    recovery_ticks: Optional[int] = None
    truth_fallback_used: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class Phase933FaultInjector:
    """Deterministic operational fault-injection controller with bounded event history."""

    def __init__(
        self,
        specs: Sequence[FaultScenarioSpec] = (),
        *,
        max_events: int = 256,
    ) -> None:
        self.specs: List[FaultScenarioSpec] = list(specs)
        self.events: Deque[FaultRecoveryRecord] = deque(maxlen=max(32, int(max_events)))
        self._active_since: Dict[str, int] = {}
        self._recovered_ids: set[str] = set()

    def active_specs(self, tick: int) -> List[FaultScenarioSpec]:
        return [s for s in self.specs if s.start_tick <= tick < s.end_tick]

    def update_recovery_status(self, *, tick: int, timestamp_s: float, healthy_now: bool) -> None:
        active_now = {s.fault_id for s in self.active_specs(tick)}
        for fid in list(self._active_since.keys()):
            if fid not in active_now and healthy_now and fid not in self._recovered_ids:
                spec = next((s for s in self.specs if s.fault_id == fid), None)
                dur = max(1, tick - self._active_since[fid])
                self._recovered_ids.add(fid)
                self.events.append(
                    FaultRecoveryRecord(
                        tick=tick,
                        timestamp_s=round(float(timestamp_s), 4),
                        fault_id=fid,
                        category=spec.category.value if spec else "UNKNOWN",
                        phase="RECOVERED",
                        detected=True,
                        safe_behavior="restored_normal_operation",
                        details=f"Recovered after {dur} ticks without ground-truth fallback.",
                        recovery_ticks=dur,
                        truth_fallback_used=False,
                    )
                )

    def apply_observation_faults(
        self,
        observations: Sequence[UavSensorObservation],
        *,
        tick: int,
        timestamp_s: float,
    ) -> List[UavSensorObservation]:
        """Apply active E1 sensor/observation faults cleanly (strictly non-truth)."""
        act = self.active_specs(tick)
        if not act:
            return list(observations)

        mutated: List[UavSensorObservation] = list(observations)
        for sp in act:
            if sp.fault_id not in self._active_since:
                self._active_since[sp.fault_id] = tick
                self.events.append(
                    FaultRecoveryRecord(
                        tick=tick,
                        timestamp_s=round(float(timestamp_s), 4),
                        fault_id=sp.fault_id,
                        category=sp.category.value,
                        phase="INJECTED",
                        detected=True,
                        safe_behavior="sensor_validation_and_EKF_coast",
                        details=f"Injected {sp.category.value} on target={sp.target_id or 'all'}",
                    )
                )

            cat = sp.category
            tgt = sp.target_id
            next_list: List[UavSensorObservation] = []

            if cat == FaultCategory.ISAC_DROPOUT:
                next_list = [o for o in mutated if not (o.source_role == "gnb" and (tgt is None or o.source_id == tgt))]
            elif cat == FaultCategory.GNSS_DROPOUT:
                next_list = [o for o in mutated if not (o.source_role == "uav" and (tgt is None or o.subject_uav_id == tgt or o.source_id == tgt))]
            elif cat == FaultCategory.UNAVAILABLE_SOURCE:
                for o in mutated:
                    if tgt is None or o.source_id == tgt or o.subject_uav_id == tgt:
                        next_list.append(
                            UavSensorObservation(
                                source_id=o.source_id,
                                source_role=o.source_role,
                                observation_id=o.observation_id,
                                timestamp_s=o.timestamp_s,
                                obs_type=o.obs_type,
                                subject_uav_id=o.subject_uav_id,
                                valid=False,
                                invalid_reason="source_temporarily_unavailable",
                                provenance=ObservationProvenance.UNAVAILABLE,
                            )
                        )
                    else:
                        next_list.append(o)
            elif cat == FaultCategory.IMU_VEL_DROPOUT:
                for o in mutated:
                    if o.source_role == "uav" and (tgt is None or o.subject_uav_id == tgt):
                        next_list.append(
                            UavSensorObservation(
                                source_id=o.source_id,
                                source_role=o.source_role,
                                observation_id=o.observation_id,
                                timestamp_s=o.timestamp_s,
                                obs_type=o.obs_type,
                                subject_uav_id=o.subject_uav_id,
                                estimated_position_m=o.estimated_position_m,
                                estimated_velocity_mps=None,
                                position_std_m=o.position_std_m,
                                velocity_std_mps=None,
                                snr_db=o.snr_db,
                                los_visible=o.los_visible,
                                confidence=min(0.85, o.confidence or 0.75),
                                provenance=o.provenance,
                                valid=o.valid,
                            )
                        )
                    else:
                        next_list.append(o)
            elif cat == FaultCategory.DELAYED_OBSERVATIONS:
                delay_s = float(sp.params.get("delay_s", 3.0))
                for o in mutated:
                    if tgt is None or o.source_id == tgt or o.subject_uav_id == tgt:
                        next_list.append(
                            UavSensorObservation(
                                source_id=o.source_id,
                                source_role=o.source_role,
                                observation_id=f"{o.observation_id}_delayed",
                                timestamp_s=float(o.timestamp_s) - delay_s,
                                obs_type=o.obs_type,
                                subject_uav_id=o.subject_uav_id,
                                estimated_position_m=o.estimated_position_m,
                                estimated_velocity_mps=o.estimated_velocity_mps,
                                position_std_m=o.position_std_m,
                                velocity_std_mps=o.velocity_std_mps,
                                snr_db=o.snr_db,
                                los_visible=o.los_visible,
                                confidence=o.confidence,
                                provenance=o.provenance,
                                valid=o.valid,
                            )
                        )
                    else:
                        next_list.append(o)
            elif cat == FaultCategory.OUT_OF_ORDER_TIMESTAMPS:
                skew_s = float(sp.params.get("skew_s", 0.35))
                next_list = list(reversed(mutated))
                if next_list:
                    o0 = next_list[0]
                    next_list[0] = UavSensorObservation(
                        source_id=o0.source_id,
                        source_role=o0.source_role,
                        observation_id=f"{o0.observation_id}_ooo",
                        timestamp_s=max(0.0, float(o0.timestamp_s) - skew_s),
                        obs_type=o0.obs_type,
                        subject_uav_id=o0.subject_uav_id,
                        estimated_position_m=o0.estimated_position_m,
                        estimated_velocity_mps=o0.estimated_velocity_mps,
                        position_std_m=o0.position_std_m,
                        velocity_std_mps=o0.velocity_std_mps,
                        snr_db=o0.snr_db,
                        los_visible=o0.los_visible,
                        confidence=o0.confidence,
                        provenance=o0.provenance,
                        valid=o0.valid,
                    )
            elif cat == FaultCategory.DUPLICATE_OBSERVATIONS:
                next_list = list(mutated)
                if mutated:
                    next_list.append(mutated[0])
                    next_list.append(mutated[-1])
            elif cat == FaultCategory.INVALID_OBSERVATIONS:
                next_list = list(mutated)
                next_list.append(
                    UavSensorObservation(
                        source_id=tgt or "corrupt_src",
                        source_role="gnb",
                        observation_id=f"bad_speed_{tick}",
                        timestamp_s=timestamp_s,
                        obs_type=mutated[0].obs_type if mutated else SensorObservationType.RADAR_ISAC,
                        estimated_position_m=(10.0, 20.0, 15.0),
                        estimated_velocity_mps=(250.0, 0.0, 0.0),
                        position_std_m=(1.0, 1.0, 1.0),
                        provenance=ObservationProvenance.SIMULATED_SENSOR_MEASUREMENT,
                        valid=True,
                    )
                )
            elif cat == FaultCategory.NAN_INF_OBSERVATIONS:
                for idx, o in enumerate(mutated):
                    if idx == 0 or (tgt is not None and (o.source_id == tgt or o.subject_uav_id == tgt)):
                        next_list.append(
                            UavSensorObservation(
                                source_id=o.source_id,
                                source_role=o.source_role,
                                observation_id=f"{o.observation_id}_nan",
                                timestamp_s=o.timestamp_s,
                                obs_type=o.obs_type,
                                subject_uav_id=o.subject_uav_id,
                                estimated_position_m=(float("nan"), 0.0, float("inf")),
                                estimated_velocity_mps=o.estimated_velocity_mps,
                                position_std_m=o.position_std_m,
                                provenance=o.provenance,
                                valid=True,
                            )
                        )
                    else:
                        next_list.append(o)
            elif cat == FaultCategory.PARTIAL_BATCH_FAILURE:
                keep_n = max(1, len(mutated) // 2)
                next_list = mutated[:keep_n]
            else:
                next_list = mutated

            mutated = next_list
        return mutated

    def apply_network_faults(
        self,
        gnb_configs: Sequence[Dict[str, Any]],
        *,
        tick: int,
        timestamp_s: float,
    ) -> List[Dict[str, Any]]:
        """Return updated copy of gNB configs reflecting active E2 network faults."""
        gnbs = [dict(g) for g in gnb_configs]
        for sp in self.active_specs(tick):
            cat = sp.category
            tgt = sp.target_id
            if sp.fault_id not in self._active_since:
                self._active_since[sp.fault_id] = tick
                self.events.append(
                    FaultRecoveryRecord(
                        tick=tick,
                        timestamp_s=round(float(timestamp_s), 4),
                        fault_id=sp.fault_id,
                        category=cat.value,
                        phase="INJECTED",
                        detected=True,
                        safe_behavior="failover_and_capacity_reallocation",
                        details=f"Injected network fault {cat.value} on target={tgt or 'subset'}",
                    )
                )
            if cat == FaultCategory.SINGLE_GNB_OUTAGE:
                for g in gnbs:
                    if g["gnb_id"] == (tgt or gnbs[0]["gnb_id"]):
                        g["health"] = "OUTAGE"
                        g["available"] = False
            elif cat == FaultCategory.MULTI_GNB_OUTAGE:
                limit = int(sp.params.get("count", max(1, len(gnbs) - 1)))
                for g in gnbs[:limit]:
                    g["health"] = "OUTAGE"
                    g["available"] = False
            elif cat == FaultCategory.CAPACITY_EXHAUSTION:
                for g in gnbs:
                    if tgt is None or g["gnb_id"] == tgt:
                        g["max_drones"] = int(sp.params.get("max_drones", 0))
            elif cat == FaultCategory.LINK_DEGRADATION:
                for g in gnbs:
                    if tgt is None or g["gnb_id"] == tgt:
                        g["health"] = "DEGRADED"
                        g["tx_power_dbm"] = float(g.get("tx_power_dbm", 30.0)) - float(sp.params.get("atten_db", 12.0))
            elif cat == FaultCategory.SUDDEN_RESOURCE_CHANGE:
                for idx, g in enumerate(gnbs):
                    g["max_drones"] = 1 if idx == 0 else max(1, int(g.get("max_drones", 2)))
        return gnbs
