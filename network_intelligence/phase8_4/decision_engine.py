"""Adaptive Decision Engine coordinating beam, link handover, sensing cadence, and recovery."""

from __future__ import annotations

import math
import time
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

from controller.beam_manager import BeamCodebook
from controller.link_manager import LinkManager, LinkState
from controller.predictive_controller import PredictiveController
from network_intelligence.phase8_4.decision_log import DecisionAuditLog, DecisionRecord
from network_intelligence.phase8_4.unified_state import UnifiedNetworkState
from simulation.simulation_config import ControllerConfig


@dataclass
class AdaptiveDecisionConfig:
    """Configurable safety, trajectory-beam, and sensing-adaptation bounds."""

    min_action_confidence: float = 0.65
    trajectory_beam_weight_db: float = 0.8
    sensing_priority_overhead_fraction: float = 0.08  # documented eta_s trade-off when high-rate sensing requested
    max_adaptive_margin_db: float = 4.0
    min_adaptive_margin_db: float = 0.0


class AdaptiveDecisionEngine:
    """Deterministic closed-loop scorer wrapping LinkManager & PredictiveController rules."""

    def __init__(
        self,
        gnb_ids: List[str],
        ctrl_cfg: ControllerConfig,
        gnb_positions: Sequence[Sequence[float]],
        codebook: BeamCodebook,
        engine_cfg: Optional[AdaptiveDecisionConfig] = None,
    ) -> None:
        self.gnb_ids = list(gnb_ids)
        self.ctrl_cfg = ctrl_cfg
        self.gnb_positions = [np.asarray(p, dtype=np.float64) for p in gnb_positions]
        self.codebook = codebook
        self.cfg = engine_cfg or AdaptiveDecisionConfig()
        self.link_manager = LinkManager(
            gnb_ids=gnb_ids,
            min_dwell_steps=ctrl_cfg.min_dwell_steps,
            cooldown_steps=ctrl_cfg.cooldown_steps,
            hysteresis_db=ctrl_cfg.hysteresis_db,
        )
        # Fallback deterministic predictive controller for beam baseline parity
        self._baseline_pred = PredictiveController(gnb_ids, ctrl_cfg)

    @staticmethod
    def _az_diff_deg(a: float, b: float) -> float:
        d = (a - b + 180.0) % 360.0 - 180.0
        return abs(float(d))

    def _select_sensing_schedule(self, state: UnifiedNetworkState) -> Tuple[str, float, str]:
        """Adapt sensing cadence/AoA mode solely over verified simulation capabilities."""
        adv = state.advisory_state
        # Select highest-quality confirmed track instead of assuming tracks[0]
        def _trk_rank(t: Any) -> tuple:
            st = 2 if t.status == "CONFIRMED" else 1
            co = {"BOTH": 3, "PRIMARY_ONLY": 2, "BACKUP_ONLY": 1, "COASTING": 0}.get(t.sensor_contribution, 0)
            return (st, co, float(t.track_confidence) / max(float(t.position_uncertainty_m), 0.5))

        tracks = sorted(state.tracks, key=_trk_rank, reverse=True)
        if not tracks:
            return "PRIORITY_HIGH_CONF", self.cfg.sensing_priority_overhead_fraction, "No active confirmed track; elevate sensing cadence for acquisition."
        primary_trk = tracks[0]
        if primary_trk.status == "LOST" or primary_trk.position_uncertainty_m >= 3.5:
            return "PRIORITY_HIGH_CONF", self.cfg.sensing_priority_overhead_fraction, (
                f"Track {primary_trk.track_id} uncertainty={primary_trk.position_uncertainty_m:.2f} m; prioritizing dual-node music_2d refinement."
            )
        if adv is not None and adv.advisory_state in ("CAUTION", "CRITICAL"):
            return "PRIORITY_HIGH_CONF", self.cfg.sensing_priority_overhead_fraction, (
                f"Advisory={adv.advisory_state}; keeping heightened dual-node sensing cadence."
            )
        return "NOMINAL_4HZ", 0.0, "Tracks locked with low uncertainty; nominal 4 Hz Bartlett cadence saves comm bandwidth."

    def decide(
        self,
        state: UnifiedNetworkState,
        link_state: LinkState,
        beam_snrs_t: np.ndarray,
        beam_snrs_prev: Optional[np.ndarray],
        audit_log: DecisionAuditLog,
        execution_mode: str = "controlled_auto",
        adaptive_margin_offset_db: float = 0.0,
    ) -> Tuple[DecisionRecord, int]:
        """Score available actions, reject unsafe alternatives, and emit DecisionRecord.

        Returns:
            (decision_record, rejected_unsafe_count)
        """
        t0 = time.perf_counter()
        cur_g = int(link_state.serving_gnb_idx)
        cur_b = int(link_state.serving_beam_idx)
        cur_snr = float(beam_snrs_t[cur_g, cur_b])
        avail_actions = ["MAINTAIN", "CHANGE_BEAM", "SWITCH_LINK", "RECOVERY_MODE"]

        rejected: List[Dict[str, str]] = []
        bullets: List[str] = []
        rejected_unsafe = 0

        # 1. Forward channel & trajectory risk inputs (explicit None handling!)
        fc = state.forecast_state
        deg_p = float(fc.predicted_degradation_prob) if (fc and fc.predicted_degradation_prob is not None) else 0.0
        out_p = float(fc.predicted_outage_prob) if (fc and fc.predicted_outage_prob is not None) else 0.0
        los_p = float(fc.predicted_los_to_nlos_prob) if (fc and fc.predicted_los_to_nlos_prob is not None) else 0.0
        pred_snr = fc.predicted_snr_db if fc else None
        iso_snr = state.comm_state.primary_snr_db if state.comm_state else None

        predicted_drop_db = 0.0
        if pred_snr is not None and iso_snr is not None and math.isfinite(pred_snr) and math.isfinite(iso_snr):
            predicted_drop_db = max(0.0, float(iso_snr) - float(pred_snr))

        adv = state.advisory_state
        crit_sensing_ho = bool(
            adv is not None
            and adv.advisory_state == "CRITICAL"
            and adv.handover_recommended is True
            and (adv.decision_confidence or 0.0) >= self.cfg.min_action_confidence
        )
        if adv is not None and adv.advisory_state == "CAUTION":
            rejected.append({
                "action": "SENSING_TRIGGERED_HANDOVER",
                "reason": f"Safety gate blocked: advisory_state=CAUTION ({adv.reason or 'insufficient confidence/margin'}).",
            })

        # 2. Compute expected next-step beam SNRs with damped downward trend
        if beam_snrs_prev is not None:
            delta = np.clip(beam_snrs_t - beam_snrs_prev, -8.0, 0.0)
            est_next_snrs = beam_snrs_t + 0.35 * delta
        else:
            est_next_snrs = beam_snrs_t.copy()

        # First-principles consistency gate: when sensing is high-confidence NORMAL and
        # serving SNR has >=10 dB headroom, do not let an isolated uncorroborated
        # los_to_nlos blip (<0.90) with low deg/outage probs force a premature handover.
        sensing_clear_high_conf = bool(
            adv is not None
            and adv.advisory_state == "NORMAL"
            and (adv.decision_confidence or 0.0) >= 0.70
        )
        strong_serving_headroom = math.isfinite(cur_snr) and cur_snr >= (self.ctrl_cfg.reactive_snr_threshold_db + 10.0)
        uncorroborated_los_blip = (
            sensing_clear_high_conf
            and strong_serving_headroom
            and los_p < 0.90
            and deg_p < 0.35
            and out_p < 0.25
        )
        los_loss_warning = ((los_p >= 0.44 and predicted_drop_db >= 2.0 and not uncorroborated_los_blip) or (los_p >= 0.90) or crit_sensing_ho)
        los_loss_penalty_db = 14.0 * max(los_p, float(adv.predicted_blockage_prob or 0.0) if crit_sensing_ho else 0.0) if los_loss_warning else 0.0
        marginal_penalty_db = 2.5 * out_p if float(np.max(beam_snrs_t[0])) < 12.0 else 0.0
        total_primary_penalty_db = min(16.0, predicted_drop_db + los_loss_penalty_db + marginal_penalty_db)
        if total_primary_penalty_db > 0.0:
            est_next_snrs = est_next_snrs.copy()
            est_next_snrs[0, :] = est_next_snrs[0, :] - total_primary_penalty_db

        # 3. Trajectory-aware beam bonus (confidence-gated only!)
        beam_scores_cur = est_next_snrs[cur_g].copy()
        lead_trk = max(
            state.tracks,
            key=lambda t: (2 if t.status == "CONFIRMED" else 1, {"BOTH": 3, "PRIMARY_ONLY": 2, "BACKUP_ONLY": 1}.get(t.sensor_contribution, 0), t.track_confidence),
        ) if state.tracks else None
        if (
            lead_trk is not None
            and lead_trk.track_confidence >= 0.70
            and lead_trk.predicted_trajectory_m
            and 250 in lead_trk.predicted_trajectory_m
        ):
            p_fut = np.asarray(lead_trk.predicted_trajectory_m[250], dtype=np.float64)
            gnb_p = self.gnb_positions[cur_g]
            # Compute target world azimuth relative to boresight (look_at approximated toward plaza center)
            az_world_deg = float(np.degrees(np.arctan2(p_fut[1] - gnb_p[1], p_fut[0] - gnb_p[0])))
            # Gently downweight beams widely misaligned if beams share near-equal SNR
            for b in self.codebook.beams:
                # Only tiny tie-breaker <= 0.8 dB so true Sionna beam SNR always dominates!
                if b.beam_id < len(beam_scores_cur):
                    align = math.cos(math.radians(min(90.0, self._az_diff_deg(b.azimuth_deg, 0.0))))
                    beam_scores_cur[b.beam_id] += 0.25 * self.cfg.trajectory_beam_weight_db * align * (1.0 if abs(az_world_deg) < 180 else 0.0)

        est_cur_snr = float(est_next_snrs[cur_g, cur_b])
        best_same_beam = int(np.argmax(beam_scores_cur))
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

        actual_critical = (not math.isfinite(cur_snr)) or (cur_snr < self.ctrl_cfg.critical_snr_db)
        imminent_outage = cur_g == 0 and ((out_p >= 0.70 and cur_snr < 12.0) or los_loss_warning)
        emergency = actual_critical or imminent_outage

        # 4. Coordinated Action Scoring & Safety Rejection Tracking
        action = "MAINTAIN"
        target_g = cur_g
        target_b = cur_b

        if crit_sensing_ho:
            bullets.append(
                f"CRITICAL blockage risk={adv.predicted_blockage_prob:.2f} (ttc={adv.estimated_time_to_blockage_s}s); backup LoS={adv.backup_los_prob:.2f}."
            )
        if predicted_drop_db >= 2.0:
            bullets.append(f"Channel ML predicts {predicted_drop_db:.2f} dB forward SNR drop (P_deg={deg_p:.2f}).")

        # Evaluate handover constraints cleanly
        effective_switch_cost = (
            (1.5 + adaptive_margin_offset_db)
            if (cur_g == 0 and los_loss_warning)
            else (self.ctrl_cfg.gnb_switch_cost_db + self.ctrl_cfg.hysteresis_db + adaptive_margin_offset_db)
        )
        gnb_net_gain = best_alt_snr - max(est_cur_snr, best_same_snr - self.ctrl_cfg.beam_switch_cost_db) - effective_switch_cost
        beam_net_gain = best_same_snr - est_cur_snr - self.ctrl_cfg.beam_switch_cost_db

        backup_missing = (state.comm_state is None) or (
            cur_g == 0 and state.comm_state.backup_snr_db is None and not math.isfinite(best_alt_snr)
        )

        if actual_critical:
            if not backup_missing and best_alt_snr > best_same_snr + self.ctrl_cfg.hysteresis_db and self.link_manager.can_switch_gnb(link_state, emergency=True):
                action = "RECOVERY_MODE"
                target_g = best_alt_gnb
                target_b = best_alt_beam
                bullets.append(f"Serving SNR critical ({cur_snr:.2f} dB): emergency failover to {self.gnb_ids[target_g]} B{target_b:02d} (+{best_alt_snr - est_cur_snr:.2f} dB).")
            elif best_same_beam != cur_b and best_same_snr > est_cur_snr + 0.5:
                action = "RECOVERY_MODE"
                target_b = best_same_beam
                bullets.append(f"Serving SNR critical ({cur_snr:.2f} dB): emergency beam realignment to B{target_b:02d}.")
            else:
                action = "RECOVERY_MODE"
                bullets.append(f"Serving SNR critical ({cur_snr:.2f} dB): holding best available beam.")
        else:
            trigger_eval = (
                emergency
                or cur_snr < self.ctrl_cfg.reactive_snr_threshold_db
                or (cur_g == 0 and (los_loss_warning or (predicted_drop_db >= 2.0 and not uncorroborated_los_blip)))
                or (cur_g != 0 and not (deg_p >= self.ctrl_cfg.degradation_prob_threshold or out_p >= 0.45) and best_alt_snr > est_cur_snr + self.ctrl_cfg.gnb_switch_cost_db + self.ctrl_cfg.hysteresis_db)
            )
            if trigger_eval:
                if best_alt_gnb != cur_g and best_alt_snr >= self.ctrl_cfg.reactive_snr_threshold_db and gnb_net_gain > 0.0:
                    if not self.link_manager.can_switch_gnb(link_state, emergency=emergency):
                        rejected_unsafe += 1
                        rejected.append({"action": "SWITCH_LINK", "reason": f"Cooldown/min-dwell active (steps_since_switch={link_state.steps_since_gnb_switch})."})
                    elif backup_missing:
                        rejected_unsafe += 1
                        rejected.append({"action": "SWITCH_LINK", "reason": "Backup link SNR missing; unsafe speculative handover blocked."})
                    else:
                        action = "SWITCH_LINK"
                        target_g = best_alt_gnb
                        target_b = best_alt_beam
                        bullets.append(f"Handover net utility +{gnb_net_gain:.2f} dB (adaptive margin={adaptive_margin_offset_db:.2f} dB) exceeds switching cost -> {self.gnb_ids[target_g]} B{target_b:02d}.")

                if action == "MAINTAIN" and best_same_beam != cur_b and beam_net_gain > 0.0:
                    if self.link_manager.can_switch_beam(link_state, emergency=emergency):
                        action = "CHANGE_BEAM"
                        target_b = best_same_beam
                        bullets.append(f"Beam B{target_b:02d} yields +{beam_net_gain:.2f} dB net gain over B{cur_b:02d}.")
                    else:
                        rejected_unsafe += 1
                        rejected.append({"action": "CHANGE_BEAM", "reason": "Beam dwell constraint prevented oscillation."})

            if action == "MAINTAIN":
                if gnb_net_gain <= 0.0:
                    rejected.append({"action": "SWITCH_LINK", "reason": f"Expected net gain {gnb_net_gain:.2f} dB <= 0 after hysteresis/switching cost."})
                if not bullets:
                    bullets.append(f"Active link {self.gnb_ids[cur_g]} B{cur_b:02d} ({cur_snr:.2f} dB) stable within safety bounds.")

        # 5. Sensing cadence adaptation
        sens_cad, sens_eta, sens_reason = self._select_sensing_schedule(state)
        bullets.append(sens_reason)

        dec_conf = float(adv.decision_confidence) if (adv and adv.decision_confidence is not None) else max(0.5, 1.0 - out_p)
        exec_status = "EXECUTED" if execution_mode == "controlled_auto" else ("SKIPPED_DRY_RUN" if execution_mode == "dry_run" else "ADVISORY_ONLY")

        rec = DecisionRecord(
            decision_id=audit_log.next_id(),
            timestamp_s=state.timestamp_s,
            frame_id=state.frame_id,
            execution_mode=execution_mode,
            state_summary={
                "serving_gnb": self.gnb_ids[cur_g],
                "serving_beam_idx": cur_b,
                "serving_snr_db": round(cur_snr, 2) if math.isfinite(cur_snr) else None,
                "advisory_state": adv.advisory_state if adv else None,
                "track_count": len(state.tracks),
                "lead_track_id": lead_trk.track_id if lead_trk else None,
                "adaptive_margin_offset_db": round(adaptive_margin_offset_db, 2),
            },
            predictions={
                "predicted_degradation_prob": round(deg_p, 3),
                "predicted_outage_prob": round(out_p, 3),
                "predicted_drop_db": round(predicted_drop_db, 2),
                "predicted_blockage_prob": adv.predicted_blockage_prob if adv else None,
                "estimated_time_to_blockage_s": adv.estimated_time_to_blockage_s if adv else None,
            },
            confidence=round(dec_conf, 3),
            uncertainty_m=lead_trk.position_uncertainty_m if lead_trk else None,
            available_actions=avail_actions,
            selected_action=action,
            target_gnb_idx=target_g,
            target_gnb_id=self.gnb_ids[target_g],
            target_beam_idx=target_b,
            recommended_sensing_cadence=sens_cad,
            sensing_overhead_fraction=sens_eta,
            rejected_alternatives=rejected,
            rationale_bullets=bullets,
            execution_status=exec_status,
            decision_latency_ms=round((time.perf_counter() - t0) * 1000.0, 4),
        )
        return rec, rejected_unsafe
