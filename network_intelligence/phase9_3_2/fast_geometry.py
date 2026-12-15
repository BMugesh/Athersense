"""Phase 9.3.2 Vectorized Static Geometry & Reflection Pre-Culling Engine.

Pure deterministic 3D mesh intersection over static Munich geometry. Contains ZERO
entity/truth state and preserves bit-exact outputs relative to scalar GeometricVisibilityKernel
and ReflectionKernel.
"""

from __future__ import annotations

from collections import OrderedDict
import math
from typing import Any, List, Optional, Sequence, Tuple

import numpy as np

from network_intelligence.phase8_5.geometry import (
    GeometricVisibilityKernel,
    ReflectionCandidate,
    ReflectionKernel,
    VisibilityResult,
    VisibilityStatus,
)
from network_intelligence.phase8_5.geometry.reflection_kernel import C_LIGHT_MPS


def _qpt(pt: Sequence[float], decimals: int = 3) -> Tuple[float, float, float]:
    return (round(float(pt[0]), decimals), round(float(pt[1]), decimals), round(float(pt[2]), decimals))


class AcceleratedGeometryEngine:
    """Vectorized batch AABB pre-culling + bounded LRU cache over static 3D building mesh."""

    def __init__(
        self,
        *,
        vis_kernel: GeometricVisibilityKernel,
        refl_kernel: ReflectionKernel,
        max_vis_cache: int = 512,
        max_refl_cache: int = 128,
    ) -> None:
        self.vis = vis_kernel
        self.refl = refl_kernel
        self.model = vis_kernel.model
        self.max_vis_cache = max(32, int(max_vis_cache))
        self.max_refl_cache = max(16, int(max_refl_cache))
        self._vis_cache: "OrderedDict[Tuple[Any, ...], VisibilityResult]" = OrderedDict()
        self._refl_cache: "OrderedDict[Tuple[Any, ...], List[ReflectionCandidate]]" = OrderedDict()
        self._geom_version: str = vis_kernel.geometry_version

        # Extract static component AABBs & contiguous triangle arrays once (read-only views)
        self._comp_min: Optional[np.ndarray] = None
        self._comp_max: Optional[np.ndarray] = None
        self._building_ids: Optional[np.ndarray] = None
        self._has_mesh_store: bool = False
        self._comp_slices: List[Tuple[str, str, np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]] = []
        self._refresh_aabb_refs()

    def _refresh_aabb_refs(self) -> None:
        m = self.vis.model
        self._has_mesh_store = False
        self._comp_slices = []
        if getattr(m, "mesh_store", None) is not None and m.mesh_store.num_components > 0:
            ms = m.mesh_store
            self._comp_min = ms.comp_min_xyz
            self._comp_max = ms.comp_max_xyz
            self._building_ids = ms.building_ids
            self._has_mesh_store = True
            for c_i in range(ms.num_components):
                s = int(ms.comp_tri_start[c_i])
                n_t = int(ms.comp_tri_count[c_i])
                cid = str(ms.comp_ids[c_i])
                bid = str(ms.building_ids[c_i])
                if n_t > 0:
                    v0 = ms.tri_v0[s : s + n_t]
                    e1 = ms.tri_e1[s : s + n_t]
                    e2 = ms.tri_e2[s : s + n_t]
                    self._comp_slices.append(
                        (
                            cid,
                            bid,
                            np.ascontiguousarray(v0[:, 0]),
                            np.ascontiguousarray(v0[:, 1]),
                            np.ascontiguousarray(v0[:, 2]),
                            np.ascontiguousarray(e1[:, 0]),
                            np.ascontiguousarray(e1[:, 1]),
                            np.ascontiguousarray(e1[:, 2]),
                            np.ascontiguousarray(e2[:, 0]),
                            np.ascontiguousarray(e2[:, 1]),
                            np.ascontiguousarray(e2[:, 2]),
                        )
                    )
                else:
                    empty = np.empty(0, dtype=np.float64)
                    self._comp_slices.append((cid, bid, empty, empty, empty, empty, empty, empty, empty, empty, empty))
        elif hasattr(m, "bldg_min_xyz") and len(getattr(m, "bldg_min_xyz", ())) > 0:
            self._comp_min = m.bldg_min_xyz
            self._comp_max = m.bldg_max_xyz
            self._building_ids = None

    def _intersect_mesh_fast(
        self,
        p0: np.ndarray,
        p1: np.ndarray,
        seg_len: float,
        cand_comps: np.ndarray,
        ignore_building_id: Optional[str] = None,
    ) -> Tuple[bool, Optional[str], Optional[str], Optional[float], str]:
        """Fast inline Möller-Trumbore using contiguous 1D slices & early culling (bit-exact)."""
        if seg_len < 1e-8 or len(cand_comps) == 0:
            return False, None, None, None, "NOMINAL"
        inv_len = 1.0 / seg_len
        dx = float(p1[0] - p0[0]) * inv_len
        dy = float(p1[1] - p0[1]) * inv_len
        dz = float(p1[2] - p0[2]) * inv_len
        px = float(p0[0])
        py = float(p0[1])
        pz = float(p0[2])
        t_lo = min(0.05 * inv_len, 0.01)
        t_hi = max(t_lo, 1.0 - t_lo)

        best_t = math.inf
        best_bldg: Optional[str] = None
        best_comp: Optional[str] = None
        hit_count_near = 0

        for c_i_raw in cand_comps:
            c_i = int(c_i_raw)
            cid, bid, v0x, v0y, v0z, e1x, e1y, e1z, e2x, e2y, e2z = self._comp_slices[c_i]
            if len(v0x) == 0:
                continue
            if ignore_building_id is not None and (bid == ignore_building_id or cid == ignore_building_id):
                continue

            pvec_x = dy * e2z - dz * e2y
            pvec_y = dz * e2x - dx * e2z
            pvec_z = dx * e2y - dy * e2x
            det = e1x * pvec_x + e1y * pvec_y + e1z * pvec_z
            idx1 = ((det > 1e-9) | (det < -1e-9)).nonzero()[0]
            if idx1.size == 0:
                continue

            inv_d1 = 1.0 / det[idx1]
            tv_x1 = px - v0x[idx1]
            tv_y1 = py - v0y[idx1]
            tv_z1 = pz - v0z[idx1]
            u1 = (tv_x1 * pvec_x[idx1] + tv_y1 * pvec_y[idx1] + tv_z1 * pvec_z[idx1]) * inv_d1
            idx2 = ((u1 >= -1e-6) & (u1 <= 1.0 + 1e-6)).nonzero()[0]
            if idx2.size == 0:
                continue

            sel2 = idx1[idx2]
            tv_x2 = tv_x1[idx2]
            tv_y2 = tv_y1[idx2]
            tv_z2 = tv_z1[idx2]
            e1x2 = e1x[sel2]
            e1y2 = e1y[sel2]
            e1z2 = e1z[sel2]
            inv_d2 = inv_d1[idx2]
            u2 = u1[idx2]

            qv_x = tv_y2 * e1z2 - tv_z2 * e1y2
            qv_y = tv_z2 * e1x2 - tv_x2 * e1z2
            qv_z = tv_x2 * e1y2 - tv_y2 * e1x2
            v2 = (dx * qv_x + dy * qv_y + dz * qv_z) * inv_d2
            idx3 = ((v2 >= -1e-6) & (u2 + v2 <= 1.0 + 1e-6)).nonzero()[0]
            if idx3.size == 0:
                continue

            sel3 = sel2[idx3]
            t_norm = ((e2x[sel3] * qv_x[idx3] + e2y[sel3] * qv_y[idx3] + e2z[sel3] * qv_z[idx3]) * inv_d2[idx3]) * inv_len
            idx4 = ((t_norm >= t_lo) & (t_norm <= t_hi)).nonzero()[0]
            if idx4.size == 0:
                continue

            hit_ts = np.sort(t_norm[idx4])
            t_cand = float(hit_ts[0])
            if hit_ts.size >= 2 and (float(hit_ts[-1]) - t_cand) * seg_len <= 0.25:
                hit_count_near += 1
            if t_cand < best_t:
                best_t = t_cand
                best_bldg = bid
                best_comp = cid

        if best_bldg is None:
            return False, None, None, None, "NOMINAL"
        qual = "GRAZING" if hit_count_near > 0 else "NOMINAL"
        return True, best_bldg, best_comp, float(best_t), qual

    def clear_caches(self) -> None:
        self._vis_cache.clear()
        self._refl_cache.clear()

    def _sync_version(self) -> None:
        if self.vis.geometry_version != self._geom_version:
            self.clear_caches()
            self._geom_version = self.vis.geometry_version
            self._refresh_aabb_refs()

    def check_visibility_batch(
        self,
        queries: Sequence[Tuple[str, Sequence[float], str, Sequence[float]]],
    ) -> List[VisibilityResult]:
        """Batch-evaluate N (source_id, p0, target_id, p1) segments cleanly."""
        self._sync_version()
        n_q = len(queries)
        if n_q == 0:
            return []
        out: List[Optional[VisibilityResult]] = [None] * n_q
        miss_indices: List[int] = []
        p0_list: List[np.ndarray] = []
        p1_list: List[np.ndarray] = []
        dists: List[float] = []
        keys: List[Tuple[Any, ...]] = []

        for idx, (sid, p0_raw, tid, p1_raw) in enumerate(queries):
            p0 = np.asarray(p0_raw[:3], dtype=np.float64)
            p1 = np.asarray(p1_raw[:3], dtype=np.float64)
            key = (str(sid), _qpt(p0), _qpt(p1))
            cached = self._vis_cache.get(key)
            if cached is not None:
                self._vis_cache.move_to_end(key)
                # Preserve caller target_id if different from cached label
                if cached.target_id == tid:
                    out[idx] = cached
                else:
                    out[idx] = VisibilityResult(
                        source_id=str(sid),
                        target_id=str(tid),
                        status=cached.status,
                        obstructing_building_id=cached.obstructing_building_id,
                        intersection_point_m=cached.intersection_point_m,
                        distance_to_obstruction_m=cached.distance_to_obstruction_m,
                        path_distance_m=cached.path_distance_m,
                        geometry_version=cached.geometry_version,
                        quality=cached.quality,
                        obstructing_component_id=cached.obstructing_component_id,
                        reason=cached.reason,
                    )
                continue

            d = float(np.linalg.norm(p1 - p0))
            if p0[2] < 0.0 or p1[2] < 0.0 or not math.isfinite(d) or d < 1e-6:
                res = self.vis.check_visibility(sid, p0, tid, p1)
                out[idx] = res
                continue

            miss_indices.append(idx)
            p0_list.append(p0)
            p1_list.append(p1)
            dists.append(d)
            keys.append(key)

        if not miss_indices:
            return [r for r in out if r is not None]

        if self._comp_min is None or self._comp_max is None:
            for k_i, idx in enumerate(miss_indices):
                sid, p0_raw, tid, p1_raw = queries[idx]
                res = self.vis.check_visibility(sid, p0_list[k_i], tid, p1_list[k_i])
                out[idx] = res
                self._vis_cache[keys[k_i]] = res
        else:
            p0_mat = np.asarray(p0_list, dtype=np.float64)
            p1_mat = np.asarray(p1_list, dtype=np.float64)
            seg_min = np.minimum(p0_mat, p1_mat) - 1e-4
            seg_max = np.maximum(p0_mat, p1_mat) + 1e-4
            overlap_mat = np.all(
                (self._comp_max[None, :, :] >= seg_min[:, None, :])
                & (self._comp_min[None, :, :] <= seg_max[:, None, :]),
                axis=2,
            )
            overlaps = np.any(overlap_mat, axis=1)
            ver = self._geom_version
            use_fast_mesh = self._has_mesh_store
            for k_i, idx in enumerate(miss_indices):
                sid, _, tid, _ = queries[idx]
                if not bool(overlaps[k_i]):
                    res = VisibilityResult(
                        source_id=str(sid),
                        target_id=str(tid),
                        status=VisibilityStatus.LOS,
                        obstructing_building_id=None,
                        intersection_point_m=None,
                        distance_to_obstruction_m=None,
                        path_distance_m=round(dists[k_i], 4),
                        geometry_version=ver,
                        quality="NOMINAL",
                    )
                elif use_fast_mesh:
                    p0k = p0_list[k_i]
                    p1k = p1_list[k_i]
                    dk = dists[k_i]
                    cand_comps = np.flatnonzero(overlap_mat[k_i])
                    hit, b_id, c_id, hit_t, quality = self._intersect_mesh_fast(p0k, p1k, dk, cand_comps)
                    if hit and b_id is not None and hit_t is not None:
                        hit_pt = p0k + hit_t * (p1k - p0k)
                        res = VisibilityResult(
                            source_id=str(sid),
                            target_id=str(tid),
                            status=VisibilityStatus.NLOS,
                            obstructing_building_id=b_id,
                            intersection_point_m=(round(float(hit_pt[0]), 4), round(float(hit_pt[1]), 4), round(float(hit_pt[2]), 4)),
                            distance_to_obstruction_m=round(float(hit_t * dk), 4),
                            path_distance_m=round(dk, 4),
                            geometry_version=ver,
                            quality=quality,
                            obstructing_component_id=c_id,
                            reason=f"Obstructed by {b_id} ({c_id}).",
                        )
                    else:
                        res = VisibilityResult(
                            source_id=str(sid),
                            target_id=str(tid),
                            status=VisibilityStatus.LOS,
                            obstructing_building_id=None,
                            intersection_point_m=None,
                            distance_to_obstruction_m=None,
                            path_distance_m=round(dk, 4),
                            geometry_version=ver,
                            quality="NOMINAL",
                            reason="Clear geometric line-of-sight.",
                        )
                else:
                    res = self.vis.check_visibility(sid, p0_list[k_i], tid, p1_list[k_i])
                out[idx] = res
                self._vis_cache[keys[k_i]] = res

        while len(self._vis_cache) > self.max_vis_cache:
            self._vis_cache.popitem(last=False)

        return [r for r in out]  # type: ignore[misc]

    def check_visibility_fast(
        self,
        source_id: str,
        source_pos: Sequence[float],
        target_id: str,
        target_pos: Sequence[float],
    ) -> VisibilityResult:
        """Single-query fast lookup hitting shared cache directly in O(1) before batching."""
        self._sync_version()
        key = (
            str(source_id),
            (round(float(source_pos[0]), 3), round(float(source_pos[1]), 3), round(float(source_pos[2]), 3)),
            (round(float(target_pos[0]), 3), round(float(target_pos[1]), 3), round(float(target_pos[2]), 3)),
        )
        cached = self._vis_cache.get(key)
        if cached is not None:
            if cached.target_id == target_id:
                return cached
            return VisibilityResult(
                source_id=str(source_id),
                target_id=str(target_id),
                status=cached.status,
                obstructing_building_id=cached.obstructing_building_id,
                intersection_point_m=cached.intersection_point_m,
                distance_to_obstruction_m=cached.distance_to_obstruction_m,
                path_distance_m=cached.path_distance_m,
                geometry_version=cached.geometry_version,
                quality=cached.quality,
                obstructing_component_id=cached.obstructing_component_id,
                reason=cached.reason,
            )
        return self.check_visibility_batch([(source_id, source_pos, target_id, target_pos)])[0]

    def generate_reflections_fast(
        self,
        tx_id: str,
        tx_pos: Sequence[float],
        rx_id: str,
        rx_pos: Sequence[float],
        max_candidates: int = 6,
    ) -> List[ReflectionCandidate]:
        """Vectorized-AABB-accelerated 1st-order reflection search (identical candidates & ordering)."""
        self._sync_version()
        key = (str(tx_id), _qpt(tx_pos), _qpt(rx_pos), int(max_candidates))
        cached = self._refl_cache.get(key)
        if cached is not None:
            self._refl_cache.move_to_end(key)
            return cached

        # Use vectorized AABB pre-screen on facade bounce segments before calling full triangle intersection
        m = self.refl.model
        if not hasattr(m, "fac_mid") or len(m.fac_mid) == 0:
            return []

        tx = np.asarray(tx_pos[:3], dtype=np.float64)
        rx = np.asarray(rx_pos[:3], dtype=np.float64)
        direct_len = float(np.linalg.norm(rx - tx))
        if direct_len < 1e-4:
            return []

        tx_xy = tx[:2]
        rx_xy = rx[:2]
        mid_xy = 0.5 * (tx_xy + rx_xy)
        dist_mid = np.linalg.norm(m.fac_mid - mid_xy[None, :], axis=1)
        d_tx = np.einsum("ij,ij->i", tx_xy[None, :] - m.fac_p0, m.fac_normal)
        d_rx = np.einsum("ij,ij->i", rx_xy[None, :] - m.fac_p0, m.fac_normal)
        cand_idx = np.flatnonzero((dist_mid <= self.refl.max_facade_range_m) & (d_tx > 0.15) & (d_rx > 0.15))
        if len(cand_idx) == 0:
            self._refl_cache[key] = []
            return []

        normals = m.fac_normal[cand_idx]
        p0 = m.fac_p0[cand_idx]
        f_dir = m.fac_dir[cand_idx]
        f_len = m.fac_len[cand_idx]
        tx_img = tx_xy[None, :] - (2.0 * d_tx[cand_idx])[:, None] * normals
        denom = d_tx[cand_idx] + d_rx[cand_idx]
        u = d_tx[cand_idx] / np.where(denom > 1e-8, denom, 1.0)
        refl_xy = tx_img + u[:, None] * (rx_xy[None, :] - tx_img)
        s_edge = np.einsum("ij,ij->i", refl_xy - p0, f_dir) / np.maximum(f_len ** 2, 1e-8)
        refl_z = tx[2] + u * (rx[2] - tx[2])
        min_z = m.fac_min_z[cand_idx]
        max_z = m.fac_max_z[cand_idx]
        valid_sub = np.flatnonzero((s_edge >= 0.01) & (s_edge <= 0.99) & (refl_z >= min_z + 0.05) & (refl_z <= max_z - 0.05))
        if len(valid_sub) == 0:
            self._refl_cache[key] = []
            return []

        r_pts = np.column_stack((refl_xy[valid_sub, 0], refl_xy[valid_sub, 1], refl_z[valid_sub]))
        d1_vec = r_pts - tx[None, :]
        d2_vec = rx[None, :] - r_pts
        totals = np.sqrt(np.einsum("ij,ij->i", d1_vec, d1_vec)) + np.sqrt(np.einsum("ij,ij->i", d2_vec, d2_vec))

        fac_sub = cand_idx[valid_sub]
        scored: List[Tuple[float, int, np.ndarray, np.ndarray]] = [
            (float(totals[k]), int(fac_sub[k]), r_pts[k], m.fac_normal[int(fac_sub[k])])
            for k in range(len(valid_sub))
        ]
        scored.sort(key=lambda item: (item[0], m.facades[item[1]].facade_id))
        cap = int(max_candidates)
        top_scored = scored[: max(cap * 3, 12)]

        # Vectorized AABB pre-filter across ALL top_scored tx->nudge and nudge->rx legs simultaneously!
        n_top = len(top_scored)
        top_r = np.asarray([item[2] for item in top_scored], dtype=np.float64)
        top_n = np.asarray([item[3] for item in top_scored], dtype=np.float64)
        nudge_pts = top_r.copy()
        nudge_pts[:, 0] += 0.12 * top_n[:, 0]
        nudge_pts[:, 1] += 0.12 * top_n[:, 1]
        leg1_clear = np.zeros(n_top, dtype=bool)
        leg2_clear = np.zeros(n_top, dtype=bool)
        ov1_mat = None
        ov2_mat = None
        if self._comp_min is not None and self._comp_max is not None and n_top > 0:
            s1_min = np.minimum(tx[None, :], nudge_pts) - 1e-4
            s1_max = np.maximum(tx[None, :], nudge_pts) + 1e-4
            s2_min = np.minimum(nudge_pts, rx[None, :]) - 1e-4
            s2_max = np.maximum(nudge_pts, rx[None, :]) + 1e-4
            ov1_mat = np.all((self._comp_max[None, :, :] >= s1_min[:, None, :]) & (self._comp_min[None, :, :] <= s1_max[:, None, :]), axis=2)
            ov2_mat = np.all((self._comp_max[None, :, :] >= s2_min[:, None, :]) & (self._comp_min[None, :, :] <= s2_max[:, None, :]), axis=2)
            leg1_clear = ~np.any(ov1_mat, axis=1)
            leg2_clear = ~np.any(ov2_mat, axis=1)

        out: List[ReflectionCandidate] = []
        use_fast_mesh = self._has_mesh_store and ov1_mat is not None and ov2_mat is not None
        for idx_s, (total_len, f_i, r_pt, n_xy) in enumerate(top_scored):
            facade = m.facades[f_i]
            nudge_pt = nudge_pts[idx_s]
            if leg1_clear[idx_s]:
                tx_vis = True
            elif use_fast_mesh:
                d1 = float(np.linalg.norm(nudge_pt - tx))
                hit1, _, _, _, _ = self._intersect_mesh_fast(tx, nudge_pt, d1, np.flatnonzero(ov1_mat[idx_s]), ignore_building_id=facade.building_id)
                tx_vis = not hit1
            else:
                tx_vis = self.vis.check_visibility(tx_id, tx, facade.facade_id, nudge_pt, ignore_building_id=facade.building_id).status == VisibilityStatus.LOS
            if not tx_vis:
                continue
            if leg2_clear[idx_s]:
                rx_vis = True
            elif use_fast_mesh:
                d2 = float(np.linalg.norm(rx - nudge_pt))
                hit2, _, _, _, _ = self._intersect_mesh_fast(nudge_pt, rx, d2, np.flatnonzero(ov2_mat[idx_s]), ignore_building_id=facade.building_id)
                rx_vis = not hit2
            else:
                rx_vis = self.vis.check_visibility(facade.facade_id, nudge_pt, rx_id, rx, ignore_building_id=facade.building_id).status == VisibilityStatus.LOS
            if not rx_vis:
                continue

            inc_vec = r_pt - tx
            inc_norm = max(float(np.linalg.norm(inc_vec)), 1e-8)
            n3 = np.array([n_xy[0], n_xy[1], 0.0], dtype=np.float64)
            cos_n = abs(float(np.dot(inc_vec / inc_norm, n3)))
            grazing_deg = float(np.degrees(math.asin(min(1.0, max(0.0, cos_n)))))
            excess = max(0.0, total_len - direct_len)
            out.append(
                ReflectionCandidate(
                    candidate_id=f"REFL_{tx_id}_{rx_id}_{facade.facade_id}",
                    tx_id=tx_id,
                    rx_id=rx_id,
                    facade_id=facade.facade_id,
                    building_id=facade.building_id,
                    reflection_point_m=(round(float(r_pt[0]), 4), round(float(r_pt[1]), 4), round(float(r_pt[2]), 4)),
                    path_length_m=round(total_len, 4),
                    direct_length_m=round(direct_len, 4),
                    excess_path_length_m=round(excess, 4),
                    propagation_delay_ns=round((total_len / C_LIGHT_MPS) * 1e9, 4),
                    tx_to_facade_visible=tx_vis,
                    facade_to_rx_visible=rx_vis,
                    valid=True,
                    grazing_angle_deg=round(grazing_deg, 2),
                    geometry_version=self._geom_version,
                )
            )
            if len(out) >= cap:
                break

        self._refl_cache[key] = out
        while len(self._refl_cache) > self.max_refl_cache:
            self._refl_cache.popitem(last=False)
        return out
