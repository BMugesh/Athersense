"""Phase 9.4 Scientific Metrics, Decision Explainability Traces & Paired Statistics (Stages F, H, I).

All operational runtime inputs are kept strictly separate from simulator ground truth;
offline metrics are computed solely in post-step evaluation from recorded truth & outcomes.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
import math
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
from scipy.stats import wilcoxon


@dataclass(frozen=True)
class Phase94DecisionTraceRecord:
    """13-field auditable decision trace required by Stage I."""

    tick: int
    timestamp_s: float
    scenario_id: str
    policy_id: str
    uav_id: str
    estimated_env_state: Dict[str, Any]
    observation_confidence: float
    fused_track_info: Dict[str, Any]
    current_link_estimate: Dict[str, Any]
    predicted_future_link: Dict[str, Any]
    prediction_uncertainty: Dict[str, Any]
    candidate_alternatives: Tuple[Dict[str, Any], ...]
    objective_contributions: Dict[str, Any]
    selected_action: Dict[str, Any]
    safety_gate_decision: Dict[str, Any]
    commit_result: str
    counterfactual_expected_improvement_db: Optional[float]
    measured_outcome: Dict[str, Any]

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["candidate_alternatives"] = list(self.candidate_alternatives)
        return d


def summarize_distribution(vals: Sequence[float]) -> Dict[str, Any]:
    arr = np.asarray([float(v) for v in vals if v is not None and math.isfinite(float(v))], dtype=np.float64)
    if arr.size == 0:
        return {
            "n": 0,
            "mean": None,
            "std": None,
            "median": None,
            "iqr": None,
            "p5": None,
            "p95": None,
            "min": None,
            "max": None,
        }
    q25, q75 = np.percentile(arr, [25.0, 75.0])
    return {
        "n": int(arr.size),
        "mean": round(float(np.mean(arr)), 4),
        "std": round(float(np.std(arr, ddof=1)) if arr.size > 1 else 0.0, 4),
        "median": round(float(np.median(arr)), 4),
        "iqr": round(float(q75 - q25), 4),
        "p5": round(float(np.percentile(arr, 5.0)), 4),
        "p95": round(float(np.percentile(arr, 95.0)), 4),
        "min": round(float(np.min(arr)), 4),
        "max": round(float(np.max(arr)), 4),
    }


def compute_paired_statistics(
    a_vals: Sequence[Optional[float]],
    b_vals: Sequence[Optional[float]],
    *,
    higher_is_better: bool = True,
    n_boot: int = 10000,
    seed: int = 9400,
    tie_eps: float = 1e-6,
) -> Dict[str, Any]:
    """Paired statistical comparison between policy A and baseline B on identical seeds."""
    pairs = [
        (float(a), float(b))
        for a, b in zip(a_vals, b_vals)
        if a is not None and b is not None and math.isfinite(float(a)) and math.isfinite(float(b))
    ]
    if not pairs:
        return {"n_pairs": 0, "valid": False}

    arr_a = np.asarray([p[0] for p in pairs], dtype=np.float64)
    arr_b = np.asarray([p[1] for p in pairs], dtype=np.float64)
    diffs = arr_a - arr_b
    n = len(diffs)
    mean_diff = float(np.mean(diffs))
    median_diff = float(np.median(diffs))
    sd_diff = float(np.std(diffs, ddof=1)) if n > 1 else 0.0
    cohens_d = (mean_diff / sd_diff) if sd_diff > 1e-12 else (0.0 if abs(mean_diff) < 1e-12 else math.copysign(99.0, mean_diff))

    # Vectorized paired bootstrap 95% confidence interval for mean difference
    rng = np.random.default_rng(int(seed))
    idx = rng.integers(0, n, size=(n_boot, n))
    boot_means = np.mean(diffs[idx], axis=1)
    ci_lo, ci_hi = np.percentile(boot_means, [2.5, 97.5])

    # Non-parametric paired Wilcoxon signed-rank test (exact/zero-safe)
    non_zero = diffs[np.abs(diffs) > tie_eps]
    if non_zero.size >= 1:
        try:
            _, p_val = wilcoxon(non_zero, zero_method="wilcox")
            p_val = float(p_val) if math.isfinite(float(p_val)) else 1.0
        except Exception:
            p_val = 1.0
    else:
        p_val = 1.0

    if higher_is_better:
        wins = int(np.sum(diffs > tie_eps))
        losses = int(np.sum(diffs < -tie_eps))
    else:
        wins = int(np.sum(diffs < -tie_eps))
        losses = int(np.sum(diffs > tie_eps))
    ties = int(n - wins - losses)

    return {
        "n_pairs": int(n),
        "valid": True,
        "a_summary": summarize_distribution(arr_a),
        "b_summary": summarize_distribution(arr_b),
        "mean_diff_a_minus_b": round(mean_diff, 4),
        "median_diff_a_minus_b": round(median_diff, 4),
        "bootstrap_95ci_mean_diff": [round(float(ci_lo), 4), round(float(ci_hi), 4)],
        "wilcoxon_p_value": round(p_val, 6),
        "paired_cohens_d": round(float(cohens_d), 4),
        "wins_a": wins,
        "ties": ties,
        "losses_a": losses,
        "significant_0_05": bool(p_val < 0.05 and ((ci_lo > 0.0) if higher_is_better else (ci_hi < 0.0))),
    }


def evaluate_causal_prediction_accuracy(
    *,
    prediction_log: Sequence[Dict[str, Any]],
    truth_pair_snr_by_tick: Dict[Tuple[int, str, str], Tuple[float, bool]],
    horizon_ticks: int = 4,
    dt_s: float = 0.25,
    degradation_snr_db: float = 10.0,
    risk_threshold: float = 0.45,
) -> Dict[str, Any]:
    """Evaluate tick t causal predictions (+1.0s = +4 ticks) against held-out realized truth outcomes."""
    max_tick = max((k[0] for k in truth_pair_snr_by_tick), default=0)
    snr_errors: List[float] = []
    tp = fp = fn = tn = 0
    lead_times_s: List[float] = []
    first_warn_by_uav: Dict[str, int] = {}
    first_deg_by_uav: Dict[str, int] = {}

    for rec in prediction_log:
        t = int(rec["tick"])
        uid = str(rec["uav_id"])
        gid = str(rec["gnb_id"])
        pred_valid = bool(rec.get("valid", False))
        pred_snr = rec.get("predicted_snr_1s_db")
        blk_p = float(rec.get("blockage_prob") or 0.0)
        deg_p = float(rec.get("degradation_prob") or 0.0)
        warn = bool(pred_valid and (blk_p >= risk_threshold or deg_p >= risk_threshold))

        cur_truth = truth_pair_snr_by_tick.get((t, uid, gid))
        if cur_truth is not None and (cur_truth[0] < degradation_snr_db or not cur_truth[1]):
            if uid not in first_deg_by_uav:
                first_deg_by_uav[uid] = t
        if warn and uid not in first_warn_by_uav:
            first_warn_by_uav[uid] = t

        t_fut = t + horizon_ticks
        if t_fut > max_tick or not pred_valid:
            continue
        fut_truth = truth_pair_snr_by_tick.get((t_fut, uid, gid))
        if fut_truth is None:
            continue
        actual_fut_snr, actual_fut_los = fut_truth
        if pred_snr is not None and math.isfinite(float(pred_snr)):
            snr_errors.append(float(pred_snr) - float(actual_fut_snr))

        # Any degradation within window [t+1..t+horizon_ticks] on (uid, gid)
        fut_degraded = any(
            (truth_pair_snr_by_tick.get((tw, uid, gid), (99.0, True))[0] < degradation_snr_db)
            or (not truth_pair_snr_by_tick.get((tw, uid, gid), (99.0, True))[1])
            for tw in range(t + 1, min(max_tick, t_fut) + 1)
        )
        if warn and fut_degraded:
            tp += 1
        elif warn and not fut_degraded:
            fp += 1
        elif (not warn) and fut_degraded:
            fn += 1
        else:
            tn += 1

    for uid, t_deg in first_deg_by_uav.items():
        t_w = first_warn_by_uav.get(uid)
        if t_w is not None and t_w <= t_deg:
            lead_times_s.append((t_deg - t_w) * dt_s)

    prec = float(tp / (tp + fp)) if (tp + fp) > 0 else None
    rec_rate = float(tp / (tp + fn)) if (tp + fn) > 0 else None
    f1 = (2.0 * prec * rec_rate / (prec + rec_rate)) if (prec is not None and rec_rate is not None and (prec + rec_rate) > 0) else None
    fpr = float(fp / (fp + tn)) if (fp + tn) > 0 else None
    fnr = float(fn / (fn + tp)) if (fn + tp) > 0 else None

    err_arr = np.asarray(snr_errors, dtype=np.float64)
    return {
        "evaluated_samples": int(err_arr.size),
        "pred_snr_mae_db": round(float(np.mean(np.abs(err_arr))), 4) if err_arr.size else None,
        "pred_snr_rmse_db": round(float(np.sqrt(np.mean(err_arr ** 2))), 4) if err_arr.size else None,
        "deg_tp": int(tp),
        "deg_fp": int(fp),
        "deg_fn": int(fn),
        "deg_tn": int(tn),
        "deg_precision": round(prec, 4) if prec is not None else None,
        "deg_recall": round(rec_rate, 4) if rec_rate is not None else None,
        "deg_f1": round(f1, 4) if f1 is not None else None,
        "deg_fpr": round(fpr, 4) if fpr is not None else None,
        "deg_fnr": round(fnr, 4) if fnr is not None else None,
        "pred_lead_time_mean_s": round(float(np.mean(lead_times_s)), 4) if lead_times_s else None,
        "lead_time_events": int(len(lead_times_s)),
    }
