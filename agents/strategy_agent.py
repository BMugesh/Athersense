"""Agent 3: Network Strategy Agent — recommends supervisory beam and backup-gNB policies."""

from __future__ import annotations

import math
from typing import Any, Dict, List

from agents.state import SupervisoryState


def recommend_strategy(state: SupervisoryState) -> Dict[str, Any]:
    ch_rep = state.get("channel_report", {})
    pred_rep = state.get("prediction_report", {})
    ctrl = state.get("controller_state", {})
    beams: List[Dict[str, Any]] = state.get("beam_candidates", [])

    serving_gnb = str(ctrl.get("serving_gnb_id", "gNB_primary"))
    serving_beam = int(ctrl.get("serving_beam_idx", 0))
    raw_snr = ctrl.get("measured_snr_db")
    cur_snr = float(raw_snr) if raw_snr is not None and math.isfinite(float(raw_snr)) else float("nan")
    backup_snr = state.get("channel_snapshot", {}).get("backup_best_beam_snr_db")
    backup_beam = state.get("channel_snapshot", {}).get("backup_best_beam_idx")

    finite_beams = [b for b in beams if b.get("snr_db") is not None and math.isfinite(float(b.get("snr_db")))]
    best_beam = max(finite_beams, key=lambda b: float(b["snr_db"])) if finite_beams else None
    risk_tier = pred_rep.get("risk_tier", "LOW")

    recommendations: List[str] = []
    if not math.isfinite(cur_snr):
        posture = "TELEMETRY_DEGRADED"
        recommendations.append("Serving SNR telemetry unavailable; deferring switch advisory until valid measurement.")
    elif risk_tier in ("CRITICAL", "ELEVATED"):
        if backup_snr is not None and math.isfinite(float(backup_snr)) and float(backup_snr) > cur_snr + 4.0 and serving_gnb == "gNB_primary":
            posture = "PREEMPTIVE_FAILOVER_ADVISORY"
            recommendations.append(
                f"Recommend preparing failover to gNB_backup beam {backup_beam} "
                f"(candidate SNR {float(backup_snr):.1f} dB vs serving {cur_snr:.1f} dB)."
            )
        elif best_beam and int(best_beam.get("beam_id", serving_beam)) != serving_beam:
            posture = "BEAM_REALIGNMENT_ADVISORY"
            recommendations.append(
                f"Recommend steering serving {serving_gnb} toward beam B{int(best_beam['beam_id']):02d} "
                f"({float(best_beam.get('snr_db', 0.0)):.1f} dB) to track NLoS/reflected energy."
            )
        else:
            posture = "HEIGHTENED_MONITORING"
            recommendations.append("Keep deterministic hysteresis active and increase sensing cadence.")
    else:
        posture = "NOMINAL_EFFICIENCY"
        recommendations.append("Maintain current beam/gNB configuration to avoid unnecessary switching overhead.")

    if ch_rep.get("regime") == "NLOS_SHADOW_BOUNDARY_DIFFRACTION":
        recommendations.append("Monitor Fresnel zone closely: grazing diffraction can collapse rapidly on further lateral motion.")

    adv3 = state.get("three_state_advisory") or {}
    if adv3.get("advisory_state") in ("CAUTION", "CRITICAL"):
        recommendations.append(
            f"ISAC {adv3['advisory_state']} advisory active (block_p={adv3.get('predicted_blockage_prob')}, "
            f"ttc={adv3.get('estimated_time_to_blockage_s')}s, handover_rec={adv3.get('handover_recommended')})."
        )

    return {
        "strategy_report": {
            "agent": "NetworkStrategyAgent",
            "posture": posture,
            "serving_gnb_id": serving_gnb,
            "serving_beam_idx": serving_beam,
            "recommendations": recommendations,
            "summary": " ".join(recommendations),
        }
    }
