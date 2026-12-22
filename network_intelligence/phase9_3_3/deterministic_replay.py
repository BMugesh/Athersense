"""Phase 9.3.3 Operational Event Recording, Versioned Checkpointing & Deterministic Replay (Stage F).

Captures strictly operational inputs/decisions (ZERO simulator ground truth)
and verifies reproducible execution within explicit floating-point tolerances.
"""

from __future__ import annotations

from collections import deque
from dataclasses import asdict, dataclass, field
import hashlib
import json
import math
from typing import Any, Deque, Dict, List, Optional, Sequence, Tuple

import numpy as np

from controller.beam_manager import BeamCodebook
from network_intelligence.phase8_5.geometry import GeometricVisibilityKernel, ReflectionKernel
from network_intelligence.phase8_6.predictive_models import CausalPropagationPredictor
from network_intelligence.phase9_2.cooperative_coordinator import _assert_no_truth_leakage
from network_intelligence.phase9_2.observation_schema import (
    ObservationProvenance,
    SensorObservationType,
    UavSensorObservation,
)
from network_intelligence.phase9_3_1.accelerated_orchestrator import AcceleratedPhase93Orchestrator
from network_intelligence.phase9_3_2.fast_fusion import AcceleratedCooperativeFusionEngine
from network_intelligence.phase9_3_2.telemetry_accel import AcceleratedGnssImuPipeline

CHECKPOINT_SCHEMA_VERSION = "9.3.3-ckpt-v1"


def _serialize_obs(obs: UavSensorObservation) -> Dict[str, Any]:
    return {
        "source_id": obs.source_id,
        "source_role": obs.source_role,
        "observation_id": obs.observation_id,
        "timestamp_s": float(obs.timestamp_s),
        "obs_type": obs.obs_type.value,
        "subject_uav_id": obs.subject_uav_id,
        "estimated_position_m": list(obs.estimated_position_m) if obs.estimated_position_m is not None else None,
        "estimated_velocity_mps": list(obs.estimated_velocity_mps) if obs.estimated_velocity_mps is not None else None,
        "position_std_m": list(obs.position_std_m) if obs.position_std_m is not None else None,
        "velocity_std_mps": list(obs.velocity_std_mps) if obs.velocity_std_mps is not None else None,
        "snr_db": obs.snr_db,
        "los_visible": obs.los_visible,
        "confidence": obs.confidence,
        "provenance": obs.provenance.value,
        "valid": bool(obs.valid),
        "invalid_reason": obs.invalid_reason,
    }


def _deserialize_obs(d: Dict[str, Any]) -> UavSensorObservation:
    pos = d.get("estimated_position_m")
    vel = d.get("estimated_velocity_mps")
    ps = d.get("position_std_m")
    vs = d.get("velocity_std_mps")
    return UavSensorObservation(
        source_id=str(d["source_id"]),
        source_role=str(d["source_role"]),
        observation_id=str(d["observation_id"]),
        timestamp_s=float(d["timestamp_s"]),
        obs_type=SensorObservationType(d["obs_type"]),
        subject_uav_id=d.get("subject_uav_id"),
        estimated_position_m=tuple(float(x) for x in pos) if pos is not None else None,  # type: ignore[arg-type]
        estimated_velocity_mps=tuple(float(x) for x in vel) if vel is not None else None,  # type: ignore[arg-type]
        position_std_m=tuple(float(x) for x in ps) if ps is not None else None,  # type: ignore[arg-type]
        velocity_std_mps=tuple(float(x) for x in vs) if vs is not None else None,  # type: ignore[arg-type]
        snr_db=float(d["snr_db"]) if d.get("snr_db") is not None else None,
        los_visible=d.get("los_visible"),
        confidence=float(d["confidence"]) if d.get("confidence") is not None else None,
        provenance=ObservationProvenance(d["provenance"]),
        valid=bool(d.get("valid", True)),
        invalid_reason=d.get("invalid_reason"),
    )


@dataclass(frozen=True)
class VersionedSessionCheckpoint:
    schema_version: str
    session_id: str
    sequence_id: int
    sim_time_s: float
    lifecycle_state: str
    registered_uav_ids: Tuple[str, ...]
    gnb_configs: Tuple[Dict[str, Any], ...]
    track_count: int
    active_fault_ids: Tuple[str, ...]
    payload_sha256: str

    @classmethod
    def create(
        cls,
        *,
        session_id: str,
        sequence_id: int,
        sim_time_s: float,
        lifecycle_state: str,
        registered_uav_ids: Sequence[str],
        gnb_configs: Sequence[Dict[str, Any]],
        track_count: int,
        active_fault_ids: Sequence[str] = (),
    ) -> "VersionedSessionCheckpoint":
        body = {
            "schema_version": CHECKPOINT_SCHEMA_VERSION,
            "session_id": str(session_id),
            "sequence_id": int(sequence_id),
            "sim_time_s": round(float(sim_time_s), 6),
            "lifecycle_state": str(lifecycle_state),
            "registered_uav_ids": [str(u) for u in registered_uav_ids],
            "gnb_configs": [dict(g) for g in gnb_configs],
            "track_count": int(track_count),
            "active_fault_ids": [str(f) for f in active_fault_ids],
        }
        _assert_no_truth_leakage(body, "checkpoint")
        digest = hashlib.sha256(json.dumps(body, sort_keys=True).encode("utf-8")).hexdigest()
        return cls(
            schema_version=CHECKPOINT_SCHEMA_VERSION,
            session_id=body["session_id"],
            sequence_id=body["sequence_id"],
            sim_time_s=body["sim_time_s"],
            lifecycle_state=body["lifecycle_state"],
            registered_uav_ids=tuple(body["registered_uav_ids"]),
            gnb_configs=tuple(body["gnb_configs"]),
            track_count=body["track_count"],
            active_fault_ids=tuple(body["active_fault_ids"]),
            payload_sha256=digest,
        )

    def validate(self) -> None:
        if self.schema_version != CHECKPOINT_SCHEMA_VERSION:
            raise ValueError(f"Unsupported checkpoint schema: {self.schema_version}")
        if self.sequence_id < 0 or not math.isfinite(self.sim_time_s) or self.sim_time_s < 0.0:
            raise ValueError("Invalid checkpoint clock metadata.")
        body = {
            "schema_version": self.schema_version,
            "session_id": self.session_id,
            "sequence_id": self.sequence_id,
            "sim_time_s": round(float(self.sim_time_s), 6),
            "lifecycle_state": self.lifecycle_state,
            "registered_uav_ids": list(self.registered_uav_ids),
            "gnb_configs": [dict(g) for g in self.gnb_configs],
            "track_count": int(self.track_count),
            "active_fault_ids": list(self.active_fault_ids),
        }
        _assert_no_truth_leakage(body, "checkpoint_validate")
        expected = hashlib.sha256(json.dumps(body, sort_keys=True).encode("utf-8")).hexdigest()
        if expected != self.payload_sha256:
            raise ValueError("Checkpoint checksum verification failed (corrupted payload).")

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class OperationalTickRecord:
    tick: int
    timestamp_s: float
    dt_s: float
    gnb_configs: List[Dict[str, Any]]
    raw_observations: List[Dict[str, Any]]
    track_positions: Dict[str, List[float]]
    allocations: Dict[str, Tuple[str, int, str]]  # uav_id -> (gnb, beam, approved_action)
    safety_approved: Dict[str, bool]
    commit_status: str
    snapshot_version: int
    fault_ids: List[str] = field(default_factory=list)
    counterfactual_gains: List[Optional[float]] = field(default_factory=list)


class OperationalReplayRecorder:
    """Bounded operational-only recorder (zero ground truth stored)."""

    def __init__(
        self,
        *,
        session_id: str,
        seed: int,
        registered_uav_ids: Sequence[str],
        max_records: int = 2048,
    ) -> None:
        self.session_id = str(session_id)
        self.seed = int(seed)
        self.registered_uav_ids = [str(u) for u in registered_uav_ids]
        self.records: Deque[OperationalTickRecord] = deque(maxlen=max(32, int(max_records)))

    def record_tick(
        self,
        *,
        tick: int,
        timestamp_s: float,
        dt_s: float,
        gnb_configs: Sequence[Dict[str, Any]],
        observations: Sequence[UavSensorObservation],
        tracks: Sequence[Any],
        decision: Any,
        commit_status: str,
        snapshot_version: int,
        fault_ids: Sequence[str] = (),
    ) -> None:
        g_clean = [dict(g) for g in gnb_configs]
        _assert_no_truth_leakage(g_clean, "replay_gnb_configs")
        trk_pos = {
            str(t.track_id): [float(x) for x in t.estimated_position_m]
            for t in tracks
        }
        allocs = {
            str(a.uav_id): (str(a.serving_gnb_id), int(a.serving_beam_idx), str(a.approved_action))
            for a in decision.actions
        }
        s_ok = {str(a.uav_id): bool(a.safety_approved) for a in decision.actions}
        cf_g = [getattr(c, "counterfactual_gain_db", None) for c in getattr(decision, "counterfactual_results", ())]
        self.records.append(
            OperationalTickRecord(
                tick=int(tick),
                timestamp_s=float(timestamp_s),
                dt_s=float(dt_s),
                gnb_configs=g_clean,
                raw_observations=[_serialize_obs(o) for o in observations],
                track_positions=trk_pos,
                allocations=allocs,
                safety_approved=s_ok,
                commit_status=str(commit_status),
                snapshot_version=int(snapshot_version),
                fault_ids=[str(f) for f in fault_ids],
                counterfactual_gains=cf_g,
            )
        )


@dataclass(frozen=True)
class ReplayVerificationSummary:
    ticks_replayed: int
    exact_allocation_matches: int
    exact_safety_matches: int
    exact_commit_matches: int
    max_track_pos_diff_m: float
    reproducible: bool
    note: str

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class DeterministicReplayRunner:
    """Replays recorded operational observations & network states through isolated fusion/orchestrator."""

    def __init__(
        self,
        *,
        vis_kernel: Optional[GeometricVisibilityKernel] = None,
        refl_kernel: Optional[ReflectionKernel] = None,
        codebook: Optional[BeamCodebook] = None,
        predictor: Optional[CausalPropagationPredictor] = None,
    ) -> None:
        self.vis = vis_kernel or GeometricVisibilityKernel()
        self.refl = refl_kernel or ReflectionKernel(self.vis)
        self.codebook = codebook or BeamCodebook()
        self.predictor = predictor or CausalPropagationPredictor()

    def replay_and_verify(
        self,
        recorder: OperationalReplayRecorder,
        *,
        checkpoint: Optional[VersionedSessionCheckpoint] = None,
        pos_tol_m: float = 1e-3,
    ) -> ReplayVerificationSummary:
        if checkpoint is not None:
            checkpoint.validate()

        records = list(recorder.records)
        if not records:
            return ReplayVerificationSummary(0, 0, 0, 0, 0.0, True, "empty_recording")

        init_gnbs = records[0].gnb_configs
        sensor_positions = {str(g["gnb_id"]): tuple(float(x) for x in g["position"]) for g in init_gnbs}
        pipe = AcceleratedGnssImuPipeline(vis_kernel=self.vis, refl_kernel=self.refl)
        fusion = AcceleratedCooperativeFusionEngine(vis_kernel=self.vis, refl_kernel=self.refl)
        orch = AcceleratedPhase93Orchestrator(
            gnb_configs=init_gnbs,
            vis_kernel=self.vis,
            refl_kernel=self.refl,
            codebook=self.codebook,
            predictor=self.predictor,
        )

        alloc_ok = 0
        safety_ok = 0
        commit_ok = 0
        max_pos_diff = 0.0
        prev_gnb_health: Optional[List[Tuple[str, Any, Any]]] = None

        for rec in records:
            cur_health = [(str(g["gnb_id"]), g.get("health"), g.get("available")) for g in rec.gnb_configs]
            if prev_gnb_health is not None and cur_health != prev_gnb_health:
                orch.bump_state_version()
            prev_gnb_health = cur_health

            obs_objs = [_deserialize_obs(d) for d in rec.raw_observations]
            batch = pipe.ingest_batch(obs_objs, current_time_s=rec.timestamp_s)
            fus_res = fusion.step(
                timestamp_s=rec.timestamp_s,
                observations=batch.accepted,
                sensor_positions=sensor_positions,
            )
            rep_tracks = fus_res["tracks"]
            for t in rep_tracks:
                if t.track_id in rec.track_positions:
                    p_ref = np.asarray(rec.track_positions[t.track_id], dtype=np.float64)
                    p_rep = np.asarray(t.estimated_position_m, dtype=np.float64)
                    max_pos_diff = max(max_pos_diff, float(np.linalg.norm(p_rep - p_ref)))

            dec, _, _, c_status = orch.step(
                timestamp_s=rec.timestamp_s,
                dt_s=rec.dt_s,
                registered_uav_ids=recorder.registered_uav_ids,
                fused_tracks=rep_tracks,
                gnb_configs=rec.gnb_configs,
                recent_uav_observations=batch.accepted,
                enable_ml=True,
                commit_to_simulation=True,
            )
            rep_alloc = {
                str(a.uav_id): (str(a.serving_gnb_id), int(a.serving_beam_idx), str(a.approved_action))
                for a in dec.actions
            }
            rep_safe = {str(a.uav_id): bool(a.safety_approved) for a in dec.actions}
            if rep_alloc == rec.allocations:
                alloc_ok += 1
            if rep_safe == rec.safety_approved:
                safety_ok += 1
            if c_status == rec.commit_status:
                commit_ok += 1

        n_t = len(records)
        repro = (alloc_ok == n_t) and (safety_ok == n_t) and (commit_ok == n_t) and (max_pos_diff <= pos_tol_m)
        return ReplayVerificationSummary(
            ticks_replayed=n_t,
            exact_allocation_matches=alloc_ok,
            exact_safety_matches=safety_ok,
            exact_commit_matches=commit_ok,
            max_track_pos_diff_m=round(max_pos_diff, 6),
            reproducible=repro,
            note="operational_replay_without_ground_truth",
        )
