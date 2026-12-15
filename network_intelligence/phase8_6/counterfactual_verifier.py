"""Phase 8.6 Counterfactual Outcome Verification & Failure Attribution."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from enum import Enum
import math
from typing import Any, Dict, Optional

import numpy as np


class FailureAttribution(str, Enum):
    NONE = "NONE"
    CONTROLLER_SUCCESS = "CONTROLLER_SUCCESS"
    ENVIRONMENTAL_FAILURE = "ENVIRONMENTAL_FAILURE"
    CONTROLLER_FAILURE = "CONTROLLER_FAILURE"
    INSUFFICIENT_OBSERVATION = "INSUFFICIENT_OBSERVATION"


def snr_db_to_throughput_proxy(snr_db: Optional[float]) -> Optional[float]:
    """Normalized Shannon spectral efficiency proxy log2(1 + SNR_lin) in bps/Hz."""
    if snr_db is None or not math.isfinite(float(snr_db)):
        return None
    snr_lin = 10.0 ** (float(snr_db) / 10.0)
    return round(float(math.log2(1.0 + max(0.0, snr_lin))), 4)


@dataclass(frozen=True)
class CounterfactualVerificationResult:
    """Complete verification outcome comparing actual vs expected vs counterfactual baseline."""

    action_id: str
    action_type: str
    issued_at_s: float
    verified_at_s: float
    expected_snr_db: Optional[float]
    actual_snr_db: Optional[float]
    counterfactual_snr_db: Optional[float]
    pre_action_snr_db: Optional[float]
    snr_change_db: Optional[float]
    counterfactual_gain_db: Optional[float]
    environmental_shift_db: Optional[float]
    outage_before: bool
    outage_after: bool
    outage_change: int  # -1 = outage resolved, 0 = unchanged, +1 = outage induced
    throughput_proxy_actual: Optional[float]
    throughput_proxy_counterfactual: Optional[float]
    throughput_proxy_change: Optional[float]
    switching_cost_db: float
    recovery_time_s: Optional[float]
    helped: bool
    outcome_label: str  # "IMPROVED" | "NEUTRAL" | "REGRESSED" | "RECOVERY_SUCCESS" | "RECOVERY_FAILED"
    failure_attribution: FailureAttribution
    verified_for_learning: bool
    summary: str

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["failure_attribution"] = self.failure_attribution.value
        return d


class CounterfactualVerifier:
    """Evaluates whether an executed control/recovery action actually improved network performance."""

    def verify(
        self,
        *,
        action_id: str,
        action_type: str,
        issued_at_s: float,
        verified_at_s: float,
        pre_action_snr_db: Optional[float],
        expected_snr_db: Optional[float],
        actual_snr_db: Optional[float],
        counterfactual_snr_db: Optional[float],
        switching_cost_db: float,
        outage_threshold_db: float = 0.0,
        any_outage_during_window: bool = False,
        best_counterfactual_gain_db: Optional[float] = None,
        best_possible_snr_db: Optional[float] = None,
    ) -> CounterfactualVerificationResult:
        pre_ok = pre_action_snr_db is not None and math.isfinite(float(pre_action_snr_db))
        act_ok = actual_snr_db is not None and math.isfinite(float(actual_snr_db))
        cf_ok = counterfactual_snr_db is not None and math.isfinite(float(counterfactual_snr_db))

        snr_change = round(float(actual_snr_db) - float(pre_action_snr_db), 3) if (act_ok and pre_ok) else None
        cf_gain_inst = round(float(actual_snr_db) - float(counterfactual_snr_db), 3) if (act_ok and cf_ok) else None
        cf_gain = (
            round(float(best_counterfactual_gain_db), 3)
            if (best_counterfactual_gain_db is not None and math.isfinite(float(best_counterfactual_gain_db)))
            else cf_gain_inst
        )
        env_shift = round(float(counterfactual_snr_db) - float(pre_action_snr_db), 3) if (cf_ok and pre_ok) else None

        outage_before = (not pre_ok) or (float(pre_action_snr_db) < outage_threshold_db)
        outage_after = (not act_ok) or (float(actual_snr_db) < outage_threshold_db) or bool(any_outage_during_window)
        outage_change = int(outage_after) - int(outage_before)

        tp_act = snr_db_to_throughput_proxy(actual_snr_db)
        tp_cf = snr_db_to_throughput_proxy(counterfactual_snr_db)
        tp_change = round(tp_act - tp_cf, 4) if (tp_act is not None and tp_cf is not None) else None

        rec_time = round(max(0.0, float(verified_at_s) - float(issued_at_s)), 3) if not outage_after else None

        if not act_ok and not cf_ok:
            return CounterfactualVerificationResult(
                action_id=action_id,
                action_type=action_type,
                issued_at_s=issued_at_s,
                verified_at_s=verified_at_s,
                expected_snr_db=expected_snr_db,
                actual_snr_db=actual_snr_db,
                counterfactual_snr_db=counterfactual_snr_db,
                pre_action_snr_db=pre_action_snr_db,
                snr_change_db=None,
                counterfactual_gain_db=None,
                environmental_shift_db=None,
                outage_before=outage_before,
                outage_after=outage_after,
                outage_change=outage_change,
                throughput_proxy_actual=tp_act,
                throughput_proxy_counterfactual=tp_cf,
                throughput_proxy_change=tp_change,
                switching_cost_db=switching_cost_db,
                recovery_time_s=rec_time,
                helped=False,
                outcome_label="NEUTRAL",
                failure_attribution=FailureAttribution.INSUFFICIENT_OBSERVATION,
                verified_for_learning=False,
                summary="Insufficient post-action RF telemetry for counterfactual verification.",
            )

        # Attribution & outcome classification
        eff_gain = cf_gain if cf_gain is not None else snr_change
        best_avail_ok = best_possible_snr_db is not None and math.isfinite(float(best_possible_snr_db))
        all_links_collapsed = (
            outage_after
            and (not best_avail_ok or float(best_possible_snr_db) < outage_threshold_db)  # type: ignore[arg-type]
            and (env_shift is not None and env_shift <= -5.0)
        )

        if action_type == "RECOVERY_MODE":
            if not outage_after and (eff_gain is None or eff_gain >= -0.5):
                helped = True
                label = "RECOVERY_SUCCESS"
                attr = FailureAttribution.CONTROLLER_SUCCESS
            elif all_links_collapsed or (env_shift is not None and env_shift <= -6.0 and (cf_gain is None or cf_gain >= -1.0)):
                helped = False
                label = "RECOVERY_FAILED"
                attr = FailureAttribution.ENVIRONMENTAL_FAILURE
            else:
                helped = False
                label = "RECOVERY_FAILED"
                attr = FailureAttribution.CONTROLLER_FAILURE
        elif outage_after:
            if all_links_collapsed or (env_shift is not None and env_shift <= -5.0 and (cf_gain is None or cf_gain >= -1.0)):
                helped = False
                label = "NEUTRAL"
                attr = FailureAttribution.ENVIRONMENTAL_FAILURE
            else:
                helped = False
                label = "REGRESSED"
                attr = FailureAttribution.CONTROLLER_FAILURE
        elif eff_gain is not None and eff_gain >= max(0.5, 0.25 * switching_cost_db):
            helped = True
            label = "IMPROVED"
            attr = FailureAttribution.CONTROLLER_SUCCESS
        elif eff_gain is not None and eff_gain <= -1.5:
            helped = False
            label = "REGRESSED"
            attr = FailureAttribution.CONTROLLER_FAILURE
        else:
            helped = bool(outage_change < 0)
            label = "IMPROVED" if helped else "NEUTRAL"
            attr = FailureAttribution.CONTROLLER_SUCCESS if helped else FailureAttribution.NONE

        # Only verified outcomes with clear attribution (never noisy unattributed dropouts) inform learning
        verified_for_learning = attr in (
            FailureAttribution.CONTROLLER_SUCCESS,
            FailureAttribution.CONTROLLER_FAILURE,
            FailureAttribution.NONE,
        )

        summary = (
            f"{action_type} -> {label} ({attr.value}): "
            f"actual={actual_snr_db if act_ok else 'N/A'} dB, "
            f"counterfactual={counterfactual_snr_db if cf_ok else 'N/A'} dB, "
            f"cf_gain={eff_gain if eff_gain is not None else 'N/A'} dB, "
            f"env_shift={env_shift if env_shift is not None else 'N/A'} dB."
        )
        return CounterfactualVerificationResult(
            action_id=action_id,
            action_type=action_type,
            issued_at_s=round(float(issued_at_s), 4),
            verified_at_s=round(float(verified_at_s), 4),
            expected_snr_db=round(float(expected_snr_db), 3) if expected_snr_db is not None and math.isfinite(float(expected_snr_db)) else None,
            actual_snr_db=round(float(actual_snr_db), 3) if act_ok else None,
            counterfactual_snr_db=round(float(counterfactual_snr_db), 3) if cf_ok else None,
            pre_action_snr_db=round(float(pre_action_snr_db), 3) if pre_ok else None,
            snr_change_db=snr_change,
            counterfactual_gain_db=cf_gain,
            environmental_shift_db=env_shift,
            outage_before=outage_before,
            outage_after=outage_after,
            outage_change=outage_change,
            throughput_proxy_actual=tp_act,
            throughput_proxy_counterfactual=tp_cf,
            throughput_proxy_change=tp_change,
            switching_cost_db=round(float(switching_cost_db), 3),
            recovery_time_s=rec_time,
            helped=helped,
            outcome_label=label,
            failure_attribution=attr,
            verified_for_learning=verified_for_learning,
            summary=summary,
        )
