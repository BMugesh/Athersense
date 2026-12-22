"""Risk forecasting, physically grounded path/AP/beam optimization, deterministic safety gate & counterfactual verifier."""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Dict, List, Optional, Sequence, Tuple

from indoor_wifi.contracts import (
    AccessPointConfig,
    ControlDecision,
    CounterfactualOutcome,
    HumanActor,
    IndoorObstacle,
    IndoorTrack,
    PathCandidate,
    RiskForecast,
    RoomLayout,
)
from indoor_wifi.physics_csi import (
    _point_to_segment_distance_and_t,
    best_beam_for_path,
    compute_room_paths,
    evaluate_link_snr_db,
)


@dataclass
class SafetyConfig:
    """Deterministic control safety thresholds (no LLM inside control loop)."""

    min_confidence: float = 0.55
    switch_hysteresis_db: float = 2.0
    risk_trigger_prob: float = 0.45
    min_dwell_steps: int = 2
    cooldown_steps: int = 3
    max_prediction_age_s: float = 0.75
    outage_snr_db: float = 5.0
    ap_switch_cost_db: float = 2.5
    beam_switch_cost_db: float = 0.8
    load_penalty_per_device_db: float = 1.6
    uncertainty_penalty_weight: float = 0.7


@dataclass
class DeviceLinkState:
    client_id: str
    serving_ap_id: str
    serving_beam_idx: int
    serving_path_type: str = "DIRECT"
    steps_on_link: int = 10
    cooldown_remaining: int = 0


def forecast_link_risk(
    *,
    timestamp_s: float,
    horizon_s: float,
    layout: RoomLayout,
    ap: AccessPointConfig,
    client_id: str,
    client_pos: Tuple[float, float],
    tracks: Sequence[IndoorTrack],
    cur_snr_db: float,
    extra_obstacles: Sequence[IndoorObstacle] = (),
    include_reflections: bool = True,
) -> RiskForecast:
    """Associate EKF-tracked moving objects with AP propagation paths (strictly causal)."""
    paths = compute_room_paths(
        layout=layout,
        ap_pos=ap.position_m,
        client_pos=client_pos,
        actors=(),
        extra_obstacles=extra_obstacles,
        carrier_freq_hz=ap.carrier_freq_hz,
        include_reflections=include_reflections,
    )
    direct = paths[0]
    confirmed = [t for t in tracks if t.lifecycle_state in ("CONFIRMED", "COASTING")]

    max_obs_prob = 0.0
    max_drop_db = 0.0
    persistent = False
    max_std_m = 0.35

    for tr in confirmed:
        pred_pos = (
            tr.position_m[0] + tr.velocity_mps[0] * horizon_s,
            tr.position_m[1] + tr.velocity_mps[1] * horizon_s,
        )
        d_now, _ = _point_to_segment_distance_and_t(tr.position_m, direct.segments[0][0], direct.segments[0][1])
        d_fut, _ = _point_to_segment_distance_and_t(pred_pos, direct.segments[0][0], direct.segments[0][1])
        speed = math.hypot(tr.velocity_mps[0], tr.velocity_mps[1])
        sigma = max(0.28, tr.position_std_m + 0.15 * horizon_s)
        max_std_m = max(max_std_m, sigma)

        # Evaluate probability that predicted body enters direct Fresnel corridor
        p_hit = math.exp(-0.5 * (max(0.0, d_fut - 0.25) / sigma) ** 2)
        if d_now < 0.65 and speed < 0.25:
            persistent = True
            p_hit = max(p_hit, 0.92)
        elif d_fut < 0.55 and speed < 0.6:
            persistent = True

        max_obs_prob = max(max_obs_prob, p_hit)
        max_drop_db = max(max_drop_db, p_hit * 12.0)

    # Also account for static obstacle blockage already present on direct path
    if direct.obstacle_loss_db >= 10.0:
        max_obs_prob = max(max_obs_prob, 0.85)
        persistent = True

    pred_snr = cur_snr_db - max_drop_db * (0.35 if direct.human_loss_db >= 4.0 else 0.9)
    unc_db = min(8.0, 1.0 + max_std_m * 2.5)
    outage_prob = 1.0 / (1.0 + math.exp((pred_snr - 5.0) / max(unc_db, 0.8)))
    conf = float(max(0.35, min(0.98, 0.94 - 0.18 * max_std_m)))

    return RiskForecast(
        timestamp_s=timestamp_s,
        horizon_s=horizon_s,
        client_id=client_id,
        ap_id=ap.ap_id,
        obstructed_prob=round(float(max_obs_prob), 4),
        predicted_snr_db=round(float(pred_snr), 3),
        expected_snr_drop_db=round(float(max_drop_db), 3),
        outage_prob=round(float(outage_prob), 4),
        persistent_blockage=persistent,
        uncertainty_db=round(float(unc_db), 3),
        confidence=round(conf, 4),
        valid=True,
        model_name="indoor_ekf_fresnel_risk_v1",
    )


def optimize_indoor_candidates(
    *,
    layout: RoomLayout,
    client_id: str,
    client_pos: Tuple[float, float],
    state: DeviceLinkState,
    tracks: Sequence[IndoorTrack],
    ap_loads: Dict[str, int],
    cfg: SafetyConfig,
    timestamp_s: float,
    horizon_s: float = 0.5,
    extra_obstacles: Sequence[IndoorObstacle] = (),
    include_reflections: bool = True,
    use_prediction: bool = True,
    cur_actors_for_obs_snr: Sequence[HumanActor] = (),
    interference_dbm: Optional[float] = None,
    ap_tx_power_offsets_db: Optional[Dict[str, float]] = None,
    ap_availability_override: Optional[Dict[str, bool]] = None,
) -> Tuple[List[PathCandidate], RiskForecast]:
    """Evaluate physically plausible (AP, beam, path) options without bending rays."""
    candidates: List[PathCandidate] = []
    cur_risk: Optional[RiskForecast] = None
    eff_horizon = max(0.05, float(horizon_s))
    tx_offsets = ap_tx_power_offsets_db or {}
    avail_override = ap_availability_override or {}

    # Use predicted actor positions derived purely from EKF tracks (never ground truth!)
    pred_actors = [
        HumanActor(
            actor_id=tr.track_id,
            position_m=(
                tr.position_m[0] + tr.velocity_mps[0] * eff_horizon,
                tr.position_m[1] + tr.velocity_mps[1] * eff_horizon,
            ),
            velocity_mps=tr.velocity_mps,
        )
        for tr in tracks
        if tr.lifecycle_state in ("CONFIRMED", "COASTING")
    ]

    for ap in layout.access_points:
        is_avail = avail_override.get(ap.ap_id, ap.available)
        if not is_avail:
            continue
        tx_off = float(tx_offsets.get(ap.ap_id, 0.0))
        cur_paths = compute_room_paths(
            layout, ap.position_m, client_pos, actors=cur_actors_for_obs_snr,
            extra_obstacles=extra_obstacles, carrier_freq_hz=ap.carrier_freq_hz,
            include_reflections=include_reflections,
        )
        pred_paths = compute_room_paths(
            layout, ap.position_m, client_pos, actors=pred_actors if use_prediction else cur_actors_for_obs_snr,
            extra_obstacles=extra_obstacles, carrier_freq_hz=ap.carrier_freq_hz,
            include_reflections=include_reflections,
        )

        # Evaluate direct and reflected beam directions explicitly
        seen_beams: set[int] = set()
        for p_cur, p_pred in zip(cur_paths, pred_paths):
            b_idx = best_beam_for_path(p_pred if use_prediction else p_cur, ap.num_beams)
            if b_idx in seen_beams:
                continue
            seen_beams.add(b_idx)

            cur_snr, _, _ = evaluate_link_snr_db(
                ap, cur_paths, b_idx,
                include_reflections=include_reflections,
                interference_dbm=interference_dbm,
                tx_power_offset_db=tx_off,
            )
            pred_snr, _, _ = evaluate_link_snr_db(
                ap, pred_paths, b_idx,
                include_reflections=include_reflections,
                interference_dbm=interference_dbm,
                tx_power_offset_db=tx_off,
            )

            risk = forecast_link_risk(
                timestamp_s=timestamp_s,
                horizon_s=eff_horizon,
                layout=layout,
                ap=ap,
                client_id=client_id,
                client_pos=client_pos,
                tracks=tracks if use_prediction else (),
                cur_snr_db=cur_snr,
                extra_obstacles=extra_obstacles,
                include_reflections=include_reflections,
            )
            if ap.ap_id == state.serving_ap_id and cur_risk is None:
                cur_risk = risk

            sw_cost = 0.0
            if ap.ap_id != state.serving_ap_id:
                sw_cost = cfg.ap_switch_cost_db
            elif b_idx != state.serving_beam_idx:
                sw_cost = cfg.beam_switch_cost_db

            load = ap_loads.get(ap.ap_id, 0) - (1 if ap.ap_id == state.serving_ap_id else 0)
            load_pen = cfg.load_penalty_per_device_db * max(0, load)
            over_cap = load >= ap.max_devices
            unc_pen = cfg.uncertainty_penalty_weight * risk.uncertainty_db if ap.ap_id != state.serving_ap_id else 0.0

            exp_snr = pred_snr if use_prediction else cur_snr
            utility = exp_snr - sw_cost - load_pen - unc_pen - (12.0 if over_cap else 0.0)
            phys_valid = (p_pred.obstacle_loss_db < 30.0) and math.isfinite(exp_snr)

            candidates.append(
                PathCandidate(
                    ap_id=ap.ap_id,
                    beam_idx=b_idx,
                    path_type=p_pred.path_type,
                    expected_snr_db=round(exp_snr, 3),
                    current_snr_db=round(cur_snr, 3),
                    predicted_snr_db=round(pred_snr, 3),
                    obstructed_prob=risk.obstructed_prob,
                    outage_prob=risk.outage_prob,
                    switching_cost_db=round(sw_cost, 3),
                    load_penalty_db=round(load_pen, 3),
                    uncertainty_penalty_db=round(unc_pen, 3),
                    utility_score=round(utility, 3),
                    physically_valid=phys_valid,
                )
            )

    candidates.sort(key=lambda c: c.utility_score, reverse=True)
    if cur_risk is None:
        cur_risk = RiskForecast(
            timestamp_s=timestamp_s, horizon_s=eff_horizon, client_id=client_id, ap_id=state.serving_ap_id,
            obstructed_prob=0.0, predicted_snr_db=0.0, expected_snr_drop_db=0.0, outage_prob=1.0,
            persistent_blockage=True, uncertainty_db=5.0, confidence=0.0, valid=False,
            model_name="indoor_ekf_fresnel_risk_v1", invalid_reason="serving_ap_unavailable",
        )
    return candidates, cur_risk


def apply_deterministic_safety_and_execute(
    *,
    decision_id: str,
    timestamp_s: float,
    state: DeviceLinkState,
    candidates: Sequence[PathCandidate],
    risk: RiskForecast,
    cfg: SafetyConfig,
    prediction_age_s: float = 0.0,
    enable_safety_gate: bool = True,
    simulate_switch_failure: bool = False,
) -> Tuple[ControlDecision, DeviceLinkState]:
    """Authorize/reject proposed action via deterministic safety rules; handle rollback."""
    best = next((c for c in candidates if c.physically_valid), None)
    current = next(
        (c for c in candidates if c.ap_id == state.serving_ap_id and c.beam_idx == state.serving_beam_idx),
        best,
    )
    if best is None:
        dec = ControlDecision(
            decision_id=decision_id, timestamp_s=timestamp_s, client_id=state.client_id,
            proposed_ap_id=state.serving_ap_id, proposed_beam_idx=state.serving_beam_idx,
            selected_ap_id=state.serving_ap_id, selected_beam_idx=state.serving_beam_idx,
            selected_path_type=state.serving_path_type, action_type="FALLBACK_HOLD",
            safety_approved=False, executed=False, execution_failed=False, rolled_back=False,
            switching_latency_ms=0.0, rationale=("No physically valid candidate path available.",),
            rejections=("no_valid_candidate",), llm_in_critical_loop=False,
        )
        return dec, state

    is_switch = (best.ap_id != state.serving_ap_id) or (best.beam_idx != state.serving_beam_idx)
    proposed_type = (
        "SWITCH_AP" if best.ap_id != state.serving_ap_id
        else ("CHANGE_BEAM" if best.beam_idx != state.serving_beam_idx else "MAINTAIN")
    )
    rejections: List[str] = []
    rationale: List[str] = []
    gain = best.utility_score - (current.utility_score if current is not None else -1e9)

    if is_switch and enable_safety_gate:
        if not risk.valid or prediction_age_s > cfg.max_prediction_age_s:
            rejections.append("stale_or_invalid_prediction")
        if risk.confidence < cfg.min_confidence:
            rejections.append("confidence_below_threshold")
        if state.cooldown_remaining > 0:
            rejections.append("cooldown_active")
        if state.steps_on_link < cfg.min_dwell_steps:
            rejections.append("min_dwell_not_met")
        if gain < cfg.switch_hysteresis_db and risk.obstructed_prob < cfg.risk_trigger_prob:
            rejections.append("below_hysteresis_margin")

    if not is_switch:
        next_state = DeviceLinkState(
            client_id=state.client_id,
            serving_ap_id=state.serving_ap_id,
            serving_beam_idx=state.serving_beam_idx,
            serving_path_type=best.path_type,
            steps_on_link=state.steps_on_link + 1,
            cooldown_remaining=max(0, state.cooldown_remaining - 1),
        )
        dec = ControlDecision(
            decision_id=decision_id, timestamp_s=timestamp_s, client_id=state.client_id,
            proposed_ap_id=best.ap_id, proposed_beam_idx=best.beam_idx,
            selected_ap_id=state.serving_ap_id, selected_beam_idx=state.serving_beam_idx,
            selected_path_type=best.path_type, action_type="MAINTAIN",
            safety_approved=True, executed=False, execution_failed=False, rolled_back=False,
            switching_latency_ms=0.0,
            rationale=(f"Current link {state.serving_ap_id} B{state.serving_beam_idx} remains optimal.",),
            rejections=(), llm_in_critical_loop=False,
        )
        return dec, next_state

    if rejections:
        next_state = DeviceLinkState(
            client_id=state.client_id,
            serving_ap_id=state.serving_ap_id,
            serving_beam_idx=state.serving_beam_idx,
            serving_path_type=state.serving_path_type,
            steps_on_link=state.steps_on_link + 1,
            cooldown_remaining=max(0, state.cooldown_remaining - 1),
        )
        dec = ControlDecision(
            decision_id=decision_id, timestamp_s=timestamp_s, client_id=state.client_id,
            proposed_ap_id=best.ap_id, proposed_beam_idx=best.beam_idx,
            selected_ap_id=state.serving_ap_id, selected_beam_idx=state.serving_beam_idx,
            selected_path_type=state.serving_path_type, action_type="MAINTAIN",
            safety_approved=False, executed=False, execution_failed=False, rolled_back=False,
            switching_latency_ms=0.0,
            rationale=(f"Rejected {proposed_type} -> {best.ap_id} B{best.beam_idx} by deterministic safety gate.",),
            rejections=tuple(rejections), llm_in_critical_loop=False,
        )
        return dec, next_state

    # Execute atomically with simulated failure rollback protection
    latency_ms = 12.0 if proposed_type == "SWITCH_AP" else 3.5
    if simulate_switch_failure:
        next_state = DeviceLinkState(
            client_id=state.client_id,
            serving_ap_id=state.serving_ap_id,
            serving_beam_idx=state.serving_beam_idx,
            serving_path_type=state.serving_path_type,
            steps_on_link=state.steps_on_link + 1,
            cooldown_remaining=max(1, cfg.cooldown_steps - 1),
        )
        dec = ControlDecision(
            decision_id=decision_id, timestamp_s=timestamp_s, client_id=state.client_id,
            proposed_ap_id=best.ap_id, proposed_beam_idx=best.beam_idx,
            selected_ap_id=state.serving_ap_id, selected_beam_idx=state.serving_beam_idx,
            selected_path_type=state.serving_path_type, action_type="FALLBACK_HOLD",
            safety_approved=True, executed=False, execution_failed=True, rolled_back=True,
            switching_latency_ms=latency_ms,
            rationale=(f"Switch execution to {best.ap_id} B{best.beam_idx} failed; rolled back atomically.",),
            rejections=(), llm_in_critical_loop=False,
        )
        return dec, next_state

    rationale.append(
        f"Approved {proposed_type} -> {best.ap_id} B{best.beam_idx} ({best.path_type}); "
        f"utility gain {gain:+.2f} dB, P_obs={risk.obstructed_prob:.2f}."
    )
    next_state = DeviceLinkState(
        client_id=state.client_id,
        serving_ap_id=best.ap_id,
        serving_beam_idx=best.beam_idx,
        serving_path_type=best.path_type,
        steps_on_link=1,
        cooldown_remaining=cfg.cooldown_steps,
    )
    dec = ControlDecision(
        decision_id=decision_id, timestamp_s=timestamp_s, client_id=state.client_id,
        proposed_ap_id=best.ap_id, proposed_beam_idx=best.beam_idx,
        selected_ap_id=best.ap_id, selected_beam_idx=best.beam_idx,
        selected_path_type=best.path_type, action_type=proposed_type,
        safety_approved=True, executed=True, execution_failed=False, rolled_back=False,
        switching_latency_ms=latency_ms, rationale=tuple(rationale), rejections=(),
        llm_in_critical_loop=False,
    )
    return dec, next_state


def verify_counterfactual_outcome(
    *,
    decision: ControlDecision,
    pre_switch_snr_db: float,
    actual_post_snr_db: float,
    expected_no_switch_snr_db: float,
    outage_threshold_db: float = 5.0,
) -> CounterfactualOutcome:
    """Compare realized post-action SNR against expected stay baseline."""
    gain = actual_post_snr_db - expected_no_switch_snr_db
    outage_avoided = (expected_no_switch_snr_db < outage_threshold_db) and (actual_post_snr_db >= outage_threshold_db)
    unnecessary = decision.executed and (expected_no_switch_snr_db >= 18.0) and (gain < 1.0)
    if decision.execution_failed and decision.rolled_back:
        label = "EXEC_FAILURE_RECOVERED"
    elif unnecessary:
        label = "UNNECESSARY_SWITCH"
    elif gain >= 1.0 or outage_avoided:
        label = "IMPROVED"
    else:
        label = "NO_BENEFIT"

    return CounterfactualOutcome(
        decision_id=decision.decision_id,
        timestamp_s=decision.timestamp_s,
        client_id=decision.client_id,
        action_type=decision.action_type,
        pre_switch_snr_db=round(pre_switch_snr_db, 3),
        actual_post_snr_db=round(actual_post_snr_db, 3),
        expected_no_switch_snr_db=round(expected_no_switch_snr_db, 3),
        snr_gain_vs_stay_db=round(gain, 3),
        outage_avoided=outage_avoided,
        unnecessary_switch=unnecessary,
        outcome_label=label,
        evidence={"switching_latency_ms": decision.switching_latency_ms},
    )
