"""Session configuration, lifecycle states, and execution mode definitions."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple


class SessionLifecycleState(str, Enum):
    """Explicit lifecycle states for DigitalTwinSession."""

    CREATED = "CREATED"
    INITIALIZED = "INITIALIZED"
    RUNNING = "RUNNING"
    PAUSED = "PAUSED"
    STOPPED = "STOPPED"
    FAILED = "FAILED"


class SessionMode(str, Enum):
    """Supported initial operating modes for DigitalTwinSession."""

    PAIRED_CACHE_LIVE = "PAIRED_CACHE_LIVE"
    INTERACTIVE_GEOMETRIC_TWIN = "INTERACTIVE_GEOMETRIC_TWIN"


@dataclass(frozen=True)
class WaypointNode:
    """Deterministic waypoint used in INTERACTIVE_GEOMETRIC_TWIN mode."""

    position: Tuple[float, float, float]
    duration_s: float
    mode: str = "linear"
    label: str = "cruise"


@dataclass(frozen=True)
class EntitySpec:
    """Deterministic entity definition for interactive twin simulation."""

    entity_id: str = "UAV_01"
    entity_type: str = "uav"
    start_pos: Tuple[float, float, float] = (50.0, 20.0, 22.0)
    waypoints: Tuple[WaypointNode, ...] = (
        WaypointNode(position=(-25.0, 45.0, 22.0), duration_s=10.0, mode="linear", label="approach"),
        WaypointNode(position=(-80.0, 80.0, 24.0), duration_s=10.0, mode="linear", label="corridor"),
    )


@dataclass(frozen=True)
class SessionConfig:
    """Configuration for DigitalTwinSession initialization and stepping."""

    session_id: Optional[str] = None
    mode: SessionMode = SessionMode.PAIRED_CACHE_LIVE
    scenario_id: str = "p8_3_1_heldout_backup_viable_blockage"
    execution_mode: str = "controlled_auto"
    default_dt_s: float = 0.25
    min_dt_s: float = 0.01
    max_dt_s: float = 2.0
    max_event_history: int = 256
    fault_seed: int = 42
    max_reflection_candidates: int = 6
    max_facade_range_m: float = 150.0
    enable_async_verification: bool = True
    periodic_verification_ticks: int = 0
    entities: Tuple[EntitySpec, ...] = field(default_factory=lambda: (EntitySpec(),))
    custom_environment_path: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "session_id": self.session_id,
            "mode": self.mode.value,
            "scenario_id": self.scenario_id,
            "execution_mode": self.execution_mode,
            "default_dt_s": self.default_dt_s,
            "min_dt_s": self.min_dt_s,
            "max_dt_s": self.max_dt_s,
            "max_event_history": self.max_event_history,
            "fault_seed": self.fault_seed,
            "enable_async_verification": self.enable_async_verification,
            "periodic_verification_ticks": self.periodic_verification_ticks,
            "entity_ids": [e.entity_id for e in self.entities],
        }
