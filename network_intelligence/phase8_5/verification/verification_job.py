"""Verification job state and immutable snapshot data models."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from types import MappingProxyType
from typing import Any, Dict, Mapping, Optional, Tuple


class VerificationJobState(str, Enum):
    """Lifecycle states for asynchronous Sionna RT verification jobs."""

    QUEUED = "QUEUED"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


def _freeze_mapping(data: Mapping[str, Any]) -> Mapping[str, Any]:
    """Recursively freeze dicts/lists into immutable read-only structures."""
    frozen: Dict[str, Any] = {}
    for k, v in data.items():
        if isinstance(v, Mapping):
            frozen[str(k)] = _freeze_mapping(v)
        elif isinstance(v, list):
            frozen[str(k)] = tuple(
                _freeze_mapping(item) if isinstance(item, Mapping) else item for item in v
            )
        elif isinstance(v, tuple):
            frozen[str(k)] = tuple(
                _freeze_mapping(item) if isinstance(item, Mapping) else item for item in v
            )
        else:
            frozen[str(k)] = v
    return MappingProxyType(frozen)


@dataclass(frozen=True)
class ImmutableVerificationInput:
    """Immutable snapshot passed to the asynchronous verification worker."""

    session_id: str
    source_sequence_id: int
    simulation_time_s: float
    drone_position: Tuple[float, float, float]
    drone_velocity: Tuple[float, float, float]
    gnb_positions: Mapping[str, Tuple[float, float, float]]
    visibility_summary: Mapping[str, str]
    reason: str = "explicit"
    extra: Mapping[str, Any] = field(default_factory=lambda: MappingProxyType({}))

    @classmethod
    def from_raw(
        cls,
        *,
        session_id: str,
        source_sequence_id: int,
        simulation_time_s: float,
        drone_position: Tuple[float, float, float],
        drone_velocity: Tuple[float, float, float] = (0.0, 0.0, 0.0),
        gnb_positions: Optional[Mapping[str, Tuple[float, float, float]]] = None,
        visibility_summary: Optional[Mapping[str, str]] = None,
        reason: str = "explicit",
        extra: Optional[Mapping[str, Any]] = None,
    ) -> "ImmutableVerificationInput":
        pos = (float(drone_position[0]), float(drone_position[1]), float(drone_position[2]))
        vel = (float(drone_velocity[0]), float(drone_velocity[1]), float(drone_velocity[2]))
        frozen_gnbs = MappingProxyType(
            {
                str(k): (float(v[0]), float(v[1]), float(v[2]))
                for k, v in (gnb_positions or {}).items()
            }
        )
        frozen_vis = MappingProxyType(
            {str(k): str(v) for k, v in (visibility_summary or {}).items()}
        )
        frozen_extra = _freeze_mapping(extra or {})
        return cls(
            session_id=str(session_id),
            source_sequence_id=int(source_sequence_id),
            simulation_time_s=float(simulation_time_s),
            drone_position=pos,
            drone_velocity=vel,
            gnb_positions=frozen_gnbs,
            visibility_summary=frozen_vis,
            reason=str(reason),
            extra=frozen_extra,
        )


@dataclass(frozen=True)
class VerificationJob:
    """Metadata tracking a queued, running, or terminal verification job."""

    job_id: str
    session_id: str
    source_sequence_id: int
    simulation_time_s: float
    state: VerificationJobState
    created_wall_time_s: float
    started_wall_time_s: Optional[float] = None
    finished_wall_time_s: Optional[float] = None
    dedup_key: str = ""
    error_message: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "job_id": self.job_id,
            "session_id": self.session_id,
            "source_sequence_id": self.source_sequence_id,
            "simulation_time_s": round(self.simulation_time_s, 4),
            "state": self.state.value,
            "created_wall_time_s": round(self.created_wall_time_s, 4),
            "started_wall_time_s": (
                round(self.started_wall_time_s, 4)
                if self.started_wall_time_s is not None
                else None
            ),
            "finished_wall_time_s": (
                round(self.finished_wall_time_s, 4)
                if self.finished_wall_time_s is not None
                else None
            ),
            "error_message": self.error_message,
        }
