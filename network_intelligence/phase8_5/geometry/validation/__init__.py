"""Offline Sionna mesh geometry extraction and visibility cross-validation tools."""

__all__ = [
    "extract_munich_refined_geometry",
    "run_sionna_geometry_validation",
]


def __getattr__(name: str):
    if name == "extract_munich_refined_geometry":
        from network_intelligence.phase8_5.geometry.validation.extract_sionna_geometry import (
            extract_munich_refined_geometry,
        )
        return extract_munich_refined_geometry
    if name == "run_sionna_geometry_validation":
        from network_intelligence.phase8_5.geometry.validation.sionna_ray_validator import (
            run_sionna_geometry_validation,
        )
        return run_sionna_geometry_validation
    raise AttributeError(name)
