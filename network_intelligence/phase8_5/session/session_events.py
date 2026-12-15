"""Bounded session event record and append-only ring buffer."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from typing import Any, Deque, Dict, List, Optional


@dataclass(frozen=True)
class SessionEvent:
    """Structured event recorded during the digital twin session lifecycle."""

    sequence_id: int
    simulation_time_s: float
    event_type: str
    message: str
    severity: str = "info"
    source: str = "session"
    details: Optional[Dict[str, Any]] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "sequence_id": self.sequence_id,
            "simulation_time_s": round(self.simulation_time_s, 4),
            "event_type": self.event_type,
            "severity": self.severity,
            "source": self.source,
            "message": self.message,
            "details": dict(self.details) if self.details else {},
        }


class SessionEventLog:
    """Bounded FIFO ring buffer for session events."""

    def __init__(self, max_events: int = 256) -> None:
        self._max_events = max(16, int(max_events))
        self._events: Deque[SessionEvent] = deque(maxlen=self._max_events)

    def record(self, event: SessionEvent) -> None:
        self._events.append(event)

    def list_events(self, limit: int = 50) -> List[SessionEvent]:
        if limit <= 0:
            return []
        items = list(self._events)
        return items[-int(limit) :]

    def latest(self) -> Optional[SessionEvent]:
        return self._events[-1] if self._events else None

    def clear(self) -> None:
        self._events.clear()

    def __len__(self) -> int:
        return len(self._events)
