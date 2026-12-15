"""Typed immutable geometry, visibility, reflection, and ghost-evidence structures."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple


class VisibilityStatus(str, Enum):
    LOS = "LOS"
    NLOS = "NLOS"
    UNKNOWN = "UNKNOWN"
    INVALID_GEOMETRY = "INVALID_GEOMETRY"


class GhostEvidenceLabel(str, Enum):
    GEOMETRICALLY_PLAUSIBLE_TARGET = "GEOMETRICALLY_PLAUSIBLE_TARGET"
    REFLECTION_CONSISTENT_GHOST = "REFLECTION_CONSISTENT_GHOST"
    AMBIGUOUS_CANDIDATE = "AMBIGUOUS_CANDIDATE"
    INSUFFICIENT_GEOMETRY = "INSUFFICIENT_GEOMETRY"


@dataclass(frozen=True)
class BuildingPrism:
    building_id: str
    base_name: str
    min_x: float
    min_y: float
    max_x: float
    max_y: float
    min_z: float
    max_z: float
    height_m: float
    polygon: Tuple[Tuple[float, float], ...]


@dataclass(frozen=True)
class FacadeSegment:
    facade_id: str
    building_id: str
    edge_index: int
    p0_xy: Tuple[float, float]
    p1_xy: Tuple[float, float]
    normal_xy: Tuple[float, float]
    length_m: float
    min_z: float
    max_z: float


@dataclass(frozen=True)
class VisibilityResult:
    source_id: str
    target_id: str
    status: VisibilityStatus
    obstructing_building_id: Optional[str]
    intersection_point_m: Optional[Tuple[float, float, float]]
    distance_to_obstruction_m: Optional[float]
    path_distance_m: Optional[float]
    geometry_version: str
    quality: str = "NOMINAL"  # "NOMINAL" | "GRAZING" | "ENDPOINT_INSIDE" | "INVALID"
    obstructing_component_id: Optional[str] = None
    reason: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["status"] = self.status.value
        return d


@dataclass(frozen=True)
class ReflectionCandidate:
    candidate_id: str
    tx_id: str
    rx_id: str
    facade_id: str
    building_id: str
    reflection_point_m: Tuple[float, float, float]
    path_length_m: float
    direct_length_m: float
    excess_path_length_m: float
    propagation_delay_ns: float
    tx_to_facade_visible: bool
    facade_to_rx_visible: bool
    valid: bool
    grazing_angle_deg: float
    geometry_version: str

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class GhostAssociationResult:
    track_id: str
    label: GhostEvidenceLabel
    matched_candidate_id: Optional[str]
    matched_facade_id: Optional[str]
    matched_source_track_id: Optional[str]
    mirror_distance_m: Optional[float]
    angular_separation_deg: Optional[float]
    reason: str

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["label"] = self.label.value
        return d
