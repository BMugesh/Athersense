"""Deterministic 3D line-of-sight visibility kernel decoupled from Sionna."""

from __future__ import annotations

import math
from typing import Dict, List, Optional, Sequence

import numpy as np

from network_intelligence.phase8_5.geometry.facade_model import MunichFacadeModel
from network_intelligence.phase8_5.geometry.geometry_types import (
    VisibilityResult,
    VisibilityStatus,
)
from network_intelligence.phase8_5.geometry.geometry_validation import is_valid_point3
from network_intelligence.phase8_5.geometry.multi_prism_model import (
    DEFAULT_REFINED_MESH_NPZ,
    MultiPrismBuildingModel,
)
from network_intelligence.phase8_5.geometry.ray_geometry import intersect_segment_prisms


class GeometricVisibilityKernel:
    """Evaluates deterministic 3D LoS/NLoS visibility over convex, concave, or mesh geometry."""

    def __init__(
        self,
        model: Optional[Any] = None,
        prefer_refined_munich: bool = True,
    ) -> None:
        if model is not None:
            self.model = model
        elif prefer_refined_munich and DEFAULT_REFINED_MESH_NPZ.exists():
            self.model = MultiPrismBuildingModel.load_refined_munich()
        else:
            self.model = MunichFacadeModel.from_munich_json()

    @property
    def geometry_version(self) -> str:
        return self.model.geometry_version

    def check_visibility(
        self,
        source_id: str,
        source_pos: Optional[Sequence[float]],
        target_id: str,
        target_pos: Optional[Sequence[float]],
        ignore_building_id: Optional[str] = None,
    ) -> VisibilityResult:
        if not is_valid_point3(source_pos) or not is_valid_point3(target_pos):
            return VisibilityResult(
                source_id=source_id,
                target_id=target_id,
                status=VisibilityStatus.INVALID_GEOMETRY,
                obstructing_building_id=None,
                intersection_point_m=None,
                distance_to_obstruction_m=None,
                path_distance_m=None,
                geometry_version=self.geometry_version,
                quality="INVALID",
            )

        p0 = np.asarray(source_pos[:3], dtype=np.float64)
        p1 = np.asarray(target_pos[:3], dtype=np.float64)
        dist = float(np.linalg.norm(p1 - p0))
        if p0[2] < 0.0 or p1[2] < 0.0 or not math.isfinite(dist):
            return VisibilityResult(
                source_id=source_id,
                target_id=target_id,
                status=VisibilityStatus.INVALID_GEOMETRY,
                obstructing_building_id=None,
                intersection_point_m=None,
                distance_to_obstruction_m=None,
                path_distance_m=None,
                geometry_version=self.geometry_version,
                quality="INVALID",
            )

        if dist < 1e-6:
            return VisibilityResult(
                source_id=source_id,
                target_id=target_id,
                status=VisibilityStatus.LOS,
                obstructing_building_id=None,
                intersection_point_m=None,
                distance_to_obstruction_m=None,
                path_distance_m=0.0,
                geometry_version=self.geometry_version,
                quality="NOMINAL",
            )

        if isinstance(self.model, MultiPrismBuildingModel):
            if (
                len(self.model.components) == 0
                and self.model.mesh_store is None
            ):
                return VisibilityResult(
                    source_id=source_id,
                    target_id=target_id,
                    status=VisibilityStatus.UNKNOWN,
                    obstructing_building_id=None,
                    intersection_point_m=None,
                    distance_to_obstruction_m=None,
                    path_distance_m=round(dist, 4),
                    geometry_version=self.geometry_version,
                    quality="INVALID",
                    reason="No building geometry components available.",
                )
            hit, b_id, c_id, hit_t, quality = self.model.intersect_segment(
                p0, p1, ignore_building_id=ignore_building_id
            )
            if hit and b_id is not None and hit_t is not None:
                hit_pt = p0 + hit_t * (p1 - p0)
                return VisibilityResult(
                    source_id=source_id,
                    target_id=target_id,
                    status=VisibilityStatus.NLOS,
                    obstructing_building_id=b_id,
                    intersection_point_m=(
                        round(float(hit_pt[0]), 4),
                        round(float(hit_pt[1]), 4),
                        round(float(hit_pt[2]), 4),
                    ),
                    distance_to_obstruction_m=round(float(hit_t * dist), 4),
                    path_distance_m=round(dist, 4),
                    geometry_version=self.geometry_version,
                    quality=quality,
                    obstructing_component_id=c_id,
                    reason=f"Obstructed by {b_id} ({c_id}).",
                )
            return VisibilityResult(
                source_id=source_id,
                target_id=target_id,
                status=VisibilityStatus.LOS,
                obstructing_building_id=None,
                intersection_point_m=None,
                distance_to_obstruction_m=None,
                path_distance_m=round(dist, 4),
                geometry_version=self.geometry_version,
                quality="NOMINAL",
                reason="Clear geometric line-of-sight.",
            )

        hit, b_idx, hit_t, quality = intersect_segment_prisms(
            self.model, p0, p1, ignore_building_id=ignore_building_id
        )
        if hit and b_idx is not None and hit_t is not None:
            hit_pt = p0 + hit_t * (p1 - p0)
            b_id = self.model.prisms[b_idx].building_id
            return VisibilityResult(
                source_id=source_id,
                target_id=target_id,
                status=VisibilityStatus.NLOS,
                obstructing_building_id=b_id,
                intersection_point_m=(round(float(hit_pt[0]), 4), round(float(hit_pt[1]), 4), round(float(hit_pt[2]), 4)),
                distance_to_obstruction_m=round(float(hit_t * dist), 4),
                path_distance_m=round(dist, 4),
                geometry_version=self.geometry_version,
                quality=quality,
                obstructing_component_id=b_id,
                reason=f"Obstructed by {b_id}.",
            )

        return VisibilityResult(
            source_id=source_id,
            target_id=target_id,
            status=VisibilityStatus.LOS,
            obstructing_building_id=None,
            intersection_point_m=None,
            distance_to_obstruction_m=None,
            path_distance_m=round(dist, 4),
            geometry_version=self.geometry_version,
            quality="NOMINAL",
        )

    def evaluate_links(
        self,
        nodes: Dict[str, Sequence[float]],
        entities: Dict[str, Optional[Sequence[float]]],
    ) -> List[VisibilityResult]:
        results: List[VisibilityResult] = []
        for nid, npos in nodes.items():
            for eid, epos in entities.items():
                results.append(self.check_visibility(nid, npos, eid, epos))
        return results
