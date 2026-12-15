"""Explainable DecisionRecord schemas & bounded audit log for closed-loop orchestration."""

from __future__ import annotations

from collections import deque
from dataclasses import asdict, dataclass, field
from typing import Any, Deque, Dict, List, Optional


@dataclass
class ActionOutcomeRecord:
    """Post-action verification measurement recorded at t + 1 / recovery check."""

    verified_at_timestamp_s: float
    pre_action_snr_db: Optional[float]
    post_action_snr_db: Optional[float]
    delta_snr_db: Optional[float]
    outage_occurred: bool
    outcome_label: str  # "IMPROVED" | "NEUTRAL" | "REGRESSED" | "RECOVERY_SUCCESS" | "RECOVERY_FAILED"
    adaptation_applied: Optional[str] = None
    counterfactual_snr_db: Optional[float] = None
    counterfactual_gain_db: Optional[float] = None
    environmental_shift_db: Optional[float] = None


@dataclass
class DecisionRecord:
    """Full audit record explaining why an orchestration decision was chosen or rejected."""

    decision_id: str
    timestamp_s: float
    frame_id: int
    execution_mode: str  # "dry_run" | "advisory_only" | "controlled_auto"
    state_summary: Dict[str, Any]
    predictions: Dict[str, Any]
    confidence: float
    uncertainty_m: Optional[float]
    available_actions: List[str]
    selected_action: str
    target_gnb_idx: Optional[int]
    target_gnb_id: Optional[str]
    target_beam_idx: Optional[int]
    recommended_sensing_cadence: str
    sensing_overhead_fraction: float
    rejected_alternatives: List[Dict[str, str]]
    rationale_bullets: List[str]
    execution_status: str  # "EXECUTED" | "SKIPPED_DRY_RUN" | "ADVISORY_ONLY" | "REJECTED" | "ROLLED_BACK"
    decision_latency_ms: float
    action_execution_latency_ms: float = 0.0
    post_action_verification: Optional[ActionOutcomeRecord] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class DecisionAuditLog:
    """Bounded ring buffer preserving explainable decisions without unbounded RAM growth."""

    def __init__(self, maxlen: int = 500) -> None:
        self._records: Deque[DecisionRecord] = deque(maxlen=max(10, int(maxlen)))
        self._seq = 1

    def next_id(self) -> str:
        did = f"DEC-{self._seq:06d}"
        self._seq += 1
        return did

    def append(self, rec: DecisionRecord) -> None:
        self._records.append(rec)

    def latest(self) -> Optional[DecisionRecord]:
        return self._records[-1] if self._records else None

    def list_recent(self, limit: int = 50) -> List[Dict[str, Any]]:
        items = list(self._records)[-max(1, int(limit)) :]
        return [r.to_dict() for r in items]

    def clear(self) -> None:
        self._records.clear()
        self._seq = 1

    def __len__(self) -> int:
        return len(self._records)
