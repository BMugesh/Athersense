"""Phase 8.3.1 three-state sensing advisory (NORMAL/CAUTION/CRITICAL) & decoupled comm control."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence

import numpy as np
import pandas as pd

from controller.controller_evaluation import _count_episodes_and_recovery, _snr_to_throughput_proxy_mbps
from controller.link_manager import LinkState
from controller.predictive_controller import ControllerDecision, PredictiveController
from sensing.fusion.track_fusion import FusedTrackSnapshot
from sensing.ground_truth.visibility_checker import VisibilityChecker
from sensing.prediction.trajectory_predictor import KalmanRolloutPredictor
from simulation.simulation_config import AetherSenseConfig


@dataclass
class HardenedSensingAdvisory:
    """Three-state advisory separating blockage warning from handover execution."""

    timestamp_s: float
    track_id: str
    advisory_state: str                     # "NORMAL" | "CAUTION" | "CRITICAL"
    predicted_pos_m: List[float]
    horizon_s: float
    predicted_blockage_prob: float
    prediction_uncertainty_m: float
    estimated_time_to_blockage_s: Optional[float]
    primary_link_degradation_forecast: float
    backup_link_quality_prob: float
    backup_link_snr_db: Optional[float]
    handover_margin_db: Optional[float]
    switching_cooldown_s: float
    advisory_confidence: float
    source_sensor_info: str
    handover_recommended: bool              # strictly False in NORMAL and CAUTION!
    reason: str


class HardenedBlockageAdvisoryGenerator:
    """Evaluates causal KF rollout uncertainty, time-to-blockage, and backup advantage."""

    def __init__(
        self,
        primary_gnb_pos: Sequence[float],
        backup_gnb_pos: Sequence[float],
        visibility_checker: Optional[VisibilityChecker] = None,
        horizon_s: float = 0.5,
        min_critical_confidence: float = 0.68,
        max_uncertainty_m: float = 8.0,
        min_handover_margin_db: float = 0.0,
    ) -> None:
        self.primary_pos = np.asarray(primary_gnb_pos, dtype=np.float64)
        self.backup_pos = np.asarray(backup_gnb_pos, dtype=np.float64)
        self.vis = visibility_checker or VisibilityChecker()
        self.rollout = KalmanRolloutPredictor(process_accel_std=2.5)
        self.horizon_s = float(horizon_s)
        self.min_critical_confidence = float(min_critical_confidence)
        self.max_uncertainty_m = float(max_uncertainty_m)
        self.min_handover_margin_db = float(min_handover_margin_db)

    def _ray_prob(self, origin: np.ndarray, center: np.ndarray, pos_unc: float) -> float:
        sig_axis = min(pos_unc / np.sqrt(3.0), 8.0)
        offsets = np.array(
            [
                [0.0, 0.0, 0.0],
                [sig_axis, 0.0, 0.0], [-sig_axis, 0.0, 0.0],
                [0.0, sig_axis, 0.0], [0.0, -sig_axis, 0.0],
                [0.0, 0.0, 0.5 * sig_axis], [0.0, 0.0, -0.5 * sig_axis],
            ],
            dtype=np.float64,
        )
        pts = center[None, :] + offsets
        pts[:, 2] = np.maximum(pts[:, 2], 0.5)
        vis_res = self.vis.check_visibility_batch(origin, pts)
        return float(np.mean([1.0 if v["gt_los_visible"] else 0.0 for v in vis_res]))

    def evaluate(
        self,
        track: FusedTrackSnapshot,
        primary_deg_forecast: float = 0.0,
        serving_snr_db: Optional[float] = None,
        backup_snr_db: Optional[float] = None,
        cooldown_remaining_s: float = 0.0,
    ) -> HardenedSensingAdvisory:
        x_cur = np.array(
            [track.est_x_m, track.est_y_m, track.est_z_m, track.est_vx_mps, track.est_vy_mps, track.est_vz_mps],
            dtype=np.float64,
        )
        sp = max(track.pos_std_m / np.sqrt(3.0), 1.0)
        P_cur = np.diag([sp ** 2, sp ** 2, sp ** 2, 4.0, 4.0, 2.0])

        # Horizon forecast
        pred_pos, _, pos_unc = self.rollout.predict_with_uncertainty(x_cur, P_cur, self.horizon_s)
        pred_safe = pred_pos.copy()
        pred_safe[2] = max(pred_safe[2], 0.5)

        prim_los_h = self._ray_prob(self.primary_pos, pred_safe, pos_unc)
        block_prob = 1.0 - prim_los_h
        backup_los_h = self._ray_prob(self.backup_pos, pred_safe, pos_unc)

        # Estimate time to blockage across [0.25, 0.50, 0.75, 1.00, 1.25] s
        ttc_s: Optional[float] = None
        for h in (0.25, 0.50, 0.75, 1.00, 1.25):
            ph, _, uh = self.rollout.predict_with_uncertainty(x_cur, P_cur, h)
            ph[2] = max(ph[2], 0.5)
            bp = 1.0 - self._ray_prob(self.primary_pos, ph, uh)
            if bp >= 0.50:
                ttc_s = h
                break

        ho_margin = (
            float(backup_snr_db - serving_snr_db)
            if (backup_snr_db is not None and serving_snr_db is not None)
            else None
        )
        conf = float(track.confidence * (0.6 if track.status != "CONFIRMED" else 1.0))

        trustworthy = (
            track.status == "CONFIRMED"
            and conf >= self.min_critical_confidence
            and pos_unc <= self.max_uncertainty_m
        )
        backup_viable = (
            backup_los_h >= 0.60
            and (ho_margin is None or ho_margin >= self.min_handover_margin_db or (serving_snr_db is not None and serving_snr_db < 12.0))
        )
        imminent_block = (block_prob >= 0.70) and (ttc_s is not None and ttc_s <= 0.75)
        any_warning = (block_prob >= 0.35) or (ttc_s is not None)

        if not any_warning:
            state = "NORMAL"
            handover = False
            reason = f"Path clear (+{self.horizon_s:.2f}s block_p={block_prob:.2f})."
        elif trustworthy and imminent_block and backup_viable and cooldown_remaining_s <= 0.0 and primary_deg_forecast >= 0.35:
            state = "CRITICAL"
            handover = True
            reason = (
                f"CRITICAL blockage in ~{ttc_s:.2f}s (block_p={block_prob:.2f}, "
                f"backup_los={backup_los_h:.2f}, margin={ho_margin if ho_margin is not None else 0.0:.2f}dB)."
            )
        else:
            state = "CAUTION"
            handover = False  # CAUTION NEVER triggers automatic handover!
            if not trustworthy:
                reason = f"CAUTION: uncertainty/confidence gate blocked handover (conf={conf:.2f}, unc={pos_unc:.1f}m)."
            elif not backup_viable:
                reason = f"CAUTION: blockage risk (block_p={block_prob:.2f}) but backup link lacks LoS/SNR advantage (bk_los={backup_los_h:.2f})."
            elif cooldown_remaining_s > 0.0:
                reason = f"CAUTION: blockage risk during cooldown ({cooldown_remaining_s:.2f}s remaining)."
            else:
                reason = f"CAUTION: early blockage warning (block_p={block_prob:.2f}, ttc={ttc_s}, ml_deg={primary_deg_forecast:.2f}); monitoring only."

        return HardenedSensingAdvisory(
            timestamp_s=track.timestamp_s,
            track_id=track.track_id,
            advisory_state=state,
            predicted_pos_m=[round(float(v), 3) for v in pred_pos],
            horizon_s=self.horizon_s,
            predicted_blockage_prob=round(block_prob, 3),
            prediction_uncertainty_m=round(pos_unc, 3),
            estimated_time_to_blockage_s=ttc_s,
            primary_link_degradation_forecast=round(float(primary_deg_forecast), 3),
            backup_link_quality_prob=round(backup_los_h, 3),
            backup_link_snr_db=round(float(backup_snr_db), 2) if backup_snr_db is not None else None,
            handover_margin_db=round(ho_margin, 2) if ho_margin is not None else None,
            switching_cooldown_s=round(float(cooldown_remaining_s), 2),
            advisory_confidence=round(conf, 3),
            source_sensor_info=track.sensor_contribution,
            handover_recommended=handover,
            reason=reason,
        )


def step_controller_stage_d(
    ctrl: PredictiveController,
    state: LinkState,
    step_idx: int,
    timestamp_s: float,
    beam_snrs_t: np.ndarray,
    beam_snrs_prev: Optional[np.ndarray],
    pred_degradation_prob: float,
    pred_outage_prob: float,
    pred_link_quality: float,
    pred_los_to_nlos_prob: float,
    pred_snr_db: Optional[float],
    cur_iso_snr_db: Optional[float],
    advisory: Optional[HardenedSensingAdvisory],
    policy_mode: str,
) -> ControllerDecision:
    """Execute one of 3 comm control modes without allowing CAUTION to trigger handover."""
    eff_los_loss = float(pred_los_to_nlos_prob)
    eff_deg = float(pred_degradation_prob)
    note = ""

    if advisory is not None:
        if policy_mode == "confidence_gated_sensing_predictive":
            if advisory.advisory_state == "CRITICAL" and advisory.handover_recommended:
                eff_los_loss = max(eff_los_loss, float(advisory.predicted_blockage_prob))
                eff_deg = max(eff_deg, 0.75 * float(advisory.predicted_blockage_prob))
                note = f" [CRITICAL Handover Trigger: blk={advisory.predicted_blockage_prob:.2f}]"
            elif advisory.advisory_state == "CAUTION":
                note = f" [CAUTION Log-Only: {advisory.reason}]"
        elif policy_mode == "sensing_advisory_no_handover":
            note = f" [Advisory-Monitor({advisory.advisory_state}): {advisory.reason}]"

    dec = ctrl.step(
        state=state, step_idx=step_idx, timestamp_s=timestamp_s,
        beam_snrs_t=beam_snrs_t, beam_snrs_prev=beam_snrs_prev,
        pred_degradation_prob=eff_deg, pred_outage_prob=pred_outage_prob,
        pred_link_quality=pred_link_quality, pred_los_to_nlos_prob=eff_los_loss,
        pred_snr_db=pred_snr_db, cur_iso_snr_db=cur_iso_snr_db,
    )
    if note:
        dec.reason += note
    return dec


def evaluate_three_comm_policies(
    comm_df: pd.DataFrame,
    beam_snrs: np.ndarray,
    gnb_ids: List[str],
    ml_preds_by_sid: Dict[int, Dict[str, float]],
    tracks_by_frame: Dict[int, List[FusedTrackSnapshot]],
    config: AetherSenseConfig,
    adv_gen: HardenedBlockageAdvisoryGenerator,
    dt_s: float = 0.25,
) -> Dict[str, Any]:
    """Compare comm_only, sensing_advisory_no_handover, and confidence_gated_sensing_predictive."""
    n_t = len(comm_df)
    t0 = min(int(config.ml.history_steps) - 1, max(0, n_t - 2))
    init_beam = int(np.argmax(beam_snrs[t0, 0]))
    raw_deg = comm_df["degradation_label"].to_numpy(dtype=bool)
    modes = ("comm_only_predictive", "sensing_advisory_no_handover", "confidence_gated_sensing_predictive")

    results: Dict[str, Any] = {}
    for mode in modes:
        ctrl = PredictiveController(gnb_ids, config.controller)
        state = ctrl.link_manager.init_state(0, init_beam)
        snrs, outs, degs, tps = [], [], [], []
        advisories: List[Dict[str, Any]] = []
        state_counts = {"NORMAL": 0, "CAUTION": 0, "CRITICAL": 0}
        false_int = total_int = unnec_ho = 0
        caution_ho_count = 0

        for t in range(t0, n_t - 1):
            sid = int(comm_df.loc[t, "sample_id"])
            ts = float(comm_df.loc[t, "timestamp_s"])
            cur_snr = float(beam_snrs[t, state.serving_gnb_idx, state.serving_beam_idx])
            is_out = (not np.isfinite(cur_snr)) or (cur_snr < config.link_budget.snr_outage_threshold_db)
            is_deg = is_out or (cur_snr < config.link_budget.snr_degradation_threshold_db)
            snrs.append(cur_snr); outs.append(is_out); degs.append(is_deg)
            tps.append(_snr_to_throughput_proxy_mbps(cur_snr, config.bandwidth_hz, config.link_budget.snr_outage_threshold_db))

            pinfo = ml_preds_by_sid.get(
                sid, {"deg_prob": 0.0, "out_prob": 0.0, "lq_pred": 0.5, "los_loss_prob": 0.0, "pred_snr_db": None}
            )
            cur_iso = float(comm_df.loc[t, "snr_proxy_db"]) if np.isfinite(comm_df.loc[t, "snr_proxy_db"]) else None

            adv: Optional[HardenedSensingAdvisory] = None
            snaps = tracks_by_frame.get(t, [])
            if mode != "comm_only_predictive" and snaps:
                bk_idx = 1 if len(gnb_ids) > 1 else 0
                bk_snr = float(np.max(beam_snrs[t, bk_idx]))
                cd_steps = max(0, ctrl.link_manager.cooldown_steps - state.steps_since_gnb_switch)
                cd_rem = cd_steps * dt_s
                adv = adv_gen.evaluate(
                    snaps[0],
                    primary_deg_forecast=max(pinfo["deg_prob"], pinfo["los_loss_prob"]),
                    serving_snr_db=cur_snr,
                    backup_snr_db=bk_snr,
                    cooldown_remaining_s=cd_rem,
                )
                state_counts[adv.advisory_state] += 1
                advisories.append(adv.__dict__)

            dec = step_controller_stage_d(
                ctrl, state, t, ts, beam_snrs[t], beam_snrs[t - 1] if t > 0 else None,
                pinfo["deg_prob"], pinfo["out_prob"], pinfo["lq_pred"],
                pinfo["los_loss_prob"], pinfo["pred_snr_db"], cur_iso,
                adv, policy_mode=mode,
            )
            if adv is not None and adv.advisory_state == "CAUTION" and dec.action == "SWITCH_LINK":
                # Track whether CAUTION triggered an automatic handover (only possible if ML itself requested it)
                if mode == "confidence_gated_sensing_predictive":
                    caution_ho_count += int(adv.handover_recommended)
            if dec.action in ("CHANGE_BEAM", "SWITCH_LINK", "RECOVERY_MODE"):
                total_int += 1
                win_end = min(n_t, t + 3)
                if not np.any(raw_deg[t:win_end]) and cur_snr >= config.link_budget.snr_degradation_threshold_db:
                    false_int += 1
                    if dec.action == "SWITCH_LINK":
                        unnec_ho += 1

        last_snr = float(beam_snrs[n_t - 1, state.serving_gnb_idx, state.serving_beam_idx])
        last_out = (not np.isfinite(last_snr)) or (last_snr < config.link_budget.snr_outage_threshold_db)
        last_deg = last_out or (last_snr < config.link_budget.snr_degradation_threshold_db)
        snrs.append(last_snr); outs.append(last_out); degs.append(last_deg)
        tps.append(_snr_to_throughput_proxy_mbps(last_snr, config.bandwidth_hz, config.link_budget.snr_outage_threshold_db))

        ep = _count_episodes_and_recovery(np.asarray(outs, dtype=bool), dt_s)
        results[mode] = {
            "outage_duration_s": ep["duration_s"],
            "outage_events": ep["event_count"],
            "degradation_duration_s": round(float(np.sum(degs) * dt_s), 3),
            "mean_snr_db": round(float(np.mean(snrs)), 4),
            "p10_snr_db": round(float(np.percentile(snrs, 10)), 4),
            "mean_throughput_mbps": round(float(np.mean(tps)), 2),
            "beam_switches": int(state.beam_switch_count),
            "link_switches": int(state.gnb_switch_count),
            "total_interventions": int(total_int),
            "unnecessary_handovers": int(unnec_ho),
            "false_interventions": int(false_int),
            "caution_auto_handover_count": int(caution_ho_count),
            "advisory_state_counts": state_counts,
            "advisories": advisories,
        }
    return results
