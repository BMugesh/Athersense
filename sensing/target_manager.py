"""Persistent target lifecycle, registration, and Sionna scene synchronization."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence

import numpy as np

from sensing.config import SensingTargetSpec
from sensing.target_models import create_sionna_sensing_target


@dataclass
class ManagedTarget:
    """Tracks one persistent sensing target across simulation frames."""

    target_id: str
    spec: SensingTargetSpec
    scene_index: int
    position: np.ndarray
    velocity: np.ndarray
    sionna_target: object


class TargetManager:
    """Manages unique persistent sensing targets and updates their poses in-place."""

    def __init__(self) -> None:
        self._targets: Dict[str, ManagedTarget] = {}
        self._index_to_id: Dict[int, str] = {}

    @property
    def target_ids(self) -> List[str]:
        return list(self._targets.keys())

    def __len__(self) -> int:
        return len(self._targets)

    def clear(self) -> None:
        self._targets.clear()
        self._index_to_id.clear()

    def register_targets(
        self,
        specs: List[SensingTargetSpec],
        initial_positions: Dict[str, Sequence[float]],
        initial_velocities: Dict[str, Sequence[float]],
        scene=None,
    ) -> List[ManagedTarget]:
        """Register one or more targets, enforcing unique persistent IDs."""
        seen = set(self._targets.keys())
        created: List[ManagedTarget] = []

        for spec in specs:
            if not spec.target_id or spec.target_id in seen:
                raise ValueError(f"Duplicate or empty target_id: '{spec.target_id}'")
            seen.add(spec.target_id)

            pos = np.asarray(initial_positions[spec.target_id], dtype=np.float64)
            vel = np.asarray(initial_velocities[spec.target_id], dtype=np.float64)
            if pos.shape != (3,) or vel.shape != (3,):
                raise ValueError(f"Position and velocity for '{spec.target_id}' must have shape (3,).")

            s_target = create_sionna_sensing_target(spec, pos, vel)
            if scene is not None:
                scene.add(s_target)
                # Map insertion index within scene.sensing_targets
                keys = list(scene.sensing_targets.keys())
                s_idx = keys.index(spec.target_id)
            else:
                s_idx = len(self._targets)

            managed = ManagedTarget(
                target_id=spec.target_id,
                spec=spec,
                scene_index=s_idx,
                position=pos.copy(),
                velocity=vel.copy(),
                sionna_target=s_target,
            )
            self._targets[spec.target_id] = managed
            self._index_to_id[s_idx] = spec.target_id
            created.append(managed)

        return created

    def update_target(
        self,
        target_id: str,
        position: Sequence[float],
        velocity: Sequence[float],
    ) -> None:
        """Update a target's 3D position and velocity in-place (synced to Sionna target)."""
        if target_id not in self._targets:
            raise KeyError(f"Unknown target_id: '{target_id}'")
        pos = np.asarray(position, dtype=np.float64)
        vel = np.asarray(velocity, dtype=np.float64)
        if pos.shape != (3,) or vel.shape != (3,):
            raise ValueError("Position and velocity must have shape (3,).")

        entry = self._targets[target_id]
        entry.position = pos.copy()
        entry.velocity = vel.copy()
        entry.sionna_target.position = [float(x) for x in pos]
        entry.sionna_target.velocity = [float(x) for x in vel]

    def update_all(
        self,
        positions: Dict[str, Sequence[float]],
        velocities: Dict[str, Sequence[float]],
    ) -> None:
        """Update all registered targets for the current frame."""
        for tid in self._targets:
            if tid not in positions or tid not in velocities:
                raise KeyError(f"Missing frame pose for target_id '{tid}'.")
            self.update_target(tid, positions[tid], velocities[tid])

    def get_target(self, target_id: str) -> ManagedTarget:
        return self._targets[target_id]

    def get_target_id_by_scene_index(self, scene_index: int) -> Optional[str]:
        return self._index_to_id.get(int(scene_index))
