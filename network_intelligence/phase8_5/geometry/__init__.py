"""Sionna-independent 3D geometric visibility & 1st-order reflection kernel package."""

from network_intelligence.phase8_5.geometry.concave_geometry import (
    ConcaveComponentPrism,
    intersect_segment_concave_prism,
)
from network_intelligence.phase8_5.geometry.facade_model import MunichFacadeModel
from network_intelligence.phase8_5.geometry.geometry_types import (
    BuildingPrism,
    FacadeSegment,
    GhostAssociationResult,
    GhostEvidenceLabel,
    ReflectionCandidate,
    VisibilityResult,
    VisibilityStatus,
)
from network_intelligence.phase8_5.geometry.mesh_geometry_adapter import MeshComponentStore
from network_intelligence.phase8_5.geometry.multi_prism_model import (
    DEFAULT_REFINED_FACADES_JSON,
    DEFAULT_REFINED_MESH_NPZ,
    MultiPrismBuildingModel,
)
from network_intelligence.phase8_5.geometry.polygon_topology import (
    intersect_segment_polygon_with_holes_2d,
    point_in_polygon_with_holes_2d,
    point_in_ring_2d,
    ring_signed_area,
    validate_polygon_with_holes,
)
from network_intelligence.phase8_5.geometry.reflection_kernel import ReflectionKernel
from network_intelligence.phase8_5.geometry.visibility_kernel import GeometricVisibilityKernel

__all__ = [
    "BuildingPrism",
    "ConcaveComponentPrism",
    "DEFAULT_REFINED_FACADES_JSON",
    "DEFAULT_REFINED_MESH_NPZ",
    "FacadeSegment",
    "GhostAssociationResult",
    "GhostEvidenceLabel",
    "ReflectionCandidate",
    "VisibilityResult",
    "VisibilityStatus",
    "MunichFacadeModel",
    "MeshComponentStore",
    "MultiPrismBuildingModel",
    "GeometricVisibilityKernel",
    "ReflectionKernel",
    "intersect_segment_concave_prism",
    "intersect_segment_polygon_with_holes_2d",
    "point_in_polygon_with_holes_2d",
    "point_in_ring_2d",
    "ring_signed_area",
    "validate_polygon_with_holes",
]
