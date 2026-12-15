"""Verified Sionna RT 2.2.1 sensing target factories (TR 38.901 UAV & Constant RCS)."""

from __future__ import annotations

from typing import Sequence, Tuple

from sionna.rt.rcs import ConstantRCSSensingTarget, TR38901SensingTarget

from sensing.config import SensingTargetSpec

SUPPORTED_TARGET_MODELS: Tuple[str, ...] = (
    "uav-small-size",
    "uav-large-size",
    "constant-rcs",
)


def create_sionna_sensing_target(
    spec: SensingTargetSpec,
    position: Sequence[float],
    velocity: Sequence[float],
):
    """Instantiate a Sionna RT 2.2.1 SensingTarget for `spec`.

    Raises ValueError if `spec.target_model` is not explicitly supported;
    never silently substitutes a different target model.
    """
    model = spec.target_model
    if model not in SUPPORTED_TARGET_MODELS:
        raise ValueError(
            f"Unsupported target_model '{model}' for target '{spec.target_id}'. "
            f"Supported models: {SUPPORTED_TARGET_MODELS}"
        )

    pos = [float(x) for x in position]
    vel = [float(x) for x in velocity]

    if model == "uav-small-size":
        return TR38901SensingTarget(
            name=spec.target_id,
            object_type="uav-small-size",
            model_type=1,
            length=spec.length_m,
            width=spec.width_m,
            height=spec.height_m,
            position=pos,
            velocity=vel,
        )
    if model == "uav-large-size":
        return TR38901SensingTarget(
            name=spec.target_id,
            object_type="uav-large-size",
            model_type=2,
            length=spec.length_m,
            width=spec.width_m,
            height=spec.height_m,
            position=pos,
            velocity=vel,
        )

    # constant-rcs
    return ConstantRCSSensingTarget(
        name=spec.target_id,
        sigma=float(spec.sigma_m2),
        xpr_db=spec.xpr_db,
        length=spec.length_m,
        width=spec.width_m,
        height=spec.height_m,
        position=pos,
        velocity=vel,
    )
