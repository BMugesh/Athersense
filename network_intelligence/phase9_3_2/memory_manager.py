"""Phase 9.3.2 Bounded Session Resource & Memory Manager (Stage H).

Tracks, audits, enforces, and cleanly releases memory across:
- Geometry visibility & reflection caches
- Telemetry deduplication caches
- Track fusion expired history & per-track metadata bounds
- Orchestrator prediction caches & tick telemetry buffers

Guarantees zero unbounded per-tick growth while never prematurely deleting active
track state required for operational decisions or safety checks.
"""

from __future__ import annotations

from collections import deque
from dataclasses import asdict, dataclass
from typing import Any, Deque, Dict, Optional


@dataclass(frozen=True)
class ResourceOccupancyReport:
    vis_cache_entries: int
    vis_cache_limit: int
    refl_cache_entries: int
    refl_cache_limit: int
    seen_obs_entries: int
    seen_obs_limit: int
    expired_track_entries: int
    expired_track_limit: int
    pred_cache_entries: int
    pred_cache_limit: int
    active_tracks: int
    telemetry_history_entries: int
    telemetry_history_limit: int
    all_bounded: bool

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class BoundedSessionResourceManager:
    """Enforces bounded resource policies and clean shutdown release."""

    def __init__(self, *, max_telemetry_history: int = 256) -> None:
        self.max_telemetry_history = max(16, int(max_telemetry_history))
        self.telemetry_history: Deque[Dict[str, Any]] = deque(maxlen=self.max_telemetry_history)
        self._closed: bool = False

    def record_tick_telemetry(self, entry: Dict[str, Any]) -> None:
        if not self._closed:
            self.telemetry_history.append(entry)

    def inspect_occupancy(
        self,
        *,
        geom_engine: Optional[Any] = None,
        sensor_pipeline: Optional[Any] = None,
        coop_fusion: Optional[Any] = None,
        orchestrator: Optional[Any] = None,
    ) -> ResourceOccupancyReport:
        vis_n = len(getattr(geom_engine, "_vis_cache", ())) if geom_engine is not None else 0
        vis_lim = int(getattr(geom_engine, "max_vis_cache", 0)) if geom_engine is not None else 0
        refl_n = len(getattr(geom_engine, "_refl_cache", ())) if geom_engine is not None else 0
        refl_lim = int(getattr(geom_engine, "max_refl_cache", 0)) if geom_engine is not None else 0

        seen_ids = getattr(sensor_pipeline, "_seen_ids", getattr(sensor_pipeline, "_seen_obs_ids", ())) if sensor_pipeline is not None else ()
        seen_n = len(seen_ids)
        seen_lim = int(getattr(sensor_pipeline, "max_seen_cache", 0)) if sensor_pipeline is not None else 0

        exp_hist = getattr(coop_fusion, "_expired_history", ()) if coop_fusion is not None else ()
        exp_n = len(exp_hist)
        exp_lim = int(getattr(coop_fusion, "max_expired_history", max(exp_n, 0))) if coop_fusion is not None else 0
        active_n = len(getattr(coop_fusion, "_tracks", ())) if coop_fusion is not None else 0

        pred_cache = getattr(orchestrator, "pred_cache", None) if orchestrator is not None else None
        pred_n = len(getattr(pred_cache, "_entries", ())) if pred_cache is not None else 0
        pred_lim = int(getattr(pred_cache, "max_entries", 0)) if pred_cache is not None else 0

        bounded = (
            (vis_lim == 0 or vis_n <= vis_lim)
            and (refl_lim == 0 or refl_n <= refl_lim)
            and (seen_lim == 0 or seen_n <= seen_lim)
            and (exp_lim == 0 or exp_n <= exp_lim)
            and (pred_lim == 0 or pred_n <= pred_lim)
            and (len(self.telemetry_history) <= self.max_telemetry_history)
        )

        return ResourceOccupancyReport(
            vis_cache_entries=vis_n,
            vis_cache_limit=vis_lim,
            refl_cache_entries=refl_n,
            refl_cache_limit=refl_lim,
            seen_obs_entries=seen_n,
            seen_obs_limit=seen_lim,
            expired_track_entries=exp_n,
            expired_track_limit=exp_lim,
            pred_cache_entries=pred_n,
            pred_cache_limit=pred_lim,
            active_tracks=active_n,
            telemetry_history_entries=len(self.telemetry_history),
            telemetry_history_limit=self.max_telemetry_history,
            all_bounded=bounded,
        )

    def cleanup(
        self,
        *,
        geom_engine: Optional[Any] = None,
        sensor_pipeline: Optional[Any] = None,
        coop_fusion: Optional[Any] = None,
        orchestrator: Optional[Any] = None,
        release_active_tracks: bool = True,
    ) -> None:
        """Explicit deterministic resource release on session close or reset."""
        if geom_engine is not None and hasattr(geom_engine, "clear_caches"):
            geom_engine.clear_caches()
        if sensor_pipeline is not None:
            for attr in ("_seen_ids", "_seen_obs_ids", "_seen_order", "_seen_deque", "_last_source_ts"):
                col = getattr(sensor_pipeline, attr, None)
                if col is not None and hasattr(col, "clear"):
                    col.clear()
        if coop_fusion is not None:
            if release_active_tracks and hasattr(coop_fusion, "reset"):
                coop_fusion.reset()
            elif hasattr(coop_fusion, "_expired_history"):
                coop_fusion._expired_history.clear()
        if orchestrator is not None:
            if hasattr(orchestrator, "geom_cache") and orchestrator.geom_cache is not None:
                orchestrator.geom_cache._vis_cache.clear()
                orchestrator.geom_cache._refl_cache.clear()
                orchestrator.geom_cache._uav_mesh_dist_cache.clear()
            if hasattr(orchestrator, "pred_cache") and orchestrator.pred_cache is not None:
                orchestrator.pred_cache.invalidate_all()
        self.telemetry_history.clear()
        self._closed = bool(release_active_tracks)
