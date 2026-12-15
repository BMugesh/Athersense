"""Deterministic reproducible fault injector (never mutates source data)."""

from __future__ import annotations

import copy
import hashlib
from dataclasses import replace
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

from network_intelligence.phase8_5.faults.fault_models import (
    ActiveFaultState,
    FaultEvent,
    FaultSpec,
    FaultType,
)
from sensing.fusion.track_fusion import FusedTrackSnapshot


class FaultInjector:
    """Schedules deterministic fault scenarios over simulation time without wall-clock dependence."""

    def __init__(self, seed: int = 42, specs: Optional[Sequence[FaultSpec]] = None) -> None:
        self.seed = int(seed)
        self._specs: Dict[str, FaultSpec] = {}
        self._active_ids: set[str] = set()
        self._ended_ids: set[str] = set()
        if specs:
            for sp in specs:
                self.schedule(sp)

    def schedule(self, spec: FaultSpec) -> None:
        if spec.start_time_s < 0.0 or spec.duration_s < 0.0:
            raise ValueError(f"FaultSpec start_time_s and duration_s must be >= 0: {spec}")
        self._specs[spec.fault_id] = spec

    def list_specs(self) -> List[FaultSpec]:
        return sorted(self._specs.values(), key=lambda s: (s.start_time_s, s.fault_id))

    def reset(self) -> None:
        self._active_ids.clear()
        self._ended_ids.clear()

    def clear_all(self) -> None:
        self._specs.clear()
        self.reset()

    def _deterministic_jitter(self, spec: FaultSpec, sim_time_s: float) -> float:
        """Deterministic pure-function pseudo-random value in [0, 1) keyed on (seed, spec, t)."""
        key = f"{self.seed}:{spec.seed}:{spec.fault_id}:{round(float(sim_time_s), 4)}".encode("utf-8")
        digest = hashlib.sha256(key).digest()
        val = int.from_bytes(digest[:4], "big")
        return float(val / 2 ** 32)

    def step_schedule(self, sim_time_s: float) -> Tuple[ActiveFaultState, List[FaultEvent]]:
        """Advance fault state cleanly to sim_time_s and return newly emitted lifecycle events."""
        events: List[FaultEvent] = []
        active_list: List[Dict[str, Any]] = []
        affected: List[str] = []
        restored: List[str] = []

        for spec in self.list_specs():
            is_act = spec.is_active(sim_time_s)
            was_act = spec.fault_id in self._active_ids

            if is_act and not was_act:
                self._active_ids.add(spec.fault_id)
                events.append(
                    FaultEvent(
                        event_type="FAULT_STARTED",
                        fault_id=spec.fault_id,
                        fault_type=spec.fault_type.value,
                        simulation_time_s=float(sim_time_s),
                        target_entity=spec.target_entity,
                        is_simulation_fault=True,
                        message=spec.description or f"Simulated fault {spec.fault_type.value} started on {spec.target_entity}.",
                    )
                )
            elif not is_act and was_act:
                self._active_ids.discard(spec.fault_id)
                self._ended_ids.add(spec.fault_id)
                restored.append(spec.fault_id)
                events.append(
                    FaultEvent(
                        event_type="FAULT_ENDED",
                        fault_id=spec.fault_id,
                        fault_type=spec.fault_type.value,
                        simulation_time_s=float(sim_time_s),
                        target_entity=spec.target_entity,
                        is_simulation_fault=True,
                        message=f"Simulated fault {spec.fault_type.value} ended on {spec.target_entity}; normal observations restored.",
                    )
                )

            if is_act:
                d = spec.to_dict()
                d["is_simulation_fault"] = True
                active_list.append(d)
                if spec.target_entity not in affected:
                    affected.append(spec.target_entity)

        state = ActiveFaultState(
            is_simulation_fault=True,
            active_count=len(active_list),
            active_faults=tuple(active_list),
            affected_entities=tuple(affected),
            restored_recently=tuple(restored),
        )
        return state, events

    def apply_to_inputs(
        self,
        sim_time_s: float,
        beam_snrs_t: Optional[np.ndarray],
        comm_obs: Optional[Dict[str, Any]],
        comm_timestamp_s: Optional[float],
        fused_tracks: Optional[List[FusedTrackSnapshot]],
        sensing_timestamp_s: Optional[float],
    ) -> Tuple[
        Optional[np.ndarray],
        Optional[Dict[str, Any]],
        Optional[float],
        Optional[List[FusedTrackSnapshot]],
        Optional[float],
        ActiveFaultState,
        List[FaultEvent],
    ]:
        """Return non-mutating fault-perturbed copies without inventing synthetic detections."""
        fault_state, events = self.step_schedule(sim_time_s)
        snrs_out = beam_snrs_t.copy() if beam_snrs_t is not None else None
        comm_out = copy.deepcopy(comm_obs) if comm_obs is not None else None
        c_ts_out = comm_timestamp_s
        tracks_out = [replace(t) for t in fused_tracks] if fused_tracks is not None else None
        s_ts_out = sensing_timestamp_s

        for spec in self.list_specs():
            if not spec.is_active(sim_time_s):
                continue
            ft = spec.fault_type
            jit = 0.85 + 0.30 * self._deterministic_jitter(spec, sim_time_s)  # deterministic factor in [0.85, 1.15)

            if ft in (FaultType.BUILDING_BLOCKAGE, FaultType.SUDDEN_LOS_TO_NLOS):
                if snrs_out is not None and snrs_out.shape[0] > 0:
                    snrs_out[0, :] = snrs_out[0, :] - spec.snr_penalty_db * jit
                if comm_out is not None:
                    comm_out["los_available"] = False
                    if comm_out.get("primary_snr_db") is not None:
                        comm_out["primary_snr_db"] = float(comm_out["primary_snr_db"]) - spec.snr_penalty_db * jit
                    comm_out["simulated_fault_tag"] = spec.fault_id

            elif ft == FaultType.PRIMARY_GNB_LOSS:
                if snrs_out is not None and snrs_out.shape[0] > 0:
                    snrs_out[0, :] = np.nan
                if comm_out is not None:
                    comm_out["primary_snr_db"] = None
                    comm_out["primary_link_quality"] = None
                    comm_out["los_available"] = None
                    comm_out["simulated_fault_tag"] = spec.fault_id

            elif ft == FaultType.BACKUP_GNB_LOSS:
                if snrs_out is not None and snrs_out.shape[0] > 1:
                    snrs_out[1, :] = np.nan
                if comm_out is not None:
                    comm_out["backup_snr_db"] = None
                    comm_out["backup_link_quality"] = None
                    comm_out["simulated_fault_tag"] = spec.fault_id

            elif ft == FaultType.TELEMETRY_DROPOUT:
                if spec.target_entity in ("comm", "all"):
                    comm_out = None
                    c_ts_out = None
                if spec.target_entity in ("sensing", "all"):
                    tracks_out = None
                    s_ts_out = None

            elif ft == FaultType.DELAYED_TELEMETRY:
                if spec.target_entity in ("comm", "all") and c_ts_out is not None:
                    c_ts_out = float(sim_time_s) - abs(spec.delay_s)
                if spec.target_entity in ("sensing", "all") and s_ts_out is not None:
                    s_ts_out = float(sim_time_s) - abs(spec.delay_s)

            elif ft == FaultType.OUT_OF_ORDER_TELEMETRY:
                if spec.target_entity in ("comm", "all") and c_ts_out is not None:
                    c_ts_out = float(sim_time_s) + abs(spec.delay_s)
                if spec.target_entity in ("sensing", "all") and s_ts_out is not None:
                    s_ts_out = float(sim_time_s) + abs(spec.delay_s)

            elif ft == FaultType.SENSOR_CONFIDENCE_DEGRADATION:
                if tracks_out is not None:
                    new_trks = []
                    for t in tracks_out:
                        new_conf = max(0.05, float(t.confidence) * spec.conf_multiplier)
                        new_std = float(t.pos_std_m) / max(spec.conf_multiplier, 0.1)
                        new_trks.append(replace(t, confidence=round(new_conf, 4), pos_std_m=round(new_std, 3)))
                    tracks_out = new_trks

            elif ft == FaultType.LINK_QUALITY_DEGRADATION:
                if snrs_out is not None and snrs_out.shape[0] > 0:
                    idx = 1 if (spec.target_entity == "gNB_backup" and snrs_out.shape[0] > 1) else 0
                    snrs_out[idx, :] = snrs_out[idx, :] - spec.snr_penalty_db * jit
                if comm_out is not None:
                    if spec.target_entity == "gNB_backup" and comm_out.get("backup_snr_db") is not None:
                        comm_out["backup_snr_db"] = float(comm_out["backup_snr_db"]) - spec.snr_penalty_db * jit
                    elif comm_out.get("primary_snr_db") is not None:
                        comm_out["primary_snr_db"] = float(comm_out["primary_snr_db"]) - spec.snr_penalty_db * jit
                    if comm_out.get("primary_link_quality") is not None:
                        comm_out["primary_link_quality"] = round(
                            max(0.0, float(comm_out["primary_link_quality"]) * spec.link_quality_multiplier), 4
                        )
                    comm_out["simulated_fault_tag"] = spec.fault_id

            elif ft == FaultType.RECOVERY_RESTORATION:
                # Explicit restoration marker; does not alter observations beyond clearing prior tags
                pass

        return snrs_out, comm_out, c_ts_out, tracks_out, s_ts_out, fault_state, events
