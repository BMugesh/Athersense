"""Phase 9.3.1 Performance Instrumentation & Telemetry Layer (Stage B)."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, Sequence

import numpy as np


@dataclass(frozen=True)
class LatencySummary:
    n: int
    mean_ms: float
    p50_ms: float
    p95_ms: float
    p99_ms: float
    max_ms: float
    min_ms: float

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def summarize_latencies(values_ms: Sequence[float]) -> LatencySummary:
    if not values_ms:
        return LatencySummary(0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0)
    arr = np.asarray(values_ms, dtype=np.float64)
    return LatencySummary(
        n=int(arr.size),
        mean_ms=round(float(np.mean(arr)), 3),
        p50_ms=round(float(np.percentile(arr, 50)), 3),
        p95_ms=round(float(np.percentile(arr, 95)), 3),
        p99_ms=round(float(np.percentile(arr, 99)), 3),
        max_ms=round(float(np.max(arr)), 3),
        min_ms=round(float(np.min(arr)), 3),
    )


@dataclass
class TickPerformanceTelemetry:
    """Structured per-tick latency & inference counters (additive diagnostic telemetry)."""

    timestamp_s: float
    fleet_size: int
    gnb_count: int
    feature_build_ms: float = 0.0
    geom_estimate_ms: float = 0.0
    prediction_ms: float = 0.0
    prediction_calls: int = 0
    prediction_items_total: int = 0
    batch_count: int = 0
    mean_batch_size: float = 0.0
    cache_hits: int = 0
    cache_misses: int = 0
    cache_invalidations: int = 0
    budget_exhausted_count: int = 0
    ranking_ms: float = 0.0
    solver_ms: float = 0.0
    safety_ms: float = 0.0
    commit_ms: float = 0.0
    counterfactual_ms: float = 0.0
    total_tick_ms: float = 0.0
    per_uav_ms: float = 0.0
    per_gnb_ms: float = 0.0
    within_4hz_budget: bool = True
    fallback_reasons: Dict[str, int] = field(default_factory=dict)

    def finalize(self) -> None:
        self.per_uav_ms = round(self.total_tick_ms / max(1, self.fleet_size), 3)
        self.per_gnb_ms = round(self.total_tick_ms / max(1, self.gnb_count), 3)
        self.within_4hz_budget = bool(self.total_tick_ms <= 250.0)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "timestamp_s": round(float(self.timestamp_s), 4),
            "fleet_size": int(self.fleet_size),
            "gnb_count": int(self.gnb_count),
            "feature_build_ms": round(float(self.feature_build_ms), 3),
            "geom_estimate_ms": round(float(self.geom_estimate_ms), 3),
            "prediction_ms": round(float(self.prediction_ms), 3),
            "prediction_calls": int(self.prediction_calls),
            "prediction_items_total": int(self.prediction_items_total),
            "batch_count": int(self.batch_count),
            "mean_batch_size": round(float(self.mean_batch_size), 3),
            "cache_hits": int(self.cache_hits),
            "cache_misses": int(self.cache_misses),
            "cache_invalidations": int(self.cache_invalidations),
            "budget_exhausted_count": int(self.budget_exhausted_count),
            "ranking_ms": round(float(self.ranking_ms), 3),
            "solver_ms": round(float(self.solver_ms), 3),
            "safety_ms": round(float(self.safety_ms), 3),
            "commit_ms": round(float(self.commit_ms), 3),
            "counterfactual_ms": round(float(self.counterfactual_ms), 3),
            "total_tick_ms": round(float(self.total_tick_ms), 3),
            "per_uav_ms": round(float(self.per_uav_ms), 3),
            "per_gnb_ms": round(float(self.per_gnb_ms), 3),
            "within_4hz_budget": bool(self.within_4hz_budget),
            "fallback_reasons": dict(self.fallback_reasons),
        }
