"""Typed inter-agent structured message protocol for Phase 8.7 hierarchical intelligence."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional


@dataclass(frozen=True)
class SpecialistReport:
    """Typed output contract for all Level 1 specialist agents."""

    agent_id: str
    level: int  # 1 = Specialist, 2 = Coordination, 3 = Supervisory
    role: str
    status: str  # "OK" | "DEGRADED" | "TIMEOUT" | "FAILED" | "CANCELLED"
    confidence: float
    recommended_action: str  # "MAINTAIN" | "CHANGE_BEAM" | "HANDOVER_PREPARE" | "SWITCH_LINK" | "RECOVERY_MODE" | "RETURN_TO_PREFERRED" | "ESCALATE"
    target_gnb_id: Optional[str] = None
    target_beam_idx: Optional[int] = None
    evidence_refs: List[str] = field(default_factory=list)
    constraints_checked: List[str] = field(default_factory=list)
    error: Optional[str] = None
    latency_ms: float = 0.0
    summary: str = ""
    payload: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class CoordinationProposal:
    """Typed output contract for Level 2 Coordination Agent."""

    status: str  # "OK" | "CONFLICT_RESOLVED" | "INSUFFICIENT_EVIDENCE" | "DEGRADED"
    selected_action: str
    target_gnb_id: Optional[str]
    target_beam_idx: Optional[int]
    combined_confidence: float
    conflicts_detected: List[Dict[str, str]] = field(default_factory=list)
    missing_evidence: List[str] = field(default_factory=list)
    deduplicated_actions: List[str] = field(default_factory=list)
    failed_agents: List[str] = field(default_factory=list)
    evidence_refs: List[str] = field(default_factory=list)
    rationale: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class SupervisoryDecision:
    """Typed output contract for Level 3 Supervisory Agent."""

    request_id: str
    timestamp_s: float
    alert_level: str  # "GREEN" | "AMBER" | "RED"
    policy_approved: bool
    approved_action: str
    target_gnb_id: Optional[str]
    target_beam_idx: Optional[int]
    confidence: float
    escalation_required: bool
    escalation_reason: Optional[str]
    deterministic_fallback_used: bool
    llm_in_critical_loop: bool
    verification_status: str
    audit_trace: List[Dict[str, Any]] = field(default_factory=list)
    summary: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)
