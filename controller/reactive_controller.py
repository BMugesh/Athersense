"""Reactive baseline controller (acts only after observed channel degradation)."""

from __future__ import annotations

import time
from typing import List

import numpy as np

from controller.link_manager import LinkManager, LinkState
from controller.predictive_controller import ControllerDecision
from simulation.simulation_config import ControllerConfig


class ReactiveController:
    """Threshold-triggered reactive controller without predictive AI foresight."""

    def __init__(self, gnb_ids: List[str], cfg: ControllerConfig) -> None:
        self.cfg = cfg
        self.gnb_ids = list(gnb_ids)
        self.link_manager = LinkManager(
            gnb_ids=gnb_ids,
            min_dwell_steps=cfg.min_dwell_steps,
            cooldown_steps=cfg.cooldown_steps,
            hysteresis_db=cfg.hysteresis_db,
        )

    def step(
        self,
        state: LinkState,
        step_idx: int,
        timestamp_s: float,
        beam_snrs_t: np.ndarray,
    ) -> ControllerDecision:
        """Act ONLY if currently observed serving SNR at time `t` violates threshold."""
        t0 = time.perf_counter()
        cur_g = state.serving_gnb_idx
        cur_b = state.serving_beam_idx
        cur_snr = float(beam_snrs_t[cur_g, cur_b])

        action = "MAINTAIN"
        target_g = cur_g
        target_b = cur_b
        expected_snr = cur_snr
        reason = "Observed SNR within acceptable threshold."

        degraded_now = (not np.isfinite(cur_snr)) or (cur_snr < self.cfg.reactive_snr_threshold_db)
        critical_now = (not np.isfinite(cur_snr)) or (cur_snr < self.cfg.critical_snr_db)

        if degraded_now:
            best_same_beam = int(np.argmax(beam_snrs_t[cur_g]))
            best_same_snr = float(beam_snrs_t[cur_g, best_same_beam])

            best_alt_gnb = cur_g
            best_alt_beam = cur_b
            best_alt_snr = -1e9
            for g_idx in range(len(self.gnb_ids)):
                if g_idx == cur_g:
                    continue
                b_idx = int(np.argmax(beam_snrs_t[g_idx]))
                s_val = float(beam_snrs_t[g_idx, b_idx])
                if s_val > best_alt_snr:
                    best_alt_snr = s_val
                    best_alt_gnb = g_idx
                    best_alt_beam = b_idx

            beam_gain = best_same_snr - cur_snr - self.cfg.beam_switch_cost_db
            gnb_gain = best_alt_snr - cur_snr - self.cfg.gnb_switch_cost_db - self.cfg.hysteresis_db

            if best_alt_gnb != cur_g and gnb_gain > max(0.0, beam_gain) and self.link_manager.can_switch_gnb(state, emergency=critical_now):
                action = "RECOVERY_MODE" if critical_now else "SWITCH_LINK"
                target_g = best_alt_gnb
                target_b = best_alt_beam
                expected_snr = best_alt_snr
                reason = f"Reactive failover after observed SNR={cur_snr:.2f} dB -> {self.gnb_ids[target_g]} B{target_b:02d}."
            elif best_same_beam != cur_b and beam_gain > 0.0 and self.link_manager.can_switch_beam(state, emergency=critical_now):
                action = "RECOVERY_MODE" if critical_now else "CHANGE_BEAM"
                target_b = best_same_beam
                expected_snr = best_same_snr
                reason = f"Reactive beam switch after observed SNR={cur_snr:.2f} dB -> B{target_b:02d}."

        self.link_manager.apply_action(
            state=state,
            action=action,
            target_gnb_idx=target_g,
            target_beam_idx=target_b,
            reason=reason,
            step_idx=step_idx,
            timestamp_s=timestamp_s,
            measured_snr_db=cur_snr,
        )

        latency_ms = (time.perf_counter() - t0) * 1000.0
        return ControllerDecision(
            action=action,
            target_gnb_idx=target_g,
            target_beam_idx=target_b,
            expected_snr_db=expected_snr,
            current_snr_db=cur_snr,
            predicted_degradation_prob=0.0,
            predicted_outage_prob=0.0,
            reason=reason,
            latency_ms=float(latency_ms),
        )


class NoInterventionBaseline:
    """Static baseline keeping the initial primary gNB and initial beam fixed."""

    def __init__(self, gnb_ids: List[str]) -> None:
        self.gnb_ids = list(gnb_ids)
        self.link_manager = LinkManager(gnb_ids=gnb_ids)

    def step(
        self,
        state: LinkState,
        step_idx: int,
        timestamp_s: float,
        beam_snrs_t: np.ndarray,
    ) -> ControllerDecision:
        cur_snr = float(beam_snrs_t[state.serving_gnb_idx, state.serving_beam_idx])
        self.link_manager.apply_action(
            state=state,
            action="MAINTAIN",
            target_gnb_idx=state.serving_gnb_idx,
            target_beam_idx=state.serving_beam_idx,
            reason="Static no-intervention baseline.",
            step_idx=step_idx,
            timestamp_s=timestamp_s,
            measured_snr_db=cur_snr,
        )
        return ControllerDecision(
            action="MAINTAIN",
            target_gnb_idx=state.serving_gnb_idx,
            target_beam_idx=state.serving_beam_idx,
            expected_snr_db=cur_snr,
            current_snr_db=cur_snr,
            predicted_degradation_prob=0.0,
            predicted_outage_prob=0.0,
            reason="Static no-intervention baseline.",
            latency_ms=0.0,
        )
