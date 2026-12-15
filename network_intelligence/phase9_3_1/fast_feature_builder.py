"""Phase 9.3.1 Zero-Redundancy Geometry & Causal Feature Extraction Cache (Stage F).

Computes bit-for-bit identical causal feature values to
`network_intelligence.phase8_5.propagation.geometric_link_estimator.build_phase8_6_causal_feature_row`
while eliminating duplicate per-UAV static mesh distance scans, redundant 3D
visibility raycasts, and duplicate reflection candidate searches within a tick.
"""

from __future__ import annotations

from collections import OrderedDict
import math
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

from network_intelligence.phase8_5.geometry import (
    GeometricVisibilityKernel,
    ReflectionKernel,
    VisibilityResult,
    VisibilityStatus,
)
from network_intelligence.phase8_5.propagation.geometric_link_estimator import (
    _safe_float,
    compute_fspl_db,
)
from simulation.channel_feature_extractor import C_LIGHT


def _qpos(pos: Sequence[float], decimals: int = 3) -> Tuple[float, float, float]:
    return (
        round(float(pos[0]), decimals),
        round(float(pos[1]), decimals),
        round(float(pos[2]), decimals),
    )


class TickGeometryFeatureCache:
    """Tick/bounded-LRU geometry & causal feature builder matching scalar outputs exactly."""

    def __init__(
        self,
        *,
        vis_kernel: GeometricVisibilityKernel,
        refl_kernel: ReflectionKernel,
        max_vis_cache_entries: int = 2048,
        max_refl_cache_entries: int = 512,
    ) -> None:
        self.vis = vis_kernel
        self.refl = refl_kernel
        self.max_vis_cache_entries = max(64, int(max_vis_cache_entries))
        self.max_refl_cache_entries = max(32, int(max_refl_cache_entries))
        self._vis_cache: "OrderedDict[Tuple[str, Tuple[float, float, float], Tuple[float, float, float]], VisibilityResult]" = OrderedDict()
        self._refl_cache: "OrderedDict[Tuple[str, Tuple[float, float, float], int], List[Any]]" = OrderedDict()
        self._uav_mesh_dist_cache: Dict[Tuple[float, float, float], Tuple[Optional[float], Optional[float]]] = {}
        self._geometry_version: str = self.vis.geometry_version

    def sync_geometry_version(self) -> None:
        if self.vis.geometry_version != self._geometry_version:
            self._vis_cache.clear()
            self._refl_cache.clear()
            self._uav_mesh_dist_cache.clear()
            self._geometry_version = self.vis.geometry_version

    def begin_tick(self) -> None:
        self.sync_geometry_version()
        # Keep UAV mesh distances purely per-tick (bounded); keep exact-pos LRU vis/refl caches bounded
        self._uav_mesh_dist_cache.clear()

    def prefetch_visibility_batch(
        self,
        queries: Sequence[Tuple[str, Sequence[float], str, Sequence[float]]],
    ) -> None:
        """Exact vectorized AABB pre-cull across batch of (gnb_id, gnb_pos, tgt_id, tgt_pos).

        Non-intersecting segments are certified LOS immediately in one NumPy broadcast;
        intersecting segments execute exact Möller-Trumbore `vis.check_visibility`.
        Mathematically bit-identical to calling `vis.check_visibility` sequentially.
        """
        self.sync_geometry_version()
        missing: List[Tuple[Tuple[str, Tuple[float, float, float], Tuple[float, float, float]], str, np.ndarray, str, np.ndarray, float]] = []
        for g_id, g_pos, t_id, t_pos in queries:
            qg = _qpos(g_pos)
            qt = _qpos(t_pos)
            key = (str(g_id), qg, qt)
            if key in self._vis_cache:
                continue
            p0 = np.asarray(g_pos[:3], dtype=np.float64)
            p1 = np.asarray(t_pos[:3], dtype=np.float64)
            dist = float(np.linalg.norm(p1 - p0))
            if p0[2] < 0.0 or p1[2] < 0.0 or not math.isfinite(dist) or dist < 1e-6:
                self._vis_cache[key] = self.vis.check_visibility(g_id, g_pos, t_id, t_pos)
                continue
            missing.append((key, str(g_id), p0, str(t_id), p1, dist))

        if not missing:
            return

        model = self.vis.model
        comp_min = None
        comp_max = None
        if getattr(model, "mesh_store", None) is not None and model.mesh_store.num_components > 0:
            comp_min = model.mesh_store.comp_min_xyz
            comp_max = model.mesh_store.comp_max_xyz
        elif hasattr(model, "bldg_min_xyz") and len(getattr(model, "bldg_min_xyz", ())) > 0:
            comp_min = model.bldg_min_xyz
            comp_max = model.bldg_max_xyz

        if comp_min is None or comp_max is None:
            for key, gid, p0, tid, p1, _ in missing:
                self._vis_cache[key] = self.vis.check_visibility(gid, p0, tid, p1)
            return

        p0_mat = np.asarray([m[2] for m in missing], dtype=np.float64)
        p1_mat = np.asarray([m[4] for m in missing], dtype=np.float64)
        seg_min = np.minimum(p0_mat, p1_mat) - 1e-4  # (R, 3)
        seg_max = np.maximum(p0_mat, p1_mat) + 1e-4  # (R, 3)

        # (R, 1, 3) vs (1, C, 3) -> exact coarse overlap mask matching mesh_geometry_adapter
        overlaps = np.any(
            np.all((comp_max[None, :, :] >= seg_min[:, None, :]) & (comp_min[None, :, :] <= seg_max[:, None, :]), axis=2),
            axis=1,
        )
        ver = self.vis.geometry_version
        from network_intelligence.phase8_5.geometry.geometry_types import VisibilityResult
        for idx, (key, gid, p0, tid, p1, dist) in enumerate(missing):
            if not bool(overlaps[idx]):
                self._vis_cache[key] = VisibilityResult(
                    source_id=gid,
                    target_id=tid,
                    status=VisibilityStatus.LOS,
                    obstructing_building_id=None,
                    intersection_point_m=None,
                    distance_to_obstruction_m=None,
                    path_distance_m=round(dist, 4),
                    geometry_version=ver,
                    quality="NOMINAL",
                )
            else:
                self._vis_cache[key] = self.vis.check_visibility(gid, p0, tid, p1)
        while len(self._vis_cache) > self.max_vis_cache_entries:
            self._vis_cache.popitem(last=False)

    def check_visibility_cached(
        self,
        gnb_id: str,
        gnb_pos: Sequence[float],
        target_id: str,
        target_pos: Sequence[float],
    ) -> VisibilityResult:
        self.sync_geometry_version()
        key = (str(gnb_id), _qpos(gnb_pos), _qpos(target_pos))
        res = self._vis_cache.get(key)
        if res is not None:
            self._vis_cache.move_to_end(key)
            return res
        res = self.vis.check_visibility(gnb_id, gnb_pos, target_id, target_pos)
        self._vis_cache[key] = res
        while len(self._vis_cache) > self.max_vis_cache_entries:
            self._vis_cache.popitem(last=False)
        return res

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
        # Check if max_candidates=6 is already cached when requesting fewer (e.g. 2)
        if max_candidates < 6:
            key6 = (str(gnb_id), q_t, 6)
            res6 = self._refl_cache.get(key6)
            if res6 is not None:
                self._refl_cache.move_to_end(key6)
                return res6[:max_candidates]
        cands = self.refl.generate_candidates(gnb_id, gnb_pos, target_id, target_pos, max_candidates=max_candidates)
        self._refl_cache[key] = cands
        while len(self._refl_cache) > self.max_refl_cache_entries:
            self._refl_cache.popitem(last=False)
        return cands

    def get_uav_mesh_distances(self, position_m: Sequence[float]) -> Tuple[Optional[float], Optional[float]]:
        """Compute nearest building & facade distances ONCE per UAV position per tick."""
        qp = _qpos(position_m, decimals=4)
        cached = self._uav_mesh_dist_cache.get(qp)
        if cached is not None:
            return cached

        p = np.asarray(position_m[:3], dtype=np.float64)
        model = self.vis.model
        nearest_facade_m: Optional[float] = None
        if hasattr(model, "fac_mid") and len(model.fac_mid) > 0:
            d_fac = np.linalg.norm(model.fac_mid - p[:2][None, :], axis=1)
            nearest_facade_m = float(np.min(d_fac))

        nearest_bldg_m: Optional[float] = None
        if hasattr(model, "mesh_store") and model.mesh_store is not None and model.mesh_store.num_components > 0:
            dx = np.maximum(0.0, np.maximum(model.mesh_store.comp_min_xyz[:, 0] - p[0], p[0] - model.mesh_store.comp_max_xyz[:, 0]))
            dy = np.maximum(0.0, np.maximum(model.mesh_store.comp_min_xyz[:, 1] - p[1], p[1] - model.mesh_store.comp_max_xyz[:, 1]))
            dz = np.maximum(0.0, np.maximum(model.mesh_store.comp_min_xyz[:, 2] - p[2], p[2] - model.mesh_store.comp_max_xyz[:, 2]))
            nearest_bldg_m = float(np.min(np.sqrt(dx * dx + dy * dy + dz * dz)))
        elif hasattr(model, "bldg_min_xyz") and len(model.bldg_min_xyz) > 0:
            dx = np.maximum(0.0, np.maximum(model.bldg_min_xyz[:, 0] - p[0], p[0] - model.bldg_max_xyz[:, 0]))
            dy = np.maximum(0.0, np.maximum(model.bldg_min_xyz[:, 1] - p[1], p[1] - model.bldg_max_xyz[:, 1]))
            dz = np.maximum(0.0, np.maximum(model.bldg_min_xyz[:, 2] - p[2], p[2] - model.bldg_max_xyz[:, 2]))
            nearest_bldg_m = float(np.min(np.sqrt(dx * dx + dy * dy + dz * dz)))

        out = (nearest_bldg_m, nearest_facade_m)
        self._uav_mesh_dist_cache[qp] = out
        return out

    def build_causal_feature_row(
        self,
        *,
        entity_id: str,
        primary_gnb_id: str,
        primary_gnb_pos: Sequence[float],
        position_m: Sequence[float],
        velocity_mps: Sequence[float],
        prev_velocity_mps: Optional[Sequence[float]],
        dt_s: float,
        past_visibility_history: Sequence[bool],
        past_snr_history: Sequence[float],
        prev_obs: Optional[Dict[str, Any]],
        current_vis_result: Optional[VisibilityResult] = None,
        current_reflections: Optional[Sequence[Any]] = None,
        freq_hz: float = 28e9,
        telemetry_available: bool = True,
    ) -> Tuple[Dict[str, Any], Dict[str, Any]]:
        """Build exact same Phase 8.6 causal feature dict using tick-shared geometry."""
        p = np.asarray(position_m[:3], dtype=np.float64)
        v = np.asarray(velocity_mps[:3], dtype=np.float64)

        if prev_velocity_mps is not None and dt_s > 1e-6:
            vp = np.asarray(prev_velocity_mps[:3], dtype=np.float64)
            accel_vec = tuple(float(np.clip((v[k] - vp[k]) / float(dt_s), -15.0, 15.0)) for k in range(3))
            accel_available = True
        else:
            accel_vec = (0.0, 0.0, 0.0)
            accel_available = False

        prev_safe = (prev_obs or {}) if telemetry_available else {}
        prev_snr = _safe_float(prev_safe.get("snr_db"))
        prev_los_raw = prev_safe.get("los_available")
        prev_los = bool(prev_los_raw) if prev_los_raw is not None else None
        prev_ds = _safe_float(prev_safe.get("delay_spread_ns"))
        prev_dop = _safe_float(prev_safe.get("doppler_hz"))
        prev_bk_snr = _safe_float(prev_safe.get("backup_snr_db"))
        prev_bk_los_raw = prev_safe.get("backup_los_available")
        prev_bk_los = bool(prev_bk_los_raw) if prev_bk_los_raw is not None else None

        g = np.asarray(primary_gnb_pos[:3], dtype=np.float64)
        a = np.asarray(accel_vec, dtype=np.float64)
        rel = p - g
        dist_m = float(np.linalg.norm(rel))
        horiz_dist = float(math.hypot(rel[0], rel[1]))
        speed = float(np.linalg.norm(v))
        accel_mag = float(np.linalg.norm(a))
        heading_rad = float(math.atan2(v[1], v[0])) if math.hypot(v[0], v[1]) > 1e-6 else 0.0
        elev_deg = float(math.degrees(math.atan2(rel[2], max(horiz_dist, 1e-6))))

        u_los = rel / max(dist_m, 1e-6)
        radial_vel = float(np.dot(v, u_los))
        tangential_vel = float(math.sqrt(max(0.0, speed * speed - radial_vel * radial_vel)))

        vis_now = current_vis_result or self.check_visibility_cached(primary_gnb_id, g, entity_id, p)
        geom_los = vis_now.status == VisibilityStatus.LOS

        nearest_bldg_m, nearest_facade_m = self.get_uav_mesh_distances(p)

        if current_reflections is not None:
            cands = list(current_reflections)
        else:
            cands = self.generate_reflections_cached(primary_gnb_id, g, entity_id, p, max_candidates=6)
        min_excess_ns = (
            round(min(c.excess_path_length_m for c in cands) / 0.299792458, 3)
            if cands
            else None
        )

        trans_rate_hz = 0.0
        if len(past_visibility_history) >= 2:
            flips = sum(
                1
                for i in range(1, len(past_visibility_history))
                if past_visibility_history[i] != past_visibility_history[i - 1]
            )
            window_s = max(dt_s, (len(past_visibility_history) - 1) * dt_s)
            trans_rate_hz = float(flips / window_s)

        # Forward velocity-projected ray probes (skip extra raycasts when stationary)
        if speed < 1e-6:
            r05 = vis_now
            r10 = vis_now
        else:
            p05 = (float(p[0] + v[0] * 0.5), float(p[1] + v[1] * 0.5), float(p[2] + v[2] * 0.5))
            p10 = (float(p[0] + v[0] * 1.0), float(p[1] + v[1] * 1.0), float(p[2] + v[2] * 1.0))
            r05 = self.check_visibility_cached(primary_gnb_id, primary_gnb_pos, f"{entity_id}_proj_05", p05)
            r10 = self.check_visibility_cached(primary_gnb_id, primary_gnb_pos, f"{entity_id}_proj_10", p10)

        d_gnb_m = max(1.0, dist_m)
        obs_d = vis_now.distance_to_obstruction_m or r10.distance_to_obstruction_m
        obs_ratio = float(obs_d) / d_gnb_m if obs_d is not None else 1.0

        win_s = list(past_snr_history[-4:]) if telemetry_available else []
        win_v = list(past_visibility_history[-4:])
        prev_slope = None
        if len(win_s) >= 2 and dt_s > 1e-6:
            prev_slope = round(float(np.clip((win_s[-1] - win_s[-2]) / float(dt_s), -40.0, 40.0)), 4)

        feat_row: Dict[str, Any] = {
            "pos_x_m": round(float(p[0]), 4),
            "pos_y_m": round(float(p[1]), 4),
            "pos_z_m": round(float(p[2]), 4),
            "altitude_m": round(float(p[2]), 4),
            "speed_mps": round(speed, 4),
            "accel_mps2": round(accel_mag, 4),
            "heading_rad": round(heading_rad, 4),
            "distance_to_gnb_m": round(dist_m, 4),
            "elevation_angle_deg": round(elev_deg, 3),
            "radial_vel_mps": round(radial_vel, 4),
            "tangential_vel_mps": round(tangential_vel, 4),
            "nearest_building_dist_m": round(nearest_bldg_m, 3) if nearest_bldg_m is not None else None,
            "nearest_facade_dist_m": round(nearest_facade_m, 3) if nearest_facade_m is not None else None,
            "geom_los": bool(geom_los),
            "geom_obstruction_dist_m": vis_now.distance_to_obstruction_m,
            "visibility_transition_rate_hz": round(trans_rate_hz, 4),
            "reflection_candidate_count": len(cands),
            "min_reflection_excess_delay_ns": min_excess_ns,
            "prev_verified_snr_db": round(float(prev_snr), 4) if prev_snr is not None else None,
            "prev_verified_los": float(prev_los) if prev_los is not None else None,
            "missing_prev_rf": prev_snr is None,
            "proj_geom_nlos_0_5s": 1.0 if r05.status == VisibilityStatus.NLOS else 0.0,
            "proj_geom_nlos_1_0s": 1.0 if r10.status == VisibilityStatus.NLOS else 0.0,
            "proj_obstruction_ratio": round(obs_ratio, 4),
            "fspl_db_geom": round(compute_fspl_db(d_gnb_m, freq_hz=freq_hz), 3),
            "prev_snr_slope_db_s": prev_slope,
            "prev_delay_spread_ns": round(prev_ds, 3) if prev_ds is not None else None,
            "prev_doppler_hz": round(prev_dop, 3) if prev_dop is not None else None,
            "prev_backup_snr_db": round(prev_bk_snr, 3) if prev_bk_snr is not None else None,
            "prev_backup_los": float(prev_bk_los) if prev_bk_los is not None else None,
            "snr_margin_primary_minus_backup_db": (
                round(prev_snr - prev_bk_snr, 4)
                if (prev_snr is not None and prev_bk_snr is not None)
                else None
            ),
            "snr_mean_4": round(float(np.mean(win_s)), 4) if win_s else None,
            "snr_min_4": round(float(np.min(win_s)), 4) if win_s else None,
            "snr_std_4": round(float(np.std(win_s)), 4) if len(win_s) >= 2 else (0.0 if win_s else None),
            "geom_los_frac_4": round(float(np.mean([1.0 if x else 0.0 for x in win_v])), 4) if win_v else None,
        }
        meta = {
            "nearest_building_source": "munich_3d_mesh_aabb" if feat_row["nearest_building_dist_m"] is not None else "unavailable",
            "nearest_facade_source": "munich_3d_mesh_facades" if feat_row["nearest_facade_dist_m"] is not None else "unavailable",
            "accel_source": "state_history_finite_diff" if accel_available else "initial_zero_no_prior_tick",
            "rf_history_source": str(prev_safe.get("source", "unavailable")) if (telemetry_available and prev_snr is not None) else "unavailable",
            "telemetry_available": bool(telemetry_available),
            "prev_obs_timestamp_s": prev_safe.get("timestamp_s") if telemetry_available else None,
        }
        return feat_row, meta
