"""Level 2 Coordination Agent: resolves specialist conflicts, checks evidence, and deduplicates actions."""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Tuple

from agents.protocol import CoordinationProposal, SpecialistReport
from agents.state import SupervisoryState


def _to_specialist_report(
    agent_id: str,
    role: str,
    raw: Optional[Dict[str, Any]],
    default_action: str = "MAINTAIN",
) -> SpecialistReport:
    """Normalize legacy or typed specialist dict into a typed SpecialistReport."""
    if not raw or not isinstance(raw, dict):
        return SpecialistReport(
            agent_id=agent_id,
            level=1,
            role=role,
            status="FAILED",
            confidence=0.0,
            recommended_action=default_action,
            error="Missing specialist output.",
            summary=f"{agent_id} produced no report.",
        )
    if raw.get("status") in ("TIMEOUT", "FAILED", "CANCELLED"):
        return SpecialistReport(
            agent_id=agent_id,
            level=1,
            role=role,
            status=str(raw["status"]),
            confidence=float(raw.get("confidence", 0.0) or 0.0),
            recommended_action=str(raw.get("recommended_action", default_action)),
            error=raw.get("error"),
            summary=str(raw.get("summary", "")),
            payload=raw,
        )

    # Derive canonical action & confidence for legacy Level 1 agents if not explicitly present
    action = raw.get("recommended_action")
    conf = raw.get("confidence")
    target_gnb = raw.get("target_gnb_id")
    target_beam = raw.get("target_beam_idx")

    if agent_id == "ChannelIntelligenceAgent":
        regime = raw.get("regime", "UNKNOWN")
        if action is None:
            action = "RECOVERY_MODE" if regime == "NO_DETECTED_PATH" else ("HANDOVER_PREPARE" if "NLOS" in str(regime) else "MAINTAIN")
        if conf is None:
            conf = 0.85 if raw.get("multipath_detected") else 0.35
    elif agent_id == "PredictionAgent":
        tier = raw.get("risk_tier", "LOW")
        if action is None:
            action = "SWITCH_LINK" if tier == "CRITICAL" else ("HANDOVER_PREPARE" if tier == "ELEVATED" else "MAINTAIN")
        if conf is None:
            conf = 0.65
    elif agent_id == "NetworkStrategyAgent":
        posture = raw.get("posture", "NOMINAL_EFFICIENCY")
        if action is None:
            if posture == "PREEMPTIVE_FAILOVER_ADVISORY":
                action = "SWITCH_LINK"
                target_gnb = target_gnb or "gNB_backup"
            elif posture == "BEAM_REALIGNMENT_ADVISORY":
                action = "CHANGE_BEAM"
            else:
                action = "MAINTAIN"
        if conf is None:
            conf = 0.30 if posture == "TELEMETRY_DEGRADED" else 0.80
    elif agent_id == "RecoveryAgent":
        rst = raw.get("recovery_status", "HEALTHY_OR_RECOVERED")
        if action is None:
            if rst == "OUTAGE_ACTIVE_ESCALATE":
                action = "RECOVERY_MODE"
            elif rst in ("RECOVERY_INCOMPLETE", "OSCILLATION_WARNING"):
                action = "ESCALATE"
            elif rst == "MISSING_TELEMETRY":
                action = "MAINTAIN"
            else:
                action = "MAINTAIN"
        if conf is None:
            conf = 0.25 if rst == "MISSING_TELEMETRY" else 0.85

    return SpecialistReport(
        agent_id=agent_id,
        level=1,
        role=role,
        status=str(raw.get("status", "OK")),
        confidence=round(float(conf if conf is not None else 0.6), 4),
        recommended_action=str(action or default_action),
        target_gnb_id=target_gnb,
        target_beam_idx=target_beam,
        evidence_refs=list(raw.get("evidence_refs", [f"{agent_id}:ok"])),
        constraints_checked=list(raw.get("constraints_checked", [])),
        error=raw.get("error"),
        latency_ms=float(raw.get("latency_ms", 0.0) or 0.0),
        summary=str(raw.get("summary", "")),
        payload=raw,
    )


def coordinate_specialists(state: SupervisoryState) -> Dict[str, Any]:
    """Level 2 Coordination Agent resolving conflicts, missing evidence, and duplicate actions."""
    ch_rep = _to_specialist_report("ChannelIntelligenceAgent", "Channel & propagation", state.get("channel_report"))
    sens_rep = _to_specialist_report("IsacSensingAgent", "ISAC sensing", state.get("sensing_report"))
    pred_rep = _to_specialist_report("PredictionAgent", "Channel prediction", state.get("prediction_report"))
    strat_rep = _to_specialist_report("NetworkStrategyAgent", "Network strategy", state.get("strategy_report"))
    rec_rep = _to_specialist_report("RecoveryAgent", "Recovery & verification", state.get("recovery_report"))

    specialists = [ch_rep, sens_rep, pred_rep, strat_rep, rec_rep]
    failed_agents = [s.agent_id for s in specialists if s.status in ("TIMEOUT", "FAILED", "CANCELLED")]

    ch_snap = state.get("channel_snapshot", {}) or {}
    ctrl = state.get("controller_state", {}) or {}
    beams: List[Dict[str, Any]] = state.get("beam_candidates", []) or []

    cur_snr_raw = ctrl.get("measured_snr_db", ch_snap.get("snr_proxy_db"))
    cur_snr = float(cur_snr_raw) if cur_snr_raw is not None and math.isfinite(float(cur_snr_raw)) else float("nan")
    bk_snr_raw = ch_snap.get("backup_best_beam_snr_db", ch_snap.get("backup_snr_proxy_db"))
    bk_snr = float(bk_snr_raw) if bk_snr_raw is not None and math.isfinite(float(bk_snr_raw)) else float("nan")
    bk_los = ch_snap.get("backup_los_available")

    missing_evidence: List[str] = []
    if not math.isfinite(cur_snr):
        missing_evidence.append("serving_snr_db")
    if not math.isfinite(bk_snr) and bk_los is None:
        missing_evidence.append("backup_link_viability")
    if sens_rep.status in ("DEGRADED", "FAILED", "TIMEOUT"):
        missing_evidence.append("isac_sensing_confidence")
    if failed_agents:
        missing_evidence.extend([f"agent_unavailable:{a}" for a in failed_agents])

    conflicts: List[Dict[str, str]] = []
    raw_actions = [s.recommended_action for s in specialists if s.status not in ("TIMEOUT", "FAILED", "CANCELLED")]
    dedup_actions: List[str] = list(dict.fromkeys(raw_actions))

    # Candidate action adjudication priority:
    # 1. Active outage / emergency recovery
    # 2. Conflict-checked handover (SWITCH_LINK)
    # 3. Handover prepare / beam realignment
    # 4. Maintain
    selected_action = "MAINTAIN"
    target_gnb: Optional[str] = str(ctrl.get("serving_gnb_id", "gNB_primary"))
    target_beam: Optional[int] = int(ctrl.get("serving_beam_idx", 0))
    rationale_parts: List[str] = []

    if rec_rep.recommended_action == "RECOVERY_MODE" or (math.isfinite(cur_snr) and cur_snr < 2.0):
        selected_action = "RECOVERY_MODE"
        if math.isfinite(bk_snr) and bk_snr >= 8.0 and bk_los is not False:
            target_gnb = "gNB_backup"
        rationale_parts.append("Critical outage/recovery condition takes priority over nominal strategy.")
        if strat_rep.recommended_action == "MAINTAIN" or pred_rep.recommended_action == "MAINTAIN":
            conflicts.append({
                "type": "CHANNEL_RECOVERY_DISAGREEMENT",
                "detail": "RecoveryAgent requires RECOVERY_MODE while another specialist proposed MAINTAIN; recovery prioritized.",
            })
    else:
        # Check if prediction / strategy / sensing propose SWITCH_LINK
        handover_proposers = [s for s in specialists if s.recommended_action == "SWITCH_LINK" and s.status not in ("FAILED", "TIMEOUT")]
        if handover_proposers:
            backup_blocked = (bk_los is False) or (not math.isfinite(bk_snr)) or (bk_snr < 8.0)
            low_sensing_only = (
                len(handover_proposers) == 1
                and handover_proposers[0].agent_id == "IsacSensingAgent"
                and sens_rep.confidence < 0.60
            )
            if backup_blocked:
                conflicts.append({
                    "type": "UNSAFE_HANDOVER_VETOED",
                    "detail": f"SWITCH_LINK proposed by {[s.agent_id for s in handover_proposers]} vetoed: backup_los={bk_los}, backup_snr={bk_snr}.",
                })
                selected_action = "HANDOVER_PREPARE" if math.isfinite(cur_snr) and cur_snr < 12.0 else "MAINTAIN"
                rationale_parts.append("Vetoed unsafe SWITCH_LINK because backup link is blocked or unverified.")
            elif low_sensing_only:
                conflicts.append({
                    "type": "LOW_SENSING_CONFIDENCE_DEFERRED",
                    "detail": f"Sensing confidence {sens_rep.confidence:.2f} < 0.60; deferred SWITCH_LINK to HANDOVER_PREPARE.",
                })
                selected_action = "HANDOVER_PREPARE"
                rationale_parts.append("Low sensing confidence deferred handover to non-disruptive preparation.")
            else:
                selected_action = "SWITCH_LINK"
                target_gnb = "gNB_backup"
                rationale_parts.append(f"Approved coordinated SWITCH_LINK supported by {[s.agent_id for s in handover_proposers]}.")
        else:
            # Check beam conflicts across Strategy / Channel / Prediction
            beam_proposers = [s for s in specialists if s.recommended_action == "CHANGE_BEAM" and s.target_beam_idx is not None]
            distinct_beams = {int(s.target_beam_idx) for s in beam_proposers if s.target_beam_idx is not None}
            if len(distinct_beams) > 1:
                best_s = max(beam_proposers, key=lambda s: s.confidence)
                selected_action = "CHANGE_BEAM"
                target_beam = best_s.target_beam_idx
                conflicts.append({
                    "type": "BEAM_DISAGREEMENT_RESOLVED",
                    "detail": f"Multiple beams proposed ({sorted(distinct_beams)}); selected B{int(target_beam):02d} from {best_s.agent_id} (conf={best_s.confidence:.2f}).",
                })
                rationale_parts.append(conflicts[-1]["detail"])
            elif beam_proposers:
                selected_action = "CHANGE_BEAM"
                target_beam = beam_proposers[0].target_beam_idx
                rationale_parts.append(f"Coordinated beam realignment to B{int(target_beam or 0):02d}.")
            elif any(s.recommended_action == "HANDOVER_PREPARE" for s in specialists):
                selected_action = "HANDOVER_PREPARE"
                rationale_parts.append("Coordinated early handover preparation.")
            elif rec_rep.recommended_action == "ESCALATE":
                selected_action = "ESCALATE"
                rationale_parts.append("RecoveryAgent requested supervisory escalation.")
            else:
                selected_action = "MAINTAIN"
                rationale_parts.append("Specialists aligned on maintaining active configuration.")

        # Also check best candidate beam when CHANGE_BEAM chosen without explicit index
        if selected_action == "CHANGE_BEAM" and beams:
            finite_beams = [b for b in beams if b.get("snr_db") is not None and math.isfinite(float(b["snr_db"]))]
            if finite_beams:
                best_b = max(finite_beams, key=lambda b: float(b["snr_db"]))
                target_beam = int(best_b.get("beam_id", target_beam or 0))

    active_confs = [s.confidence for s in specialists if s.status not in ("FAILED", "TIMEOUT", "CANCELLED")]
    combined_conf = round(float(sum(active_confs) / max(1, len(active_confs))), 4) if active_confs else 0.0
    if failed_agents:
        combined_conf = round(max(0.1, combined_conf * 0.8), 4)

    status = (
        "DEGRADED"
        if failed_agents
        else ("CONFLICT_RESOLVED" if conflicts else ("INSUFFICIENT_EVIDENCE" if missing_evidence else "OK"))
    )
    evidence_refs = sorted({ref for s in specialists for ref in s.evidence_refs})

    proposal = CoordinationProposal(
        status=status,
        selected_action=selected_action,
        target_gnb_id=target_gnb,
        target_beam_idx=target_beam,
        combined_confidence=combined_conf,
        conflicts_detected=conflicts,
        missing_evidence=missing_evidence,
        deduplicated_actions=dedup_actions,
        failed_agents=failed_agents,
        evidence_refs=evidence_refs,
        rationale=" ".join(rationale_parts),
    )
    return {
        "specialist_reports": [s.to_dict() for s in specialists],
        "coordination_report": proposal.to_dict(),
    }
