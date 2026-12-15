"""Deterministic simulation clock owned strictly by DigitalTwinSession."""

from __future__ import annotations

import math
from typing import Tuple


class SessionClockError(ValueError):
    """Raised on invalid or non-monotonic clock advancement."""


class SessionClock:
    """Authoritative monotonic simulation clock with transactional staging."""

    def __init__(self, initial_time_s: float = 0.0, initial_sequence_id: int = 0) -> None:
        self._simulation_time_s: float = float(initial_time_s)
        self._sequence_id: int = int(initial_sequence_id)

    @property
    def simulation_time_s(self) -> float:
        return self._simulation_time_s

    @property
    def sequence_id(self) -> int:
        return self._sequence_id

    def preview_advance(self, dt_s: float) -> Tuple[int, float]:
        """Compute next `(sequence_id, simulation_time_s)` without mutating the clock."""
        if isinstance(dt_s, bool) or not isinstance(dt_s, (int, float)):
            raise SessionClockError(f"dt_s must be numeric, got {type(dt_s).__name__}.")
        dt_val = float(dt_s)
        if not math.isfinite(dt_val) or dt_val <= 0.0:
            raise SessionClockError(f"dt_s must be finite and > 0, got {dt_s}.")
        next_seq = self._sequence_id + 1
        next_time = round(self._simulation_time_s + dt_val, 9)
        if next_time <= self._simulation_time_s:
            raise SessionClockError("dt_s underflowed simulation time precision.")
        return next_seq, next_time

    def commit(self, next_seq: int, next_time_s: float) -> None:
        """Atomically commit a staged tick advance."""
        if next_seq != self._sequence_id + 1:
            raise SessionClockError(
                f"Non-monotonic sequence commit: expected {self._sequence_id + 1}, got {next_seq}."
            )
        if next_time_s <= self._simulation_time_s:
            raise SessionClockError(
                f"Non-monotonic simulation time commit: {next_time_s} <= {self._simulation_time_s}."
            )
        self._sequence_id = int(next_seq)
        self._simulation_time_s = float(next_time_s)

    def reset(self, initial_time_s: float = 0.0, initial_sequence_id: int = 0) -> None:
        self._simulation_time_s = float(initial_time_s)
        self._sequence_id = int(initial_sequence_id)
