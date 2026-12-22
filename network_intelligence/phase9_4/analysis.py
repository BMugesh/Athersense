"""Phase 9.4 Statistical Analysis & Effect-Size Aggregation Engine (Stage H)."""

from __future__ import annotations

from collections import defaultdict
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from network_intelligence.phase9_4.metrics import (
    compute_paired_statistics,
    summarize_distribution,
)

PRIMARY_STATS_METRICS: Tuple[Tuple[str, bool], ...] = (
    ("mean_snr_db", True),
    ("p10_snr_db", True),
    ("min_snr_db", True),
    ("worst_case_uav_snr_mean_db", True),
    ("jains_fairness_mean", True),
    ("link_availability_pct", True),
    ("outage_entity_ticks", False),
    ("degraded_entity_ticks", False),
    ("capacity_violations", False),
    ("handover_count", False),
)


def aggregate_policy_scenario_distributions(
    episodes: Sequence[Dict[str, Any]],
) -> Dict[str, Any]:
    """Summarize distributions for each (scenario, policy) pair preserving failed/excluded counts."""
    grouped: Dict[Tuple[str, str], List[Dict[str, Any]]] = defaultdict(list)
    excluded_runs: List[Dict[str, Any]] = []
    for ep in episodes:
        if ep.get("excluded", False):
            excluded_runs.append(
                {
                    "policy": ep.get("policy"),
                    "scenario": ep.get("scenario"),
                    "fleet_size": ep.get("fleet_size"),
                    "seed": ep.get("seed"),
                    "reason": ep.get("exclusion_reason"),
                }
            )
            continue
        grouped[(str(ep["scenario"]), str(ep["policy"]))].append(ep)

    cells: Dict[str, Dict[str, Any]] = defaultdict(dict)
    for (sc, pol), rows in sorted(grouped.items()):
        metrics_dist = {
            m_key: summarize_distribution([r.get(m_key) for r in rows if r.get(m_key) is not None])
            for m_key, _ in PRIMARY_STATS_METRICS
        }
        # Also include prediction, sensing, safety, counterfactual, and runtime summaries
        extra_keys = (
            "pred_snr_mae_db",
            "pred_snr_rmse_db",
            "pred_validity_rate",
            "deg_precision",
            "deg_recall",
            "deg_f1",
            "deg_fpr",
            "deg_fnr",
            "pred_lead_time_mean_s",
            "tracking_pos_rmse_m",
            "tracking_vel_rmse_mps",
            "track_availability",
            "safety_rejections",
            "cf_improvement_rate",
            "tick_latency_p95_ms",
            "opt_latency_mean_ms",
        )
        for ek in extra_keys:
            metrics_dist[ek] = summarize_distribution([r.get(ek) for r in rows if r.get(ek) is not None])
        cells[sc][pol] = {
            "n_episodes": len(rows),
            "metrics": metrics_dist,
        }

    return {
        "excluded_count": len(excluded_runs),
        "excluded_runs": excluded_runs,
        "by_scenario_and_policy": dict(cells),
    }


def compute_paired_policy_comparisons(
    episodes: Sequence[Dict[str, Any]],
    *,
    reference_policy: str = "FULL_AETHERSENSE",
    baselines: Sequence[str] = (
        "STATIC_ALLOCATION",
        "REACTIVE_SELECTION",
        "GREEDY_ALLOCATION",
        "COOPERATIVE_REACTIVE",
        "PREDICTIVE_NON_COOPERATIVE",
    ),
) -> Dict[str, Any]:
    """Compute paired seed-matched bootstrap CIs, Wilcoxon p, Cohen's d, and wins vs each baseline."""
    by_key: Dict[Tuple[str, int, int, str], Dict[str, Any]] = {}
    scenarios = sorted({str(e["scenario"]) for e in episodes if not e.get("excluded", False)})
    for e in episodes:
        if e.get("excluded", False):
            continue
        by_key[(str(e["scenario"]), int(e["fleet_size"]), int(e["seed"]), str(e["policy"]))] = e

    out: Dict[str, Dict[str, Any]] = {}
    for sc in scenarios:
        sc_keys = sorted({(k[1], k[2]) for k in by_key if k[0] == sc and k[3] == reference_policy})
        sc_comp: Dict[str, Any] = {}
        for base_pol in baselines:
            pol_comp: Dict[str, Any] = {}
            for m_key, higher_better in PRIMARY_STATS_METRICS:
                a_vals = []
                b_vals = []
                for fl, sd in sc_keys:
                    ea = by_key.get((sc, fl, sd, reference_policy))
                    eb = by_key.get((sc, fl, sd, base_pol))
                    if ea is not None and eb is not None:
                        a_vals.append(ea.get(m_key))
                        b_vals.append(eb.get(m_key))
                pol_comp[m_key] = compute_paired_statistics(
                    a_vals,
                    b_vals,
                    higher_is_better=higher_better,
                    n_boot=10000,
                    seed=9400 + len(sc_comp),
                )
            sc_comp[f"{reference_policy}_vs_{base_pol}"] = pol_comp
        out[sc] = sc_comp
    return out


def compute_ablation_comparisons(
    episodes: Sequence[Dict[str, Any]],
    *,
    reference_id: str = "FULL_AETHERSENSE",
) -> Dict[str, Any]:
    """Quantify each ablation delta (`FULL_AETHERSENSE - ABL_*`) across paired (scenario, seed)."""
    by_key: Dict[Tuple[str, int, str], Dict[str, Any]] = {}
    variants = sorted({str(e["policy"]) for e in episodes if not e.get("excluded", False) and str(e["policy"]) != reference_id})
    for e in episodes:
        if e.get("excluded", False):
            continue
        by_key[(str(e["scenario"]), int(e["seed"]), str(e["policy"]))] = e

    out: Dict[str, Any] = {}
    for var in variants:
        var_pairs = sorted({(k[0], k[1]) for k in by_key if k[2] == var})
        metric_diffs: Dict[str, Any] = {}
        for m_key, higher_better in (
            ("mean_snr_db", True),
            ("p10_snr_db", True),
            ("min_snr_db", True),
            ("worst_case_uav_snr_mean_db", True),
            ("jains_fairness_mean", True),
            ("outage_entity_ticks", False),
            ("capacity_violations", False),
            ("handover_count", False),
            ("tick_latency_p95_ms", False),
        ):
            a_vals = []
            b_vals = []
            for sc, sd in var_pairs:
                ea = by_key.get((sc, sd, reference_id))
                eb = by_key.get((sc, sd, var))
                if ea is not None and eb is not None:
                    a_vals.append(ea.get(m_key))
                    b_vals.append(eb.get(m_key))
            metric_diffs[m_key] = compute_paired_statistics(
                a_vals,
                b_vals,
                higher_is_better=higher_better,
                n_boot=10000,
                seed=9500,
            )
        out[f"{reference_id}_minus_{var}"] = {
            "n_paired_runs": len(var_pairs),
            "metrics": metric_diffs,
        }
    return out


def compute_fleet_scaling_summary(
    episodes: Sequence[Dict[str, Any]],
) -> Dict[str, Any]:
    """Summarize communication, fairness, capacity & latency across N=2..10 by policy."""
    grouped: Dict[Tuple[int, str], List[Dict[str, Any]]] = defaultdict(list)
    for e in episodes:
        if e.get("excluded", False):
            continue
        grouped[(int(e["fleet_size"]), str(e["policy"]))].append(e)

    out: Dict[str, Dict[str, Any]] = defaultdict(dict)
    for (fl, pol), rows in sorted(grouped.items()):
        out[str(fl)][pol] = {
            "n_episodes": len(rows),
            "mean_snr_db": summarize_distribution([r["mean_snr_db"] for r in rows]),
            "min_snr_db": summarize_distribution([r["min_snr_db"] for r in rows]),
            "p10_snr_db": summarize_distribution([r["p10_snr_db"] for r in rows]),
            "jains_fairness_mean": summarize_distribution([r["jains_fairness_mean"] for r in rows]),
            "capacity_violations_sum": int(sum(int(r["capacity_violations"]) for r in rows)),
            "outage_entity_ticks_sum": int(sum(int(r["outage_entity_ticks"]) for r in rows)),
            "tick_latency_p95_ms": summarize_distribution([r["tick_latency_p95_ms"] for r in rows]),
        }
    return dict(out)
