"""Deterministic AI-informed predictive network controller (no LLM in real-time loop)."""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import List, Optional

import numpy as np

from controller.link_manager import LinkManager, LinkState
from simulation.simulation_config import ControllerConfig


@dataclass
class ControllerDecision:
    action: str
    target_gnb_idx: int
    target_beam_idx: int
    expected_snr_db: float
    current_snr_db: float
    predicted_degradation_prob: float
    predicted_outage_prob: float
    reason: str
    latency_ms: float


class PredictiveController:
    """Deterministic predictive controller driven by Phase 4 multi-task ML forecasts.

    Uses:
      - `pred_los_to_nlos_prob`: Anticipates sudden building-corner LoS blockage BEFORE RSSI/SNR drops.
      - `pred_snr_delta_db` (`pred_snr_db - cur_iso_snr_db`): Projects primary-link SNR change without
        penalizing beams that already maintain high beamforming gain in steady NLoS.
      - `pred_degradation_prob` / `pred_outage_prob`: Guides risk-aware hysteresis and return-to-primary timing.
    """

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
        beam_snrs_prev: Optional[np.ndarray],
        pred_degradation_prob: float,
        pred_outage_prob: float,
        pred_link_quality: float,
        pred_los_to_nlos_prob: float = 0.0,
        pred_snr_db: Optional[float] = None,
        cur_iso_snr_db: Optional[float] = None,
    ) -> ControllerDecision:
        """Select optimal preventive action for step `t -> t+1`."""
        t0 = time.perf_counter()

        cur_g = state.serving_gnb_idx
        cur_b = state.serving_beam_idx
        cur_snr = float(beam_snrs_t[cur_g, cur_b])

        # Damped downward-only beam trend so transient multipath spikes are never chased
        if beam_snrs_prev is not None:
            delta = np.clip(beam_snrs_t - beam_snrs_prev, -8.0, 0.0)
            est_next_snrs = beam_snrs_t + 0.35 * delta
        else:
            est_next_snrs = beam_snrs_t.copy()

        # Primary-link forward risk adjustment (applies strictly to gNB_primary index 0)
        predicted_drop_db = 0.0
        if pred_snr_db is not None and cur_iso_snr_db is not None and np.isfinite(pred_snr_db) and np.isfinite(cur_iso_snr_db):
            predicted_drop_db = max(0.0, float(cur_iso_snr_db) - float(pred_snr_db))

        los_loss_warning = (pred_los_to_nlos_prob >= 0.44 and predicted_drop_db >= 2.0) or (pred_los_to_nlos_prob >= 0.90)
        los_loss_penalty_db = 14.0 * float(pred_los_to_nlos_prob) if los_loss_warning else 0.0
        primary_risk_elevated = (
            pred_degradation_prob >= self.cfg.degradation_prob_threshold
            or pred_outage_prob >= 0.45
            or los_loss_warning
        )

        # Penalize gNB_primary only by predicted forward drop + impending LoS-blockage penalty
        # (Plus mild margin penalty only when primary beam SNR itself is low/borderline)
        marginal_penalty_db = 2.5 * float(pred_outage_prob) if float(np.max(beam_snrs_t[0])) < 12.0 else 0.0
        total_primary_penalty_db = min(16.0, predicted_drop_db + los_loss_penalty_db + marginal_penalty_db)
        if total_primary_penalty_db > 0.0:
            est_next_snrs = est_next_snrs.copy()
            est_next_snrs[0, :] = est_next_snrs[0, :] - total_primary_penalty_db

        est_cur_snr = float(est_next_snrs[cur_g, cur_b])

        actual_critical = (not np.isfinite(cur_snr)) or (cur_snr < self.cfg.critical_snr_db)
        imminent_outage = (
            cur_g == 0
            and ((pred_outage_prob >= 0.70 and cur_snr < 12.0) or los_loss_warning)
        )
        emergency = actual_critical or imminent_outage

        best_same_beam = int(np.argmax(est_next_snrs[cur_g]))
        best_same_snr = float(est_next_snrs[cur_g, best_same_beam])

        best_alt_gnb = cur_g
        best_alt_beam = cur_b
        best_alt_snr = -1e9
        for g_idx in range(len(self.gnb_ids)):
            if g_idx == cur_g:
                continue
            b_idx = int(np.argmax(est_next_snrs[g_idx]))
            s_val = float(est_next_snrs[g_idx, b_idx])
            if s_val > best_alt_snr:
                best_alt_snr = s_val
                best_alt_gnb = g_idx
                best_alt_beam = b_idx

        action = "MAINTAIN"
        target_g = cur_g
        target_b = cur_b
        expected_snr = est_cur_snr
        reason = "Active link stable and within safety margin."

        trigger_eval = (
            emergency
            or cur_snr < self.cfg.reactive_snr_threshold_db
            or (cur_g == 0 and (los_loss_warning or predicted_drop_db >= 2.0))
            or (cur_g != 0 and not primary_risk_elevated and best_alt_snr > est_cur_snr + self.cfg.gnb_switch_cost_db + self.cfg.hysteresis_db)
        )

        if actual_critical:
            if best_alt_snr > best_same_snr + self.cfg.hysteresis_db and self.link_manager.can_switch_gnb(state, emergency=True):
                action = "RECOVERY_MODE"
                target_g = best_alt_gnb
                target_b = best_alt_beam
                expected_snr = best_alt_snr
                reason = f"Active SNR critical ({cur_snr:.2f} dB): emergency failover to {self.gnb_ids[target_g]} B{target_b:02d}."
            elif best_same_beam != cur_b and best_same_snr > est_cur_snr + 0.5:
                action = "RECOVERY_MODE"
                target_b = best_same_beam
                expected_snr = best_same_snr
                reason = f"Active SNR critical ({cur_snr:.2f} dB): emergency beam switch to B{target_b:02d}."
            else:
                action = "RECOVERY_MODE"
                reason = f"Active SNR critical ({cur_snr:.2f} dB): holding best available beam."
        elif trigger_eval:
            beam_net_gain = best_same_snr - est_cur_snr - self.cfg.beam_switch_cost_db
            # Compare handover against current gNB's best beam (avoid jumping to weaker gNB when beam steering suffices)
            effective_switch_cost = 1.5 if (cur_g == 0 and los_loss_warning) else (self.cfg.gnb_switch_cost_db + self.cfg.hysteresis_db)
            gnb_net_gain = best_alt_snr - max(est_cur_snr, best_same_snr - self.cfg.beam_switch_cost_db) - effective_switch_cost

            if (
                best_alt_gnb != cur_g
                and best_alt_snr >= self.cfg.reactive_snr_threshold_db
                and gnb_net_gain > 0.0
                and self.link_manager.can_switch_gnb(state, emergency=emergency)
            ):
                action = "SWITCH_LINK"
                target_g = best_alt_gnb
                target_b = best_alt_beam
                expected_snr = best_alt_snr
                reason = (
                    f"Predictive handover (p_los_loss={pred_los_to_nlos_prob:.2f}, p_deg={pred_degradation_prob:.2f}): "
                    f"{self.gnb_ids[target_g]} B{target_b:02d} net gain +{gnb_net_gain:.2f} dB."
                )
            elif best_same_beam != cur_b and beam_net_gain > 0.0 and self.link_manager.can_switch_beam(state, emergency=emergency):
                action = "CHANGE_BEAM"
                target_b = best_same_beam
                expected_snr = best_same_snr
                reason = (
                    f"Predictive beam steering (p_deg={pred_degradation_prob:.2f}): "
                    f"B{cur_b:02d}->B{target_b:02d} net gain +{beam_net_gain:.2f} dB."
                )
            elif cur_g == 0 and los_loss_warning:
                action = "REQUEST_OBSERVATION"
                reason = f"Impending LoS blockage warning (p_los_loss={pred_los_to_nlos_prob:.2f}); backup gNB not superior, sensing densely."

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
            predicted_degradation_prob=pred_degradation_prob,
            predicted_outage_prob=pred_outage_prob,
            reason=reason,
            latency_ms=float(latency_ms),
        )
