"""Phase 9.3.3 Bounded Runtime Observability & Health Monitor (Stage H).

Tracks session, pipeline, resource, and performance health with O(1) bounded memory
and zero ground-truth access or mutation of operational network decisions.
"""

from __future__ import annotations

from collections import deque
from dataclasses import asdict, dataclass
from enum import Enum
import math
import os
import threading
from typing import Any, Deque, Dict, Optional

import numpy as np
import psutil


class HealthState(str, Enum):
    HEALTHY = "HEALTHY"
    DEGRADED = "DEGRADED"
    RECOVERING = "RECOVERING"
    FAILED = "FAILED"


@dataclass(frozen=True)
class RuntimeHealthReport:
    health_state: str
    session_id: str
    lifecycle_state: str
    tick: int
    sim_time_s: float
    last_successful_tick: int
    last_failure: Optional[str]
    recovery_status: str
    fault_recovery_duration_ticks: Optional[int]
    observation_count: int
    dropped_observations: int
    invalid_observations: int
    track_counts: Dict[str, int]
    prediction_validity_ratio: float
    allocation_success_rate: float
    safety_rejections_total: int
    rss_mb: Optional[float]
    cache_occupancy: Dict[str, int]
    queue_occupancy: int
    active_workers: int
    pending_tasks: int
    recent_tick_ms: float
    rolling_p50_ms: float
    rolling_p95_ms: float
    rolling_p99_ms: float
    rolling_max_ms: float
    slowest_stage: str
    ground_truth_accessed: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class RuntimeHealthMonitor:
    """Lightweight read-only bounded ring-buffer monitor (< 0.05 ms/tick)."""

    def __init__(
        self,
        *,
        session_id: str,
        window_size: int = 256,
        rss_sample_interval_ticks: int = 25,
    ) -> None:
        self.session_id = str(session_id)
        self.window_size = max(16, int(window_size))
        self.rss_sample_interval_ticks = max(1, int(rss_sample_interval_ticks))

        self._latencies_ms: Deque[float] = deque(maxlen=self.window_size)
        self._stage_sums_ms: Dict[str, float] = {}
        self._tick: int = 0
        self._sim_time_s: float = 0.0
        self._last_success_tick: int = 0
        self._last_failure: Optional[str] = None
        self._in_recovery: bool = False
        self._recovery_start_tick: Optional[int] = None
        self._last_recovery_duration_ticks: Optional[int] = None
        self._failed: bool = False

        self._obs_count: int = 0
        self._dropped_obs: int = 0
        self._invalid_obs: int = 0
        self._track_counts: Dict[str, int] = {}
        self._pred_valid_cnt: int = 0
        self._pred_total_cnt: int = 0
        self._alloc_ok_cnt: int = 0
        self._alloc_total_cnt: int = 0
        self._safety_rejections_total: int = 0

        self._proc = psutil.Process(os.getpid())
        self._last_rss_mb: Optional[float] = round(self._proc.memory_info().rss / (1024 * 1024), 3)
        self._cache_occ: Dict[str, int] = {}
        self._queue_occ: int = 0
        self._pending_tasks: int = 0

    def record_tick(
        self,
        *,
        tick: int,
        sim_time_s: float,
        lifecycle_state: str,
        tick_ms: float,
        observation_count: int = 0,
        dropped_observations: int = 0,
        invalid_observations: int = 0,
        track_counts: Optional[Dict[str, int]] = None,
        prediction_valid_count: int = 0,
        prediction_total_count: int = 0,
        allocation_ok: bool = True,
        safety_rejections: int = 0,
        stage_timings_ms: Optional[Dict[str, float]] = None,
        cache_occupancy: Optional[Dict[str, int]] = None,
        queue_occupancy: int = 0,
        pending_tasks: int = 0,
        degraded: bool = False,
        recovering: bool = False,
    ) -> None:
        self._tick = int(tick)
        self._sim_time_s = float(sim_time_s)
        self._last_success_tick = self._tick
        self._latencies_ms.append(float(tick_ms))

        self._obs_count = int(observation_count)
        self._dropped_obs += int(dropped_observations)
        self._invalid_obs += int(invalid_observations)
        if track_counts is not None:
            self._track_counts = dict(track_counts)

        self._pred_valid_cnt += int(prediction_valid_count)
        self._pred_total_cnt += int(prediction_total_count)
        self._alloc_total_cnt += 1
        if allocation_ok:
            self._alloc_ok_cnt += 1
        self._safety_rejections_total += int(safety_rejections)

        if stage_timings_ms:
            for k, v in stage_timings_ms.items():
                if math.isfinite(float(v)):
                    self._stage_sums_ms[k] = self._stage_sums_ms.get(k, 0.0) + float(v)

        if cache_occupancy is not None:
            self._cache_occ = dict(cache_occupancy)
        self._queue_occ = int(queue_occupancy)
        self._pending_tasks = int(pending_tasks)

        if degraded or recovering:
            if not self._in_recovery:
                self._in_recovery = True
                self._recovery_start_tick = self._tick
        else:
            if self._in_recovery and self._recovery_start_tick is not None:
                self._last_recovery_duration_ticks = max(1, self._tick - self._recovery_start_tick)
            self._in_recovery = False
            self._recovery_start_tick = None

        if self._tick % self.rss_sample_interval_ticks == 0:
            self._last_rss_mb = round(self._proc.memory_info().rss / (1024 * 1024), 3)

        self._lifecycle_state = str(lifecycle_state)
        self._degraded_flag = bool(degraded)
        self._recovering_flag = bool(recovering)

    def record_failure(self, reason: str, *, terminal: bool = False) -> None:
        self._last_failure = str(reason)
        if terminal:
            self._failed = True

    def report(self, *, lifecycle_state: Optional[str] = None) -> RuntimeHealthReport:
        lc = str(lifecycle_state or getattr(self, "_lifecycle_state", "CREATED"))
        if self._failed or lc == "FAILED":
            state = HealthState.FAILED.value
        elif getattr(self, "_recovering_flag", False):
            state = HealthState.RECOVERING.value
        elif getattr(self, "_degraded_flag", False):
            state = HealthState.DEGRADED.value
        else:
            state = HealthState.HEALTHY.value

        arr = np.asarray(self._latencies_ms, dtype=np.float64) if self._latencies_ms else np.zeros(1, dtype=np.float64)
        slowest = max(self._stage_sums_ms.items(), key=lambda kv: kv[1])[0] if self._stage_sums_ms else "none"

        return RuntimeHealthReport(
            health_state=state,
            session_id=self.session_id,
            lifecycle_state=lc,
            tick=self._tick,
            sim_time_s=round(self._sim_time_s, 4),
            last_successful_tick=self._last_success_tick,
            last_failure=self._last_failure,
            recovery_status="recovering" if self._in_recovery else ("failed" if self._failed else "nominal"),
            fault_recovery_duration_ticks=self._last_recovery_duration_ticks,
            observation_count=self._obs_count,
            dropped_observations=self._dropped_obs,
            invalid_observations=self._invalid_obs,
            track_counts=dict(self._track_counts),
            prediction_validity_ratio=round(self._pred_valid_cnt / max(1, self._pred_total_cnt), 4),
            allocation_success_rate=round(self._alloc_ok_cnt / max(1, self._alloc_total_cnt), 4),
            safety_rejections_total=self._safety_rejections_total,
            rss_mb=self._last_rss_mb,
            cache_occupancy=dict(self._cache_occ),
            queue_occupancy=self._queue_occ,
            active_workers=threading.active_count(),
            pending_tasks=self._pending_tasks,
            recent_tick_ms=round(float(arr[-1]), 3),
            rolling_p50_ms=round(float(np.percentile(arr, 50)), 3),
            rolling_p95_ms=round(float(np.percentile(arr, 95)), 3),
            rolling_p99_ms=round(float(np.percentile(arr, 99)), 3),
            rolling_max_ms=round(float(np.max(arr)), 3),
            slowest_stage=slowest,
            ground_truth_accessed=False,
        )
