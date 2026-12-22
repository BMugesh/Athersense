"""Phase 8.8 Multi-Node, Multi-Drone Network Digital Twin Session."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import math
import threading
import time
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from network_intelligence.phase8_5.geometry import GeometricVisibilityKernel, ReflectionKernel
from network_intelligence.phase8_5.session.entity_controller import InteractiveEntityController
from network_intelligence.phase8_5.session.session_config import EntitySpec, WaypointNode
from network_intelligence.phase8_5.session.trajectory_models import (
    EntityControlCommand,
    MotionCommandType,
)
from network_intelligence.phase8_8.multi_node_isac import (
    CovarianceAwareMultiNodeFusion,
    SensorNodeHealth,
)
from network_intelligence.phase8_8.resource_coordinator import (
    CoordinatedResourceAllocator,
    DronePriority,
)
from network_intelligence.phase8_6.predictive_models import CausalPropagationPredictor
from network_intelligence.phase9_2.cooperative_coordinator import CooperativeNetworkCoordinator
from network_intelligence.phase9_2.cooperative_fusion import (
    CooperativeTrackFusionEngine,
    TrackLifecycleState,
)
from network_intelligence.phase9_2.evaluation_harness import evaluate_fusion_and_network_against_truth
from network_intelligence.phase9_2.sensor_to_track import SensorToTrackPipeline
from network_intelligence.phase9_3.orchestrator import Phase93NetworkOrchestrator
from network_intelligence.phase9_3_1.accelerated_orchestrator import AcceleratedPhase93Orchestrator
from network_intelligence.phase9_3_2.phase9_3_2_pipeline import Phase932RealTimePipeline
from simulation.simulation_config import load_config


@dataclass
class NetworkGnbConfig:
    gnb_id: str
    position: Tuple[float, float, float]
    look_at: Tuple[float, float, float]
    tx_power_dbm: float = 30.0
    coverage_radius_m: float = 220.0
    is_primary: bool = False
    sensing_capable: bool = True
    max_drones: int = 2
    health: str = SensorNodeHealth.ONLINE.value
    available: bool = True
    handover_neighbors: Tuple[str, ...] = ()

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def create_default_munich_multi_gnb_configs() -> List[NetworkGnbConfig]:
    """Extend primary + backup Munich gNBs into a 3-node coordinated urban network."""
    cfg = load_config()
    p = cfg.primary_gnb
    b = cfg.backup_gnbs[0]
    return [
        NetworkGnbConfig(
            gnb_id=p.gnb_id,
            position=tuple(float(x) for x in p.position),  # type: ignore[arg-type]
            look_at=tuple(float(x) for x in p.look_at),  # type: ignore[arg-type]
            tx_power_dbm=float(p.tx_power_dbm),
            is_primary=True,
            max_drones=2,
            handover_neighbors=(b.gnb_id, "gNB_east"),
        ),
        NetworkGnbConfig(
            gnb_id=b.gnb_id,
            position=tuple(float(x) for x in b.position),  # type: ignore[arg-type]
            look_at=tuple(float(x) for x in b.look_at),  # type: ignore[arg-type]
            tx_power_dbm=float(b.tx_power_dbm),
            is_primary=False,
            max_drones=2,
            handover_neighbors=(p.gnb_id, "gNB_east"),
        ),
        NetworkGnbConfig(
            gnb_id="gNB_east",
            position=(78.0, 48.0, 30.0),
            look_at=(15.0, 62.0, 12.0),
            tx_power_dbm=29.0,
            is_primary=False,
            max_drones=2,
            handover_neighbors=(p.gnb_id, b.gnb_id),
        ),
    ]


def create_default_multi_drone_specs() -> Tuple[EntitySpec, ...]:
    """Create 3 independent Munich UAVs with distinct altitudes, speeds, and crossing paths."""
    return (
        EntitySpec(
            entity_id="UAV_01",
            entity_type="uav",
            start_pos=(12.0, 74.0, 10.0),
            waypoints=(
                WaypointNode((-24.0, 65.0, 12.0), duration_s=4.5, mode="linear", label="west_shadow_pass"),
                WaypointNode((28.0, 84.0, 16.0), duration_s=5.5, mode="linear", label="plaza_return"),
            ),
        ),
        EntitySpec(
            entity_id="UAV_02",
            entity_type="uav",
            start_pos=(-32.0, 48.0, 22.0),
            waypoints=(
                WaypointNode((38.0, 62.0, 24.0), duration_s=6.0, mode="linear", label="east_corridor"),
                WaypointNode((18.0, 96.0, 20.0), duration_s=4.5, mode="linear", label="north_climb"),
            ),
        ),
        EntitySpec(
            entity_id="UAV_03",
            entity_type="uav",
            start_pos=(42.0, 90.0, 16.0),
            waypoints=(
                WaypointNode((4.0, 52.0, 18.0), duration_s=5.5, mode="linear", label="diagonal_sweep"),
                WaypointNode((-28.0, 88.0, 15.0), duration_s=5.0, mode="linear", label="west_hover"),
            ),
        ),
    )


class _FastVisProxy:
    """Zero-copy visibility proxy routing check_visibility via AcceleratedGeometryEngine."""

    def __init__(self, geom_engine: Any) -> None:
        self._geom = geom_engine
        self.model = geom_engine.vis.model

    @property
    def geometry_version(self) -> str:
        return self._geom.vis.geometry_version

    def check_visibility(
        self,
        source_id: str,
        source_pos: Optional[Sequence[float]],
        target_id: str,
        target_pos: Optional[Sequence[float]],
        ignore_building_id: Optional[str] = None,
    ) -> Any:
        if ignore_building_id is not None or source_pos is None or target_pos is None:
            return self._geom.vis.check_visibility(
                source_id, source_pos, target_id, target_pos, ignore_building_id=ignore_building_id
            )
        return self._geom.check_visibility_fast(source_id, source_pos, target_id, target_pos)


class MultiDroneNetworkSession:
    """Authoritative Phase 8.8 multi-drone, multi-gNB, multi-node ISAC session."""

    def __init__(
        self,
        *,
        drone_specs: Optional[Sequence[EntitySpec]] = None,
        gnb_configs: Optional[Sequence[NetworkGnbConfig]] = None,
        visibility_kernel: Optional[GeometricVisibilityKernel] = None,
        enable_phase9_3: bool = True,
        enable_phase9_3_1: bool = True,
        enable_phase9_3_2: bool = True,
    ) -> None:
        self._lock = threading.RLock()
        self.vis = visibility_kernel or GeometricVisibilityKernel()
        self.refl = ReflectionKernel(self.vis)
        self.gnbs: Dict[str, NetworkGnbConfig] = {
            g.gnb_id: g for g in (gnb_configs or create_default_munich_multi_gnb_configs())
        }
        self._specs: List[EntitySpec] = list(drone_specs or create_default_multi_drone_specs())
        self.entity_ctrl = InteractiveEntityController(self._specs)
        self.enable_phase9_3 = bool(enable_phase9_3)
        self.enable_phase9_3_1 = bool(enable_phase9_3_1)
        self.enable_phase9_3_2 = bool(enable_phase9_3_2)
        self.phase9_3_2_pipeline: Optional[Phase932RealTimePipeline] = (
            Phase932RealTimePipeline(vis_kernel=self.vis, refl_kernel=self.refl)
            if self.enable_phase9_3_2
            else None
        )
        self.fusion = (
            self.phase9_3_2_pipeline.legacy_fusion
            if self.phase9_3_2_pipeline is not None
            else CovarianceAwareMultiNodeFusion(self.vis, self.refl)
        )
        self._eval_vis = (
            _FastVisProxy(self.phase9_3_2_pipeline.geom_engine)
            if self.phase9_3_2_pipeline is not None
            else self.vis
        )
        self.allocator = CoordinatedResourceAllocator(self._eval_vis)  # type: ignore[arg-type]
        self.sensor_pipeline = (
            self.phase9_3_2_pipeline.sensor_pipeline
            if self.phase9_3_2_pipeline is not None
            else SensorToTrackPipeline()
        )
        self.coop_fusion = (
            self.phase9_3_2_pipeline.coop_fusion
            if self.phase9_3_2_pipeline is not None
            else CooperativeTrackFusionEngine(vis_kernel=self.vis, refl_kernel=self.refl)
        )
        self._shared_predictor = CausalPropagationPredictor()
        self.coop_coordinator = CooperativeNetworkCoordinator(
            gnb_configs=[g.to_dict() for g in self.gnbs.values()],
            vis_kernel=self.vis,
            refl_kernel=self.refl,
            codebook=self.allocator.codebook,
            predictor=self._shared_predictor,
        )
        orch_cls = AcceleratedPhase93Orchestrator if enable_phase9_3_1 else Phase93NetworkOrchestrator
        self.phase9_3_orchestrator = orch_cls(
            gnb_configs=[g.to_dict() for g in self.gnbs.values()],
            vis_kernel=self.vis,
            refl_kernel=self.refl,
            codebook=self.allocator.codebook,
            predictor=self._shared_predictor,
        )
        if self.phase9_3_2_pipeline is not None and self.enable_phase9_3 and self.enable_phase9_3_1:
            self.phase9_3_2_pipeline.attach_orchestrator(self.phase9_3_orchestrator)
        self._prev_eval_matches: Dict[str, str] = {}
        self.sim_time_s: float = 0.0
        self.sequence_id: int = 0
        self.priorities: Dict[str, DronePriority] = {}
        self._last_snapshot: Optional[Dict[str, Any]] = None
        self._closed: bool = False

    def close(self) -> None:
        with self._lock:
            if self._closed:
                return
            self._closed = True
            if self.phase9_3_2_pipeline is not None:
                self.phase9_3_2_pipeline.close()
            if hasattr(self.phase9_3_orchestrator, "reset"):
                self.phase9_3_orchestrator.reset()
            self._prev_eval_matches.clear()
            self._last_snapshot = None

    def __enter__(self) -> "MultiDroneNetworkSession":
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> bool:
        self.close()
        return False

    def set_gnb_health(self, gnb_id: str, health: SensorNodeHealth, available: Optional[bool] = None) -> None:
        with self._lock:
            if gnb_id not in self.gnbs:
                raise KeyError(f"Unknown gnb_id: {gnb_id}")
            g = self.gnbs[gnb_id]
            g.health = health.value
            g.available = (health != SensorNodeHealth.OUTAGE) if available is None else bool(available)
            self.phase9_3_orchestrator.bump_state_version()

    def spawn_drone(self, spec: EntitySpec, priority: DronePriority = DronePriority.NOMINAL) -> None:
        with self._lock:
            if any(s.entity_id == spec.entity_id for s in self._specs):
                raise ValueError(f"Drone '{spec.entity_id}' already exists.")
            self._specs.append(spec)
            self.priorities[spec.entity_id] = priority
            # Preserve existing entities and append new state cleanly
            new_st = InteractiveEntityController._state_from_spec(spec)
            self.entity_ctrl._entities[spec.entity_id] = new_st
            self.entity_ctrl._initial_specs = tuple(self._specs)
            self.phase9_3_orchestrator.bump_state_version()

    def despawn_drone(self, entity_id: str) -> None:
        with self._lock:
            self._specs = [s for s in self._specs if s.entity_id != entity_id]
            self.entity_ctrl._entities.pop(entity_id, None)
            self.entity_ctrl._initial_specs = tuple(self._specs)
            self.priorities.pop(entity_id, None)
            self.phase9_3_orchestrator.bump_state_version()

    def apply_drone_command(self, cmd: EntityControlCommand) -> Dict[str, Any]:
        with self._lock:
            seq = self.entity_ctrl.apply_command(cmd, sim_time_s=self.sim_time_s)
            self.phase9_3_orchestrator.bump_state_version()
            return seq.to_dict()

    def step(
        self,
        dt_s: float = 0.25,
        *,
        include_clutter_ghost: bool = False,
        dropout_uav_ids: Optional[Set[str]] = None,
    ) -> Dict[str, Any]:
        with self._lock:
            t0 = time.perf_counter()
            self.sim_time_s = round(self.sim_time_s + float(dt_s), 4)
            self.sequence_id += 1

            states = self.entity_ctrl.step_all(dt_s)
            truth_entities = [s.to_dict() for s in states]
            gnb_list = [g.to_dict() for g in self.gnbs.values()]
            sensor_positions = {g.gnb_id: g.position for g in self.gnbs.values()}

            p932_up = None
            if self.enable_phase9_3_2 and self.phase9_3_2_pipeline is not None:
                p932_up = self.phase9_3_2_pipeline.step_upstream(
                    timestamp_s=self.sim_time_s,
                    sequence_id=self.sequence_id,
                    truth_entities=truth_entities,
                    gnb_list=gnb_list,
                    sensor_positions=sensor_positions,
                    include_clutter_ghost=include_clutter_ghost,
                    dropout_uav_ids=dropout_uav_ids,
                )
                vis_matrix = p932_up.vis_matrix
                raw_obs = p932_up.raw_obs
                fused_tracks = p932_up.legacy_fused_tracks
                suppressed = p932_up.suppressed_ids
                uav_onboard_obs = p932_up.uav_onboard_obs
                accepted_obs = p932_up.accepted_obs
                coop_res = p932_up.coop_res
            else:
                # 1. Per-entity, per-gNB geometric visibility
                vis_matrix = {}
                for ent in truth_entities:
                    eid = ent["entity_id"]
                    vis_matrix[eid] = {}
                    for g in gnb_list:
                        r = self.vis.check_visibility(g["gnb_id"], g["position"], eid, ent["position"])
                        vis_matrix[eid][g["gnb_id"]] = {
                            "status": r.status.value,
                            "distance_m": r.path_distance_m,
                            "obstructing_building_id": r.obstructing_building_id,
                        }

                # 2. Multi-node raw ISAC sensing observations + UAV onboard telemetry -> fusion (ZERO truth leakage!)
                raw_obs = self.fusion.generate_sensor_observations(
                    timestamp_s=self.sim_time_s,
                    truth_entities=truth_entities,
                    sensor_nodes=gnb_list,
                    include_clutter_ghost=include_clutter_ghost,
                )
                fused_tracks, suppressed = self.fusion.fuse_observations(
                    observations=raw_obs,
                    sensor_positions=sensor_positions,
                )

                uav_onboard_obs = self.sensor_pipeline.generate_uav_onboard_observations(
                    timestamp_s=self.sim_time_s,
                    uav_states=truth_entities,
                    vis_kernel=self.vis,
                    gnbs=gnb_list,
                    observation_seq=self.sequence_id,
                )
                p92_raw_obs = [
                    self.sensor_pipeline.from_multi_node_observation(ro) for ro in raw_obs
                ] + list(uav_onboard_obs)
                obs_batch = self.sensor_pipeline.ingest_batch(p92_raw_obs, current_time_s=self.sim_time_s)
                accepted_obs = obs_batch.accepted
                coop_res = self.coop_fusion.step(
                    timestamp_s=self.sim_time_s,
                    observations=accepted_obs,
                    sensor_positions=sensor_positions,
                )
            coop_tracks = coop_res["tracks"]

            # Build strictly sensor-derived operational entities (NEVER pass truth_entities to allocators!)
            sensed_entities: List[Dict[str, Any]] = []
            uav_obs_by_id = {
                o.subject_uav_id: o for o in accepted_obs if o.subject_uav_id and o.estimated_position_m is not None
            }
            used_p88_idxs: set = set()
            for uid in [s.entity_id for s in self._specs]:
                match_ct = next(
                    (
                        ct
                        for ct in coop_tracks
                        if ct.valid and (ct.associated_uav_label == uid or uid in ct.source_uav_ids)
                    ),
                    None,
                )
                if match_ct is not None:
                    pos_est = match_ct.estimated_position_m
                    vel_est = match_ct.estimated_velocity_mps or (0.0, 0.0, 0.0)
                    trk_ref = match_ct.track_id
                elif uid in uav_obs_by_id:
                    uo = uav_obs_by_id[uid]
                    pos_est = uo.estimated_position_m
                    vel_est = uo.estimated_velocity_mps or (0.0, 0.0, 0.0)
                    trk_ref = uo.observation_id
                else:
                    # Fallback strictly to closest spatial ISAC fused track if onboard sensor absent
                    trk_ref = uid
                    pos_est = None
                    vel_est = (0.0, 0.0, 0.0)
                if pos_est is not None:
                    sensed_entities.append(
                        {
                            "entity_id": uid,
                            "position": pos_est,
                            "velocity": vel_est,
                            "track_id": trk_ref,
                            "provenance": "estimated_sensing",
                        }
                    )
            if not sensed_entities and fused_tracks:
                for idx, ft in enumerate(fused_tracks):
                    if idx in used_p88_idxs:
                        continue
                    sensed_entities.append(
                        {
                            "entity_id": ft.track_id,
                            "position": ft.position_m,
                            "velocity": ft.velocity_mps,
                            "track_id": ft.track_id,
                            "provenance": "estimated_sensing",
                        }
                    )

            # 3. Coordinated multi-drone resource intelligence vs nearest baseline (ZERO ground-truth input!)
            unc_map: Dict[str, float] = {t.track_id: t.position_uncertainty_m for t in fused_tracks}
            for se in sensed_entities:
                ct_m = next((ct for ct in coop_tracks if ct.track_id == se["track_id"]), None)
                if ct_m is not None:
                    unc_map[se["entity_id"]] = ct_m.position_std_m

            coord_assigns = self.allocator.allocate_coordinated(
                entities=sensed_entities,
                gnbs=gnb_list,
                track_uncertainties=unc_map,
                priorities=self.priorities,
            )
            base_assigns = self.allocator.allocate_nearest_baseline(
                entities=sensed_entities,
                gnbs=gnb_list,
            )

            p93_record_dict: Optional[Dict[str, Any]] = None
            p93_snap_dict: Optional[Dict[str, Any]] = None
            p93_commit_status: str = "DISABLED"
            p931_telemetry_dict: Optional[Dict[str, Any]] = None
            p932_telemetry_dict: Optional[Dict[str, Any]] = None
            t_orch0 = time.perf_counter()
            if self.enable_phase9_3:
                coop_decision, opt_res, opt_snap, p93_commit_status = self.phase9_3_orchestrator.step(
                    timestamp_s=self.sim_time_s,
                    dt_s=dt_s,
                    registered_uav_ids=[s.entity_id for s in self._specs],
                    fused_tracks=coop_tracks,
                    gnb_configs=gnb_list,
                    recent_uav_observations=accepted_obs,
                    priorities={
                        uid: 3.0 if pr == DronePriority.EMERGENCY else (2.0 if pr == DronePriority.HIGH else 1.0)
                        for uid, pr in self.priorities.items()
                    },
                    enable_ml=True,
                    commit_to_simulation=True,
                )
                p93_record_dict = opt_res.decision_record.to_dict()
                p93_snap_dict = opt_snap.to_summary_dict()
                last_tel = getattr(self.phase9_3_orchestrator, "last_telemetry", None)
                if last_tel is not None:
                    p931_telemetry_dict = last_tel.to_dict()
            else:
                coop_decision = self.coop_coordinator.step(
                    timestamp_s=self.sim_time_s,
                    dt_s=dt_s,
                    registered_uav_ids=[s.entity_id for s in self._specs],
                    fused_tracks=coop_tracks,
                    gnb_configs=gnb_list,
                    recent_uav_observations=accepted_obs,
                    priorities={
                        uid: {"priority_weight": 3.0 if pr == DronePriority.EMERGENCY else (2.0 if pr == DronePriority.HIGH else 1.0)}
                        for uid, pr in self.priorities.items()
                    },
                    enable_ml=True,
                    cooperative=True,
                    commit_to_simulation=True,
                )
            orch_elapsed_ms = (time.perf_counter() - t_orch0) * 1000.0
            if p932_up is not None and self.phase9_3_2_pipeline is not None:
                p932_tel = self.phase9_3_2_pipeline.finalize_tick_telemetry(
                    timestamp_s=self.sim_time_s,
                    fleet_size=len(self._specs),
                    gnb_count=len(gnb_list),
                    upstream=p932_up,
                    orchestrator=self.phase9_3_orchestrator,
                    orchestrator_ms=orch_elapsed_ms,
                )
                p932_telemetry_dict = p932_tel.to_dict()

            # Isolated Evaluation Path (ground truth used ONLY for read-only metrics, never fed back)
            eval_report, self._prev_eval_matches = evaluate_fusion_and_network_against_truth(
                timestamp_s=self.sim_time_s,
                truth_entities=truth_entities,
                fused_tracks=coop_tracks,
                operational_assignments={a.uav_id: a.serving_gnb_id for a in coop_decision.actions},
                gnb_configs=gnb_list,
                vis_kernel=self._eval_vis,
                refl_kernel=self.refl,
                codebook=self.allocator.codebook,
                prev_entity_to_track=self._prev_eval_matches,
            )

            active_obs_raw = getattr(self.vis, "active_obstacles", None) or {}
            active_obstacles = [
                {
                    "obstacle_id": str(oid),
                    "min_xyz": [float(v) for v in bounds[0]],
                    "max_xyz": [float(v) for v in bounds[1]],
                }
                for oid, bounds in active_obs_raw.items()
            ]
            snap = {
                "sequence_id": self.sequence_id,
                "simulation_time_s": self.sim_time_s,
                "coord_frame": "munich_enu_m",
                "environment_version": self.vis.geometry_version,
                "dynamic_obstacles": active_obstacles,
                "gnbs": gnb_list,
                "ground_truth_entities": truth_entities,
                "visibility_matrix": vis_matrix,
                "raw_sensor_observations": [o.to_dict() for o in raw_obs],
                "uav_onboard_observations": [o.to_dict() for o in uav_onboard_obs],
                "suppressed_observation_ids": suppressed,
                "fused_tracks": [t.to_dict() for t in fused_tracks],
                "cooperative_fused_tracks": [t.to_dict() for t in coop_tracks],
                "cooperative_track_counts": coop_res["counts"],
                "cooperative_decision": coop_decision.to_dict(),
                "phase9_3_optimization": p93_record_dict,
                "phase9_3_snapshot": p93_snap_dict,
                "phase9_3_commit_status": p93_commit_status,
                "phase9_3_1_telemetry": p931_telemetry_dict,
                "phase9_3_2_telemetry": p932_telemetry_dict,
                "evaluation_metrics": eval_report.to_dict(),
                "ground_truth_isolated": True,
                "resource_assignments": [a.to_dict() for a in coord_assigns],
                "baseline_assignments": [a.to_dict() for a in base_assigns],
                "metrics": {
                    "drone_count": len(truth_entities),
                    "active_gnb_count": sum(1 for g in gnb_list if g["available"]),
                    "raw_obs_count": len(raw_obs),
                    "fused_track_count": len(fused_tracks),
                    "suppressed_ghost_or_dup_count": len(suppressed),
                    "coordinated_mean_margin_db": round(
                        sum(a.estimated_link_margin_db for a in coord_assigns) / max(1, len(coord_assigns)), 2
                    ),
                    "baseline_mean_margin_db": round(
                        sum(a.estimated_link_margin_db for a in base_assigns) / max(1, len(base_assigns)), 2
                    ),
                    "coordinated_max_gnb_load": max(
                        (sum(1 for a in coord_assigns if a.serving_gnb_id == g["gnb_id"]) for g in gnb_list),
                        default=0,
                    ),
                    "baseline_max_gnb_load": max(
                        (sum(1 for a in base_assigns if a.serving_gnb_id == g["gnb_id"]) for g in gnb_list),
                        default=0,
                    ),
                    "congestion_offload_count": sum(1 for a in coord_assigns if a.congestion_offloaded),
                    "tick_latency_ms": round((time.perf_counter() - t0) * 1000.0, 3),
                },
            }
            self._last_snapshot = snap
            self._last_accepted_obs = accepted_obs
            self._last_coop_tracks = coop_tracks
            self._last_coop_decision = coop_decision
            return snap
