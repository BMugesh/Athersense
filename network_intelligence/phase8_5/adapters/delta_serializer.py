"""Compact < 10 KB delta serializer for DigitalTwinSession WebSocket telemetry."""

from __future__ import annotations

import json
import math
from typing import Any, Dict, List, Optional, Tuple

from network_intelligence.phase8_5.session.session_snapshot import TwinSnapshot


def _sanitize_json_safe(obj: Any) -> Any:
    if isinstance(obj, float):
        return obj if math.isfinite(obj) else None
    if isinstance(obj, dict):
        return {str(k): _sanitize_json_safe(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_sanitize_json_safe(v) for v in obj]
    return obj


def _compact_reflection(cand: Dict[str, Any]) -> Dict[str, Any]:
    excess_m = cand.get("excess_path_length_m")
    ex_ns = round(float(excess_m) / 0.299792458, 3) if excess_m is not None else None
    return {
        "id": cand.get("candidate_id"),
        "tx": cand.get("tx_id"),
        "rx": cand.get("rx_id"),
        "facade": cand.get("facade_id"),
        "pt": cand.get("reflection_point_m"),
        "len_m": cand.get("path_length_m"),
        "ex_ns": ex_ns,
        "ok": bool(cand.get("valid")),
    }


def _compact_track(trk: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "id": trk.get("track_id"),
        "st": trk.get("status"),
        "pos": trk.get("position_m"),
        "vel": trk.get("velocity_mps"),
        "unc_m": trk.get("position_uncertainty_m"),
        "conf": trk.get("track_confidence"),
        "src": trk.get("sensor_contribution"),
        "pred": trk.get("predicted_trajectory_m"),
    }


class DeltaSerializer:
    """Produces deterministic, < 10 KB WebSocket delta frames from TwinSnapshot."""

    PAYLOAD_BUDGET_BYTES = 10 * 1024  # 10,240 bytes

    def __init__(self, max_events_per_delta: int = 6) -> None:
        self._max_events = max(1, int(max_events_per_delta))
        self._last_seq_by_session: Dict[str, int] = {}
        self._last_geometry_sig: Dict[str, Any] = {}

    def reset_session(self, session_id: str) -> None:
        self._last_seq_by_session.pop(session_id, None)
        self._last_geometry_sig.pop(session_id, None)

    def build_delta_dict(
        self,
        snapshot: TwinSnapshot,
        *,
        include_static_once: bool = True,
        advance_watermark: bool = True,
    ) -> Dict[str, Any]:
        """Build a compact delta frame with explicit null semantics and sequence ID."""
        snap = snapshot.to_dict()
        sid = snap["session_id"]
        seq = int(snap["sequence_id"])
        prev_seq = self._last_seq_by_session.get(sid)
        is_keyframe = (prev_seq is None) or (seq <= prev_seq) or seq == 0

        # Extract compact geometric visibility summary (omit repeated static building lists)
        raw_geom = snap.get("geometric_visibility", {})
        per_ent_compact: Dict[str, Any] = {}
        for ent_id, gnb_map in raw_geom.get("per_entity", {}).items():
            per_ent_compact[ent_id] = {
                gid: {
                    "status": v.get("status"),
                    "bldg": v.get("obstructing_building_id"),
                    "dist_m": v.get("path_distance_m"),
                }
                for gid, v in gnb_map.items()
            }

        ref_cands = [
            _compact_reflection(c)
            for c in raw_geom.get("reflection_candidates", [])
            if c.get("valid")
        ][:8]

        # Extract only newly added events since prev_seq (bounded to max_events)
        raw_events = snap.get("event_history", [])
        if prev_seq is not None and not is_keyframe:
            delta_events = [e for e in raw_events if int(e.get("sequence_id", -1)) > prev_seq]
        else:
            delta_events = raw_events
        delta_events = delta_events[-self._max_events :]

        dec = snap.get("decisions", {}) or {}
        d_rec = dec.get("decision_record") or {}
        rec_dec = dec.get("recovery_decision") or {}
        cf_ver = dec.get("counterfactual_verification") or {}
        compact_decision = {
            "execution_mode": dec.get("execution_mode"),
            "selected_action": dec.get("selected_action"),
            "executed": dec.get("executed"),
            "rejected_unsafe_count": dec.get("rejected_unsafe_count"),
            "reason": d_rec.get("action_reason") if isinstance(d_rec, dict) else None,
            "latency_ms": d_rec.get("decision_latency_ms") if isinstance(d_rec, dict) else None,
            "recovery": (
                {
                    "state": rec_dec.get("recovery_state"),
                    "proposed": rec_dec.get("proposed_action"),
                    "selected": rec_dec.get("selected_action"),
                    "approved": rec_dec.get("safety_approved"),
                    "rolled_back": rec_dec.get("rolled_back"),
                    "rationale": rec_dec.get("rationale", [])[:2],
                    "rejections": rec_dec.get("rejections", [])[:2],
                    "outcome": cf_ver.get("outcome_label") if isinstance(cf_ver, dict) else None,
                    "attribution": cf_ver.get("failure_attribution") if isinstance(cf_ver, dict) else None,
                    "cf_gain_db": cf_ver.get("counterfactual_gain_db") if isinstance(cf_ver, dict) else None,
                }
                if isinstance(rec_dec, dict) and rec_dec
                else None
            ),
        }

        ver = snap.get("verification_state", {}) or {}
        latest_ver = ver.get("latest_result")
        compact_ver = {
            "mode": ver.get("mode"),
            "queue_depth": ver.get("queue_depth", 0),
            "active_job": ver.get("active_job"),
            "result_age_sim_s": ver.get("result_age_sim_s"),
            "latest_result": (
                {
                    "job_id": latest_ver.get("job_id"),
                    "source_sequence_id": latest_ver.get("source_sequence_id"),
                    "status": latest_ver.get("status"),
                    "primary_los": latest_ver.get("primary_los"),
                    "backup_los": latest_ver.get("backup_los"),
                    "primary_snr_db": latest_ver.get("primary_snr_db"),
                    "backup_snr_db": latest_ver.get("backup_snr_db"),
                    "visibility_agreement": latest_ver.get("visibility_agreement"),
                    "stale_discarded": latest_ver.get("stale_discarded"),
                    "execution_duration_ms": latest_ver.get("execution_duration_ms"),
                }
                if isinstance(latest_ver, dict)
                else None
            ),
        }

        pred = snap.get("predictions", {}) or {}
        delta: Dict[str, Any] = {
            "frame_kind": "keyframe" if is_keyframe else "delta",
            "session_id": sid,
            "sequence_id": seq,
            "base_sequence_id": prev_seq,
            "simulation_time_s": snap["simulation_time_s"],
            "environment_version": snap["environment_version"],
            "lifecycle_state": snap["lifecycle_state"],
            "mode": snap["mode"],
            "source_mapping": snap.get("source_record_mapping"),
            "entities": snap.get("entity_states", []),
            "geometric_visibility": {
                "geometry_version": raw_geom.get("geometry_version"),
                "per_entity": per_ent_compact,
                "reflection_candidates": ref_cands,
            },
            "link_states": snap.get("link_states"),
            "sensing_state": snap.get("sensing_state"),
            "fused_tracks": [_compact_track(t) for t in snap.get("fused_tracks", [])],
            "predictions": {
                "advisory": pred.get("advisory"),
                "geometric_estimate": pred.get("geometric_estimate"),
                "phase8_6_forecast": pred.get("phase8_6_forecast"),
            },
            "decisions": compact_decision,
            "fault_state": snap.get("fault_state"),
            "verification_state": compact_ver,
            "events": delta_events,
        }

        if include_static_once and is_keyframe:
            delta["gnb_nodes"] = snap.get("gnb_nodes", [])

        if advance_watermark:
            self._last_seq_by_session[sid] = seq
        return _sanitize_json_safe(delta)

    def serialize_delta(
        self,
        snapshot: TwinSnapshot,
        *,
        include_static_once: bool = True,
        advance_watermark: bool = True,
    ) -> Tuple[str, int, Dict[str, int]]:
        """Serialize delta frame to compact JSON and return `(json_str, bytes, field_bytes)`."""
        delta_dict = self.build_delta_dict(
            snapshot,
            include_static_once=include_static_once,
            advance_watermark=advance_watermark,
        )
        payload = json.dumps(delta_dict, separators=(",", ":"), allow_nan=False)
        size_bytes = len(payload.encode("utf-8"))
        field_bytes = {
            str(k): len(json.dumps(v, separators=(",", ":"), allow_nan=False).encode("utf-8"))
            for k, v in delta_dict.items()
        }
        return payload, size_bytes, field_bytes
