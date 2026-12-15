"""Internal state data structures for DigitalTwinSession."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple


@dataclass(frozen=True)
class EntityTruthState:
    """Ground-truth physical entity pose and velocity at a simulation tick."""

    entity_id: str
    entity_type: str
    position: Tuple[float, float, float]
    velocity: Tuple[float, float, float]
    speed_mps: float
    heading_rad: float
    phase_label: str = "cruise"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "entity_id": self.entity_id,
            "entity_type": self.entity_type,
            "position": [round(float(x), 4) for x in self.position],
            "velocity": [round(float(x), 4) for x in self.velocity],
            "speed_mps": round(float(self.speed_mps), 4),
            "heading_rad": round(float(self.heading_rad), 4),
            "phase_label": self.phase_label,
        }


@dataclass(frozen=True)
class GnbNodeState:
    """Configured gNB infrastructure anchor metadata."""

    gnb_id: str
    position: Tuple[float, float, float]
    look_at: Tuple[float, float, float]
    tx_power_dbm: float
    is_primary: bool

    def to_dict(self) -> Dict[str, Any]:
        return {
            "gnb_id": self.gnb_id,
            "position": [round(float(x), 4) for x in self.position],
            "look_at": [round(float(x), 4) for x in self.look_at],
            "tx_power_dbm": float(self.tx_power_dbm),
            "is_primary": bool(self.is_primary),
        }
