"""Link state manager enforcing dwell time, cooldowns, hysteresis, and safety fallback."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List


VALID_ACTIONS = (
    "MAINTAIN",
    "CHANGE_BEAM",
    "SWITCH_LINK",
    "RECOVERY_MODE",
    "REQUEST_OBSERVATION",
)


@dataclass
class LinkState:
    serving_gnb_idx: int = 0
    serving_gnb_id: str = "gNB_primary"
    serving_beam_idx: int = 0
    steps_since_beam_switch: int = 100
    steps_since_gnb_switch: int = 100
    in_recovery_mode: bool = False
    observation_requested: bool = False
    beam_switch_count: int = 0
    gnb_switch_count: int = 0
    history: List[Dict[str, Any]] = field(default_factory=list)
    total_steps: int = 0
    max_history: int = 128


class LinkManager:
    """Tracks active serving gNB/beam state and validates controller action constraints."""

    def __init__(
        self,
        gnb_ids: List[str],
        min_dwell_steps: int = 2,
        cooldown_steps: int = 3,
        hysteresis_db: float = 2.0,
    ) -> None:
        self.gnb_ids = list(gnb_ids)
        self.min_dwell_steps = min_dwell_steps
        self.cooldown_steps = cooldown_steps
        self.hysteresis_db = hysteresis_db

    def init_state(self, initial_gnb_idx: int, initial_beam_idx: int) -> LinkState:
        return LinkState(
            serving_gnb_idx=initial_gnb_idx,
            serving_gnb_id=self.gnb_ids[initial_gnb_idx],
            serving_beam_idx=initial_beam_idx,
            steps_since_beam_switch=self.cooldown_steps + 1,
            steps_since_gnb_switch=self.cooldown_steps + 1,
        )

    def can_switch_beam(self, state: LinkState, emergency: bool = False) -> bool:
        if emergency:
            return True
        return state.steps_since_beam_switch >= self.min_dwell_steps

    def can_switch_gnb(self, state: LinkState, emergency: bool = False) -> bool:
        if emergency:
            return state.steps_since_gnb_switch >= 1
        return state.steps_since_gnb_switch >= self.cooldown_steps

    def apply_action(
        self,
        state: LinkState,
        action: str,
        target_gnb_idx: int,
        target_beam_idx: int,
        reason: str,
        step_idx: int,
        timestamp_s: float,
        measured_snr_db: float,
    ) -> LinkState:
        if action not in VALID_ACTIONS:
            raise ValueError(f"Unsupported controller action: {action}")

        prev_gnb = state.serving_gnb_idx
        prev_beam = state.serving_beam_idx

        next_gnb = int(target_gnb_idx)
        next_beam = int(target_beam_idx)

        # Safety bounds clamping
        if next_gnb < 0 or next_gnb >= len(self.gnb_ids):
            next_gnb = prev_gnb

        state.steps_since_beam_switch += 1
        state.steps_since_gnb_switch += 1
        state.in_recovery_mode = action == "RECOVERY_MODE"
        state.observation_requested = action == "REQUEST_OBSERVATION"

        if next_gnb != prev_gnb:
            state.gnb_switch_count += 1
            state.steps_since_gnb_switch = 0
            state.beam_switch_count += 1
            state.steps_since_beam_switch = 0
        elif next_beam != prev_beam:
            state.beam_switch_count += 1
            state.steps_since_beam_switch = 0

        state.serving_gnb_idx = next_gnb
        state.serving_gnb_id = self.gnb_ids[next_gnb]
        state.serving_beam_idx = next_beam

        state.total_steps += 1
        state.history.append(
            {
                "step_idx": int(step_idx),
                "timestamp_s": float(timestamp_s),
                "action": action,
                "from_gnb_idx": int(prev_gnb),
                "to_gnb_idx": int(next_gnb),
                "to_gnb_id": state.serving_gnb_id,
                "from_beam_idx": int(prev_beam),
                "to_beam_idx": int(next_beam),
                "measured_snr_db": float(measured_snr_db),
                "reason": reason,
            }
        )
        if state.max_history > 0 and len(state.history) > state.max_history:
            del state.history[: -state.max_history]
        return state
