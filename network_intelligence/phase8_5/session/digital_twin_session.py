"""Unified deterministic DigitalTwinSession for Stage 8.5.1."""

from __future__ import annotations

from dataclasses import dataclass
import copy
import math
import pickle
from pathlib import Path
import threading
import time
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple
import uuid

import numpy as np
import pandas as pd

from typing import TYPE_CHECKING, Any, Dict, List, Mapping, Optional, Sequence, Tuple
if TYPE_CHECKING:
    from network_intelligence.phase8_6.predictive_models import CausalPropagationPredictor
    from network_intelligence.phase8_6.recovery_controller import AutonomousRecoveryController

from controller.beam_manager import BeamCodebook
from network_intelligence.phase8_4.decision_engine import AdaptiveDecisionEngine
from network_intelligence.phase8_4.orchestrator import ClosedLoopOrchestrator
from network_intelligence.phase8_4.unified_state import TargetTrackState
from network_intelligence.phase8_5.adapters.dsp_cache_adapter import SafeDspDetectionCache
from network_intelligence.phase8_5.adapters.state_integrity import HardenedStateEstimator
from network_intelligence.phase8_5.faults.fault_injector import FaultInjector
from network_intelligence.phase8_5.faults.fault_models import (
    ActiveFaultState,
    FaultEvent,
    FaultSpec,
)
from network_intelligence.phase8_5.geometry.facade_model import MunichFacadeModel
from network_intelligence.phase8_5.geometry.geometry_types import VisibilityStatus
from network_intelligence.phase8_5.geometry.reflection_kernel import ReflectionKernel
from network_intelligence.phase8_5.geometry.visibility_kernel import GeometricVisibilityKernel
from network_intelligence.phase8_5.propagation.geometric_link_estimator import (
    build_phase8_6_causal_feature_row,
    estimate_geometric_link_for_gnb,
)
from network_intelligence.phase8_5.session.entity_controller import InteractiveEntityController
from network_intelligence.phase8_5.session.session_clock import SessionClock
from network_intelligence.phase8_5.session.session_config import (
    EntitySpec,
    SessionConfig,
    SessionLifecycleState,
    SessionMode,
)
from network_intelligence.phase8_5.session.session_events import SessionEvent, SessionEventLog
from network_intelligence.phase8_5.session.session_snapshot import TwinSnapshot
from network_intelligence.phase8_5.session.session_state import EntityTruthState, GnbNodeState
from network_intelligence.phase8_5.session.session_validation import (
    InvalidLifecycleTransitionError,
    validate_lifecycle_transition,
    validate_step_allowed,
    validate_timestep,
)
from network_intelligence.phase8_5.session.trajectory_models import EntityControlCommand
from network_intelligence.phase8_5.verification.sionna_verification_service import (
    SionnaVerificationService,
)
from network_intelligence.phase8_5.verification.verification_job import (
    ImmutableVerificationInput,
    VerificationJob,
)
from sensing.bistatic.bistatic_config import load_bistatic_config
from sensing.phase8_3_1.hardened_advisory import HardenedBlockageAdvisoryGenerator
from sensing.phase8_3_1.hardened_cfar import HardenedDualNodeDsp
from sensing.phase8_3_1.hardened_tracker import (
    HardenedMultiSensorTracker,
    HardenedTrackerConfig,
)
from simulation.simulation_config import PROJECT_ROOT, load_config


def _evaluate_entity_kinematics(spec: EntitySpec, sim_time_s: float) -> EntityTruthState:
    """Pure analytical waypoint evaluation at `sim_time_s` (deterministic, zero RNG)."""
    pos = np.asarray(spec.start_pos, dtype=np.float64)
    vel = np.zeros(3, dtype=np.float64)
    t_rem = max(0.0, float(sim_time_s))
    phase_label = "init"

    for wp in spec.waypoints:
        target = np.asarray(wp.position, dtype=np.float64)
        dur = max(1e-6, float(wp.duration_s))
        phase_label = wp.label
        if wp.mode == "hover":
            if t_rem <= dur:
                vel = np.zeros(3, dtype=np.float64)
                break
            t_rem -= dur
            continue

        if t_rem <= dur:
            u = float(np.clip(t_rem / dur, 0.0, 1.0))
            delta = target - pos
            pos = pos + u * delta
            vel = delta / dur
            break
        pos = target
        t_rem -= dur
    else:
        vel = np.zeros(3, dtype=np.float64)

    speed = float(np.linalg.norm(vel))
    heading = float(math.atan2(vel[1], vel[0])) if speed > 1e-6 else 0.0
    return EntityTruthState(
        entity_id=spec.entity_id,
        entity_type=spec.entity_type,
        position=(float(pos[0]), float(pos[1]), float(pos[2])),
        velocity=(float(vel[0]), float(vel[1]), float(vel[2])),
        speed_mps=speed,
        heading_rad=heading,
        phase_label=phase_label,
    )


class _GeometricVisibilityBridge:
    """Adapter exposing GeometricVisibilityKernel with VisibilityChecker's batch interface."""

    def __init__(self, kernel: GeometricVisibilityKernel) -> None:
        self._kernel = kernel

    def check_visibility_batch(
        self, origin: np.ndarray, targets: np.ndarray
    ) -> List[Dict[str, Any]]:
        orig = (float(origin[0]), float(origin[1]), float(origin[2]))
        out: List[Dict[str, Any]] = []
        for idx, pt in enumerate(targets):
            res = self._kernel.check_visibility(
                source_id="bridge_origin",
                source_pos=orig,
                target_id=f"probe_{idx}",
                target_pos=(float(pt[0]), float(pt[1]), float(pt[2])),
            )
            out.append(
                {
                    "gt_los_visible": res.status == VisibilityStatus.LOS,
                    "status": res.status.value,
                    "obstructing_building_id": res.obstructing_building_id,
                }
            )
        return out


@dataclass(frozen=True)
class _PairedCacheBundle:
    scenario_id: str
    gt_df: pd.DataFrame
    obs_list: Tuple[Any, ...]
    comm_df: pd.DataFrame
    beam_snrs: np.ndarray
    timestamps_s: np.ndarray


class _ReadOnlyPairedCacheRegistry:
    """Process-local read-only cache loader (never mutates historical files)."""

    _lock = threading.Lock()
    _obs_cache: Optional[Dict[str, Any]] = None
    _comm_cache: Optional[Dict[str, Any]] = None

    @classmethod
    def load_scenario(cls, scenario_id: str) -> _PairedCacheBundle:
        with cls._lock:
            if cls._obs_cache is None:
                obs_path = (
                    PROJECT_ROOT / "simulation" / "outputs" / "phase8_3_1" / "cached_sionna_obs.pkl"
                )
                if not obs_path.exists():
                    raise FileNotFoundError(f"Missing Phase 8.3.1 Sionna obs cache: {obs_path}")
                with obs_path.open("rb") as f:
                    cls._obs_cache = pickle.load(f)
            if cls._comm_cache is None:
                comm_path = (
                    PROJECT_ROOT / "simulation" / "outputs" / "phase8_4" / "cached_comm_scenarios.pkl"
                )
                if not comm_path.exists():
                    raise FileNotFoundError(f"Missing Phase 8.4 comm cache: {comm_path}")
                with comm_path.open("rb") as f:
                    cls._comm_cache = pickle.load(f)

        if scenario_id not in cls._obs_cache:
            raise KeyError(
                f"Scenario '{scenario_id}' not in cached_sionna_obs.pkl. "
                f"Available: {sorted(cls._obs_cache.keys())}"
            )
        if scenario_id not in cls._comm_cache:
            raise KeyError(
                f"Scenario '{scenario_id}' not in cached_comm_scenarios.pkl. "
                f"Available: {sorted(cls._comm_cache.keys())}"
            )

        gt_df_raw, obs_list_raw = cls._obs_cache[scenario_id]
        comm_df_raw, beam_snrs_raw = cls._comm_cache[scenario_id]
        beam_arr = np.asarray(beam_snrs_raw, dtype=np.float64).copy()
        beam_arr.setflags(write=False)
        ts_arr = comm_df_raw["timestamp_s"].to_numpy(dtype=np.float64).copy()
        ts_arr.setflags(write=False)

        return _PairedCacheBundle(
            scenario_id=scenario_id,
            gt_df=gt_df_raw.copy(deep=True),
            obs_list=tuple(obs_list_raw),
            comm_df=comm_df_raw.copy(deep=True),
            beam_snrs=beam_arr,
            timestamps_s=ts_arr,
        )


class DigitalTwinSession:
    """Single authoritative stateful session owning simulation clock and digital twin state."""

    def __init__(
        self,
        config: Optional[SessionConfig] = None,
        *,
        verification_service: Optional[SionnaVerificationService] = None,
        fault_specs: Optional[Sequence[FaultSpec]] = None,
    ) -> None:
        self.config = config or SessionConfig()
        self.session_id = self.config.session_id or f"twin_{uuid.uuid4().hex[:10]}"
        self._lock = threading.RLock()
        self._lifecycle: SessionLifecycleState = SessionLifecycleState.CREATED
        self._clock = SessionClock(initial_time_s=0.0, initial_sequence_id=0)
        self._events = SessionEventLog(max_events=self.config.max_event_history)
        self._initial_fault_specs: Tuple[FaultSpec, ...] = tuple(fault_specs or ())
        self._fault_injector = FaultInjector(
            seed=self.config.fault_seed, specs=self._initial_fault_specs
        )
        self._verification_service = verification_service

        # Shared Munich geometry & gNB infrastructure (Sionna-independent)
        self._comm_cfg = load_config()
        explicit_model = (
            MunichFacadeModel.from_munich_json(Path(self.config.custom_environment_path))
            if self.config.custom_environment_path
            else None
        )
        self._visibility_kernel = GeometricVisibilityKernel(explicit_model)
        self._facade_model = self._visibility_kernel.model
        self._reflection_kernel = ReflectionKernel(
            visibility_kernel=self._visibility_kernel,
            max_facade_range_m=self.config.max_facade_range_m,
            max_candidates_per_pair=self.config.max_reflection_candidates,
        )
        self._entity_controller = InteractiveEntityController(self.config.entities)
        self._gnb_nodes: Tuple[GnbNodeState, ...] = tuple(
            GnbNodeState(
                gnb_id=g.gnb_id,
                position=(float(g.position[0]), float(g.position[1]), float(g.position[2])),
                look_at=(float(g.look_at[0]), float(g.look_at[1]), float(g.look_at[2])),
                tx_power_dbm=float(g.tx_power_dbm),
                is_primary=bool(g.is_primary),
            )
            for g in self._comm_cfg.gnbs
        )

        # Runtime pipeline adapters (initialized in initialize())
        self._cache_bundle: Optional[_PairedCacheBundle] = None
        self._bi_cfg: Any = None
        self._dsp: Optional[HardenedDualNodeDsp] = None
        self._dsp_cache: Dict[int, Tuple[List[Any], List[Any]]] = {}
        self._use_persistent_dsp_cache: bool = True
        self._dsp_cache_from_disk: bool = False
        self._dsp_cache_key: Optional[str] = None
        self._dsp_cache_mgr = SafeDspDetectionCache()
        self._tracker: Optional[HardenedMultiSensorTracker] = None
        self._tracker_last_frame: int = -1
        self._last_tracker_tracks: List[TargetTrackState] = []
        self._engine: Optional[AdaptiveDecisionEngine] = None
        self._orchestrator: Optional[ClosedLoopOrchestrator] = None
        self._link_state: Any = None
        self._prop_predictor: Optional[CausalPropagationPredictor] = None
        self._recovery_ctrl: Optional[AutonomousRecoveryController] = None
        self._recovery_link_state: Any = None
        self._codebook: Optional[BeamCodebook] = None
        self._snr_hist_p86: List[float] = []
        self._vis_hist_p86: List[bool] = []
        self._prev_vel_by_entity: Dict[str, Tuple[float, float, float]] = {}
        self._prev_comm_obs_p86: Optional[Dict[str, Any]] = None
        self._published_snapshot: Optional[TwinSnapshot] = None

    @property
    def lifecycle_state(self) -> SessionLifecycleState:
        with self._lock:
            return self._lifecycle

    @property
    def sequence_id(self) -> int:
        with self._lock:
            return self._clock.sequence_id

    @property
    def simulation_time_s(self) -> float:
        with self._lock:
            return self._clock.simulation_time_s

    def get_snapshot(self) -> Optional[TwinSnapshot]:
        with self._lock:
            return self._published_snapshot

    def initialize(self) -> TwinSnapshot:
        """Initialize adapters, geometry, and initial immutable snapshot at t=0."""
        with self._lock:
            validate_lifecycle_transition(self._lifecycle, SessionLifecycleState.INITIALIZED)
            try:
                self._init_internal_state()
                self._lifecycle = SessionLifecycleState.INITIALIZED
                self._events.record(
                    SessionEvent(
                        sequence_id=self._clock.sequence_id,
                        simulation_time_s=self._clock.simulation_time_s,
                        event_type="SESSION_INITIALIZED",
                        message=f"Initialized session in {self.config.mode.value} mode.",
                        details={"scenario_id": self.config.scenario_id},
                    )
                )
                snap = self._build_initial_snapshot()
                self._published_snapshot = snap
                if self._verification_service is not None:
                    self._verification_service.register_session_state(
                        self.session_id,
                        self._clock.sequence_id,
                        self._clock.simulation_time_s,
                    )
                return snap
            except Exception as exc:
                self._lifecycle = SessionLifecycleState.FAILED
                self._events.record(
                    SessionEvent(
                        sequence_id=self._clock.sequence_id,
                        simulation_time_s=self._clock.simulation_time_s,
                        event_type="SESSION_FAILED",
                        severity="error",
                        message=f"Initialization failed: {exc}",
                    )
                )
                raise

    def start(self) -> SessionLifecycleState:
        with self._lock:
            validate_lifecycle_transition(self._lifecycle, SessionLifecycleState.RUNNING)
            self._lifecycle = SessionLifecycleState.RUNNING
            self._events.record(
                SessionEvent(
                    sequence_id=self._clock.sequence_id,
                    simulation_time_s=self._clock.simulation_time_s,
                    event_type="SESSION_STARTED",
                    message="Session entered RUNNING state.",
                )
            )
            self._refresh_published_lifecycle()
            return self._lifecycle

    def pause(self) -> SessionLifecycleState:
        with self._lock:
            validate_lifecycle_transition(self._lifecycle, SessionLifecycleState.PAUSED)
            self._lifecycle = SessionLifecycleState.PAUSED
            self._events.record(
                SessionEvent(
                    sequence_id=self._clock.sequence_id,
                    simulation_time_s=self._clock.simulation_time_s,
                    event_type="SESSION_PAUSED",
                    message="Session paused.",
                )
            )
            self._refresh_published_lifecycle()
            return self._lifecycle

    def resume(self) -> SessionLifecycleState:
        """Resume a PAUSED session cleanly without duplicating ticks."""
        with self._lock:
            if self._lifecycle != SessionLifecycleState.PAUSED:
                raise InvalidLifecycleTransitionError(
                    f"Cannot resume session from {self._lifecycle.value}; must be PAUSED."
                )
            return self.start()

    def stop(self) -> SessionLifecycleState:
        with self._lock:
            if self._lifecycle == SessionLifecycleState.STOPPED:
                return self._lifecycle
            validate_lifecycle_transition(self._lifecycle, SessionLifecycleState.STOPPED)
            self._lifecycle = SessionLifecycleState.STOPPED
            if self._verification_service is not None:
                self._verification_service.reset_session(self.session_id)
            self._events.record(
                SessionEvent(
                    sequence_id=self._clock.sequence_id,
                    simulation_time_s=self._clock.simulation_time_s,
                    event_type="SESSION_STOPPED",
                    message="Session stopped (explicit reset required to resume).",
                )
            )
            self._refresh_published_lifecycle()
            return self._lifecycle

    def fail(self, reason: str) -> SessionLifecycleState:
        """Transition cleanly into terminal FAILED state and release owned transient caches."""
        with self._lock:
            self._lifecycle = SessionLifecycleState.FAILED
            if self._verification_service is not None:
                try:
                    self._verification_service.reset_session(self.session_id)
                except Exception:
                    pass
            self._events.record(
                SessionEvent(
                    sequence_id=self._clock.sequence_id,
                    simulation_time_s=self._clock.simulation_time_s,
                    event_type="SESSION_FAILED",
                    severity="error",
                    message=str(reason),
                )
            )
            self._refresh_published_lifecycle()
            self.close(preserve_failed=True)
            return self._lifecycle

    def close(self, *, preserve_failed: bool = False) -> None:
        """Idempotently release session-owned transient caches and buffers."""
        with self._lock:
            if not preserve_failed and self._lifecycle not in (
                SessionLifecycleState.STOPPED,
                SessionLifecycleState.FAILED,
            ):
                if self._lifecycle in (
                    SessionLifecycleState.CREATED,
                    SessionLifecycleState.INITIALIZED,
                    SessionLifecycleState.RUNNING,
                    SessionLifecycleState.PAUSED,
                ):
                    self._lifecycle = SessionLifecycleState.STOPPED
            if self._verification_service is not None:
                try:
                    self._verification_service.reset_session(self.session_id)
                except Exception:
                    pass
            self._dsp_cache.clear()
            self._last_tracker_tracks.clear()
            self._snr_hist_p86.clear()
            self._vis_hist_p86.clear()
            self._prev_vel_by_entity.clear()
            self._prev_comm_obs_p86 = None
            if self._recovery_ctrl is not None:
                self._recovery_ctrl.decision_history.clear()
                self._recovery_ctrl.verification_history.clear()
            if self._orchestrator is not None and hasattr(self._orchestrator, "audit_log"):
                self._orchestrator.audit_log.clear()

    def __enter__(self) -> "DigitalTwinSession":
        if self._lifecycle == SessionLifecycleState.CREATED:
            self.initialize()
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> bool:
        if exc is not None:
            self.fail(f"{exc_type.__name__}: {exc}")
        else:
            self.close()
        return False

    def reset(self, fault_specs: Optional[Sequence[FaultSpec]] = None) -> TwinSnapshot:
        """Reset session clock, adapters, and faults back to clean INITIALIZED state."""
        with self._lock:
            if self._lifecycle == SessionLifecycleState.FAILED:
                raise InvalidLifecycleTransitionError(
                    "Cannot reset a terminal FAILED session; create a new session instance."
                )
            if fault_specs is not None:
                self._initial_fault_specs = tuple(fault_specs)
            self._clock.reset(initial_time_s=0.0, initial_sequence_id=0)
            self._events.clear()
            self._fault_injector = FaultInjector(
                seed=self.config.fault_seed, specs=self._initial_fault_specs
            )
            if self._verification_service is not None:
                self._verification_service.reset_session(self.session_id)
            self._init_internal_state()
            self._lifecycle = SessionLifecycleState.INITIALIZED
            self._events.record(
                SessionEvent(
                    sequence_id=0,
                    simulation_time_s=0.0,
                    event_type="SESSION_RESET",
                    message="Session reset cleanly to sequence 0.",
                )
            )
            snap = self._build_initial_snapshot()
            self._published_snapshot = snap
            if self._verification_service is not None:
                self._verification_service.register_session_state(
                    self.session_id, 0, 0.0
                )
            return snap

    def configure_faults(self, fault_specs: Sequence[FaultSpec], seed: Optional[int] = None) -> None:
        with self._lock:
            self._initial_fault_specs = tuple(fault_specs)
            self._fault_injector = FaultInjector(
                seed=self.config.fault_seed if seed is None else int(seed),
                specs=self._initial_fault_specs,
            )
            self._events.record(
                SessionEvent(
                    sequence_id=self._clock.sequence_id,
                    simulation_time_s=self._clock.simulation_time_s,
                    event_type="FAULT_SCHEDULE_UPDATED",
                    message=f"Configured {len(self._initial_fault_specs)} deterministic fault(s).",
                    source="fault_injector",
                )
            )

    def _init_internal_state(self) -> None:
        self._dsp_cache = {}
        self._dsp_cache_from_disk = False
        self._tracker_last_frame = -1
        self._last_tracker_tracks = []
        self._entity_controller.reset_all()
        gnb_ids = [g.gnb_id for g in self._gnb_nodes]
        gnb_positions = [list(g.position) for g in self._gnb_nodes]

        codebook = BeamCodebook(
            num_rows=self._comm_cfg.primary_gnb.array_rows,
            num_cols=self._comm_cfg.primary_gnb.array_cols,
            num_azimuth_beams=self._comm_cfg.codebook.num_azimuth_beams,
            num_elevation_beams=self._comm_cfg.codebook.num_elevation_beams,
            azimuth_span_deg=self._comm_cfg.codebook.azimuth_span_deg,
            zenith_angles_deg=tuple(self._comm_cfg.codebook.elevation_angles_deg),
        )
        self._codebook = codebook
        self._engine = AdaptiveDecisionEngine(
            gnb_ids=gnb_ids,
            ctrl_cfg=self._comm_cfg.controller,
            gnb_positions=gnb_positions,
            codebook=codebook,
        )
        from network_intelligence.phase8_6.predictive_models import CausalPropagationPredictor
        from network_intelligence.phase8_6.recovery_controller import AutonomousRecoveryController

        self._prop_predictor = CausalPropagationPredictor()
        self._recovery_ctrl = AutonomousRecoveryController(gnb_ids=gnb_ids)
        self._recovery_link_state = self._recovery_ctrl.link_manager.init_state(0, 0)
        # Single authoritative LinkState owned by AutonomousRecoveryController (Stage D)
        self._link_state = self._recovery_link_state
        self._snr_hist_p86 = []
        self._vis_hist_p86 = []
        self._prev_vel_by_entity = {}
        self._prev_comm_obs_p86 = None

        if self.config.mode == SessionMode.PAIRED_CACHE_LIVE:
            backup_pos = (
                self._gnb_nodes[1].position
                if len(self._gnb_nodes) > 1
                else self._gnb_nodes[0].position
            )
            adv_gen = HardenedBlockageAdvisoryGenerator(
                np.asarray(self._gnb_nodes[0].position, dtype=float),
                np.asarray(backup_pos, dtype=float),
                visibility_checker=_GeometricVisibilityBridge(self._visibility_kernel),
            )
            # Orchestrator acts strictly as complementary unified state observer & cadence advisor
            # (non-mutating advisory_only) so there is zero duplicate link-state mutation.
            orch_mode = "dry_run" if self.config.execution_mode == "dry_run" else "advisory_only"
            self._orchestrator = ClosedLoopOrchestrator(
                decision_engine=self._engine,
                state_estimator=HardenedStateEstimator(),
                advisory_gen=adv_gen,
                execution_mode=orch_mode,
            )
            self._cache_bundle = _ReadOnlyPairedCacheRegistry.load_scenario(
                self.config.scenario_id
            )
            self._bi_cfg = load_bistatic_config(max_depth=2, include_static_clutter=True)
            self._dsp = HardenedDualNodeDsp(self._bi_cfg)
            if self._use_persistent_dsp_cache:
                f_sig = "|".join(
                    f"{s.fault_id}:{s.fault_type.value}:{s.start_time_s}:{s.duration_s}"
                    for s in self._initial_fault_specs
                ) or "none"
                self._dsp_cache, self._dsp_cache_from_disk = self._dsp_cache_mgr.load_or_build(
                    self.config.scenario_id,
                    self._cache_bundle.obs_list,
                    self._dsp,
                    self._bi_cfg,
                    fault_signature=f_sig,
                )
                self._dsp_cache_key, _, _ = self._dsp_cache_mgr.build_cache_key(
                    self.config.scenario_id,
                    self._cache_bundle.obs_list,
                    self._dsp,
                    self._bi_cfg,
                    fault_signature=f_sig,
                )
            else:
                self._dsp_cache_key = None
            self._tracker = HardenedMultiSensorTracker(
                self._bi_cfg.tx_gnb.position,
                self._bi_cfg.mono_rx_gnb.position,
                self._bi_cfg.bistatic_rx_gnb.position,
                HardenedTrackerConfig(confirm_m=4, confirm_n=5),
            )
            init_beam = int(self._cache_bundle.comm_df.loc[0, "best_beam_idx"])
            self._recovery_link_state = self._recovery_ctrl.link_manager.init_state(0, init_beam)
            self._link_state = self._recovery_link_state
            init_entities = self._resolve_entities(sim_time_s=0.0, frame_idx=0)
            self._prev_vel_by_entity = {e.entity_id: tuple(e.velocity) for e in init_entities}
        else:
            self._orchestrator = None
            self._cache_bundle = None
            self._bi_cfg = None
            self._dsp = None
            self._tracker = None
            init_entities = self._entity_controller.get_states()
            self._prev_vel_by_entity = {e.entity_id: tuple(e.velocity) for e in init_entities}

    def _refresh_published_lifecycle(self) -> None:
        if self._published_snapshot is None:
            return
        d = self._published_snapshot.to_dict()
        d["lifecycle_state"] = self._lifecycle.value
        d["event_history"] = [e.to_dict() for e in self._events.list_events(25)]
        self._published_snapshot = TwinSnapshot.build(**d)

    def _evaluate_geometry(
        self,
        entities: Sequence[EntityTruthState],
    ) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
        geom_dict, all_reflections, _ = self._evaluate_geometry_with_objects(entities)
        return geom_dict, all_reflections

    def _evaluate_geometry_with_objects(
        self,
        entities: Sequence[EntityTruthState],
    ) -> Tuple[Dict[str, Any], List[Dict[str, Any]], Dict[str, Tuple[Any, Dict[str, Any], List[Any]]]]:
        """Compute deterministic 3D visibility + 1st-order reflections returning serialized + raw objects."""
        vis_by_entity: Dict[str, Any] = {}
        all_reflections: List[Dict[str, Any]] = []
        raw_by_entity: Dict[str, Tuple[Any, Dict[str, Any], List[Any]]] = {}

        primary_gnb = self._gnb_nodes[0]
        backup_gnb = self._gnb_nodes[1] if len(self._gnb_nodes) > 1 else None

        for ent in entities:
            ent_vis: Dict[str, Any] = {}
            ent_vis_raw: Dict[str, Any] = {}
            for gnb in self._gnb_nodes:
                res = self._visibility_kernel.check_visibility(
                    source_id=gnb.gnb_id,
                    source_pos=gnb.position,
                    target_id=ent.entity_id,
                    target_pos=ent.position,
                )
                ent_vis[gnb.gnb_id] = res.to_dict()
                ent_vis_raw[gnb.gnb_id] = res
            vis_by_entity[ent.entity_id] = ent_vis

            ent_refls: List[Any] = []
            cands_p = self._reflection_kernel.generate_candidates(
                tx_id=primary_gnb.gnb_id,
                tx_pos=primary_gnb.position,
                rx_id=ent.entity_id,
                rx_pos=ent.position,
                max_candidates=self.config.max_reflection_candidates,
            )
            for c in cands_p:
                ent_refls.append(c)
                all_reflections.append(c.to_dict())
            if backup_gnb is not None:
                cands_b = self._reflection_kernel.generate_candidates(
                    tx_id=backup_gnb.gnb_id,
                    tx_pos=backup_gnb.position,
                    rx_id=ent.entity_id,
                    rx_pos=ent.position,
                    max_candidates=max(2, self.config.max_reflection_candidates // 2),
                )
                for c in cands_b:
                    ent_refls.append(c)
                    all_reflections.append(c.to_dict())
            raw_by_entity[ent.entity_id] = (ent, ent_vis_raw, ent_refls)

        return {
            "geometry_version": self._facade_model.geometry_version,
            "building_count": len(self._facade_model.prisms),
            "facade_count": len(self._facade_model.facades),
            "per_entity": vis_by_entity,
            "reflection_candidates": all_reflections,
        }, all_reflections, raw_by_entity

    def _build_initial_snapshot(self) -> TwinSnapshot:
        entities = self._resolve_entities(sim_time_s=0.0, frame_idx=0)
        geom_vis, _ = self._evaluate_geometry(entities)
        ver_state = (
            self._verification_service.get_session_verification_state(self.session_id, 0.0)
            if self._verification_service is not None
            else {"mode": "DISABLED", "active_job": None, "latest_result": None, "result_age_sim_s": None}
        )
        return TwinSnapshot.build(
            session_id=self.session_id,
            sequence_id=0,
            simulation_time_s=0.0,
            wall_time_timestamp=time.time(),
            environment_version=self._facade_model.geometry_version,
            lifecycle_state=self._lifecycle.value,
            mode=self.config.mode.value,
            source_record_mapping=self._source_mapping(frame_idx=0, sim_time_s=0.0),
            gnb_nodes=[g.to_dict() for g in self._gnb_nodes],
            entity_states=[e.to_dict() for e in entities],
            geometric_visibility=geom_vis,
            link_states=self._empty_link_state(),
            sensing_state={"radar_available": False, "source_frame_id": None, "ghost_assessments": []},
            fused_tracks=(),
            predictions={"advisory": None, "ml_forecast": None},
            decisions={"execution_mode": self.config.execution_mode, "selected_action": None, "decision_record": None},
            fault_state=ActiveFaultState().to_dict(),
            verification_state=ver_state,
            event_history=[e.to_dict() for e in self._events.list_events(25)],
        )

    def _source_mapping(self, frame_idx: int, sim_time_s: float) -> Dict[str, Any]:
        if self.config.mode == SessionMode.PAIRED_CACHE_LIVE and self._cache_bundle is not None:
            idx = max(0, min(int(frame_idx), len(self._cache_bundle.comm_df) - 1))
            return {
                "source_kind": "paired_immutable_cache",
                "scenario_id": self._cache_bundle.scenario_id,
                "source_frame_id": idx,
                "source_sample_id": int(self._cache_bundle.comm_df.loc[idx, "sample_id"]),
                "source_timestamp_s": round(float(self._cache_bundle.timestamps_s[idx]), 4),
                "session_simulation_time_s": round(float(sim_time_s), 4),
            }
        return {
            "source_kind": "analytical_kinematics",
            "scenario_id": self.config.scenario_id,
            "source_frame_id": None,
            "source_sample_id": None,
            "source_timestamp_s": round(float(sim_time_s), 4),
            "session_simulation_time_s": round(float(sim_time_s), 4),
        }

    def _empty_link_state(self) -> Dict[str, Any]:
        return {
            "comm_available": False,
            "serving_gnb_id": self._gnb_nodes[self._link_state.serving_gnb_idx].gnb_id if self._link_state else None,
            "serving_beam_idx": self._link_state.serving_beam_idx if self._link_state else None,
            "primary_snr_db": None,
            "backup_snr_db": None,
            "primary_link_quality": None,
            "backup_link_quality": None,
            "los_available": None,
            "delay_spread_ns": None,
            "geometric_estimate": None,
        }

    def _resolve_entities(self, sim_time_s: float, frame_idx: int) -> List[EntityTruthState]:
        if self.config.mode == SessionMode.PAIRED_CACHE_LIVE and self._cache_bundle is not None:
            gt_df = self._cache_bundle.gt_df
            f_rows = gt_df[gt_df["frame_id"] == int(frame_idx)]
            if not f_rows.empty:
                out: List[EntityTruthState] = []
                for _, row in f_rows.iterrows():
                    vx = float(row["vel_x_mps"]) if "vel_x_mps" in row else 0.0
                    vy = float(row["vel_y_mps"]) if "vel_y_mps" in row else 0.0
                    vz = float(row["vel_z_mps"]) if "vel_z_mps" in row else 0.0
                    spd = float(math.sqrt(vx * vx + vy * vy + vz * vz))
                    hdg = float(math.atan2(vy, vx)) if spd > 1e-6 else 0.0
                    tid = str(row["target_id"]) if "target_id" in row else "UAV_01"
                    out.append(
                        EntityTruthState(
                            entity_id=tid,
                            entity_type="uav",
                            position=(
                                float(row["pos_x_m"]),
                                float(row["pos_y_m"]),
                                float(row["pos_z_m"]),
                            ),
                            velocity=(vx, vy, vz),
                            speed_mps=spd,
                            heading_rad=hdg,
                            phase_label="paired_cache_gt",
                        )
                    )
                return out

            row_c = self._cache_bundle.comm_df.iloc[frame_idx]
            vx = float(row_c.get("velocity_x", 0.0))
            vy = float(row_c.get("velocity_y", 0.0))
            vz = float(row_c.get("velocity_z", 0.0))
            spd = float(math.sqrt(vx * vx + vy * vy + vz * vz))
            return [
                EntityTruthState(
                    entity_id="UAV_01",
                    entity_type="uav",
                    position=(
                        float(row_c["drone_x"]),
                        float(row_c["drone_y"]),
                        float(row_c["drone_z"]),
                    ),
                    velocity=(vx, vy, vz),
                    speed_mps=spd,
                    heading_rad=float(math.atan2(vy, vx)) if spd > 1e-6 else 0.0,
                    phase_label="paired_cache_comm",
                )
            ]

        return self._entity_controller.get_states()

    def _resolve_paired_frame_index(self, sim_time_s: float) -> int:
        assert self._cache_bundle is not None
        ts = self._cache_bundle.timestamps_s
        idx = int(np.searchsorted(ts, sim_time_s, side="right")) - 1
        return max(0, min(idx, len(ts) - 1))

    def _run_dsp_and_tracker_to_frame(self, target_frame_idx: int) -> Tuple[List[Any], bool]:
        """Advance hardened DSP + tracker deterministically up to `target_frame_idx` without mutating cache."""
        assert self._cache_bundle is not None
        assert self._dsp is not None and self._tracker is not None
        max_avail = len(self._cache_bundle.obs_list) - 1
        capped = min(int(target_frame_idx), max_avail)
        if capped <= self._tracker_last_frame:
            return list(self._last_tracker_tracks), len(self._last_tracker_tracks) > 0
        tracks: List[Any] = list(self._last_tracker_tracks)
        had_obs = False
        for f_idx in range(self._tracker_last_frame + 1, capped + 1):
            dual = self._cache_bundle.obs_list[f_idx]
            if f_idx not in self._dsp_cache:
                m_ad = self._dsp.process_monostatic(dual.monostatic_obs)
                b_ad = self._dsp.process_bistatic(dual.bistatic_obs)
                self._dsp_cache[f_idx] = (m_ad, b_ad)
            else:
                m_ad, b_ad = self._dsp_cache[f_idx]
            tracks = self._tracker.step(dual.frame_id, dual.timestamp_s, m_ad, b_ad)
            self._tracker_last_frame = f_idx
            self._last_tracker_tracks = list(tracks)
            had_obs = True
        return tracks, had_obs

    def step(
        self,
        dt_s: Optional[float] = None,
        *,
        pre_commit_hook: Optional[Callable[[int, float], None]] = None,
    ) -> TwinSnapshot:
        """Execute one deterministic transactional digital twin tick."""
        with self._lock:
            validate_step_allowed(self._lifecycle)
            dt_val = validate_timestep(
                self.config.default_dt_s if dt_s is None else dt_s,
                self.config.min_dt_s,
                self.config.max_dt_s,
            )
            next_seq, next_time_s = self._clock.preview_advance(dt_val)

            # Build complete staged tick before mutating clock or published snapshot
            saved_active_faults = set(self._fault_injector._active_ids)
            saved_ended_faults = set(self._fault_injector._ended_ids)
            saved_ent_ckpt = self._entity_controller.checkpoint()
            saved_snr_hist = list(self._snr_hist_p86)
            saved_vis_hist = list(self._vis_hist_p86)
            saved_prev_vel = dict(self._prev_vel_by_entity)
            saved_prev_obs = dict(self._prev_comm_obs_p86) if self._prev_comm_obs_p86 is not None else None
            if self._recovery_link_state is not None:
                saved_rec_scalars = {k: v for k, v in self._recovery_link_state.__dict__.items() if k != "history"}
                saved_rec_hist_len = len(self._recovery_link_state.history)
            else:
                saved_rec_scalars = None
                saved_rec_hist_len = 0
            try:
                (
                    staged_snapshot,
                    staged_events,
                    should_trigger_verify,
                ) = self._build_staged_tick(
                    next_seq=next_seq,
                    next_time_s=next_time_s,
                    dt_s=dt_val,
                    pre_commit_hook=pre_commit_hook,
                )
            except Exception:
                self._fault_injector._active_ids = saved_active_faults
                self._fault_injector._ended_ids = saved_ended_faults
                self._entity_controller.restore_checkpoint(saved_ent_ckpt)
                self._snr_hist_p86 = saved_snr_hist
                self._vis_hist_p86 = saved_vis_hist
                self._prev_vel_by_entity = saved_prev_vel
                self._prev_comm_obs_p86 = saved_prev_obs
                if self._recovery_link_state is not None and saved_rec_scalars is not None:
                    self._recovery_link_state.__dict__.update(saved_rec_scalars)
                    del self._recovery_link_state.history[saved_rec_hist_len:]
                raise

            # Atomic commit
            if self._lifecycle == SessionLifecycleState.INITIALIZED:
                self._lifecycle = SessionLifecycleState.RUNNING
            self._clock.commit(next_seq, next_time_s)
            for ev in staged_events:
                self._events.record(ev)
            final_snap = self._with_events_and_lifecycle(staged_snapshot)
            self._published_snapshot = final_snap

            if self._verification_service is not None:
                self._verification_service.register_session_state(
                    self.session_id, next_seq, next_time_s
                )
                if should_trigger_verify:
                    self._submit_verification_locked(final_snap, reason="periodic")
                    # Re-attach active verification state into snapshot
                    ver_state = self._verification_service.get_session_verification_state(
                        self.session_id, next_time_s
                    )
                    d = final_snap.to_dict()
                    d["verification_state"] = ver_state
                    final_snap = TwinSnapshot.build(**d)
                    self._published_snapshot = final_snap

            return final_snap

    def _with_events_and_lifecycle(self, snap: TwinSnapshot) -> TwinSnapshot:
        d = snap.to_dict()
        d["lifecycle_state"] = self._lifecycle.value
        d["event_history"] = [e.to_dict() for e in self._events.list_events(25)]
        return TwinSnapshot.build(**d)

    def _build_staged_tick(
        self,
        *,
        next_seq: int,
        next_time_s: float,
        dt_s: float = 0.25,
        pre_commit_hook: Optional[Callable[[int, float], None]] = None,
    ) -> Tuple[TwinSnapshot, List[SessionEvent], bool]:
        if pre_commit_hook is not None:
            pre_commit_hook(next_seq, next_time_s)

        staged_events: List[SessionEvent] = []
        primary_gnb = self._gnb_nodes[0]
        backup_gnb = self._gnb_nodes[1] if len(self._gnb_nodes) > 1 else None

        if self.config.mode == SessionMode.PAIRED_CACHE_LIVE and self._cache_bundle is not None:
            f_idx = self._resolve_paired_frame_index(next_time_s)
            entities = self._resolve_entities(sim_time_s=next_time_s, frame_idx=f_idx)
            geom_vis, _, raw_geom_by_ent = self._evaluate_geometry_with_objects(entities)

            comm_df = self._cache_bundle.comm_df
            beam_snrs = self._cache_bundle.beam_snrs
            row = comm_df.iloc[f_idx]
            beam_t = beam_snrs[f_idx]
            beam_prev = beam_snrs[f_idx - 1] if f_idx > 0 else None

            bk_los_val = (
                bool(row["backup_los_available"])
                if "backup_los_available" in row and pd.notna(row["backup_los_available"])
                else None
            )
            dopp_val = (
                float(row["doppler_hz"])
                if "doppler_hz" in row and np.isfinite(row["doppler_hz"])
                else None
            )
            raw_comm_obs: Dict[str, Any] = {
                "trajectory_id": self._cache_bundle.scenario_id,
                "primary_snr_db": (
                    float(row["snr_proxy_db"]) if np.isfinite(row["snr_proxy_db"]) else None
                ),
                "backup_snr_db": (
                    float(row["backup_snr_proxy_db"])
                    if "backup_snr_proxy_db" in row and np.isfinite(row["backup_snr_proxy_db"])
                    else (float(np.max(beam_t[1])) if beam_t.shape[0] > 1 else None)
                ),
                "primary_link_quality": (
                    float(row["link_quality_proxy"])
                    if "link_quality_proxy" in row and np.isfinite(row["link_quality_proxy"])
                    else None
                ),
                "backup_link_quality": None,
                "los_available": bool(row["los_available"]),
                "backup_los_available": bk_los_val,
                "doppler_hz": dopp_val,
                "multipath_detected": (
                    bool(row["multipath_detected"]) if "multipath_detected" in row else None
                ),
                "delay_spread_ns": (
                    float(row["rms_delay_spread_ns"])
                    if "rms_delay_spread_ns" in row and np.isfinite(row["rms_delay_spread_ns"])
                    else None
                ),
            }
            raw_tracks, had_radar = self._run_dsp_and_tracker_to_frame(f_idx)
            raw_c_ts = float(self._cache_bundle.timestamps_s[f_idx])
            raw_s_ts: Optional[float] = raw_c_ts if raw_tracks else None

            (
                beam_t_eff,
                comm_obs_eff,
                c_ts_eff,
                tracks_eff,
                s_ts_eff,
                fault_state,
                fault_events,
            ) = self._fault_injector.apply_to_inputs(
                sim_time_s=next_time_s,
                beam_snrs_t=beam_t,
                comm_obs=raw_comm_obs,
                comm_timestamp_s=raw_c_ts,
                fused_tracks=raw_tracks,
                sensing_timestamp_s=raw_s_ts,
            )

            # Evaluate Phase 8.6 causal propagation forecast safely (zero future leakage, no 15m hardcoding)
            comm_obs_safe = comm_obs_eff or {}
            lead_ent = entities[0]
            _, lead_vis_raw, _ = raw_geom_by_ent[lead_ent.entity_id]
            vis_p_res = lead_vis_raw[primary_gnb.gnb_id]
            vis_p_now = geom_vis["per_entity"][lead_ent.entity_id][primary_gnb.gnb_id]
            geom_los_now = vis_p_now["status"] == "LOS"
            self._vis_hist_p86.append(geom_los_now)
            self._vis_hist_p86 = self._vis_hist_p86[-32:]

            cur_s_val = comm_obs_safe.get("primary_snr_db")
            comm_fresh_now = (
                comm_obs_eff is not None
                and c_ts_eff is not None
                and 0.0 <= (next_time_s - float(c_ts_eff)) <= 0.50
            )
            cur_causal_obs: Optional[Dict[str, Any]] = None
            if comm_fresh_now and cur_s_val is not None and math.isfinite(float(cur_s_val)):
                cur_causal_obs = {
                    "snr_db": float(cur_s_val),
                    "los_available": comm_obs_safe.get("los_available"),
                    "delay_spread_ns": comm_obs_safe.get("delay_spread_ns"),
                    "doppler_hz": comm_obs_safe.get("doppler_hz"),
                    "backup_snr_db": comm_obs_safe.get("backup_snr_db"),
                    "backup_los_available": (
                        comm_obs_safe.get("backup_los_available")
                        if comm_obs_safe.get("backup_los_available") is not None
                        else (lead_vis_raw[backup_gnb.gnb_id].status == VisibilityStatus.LOS if backup_gnb else None)
                    ),
                    "timestamp_s": float(c_ts_eff),
                    "source": "observed_rf_cache",
                }
            # Causal RF history strictly <= t: prefer prior tick (t - dt) if fresh, else current tick obs when fresh
            causal_prev_for_pred = self._prev_comm_obs_p86 if comm_fresh_now else None
            if causal_prev_for_pred is None and cur_causal_obs is not None:
                causal_prev_for_pred = cur_causal_obs

            p86_feats, p86_feat_meta = build_phase8_6_causal_feature_row(
                entity_id=lead_ent.entity_id,
                position_m=lead_ent.position,
                velocity_mps=lead_ent.velocity,
                prev_velocity_mps=self._prev_vel_by_entity.get(lead_ent.entity_id),
                dt_s=dt_s,
                primary_gnb_id=primary_gnb.gnb_id,
                primary_gnb_pos=primary_gnb.position,
                vis_kernel=self._visibility_kernel,
                refl_kernel=self._reflection_kernel,
                past_visibility_history=self._vis_hist_p86,
                past_snr_history=self._snr_hist_p86,
                prev_obs=causal_prev_for_pred,
                current_vis_result=vis_p_res,
                freq_hz=float(self._comm_cfg.frequency_hz),
                telemetry_available=comm_fresh_now,
            )
            obs_ts_p86 = float(c_ts_eff) if (comm_fresh_now and c_ts_eff is not None) else next_time_s
            p86_pred = (
                self._prop_predictor.predict_step(
                    p86_feats,
                    observation_timestamp_s=obs_ts_p86,
                    prediction_timestamp_s=next_time_s,
                )
                if self._prop_predictor
                else {
                    "valid": False,
                    "invalid_reason": "predictor_unavailable",
                    "blockage_prob": 1.0 if not geom_los_now else 0.0,
                    "degradation_prob": 0.0,
                    "outage_prob": 0.0,
                    "predicted_snr_db": cur_s_val,
                    "predicted_link_quality": comm_obs_safe.get("primary_link_quality") or 0.5,
                    "confidence": 0.5,
                    "provenance": "fallback",
                }
            )
            p86_valid = bool(p86_pred.get("valid", True))
            ml_forecast = {
                "deg_prob": float(p86_pred["degradation_prob"]) if (p86_valid and p86_pred.get("degradation_prob") is not None) else None,
                "out_prob": float(p86_pred["outage_prob"]) if (p86_valid and p86_pred.get("outage_prob") is not None) else None,
                "lq_pred": float(p86_pred["predicted_link_quality"]) if (p86_valid and p86_pred.get("predicted_link_quality") is not None) else comm_obs_safe.get("primary_link_quality"),
                "los_loss_prob": float(p86_pred["blockage_prob"]) if (p86_valid and p86_pred.get("blockage_prob") is not None) else (1.0 if comm_obs_safe.get("los_available") is False else 0.0),
                "pred_snr_db": p86_pred.get("predicted_snr_db") if p86_valid else comm_obs_safe.get("primary_snr_db"),
                "valid": p86_valid,
                "confidence": p86_pred.get("confidence", 0.0),
                "feature_meta": p86_feat_meta,
                "provenance": p86_pred.get("provenance", "phase8_6_causal_ml"),
            }

            # Advance temporal buffers at end of observation capture for causal next-tick t+1
            self._prev_vel_by_entity[lead_ent.entity_id] = tuple(lead_ent.velocity)
            if cur_causal_obs is not None:
                self._snr_hist_p86.append(float(cur_causal_obs["snr_db"]))
                self._snr_hist_p86 = self._snr_hist_p86[-32:]
                self._prev_comm_obs_p86 = cur_causal_obs
            else:
                self._prev_comm_obs_p86 = None

            assert self._orchestrator is not None and self._recovery_link_state is not None
            # Pass a read-only copy of the single authoritative LinkState to complementary observer orchestrator
            orch_link_view = copy.deepcopy(self._recovery_link_state)
            res = self._orchestrator.step(
                frame_id=f_idx,
                timestamp_s=next_time_s,
                link_state=orch_link_view,
                beam_snrs_t=beam_t_eff if beam_t_eff is not None else np.full_like(beam_t, np.nan),
                beam_snrs_prev=beam_prev,
                comm_obs=comm_obs_eff,
                comm_timestamp_s=c_ts_eff,
                fused_tracks=tracks_eff,
                sensing_timestamp_s=s_ts_eff,
                ml_forecast=ml_forecast,
                outage_threshold_db=self._comm_cfg.link_budget.snr_outage_threshold_db,
            )

            # Evaluate 1st-order reflection ghost evidence on unified active fused tracks
            ref_targets = [(e.entity_id, e.position) for e in entities]
            rx_nodes: Dict[str, Sequence[float]] = {"gNB_primary": primary_gnb.position}
            if backup_gnb is not None:
                rx_nodes["gNB_backup"] = backup_gnb.position

            ghost_assessments: List[Dict[str, Any]] = []
            for utrk in res.unified_state.tracks:
                pred_pos = None
                if utrk.predicted_trajectory_m:
                    pred_pos = utrk.predicted_trajectory_m.get(1000) or next(
                        iter(utrk.predicted_trajectory_m.values()), None
                    )
                ga = self._reflection_kernel.assess_track_reflection_evidence(
                    track_id=str(utrk.track_id),
                    measured_pos=utrk.position_m,
                    predicted_pos=pred_pos or utrk.position_m,
                    tx_pos=primary_gnb.position,
                    rx_nodes=rx_nodes,
                    primary_observed=bool(utrk.primary_sensor_active),
                    backup_observed=bool(utrk.backup_sensor_active),
                    track_confidence=float(utrk.track_confidence),
                    reference_targets=ref_targets,
                )
                ghost_assessments.append(ga.to_dict())

            u_dict = res.unified_state.to_dict()
            d_dict = res.decision_record.to_dict()
            comm_state = u_dict.get("comm_state") or {}
            sens_res = u_dict.get("sensing_state") or {}
            comm_age = u_dict.get("comm_age_s")
            sens_age = u_dict.get("sensing_age_s")
            comm_stale = comm_age is None or comm_age < 0.0 or comm_age > 0.50
            sens_stale = sens_age is None or sens_age < 0.0 or sens_age > 0.50

            # Single authoritative safety-constrained decision & counterfactual verifier (Stage D)
            vis_b_now = (
                geom_vis["per_entity"][lead_ent.entity_id][backup_gnb.gnb_id]
                if backup_gnb is not None
                else None
            )
            rec_dec = None
            if self._recovery_ctrl is not None and self._recovery_link_state is not None:
                rec_dec = self._recovery_ctrl.step(
                    link_state=self._recovery_link_state,
                    step_index=f_idx,
                    timestamp_s=next_time_s,
                    beam_snrs_t=beam_t_eff if beam_t_eff is not None else np.full_like(beam_t, np.nan),
                    prediction=p86_pred,
                    primary_los_viable=(vis_p_now["status"] == "LOS"),
                    backup_los_viable=(vis_b_now["status"] == "LOS") if vis_b_now else None,
                    comm_stale=comm_stale,
                    outage_threshold_db=self._comm_cfg.link_budget.snr_outage_threshold_db,
                    execute_actions=(self.config.execution_mode == "controlled_auto"),
                )
                self._link_state = self._recovery_link_state

            # Synchronize decision_record metadata with authoritative recovery decision
            if rec_dec is not None:
                d_dict["selected_action"] = rec_dec.selected_action
                d_dict["executed"] = rec_dec.executed
                d_dict["target_gnb_id"] = rec_dec.serving_gnb_after
                d_dict["target_beam_idx"] = rec_dec.serving_beam_after
                d_dict["action_reason"] = "; ".join(rec_dec.rationale[:2]) if rec_dec.rationale else d_dict.get("action_reason")
                d_dict["orchestrator_advisory_action"] = res.decision_record.selected_action

            cache_meta = self._dsp_cache_mgr.get_metadata(self._dsp_cache_key) if self._dsp_cache_key else None
            link_dict = {
                "coord_frame": "munich_enu_m",
                "provenance": u_dict.get("provenance", {}).get("comm", "observed_rf"),
                "comm_available": comm_state.get("primary_snr_db") is not None,
                "serving_gnb_id": self._gnb_nodes[self._recovery_link_state.serving_gnb_idx].gnb_id,
                "serving_beam_idx": int(self._recovery_link_state.serving_beam_idx),
                "primary_snr_db": comm_state.get("primary_snr_db"),
                "backup_snr_db": comm_state.get("backup_snr_db"),
                "primary_link_quality": comm_state.get("primary_link_quality"),
                "backup_link_quality": comm_state.get("backup_link_quality"),
                "los_available": comm_state.get("los_available"),
                "delay_spread_ns": comm_state.get("delay_spread_ns"),
                "doppler_hz": comm_obs_safe.get("doppler_hz") if not comm_stale else None,
                "comm_age_s": comm_age,
                "comm_stale": comm_stale,
                "geometric_estimate": None,
            }
            sensing_dict = {
                "coord_frame": "munich_enu_m",
                "provenance": u_dict.get("provenance", {}).get("sensing", "estimated_fused_tracks"),
                "radar_available": had_radar and (tracks_eff is not None and len(tracks_eff) > 0),
                "source_frame_id": f_idx,
                "dsp_source": (
                    "cached_intermediate_detections"
                    if self._dsp_cache_from_disk
                    else "live_dsp_synthesized"
                ),
                "cache_key": self._dsp_cache_key,
                "cache_freshness": cache_meta.freshness if cache_meta else "LIVE_UNCACHED",
                "sensing_age_s": sens_age,
                "sensing_stale": sens_stale,
                "cadence_mode": sens_res.get("cadence_mode"),
                "sensing_overhead_fraction": sens_res.get("sensing_overhead_fraction"),
                "ghost_assessments": ghost_assessments,
                "geometric_features": {
                    "nearest_building_dist_m": p86_feats.get("nearest_building_dist_m"),
                    "nearest_facade_dist_m": p86_feats.get("nearest_facade_dist_m"),
                    "visibility_transition_rate_hz": p86_feats.get("visibility_transition_rate_hz"),
                    "accel_mps2": p86_feats.get("accel_mps2"),
                },
            }

            tracks_serialized = u_dict.get("tracks", [])
            pred_serialized = {
                "advisory": u_dict.get("advisory_state"),
                "channel_forecast": u_dict.get("forecast_state"),
                "ml_forecast": ml_forecast,
                "phase8_6_forecast": p86_pred,
            }
            dec_serialized = {
                "execution_mode": self.config.execution_mode,
                "selected_action": rec_dec.selected_action if rec_dec is not None else d_dict.get("selected_action"),
                "executed": rec_dec.executed if rec_dec is not None else bool(d_dict.get("executed")),
                "rejected_unsafe_count": len(rec_dec.rejections) if rec_dec is not None else res.rejected_unsafe_count,
                "decision_record": d_dict,
                "recovery_decision": rec_dec.to_dict() if rec_dec is not None else None,
                "counterfactual_verification": (
                    self._recovery_ctrl.verification_history[-1].to_dict()
                    if (self._recovery_ctrl is not None and self._recovery_ctrl.verification_history)
                    else None
                ),
            }
        else:
            # INTERACTIVE_GEOMETRIC_TWIN (Stage E): complete sensing -> AI inference -> safety-gated decision -> action -> CF verification!
            # Real/Sionna RF `primary_snr_db`/`backup_snr_db` & radar `radar_available`/`fused_tracks` remain explicit None/False/()
            # while all geometric analytical estimates are explicitly labeled `source="geometric_estimate"`, `verified=False`.
            f_idx = next_seq
            entities = self._entity_controller.step_all(dt_s)
            geom_vis, _, raw_geom_by_ent = self._evaluate_geometry_with_objects(entities)

            primary_ent = entities[0]
            _, ent_vis_raw, ent_refls = raw_geom_by_ent[primary_ent.entity_id]
            vis_p_res = ent_vis_raw[primary_gnb.gnb_id]
            vis_b_res = ent_vis_raw[backup_gnb.gnb_id] if backup_gnb is not None else None
            vis_p = geom_vis["per_entity"][primary_ent.entity_id][primary_gnb.gnb_id]
            vis_b = (
                geom_vis["per_entity"][primary_ent.entity_id][backup_gnb.gnb_id]
                if backup_gnb is not None
                else None
            )

            assert self._codebook is not None
            gnb_estimates = []
            for gnode in self._gnb_nodes:
                gres = ent_vis_raw[gnode.gnb_id]
                g_est = estimate_geometric_link_for_gnb(
                    gnb_id=gnode.gnb_id,
                    gnb_pos=gnode.position,
                    gnb_look_at=gnode.look_at,
                    tx_power_dbm=gnode.tx_power_dbm,
                    target_id=primary_ent.entity_id,
                    target_pos=primary_ent.position,
                    target_vel=primary_ent.velocity,
                    vis_res=gres,
                    reflection_candidates=ent_refls,
                    codebook=self._codebook,
                    link_budget=self._comm_cfg.link_budget,
                    freq_hz=float(self._comm_cfg.frequency_hz),
                )
                gnb_estimates.append(g_est)

            est_p = gnb_estimates[0]
            est_b = gnb_estimates[1] if len(gnb_estimates) > 1 else None
            raw_beam_snrs = np.vstack([ge.beam_snrs_db for ge in gnb_estimates])

            raw_geom_obs: Dict[str, Any] = {
                "trajectory_id": self.config.scenario_id,
                "primary_snr_db": est_p.estimated_best_beam_snr_db,
                "backup_snr_db": est_b.estimated_best_beam_snr_db if est_b is not None else None,
                "primary_link_quality": est_p.estimated_link_quality,
                "backup_link_quality": est_b.estimated_link_quality if est_b is not None else None,
                "los_available": est_p.geom_los,
                "backup_los_available": est_b.geom_los if est_b is not None else None,
                "doppler_hz": est_p.estimated_doppler_hz,
                "delay_spread_ns": est_p.estimated_delay_spread_ns,
            }

            (
                beam_t_eff,
                comm_eff,
                c_ts_eff,
                _,
                _,
                fault_state,
                fault_events,
            ) = self._fault_injector.apply_to_inputs(
                sim_time_s=next_time_s,
                beam_snrs_t=raw_beam_snrs,
                comm_obs=raw_geom_obs,
                comm_timestamp_s=next_time_s,
                fused_tracks=[],
                sensing_timestamp_s=next_time_s,
            )

            comm_eff_safe = comm_eff or {}
            fault_types_active = {f["fault_type"] for f in fault_state.active_faults}
            sensor_degraded = "SENSOR_CONFIDENCE_DEGRADATION" in fault_types_active
            dropout_or_delay = (
                comm_eff is None
                or c_ts_eff is None
                or c_ts_eff > next_time_s
                or (next_time_s - float(c_ts_eff)) > 0.50
            )
            comm_stale_geom = bool(dropout_or_delay or comm_eff_safe.get("comm_stale", False))

            # Update causal visibility history
            geom_los_now = vis_p["status"] == "LOS" and (comm_eff_safe.get("los_available") is not False)
            self._vis_hist_p86.append(vis_p["status"] == "LOS")
            self._vis_hist_p86 = self._vis_hist_p86[-32:]

            eff_p_snr = comm_eff_safe.get("primary_snr_db")
            cur_causal_obs = None
            if (not comm_stale_geom) and eff_p_snr is not None and math.isfinite(float(eff_p_snr)):
                eff_p_snr_f = float(eff_p_snr)
                eff_lq_f = float(np.clip((eff_p_snr_f + 5.0) / 40.0, 0.0, 1.0))
                cur_causal_obs = {
                    "snr_db": eff_p_snr_f,
                    "los_available": comm_eff_safe.get("los_available"),
                    "delay_spread_ns": comm_eff_safe.get("delay_spread_ns"),
                    "doppler_hz": comm_eff_safe.get("doppler_hz"),
                    "backup_snr_db": comm_eff_safe.get("backup_snr_db"),
                    "backup_los_available": comm_eff_safe.get("backup_los_available"),
                    "timestamp_s": float(c_ts_eff) if c_ts_eff is not None else next_time_s,
                    "source": "geometric_estimate",
                }
            else:
                eff_lq_f = None

            # Use prior tick observation (or seed from current geometric estimate on tick 1 when fresh)
            causal_prev_for_pred = self._prev_comm_obs_p86 if (not comm_stale_geom) else None
            if causal_prev_for_pred is None and cur_causal_obs is not None:
                causal_prev_for_pred = cur_causal_obs

            p86_feats, p86_feat_meta = build_phase8_6_causal_feature_row(
                entity_id=primary_ent.entity_id,
                position_m=primary_ent.position,
                velocity_mps=primary_ent.velocity,
                prev_velocity_mps=self._prev_vel_by_entity.get(primary_ent.entity_id),
                dt_s=dt_s,
                primary_gnb_id=primary_gnb.gnb_id,
                primary_gnb_pos=primary_gnb.position,
                vis_kernel=self._visibility_kernel,
                refl_kernel=self._reflection_kernel,
                past_visibility_history=self._vis_hist_p86,
                past_snr_history=self._snr_hist_p86,
                prev_obs=causal_prev_for_pred,
                current_vis_result=vis_p_res,
                freq_hz=float(self._comm_cfg.frequency_hz),
                telemetry_available=(not comm_stale_geom),
            )
            obs_ts_p86 = float(c_ts_eff) if ((not comm_stale_geom) and c_ts_eff is not None) else next_time_s
            p86_pred = (
                self._prop_predictor.predict_step(
                    p86_feats,
                    observation_timestamp_s=obs_ts_p86,
                    prediction_timestamp_s=next_time_s,
                )
                if self._prop_predictor
                else {
                    "valid": False,
                    "invalid_reason": "predictor_unavailable",
                    "blockage_prob": 1.0 if not geom_los_now else 0.0,
                    "degradation_prob": 0.0,
                    "outage_prob": 0.0,
                    "predicted_snr_db": cur_causal_obs["snr_db"] if cur_causal_obs else None,
                    "predicted_link_quality": eff_lq_f,
                    "confidence": 0.5,
                    "provenance": "fallback",
                }
            )
            p86_valid = bool(p86_pred.get("valid", True))
            # If sensor confidence degradation is injected, attenuate prediction confidence realistically
            if sensor_degraded and p86_valid:
                p86_pred = dict(p86_pred)
                p86_pred["confidence"] = round(float(p86_pred.get("confidence", 0.5)) * 0.45, 4)

            # Advance temporal buffers atomically with tick
            self._prev_vel_by_entity[primary_ent.entity_id] = tuple(primary_ent.velocity)
            if cur_causal_obs is not None:
                self._snr_hist_p86.append(float(cur_causal_obs["snr_db"]))
                self._snr_hist_p86 = self._snr_hist_p86[-32:]
                self._prev_comm_obs_p86 = cur_causal_obs
            else:
                self._prev_comm_obs_p86 = None

            # Single authoritative safety-constrained network decision + counterfactual verification
            bk_viable = (
                (vis_b["status"] == "LOS") and ("BACKUP_GNB_LOSS" not in fault_types_active)
                if vis_b is not None
                else None
            )
            prim_viable = geom_los_now and ("PRIMARY_GNB_LOSS" not in fault_types_active)
            rec_dec = None
            if self._recovery_ctrl is not None and self._recovery_link_state is not None:
                rec_dec = self._recovery_ctrl.step(
                    link_state=self._recovery_link_state,
                    step_index=next_seq,
                    timestamp_s=next_time_s,
                    beam_snrs_t=beam_t_eff if beam_t_eff is not None else np.full_like(raw_beam_snrs, np.nan),
                    prediction=p86_pred,
                    primary_los_viable=prim_viable,
                    backup_los_viable=bk_viable,
                    comm_stale=comm_stale_geom,
                    outage_threshold_db=self._comm_cfg.link_budget.snr_outage_threshold_db,
                    execute_actions=(self.config.execution_mode == "controlled_auto"),
                )
                self._link_state = self._recovery_link_state

            cf_ver = (
                self._recovery_ctrl.verification_history[-1].to_dict()
                if (self._recovery_ctrl is not None and self._recovery_ctrl.verification_history)
                else None
            )

            # Construct advisory summary consistent with 3-state semantics
            blk_prob_f = float(p86_pred["blockage_prob"]) if (p86_valid and p86_pred.get("blockage_prob") is not None) else (1.0 if not geom_los_now else 0.0)
            if not geom_los_now or (eff_p_snr is not None and float(eff_p_snr) < 2.0):
                adv_state_str = "CRITICAL"
            elif blk_prob_f >= float(p86_pred.get("blockage_threshold", 0.25)):
                adv_state_str = "CAUTION"
            else:
                adv_state_str = "NORMAL"

            advisory_dict = {
                "source": "geometric_estimate",
                "verified": False,
                "advisory_state": adv_state_str,
                "predicted_blockage_prob": round(blk_prob_f, 4),
                "backup_los_prob": 1.0 if bk_viable else 0.0,
                "decision_confidence": float(p86_pred.get("confidence", 0.0)),
                "handover_recommended": bool(rec_dec and rec_dec.selected_action in ("HANDOVER_PREPARE", "SWITCH_LINK")),
            }

            link_dict = {
                "coord_frame": "munich_enu_m",
                "provenance": "geometric_estimate_only",
                "comm_available": False,
                "serving_gnb_id": self._gnb_nodes[self._recovery_link_state.serving_gnb_idx].gnb_id,
                "serving_beam_idx": int(self._recovery_link_state.serving_beam_idx),
                "primary_snr_db": None,
                "backup_snr_db": None,
                "primary_link_quality": None,
                "backup_link_quality": None,
                "los_available": None,
                "delay_spread_ns": None,
                "comm_age_s": None,
                "comm_stale": True,
                "geometric_estimate": {
                    "source": "geometric_estimate",
                    "verified": False,
                    "primary_los_geometric": geom_los_now,
                    "backup_los_geometric": bk_viable,
                    "primary_fspl_db": est_p.fspl_db,
                    "backup_fspl_db": est_b.fspl_db if est_b else None,
                    "primary_estimated_iso_snr_db": est_p.estimated_iso_snr_db if not comm_stale_geom else None,
                    "primary_estimated_snr_db": round(float(eff_p_snr), 3) if (not comm_stale_geom and eff_p_snr is not None) else None,
                    "backup_estimated_snr_db": round(float(comm_eff_safe["backup_snr_db"]), 3) if (not comm_stale_geom and comm_eff_safe.get("backup_snr_db") is not None) else None,
                    "primary_estimated_link_quality": round(eff_lq_f, 4) if eff_lq_f is not None else None,
                    "estimated_doppler_hz": est_p.estimated_doppler_hz if not comm_stale_geom else None,
                    "estimated_delay_spread_ns": est_p.estimated_delay_spread_ns if not comm_stale_geom else None,
                    "serving_best_beam_idx": est_p.estimated_best_beam_idx,
                    "backup_best_beam_idx": est_b.estimated_best_beam_idx if est_b else None,
                    "primary_obstruction_building_id": vis_p.get("obstructing_building_id"),
                },
            }
            env_conf = 0.0 if comm_stale_geom else (0.45 if sensor_degraded else 0.90)
            sensing_dict = {
                "coord_frame": "munich_enu_m",
                "provenance": "geometric_3d_mesh_sensing",
                "radar_available": False,
                "source_frame_id": None,
                "sensing_age_s": 0.0 if not comm_stale_geom else None,
                "sensing_stale": comm_stale_geom,
                "sensing_cadence_hz": round(1.0 / max(dt_s, 1e-3), 2),
                "ghost_assessments": [],
                "geometric_sensing": {
                    "source": "geometric_3d_mesh_sensing",
                    "verified": False,
                    "nearest_building_dist_m": p86_feats.get("nearest_building_dist_m"),
                    "nearest_facade_dist_m": p86_feats.get("nearest_facade_dist_m"),
                    "visibility_transition_rate_hz": p86_feats.get("visibility_transition_rate_hz"),
                    "reflection_candidate_count": p86_feats.get("reflection_candidate_count"),
                    "accel_mps2": p86_feats.get("accel_mps2"),
                    "obstruction_building_id": vis_p.get("obstructing_building_id"),
                    "obstruction_distance_m": vis_p.get("distance_to_obstruction_m"),
                    "environmental_confidence": env_conf,
                },
            }
            tracks_serialized = []
            pred_serialized = {
                "advisory": advisory_dict,
                "channel_forecast": {
                    "predicted_snr_db": p86_pred.get("predicted_snr_db"),
                    "predicted_degradation_prob": p86_pred.get("degradation_prob"),
                    "predicted_outage_prob": p86_pred.get("outage_prob"),
                    "predicted_link_quality": p86_pred.get("predicted_link_quality"),
                    "predicted_los_to_nlos_prob": p86_pred.get("blockage_prob"),
                    "valid": p86_valid,
                    "provenance": p86_pred.get("provenance"),
                },
                "phase8_6_forecast": p86_pred,
                "feature_meta": p86_feat_meta,
                "geometric_estimate": {
                    "source": "geometric_estimate",
                    "verified": False,
                    "primary_visibility_status": vis_p["status"],
                    "backup_visibility_status": vis_b["status"] if vis_b else None,
                },
            }
            dec_serialized = {
                "execution_mode": self.config.execution_mode,
                "selected_action": rec_dec.selected_action if rec_dec is not None else "MAINTAIN",
                "executed": rec_dec.executed if rec_dec is not None else False,
                "rejected_unsafe_count": len(rec_dec.rejections) if rec_dec is not None else 0,
                "decision_record": (
                    {
                        "action_reason": "; ".join(rec_dec.rationale[:2]) if rec_dec.rationale else "Nominal",
                        "decision_latency_ms": rec_dec.latency_ms,
                        "selected_action": rec_dec.selected_action,
                        "target_gnb_id": rec_dec.serving_gnb_after,
                        "target_beam_idx": rec_dec.serving_beam_after,
                        "safety_approved": rec_dec.safety_approved,
                    }
                    if rec_dec is not None
                    else None
                ),
                "recovery_decision": rec_dec.to_dict() if rec_dec is not None else None,
                "counterfactual_verification": cf_ver,
            }

        for fev in fault_events:
            staged_events.append(
                SessionEvent(
                    sequence_id=next_seq,
                    simulation_time_s=fev.simulation_time_s,
                    event_type=fev.event_type,
                    severity="warning" if fev.event_type == "FAULT_STARTED" else "info",
                    source="fault_injector",
                    message=f"{fev.fault_type} on {fev.target_entity}: {fev.message}",
                    details=fev.to_dict(),
                )
            )

        ver_state = (
            self._verification_service.get_session_verification_state(self.session_id, next_time_s)
            if self._verification_service is not None
            else {"mode": "DISABLED", "active_job": None, "latest_result": None, "result_age_sim_s": None}
        )

        snap = TwinSnapshot.build(
            session_id=self.session_id,
            sequence_id=next_seq,
            simulation_time_s=next_time_s,
            wall_time_timestamp=time.time(),
            environment_version=self._facade_model.geometry_version,
            lifecycle_state=self._lifecycle.value,
            mode=self.config.mode.value,
            source_record_mapping=self._source_mapping(frame_idx=f_idx, sim_time_s=next_time_s),
            gnb_nodes=[g.to_dict() for g in self._gnb_nodes],
            entity_states=[e.to_dict() for e in entities],
            geometric_visibility=geom_vis,
            link_states=link_dict,
            sensing_state=sensing_dict,
            fused_tracks=tracks_serialized,
            predictions=pred_serialized,
            decisions=dec_serialized,
            fault_state=fault_state.to_dict(),
            verification_state=ver_state,
            event_history=(),
        )

        should_trigger = (
            self.config.enable_async_verification
            and self._verification_service is not None
            and self.config.periodic_verification_ticks > 0
            and (next_seq % self.config.periodic_verification_ticks == 0)
        )
        return snap, staged_events, should_trigger

    def apply_command(self, cmd: EntityControlCommand) -> TwinSnapshot:
        """Apply a validated, sequenced interactive entity control command atomically."""
        with self._lock:
            validate_step_allowed(self._lifecycle)
            if self.config.mode != SessionMode.INTERACTIVE_GEOMETRIC_TWIN:
                raise InvalidLifecycleTransitionError(
                    "Interactive motion commands require INTERACTIVE_GEOMETRIC_TWIN mode."
                )
            ckpt = self._entity_controller.checkpoint()
            try:
                sequenced = self._entity_controller.apply_command(
                    cmd, sim_time_s=self._clock.simulation_time_s
                )
                entities = self._entity_controller.get_states()
                geom_vis, _ = self._evaluate_geometry(entities)
            except Exception:
                self._entity_controller.restore_checkpoint(ckpt)
                raise

            self._events.record(
                SessionEvent(
                    sequence_id=self._clock.sequence_id,
                    simulation_time_s=self._clock.simulation_time_s,
                    event_type="ENTITY_COMMAND",
                    source="entity_controller",
                    message=f"#{sequenced.command_seq_id} {sequenced.command_type.value} -> {sequenced.entity_id}",
                    details=sequenced.to_dict(),
                )
            )
            assert self._published_snapshot is not None
            d = self._published_snapshot.to_dict()
            d["entity_states"] = [e.to_dict() for e in entities]
            d["geometric_visibility"] = geom_vis
            d["event_history"] = [e.to_dict() for e in self._events.list_events(25)]
            self._published_snapshot = TwinSnapshot.build(**d)
            return self._published_snapshot

    def request_verification(self, reason: str = "explicit") -> Optional[VerificationJob]:
        """Queue an ASYNC_SIONNA_VERIFY job from the current immutable published snapshot."""
        with self._lock:
            if self._verification_service is None or self._published_snapshot is None:
                return None
            job = self._submit_verification_locked(self._published_snapshot, reason=reason)
            # Refresh verification state on snapshot cleanly
            ver_state = self._verification_service.get_session_verification_state(
                self.session_id, self._clock.simulation_time_s
            )
            d = self._published_snapshot.to_dict()
            d["verification_state"] = ver_state
            self._published_snapshot = TwinSnapshot.build(**d)
            return job

    def _submit_verification_locked(
        self, snap: TwinSnapshot, reason: str
    ) -> VerificationJob:
        assert self._verification_service is not None
        entities = snap.entity_states
        primary_ent = entities[0] if entities else {"entity_id": "UAV_01", "position": (0.0, 0.0, 20.0), "velocity": (0.0, 0.0, 0.0)}
        ent_id = str(primary_ent["entity_id"])
        per_ent_vis = snap.geometric_visibility.get("per_entity", {}).get(ent_id, {})
        vis_summary: Dict[str, str] = {}
        for g in self._gnb_nodes:
            key = "primary" if g.is_primary else "backup"
            if g.gnb_id in per_ent_vis and key not in vis_summary:
                vis_summary[key] = str(per_ent_vis[g.gnb_id].get("status", "UNKNOWN"))

        ver_input = ImmutableVerificationInput.from_raw(
            session_id=snap.session_id,
            source_sequence_id=snap.sequence_id,
            simulation_time_s=snap.simulation_time_s,
            drone_position=tuple(primary_ent["position"]),  # type: ignore[arg-type]
            drone_velocity=tuple(primary_ent.get("velocity", (0.0, 0.0, 0.0))),  # type: ignore[arg-type]
            gnb_positions={g.gnb_id: g.position for g in self._gnb_nodes},
            visibility_summary=vis_summary,
            reason=reason,
        )
        return self._verification_service.submit_verification(ver_input)
