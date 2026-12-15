"""Agent 1: Channel Analyst — propagation conditions, LoS/NLoS regime, and anomaly inspection."""

from __future__ import annotations

import math
from typing import Any, Dict

from agents.state import SupervisoryState


def analyze_channel(state: SupervisoryState) -> Dict[str, Any]:
    ch = state.get("channel_snapshot", {})
    hist = state.get("recent_history", [])

    los = bool(ch.get("los_available", False))
    mp = bool(ch.get("multipath_detected", False))
    pc = int(ch.get("path_count", 0) or 0)
    diff_pc = int(ch.get("diffraction_path_count", 0) or 0)
    snr = ch.get("snr_proxy_db")
    ds = ch.get("rms_delay_spread_ns")
    dopp = ch.get("doppler_hz")
    excess_fa = ch.get("excess_first_arrival_ns")
    cvar = ch.get("channel_variation")

    anomalies = []
    if not mp or pc == 0:
        regime = "NO_DETECTED_PATH"
        anomalies.append("Zero valid propagation paths detected by solver; physical RF energy may exist below solver depth/ray limits.")
    elif los:
        regime = "LOS_MULTIPATH"
    elif diff_pc > 0 and excess_fa is not None and math.isfinite(float(excess_fa)) and float(excess_fa) < 1.0:
        regime = "NLOS_SHADOW_BOUNDARY_DIFFRACTION"
        anomalies.append(
            f"Shadow-boundary grazing diffraction detected: direct LoS is blocked, yet first arrival excess delay is only {float(excess_fa):.3f} ns."
        )
    elif diff_pc > 0:
        regime = "NLOS_DIFFRACTION_ASSISTED"
    else:
        regime = "NLOS_SPECULAR_MULTIPATH"

    # Detect sudden transition vs history
    if hist and len(hist) >= 2:
        prev_los = bool(hist[-2].get("los_available", los))
        if prev_los != los:
            transition = "LOS_TO_NLOS_TRANSITION" if prev_los and not los else "NLOS_TO_LOS_RECOVERY"
            anomalies.append(f"Propagation regime transition detected: {transition}.")

    if ds is not None and math.isfinite(float(ds)) and float(ds) > 200.0:
        anomalies.append(f"Severe multipath dispersion: RMS delay spread {float(ds):.1f} ns exceeds 200 ns threshold.")
    if cvar is not None and math.isfinite(float(cvar)) and float(cvar) > 6.0:
        anomalies.append(f"Rapid channel variation ({float(cvar):.2f} dB/step) indicates dynamic blockage or fading edge.")

    snr_str = f"{float(snr):.2f} dB" if snr is not None and math.isfinite(float(snr)) else "Unavailable"
    ds_str = f"{float(ds):.1f} ns" if ds is not None and math.isfinite(float(ds)) else "Unavailable"
    dopp_str = f"{float(dopp):.1f} Hz" if dopp is not None and math.isfinite(float(dopp)) else "Unavailable"

    summary = (
        f"Regime={regime}; LoS={'YES' if los else 'NO'}; Paths={pc} (Diffraction={diff_pc}); "
        f"SNR proxy={snr_str}; RMS delay spread={ds_str}; Mean Doppler={dopp_str}."
    )

    return {
        "channel_report": {
            "agent": "ChannelAnalyst",
            "regime": regime,
            "los_available": los,
            "multipath_detected": mp,
            "path_count": pc,
            "diffraction_path_count": diff_pc,
            "anomalies": anomalies,
            "summary": summary,
        }
    }
