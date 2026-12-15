"""Agent 4: Monitoring and Recovery Agent — tracks intervention success and detects ping-pong/failures."""

from __future__ import annotations

import math
from typing import Any, Dict, List

from agents.state import SupervisoryState


def monitor_recovery(state: SupervisoryState) -> Dict[str, Any]:
    decisions: List[Dict[str, Any]] = state.get("recent_decisions", [])
    ctrl = state.get("controller_state", {})
    raw_snr = ctrl.get("measured_snr_db")
    cur_snr = float(raw_snr) if raw_snr is not None and math.isfinite(float(raw_snr)) else float("nan")
    last_action = str(ctrl.get("last_action", "MAINTAIN"))

    recent_switches = sum(1 for d in decisions[-6:] if d.get("action") in ("CHANGE_BEAM", "SWITCH_LINK", "RECOVERY_MODE"))
    ping_pong_risk = recent_switches >= 4

    escalations: List[str] = []
    if not math.isfinite(cur_snr):
        recovery_status = "MISSING_TELEMETRY"
        escalations.append("Serving SNR telemetry missing; cannot verify recovery state.")
    elif cur_snr < 0.0:
        recovery_status = "OUTAGE_ACTIVE_ESCALATE"
        escalations.append("Active link outage (SNR < 0 dB): enforce deterministic RECOVERY_MODE and verify backup gNB availability.")
    elif last_action in ("CHANGE_BEAM", "SWITCH_LINK", "RECOVERY_MODE") and cur_snr < 8.0:
        recovery_status = "RECOVERY_INCOMPLETE"
        escalations.append(f"Post-intervention SNR remains marginal ({cur_snr:.2f} dB); evaluate alternate gNB or altitude climb advisory.")
    elif ping_pong_risk:
        recovery_status = "OSCILLATION_WARNING"
        escalations.append(f"High switching cadence ({recent_switches} switches in last 6 steps); tighten hysteresis/dwell constraints.")
    else:
        recovery_status = "HEALTHY_OR_RECOVERED"

    snr_str = f"{cur_snr:.2f} dB" if math.isfinite(cur_snr) else "Unavailable"
    summary = (
        f"RecoveryStatus={recovery_status}; LastAction={last_action}; "
        f"RecentSwitches(6 steps)={recent_switches}; CurrentSNR={snr_str}."
    )
    return {
        "recovery_report": {
            "agent": "MonitoringRecoveryAgent",
            "recovery_status": recovery_status,
            "recent_switches": recent_switches,
            "ping_pong_warning": ping_pong_risk,
            "escalations": escalations,
            "summary": summary,
        }
    }
