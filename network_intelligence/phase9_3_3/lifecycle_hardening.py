"""Phase 9.3.3 Hardened Session Lifecycle & Unified Resilient Runtime Wrapper (Stages C–H).

Enforces strict lifecycle transitions (`CREATED -> INITIALIZED -> RUNNING <-> PAUSED -> STOPPED`,
with terminal `FAILED`), idempotent cleanup, exception-safe failure latching, fault injection,
operational replay recording, resource bounding, and runtime health diagnostics.
"""

from __future__ import annotations

import threading
import time
from typing import Any, Dict, List, Optional, Sequence

from network_intelligence.phase8_5.geometry import GeometricVisibilityKernel
from network_intelligence.phase8_5.session import (
    InvalidLifecycleTransitionError,
    SessionLifecycleState,
)
from network_intelligence.phase8_5.session.session_config import EntitySpec
from network_intelligence.phase8_5.session.session_validation import validate_lifecycle_transition
from network_intelligence.phase8_8.multi_drone_network import (
    MultiDroneNetworkSession,
    NetworkGnbConfig,
)
from network_intelligence.phase8_8.multi_node_isac import SensorNodeHealth
from network_intelligence.phase9_3_3.deterministic_replay import (
    OperationalReplayRecorder,
    VersionedSessionCheckpoint,
)
from network_intelligence.phase9_3_3.fault_injection import (
    FaultCategory,
    FaultScenarioSpec,
    Phase933FaultInjector,
)
from network_intelligence.phase9_3_3.health_monitor import (
    RuntimeHealthMonitor,
    RuntimeHealthReport,
)
from network_intelligence.phase9_3_3.resource_stability import (
    ResourceBoundPolicy,
    ResourceInspectionSnapshot,
    enforce_session_bounds,
    inspect_session_resources,
    safe_close_session,
)


class ResilientMultiDroneSession:
    """Lifecycle-hardened, resource-bounded wrapper around MultiDroneNetworkSession."""

    def __init__(
        self,
        *,
        session_id: str = "p933_resilient",
        drone_specs: Optional[Sequence[EntitySpec]] = None,
        gnb_configs: Optional[Sequence[NetworkGnbConfig]] = None,
        visibility_kernel: Optional[GeometricVisibilityKernel] = None,
        bound_policy: Optional[ResourceBoundPolicy] = None,
        fault_specs: Sequence[FaultScenarioSpec] = (),
        enable_replay_recording: bool = False,
        replay_seed: int = 101,
    ) -> None:
        self.session_id = str(session_id)
        self._lock = threading.RLock()
        self._lifecycle = SessionLifecycleState.CREATED
        self._closed = False
        self._failure_reason: Optional[str] = None

        self._initial_specs = list(drone_specs) if drone_specs is not None else None
        self._initial_gnbs = list(gnb_configs) if gnb_configs is not None else None
        self._vis_kernel = visibility_kernel
        self.bound_policy = bound_policy or ResourceBoundPolicy()

        self.session: Optional[MultiDroneNetworkSession] = None
        self.fault_injector = Phase933FaultInjector(fault_specs)
        self.health_monitor = RuntimeHealthMonitor(session_id=self.session_id)
        self.replay_recorder: Optional[OperationalReplayRecorder] = None
        self._enable_replay = bool(enable_replay_recording)
        self._replay_seed = int(replay_seed)
        self._base_gnb_state: List[Dict[str, Any]] = []
        self.tick_count: int = 0
        self.sim_time_s: float = 0.0

    @property
    def lifecycle_state(self) -> SessionLifecycleState:
        return self._lifecycle

    def initialize(self) -> SessionLifecycleState:
        with self._lock:
            if self._lifecycle == SessionLifecycleState.FAILED:
                raise InvalidLifecycleTransitionError("FAILED session is terminal; create a new session.")
            if self._lifecycle == SessionLifecycleState.INITIALIZED:
                # Re-initialize idempotently without duplicating threads or state
                return self._lifecycle
            validate_lifecycle_transition(self._lifecycle, SessionLifecycleState.INITIALIZED)
            safe_close_session(self.session)
            self.session = MultiDroneNetworkSession(
                drone_specs=self._initial_specs,
                gnb_configs=self._initial_gnbs,
                visibility_kernel=self._vis_kernel,
                enable_phase9_3=True,
                enable_phase9_3_1=True,
                enable_phase9_3_2=True,
            )
            self._base_gnb_state = [g.to_dict() for g in self.session.gnbs.values()]
            if self._enable_replay:
                self.replay_recorder = OperationalReplayRecorder(
                    session_id=self.session_id,
                    seed=self._replay_seed,
                    registered_uav_ids=[s.entity_id for s in self.session._specs],
                )
            self.tick_count = 0
            self.sim_time_s = 0.0
            self._closed = False
            self._lifecycle = SessionLifecycleState.INITIALIZED
            return self._lifecycle

    def start(self) -> SessionLifecycleState:
        with self._lock:
            if self._lifecycle == SessionLifecycleState.FAILED:
                raise InvalidLifecycleTransitionError("FAILED session is terminal.")
            validate_lifecycle_transition(self._lifecycle, SessionLifecycleState.RUNNING)
            self._lifecycle = SessionLifecycleState.RUNNING
            return self._lifecycle

    def pause(self) -> SessionLifecycleState:
        with self._lock:
            validate_lifecycle_transition(self._lifecycle, SessionLifecycleState.PAUSED)
            self._lifecycle = SessionLifecycleState.PAUSED
            return self._lifecycle

    def resume(self) -> SessionLifecycleState:
        with self._lock:
            if self._lifecycle != SessionLifecycleState.PAUSED:
                raise InvalidLifecycleTransitionError(
                    f"Cannot resume from state {self._lifecycle.value}; must be PAUSED."
                )
            return self.start()

    def stop(self) -> SessionLifecycleState:
        with self._lock:
            if self._lifecycle == SessionLifecycleState.STOPPED:
                return self._lifecycle
            validate_lifecycle_transition(self._lifecycle, SessionLifecycleState.STOPPED)
            self._lifecycle = SessionLifecycleState.STOPPED
            safe_close_session(self.session)
            return self._lifecycle

    def fail(self, reason: str) -> SessionLifecycleState:
        with self._lock:
            self._failure_reason = str(reason)
            self._lifecycle = SessionLifecycleState.FAILED
            self.health_monitor.record_failure(reason, terminal=True)
            safe_close_session(self.session)
            return self._lifecycle

    def close(self) -> None:
        """Idempotent resource release preserving terminal FAILED/STOPPED invariants."""
        with self._lock:
            if self._closed:
                return
            self._closed = True
            safe_close_session(self.session)
            if self._lifecycle in (SessionLifecycleState.CREATED, SessionLifecycleState.INITIALIZED, SessionLifecycleState.RUNNING, SessionLifecycleState.PAUSED):
                self._lifecycle = SessionLifecycleState.STOPPED

    def __enter__(self) -> "ResilientMultiDroneSession":
        if self._lifecycle == SessionLifecycleState.CREATED:
            self.initialize()
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> bool:
        if exc is not None:
            self.fail(f"{exc_type.__name__}: {exc}")
        self.close()
        return False

    def create_checkpoint(self) -> VersionedSessionCheckpoint:
        if self.session is None:
            raise RuntimeError("Cannot checkpoint uninitialized session.")
        return VersionedSessionCheckpoint.create(
            session_id=self.session_id,
            sequence_id=self.tick_count,
            sim_time_s=self.sim_time_s,
            lifecycle_state=self._lifecycle.value,
            registered_uav_ids=[s.entity_id for s in self.session._specs],
            gnb_configs=[g.to_dict() for g in self.session.gnbs.values()],
            track_count=len(getattr(self.session.coop_fusion, "_tracks", ())),
            active_fault_ids=[s.fault_id for s in self.fault_injector.active_specs(self.tick_count)],
        )

    def step(self, dt_s: float = 0.25) -> Dict[str, Any]:
        with self._lock:
            if self._lifecycle in (SessionLifecycleState.CREATED, SessionLifecycleState.PAUSED, SessionLifecycleState.STOPPED, SessionLifecycleState.FAILED):
                raise InvalidLifecycleTransitionError(
                    f"Cannot advance tick in lifecycle state {self._lifecycle.value}."
                )
            assert self.session is not None
            if self._lifecycle == SessionLifecycleState.INITIALIZED:
                self._lifecycle = SessionLifecycleState.RUNNING

            t0 = time.perf_counter()
            next_tick = self.tick_count + 1
            active_faults = self.fault_injector.active_specs(next_tick)

            try:
                # Apply E2 network faults & restore clean baseline when fault window ends
                if active_faults or getattr(self, "_network_fault_dirty", False):
                    mut_gnbs = self.fault_injector.apply_network_faults(
                        self._base_gnb_state,
                        tick=next_tick,
                        timestamp_s=round(self.sim_time_s + float(dt_s), 4),
                    )
                    for gd in mut_gnbs:
                        gid = str(gd["gnb_id"])
                        if gid in self.session.gnbs:
                            g_obj = self.session.gnbs[gid]
                            old_h, old_a = g_obj.health, g_obj.available
                            g_obj.health = str(gd.get("health", "ONLINE"))
                            g_obj.available = bool(gd.get("available", True))
                            g_obj.max_drones = int(gd.get("max_drones", 2))
                            g_obj.tx_power_dbm = float(gd.get("tx_power_dbm", 30.0))
                            if (old_h, old_a) != (g_obj.health, g_obj.available):
                                self.session.phase9_3_orchestrator.bump_state_version()
                    self._network_fault_dirty = len(active_faults) > 0

                # Run normal simulation step when no runtime/E1 custom hook required,
                # or inject E1 observation faults cleanly before fusion when active
                if not active_faults:
                    snap = self.session.step(dt_s=dt_s)
                    rep_obs = getattr(self.session, "_last_accepted_obs", ())
                    rep_tracks = getattr(self.session, "_last_coop_tracks", ())
                    rep_dec = getattr(self.session, "_last_coop_decision", None)
                else:
                    snap = self._step_with_active_faults(dt_s=dt_s, tick=next_tick, active_faults=active_faults)
                    rep_obs = snap.pop("_replay_obs", getattr(self.session, "_last_accepted_obs", ()))
                    rep_tracks = snap.pop("_replay_tracks", getattr(self.session, "_last_coop_tracks", ()))
                    rep_dec = snap.pop("_replay_decision", getattr(self.session, "_last_coop_decision", None))

                self.tick_count = next_tick
                self.sim_time_s = float(snap["simulation_time_s"])
                enforce_session_bounds(self.session, self.bound_policy)
                if self.replay_recorder is not None and rep_dec is not None:
                    self.replay_recorder.record_tick(
                        tick=next_tick,
                        timestamp_s=self.sim_time_s,
                        dt_s=dt_s,
                        gnb_configs=snap.get("gnbs", []),
                        observations=rep_obs,
                        tracks=rep_tracks,
                        decision=rep_dec,
                        commit_status=str(snap.get("phase9_3_commit_status", "COMMITTED")),
                        snapshot_version=int(self.session.phase9_3_orchestrator.state_version),
                        fault_ids=[f.fault_id for f in active_faults],
                    )
            except Exception as exc:
                self.fail(f"step_failure_at_tick_{next_tick}: {type(exc).__name__}: {exc}")
                raise

            dt_ms = (time.perf_counter() - t0) * 1000.0
            tel = snap.get("phase9_3_2_telemetry") or {}
            coop_dec = snap.get("cooperative_decision") or {}
            actions = coop_dec.get("actions", [])
            pred_val = sum(1 for a in actions if a.get("prediction_valid"))
            rej_cnt = sum(len(a.get("safety_rejections", ())) for a in actions)
            degraded_now = len(active_faults) > 0
            self.fault_injector.update_recovery_status(
                tick=self.tick_count, timestamp_s=self.sim_time_s, healthy_now=not degraded_now
            )

            re_entering_healthy = (
                (not degraded_now)
                and self.health_monitor._in_recovery
                and any(s.end_tick == self.tick_count for s in self.fault_injector.specs)
            )
            self.health_monitor.record_tick(
                tick=self.tick_count,
                sim_time_s=self.sim_time_s,
                lifecycle_state=self._lifecycle.value,
                tick_ms=dt_ms,
                observation_count=int(tel.get("observation_count", len(snap.get("raw_sensor_observations", ())))),
                track_counts=snap.get("cooperative_track_counts"),
                prediction_valid_count=pred_val,
                prediction_total_count=len(actions),
                allocation_ok=snap.get("phase9_3_commit_status", "COMMITTED") in ("COMMITTED", "DISABLED"),
                safety_rejections=rej_cnt,
                stage_timings_ms={
                    "isac_ms": float(tel.get("isac_ms", 0.0)),
                    "gnss_imu_ms": float(tel.get("gnss_imu_ms", 0.0)),
                    "fusion_total_ms": float(tel.get("fusion_total_ms", 0.0)),
                    "orchestrator_ms": float(tel.get("orchestrator_ms", 0.0)),
                },
                cache_occupancy={
                    "vis": int(tel.get("vis_cache_entries", 0)),
                    "refl": int(tel.get("refl_cache_entries", 0)),
                    "pred": int(tel.get("pred_cache_entries", 0)),
                },
                degraded=degraded_now,
                recovering=re_entering_healthy,
            )
            return snap

    def _step_with_active_faults(
        self,
        *,
        dt_s: float,
        tick: int,
        active_faults: Sequence[FaultScenarioSpec],
    ) -> Dict[str, Any]:
        """Execute transactional step with explicit E1 observation and E3 runtime fault handling."""
        assert self.session is not None
        cats = {s.category for s in active_faults}
        if FaultCategory.CONTROLLED_INTERRUPTION in cats:
            raise RuntimeError("Injected controlled runtime interruption")

        # Handle budget exhaustion runtime fault without altering safety gates
        orch = self.session.phase9_3_orchestrator
        prev_budget = orch.scheduler.inference_budget_ms if hasattr(orch, "scheduler") else None
        if FaultCategory.PREDICTION_TIMEOUT in cats and prev_budget is not None:
            orch.scheduler.inference_budget_ms = 0.0

        try:
            s = self.session
            p932 = s.phase9_3_2_pipeline
            if p932 is None or not any(
                c.name.startswith(("ISAC_", "GNSS_", "IMU_", "PARTIAL_", "DELAYED_", "OUT_OF_ORDER", "DUPLICATE_", "INVALID_", "NAN_", "UNAVAILABLE_"))
                for c in cats
            ):
                return s.step(dt_s=dt_s)

            # Inject E1 sensor faults purely on synthesized operational observations
            with s._lock:
                s.sim_time_s = round(s.sim_time_s + float(dt_s), 4)
                s.sequence_id += 1
                states = s.entity_ctrl.step_all(dt_s)
                truth_entities = [st.to_dict() for st in states]
                gnb_list = [g.to_dict() for g in s.gnbs.values()]
                sensor_positions = {g.gnb_id: g.position for g in s.gnbs.values()}

                raw_obs = p932.isac_synth.generate_sensor_observations(
                    timestamp_s=s.sim_time_s, truth_entities=truth_entities, sensor_nodes=gnb_list
                )
                uav_onboard = s.sensor_pipeline.generate_uav_onboard_observations(
                    timestamp_s=s.sim_time_s, uav_states=truth_entities, vis_kernel=s.vis, gnbs=gnb_list, observation_seq=s.sequence_id
                )
                p92_obs = [s.sensor_pipeline.from_multi_node_observation(r) for r in raw_obs] + list(uav_onboard)
                faulted_obs = self.fault_injector.apply_observation_faults(
                    p92_obs, tick=tick, timestamp_s=s.sim_time_s
                )
                batch = s.sensor_pipeline.ingest_batch(faulted_obs, current_time_s=s.sim_time_s)
                coop_res = s.coop_fusion.step(
                    timestamp_s=s.sim_time_s, observations=batch.accepted, sensor_positions=sensor_positions
                )
                coop_tracks = coop_res["tracks"]
                coop_decision, opt_res, opt_snap, c_status = s.phase9_3_orchestrator.step(
                    timestamp_s=s.sim_time_s,
                    dt_s=dt_s,
                    registered_uav_ids=[sp.entity_id for sp in s._specs],
                    fused_tracks=coop_tracks,
                    gnb_configs=gnb_list,
                    recent_uav_observations=batch.accepted,
                    enable_ml=True,
                    commit_to_simulation=True,
                )
                return {
                    "sequence_id": s.sequence_id,
                    "simulation_time_s": s.sim_time_s,
                    "gnbs": gnb_list,
                    "cooperative_fused_tracks": [t.to_dict() for t in coop_tracks],
                    "cooperative_track_counts": coop_res["counts"],
                    "cooperative_decision": coop_decision.to_dict(),
                    "phase9_3_commit_status": c_status,
                    "phase9_3_snapshot": opt_snap.to_summary_dict(),
                    "batch_summary": batch.to_summary(),
                    "ground_truth_isolated": True,
                    "_replay_obs": faulted_obs,
                    "_replay_tracks": coop_tracks,
                    "_replay_decision": coop_decision,
                }
        finally:
            if prev_budget is not None:
                orch.scheduler.inference_budget_ms = prev_budget

    def health_report(self) -> RuntimeHealthReport:
        return self.health_monitor.report(lifecycle_state=self._lifecycle.value)

    def inspect_resources(self) -> ResourceInspectionSnapshot:
        return inspect_session_resources(self.session, self.bound_policy)
