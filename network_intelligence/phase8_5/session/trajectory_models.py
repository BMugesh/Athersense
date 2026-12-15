"""Motion models, limits, and validated interactive command schemas for Stage 8.5.2."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, Optional, Tuple

Vec3 = Tuple[float, float, float]


class MotionMode(str, Enum):
    """Supported deterministic interactive motion regimes."""

    STATIC = "STATIC"
    LINEAR = "LINEAR"
    CONSTANT_VELOCITY = "CONSTANT_VELOCITY"
    CONSTANT_ACCELERATION = "CONSTANT_ACCELERATION"
    WAYPOINT = "WAYPOINT"
    SMOOTH_TURN = "SMOOTH_TURN"
    CONTROLLED = "CONTROLLED"


class MotionCommandType(str, Enum):
    """Explicit interactive control commands supported by DigitalTwinSession."""

    SET_WAYPOINT = "SET_WAYPOINT"
    SET_VELOCITY = "SET_VELOCITY"
    SET_ACCELERATION = "SET_ACCELERATION"
    CHANGE_SPEED = "CHANGE_SPEED"
    PAUSE_ENTITY = "PAUSE_ENTITY"
    RESUME_ENTITY = "RESUME_ENTITY"
    RESET_ENTITY = "RESET_ENTITY"
    STOP_ENTITY = "STOP_ENTITY"
    SET_ALTITUDE = "SET_ALTITUDE"


@dataclass(frozen=True)
class MotionLimits:
    """Physical envelope guards enforced on interactive entity motion and commands."""

    max_speed_mps: float = 30.0
    max_accel_mps2: float = 8.0
    min_altitude_m: float = 2.0
    max_altitude_m: float = 150.0
    max_turn_rate_rad_s: float = 1.2
    coord_bound_m: float = 1000.0


@dataclass(frozen=True)
class EntityMotionState:
    """Immutable full kinematic state of one evolving digital-twin entity."""

    entity_id: str
    entity_type: str
    trajectory_id: str
    position: Vec3
    velocity: Vec3 = (0.0, 0.0, 0.0)
    acceleration: Vec3 = (0.0, 0.0, 0.0)
    heading_rad: float = 0.0
    orientation_rpy_rad: Vec3 = (0.0, 0.0, 0.0)  # (roll, pitch, yaw)
    speed_mps: float = 0.0
    target_speed_mps: float = 8.0
    motion_mode: MotionMode = MotionMode.WAYPOINT
    target_waypoint: Optional[Vec3] = None
    waypoint_queue: Tuple[Vec3, ...] = ()
    paused: bool = False
    stopped: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return {
            "entity_id": self.entity_id,
            "entity_type": self.entity_type,
            "trajectory_id": self.trajectory_id,
            "position": [round(float(x), 4) for x in self.position],
            "velocity": [round(float(x), 4) for x in self.velocity],
            "acceleration": [round(float(x), 4) for x in self.acceleration],
            "heading_rad": round(float(self.heading_rad), 4),
            "orientation_rpy_rad": [round(float(x), 4) for x in self.orientation_rpy_rad],
            "speed_mps": round(float(self.speed_mps), 4),
            "target_speed_mps": round(float(self.target_speed_mps), 4),
            "motion_mode": self.motion_mode.value,
            "target_waypoint": (
                [round(float(x), 4) for x in self.target_waypoint]
                if self.target_waypoint is not None
                else None
            ),
            "paused": bool(self.paused),
            "stopped": bool(self.stopped),
        }


@dataclass(frozen=True)
class EntityControlCommand:
    """Sequenced deterministic command targeting an interactive digital-twin entity."""

    command_type: MotionCommandType
    entity_id: str = "UAV_01"
    target_pos: Optional[Vec3] = None
    velocity: Optional[Vec3] = None
    acceleration: Optional[Vec3] = None
    speed_mps: Optional[float] = None
    altitude_m: Optional[float] = None
    smooth_turn: bool = True
    clear_existing_queue: bool = True
    command_seq_id: Optional[int] = None
    issued_at_sim_time_s: Optional[float] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "command_seq_id": self.command_seq_id,
            "command_type": self.command_type.value,
            "entity_id": self.entity_id,
            "target_pos": list(self.target_pos) if self.target_pos is not None else None,
            "velocity": list(self.velocity) if self.velocity is not None else None,
            "acceleration": list(self.acceleration) if self.acceleration is not None else None,
            "speed_mps": self.speed_mps,
            "altitude_m": self.altitude_m,
            "smooth_turn": self.smooth_turn,
            "issued_at_sim_time_s": self.issued_at_sim_time_s,
        }
