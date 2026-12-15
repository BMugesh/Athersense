"""Stage 8.5.1 + 8.5.2 unified DigitalTwinSession package."""

from network_intelligence.phase8_5.session.digital_twin_session import DigitalTwinSession
from network_intelligence.phase8_5.session.entity_controller import InteractiveEntityController
from network_intelligence.phase8_5.session.motion_integrator import integrate_entity_motion
from network_intelligence.phase8_5.session.session_clock import SessionClock, SessionClockError
from network_intelligence.phase8_5.session.session_config import (
    EntitySpec,
    SessionConfig,
    SessionLifecycleState,
    SessionMode,
    WaypointNode,
)
from network_intelligence.phase8_5.session.session_events import SessionEvent, SessionEventLog
from network_intelligence.phase8_5.session.session_snapshot import TwinSnapshot
from network_intelligence.phase8_5.session.session_state import EntityTruthState, GnbNodeState
from network_intelligence.phase8_5.session.session_validation import (
    InvalidLifecycleTransitionError,
    InvalidTimestepError,
)
from network_intelligence.phase8_5.session.trajectory_models import (
    EntityControlCommand,
    EntityMotionState,
    MotionCommandType,
    MotionLimits,
    MotionMode,
)
from network_intelligence.phase8_5.session.trajectory_validation import (
    InvalidMotionCommandError,
    validate_command,
)

__all__ = [
    "SessionLifecycleState",
    "SessionMode",
    "WaypointNode",
    "EntitySpec",
    "SessionConfig",
    "SessionClock",
    "SessionClockError",
    "SessionEvent",
    "SessionEventLog",
    "TwinSnapshot",
    "EntityTruthState",
    "GnbNodeState",
    "InvalidLifecycleTransitionError",
    "InvalidTimestepError",
    "DigitalTwinSession",
    "InteractiveEntityController",
    "integrate_entity_motion",
    "EntityControlCommand",
    "EntityMotionState",
    "MotionCommandType",
    "MotionLimits",
    "MotionMode",
    "InvalidMotionCommandError",
    "validate_command",
]
