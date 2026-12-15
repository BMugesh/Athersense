"""Phase 9.3.1 Deterministic Bounded Prediction Scheduler (Stage E).

Prioritizes candidate (UAV, gNB) predictions explicitly and enforces configurable
wall-clock inference budgets without letting non-critical ML work block safety execution.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
import time
from typing import Any, Dict, List, Optional, Sequence, Tuple


@dataclass(frozen=True)
class ScheduledCandidate:
    uav_id: str
    gnb_idx: int
    gnb_id: str
    priority_score: float
    is_serving: bool
    imminent_degradation: bool
    reason_tags: Tuple[str, ...]

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["reason_tags"] = list(self.reason_tags)
        return d


@dataclass(frozen=True)
class SchedulerPlan:
    selected: Tuple[ScheduledCandidate, ...]
    deferred: Tuple[ScheduledCandidate, ...]
    budget_ms: float
    ranking_ms: float

    def to_dict(self) -> Dict[str, Any]:
        return {
            "selected": [c.to_dict() for c in self.selected],
            "deferred": [c.to_dict() for c in self.deferred],
            "budget_ms": round(float(self.budget_ms), 3),
            "ranking_ms": round(float(self.ranking_ms), 3),
        }


class BoundedPredictionScheduler:
    """Explicit deterministic prioritization & runtime budget enforcement for ML inference."""

    def __init__(
        self,
        *,
        ml_top_k_gnbs: int = 2,
        inference_budget_ms: float = 95.0,
        degradation_snr_trigger_db: float = 14.0,
    ) -> None:
        self.ml_top_k_gnbs = max(1, int(ml_top_k_gnbs))
        self.inference_budget_ms = max(1.0, float(inference_budget_ms))
        self.degradation_snr_trigger_db = float(degradation_snr_trigger_db)

    def schedule(
        self,
        *,
        uav_candidates: Sequence[Dict[str, Any]],
    ) -> SchedulerPlan:
        """Select up to `ml_top_k_gnbs` per UAV sorted deterministically by criticality."""
        t0 = time.perf_counter()
        all_selected: List[ScheduledCandidate] = []
        all_deferred: List[ScheduledCandidate] = []

        # Process UAVs in canonical alphabetical order for zero iteration-order sensitivity
        for item in sorted(uav_candidates, key=lambda x: str(x["uav_id"])):
            uid = str(item["uav_id"])
            cur_gi = int(item["serving_gnb_idx"])
            uav_prio = float(item.get("priority_weight", 1.0))
            pos_std = float(item.get("pos_std_m", 1.0))
            links = item["links"]  # Sequence of (gnb_idx, gnb_id, active_bool, geom_los, best_snr_db)

            active_pairs = [lk for lk in links if lk["active"]]
            per_uav_ranked: List[ScheduledCandidate] = []
            for lk in active_pairs:
                gi = int(lk["gnb_idx"])
                gid = str(lk["gnb_id"])
                is_srv = gi == cur_gi
                los = bool(lk["geom_los"])
                snr_db = float(lk["best_snr_db"])
                imminent_deg = (not los) or (snr_db < self.degradation_snr_trigger_db)
                unc_bonus = min(1.0, pos_std / 8.0)

                tags: List[str] = []
                score = 0.0
                if imminent_deg and is_srv:
                    score += 1000.0
                    tags.append("imminent_serving_degradation")
                if is_srv:
                    score += 400.0
                    tags.append("active_serving_link")
                if imminent_deg and not is_srv:
                    score += 120.0
                    tags.append("backup_edge_risk")
                score += 60.0 * uav_prio
                score += 25.0 * unc_bonus
                # Prefer higher-SNR backup candidates (critical backup selection)
                score += max(-20.0, min(40.0, snr_db))

                per_uav_ranked.append(
                    ScheduledCandidate(
                        uav_id=uid,
                        gnb_idx=gi,
                        gnb_id=gid,
                        priority_score=round(float(score), 4),
                        is_serving=is_srv,
                        imminent_degradation=imminent_deg,
                        reason_tags=tuple(tags) or ("candidate_backup",),
                    )
                )

            per_uav_ranked.sort(key=lambda c: (-c.priority_score, c.gnb_id))
            all_selected.extend(per_uav_ranked[: self.ml_top_k_gnbs])
            all_deferred.extend(per_uav_ranked[self.ml_top_k_gnbs :])

        # Sort global evaluation batch strictly by critical priority descending, canonical ID tie-break
        all_selected.sort(key=lambda c: (-c.priority_score, c.uav_id, c.gnb_id))
        ranking_ms = (time.perf_counter() - t0) * 1000.0
        return SchedulerPlan(
            selected=tuple(all_selected),
            deferred=tuple(all_deferred),
            budget_ms=self.inference_budget_ms,
            ranking_ms=round(float(ranking_ms), 4),
        )

    @staticmethod
    def filter_under_budget(
        candidates: Sequence[ScheduledCandidate],
        *,
        elapsed_ms: float,
        budget_ms: float,
    ) -> Tuple[List[ScheduledCandidate], List[ScheduledCandidate]]:
        """Partition remaining scheduled candidates if wall-clock inference budget is exhausted."""
        if float(elapsed_ms) >= float(budget_ms):
            return [], list(candidates)
        return list(candidates), []
