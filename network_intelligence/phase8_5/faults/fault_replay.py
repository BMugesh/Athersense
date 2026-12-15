"""Deterministic fault replay verification utilities."""

from __future__ import annotations

from typing import Any, Dict, List, Sequence

from network_intelligence.phase8_5.faults.fault_injector import FaultInjector
from network_intelligence.phase8_5.faults.fault_models import FaultSpec


def replay_fault_schedule(
    specs: Sequence[FaultSpec],
    timestamps_s: Sequence[float],
    seed: int = 42,
) -> List[Dict[str, Any]]:
    inj = FaultInjector(seed=seed, specs=specs)
    timeline: List[Dict[str, Any]] = []
    for ts in timestamps_s:
        st, evs = inj.step_schedule(float(ts))
        timeline.append(
            {
                "timestamp_s": float(ts),
                "fault_state": st.to_dict(),
                "events": [e.to_dict() for e in evs],
            }
        )
    return timeline
