"""Level 1 Specialist Agent: ISAC Sensing Intelligence Agent."""

from __future__ import annotations

import time
from typing import Any, Dict, List

from agents.protocol import SpecialistReport
from agents.state import SupervisoryState


def analyze_sensing(state: SupervisoryState) -> Dict[str, Any]:
    """Inspect ISAC monostatic/bistatic tracks, confidence, staleness, and ghost evidence."""
    t0 = time.perf_counter()
    tracks: List[Dict[str, Any]] = state.get("sensing_tracks", []) or []
    adv = state.get("three_state_advisory") or {}
    sensing_meta = state.get("sensing_meta") or {}

    sensing_stale = bool(sensing_meta.get("sensing_stale", False))
    radar_available = bool(sensing_meta.get("radar_available", bool(tracks)))
    ghosts = sensing_meta.get("ghost_assessments") or []
    ghost_count = sum(1 for g in ghosts if g.get("label") == "REFLECTION_CONSISTENT_GHOST")

    evidence_refs: List[str] = []
    if tracks:
        evidence_refs.append(f"tracks:count={len(tracks)}")
    if adv:
        evidence_refs.append(f"advisory:{adv.get('advisory_state', 'NONE')}")
    if ghost_count:
        evidence_refs.append(f"ghost_filtered:{ghost_count}")

    if sensing_stale or not radar_available or not tracks:
        conf = 0.25 if tracks else 0.15
        summary = (
            f"ISAC sensing {'stale' if sensing_stale else 'unavailable'} "
            f"(tracks={len(tracks)}, ghosts_filtered={ghost_count}); deferring sensing-driven handover."
        )
        rep = SpecialistReport(
            agent_id="IsacSensingAgent",
            level=1,
            role="ISAC sensing & target tracking",
            status="DEGRADED",
            confidence=conf,
            recommended_action="MAINTAIN",
            evidence_refs=evidence_refs or ["sensing:unavailable"],
            constraints_checked=["sensing_freshness", "track_availability"],
            latency_ms=round((time.perf_counter() - t0) * 1000.0, 4),
            summary=summary,
            payload={
                "track_count": len(tracks),
                "confirmed_tracks": 0,
                "lead_track_confidence": 0.0,
                "sensing_stale": sensing_stale,
                "ghosts_filtered": ghost_count,
                "advisory_state": adv.get("advisory_state"),
            },
        )
        return {"sensing_report": rep.to_dict()}

    confirmed = [t for t in tracks if t.get("status") == "CONFIRMED"]
    lead = confirmed[0] if confirmed else tracks[0]
    lead_conf = float(lead.get("track_confidence", lead.get("confidence", 0.5)) or 0.5)
    unc_m = float(lead.get("position_uncertainty_m", lead.get("pos_std_m", 2.0)) or 2.0)

    adv_state = adv.get("advisory_state", "NORMAL")
    ho_rec = bool(adv.get("handover_recommended", False))
    bk_prob = adv.get("backup_los_prob")

    if adv_state == "CRITICAL" and ho_rec and lead_conf >= 0.65 and (bk_prob is None or float(bk_prob) >= 0.60):
        rec_action = "SWITCH_LINK"
        target_gnb = "gNB_backup"
    elif adv_state in ("CAUTION", "CRITICAL") and lead_conf >= 0.55:
        rec_action = "HANDOVER_PREPARE"
        target_gnb = "gNB_backup"
    else:
        rec_action = "MAINTAIN"
        target_gnb = None

    summary = (
        f"Tracks={len(tracks)} (confirmed={len(confirmed)}), lead={lead.get('track_id', 'TRK')} "
        f"conf={lead_conf:.2f} unc=+/-{unc_m:.2f}m, advisory={adv_state}, ghosts={ghost_count}."
    )
    rep = SpecialistReport(
        agent_id="IsacSensingAgent",
        level=1,
        role="ISAC sensing & target tracking",
        status="OK" if lead_conf >= 0.55 else "DEGRADED",
        confidence=round(lead_conf, 4),
        recommended_action=rec_action,
        target_gnb_id=target_gnb,
        evidence_refs=evidence_refs,
        constraints_checked=["sensing_freshness", "track_confidence", "ghost_discrimination"],
        latency_ms=round((time.perf_counter() - t0) * 1000.0, 4),
        summary=summary,
        payload={
            "track_count": len(tracks),
            "confirmed_tracks": len(confirmed),
            "lead_track_id": lead.get("track_id"),
            "lead_track_confidence": round(lead_conf, 4),
            "lead_uncertainty_m": round(unc_m, 3),
            "sensing_stale": sensing_stale,
            "ghosts_filtered": ghost_count,
            "advisory_state": adv_state,
            "backup_los_prob": bk_prob,
        },
    )
    return {"sensing_report": rep.to_dict()}
