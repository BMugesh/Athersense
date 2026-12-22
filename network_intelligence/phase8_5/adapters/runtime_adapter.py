"""Backward-compatible runtime adapter exposing DigitalTwinSession to FastAPI."""

from __future__ import annotations

import threading
from typing import Any, Dict, List, Optional, Sequence

from network_intelligence.phase8_5.adapters.delta_serializer import DeltaSerializer
from network_intelligence.phase8_5.faults.fault_models import FaultSpec, FaultType
from network_intelligence.phase8_5.faults.fault_scenarios import build_fault_scenario
from network_intelligence.phase8_5.session.digital_twin_session import DigitalTwinSession
from network_intelligence.phase8_5.session.session_config import (
    SessionConfig,
    SessionMode,
)
from network_intelligence.phase8_5.session.session_snapshot import TwinSnapshot
from network_intelligence.phase8_5.session.trajectory_models import (
    EntityControlCommand,
    MotionCommandType,
)
from network_intelligence.phase8_5.verification.sionna_verification_service import (
    SionnaVerificationService,
)


class TwinRuntimeAdapter:
    """Thread-safe coordinator managing a single authoritative DigitalTwinSession for API clients."""

    def __init__(
        self,
        *,
        default_scenario_id: str = "p8_3_1_heldout_backup_viable_blockage",
        enable_async_verification: bool = True,
        verification_runner: Optional[Any] = None,
    ) -> None:
        self._lock = threading.RLock()
        self._verification_service = SionnaVerificationService(runner=verification_runner)
        self._delta_serializer = DeltaSerializer()
        self._config = SessionConfig(
            session_id="twin_primary",
            mode=SessionMode.PAIRED_CACHE_LIVE,
            scenario_id=default_scenario_id,
            execution_mode="controlled_auto",
            default_dt_s=0.25,
            enable_async_verification=enable_async_verification,
        )
        self._session = DigitalTwinSession(
            config=self._config,
            verification_service=self._verification_service,
        )
        self._session.initialize()
        self._last_delta_bytes: Optional[int] = None
        self._last_field_bytes: Dict[str, int] = {}

    @property
    def session(self) -> DigitalTwinSession:
        return self._session

    @property
    def verification_service(self) -> SionnaVerificationService:
        return self._verification_service

    def configure_and_reset(
        self,
        *,
        mode: Optional[str] = None,
        scenario_id: Optional[str] = None,
        execution_mode: Optional[str] = None,
        fault_seed: Optional[int] = None,
        fault_preset: Optional[str] = None,
    ) -> Dict[str, Any]:
        with self._lock:
            target_mode = (
                SessionMode(mode)
                if mode is not None
                else self._config.mode
            )
            target_scenario = scenario_id or self._config.scenario_id
            target_exec = execution_mode or self._config.execution_mode
            target_seed = self._config.fault_seed if fault_seed is None else int(fault_seed)

            specs: Sequence[FaultSpec] = ()
            if fault_preset:
                specs = build_fault_scenario(fault_preset, seed=target_seed)

            new_cfg = SessionConfig(
                session_id="twin_primary",
                mode=target_mode,
                scenario_id=target_scenario,
                execution_mode=target_exec,
                default_dt_s=self._config.default_dt_s,
                fault_seed=target_seed,
                enable_async_verification=self._config.enable_async_verification,
            )
            self._config = new_cfg
            self._verification_service.reset_session("twin_primary")
            self._delta_serializer.reset_session("twin_primary")
            self._session = DigitalTwinSession(
                config=self._config,
                verification_service=self._verification_service,
                fault_specs=specs,
            )
            snap = self._session.initialize()
            return self._build_api_summary(snap)

    def step(self, dt_s: Optional[float] = None) -> Dict[str, Any]:
        with self._lock:
            snap = self._session.step(dt_s)
            return self._build_api_summary(snap)

    def start(self) -> Dict[str, Any]:
        with self._lock:
            self._session.start()
            snap = self._session.get_snapshot()
            assert snap is not None
            return self._build_api_summary(snap)

    def pause(self) -> Dict[str, Any]:
        with self._lock:
            self._session.pause()
            snap = self._session.get_snapshot()
            assert snap is not None
            return self._build_api_summary(snap)

    def resume(self) -> Dict[str, Any]:
        with self._lock:
            self._session.resume()
            snap = self._session.get_snapshot()
            assert snap is not None
            return self._build_api_summary(snap)

    def stop(self) -> Dict[str, Any]:
        with self._lock:
            self._session.stop()
            snap = self._session.get_snapshot()
            assert snap is not None
            return self._build_api_summary(snap)

    def reset(self) -> Dict[str, Any]:
        with self._lock:
            self._delta_serializer.reset_session(self._session.session_id)
            snap = self._session.reset()
            return self._build_api_summary(snap)

    def inject_fault(
        self,
        *,
        fault_type: str,
        start_time_s: float,
        duration_s: float,
        target_entity: str = "UAV_01",
        snr_penalty_db: float = 18.0,
        delay_s: float = 1.0,
        seed: Optional[int] = None,
    ) -> Dict[str, Any]:
        with self._lock:
            spec = FaultSpec(
                fault_id=f"api_fault_{fault_type}_{int(round(start_time_s * 100))}",
                fault_type=FaultType(fault_type),
                start_time_s=float(start_time_s),
                duration_s=float(duration_s),
                target_entity=target_entity,
                snr_penalty_db=float(snr_penalty_db),
                delay_s=float(delay_s),
                seed=self._config.fault_seed if seed is None else int(seed),
            )
            existing = list(self._session._initial_fault_specs)
            existing.append(spec)
            self._session.configure_faults(existing, seed=seed)
            snap = self._session.get_snapshot()
            return {
                "status": "scheduled",
                "fault_spec": {
                    "fault_id": spec.fault_id,
                    "fault_type": spec.fault_type.value,
                    "start_time_s": spec.start_time_s,
                    "duration_s": spec.duration_s,
                    "target_entity": spec.target_entity,
                },
                "sequence_id": snap.sequence_id if snap else 0,
            }

    def apply_command(
        self,
        *,
        command_type: str,
        entity_id: str = "UAV_01",
        target_pos: Optional[Sequence[float]] = None,
        velocity: Optional[Sequence[float]] = None,
        acceleration: Optional[Sequence[float]] = None,
        speed_mps: Optional[float] = None,
        altitude_m: Optional[float] = None,
        smooth_turn: bool = True,
        clear_existing_queue: bool = True,
    ) -> Dict[str, Any]:
        with self._lock:
            cmd = EntityControlCommand(
                command_type=MotionCommandType(command_type),
                entity_id=entity_id,
                target_pos=tuple(float(x) for x in target_pos) if target_pos is not None else None,  # type: ignore[arg-type]
                velocity=tuple(float(x) for x in velocity) if velocity is not None else None,  # type: ignore[arg-type]
                acceleration=tuple(float(x) for x in acceleration) if acceleration is not None else None,  # type: ignore[arg-type]
                speed_mps=float(speed_mps) if speed_mps is not None else None,
                altitude_m=float(altitude_m) if altitude_m is not None else None,
                smooth_turn=bool(smooth_turn),
                clear_existing_queue=bool(clear_existing_queue),
            )
            snap = self._session.apply_command(cmd)
            out = self._build_api_summary(snap)
            out["command_history"] = [
                c.to_dict() for c in self._session._entity_controller.get_command_history(10)
            ]
            return out

    def request_verification(self, reason: str = "explicit_api") -> Dict[str, Any]:
        with self._lock:
            job = self._session.request_verification(reason=reason)
            return {
                "queued": job is not None,
                "job": job.to_dict() if job is not None else None,
            }

    def get_snapshot(self) -> Optional[TwinSnapshot]:
        with self._lock:
            return self._session.get_snapshot()

    def get_delta_payload(self, include_static_once: bool = True) -> Dict[str, Any]:
        with self._lock:
            snap = self._session.get_snapshot()
            if snap is None:
                snap = self._session.initialize()
            payload_str, size_bytes, field_bytes = self._delta_serializer.serialize_delta(
                snap, include_static_once=include_static_once, advance_watermark=True
            )
            self._last_delta_bytes = size_bytes
            self._last_field_bytes = field_bytes
            import json
            delta_obj = json.loads(payload_str)
            return {
                "delta": delta_obj,
                "payload_json": payload_str,
                "byte_size": size_bytes,
                "under_10kb_budget": size_bytes < DeltaSerializer.PAYLOAD_BUDGET_BYTES,
                "field_bytes": field_bytes,
            }

    def get_status_summary(self) -> Dict[str, Any]:
        with self._lock:
            snap = self._session.get_snapshot()
            if snap is None:
                snap = self._session.initialize()
            return self._build_api_summary(snap)

    def _build_api_summary(self, snap: TwinSnapshot) -> Dict[str, Any]:
        d = snap.to_dict()
        payload_str, size_bytes, _ = self._delta_serializer.serialize_delta(
            snap, include_static_once=False, advance_watermark=False
        )
        self._last_delta_bytes = size_bytes
        raw_geom = d.get("geometric_visibility", {})
        cands = [
            c
            for c in raw_geom.get("reflection_candidates", [])
            if c.get("valid")
        ][:8]
        return {
            "session_id": d["session_id"],
            "sequence_id": d["sequence_id"],
            "simulation_time_s": d["simulation_time_s"],
            "lifecycle_state": d["lifecycle_state"],
            "mode": d["mode"],
            "environment_version": d["environment_version"],
            "source_record_mapping": d["source_record_mapping"],
            "entity_states": d["entity_states"],
            "geometric_visibility": {
                "geometry_version": raw_geom.get("geometry_version"),
                "per_entity": raw_geom.get("per_entity", {}),
                "reflection_candidates": cands,
            },
            "link_states": d["link_states"],
            "sensing_state": d["sensing_state"],
            "fused_tracks": d["fused_tracks"],
            "predictions": d["predictions"],
            "decisions": d["decisions"],
            "fault_state": d["fault_state"],
            "verification_state": d["verification_state"],
            "event_history": d["event_history"][-10:],
            "delta_byte_size": size_bytes,
            "delta_under_10kb": size_bytes < DeltaSerializer.PAYLOAD_BUDGET_BYTES,
        }

    def shutdown(self) -> None:
        self._verification_service.shutdown(wait=False)
