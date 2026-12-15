"""Provenance-strict labeler separating geometric visibility transitions from verified RF."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence


def compute_lookahead_transition_labels(
    geom_los_series: Sequence[bool],
    idx: int,
    horizon_steps: int = 4,
) -> Dict[str, Any]:
    """Label upcoming geometric LoS->NLoS blockage transitions without leaking into features."""
    cur_los = bool(geom_los_series[idx])
    end = min(len(geom_los_series), idx + 1 + max(1, horizon_steps))
    fut = list(geom_los_series[idx + 1 : end])
    if not fut:
        return {
            "target_geom_nlos_next_1s": None,
            "target_geom_los_to_nlos_transition": None,
            "label_horizon_incomplete": True,
        }
    any_future_nlos = any(not x for x in fut)
    return {
        "target_geom_nlos_next_1s": int(any_future_nlos),
        "target_geom_los_to_nlos_transition": int(cur_los and any_future_nlos),
        "label_horizon_incomplete": len(fut) < horizon_steps,
    }


def attach_verified_rf_labels(
    *,
    sionna_los_next: Optional[bool],
    sionna_snr_db_next: Optional[float],
    sionna_degradation_next: Optional[int],
    source_name: str,
) -> Dict[str, Any]:
    """Attach genuine Sionna RT RF labels ONLY when available (never synthesize from geometry)."""
    has_rf = sionna_snr_db_next is not None
    return {
        "target_sionna_los_next": int(sionna_los_next) if sionna_los_next is not None else None,
        "target_rf_snr_db_next": round(float(sionna_snr_db_next), 4) if sionna_snr_db_next is not None else None,
        "target_rf_degradation_next": int(sionna_degradation_next) if sionna_degradation_next is not None else None,
        "label_provenance": source_name if has_rf else "geometric_only_no_rf_label",
        "missing_rf_label": not has_rf,
    }
