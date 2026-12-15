"""Deterministic 1st-order image-source reflection kernel & multipath ghost evidence."""

from __future__ import annotations

import math
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

from network_intelligence.phase8_5.geometry.facade_model import MunichFacadeModel
from network_intelligence.phase8_5.geometry.geometry_types import (
    GhostAssociationResult,
    GhostEvidenceLabel,
    ReflectionCandidate,
    VisibilityStatus,
)
from network_intelligence.phase8_5.geometry.geometry_validation import is_valid_point3
from network_intelligence.phase8_5.geometry.visibility_kernel import GeometricVisibilityKernel

C_LIGHT_MPS = 299_792_458.0


class ReflectionKernel:
    """Computes physically valid 1st-order specular reflection candidates & ghost evidence."""

    def __init__(
        self,
        visibility_kernel: Optional[GeometricVisibilityKernel] = None,
        max_facade_range_m: float = 150.0,
        max_candidates_per_pair: int = 6,
    ) -> None:
        self.vis = visibility_kernel or GeometricVisibilityKernel()
        self.model: MunichFacadeModel = self.vis.model
        self.max_facade_range_m = float(max_facade_range_m)
        self.max_candidates_per_pair = int(max_candidates_per_pair)

    def generate_candidates(
        self,
        tx_id: str,
        tx_pos: Optional[Sequence[float]],
        rx_id: str,
        rx_pos: Optional[Sequence[float]],
        max_candidates: Optional[int] = None,
    ) -> List[ReflectionCandidate]:
        """Generate deterministic, geometry-only 1st-order facade reflection candidates."""
        if not is_valid_point3(tx_pos) or not is_valid_point3(rx_pos):
            return []
        n_f = len(self.model.facades)
        if n_f == 0:
            return []

        tx = np.asarray(tx_pos[:3], dtype=np.float64)
        rx = np.asarray(rx_pos[:3], dtype=np.float64)
        direct_len = float(np.linalg.norm(rx - tx))
        if direct_len < 1e-4:
            return []

        tx_xy = tx[:2]
        rx_xy = rx[:2]
        mid_xy = 0.5 * (tx_xy + rx_xy)

        # 1. Vectorized range & front-side culling across all facades
        dist_mid = np.linalg.norm(self.model.fac_mid - mid_xy[None, :], axis=1)
        d_tx = np.einsum("ij,ij->i", tx_xy[None, :] - self.model.fac_p0, self.model.fac_normal)
        d_rx = np.einsum("ij,ij->i", rx_xy[None, :] - self.model.fac_p0, self.model.fac_normal)

        eligible = (dist_mid <= self.max_facade_range_m) & (d_tx > 0.15) & (d_rx > 0.15)
        cand_idx = np.flatnonzero(eligible)
        if len(cand_idx) == 0:
            return []

        # 2. Vectorized image-source construction: tx_img = tx_xy - 2 * d_tx * n_out
        normals = self.model.fac_normal[cand_idx]
        p0 = self.model.fac_p0[cand_idx]
        f_dir = self.model.fac_dir[cand_idx]
        f_len = self.model.fac_len[cand_idx]
        tx_img = tx_xy[None, :] - (2.0 * d_tx[cand_idx])[:, None] * normals

        # Segment tx_img -> rx_xy intersects line (p - p0).n = 0 at u = -d(tx_img)/((rx - tx_img).n)
        # Since d(tx_img) = -d_tx and d(rx) = d_rx, u = d_tx / (d_tx + d_rx) strictly in (0, 1)
        denom = d_tx[cand_idx] + d_rx[cand_idx]
        u = d_tx[cand_idx] / np.where(denom > 1e-8, denom, 1.0)
        refl_xy = tx_img + u[:, None] * (rx_xy[None, :] - tx_img)

        # 3. Finite facade segment check s in [0.01, 0.99] and vertical height Z check
        s_edge = np.einsum("ij,ij->i", refl_xy - p0, f_dir) / np.maximum(f_len ** 2, 1e-8)
        refl_z = tx[2] + u * (rx[2] - tx[2])
        min_z = self.model.fac_min_z[cand_idx]
        max_z = self.model.fac_max_z[cand_idx]

        geom_ok = (s_edge >= 0.01) & (s_edge <= 0.99) & (refl_z >= min_z + 0.05) & (refl_z <= max_z - 0.05)
        valid_sub = np.flatnonzero(geom_ok)
        if len(valid_sub) == 0:
            return []

        # Sort geometrically shortest first so pruning is deterministic and physically meaningful
        scored: List[Tuple[float, int, np.ndarray, np.ndarray]] = []
        for sub_i in valid_sub:
            f_i = int(cand_idx[sub_i])
            r_pt = np.array([refl_xy[sub_i, 0], refl_xy[sub_i, 1], refl_z[sub_i]], dtype=np.float64)
            l1 = float(np.linalg.norm(r_pt - tx))
            l2 = float(np.linalg.norm(rx - r_pt))
            scored.append((l1 + l2, f_i, r_pt, self.model.fac_normal[f_i]))

        scored.sort(key=lambda item: (item[0], self.model.facades[item[1]].facade_id))
        cap = max_candidates if max_candidates is not None else self.max_candidates_per_pair

        out: List[ReflectionCandidate] = []
        for total_len, f_i, r_pt, n_xy in scored[: max(cap * 3, 12)]:
            facade = self.model.facades[f_i]
            nudge_pt = r_pt + np.array([0.12 * n_xy[0], 0.12 * n_xy[1], 0.0], dtype=np.float64)
            v1 = self.vis.check_visibility(tx_id, tx, facade.facade_id, nudge_pt, ignore_building_id=facade.building_id)
            v2 = self.vis.check_visibility(facade.facade_id, nudge_pt, rx_id, rx, ignore_building_id=facade.building_id)
            tx_vis = v1.status == VisibilityStatus.LOS
            rx_vis = v2.status == VisibilityStatus.LOS
            if not (tx_vis and rx_vis):
                continue

            # Grazing angle between incoming 3D ray and facade plane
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
                    geometry_version=self.model.geometry_version,
                )
            )
            if len(out) >= cap:
                break
        return out

    def assess_track_reflection_evidence(
        self,
        track_id: str,
        measured_pos: Optional[Sequence[float]],
        predicted_pos: Optional[Sequence[float]],
        tx_pos: Sequence[float],
        rx_nodes: Dict[str, Sequence[float]],
        primary_observed: bool,
        backup_observed: bool,
        track_confidence: float,
        reference_targets: Sequence[Tuple[str, Sequence[float]]] = (),
        mirror_dist_gate_m: float = 10.0,
        angle_gate_deg: float = 12.0,
    ) -> GhostAssociationResult:
        """Compare candidate track against 1st-order reflection geometry & sensor visibility.

        Never blindly rejects tracks near buildings: requires supporting geometric reflection
        consistency + corroborating evidence (single-sensor, occluded direct LoS, or low conf)
        before classifying as REFLECTION_CONSISTENT_GHOST.
        """
        pos = measured_pos if is_valid_point3(measured_pos) else predicted_pos
        if not is_valid_point3(pos) or not rx_nodes:
            return GhostAssociationResult(
                track_id=track_id,
                label=GhostEvidenceLabel.INSUFFICIENT_GEOMETRY,
                matched_candidate_id=None,
                matched_facade_id=None,
                matched_source_track_id=None,
                mirror_distance_m=None,
                angular_separation_deg=None,
                reason="Missing valid 3D position or receiver geometry.",
            )

        p_trk = np.asarray(pos[:3], dtype=np.float64)
        p_tx = np.asarray(tx_pos[:3], dtype=np.float64)

        # Check visibility from observing nodes
        vis_results: Dict[str, VisibilityResult] = {}
        for nid, npos in rx_nodes.items():
            vis_results[nid] = self.vis.check_visibility(nid, npos, track_id, p_trk)

        observing_ids = []
        if primary_observed and "gNB_primary" in rx_nodes:
            observing_ids.append("gNB_primary")
        if backup_observed and "gNB_backup" in rx_nodes:
            observing_ids.append("gNB_backup")
        if not observing_ids:
            observing_ids = list(rx_nodes.keys())

        any_obs_los = any(vis_results[nid].status == VisibilityStatus.LOS for nid in observing_ids if nid in vis_results)
        both_observed = primary_observed and backup_observed

        # Evaluate 1st-order mirror reflection loci from reference physical targets
        best_match: Optional[Tuple[float, float, ReflectionCandidate, str]] = None
        for src_id, src_pos in reference_targets:
            if src_id == track_id or not is_valid_point3(src_pos):
                continue
            p_src = np.asarray(src_pos[:3], dtype=np.float64)
            # If candidate track is close to reference target itself, don't label it a reflection of it
            if float(np.linalg.norm(p_trk - p_src)) < 8.0:
                continue

            for rx_id in observing_ids:
                if rx_id not in rx_nodes:
                    continue
                p_rx = np.asarray(rx_nodes[rx_id][:3], dtype=np.float64)
                cands = self.generate_candidates(src_id, p_src, rx_id, p_rx, max_candidates=16)
                for cand in cands:
                    r_pt = np.asarray(cand.reflection_point_m, dtype=np.float64)
                    # Apparent direction from RX to wall reflection point vs RX to candidate track
                    v_wall = r_pt - p_rx
                    v_trk = p_trk - p_rx
                    nv_w = float(np.linalg.norm(v_wall))
                    nv_t = float(np.linalg.norm(v_trk))
                    if nv_w < 1e-4 or nv_t < 1e-4:
                        continue
                    cos_ang = float(np.clip(np.dot(v_wall / nv_w, v_trk / nv_t), -1.0, 1.0))
                    ang_deg = float(np.degrees(math.acos(cos_ang)))
                    if ang_deg > angle_gate_deg:
                        continue

                    # Mirror-locus path-length consistency (monostatic or bistatic)
                    is_mono = float(np.linalg.norm(p_rx - p_tx)) < 1.0
                    if is_mono:
                        # Apparent range ~0.5 * (direct_leg + wall_bounce_leg) or image point across facade
                        facade = next((f for f in self.model.facades if f.facade_id == cand.facade_id), None)
                        if facade is None:
                            continue
                        n_xy = np.asarray(facade.normal_xy, dtype=np.float64)
                        p0_xy = np.asarray(facade.p0_xy, dtype=np.float64)
                        d_wall = float(np.dot(p_src[:2] - p0_xy, n_xy))
                        img_3d = np.array([p_src[0] - 2.0 * d_wall * n_xy[0], p_src[1] - 2.0 * d_wall * n_xy[1], p_src[2]], dtype=np.float64)
                        loc_err = float(np.linalg.norm(p_trk - img_3d))
                    else:
                        # Bistatic path length of TX -> src -> wall -> RX vs TX -> track -> RX
                        l_bounce = float(np.linalg.norm(p_src - p_tx)) + cand.path_length_m
                        l_trk = float(np.linalg.norm(p_trk - p_tx)) + nv_t
                        loc_err = abs(l_trk - l_bounce)

                    if loc_err <= mirror_dist_gate_m:
                        if best_match is None or loc_err < best_match[0]:
                            best_match = (loc_err, ang_deg, cand, src_id)

        if best_match is not None:
            loc_err, ang_deg, cand, src_id = best_match
            # Dual-sensor high-confidence LoS target is never blindly discarded -> mark ambiguous
            if both_observed and any_obs_los and track_confidence >= 0.78:
                return GhostAssociationResult(
                    track_id=track_id,
                    label=GhostEvidenceLabel.AMBIGUOUS_CANDIDATE,
                    matched_candidate_id=cand.candidate_id,
                    matched_facade_id=cand.facade_id,
                    matched_source_track_id=src_id,
                    mirror_distance_m=round(loc_err, 3),
                    angular_separation_deg=round(ang_deg, 2),
                    reason=(
                        f"Track aligns with reflection {cand.facade_id} (err={loc_err:.2f}m, ang={ang_deg:.1f}deg) "
                        f"but has dual-sensor LoS & conf={track_confidence:.2f}; retained as ambiguous."
                    ),
                )
            return GhostAssociationResult(
                track_id=track_id,
                label=GhostEvidenceLabel.REFLECTION_CONSISTENT_GHOST,
                matched_candidate_id=cand.candidate_id,
                matched_facade_id=cand.facade_id,
                matched_source_track_id=src_id,
                mirror_distance_m=round(loc_err, 3),
                angular_separation_deg=round(ang_deg, 2),
                reason=(
                    f"Consistent with 1st-order facade reflection off {cand.facade_id} from {src_id} "
                    f"(locus_err={loc_err:.2f}m, ang={ang_deg:.1f}deg, single_sensor={not both_observed})."
                ),
            )

        # No reflection match: check direct physical plausibility
        if any_obs_los or both_observed:
            return GhostAssociationResult(
                track_id=track_id,
                label=GhostEvidenceLabel.GEOMETRICALLY_PLAUSIBLE_TARGET,
                matched_candidate_id=None,
                matched_facade_id=None,
                matched_source_track_id=None,
                mirror_distance_m=None,
                angular_separation_deg=None,
                reason="No matching reflection locus; direct LoS or multi-sensor support present.",
            )

        # Single-sensor NLoS without matching reflection locus -> ambiguous (e.g. diffracted real NLoS target!)
        return GhostAssociationResult(
            track_id=track_id,
            label=GhostEvidenceLabel.AMBIGUOUS_CANDIDATE,
            matched_candidate_id=None,
            matched_facade_id=None,
            matched_source_track_id=None,
            mirror_distance_m=None,
            angular_separation_deg=None,
            reason="Observing link is NLoS without a 1st-order mirror match; retaining as ambiguous NLoS candidate.",
        )
