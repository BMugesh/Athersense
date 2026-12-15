"""Phase 9.3.2 Unified Real-Time Sensing, Fusion & Geometry Pipeline (Stages B–H).

Integrates:
- AcceleratedGeometryEngine (vectorized AABB visibility + fast 1st-order reflections)
- AcceleratedIsacSynthesizer (batched ISAC observations with identical noise models)
- AcceleratedGnssImuPipeline (vectorized GNSS/IMU + batched validation + O(1) dedup)
- AcceleratedCooperativeFusionEngine (batched EKF, solve KF, vectorized assoc, fast CI)
- AcceleratedTickGeometryCache (drops into Phase 9.3.1 orchestrator with zero 9.3.1 edits)
- BoundedSessionResourceManager (bounded caches & deterministic cleanup)
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
import time
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

import numpy as np

from network_intelligence.phase8_5.geometry import (
    GeometricVisibilityKernel,
    ReflectionKernel,
    VisibilityResult,
)
from network_intelligence.phase8_8.multi_node_isac import (
    CovarianceAwareMultiNodeFusion,
    MultiNodeSensorObservation,
)
from network_intelligence.phase9_2.cooperative_fusion import (
    CooperativeTrackFusionEngine,
    TrackLifecycleState,
)
from network_intelligence.phase9_2.observation_schema import UavSensorObservation
from network_intelligence.phase9_2.sensor_to_track import SensorToTrackPipeline
from network_intelligence.phase9_3_1.fast_feature_builder import TickGeometryFeatureCache, _qpos
from network_intelligence.phase9_3_2.fast_fusion import AcceleratedCooperativeFusionEngine
from network_intelligence.phase9_3_2.fast_geometry import AcceleratedGeometryEngine
from network_intelligence.phase9_3_2.isac_accel import AcceleratedIsacSynthesizer
from network_intelligence.phase9_3_2.memory_manager import (
    BoundedSessionResourceManager,
    ResourceOccupancyReport,
)
from network_intelligence.phase9_3_2.telemetry_accel import AcceleratedGnssImuPipeline


class AcceleratedTickGeometryCache(TickGeometryFeatureCache):
    """Drop-in replacement for Phase 9.3.1 TickGeometryFeatureCache using Phase 9.3.2 fast geometry.

    Shares the session-wide `AcceleratedGeometryEngine` across ISAC, GNSS/IMU,
    track fusion, and the Phase 9.3.1 orchestrator, accelerating NLoS reflection
    queries via `generate_reflections_fast` without modifying any Phase 9.3.1 file.
    """

    def __init__(
        self,
        *,
        geom_engine: AcceleratedGeometryEngine,
        max_vis_cache_entries: int = 2048,
        max_refl_cache_entries: int = 512,
    ) -> None:
        super().__init__(
            vis_kernel=geom_engine.vis,
            refl_kernel=geom_engine.refl,
            max_vis_cache_entries=max_vis_cache_entries,
            max_refl_cache_entries=max_refl_cache_entries,
        )
        self.geom_engine = geom_engine

    def begin_tick(self) -> None:
        self.geom_engine._sync_version()
        super().begin_tick()

    def prefetch_visibility_batch(
        self,
        queries: Sequence[Tuple[str, Sequence[float], str, Sequence[float]]],
    ) -> None:
        self.sync_geometry_version()
        # Populates unified geom_engine._vis_cache directly without duplicate copy
        self.geom_engine.check_visibility_batch(queries)

    def check_visibility_cached(
        self,
        gnb_id: str,
        gnb_pos: Sequence[float],
        target_id: str,
        target_pos: Sequence[float],
    ) -> VisibilityResult:
        self.sync_geometry_version()
        return self.geom_engine.check_visibility_fast(gnb_id, gnb_pos, target_id, target_pos)

    def generate_reflections_cached(
        self,
        gnb_id: str,
        gnb_pos: Sequence[float],
        target_id: str,
        target_pos: Sequence[float],
        max_candidates: int = 6,
    ) -> List[Any]:
        self.sync_geometry_version()
        q_t = _qpos(target_pos)
        key = (str(gnb_id), q_t, int(max_candidates))
        res = self._refl_cache.get(key)
        if res is not None:
            self._refl_cache.move_to_end(key)
            return res
        if max_candidates < 6:
            key6 = (str(gnb_id), q_t, 6)
            res6 = self._refl_cache.get(key6)
            if res6 is not None:
                self._refl_cache.move_to_end(key6)
                return res6[:max_candidates]
        cands = self.geom_engine.generate_reflections_fast(
            gnb_id, gnb_pos, target_id, target_pos, max_candidates=max_candidates
        )
        self._refl_cache[key] = cands
        while len(self._refl_cache) > self.max_refl_cache_entries:
            self._refl_cache.popitem(last=False)
        return cands


@dataclass(frozen=True)
class Phase932UpstreamResult:
    vis_matrix: Dict[str, Dict[str, Any]]
    raw_obs: List[MultiNodeSensorObservation]
    legacy_fused_tracks: List[Any]
    suppressed_ids: List[str]
    uav_onboard_obs: List[UavSensorObservation]
    accepted_obs: List[UavSensorObservation]
    coop_res: Dict[str, Any]
    timings_ms: Dict[str, float]


@dataclass(frozen=True)
class Phase932TickTelemetry:
    timestamp_s: float
    fleet_size: int
    gnb_count: int
    observation_count: int
    track_count: int
    vis_matrix_ms: float
    isac_ms: float
    gnss_imu_ms: float
    validation_ms: float
    sensor_to_track_ms: float
    fusion_total_ms: float
    orchestrator_ms: float
    total_upstream_ms: float
    memory_all_bounded: bool
    vis_cache_entries: int
    refl_cache_entries: int
    pred_cache_entries: int
    expired_history_entries: int

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class Phase932RealTimePipeline:
    """Unified Phase 9.3.2 upstream & geometry acceleration coordinator."""

    def __init__(
        self,
        *,
        vis_kernel: Optional[GeometricVisibilityKernel] = None,
        refl_kernel: Optional[ReflectionKernel] = None,
        enable_isac_accel: bool = True,
        enable_telemetry_accel: bool = True,
        enable_fusion_accel: bool = True,
        enable_orch_geom_accel: bool = True,
        use_fast_ekf: Optional[bool] = None,
        use_fast_ci: Optional[bool] = None,
        use_fast_assoc: Optional[bool] = None,
        max_vis_cache: int = 1024,
        max_refl_cache: int = 256,
        max_seen_cache: int = 1024,
        max_expired_history: int = 64,
    ) -> None:
        self.vis = vis_kernel or GeometricVisibilityKernel()
        self.refl = refl_kernel or ReflectionKernel(self.vis)
        self.enable_isac_accel = bool(enable_isac_accel)
        self.enable_telemetry_accel = bool(enable_telemetry_accel)
        self.enable_fusion_accel = bool(enable_fusion_accel)
        self.enable_orch_geom_accel = bool(enable_orch_geom_accel)
        ekf_flag = self.enable_fusion_accel if use_fast_ekf is None else bool(use_fast_ekf)
        ci_flag = self.enable_fusion_accel if use_fast_ci is None else bool(use_fast_ci)
        assoc_flag = self.enable_fusion_accel if use_fast_assoc is None else bool(use_fast_assoc)

        self.geom_engine = AcceleratedGeometryEngine(
            vis_kernel=self.vis,
            refl_kernel=self.refl,
            max_vis_cache=max_vis_cache,
            max_refl_cache=max_refl_cache,
        )
        self.isac_synth = AcceleratedIsacSynthesizer(
            vis_kernel=self.vis,
            refl_kernel=self.refl,
            geom_engine=self.geom_engine,
        )
        self.legacy_fusion = CovarianceAwareMultiNodeFusion(self.vis, self.refl)

        if self.enable_telemetry_accel:
            self.sensor_pipeline: SensorToTrackPipeline = AcceleratedGnssImuPipeline(
                vis_kernel=self.vis,
                refl_kernel=self.refl,
                geom_engine=self.geom_engine,
                max_seen_cache=max_seen_cache,
            )
        else:
            self.sensor_pipeline = SensorToTrackPipeline(max_seen_cache=max_seen_cache)

        if ekf_flag or ci_flag or assoc_flag:
            self.coop_fusion: CooperativeTrackFusionEngine = AcceleratedCooperativeFusionEngine(
                vis_kernel=self.vis,
                refl_kernel=self.refl,
                geom_engine=self.geom_engine,
                max_expired_history=max_expired_history,
                use_fast_ekf=ekf_flag,
                use_fast_ci=ci_flag,
                use_fast_assoc=assoc_flag,
            )
        else:
            self.coop_fusion = CooperativeTrackFusionEngine(vis_kernel=self.vis, refl_kernel=self.refl)

        self.resource_manager = BoundedSessionResourceManager()
        self.last_telemetry: Optional[Phase932TickTelemetry] = None

    def attach_orchestrator(self, orchestrator: Any) -> None:
        """Bind AcceleratedTickGeometryCache onto AcceleratedPhase93Orchestrator cleanly."""
        if not self.enable_orch_geom_accel:
            return
        if not hasattr(orchestrator, "geom_cache") or not hasattr(orchestrator, "_vis_shim"):
            return
        fast_gc = AcceleratedTickGeometryCache(geom_engine=self.geom_engine)
        orchestrator.geom_cache = fast_gc
        orchestrator._vis_shim._gc = fast_gc
        if hasattr(orchestrator, "planner") and orchestrator.planner is not None:
            orchestrator.planner.vis = orchestrator._vis_shim
        if hasattr(orchestrator, "optimizer") and orchestrator.optimizer is not None:
            orchestrator.optimizer.vis = orchestrator._vis_shim

    def step_upstream(
        self,
        *,
        timestamp_s: float,
        sequence_id: int,
        truth_entities: Sequence[Dict[str, Any]],
        gnb_list: Sequence[Dict[str, Any]],
        sensor_positions: Dict[str, Tuple[float, float, float]],
        include_clutter_ghost: bool = False,
        dropout_uav_ids: Optional[Set[str]] = None,
    ) -> Phase932UpstreamResult:
        """Execute visibility matrix, ISAC synthesis, GNSS/IMU telemetry, validation, and fusion."""
        t_vis0 = time.perf_counter()
        if self.enable_isac_accel or self.enable_telemetry_accel or self.enable_orch_geom_accel:
            # Batch ALL entity x gNB visibility queries in ONE vectorized C/NumPy pass
            queries = [
                (str(g["gnb_id"]), g["position"], str(ent["entity_id"]), ent["position"])
                for ent in truth_entities
                for g in gnb_list
            ]
            batch_res = self.geom_engine.check_visibility_batch(queries)
            vis_matrix: Dict[str, Dict[str, Any]] = {str(ent["entity_id"]): {} for ent in truth_entities}
            q_i = 0
            for ent in truth_entities:
                eid = str(ent["entity_id"])
                row = vis_matrix[eid]
                for g in gnb_list:
                    r = batch_res[q_i]
                    q_i += 1
                    row[str(g["gnb_id"])] = {
                        "status": r.status.value,
                        "distance_m": r.path_distance_m,
                        "obstructing_building_id": r.obstructing_building_id,
                    }
        else:
            vis_matrix = {}
            for ent in truth_entities:
                eid = str(ent["entity_id"])
                vis_matrix[eid] = {}
                for g in gnb_list:
                    r = self.vis.check_visibility(g["gnb_id"], g["position"], eid, ent["position"])
                    vis_matrix[eid][str(g["gnb_id"])] = {
                        "status": r.status.value,
                        "distance_m": r.path_distance_m,
                        "obstructing_building_id": r.obstructing_building_id,
                    }
        vis_ms = (time.perf_counter() - t_vis0) * 1000.0

        # ISAC synthesis (batched visibility reuse when accelerated)
        t_isac0 = time.perf_counter()
        if self.enable_isac_accel:
            raw_obs = self.isac_synth.generate_sensor_observations(
                timestamp_s=timestamp_s,
                truth_entities=truth_entities,
                sensor_nodes=gnb_list,
                include_clutter_ghost=include_clutter_ghost,
                use_batch_geometry=True,
            )
        else:
            raw_obs = self.legacy_fusion.generate_sensor_observations(
                timestamp_s=timestamp_s,
                truth_entities=truth_entities,
                sensor_nodes=gnb_list,
                include_clutter_ghost=include_clutter_ghost,
            )
        isac_ms = (time.perf_counter() - t_isac0) * 1000.0

        t_lf0 = time.perf_counter()
        fused_tracks, suppressed = self.legacy_fusion.fuse_observations(
            observations=raw_obs,
            sensor_positions=sensor_positions,
        )
        legacy_fuse_ms = (time.perf_counter() - t_lf0) * 1000.0

        # GNSS/IMU generation + conversion + validation
        t_gnss0 = time.perf_counter()
        uav_onboard_obs = self.sensor_pipeline.generate_uav_onboard_observations(
            timestamp_s=timestamp_s,
            uav_states=truth_entities,
            vis_kernel=self.vis,
            gnbs=gnb_list,
            dropout_uav_ids=dropout_uav_ids,
            observation_seq=sequence_id,
        )
        gnss_ms = (time.perf_counter() - t_gnss0) * 1000.0

        t_s2t0 = time.perf_counter()
        p92_raw_obs = [
            self.sensor_pipeline.from_multi_node_observation(ro) for ro in raw_obs
        ] + list(uav_onboard_obs)
        s2t_ms = (time.perf_counter() - t_s2t0) * 1000.0

        t_val0 = time.perf_counter()
        obs_batch = self.sensor_pipeline.ingest_batch(p92_raw_obs, current_time_s=timestamp_s)
        val_ms = (time.perf_counter() - t_val0) * 1000.0

        # Cooperative track fusion
        t_fus0 = time.perf_counter()
        coop_res = self.coop_fusion.step(
            timestamp_s=timestamp_s,
            observations=obs_batch.accepted,
            sensor_positions=sensor_positions,
        )
        fusion_ms = (time.perf_counter() - t_fus0) * 1000.0

        return Phase932UpstreamResult(
            vis_matrix=vis_matrix,
            raw_obs=raw_obs,
            legacy_fused_tracks=fused_tracks,
            suppressed_ids=suppressed,
            uav_onboard_obs=uav_onboard_obs,
            accepted_obs=obs_batch.accepted,
            coop_res=coop_res,
            timings_ms={
                "vis_matrix_ms": round(vis_ms, 4),
                "isac_ms": round(isac_ms, 4),
                "legacy_fuse_ms": round(legacy_fuse_ms, 4),
                "gnss_imu_ms": round(gnss_ms, 4),
                "sensor_to_track_ms": round(s2t_ms, 4),
                "validation_ms": round(val_ms, 4),
                "fusion_total_ms": round(fusion_ms, 4),
            },
        )

    def finalize_tick_telemetry(
        self,
        *,
        timestamp_s: float,
        fleet_size: int,
        gnb_count: int,
        upstream: Phase932UpstreamResult,
        orchestrator: Any,
        orchestrator_ms: float,
    ) -> Phase932TickTelemetry:
        occ: ResourceOccupancyReport = self.resource_manager.inspect_occupancy(
            geom_engine=self.geom_engine,
            sensor_pipeline=self.sensor_pipeline,
            coop_fusion=self.coop_fusion,
            orchestrator=orchestrator,
        )
        tm = upstream.timings_ms
        total_up = (
            tm["vis_matrix_ms"]
            + tm["isac_ms"]
            + tm["legacy_fuse_ms"]
            + tm["gnss_imu_ms"]
            + tm["sensor_to_track_ms"]
            + tm["validation_ms"]
            + tm["fusion_total_ms"]
        )
        tel = Phase932TickTelemetry(
            timestamp_s=round(float(timestamp_s), 4),
            fleet_size=int(fleet_size),
            gnb_count=int(gnb_count),
            observation_count=len(upstream.raw_obs) + len(upstream.uav_onboard_obs),
            track_count=len(upstream.coop_res.get("tracks", ())),
            vis_matrix_ms=tm["vis_matrix_ms"],
            isac_ms=tm["isac_ms"],
            gnss_imu_ms=tm["gnss_imu_ms"],
            validation_ms=tm["validation_ms"],
            sensor_to_track_ms=tm["sensor_to_track_ms"],
            fusion_total_ms=tm["fusion_total_ms"],
            orchestrator_ms=round(float(orchestrator_ms), 4),
            total_upstream_ms=round(total_up, 4),
            memory_all_bounded=occ.all_bounded,
            vis_cache_entries=occ.vis_cache_entries,
            refl_cache_entries=occ.refl_cache_entries,
            pred_cache_entries=occ.pred_cache_entries,
            expired_history_entries=occ.expired_track_entries,
        )
        self.last_telemetry = tel
        self.resource_manager.record_tick_telemetry(tel.to_dict())
        return tel

    def reset(self) -> None:
        self.geom_engine.clear_caches()
        self.sensor_pipeline.reset()
        self.coop_fusion.reset()
        self.resource_manager.telemetry_history.clear()
        self.last_telemetry = None

    def close(self) -> None:
        self.resource_manager.cleanup(
            geom_engine=self.geom_engine,
            sensor_pipeline=self.sensor_pipeline,
            coop_fusion=self.coop_fusion,
            release_active_tracks=True,
        )
