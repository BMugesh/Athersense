"""Phase 9.3.2 Accelerated GNSS/IMU Telemetry & Batched Observation Validation (Stage C).

Preserves identical UavSensorObservation semantics, noise distributions, missing-velocity
rules (never fabricating velocity), and stale/duplicate/NaN/OOO validation while
eliminating redundant per-pair visibility scans and scalar validation loops.
"""

from __future__ import annotations

from collections import deque
import math
from typing import Any, Deque, Dict, List, Optional, Sequence, Set, Tuple

import numpy as np

from network_intelligence.phase8_5.geometry import GeometricVisibilityKernel, ReflectionKernel, VisibilityStatus
from network_intelligence.phase9_2.observation_schema import (
    ObservationProvenance,
    ObservationValidationResult,
    SensorObservationType,
    UavSensorObservation,
    compute_calibrated_observation_confidence,
    validate_observation,
)
from network_intelligence.phase9_2.sensor_to_track import SensorToTrackPipeline, TrackObservationBatch
from network_intelligence.phase9_3_2.fast_geometry import AcceleratedGeometryEngine


def batch_validate_observations(
    observations: Sequence[UavSensorObservation],
    *,
    current_time_s: float,
    max_staleness_s: float = 1.5,
    max_future_skew_s: float = 0.05,
    seen_obs_ids: Set[str],
    last_source_timestamp_s: Optional[Dict[str, float]] = None,
    last_source_ts: Optional[Dict[str, float]] = None,
    max_plausible_speed_mps: float = 80.0,
) -> List[ObservationValidationResult]:
    """Fast-path batched validation matching `validate_observation` intra-batch semantics 100%."""
    ts_map = last_source_ts if last_source_ts is not None else (last_source_timestamp_s or {})
    local_seen = set(seen_obs_ids)
    local_last_ts = dict(ts_map)
    cur_t = float(current_time_s)
    if not math.isfinite(cur_t):
        out_inv: List[ObservationValidationResult] = []
        for o in observations:
            r = validate_observation(
                o,
                current_time_s=current_time_s,
                max_staleness_s=max_staleness_s,
                max_future_skew_s=max_future_skew_s,
                seen_obs_ids=local_seen,
                last_source_timestamp_s=local_last_ts.get(o.source_id),
                max_plausible_speed_mps=max_plausible_speed_mps,
            )
            if r.valid:
                local_seen.add(o.observation_id)
                lt = local_last_ts.get(o.source_id)
                if lt is None or o.timestamp_s > lt:
                    local_last_ts[o.source_id] = float(o.timestamp_s)
            out_inv.append(r)
        return out_inv

    # Single-pass fast checks avoiding extra helper function dispatch overhead on clean batches
    results: List[ObservationValidationResult] = []
    max_spd_sq = float(max_plausible_speed_mps) ** 2
    max_age = float(max_staleness_s)
    max_fut = float(max_future_skew_s)

    for obs in observations:
        if not obs.valid:
            results.append(ObservationValidationResult(False, obs.invalid_reason or "marked_invalid_at_source", is_malformed=True))
            continue
        if not obs.source_id or not obs.observation_id:
            results.append(ObservationValidationResult(False, "missing_identifier", is_malformed=True))
            continue
        ts = float(obs.timestamp_s)
        if not math.isfinite(ts):
            results.append(ObservationValidationResult(False, "non_finite_timestamp", is_malformed=True))
            continue
        p = obs.estimated_position_m
        if p is None or len(p) < 3:
            results.append(ObservationValidationResult(False, "missing_or_non_finite_position", is_malformed=True))
            continue
        px, py, pz = p[0], p[1], p[2]
        if px is None or py is None or pz is None:
            results.append(ObservationValidationResult(False, "missing_or_non_finite_position", is_malformed=True))
            continue
        fpx, fpy, fpz = float(px), float(py), float(pz)
        if not (math.isfinite(fpx) and math.isfinite(fpy) and math.isfinite(fpz)):
            results.append(ObservationValidationResult(False, "missing_or_non_finite_position", is_malformed=True))
            continue
        if abs(fpx) > 5000.0 or abs(fpy) > 5000.0 or fpz < -5.0 or fpz > 1500.0:
            results.append(ObservationValidationResult(False, "implausible_position_bounds", is_malformed=True))
            continue

        ps = obs.position_std_m
        if ps is None or len(ps) < 3 or ps[0] is None or ps[1] is None or ps[2] is None:
            results.append(ObservationValidationResult(False, "missing_or_invalid_position_std", is_malformed=True))
            continue
        s0, s1, s2 = float(ps[0]), float(ps[1]), float(ps[2])
        if not (math.isfinite(s0) and s0 > 0.0 and math.isfinite(s1) and s1 > 0.0 and math.isfinite(s2) and s2 > 0.0):
            results.append(ObservationValidationResult(False, "missing_or_invalid_position_std", is_malformed=True))
            continue

        v = obs.estimated_velocity_mps
        if v is not None:
            if len(v) < 3 or v[0] is None or v[1] is None or v[2] is None:
                results.append(ObservationValidationResult(False, "non_finite_velocity", is_malformed=True))
                continue
            vx, vy, vz = float(v[0]), float(v[1]), float(v[2])
            if not (math.isfinite(vx) and math.isfinite(vy) and math.isfinite(vz)):
                results.append(ObservationValidationResult(False, "non_finite_velocity", is_malformed=True))
                continue
            if (vx * vx + vy * vy + vz * vz) > max_spd_sq:
                results.append(ObservationValidationResult(False, "implausible_velocity_magnitude", is_malformed=True))
                continue
            vs = obs.velocity_std_mps
            if vs is not None:
                if len(vs) < 3 or vs[0] is None or vs[1] is None or vs[2] is None:
                    results.append(ObservationValidationResult(False, "invalid_velocity_std", is_malformed=True))
                    continue
                if not (math.isfinite(float(vs[0])) and float(vs[0]) > 0.0 and math.isfinite(float(vs[1])) and float(vs[1]) > 0.0 and math.isfinite(float(vs[2])) and float(vs[2]) > 0.0):
                    results.append(ObservationValidationResult(False, "invalid_velocity_std", is_malformed=True))
                    continue

        if obs.snr_db is not None and (not math.isfinite(float(obs.snr_db)) or abs(float(obs.snr_db)) > 120.0):
            results.append(ObservationValidationResult(False, "invalid_snr_db", is_malformed=True))
            continue
        if obs.confidence is not None and (not math.isfinite(float(obs.confidence)) or float(obs.confidence) < 0.0 or float(obs.confidence) > 1.0):
            results.append(ObservationValidationResult(False, "invalid_confidence_range", is_malformed=True))
            continue
        if obs.observation_id in local_seen:
            results.append(ObservationValidationResult(False, "duplicate_observation_id", is_duplicate=True))
            continue
        if ts > cur_t + max_fut:
            results.append(ObservationValidationResult(False, "future_observation_timestamp", is_out_of_order=True))
            continue
        if (cur_t - ts) > max_age:
            results.append(ObservationValidationResult(False, "stale_observation", is_stale=True))
            continue

        last_ts = local_last_ts.get(obs.source_id)
        is_ooo = last_ts is not None and ts < float(last_ts) - 1e-6
        local_seen.add(obs.observation_id)
        if last_ts is None or ts > last_ts:
            local_last_ts[obs.source_id] = ts
        results.append(ObservationValidationResult(True, "out_of_order_within_window" if is_ooo else None, is_out_of_order=is_ooo))
    return results


class AcceleratedGnssImuPipeline(SensorToTrackPipeline):
    """Vectorized GNSS/IMU telemetry generator & O(1)-LRU bounded ingest_batch pipeline."""

    def __init__(
        self,
        *,
        vis_kernel: Optional[GeometricVisibilityKernel] = None,
        refl_kernel: Optional[ReflectionKernel] = None,
        geom_engine: Optional[AcceleratedGeometryEngine] = None,
        max_staleness_s: float = 1.5,
        max_future_skew_s: float = 0.05,
        max_seen_cache: int = 1024,
    ) -> None:
        super().__init__(
            max_staleness_s=max_staleness_s,
            max_future_skew_s=max_future_skew_s,
            max_seen_cache=max_seen_cache,
        )
        self.vis = vis_kernel or GeometricVisibilityKernel()
        self.refl = refl_kernel or ReflectionKernel(self.vis)
        self.geom = geom_engine or AcceleratedGeometryEngine(vis_kernel=self.vis, refl_kernel=self.refl)
        self._seen_deque: Deque[str] = deque(maxlen=self.max_seen_cache)

    def reset(self) -> None:
        self._seen_ids.clear()
        self._seen_order.clear()
        self._seen_deque.clear()
        self._last_source_ts.clear()

    def generate_uav_onboard_observations(
        self,
        *,
        timestamp_s: float,
        uav_states: Sequence[Dict[str, Any]],
        vis_kernel: Optional[GeometricVisibilityKernel] = None,
        gnbs: Sequence[Dict[str, Any]] = (),
        rng: Optional[np.random.Generator] = None,
        pos_noise_std_m: float = 0.85,
        vel_noise_std_mps: Optional[float] = 0.45,
        dropout_uav_ids: Optional[Set[str]] = None,
        observation_seq: int = 0,
    ) -> List[UavSensorObservation]:
        """Vectorized noisy UAV GNSS/IMU + batched LoS availability generation."""
        r = rng if rng is not None else np.random.default_rng(9200 + int(observation_seq))
        dropouts = dropout_uav_ids or set()
        out_slots: List[Optional[UavSensorObservation]] = [None] * len(uav_states)

        active_items: List[Tuple[int, str, Tuple[float, float, float], Optional[Tuple[float, float, float]], Tuple[float, float, float], Optional[Tuple[float, float, float]]]] = []
        p_std = (float(pos_noise_std_m), float(pos_noise_std_m), float(pos_noise_std_m) * 1.25)
        v_std: Optional[Tuple[float, float, float]] = (
            (float(vel_noise_std_mps), float(vel_noise_std_mps), float(vel_noise_std_mps))
            if vel_noise_std_mps is not None
            else None
        )
        ts_round = round(float(timestamp_s), 3)
        seq_i = int(observation_seq)

        # Draw noise cleanly in one pass for active UAVs
        for idx, uav in enumerate(uav_states):
            uid = str(uav["entity_id"])
            if uid in dropouts or not bool(uav.get("onboard_sensor_active", True)):
                out_slots[idx] = UavSensorObservation(
                    source_id=uid,
                    source_role="uav",
                    observation_id=f"uavobs_{uid}_{seq_i}",
                    timestamp_s=float(timestamp_s),
                    obs_type=SensorObservationType.GNSS_IMU,
                    subject_uav_id=uid,
                    valid=False,
                    invalid_reason="uav_onboard_sensor_dropout",
                    provenance=ObservationProvenance.UNAVAILABLE,
                )
                continue

            p_true = np.asarray(uav["position"][:3], dtype=np.float64)
            v_true = np.asarray(uav.get("velocity", (0.0, 0.0, 0.0))[:3], dtype=np.float64)
            p_meas = p_true + r.normal(0.0, pos_noise_std_m, size=3)
            p_meas[2] = max(2.0, float(p_meas[2]))
            p_tup = (round(float(p_meas[0]), 3), round(float(p_meas[1]), 3), round(float(p_meas[2]), 3))

            if vel_noise_std_mps is not None:
                vm = v_true + r.normal(0.0, vel_noise_std_mps, size=3)
                v_tup: Optional[Tuple[float, float, float]] = (round(float(vm[0]), 3), round(float(vm[1]), 3), round(float(vm[2]), 3))
            else:
                v_tup = None
            active_items.append((idx, uid, p_tup, v_tup, p_std, v_std))

        # Short-circuit gNB-round batch visibility: stop testing gNBs once LoS is confirmed!
        active_gnbs = [g for g in gnbs if str(g.get("health", "ACTIVE")) != "OUTAGE"]
        vis_map: Dict[int, Optional[bool]] = {item[0]: (False if not active_gnbs else None) for item in active_items}
        if active_items and active_gnbs and (vis_kernel is not None or self.geom is not None):
            geom_to_use = self.geom if (vis_kernel is None or vis_kernel is self.vis) else AcceleratedGeometryEngine(vis_kernel=vis_kernel, refl_kernel=ReflectionKernel(vis_kernel))
            remaining = list(active_items)
            for g in active_gnbs:
                if not remaining:
                    break
                gid = str(g["gnb_id"])
                gpos = g["position"]
                queries = [(gid, gpos, f"obs_{item[1]}_{gid}", item[2]) for item in remaining]
                v_res = geom_to_use.check_visibility_batch(queries)
                next_rem = []
                for item, vr in zip(remaining, v_res):
                    if vr.status == VisibilityStatus.LOS:
                        vis_map[item[0]] = True
                    else:
                        vis_map[item[0]] = False
                        next_rem.append(item)
                remaining = next_rem

        for idx, uid, p_tup, v_tup, ps, vs in active_items:
            los_any = vis_map[idx]
            conf = compute_calibrated_observation_confidence(
                position_std_m=ps,
                snr_db=None,
                has_velocity=v_tup is not None,
                los_visible=los_any,
            )
            out_slots[idx] = UavSensorObservation(
                source_id=uid,
                source_role="uav",
                observation_id=f"uavobs_{uid}_{seq_i}_{ts_round}",
                timestamp_s=float(timestamp_s),
                obs_type=SensorObservationType.GNSS_IMU,
                subject_uav_id=uid,
                estimated_position_m=p_tup,
                estimated_velocity_mps=v_tup,
                position_std_m=ps,
                velocity_std_mps=vs,
                snr_db=None,
                los_visible=los_any,
                confidence=conf,
                provenance=ObservationProvenance.ONBOARD_TELEMETRY_ESTIMATE,
                valid=True,
            )
        return [o for o in out_slots if o is not None]

    def ingest_batch(
        self,
        observations: Sequence[UavSensorObservation],
        *,
        current_time_s: float,
    ) -> TrackObservationBatch:
        """O(1)-bounded batched observation validation & chronological sorting."""
        batch = TrackObservationBatch(timestamp_s=float(current_time_s))
        val_results = batch_validate_observations(
            observations,
            current_time_s=current_time_s,
            max_staleness_s=self.max_staleness_s,
            max_future_skew_s=self.max_future_skew_s,
            seen_obs_ids=self._seen_ids,
            last_source_ts=self._last_source_ts,
        )
        for obs, res in zip(observations, val_results):
            if not res.valid:
                batch.rejected.append((obs, res))
                if res.is_stale:
                    batch.stale_count += 1
                elif res.is_duplicate:
                    batch.duplicate_count += 1
                elif res.is_out_of_order:
                    batch.out_of_order_count += 1
                elif res.is_malformed:
                    batch.malformed_count += 1
                continue

            if res.is_out_of_order:
                batch.out_of_order_count += 1
            batch.accepted.append(obs)
            if len(self._seen_deque) >= self.max_seen_cache:
                evicted = self._seen_deque.popleft()
                self._seen_ids.discard(evicted)
            self._seen_deque.append(obs.observation_id)
            self._seen_ids.add(obs.observation_id)
            last_ts = self._last_source_ts.get(obs.source_id)
            if last_ts is None or obs.timestamp_s > last_ts:
                self._last_source_ts[obs.source_id] = float(obs.timestamp_s)

        batch.accepted.sort(key=lambda o: (float(o.timestamp_s), o.source_id, o.observation_id))
        return batch
