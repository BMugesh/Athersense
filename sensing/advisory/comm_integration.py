"""Sensing-assisted predictive communication control wrapper & comparative benchmark."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd

from controller.controller_evaluation import _count_episodes_and_recovery, _snr_to_throughput_proxy_mbps
from controller.link_manager import LinkState
from controller.predictive_controller import ControllerDecision, PredictiveController
from sensing.advisory.blockage_advisory import SensingAdvisory
from simulation.simulation_config import AetherSenseConfig


def step_controller_with_sensing_advisory(
    ctrl: PredictiveController,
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
    sensing_advisory: Optional[SensingAdvisory] = None,
) -> ControllerDecision:
    """Augment predictive controller inputs with uncertainty-gated sensing blockage advisory.

    Does NOT allow uncertain sensing estimates to trigger handovers (`recommended_caution` must be True).
    """
    eff_los_loss_prob = float(pred_los_to_nlos_prob)
    eff_deg_prob = float(pred_degradation_prob)
    adv_note = ""

    if sensing_advisory is not None and sensing_advisory.recommended_caution:
        # Boost impending LoS-loss warning only when backup has LoS & geometric blockage prob >= 0.5
        eff_los_loss_prob = max(eff_los_loss_prob, float(sensing_advisory.potential_blockage_prob))
        eff_deg_prob = max(eff_deg_prob, 0.70 * float(sensing_advisory.potential_blockage_prob))
        adv_note = f" [SensingAdvisory: block_p={sensing_advisory.potential_blockage_prob:.2f}]"

    dec = ctrl.step(
        state=state,
        step_idx=step_idx,
        timestamp_s=timestamp_s,
        beam_snrs_t=beam_snrs_t,
        beam_snrs_prev=beam_snrs_prev,
        pred_degradation_prob=eff_deg_prob,
        pred_outage_prob=pred_outage_prob,
        pred_link_quality=pred_link_quality,
        pred_los_to_nlos_prob=eff_los_loss_prob,
        pred_snr_db=pred_snr_db,
        cur_iso_snr_db=cur_iso_snr_db,
    )
    if adv_note:
        dec.reason = dec.reason + adv_note
    return dec


def evaluate_comm_vs_sensing_advisory(
    comm_df: pd.DataFrame,
    beam_snrs: np.ndarray,
    gnb_ids: List[str],
    ml_preds_by_sid: Dict[int, Dict[str, float]],
    advisory_by_frame: Dict[int, SensingAdvisory],
    config: AetherSenseConfig,
    dt_s: float = 0.25,
) -> Dict[str, Any]:
    """Compare comm-only PredictiveController vs. sensing-advisory-assisted PredictiveController."""
    n_t = len(comm_df)
    t0 = min(int(config.ml.history_steps) - 1, max(0, n_t - 2))
    init_beam = int(np.argmax(beam_snrs[t0, 0]))
    raw_deg = comm_df["degradation_label"].to_numpy(dtype=bool)

    results = {}
    for mode_name in ("comm_only_predictive", "sensing_assisted_predictive"):
        ctrl = PredictiveController(gnb_ids, config.controller)
        state = ctrl.link_manager.init_state(0, init_beam)
        snrs, outs, degs, tps = [], [], [], []
        false_int = 0
        total_int = 0
        actions = []

        for t in range(t0, n_t - 1):
            sid = int(comm_df.loc[t, "sample_id"])
            ts = float(comm_df.loc[t, "timestamp_s"])
            cur_snr = float(beam_snrs[t, state.serving_gnb_idx, state.serving_beam_idx])
            is_out = (not np.isfinite(cur_snr)) or (cur_snr < config.link_budget.snr_outage_threshold_db)
            is_deg = is_out or (cur_snr < config.link_budget.snr_degradation_threshold_db)
            snrs.append(cur_snr)
            outs.append(is_out)
            degs.append(is_deg)
            tps.append(_snr_to_throughput_proxy_mbps(cur_snr, config.bandwidth_hz, config.link_budget.snr_outage_threshold_db))

            pinfo = ml_preds_by_sid.get(
                sid, {"deg_prob": 0.0, "out_prob": 0.0, "lq_pred": 0.5, "los_loss_prob": 0.0, "pred_snr_db": None}
            )
            cur_iso = float(comm_df.loc[t, "snr_proxy_db"]) if np.isfinite(comm_df.loc[t, "snr_proxy_db"]) else None
            adv = advisory_by_frame.get(t) if mode_name == "sensing_assisted_predictive" else None

            dec = step_controller_with_sensing_advisory(
                ctrl, state, t, ts, beam_snrs[t], beam_snrs[t - 1] if t > 0 else None,
                pinfo["deg_prob"], pinfo["out_prob"], pinfo["lq_pred"],
                pinfo["los_loss_prob"], pinfo["pred_snr_db"], cur_iso,
                sensing_advisory=adv,
            )
            actions.append({"frame_id": t, "timestamp_s": ts, "action": dec.action, "gnb": state.serving_gnb_id, "beam": state.serving_beam_idx, "snr_db": cur_snr, "reason": dec.reason})
            if dec.action in ("CHANGE_BEAM", "SWITCH_LINK", "RECOVERY_MODE"):
                total_int += 1
                win_end = min(n_t, t + 3)
                if not np.any(raw_deg[t:win_end]) and cur_snr >= config.link_budget.snr_degradation_threshold_db:
                    false_int += 1

        last_snr = float(beam_snrs[n_t - 1, state.serving_gnb_idx, state.serving_beam_idx])
        last_out = (not np.isfinite(last_snr)) or (last_snr < config.link_budget.snr_outage_threshold_db)
        last_deg = last_out or (last_snr < config.link_budget.snr_degradation_threshold_db)
        snrs.append(last_snr); outs.append(last_out); degs.append(last_deg)
        tps.append(_snr_to_throughput_proxy_mbps(last_snr, config.bandwidth_hz, config.link_budget.snr_outage_threshold_db))

        ep = _count_episodes_and_recovery(np.asarray(outs, dtype=bool), dt_s)
        results[mode_name] = {
            "outage_duration_s": ep["duration_s"],
            "outage_events": ep["event_count"],
            "degradation_duration_s": float(np.sum(degs) * dt_s),
            "mean_snr_db": round(float(np.mean(snrs)), 4),
            "p10_snr_db": round(float(np.percentile(snrs, 10)), 4),
            "mean_throughput_mbps": round(float(np.mean(tps)), 2),
            "beam_switches": int(state.beam_switch_count),
            "link_switches": int(state.gnb_switch_count),
            "total_interventions": int(total_int),
            "false_interventions": int(false_int),
            "trace": actions,
        }
    return results
