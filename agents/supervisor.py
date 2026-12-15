"""Level 3 Supervisory Coordinator — enforces policy, verifies outcomes, escalates, and audits."""

from __future__ import annotations

import math
from typing import Any, Dict, List

from agents.protocol import SupervisoryDecision
from agents.state import SupervisoryState


def coordinate_summary(state: SupervisoryState) -> Dict[str, Any]:
    ch = state.get("channel_report", {}) or {}
    pr = state.get("prediction_report", {}) or {}
    st = state.get("strategy_report", {}) or {}
    rc = state.get("recovery_report", {}) or {}
    ss = state.get("sensing_report", {}) or {}
    coord = state.get("coordination_report", {}) or {}
    ctrl = state.get("controller_state", {}) or {}
    ver = state.get("outcome_verification") or {}

    risk_tier = pr.get("risk_tier", "LOW")
    rec_status = rc.get("recovery_status", "HEALTHY_OR_RECOVERED")

    if rec_status == "OUTAGE_ACTIVE_ESCALATE" or risk_tier == "CRITICAL":
        alert_level = "RED"
    elif risk_tier == "ELEVATED" or rec_status in ("RECOVERY_INCOMPLETE", "OSCILLATION_WARNING"):
        alert_level = "AMBER"
    else:
        alert_level = "GREEN"

    # Level 3 Policy Enforcement over Level 2 CoordinationProposal
    prop_action = str(coord.get("selected_action", "MAINTAIN"))
    target_gnb = coord.get("target_gnb_id")
    target_beam = coord.get("target_beam_idx")
    comb_conf = float(coord.get("combined_confidence", 0.65) or 0.65)
    failed_agents: List[str] = list(coord.get("failed_agents", []) or [])
    conflicts: List[Dict[str, str]] = list(coord.get("conflicts_detected", []) or [])

    ver_label = str(ver.get("outcome_label", "NONE")) if isinstance(ver, dict) else "NONE"
    ver_failed = ver_label in ("REGRESSED", "RECOVERY_FAILED")

    policy_approved = True
    approved_action = prop_action
    escalation_required = False
    escalation_reason = None
    det_fallback = bool(failed_agents)

    ch_snap = state.get("channel_snapshot", {}) or {}
    bk_snr_raw = ch_snap.get("backup_best_beam_snr_db", ch_snap.get("backup_snr_proxy_db"))
    bk_snr = float(bk_snr_raw) if bk_snr_raw is not None and math.isfinite(float(bk_snr_raw)) else float("nan")
    bk_los = ch_snap.get("backup_los_available")

    if prop_action == "SWITCH_LINK":
        if bk_los is False or (not math.isfinite(bk_snr)) or bk_snr < 8.0:
            policy_approved = False
            approved_action = "MAINTAIN"
            escalation_required = True
            escalation_reason = "Supervisory policy blocked SWITCH_LINK: backup link unverified or blocked."
        elif comb_conf < 0.50:
            policy_approved = False
            approved_action = "HANDOVER_PREPARE"
            escalation_reason = f"Combined confidence {comb_conf:.2f} < 0.50 policy floor; downgraded to HANDOVER_PREPARE."

    if rec_status == "OUTAGE_ACTIVE_ESCALATE" or ver_failed or prop_action == "ESCALATE":
        escalation_required = True
        if escalation_reason is None:
            escalation_reason = (
                f"Outcome verification {ver_label} failed"
                if ver_failed
                else f"Active recovery escalation ({rec_status})"
            )
        if alert_level == "GREEN":
            alert_level = "AMBER"

    if failed_agents and escalation_reason is None:
        escalation_required = True
        escalation_reason = f"Specialist agent failure/timeout isolated: {failed_agents}; deterministic fallback active."

    unified_narrative = (
        f"[{alert_level}] Scenario {state.get('scenario_id', 'N/A')} @ t={float(state.get('timestamp_s', 0.0)):.2f}s | "
        f"Channel: {ch.get('regime', 'UNKNOWN')} (LoS={ch.get('los_available')}) | "
        f"Forecast: {risk_tier} risk (P_deg={pr.get('degradation_prob', 0.0):.2f}, P_out={pr.get('outage_prob', 0.0):.2f}) | "
        f"Controller: {ctrl.get('last_action', 'MAINTAIN')} on {ctrl.get('serving_gnb_id', 'gNB_primary')} "
        f"B{int(ctrl.get('serving_beam_idx', 0)):02d} | "
        f"Advisory: {st.get('posture', 'NOMINAL')} | Recovery: {rec_status}."
    )
    dec_rec = state.get("latest_decision_record") or {}
    if dec_rec.get("selected_action"):
        unified_narrative += f" | ClosedLoop: {dec_rec['selected_action']} ({dec_rec.get('execution_status', 'N/A')})."
    if conflicts:
        unified_narrative += f" | ConflictsResolved={len(conflicts)}."
    if escalation_required:
        unified_narrative += f" | ESCALATE: {escalation_reason}"

    audit_trace: List[Dict[str, Any]] = [
        {"level": 1, "agent": s.get("agent_id"), "status": s.get("status"), "action": s.get("recommended_action"), "conf": s.get("confidence")}
        for s in (state.get("specialist_reports") or [])
    ]
    audit_trace.append({
        "level": 2,
        "agent": "CoordinationAgent",
        "status": coord.get("status", "OK"),
        "action": prop_action,
        "conflicts": len(conflicts),
    })
    audit_trace.append({
        "level": 3,
        "agent": "SupervisoryCoordinator",
        "status": "ESCALATED" if escalation_required else "APPROVED",
        "action": approved_action,
        "policy_approved": policy_approved,
    })

    sup_dec = SupervisoryDecision(
        request_id=str(state.get("request_id", f"req_{state.get('timestamp_s', 0.0)}")),
        timestamp_s=float(state.get("timestamp_s", 0.0)),
        alert_level=alert_level,
        policy_approved=policy_approved,
        approved_action=approved_action,
        target_gnb_id=target_gnb,
        target_beam_idx=target_beam,
        confidence=round(comb_conf, 4),
        escalation_required=escalation_required,
        escalation_reason=escalation_reason,
        deterministic_fallback_used=det_fallback,
        llm_in_critical_loop=False,
        verification_status=ver_label,
        audit_trace=audit_trace,
        summary=unified_narrative,
    )

    return {
        "supervisory_decision": sup_dec.to_dict(),
        "supervisory_summary": {
            "agent": "SupervisoryCoordinator",
            "alert_level": alert_level,
            "controller_authority": "DETERMINISTIC_REALTIME_CONTROLLER",
            "llm_in_critical_loop": False,
            "approved_action": approved_action,
            "policy_approved": policy_approved,
            "escalation_required": escalation_required,
            "escalation_reason": escalation_reason,
            "deterministic_fallback_used": det_fallback,
            "conflicts_resolved": len(conflicts),
            "channel_summary": ch.get("summary", ""),
            "sensing_summary": ss.get("summary", ""),
            "prediction_summary": pr.get("summary", ""),
            "strategy_summary": st.get("summary", ""),
            "recovery_summary": rc.get("summary", ""),
            "coordination_summary": coord.get("rationale", ""),
            "unified_narrative": unified_narrative,
            "audit_trace": audit_trace,
        },
    }
