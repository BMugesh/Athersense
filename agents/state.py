"""Typed shared state schema for the LangGraph supervisory agent workflow."""

from __future__ import annotations

from typing import Any, Dict, List, TypedDict


class SupervisoryState(TypedDict, total=False):
    scenario_id: str
    trajectory_id: str
    timestamp_s: float
    drone_state: Dict[str, Any]
    channel_snapshot: Dict[str, Any]
    recent_history: List[Dict[str, Any]]
    prediction_snapshot: Dict[str, Any]
    controller_state: Dict[str, Any]
    recent_decisions: List[Dict[str, Any]]
    beam_candidates: List[Dict[str, Any]]
    channel_report: Dict[str, Any]
    prediction_report: Dict[str, Any]
    strategy_report: Dict[str, Any]
    recovery_report: Dict[str, Any]
    supervisory_summary: Dict[str, Any]
    # Phase 8.4 optional closed-loop ISAC orchestration fields (backward compatible)
    sensing_tracks: List[Dict[str, Any]]
    three_state_advisory: Dict[str, Any]
    latest_decision_record: Dict[str, Any]
    outcome_verification: Dict[str, Any]
    # Phase 8.7 hierarchical multi-agent coordination fields (backward compatible)
    request_id: str
    sensing_meta: Dict[str, Any]
    sensing_report: Dict[str, Any]
    specialist_reports: List[Dict[str, Any]]
    coordination_report: Dict[str, Any]
    supervisory_decision: Dict[str, Any]
    injected_faults: Dict[str, str]
    cancelled: bool
