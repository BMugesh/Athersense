"""Explicit lifecycle and timestep validation for DigitalTwinSession."""

from __future__ import annotations

import math
from typing import Dict, Set

from network_intelligence.phase8_5.session.session_config import SessionLifecycleState


class InvalidLifecycleTransitionError(RuntimeError):
    """Raised when an invalid session lifecycle operation is requested."""


class InvalidTimestepError(ValueError):
    """Raised when `step(dt_s)` receives an invalid or excessive timestep."""


ALLOWED_LIFECYCLE_TRANSITIONS: Dict[SessionLifecycleState, Set[SessionLifecycleState]] = {
    SessionLifecycleState.CREATED: {
        SessionLifecycleState.INITIALIZED,
        SessionLifecycleState.STOPPED,
        SessionLifecycleState.FAILED,
    },
    SessionLifecycleState.INITIALIZED: {
        SessionLifecycleState.RUNNING,
        SessionLifecycleState.PAUSED,
        SessionLifecycleState.STOPPED,
        SessionLifecycleState.FAILED,
    },
    SessionLifecycleState.RUNNING: {
        SessionLifecycleState.RUNNING,
        SessionLifecycleState.PAUSED,
        SessionLifecycleState.STOPPED,
        SessionLifecycleState.FAILED,
    },
    SessionLifecycleState.PAUSED: {
        SessionLifecycleState.RUNNING,
        SessionLifecycleState.PAUSED,
        SessionLifecycleState.STOPPED,
        SessionLifecycleState.FAILED,
    },
    SessionLifecycleState.STOPPED: set(),  # Stopped session cannot silently resume; must reset().
    SessionLifecycleState.FAILED: set(),  # Failed session must call reset() before restarting.
}


def validate_lifecycle_transition(
    current: SessionLifecycleState,
    target: SessionLifecycleState,
) -> None:
    allowed = ALLOWED_LIFECYCLE_TRANSITIONS.get(current, set())
    if target not in allowed:
        raise InvalidLifecycleTransitionError(
            f"Invalid lifecycle transition from {current.value} to {target.value}."
        )


def validate_step_allowed(current: SessionLifecycleState) -> None:
    if current in (
        SessionLifecycleState.INITIALIZED,
        SessionLifecycleState.RUNNING,
        SessionLifecycleState.PAUSED,
    ):
        return
    raise InvalidLifecycleTransitionError(
        f"Cannot step session while in lifecycle state {current.value}."
    )


def validate_timestep(dt_s: float, min_dt_s: float, max_dt_s: float) -> float:
    if isinstance(dt_s, bool) or not isinstance(dt_s, (int, float)):
        raise InvalidTimestepError(f"dt_s must be numeric, got {type(dt_s).__name__}.")
    val = float(dt_s)
    if not math.isfinite(val):
        raise InvalidTimestepError(f"dt_s must be finite, got {dt_s}.")
    if val < float(min_dt_s) or val > float(max_dt_s):
        raise InvalidTimestepError(
            f"dt_s={val} outside valid bounds [{min_dt_s}, {max_dt_s}]."
        )
    return val
