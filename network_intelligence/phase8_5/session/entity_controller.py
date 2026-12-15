"""Thread-safe entity controller owning sequenced commands, rollback checkpoints, and replay."""

from __future__ import annotations

from dataclasses import replace
import math
import threading
from typing import Dict, List, Optional, Sequence, Tuple

from network_intelligence.phase8_5.session.motion_integrator import integrate_entity_motion
from network_intelligence.phase8_5.session.session_config import EntitySpec
from network_intelligence.phase8_5.session.trajectory_models import (
    EntityControlCommand,
    EntityMotionState,
    MotionCommandType,
    MotionLimits,
    MotionMode,
    Vec3,
)
from network_intelligence.phase8_5.session.trajectory_validation import (
    InvalidMotionCommandError,
    validate_command,
)


class InteractiveEntityController:
    """Manages deterministic multi-entity interactive motion and validated control commands."""

    def __init__(
        self,
        specs: Sequence[EntitySpec],
        limits: Optional[MotionLimits] = None,
    ) -> None:
        self._lock = threading.RLock()
        self.limits = limits or MotionLimits()
        self._initial_specs: Tuple[EntitySpec, ...] = tuple(specs)
        self._entities: Dict[str, EntityMotionState] = {}
        self._command_seq: int = 0
        self._command_history: List[EntityControlCommand] = []
        self.reset_all()

    @staticmethod
    def _state_from_spec(spec: EntitySpec) -> EntityMotionState:
        wps: List[Vec3] = [tuple(float(x) for x in w.position) for w in spec.waypoints]  # type: ignore[misc]
        first_wp = wps[0] if wps else None
        tail_wps = tuple(wps[1:]) if len(wps) > 1 else ()
        # Compute initial target speed from first segment duration
        spd = 8.0
        if spec.waypoints and spec.waypoints[0].duration_s > 1e-4:
            p0 = spec.start_pos
            p1 = spec.waypoints[0].position
            d = math.sqrt((p1[0] - p0[0]) ** 2 + (p1[1] - p0[1]) ** 2 + (p1[2] - p0[2]) ** 2)
            spd = min(30.0, max(1.0, d / spec.waypoints[0].duration_s))

        yaw0 = 0.0
        if first_wp is not None:
            dx = first_wp[0] - spec.start_pos[0]
            dy = first_wp[1] - spec.start_pos[1]
            if math.hypot(dx, dy) > 1e-6:
                yaw0 = math.atan2(dy, dx)

        return EntityMotionState(
            entity_id=spec.entity_id,
            entity_type=spec.entity_type,
            trajectory_id=f"traj_{spec.entity_id}",
            position=(float(spec.start_pos[0]), float(spec.start_pos[1]), float(spec.start_pos[2])),
            velocity=(0.0, 0.0, 0.0),
            acceleration=(0.0, 0.0, 0.0),
            heading_rad=yaw0,
            orientation_rpy_rad=(0.0, 0.0, yaw0),
            speed_mps=0.0,
            target_speed_mps=spd,
            motion_mode=MotionMode.WAYPOINT if first_wp else MotionMode.STATIC,
            target_waypoint=first_wp,
            waypoint_queue=tail_wps,
            paused=False,
            stopped=False,
        )

    def reset_all(self) -> None:
        with self._lock:
            self._entities = {sp.entity_id: self._state_from_spec(sp) for sp in self._initial_specs}
            self._command_seq = 0
            self._command_history = []

    def checkpoint(self) -> Tuple[Dict[str, EntityMotionState], int, int]:
        with self._lock:
            return dict(self._entities), self._command_seq, len(self._command_history)

    def restore_checkpoint(self, ckpt: Tuple[Dict[str, EntityMotionState], int, int]) -> None:
        entities_snap, seq, hist_len = ckpt
        with self._lock:
            self._entities = dict(entities_snap)
            self._command_seq = int(seq)
            self._command_history = self._command_history[:hist_len]

    def get_states(self) -> List[EntityMotionState]:
        with self._lock:
            return [self._entities[eid] for eid in sorted(self._entities.keys())]

    def get_command_history(self, limit: int = 50) -> List[EntityControlCommand]:
        with self._lock:
            return self._command_history[-limit:] if limit > 0 else []

    def apply_command(
        self,
        cmd: EntityControlCommand,
        sim_time_s: float,
    ) -> EntityControlCommand:
        """Validate, assign monotonic command_seq_id, and atomically update target entity."""
        with self._lock:
            if cmd.entity_id not in self._entities:
                raise InvalidMotionCommandError(f"Unknown entity_id '{cmd.entity_id}'.")
            clean = validate_command(cmd, self.limits)
            st = self._entities[clean.entity_id]
            ct = clean.command_type

            if ct == MotionCommandType.SET_WAYPOINT:
                new_q = () if clean.clear_existing_queue else st.waypoint_queue
                if clean.clear_existing_queue or st.target_waypoint is None:
                    new_tp = clean.target_pos
                else:
                    new_tp = st.target_waypoint
                    new_q = (*st.waypoint_queue, clean.target_pos)  # type: ignore[arg-type]
                new_st = replace(
                    st,
                    motion_mode=MotionMode.SMOOTH_TURN if clean.smooth_turn else MotionMode.WAYPOINT,
                    target_waypoint=new_tp,
                    waypoint_queue=new_q,
                    target_speed_mps=(
                        clean.speed_mps if clean.speed_mps is not None else st.target_speed_mps
                    ),
                    paused=False,
                    stopped=False,
                )
            elif ct == MotionCommandType.SET_VELOCITY:
                vx, vy, vz = clean.velocity  # type: ignore[misc]
                spd = math.sqrt(vx * vx + vy * vy + vz * vz)
                yaw = math.atan2(vy, vx) if math.hypot(vx, vy) > 0.05 else st.heading_rad
                new_st = replace(
                    st,
                    motion_mode=MotionMode.CONSTANT_VELOCITY,
                    velocity=(vx, vy, vz),
                    acceleration=(0.0, 0.0, 0.0),
                    speed_mps=spd,
                    heading_rad=yaw,
                    target_waypoint=None,
                    paused=False,
                    stopped=False,
                )
            elif ct == MotionCommandType.SET_ACCELERATION:
                ax, ay, az = clean.acceleration  # type: ignore[misc]
                new_st = replace(
                    st,
                    motion_mode=MotionMode.CONSTANT_ACCELERATION,
                    acceleration=(ax, ay, az),
                    target_waypoint=None,
                    paused=False,
                    stopped=False,
                )
            elif ct == MotionCommandType.CHANGE_SPEED:
                new_spd = float(clean.speed_mps)  # type: ignore[arg-type]
                cur_v = st.velocity
                cur_norm = math.sqrt(cur_v[0] ** 2 + cur_v[1] ** 2 + cur_v[2] ** 2)
                if st.motion_mode == MotionMode.CONSTANT_VELOCITY and cur_norm > 1e-5:
                    scale = new_spd / cur_norm
                    new_v = (cur_v[0] * scale, cur_v[1] * scale, cur_v[2] * scale)
                    new_st = replace(st, target_speed_mps=new_spd, velocity=new_v, speed_mps=new_spd)
                else:
                    new_st = replace(st, target_speed_mps=new_spd)
            elif ct == MotionCommandType.SET_ALTITUDE:
                new_alt = float(clean.altitude_m)  # type: ignore[arg-type]
                if st.target_waypoint is not None:
                    wp = (st.target_waypoint[0], st.target_waypoint[1], new_alt)
                    new_st = replace(st, target_waypoint=wp)
                else:
                    wp = (st.position[0], st.position[1], new_alt)
                    new_st = replace(
                        st,
                        motion_mode=MotionMode.WAYPOINT,
                        target_waypoint=wp,
                        paused=False,
                        stopped=False,
                    )
            elif ct == MotionCommandType.PAUSE_ENTITY:
                new_st = replace(st, paused=True)
            elif ct == MotionCommandType.RESUME_ENTITY:
                if st.stopped:
                    raise InvalidMotionCommandError(
                        f"Entity '{st.entity_id}' is stopped and requires RESET_ENTITY."
                    )
                new_st = replace(st, paused=False)
            elif ct == MotionCommandType.STOP_ENTITY:
                new_st = replace(
                    st,
                    stopped=True,
                    paused=True,
                    velocity=(0.0, 0.0, 0.0),
                    acceleration=(0.0, 0.0, 0.0),
                    speed_mps=0.0,
                )
            elif ct == MotionCommandType.RESET_ENTITY:
                spec = next(sp for sp in self._initial_specs if sp.entity_id == clean.entity_id)
                new_st = self._state_from_spec(spec)
            else:
                raise InvalidMotionCommandError(f"Unsupported command type: {ct}")

            self._command_seq += 1
            sequenced = EntityControlCommand(
                command_type=clean.command_type,
                entity_id=clean.entity_id,
                target_pos=clean.target_pos,
                velocity=clean.velocity,
                acceleration=clean.acceleration,
                speed_mps=clean.speed_mps,
                altitude_m=clean.altitude_m,
                smooth_turn=clean.smooth_turn,
                clear_existing_queue=clean.clear_existing_queue,
                command_seq_id=self._command_seq,
                issued_at_sim_time_s=round(float(sim_time_s), 4),
            )
            self._entities[clean.entity_id] = new_st
            self._command_history.append(sequenced)
            return sequenced

    def step_all(self, dt_s: float) -> List[EntityMotionState]:
        with self._lock:
            updated: Dict[str, EntityMotionState] = {}
            for eid, st in self._entities.items():
                updated[eid] = integrate_entity_motion(st, dt_s, self.limits)
            self._entities = updated
            return [self._entities[eid] for eid in sorted(self._entities.keys())]
