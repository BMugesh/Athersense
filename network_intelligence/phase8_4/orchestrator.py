"""Seven-stage closed-loop orchestrator: OBSERVE -> ESTIMATE -> PREDICT -> DECIDE -> EXECUTE -> VERIFY -> ADAPT."""

from __future__ import annotations

import copy
import time
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional

import numpy as np

from controller.link_manager import LinkState
from sensing.fusion.track_fusion import FusedTrackSnapshot
from sensing.phase8_3_1.hardened_advisory import HardenedBlockageAdvisoryGenerator, HardenedSensingAdvisory
from network_intelligence.phase8_4.decision_engine import AdaptiveDecisionEngine
from network_intelligence.phase8_4.decision_log import ActionOutcomeRecord, DecisionAuditLog, DecisionRecord
from network_intelligence.phase8_4.safety_and_verification import (
    apply_rf_geometry_consistency,
    filter_and_rank_tracks,
)
from network_intelligence.phase8_4.state_estimator import StateEstimator
from network_intelligence.phase8_4.unified_state import SensingResourceState, UnifiedNetworkState


@dataclass
class OrchestratorStepResult:
    """Complete immutable output for one 7-stage orchestration tick."""

    unified_state: UnifiedNetworkState
    decision_record: DecisionRecord
    rejected_unsafe_count: int
    rolled_back: bool
    adaptive_margin_offset_db: float


class ClosedLoopOrchestrator:
    """Executes OBSERVE->ESTIMATE->PREDICT->DECIDE->EXECUTE->VERIFY->ADAPT cleanly."""

    def __init__(
        self,
        decision_engine: AdaptiveDecisionEngine,
        state_estimator: Optional[StateEstimator] = None,
        advisory_gen: Optional[HardenedBlockageAdvisoryGenerator] = None,
        audit_log: Optional[DecisionAuditLog] = None,
        execution_mode: str = "controlled_auto",  # "dry_run" | "advisory_only" | "controlled_auto"
    ) -> None:
        if execution_mode not in ("dry_run", "advisory_only", "controlled_auto"):
            raise ValueError(f"Unsupported execution_mode: {execution_mode}")
        self.engine = decision_engine
        self.estimator = state_estimator or StateEstimator()
        self.advisory_gen = advisory_gen
        self.audit_log = audit_log or DecisionAuditLog(maxlen=500)
        self.execution_mode = execution_mode

        # Bounded adaptive state & verification tracking
        self.adaptive_margin_offset_db: float = 0.0
        self.recent_outcomes: List[ActionOutcomeRecord] = []
        self._pending_verify: Optional[Dict[str, Any]] = None
        self._current_sensing_res = SensingResourceState(active_rx_nodes=["gNB_primary", "gNB_backup"])

    def _verify_and_adapt(
        self,
        timestamp_s: float,
        cur_snr_db: float,
        outage_threshold_db: float,
        beam_snrs_t: Optional[np.ndarray] = None,
    ) -> None:
        """Stages 6 & 7: VERIFY previous executed action outcome with counterfactual & horizon window."""
        if self._pending_verify is None:
            return
        pv = self._pending_verify
        prev_rec = pv["rec"]
        pre_snr = float(pv["pre_snr"])
        prev_g = int(pv["prev_g"])
        prev_b = int(pv["prev_b"])
        pv["steps_elapsed"] += 1

        delta_snr = float(cur_snr_db - pre_snr) if (np.isfinite(cur_snr_db) and np.isfinite(pre_snr)) else None
        outage_occ = (not np.isfinite(cur_snr_db)) or (cur_snr_db < outage_threshold_db)

        cf_snr: Optional[float] = None
        cf_gain: Optional[float] = None
        env_shift: Optional[float] = None
        if beam_snrs_t is not None and 0 <= prev_g < beam_snrs_t.shape[0] and 0 <= prev_b < beam_snrs_t.shape[1]:
            raw_cf = float(beam_snrs_t[prev_g, prev_b])
            if np.isfinite(raw_cf):
                cf_snr = raw_cf
                if np.isfinite(cur_snr_db):
                    cf_gain = float(cur_snr_db - raw_cf)
                    pv["best_cf_gain"] = cf_gain if pv["best_cf_gain"] is None else max(pv["best_cf_gain"], cf_gain)
                if np.isfinite(pre_snr):
                    env_shift = float(raw_cf - pre_snr)

        pv["any_outage"] = pv["any_outage"] or outage_occ
        horizon_steps = int(pv["horizon_steps"])

        # For proactive SWITCH_LINK without outage, wait up to horizon_steps (1.0 s) so
        # pre-blockage lead time isn't misjudged at t+1 before blockage onset.
        if prev_rec.selected_action == "SWITCH_LINK" and not outage_occ and pv["steps_elapsed"] < horizon_steps:
            return

        self._pending_verify = None
        eff_gain = pv["best_cf_gain"] if (prev_rec.selected_action == "SWITCH_LINK" and pv["best_cf_gain"] is not None) else delta_snr

        if prev_rec.selected_action == "RECOVERY_MODE":
            label = "RECOVERY_FAILED" if outage_occ else "RECOVERY_SUCCESS"
        elif prev_rec.selected_action == "CHANGE_BEAM" and outage_occ and env_shift is not None and env_shift <= -5.0:
            # External physical LoS->NLoS blockage degraded the prior beam simultaneously
            label = "NEUTRAL"
        elif outage_occ or pv["any_outage"]:
            label = "REGRESSED"
        elif eff_gain is not None and eff_gain >= 0.5:
            label = "IMPROVED"
        elif eff_gain is not None and eff_gain <= -1.5:
            label = "REGRESSED"
        else:
            label = "NEUTRAL"

        adapt_note: Optional[str] = None
        if prev_rec.selected_action == "SWITCH_LINK":
            ref_d = eff_gain if eff_gain is not None else (delta_snr or 0.0)
            if label == "REGRESSED":
                # Conservative hysteresis tightening: require +0.75 dB more advantage next handover (max +4.0 dB)
                old_m = self.adaptive_margin_offset_db
                self.adaptive_margin_offset_db = min(self.engine.cfg.max_adaptive_margin_db, round(old_m + 0.75, 3))
                adapt_note = f"Handover regressed ({ref_d:.2f} dB): increased margin {old_m:.2f}->{self.adaptive_margin_offset_db:.2f} dB."
            elif label == "IMPROVED" and self.adaptive_margin_offset_db > 0.0:
                old_m = self.adaptive_margin_offset_db
                self.adaptive_margin_offset_db = max(self.engine.cfg.min_adaptive_margin_db, round(old_m - 0.25, 3))
                adapt_note = f"Handover improved (+{ref_d:.2f} dB): relaxed margin {old_m:.2f}->{self.adaptive_margin_offset_db:.2f} dB."

        outcome = ActionOutcomeRecord(
            verified_at_timestamp_s=float(timestamp_s),
            pre_action_snr_db=round(float(pre_snr), 2) if np.isfinite(pre_snr) else None,
            post_action_snr_db=round(float(cur_snr_db), 2) if np.isfinite(cur_snr_db) else None,
            delta_snr_db=round(delta_snr, 2) if delta_snr is not None else None,
            outage_occurred=bool(outage_occ or pv["any_outage"]),
            outcome_label=label,
            adaptation_applied=adapt_note,
            counterfactual_snr_db=round(cf_snr, 2) if cf_snr is not None else None,
            counterfactual_gain_db=round(eff_gain, 2) if eff_gain is not None else None,
            environmental_shift_db=round(env_shift, 2) if env_shift is not None else None,
        )
        prev_rec.post_action_verification = outcome
        self.recent_outcomes = (self.recent_outcomes + [outcome])[-20:]

    def step(
        self,
        frame_id: int,
        timestamp_s: float,
        link_state: LinkState,
        beam_snrs_t: np.ndarray,
        beam_snrs_prev: Optional[np.ndarray],
        comm_obs: Optional[Dict[str, Any]] = None,
        comm_timestamp_s: Optional[float] = None,
        fused_tracks: Optional[List[FusedTrackSnapshot]] = None,
        sensing_timestamp_s: Optional[float] = None,
        ml_forecast: Optional[Dict[str, Any]] = None,
        outage_threshold_db: float = 3.0,
        execute_hook: Optional[Callable[[DecisionRecord, LinkState], None]] = None,
    ) -> OrchestratorStepResult:
        """Run one deterministic closed-loop orchestration cycle."""
        cur_snr_now = float(beam_snrs_t[link_state.serving_gnb_idx, link_state.serving_beam_idx])

        # Stage 6 & 7: Verify prior step's action and adapt margins cleanly before deciding next step
        self._verify_and_adapt(timestamp_s, cur_snr_now, outage_threshold_db, beam_snrs_t=beam_snrs_t)

        # Stage 3 (Ghost-filtered Sensing Blockage Predict + RF-geometry consistency)
        adv: Optional[HardenedSensingAdvisory] = None
        safe_tracks = list(fused_tracks or [])
        if self.advisory_gen is not None and safe_tracks:
            assessment = filter_and_rank_tracks(
                safe_tracks,
                vis_checker=self.advisory_gen.vis,
                primary_pos=self.advisory_gen.primary_pos,
                backup_pos=self.advisory_gen.backup_pos,
            )
            if assessment.valid_tracks:
                safe_tracks = assessment.valid_tracks
                bk_idx = 1 if beam_snrs_t.shape[0] > 1 else 0
                bk_snr = float(np.max(beam_snrs_t[bk_idx]))
                prim_best_snr = float(np.max(beam_snrs_t[0]))
                deg_f = max(
                    float(ml_forecast.get("deg_prob", 0.0)) if ml_forecast else 0.0,
                    float(ml_forecast.get("los_loss_prob", 0.0)) if ml_forecast else 0.0,
                )
                cd_rem = max(0, self.engine.link_manager.cooldown_steps - int(link_state.steps_since_gnb_switch)) * 0.25
                adv = self.advisory_gen.evaluate(
                    safe_tracks[0],
                    primary_deg_forecast=deg_f,
                    serving_snr_db=cur_snr_now if np.isfinite(cur_snr_now) else None,
                    backup_snr_db=bk_snr if np.isfinite(bk_snr) else None,
                    cooldown_remaining_s=cd_rem,
                )
                adv = apply_rf_geometry_consistency(
                    adv,
                    safe_tracks[0],
                    vis_checker=self.advisory_gen.vis,
                    primary_pos=self.advisory_gen.primary_pos,
                    primary_best_snr_db=prim_best_snr if np.isfinite(prim_best_snr) else None,
                    deg_prob=float(ml_forecast.get("deg_prob", 0.0)) if ml_forecast else 0.0,
                )
            else:
                safe_tracks = []

        # Stage 1 & 2: OBSERVE + ESTIMATE
        u_state = self.estimator.estimate(
            timestamp_s=timestamp_s,
            frame_id=frame_id,
            trajectory_id=str(comm_obs.get("trajectory_id", "unknown")) if comm_obs else "unknown",
            source_mode="CLOSED_LOOP_SIM",
            fused_tracks=safe_tracks if fused_tracks is not None else None,
            sensing_timestamp_s=sensing_timestamp_s,
            comm_obs=comm_obs,
            comm_timestamp_s=comm_timestamp_s,
            ml_forecast=ml_forecast,
            link_state=link_state,
            link_manager=self.engine.link_manager,
            policy_mode=f"closed_loop_{self.execution_mode}",
            advisory=adv,
            sensing_resource=copy.deepcopy(self._current_sensing_res),
        )

        # Stage 4: DECIDE
        dec, rej_unsafe = self.engine.decide(
            state=u_state,
            link_state=link_state,
            beam_snrs_t=beam_snrs_t,
            beam_snrs_prev=beam_snrs_prev,
            audit_log=self.audit_log,
            execution_mode=self.execution_mode,
            adaptive_margin_offset_db=self.adaptive_margin_offset_db,
        )

        # Stage 5: EXECUTE (with atomic rollback guarantee on failure)
        rolled_back = False
        t_ex0 = time.perf_counter()
        if self.execution_mode == "controlled_auto":
            saved_ls_hist_len = len(link_state.history)
            saved_ls_fields = {k: v for k, v in link_state.__dict__.items() if k != "history"}
            try:
                if execute_hook is not None:
                    execute_hook(dec, link_state)
                if dec.target_gnb_idx is not None and dec.target_beam_idx is not None:
                    self.engine.link_manager.apply_action(
                        link_state,
                        action=dec.selected_action,
                        target_gnb_idx=dec.target_gnb_idx,
                        target_beam_idx=dec.target_beam_idx,
                        reason="; ".join(dec.rationale_bullets),
                        step_idx=frame_id,
                        timestamp_s=timestamp_s,
                        measured_snr_db=cur_snr_now if np.isfinite(cur_snr_now) else float("nan"),
                    )
                self._current_sensing_res = SensingResourceState(
                    active_rx_nodes=["gNB_primary", "gNB_backup"],
                    aoa_mode="music_2d" if dec.recommended_sensing_cadence == "PRIORITY_HIGH_CONF" else "bartlett",
                    cadence_mode=dec.recommended_sensing_cadence,
                    sensing_overhead_fraction=dec.sensing_overhead_fraction,
                )
                if dec.selected_action in ("CHANGE_BEAM", "SWITCH_LINK", "RECOVERY_MODE"):
                    self._pending_verify = {
                        "rec": dec,
                        "pre_snr": cur_snr_now,
                        "prev_g": saved_ls_fields["serving_gnb_idx"],
                        "prev_b": saved_ls_fields["serving_beam_idx"],
                        "steps_elapsed": 0,
                        "horizon_steps": 4 if dec.selected_action == "SWITCH_LINK" else 1,
                        "best_cf_gain": None,
                        "any_outage": False,
                    }
            except Exception as exc:
                # Atomic O(1) rollback leaving controller state completely consistent without O(T^2) deepcopy
                link_state.__dict__.update(saved_ls_fields)
                del link_state.history[saved_ls_hist_len:]
                dec.execution_status = "ROLLED_BACK"
                dec.rationale_bullets.append(f"Execution failed ({exc}); LinkState atomically rolled back.")
                rolled_back = True
        dec.action_execution_latency_ms = round((time.perf_counter() - t_ex0) * 1000.0, 4)

        self.audit_log.append(dec)
        return OrchestratorStepResult(
            unified_state=u_state,
            decision_record=dec,
            rejected_unsafe_count=rej_unsafe,
            rolled_back=rolled_back,
            adaptive_margin_offset_db=self.adaptive_margin_offset_db,
        )
