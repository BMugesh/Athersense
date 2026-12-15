"""Immutable versioned snapshots emitted on every DigitalTwinSession tick."""

from __future__ import annotations

from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Dict, Iterable, Mapping, Optional, Tuple


def _freeze_value(val: Any) -> Any:
    if isinstance(val, Mapping):
        return MappingProxyType({str(k): _freeze_value(v) for k, v in val.items()})
    if isinstance(val, (list, tuple)):
        return tuple(_freeze_value(x) for x in val)
    return val


def _unfreeze_value(val: Any) -> Any:
    if isinstance(val, Mapping):
        return {str(k): _unfreeze_value(v) for k, v in val.items()}
    if isinstance(val, tuple):
        return [_unfreeze_value(x) for x in val]
    return val


@dataclass(frozen=True)
class TwinSnapshot:
    """Immutable, versioned DigitalTwinSession snapshot containing all 14 core fields."""

    session_id: str
    sequence_id: int
    simulation_time_s: float
    wall_time_timestamp: float
    environment_version: str
    lifecycle_state: str
    mode: str
    source_record_mapping: Mapping[str, Any]
    gnb_nodes: Tuple[Mapping[str, Any], ...]
    entity_states: Tuple[Mapping[str, Any], ...]
    geometric_visibility: Mapping[str, Any]
    link_states: Mapping[str, Any]
    sensing_state: Mapping[str, Any]
    fused_tracks: Tuple[Mapping[str, Any], ...]
    predictions: Mapping[str, Any]
    decisions: Mapping[str, Any]
    fault_state: Mapping[str, Any]
    verification_state: Mapping[str, Any]
    event_history: Tuple[Mapping[str, Any], ...]

    @classmethod
    def build(
        cls,
        *,
        session_id: str,
        sequence_id: int,
        simulation_time_s: float,
        wall_time_timestamp: float,
        environment_version: str,
        lifecycle_state: str,
        mode: str,
        source_record_mapping: Optional[Mapping[str, Any]] = None,
        gnb_nodes: Iterable[Mapping[str, Any]] = (),
        entity_states: Iterable[Mapping[str, Any]] = (),
        geometric_visibility: Optional[Mapping[str, Any]] = None,
        link_states: Optional[Mapping[str, Any]] = None,
        sensing_state: Optional[Mapping[str, Any]] = None,
        fused_tracks: Iterable[Mapping[str, Any]] = (),
        predictions: Optional[Mapping[str, Any]] = None,
        decisions: Optional[Mapping[str, Any]] = None,
        fault_state: Optional[Mapping[str, Any]] = None,
        verification_state: Optional[Mapping[str, Any]] = None,
        event_history: Iterable[Mapping[str, Any]] = (),
    ) -> "TwinSnapshot":
        return cls(
            session_id=str(session_id),
            sequence_id=int(sequence_id),
            simulation_time_s=float(simulation_time_s),
            wall_time_timestamp=float(wall_time_timestamp),
            environment_version=str(environment_version),
            lifecycle_state=str(lifecycle_state),
            mode=str(mode),
            source_record_mapping=_freeze_value(source_record_mapping or {}),
            gnb_nodes=tuple(_freeze_value(g) for g in gnb_nodes),
            entity_states=tuple(_freeze_value(e) for e in entity_states),
            geometric_visibility=_freeze_value(geometric_visibility or {}),
            link_states=_freeze_value(link_states or {}),
            sensing_state=_freeze_value(sensing_state or {}),
            fused_tracks=tuple(_freeze_value(t) for t in fused_tracks),
            predictions=_freeze_value(predictions or {}),
            decisions=_freeze_value(decisions or {}),
            fault_state=_freeze_value(fault_state or {}),
            verification_state=_freeze_value(verification_state or {}),
            event_history=tuple(_freeze_value(ev) for ev in event_history),
        )

    def to_dict(self) -> Dict[str, Any]:
        """Serialize snapshot into fresh plain Python containers (safe from internal mutation)."""
        return {
            "session_id": self.session_id,
            "sequence_id": self.sequence_id,
            "simulation_time_s": round(self.simulation_time_s, 4),
            "wall_time_timestamp": round(self.wall_time_timestamp, 4),
            "environment_version": self.environment_version,
            "lifecycle_state": self.lifecycle_state,
            "mode": self.mode,
            "source_record_mapping": _unfreeze_value(self.source_record_mapping),
            "gnb_nodes": _unfreeze_value(self.gnb_nodes),
            "entity_states": _unfreeze_value(self.entity_states),
            "geometric_visibility": _unfreeze_value(self.geometric_visibility),
            "link_states": _unfreeze_value(self.link_states),
            "sensing_state": _unfreeze_value(self.sensing_state),
            "fused_tracks": _unfreeze_value(self.fused_tracks),
            "predictions": _unfreeze_value(self.predictions),
            "decisions": _unfreeze_value(self.decisions),
            "fault_state": _unfreeze_value(self.fault_state),
            "verification_state": _unfreeze_value(self.verification_state),
            "event_history": _unfreeze_value(self.event_history),
        }
