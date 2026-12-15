"""Agent 2: Prediction Analyst — interprets ML risk forecasts, confidence, and caveats."""

from __future__ import annotations

from typing import Any, Dict

from agents.state import SupervisoryState


def analyze_predictions(state: SupervisoryState) -> Dict[str, Any]:
    pred = state.get("prediction_snapshot", {})
    p_deg = float(pred.get("degradation_prob", 0.0) or 0.0)
    p_out = float(pred.get("outage_prob", 0.0) or 0.0)
    p_los_loss = float(pred.get("los_to_nlos_prob", 0.0) or 0.0)
    pred_lq = float(pred.get("predicted_link_quality", 0.0) or 0.0)
    pred_snr = pred.get("predicted_snr_db")
    horizon_ms = int(pred.get("horizon_ms", 250))
    model_name = str(pred.get("model_name", "unknown"))

    if p_out >= 0.65 or p_deg >= 0.75:
        risk_tier = "CRITICAL"
    elif p_deg >= 0.45 or p_los_loss >= 0.45:
        risk_tier = "ELEVATED"
    elif p_deg >= 0.25:
        risk_tier = "MODERATE"
    else:
        risk_tier = "LOW"

    # Confidence reflects decisiveness away from 0.5 boundary
    margin = max(abs(p_deg - 0.5), abs(p_out - 0.5))
    confidence = min(0.99, 0.5 + margin)

    limitations = [
        "Forecasts rely on simulated Munich 28 GHz Sionna RT trajectories and link-budget SNR proxies.",
        "Rapid building-corner transitions shorter than one sampling interval may lower lead time.",
    ]

    snr_note = f"{float(pred_snr):.2f} dB" if pred_snr is not None else "N/A"
    summary = (
        f"Risk={risk_tier} over +{horizon_ms} ms horizon (model={model_name}): "
        f"P(degradation)={p_deg:.2f}, P(outage)={p_out:.2f}, P(LoS-loss)={p_los_loss:.2f}, "
        f"forecast SNR={snr_note}, LinkQuality={pred_lq:.2f} (confidence={confidence:.2f})."
    )

    return {
        "prediction_report": {
            "agent": "PredictionAnalyst",
            "risk_tier": risk_tier,
            "degradation_prob": p_deg,
            "outage_prob": p_out,
            "los_to_nlos_prob": p_los_loss,
            "predicted_link_quality": pred_lq,
            "horizon_ms": horizon_ms,
            "confidence": round(confidence, 3),
            "limitations": limitations,
            "summary": summary,
        }
    }
