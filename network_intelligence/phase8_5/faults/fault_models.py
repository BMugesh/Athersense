"""Deterministic fault models and event records (strictly labeled as simulation faults)."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple


class FaultType(str, Enum):
    BUILDING_BLOCKAGE = "BUILDING_BLOCKAGE"
    SUDDEN_LOS_TO_NLOS = "SUDDEN_LOS_TO_NLOS"
    PRIMARY_GNB_LOSS = "PRIMARY_GNB_LOSS"
    BACKUP_GNB_LOSS = "BACKUP_GNB_LOSS"
    TELEMETRY_DROPOUT = "TELEMETRY_DROPOUT"
    DELAYED_TELEMETRY = "DELAYED_TELEMETRY"
    OUT_OF_ORDER_TELEMETRY = "OUT_OF_ORDER_TELEMETRY"
    SENSOR_CONFIDENCE_DEGRADATION = "SENSOR_CONFIDENCE_DEGRADATION"
    LINK_QUALITY_DEGRADATION = "LINK_QUALITY_DEGRADATION"
    RECOVERY_RESTORATION = "RECOVERY_RESTORATION"


@dataclass(frozen=True)
class FaultSpec:
    fault_id: str
    fault_type: FaultType
    start_time_s: float
    duration_s: float
    target_entity: str  # "gNB_primary" | "gNB_backup" | "comm" | "sensing" | "uav_1"
    seed: int = 42
    snr_penalty_db: float = 14.0
    delay_s: float = 1.25
    conf_multiplier: float = 0.45
    link_quality_multiplier: float = 0.40
    description: str = ""

    @property
    def end_time_s(self) -> float:
        return float(self.start_time_s) + max(0.0, float(self.duration_s))

    def is_active(self, sim_time_s: float) -> bool:
        t = float(sim_time_s)
        return float(self.start_time_s) - 1e-9 <= t < self.end_time_s - 1e-9

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["fault_type"] = self.fault_type.value
        d["end_time_s"] = self.end_time_s
        return d


@dataclass(frozen=True)
class FaultEvent:
    event_type: str  # "FAULT_STARTED" | "FAULT_ENDED"
    fault_id: str
    fault_type: str
    simulation_time_s: float
    target_entity: str
    is_simulation_fault: bool = True
    message: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class ActiveFaultState:
    is_simulation_fault: bool = True
    active_count: int = 0
    active_faults: Tuple[Dict[str, Any], ...] = ()
    affected_entities: Tuple[str, ...] = ()
    restored_recently: Tuple[str, ...] = ()

    def to_dict(self) -> Dict[str, Any]:
        return {
            "is_simulation_fault": self.is_simulation_fault,
            "active_count": self.active_count,
            "active_faults": list(self.active_faults),
            "affected_entities": list(self.affected_entities),
            "restored_recently": list(self.restored_recently),
        }
