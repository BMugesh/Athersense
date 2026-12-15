"""Time-consistent UnifiedNetworkState builder with staleness & trajectory rollout estimation."""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence

import numpy as np

from controller.link_manager import LinkManager, LinkState
from sensing.fusion.track_fusion import FusedTrackSnapshot
from sensing.phase8_3_1.hardened_advisory import HardenedSensingAdvisory
from sensing.prediction.trajectory_predictor import KalmanRolloutPredictor
from network_intelligence.phase8_4.unified_state import (
    ChannelForecastState,
    CommLinkState,
    ControllerSnapshot,
    SensingResourceState,
    TargetTrackState,
    ThreeStateAdvisorySummary,
    UnifiedNetworkState,
)


def _finite_or_none(val: Any) -> Optional[float]:
    if val is None:
        return None
    f = float(val)
    return f if math.isfinite(f) else None


class StateEstimator:
    """Constructs UnifiedNetworkState cleanly without fabricating missing measurements."""

    def __init__(
        self,
        max_staleness_s: float = 0.50,
        horizons_ms: Sequence[int] = (250, 500, 1000),
    ) -> None:
        self.max_staleness_s = float(max_staleness_s)
        self.horizons_ms = tuple(int(h) for h in horizons_ms)
        self.rollout = KalmanRolloutPredictor(process_accel_std=2.5)
        self._prev_vel_by_tid: Dict[str, tuple] = {}

    def estimate(
        self,
        timestamp_s: float,
        frame_id: int,
        trajectory_id: str,
        source_mode: str,
        fused_tracks: Optional[List[FusedTrackSnapshot]] = None,
        sensing_timestamp_s: Optional[float] = None,
        comm_obs: Optional[Dict[str, Any]] = None,
        comm_timestamp_s: Optional[float] = None,
        ml_forecast: Optional[Dict[str, Any]] = None,
        link_state: Optional[LinkState] = None,
        link_manager: Optional[LinkManager] = None,
        policy_mode: str = "closed_loop_orchestration",
        advisory: Optional[HardenedSensingAdvisory] = None,
        sensing_resource: Optional[SensingResourceState] = None,
    ) -> UnifiedNetworkState:
        """Assemble UnifiedNetworkState while preserving explicit None for absent telemetry."""
        comm_age = (
            float(timestamp_s) - float(comm_timestamp_s)
            if comm_timestamp_s is not None
            else (0.0 if comm_obs is not None else None)
        )
        sens_age = (
            float(timestamp_s) - float(sensing_timestamp_s)
            if sensing_timestamp_s is not None
            else (0.0 if fused_tracks is not None else None)
        )

        # Exponential staleness attenuation if sensing telemetry lags > max_staleness_s;
        # out-of-order sensing (sens_age < 0) is also zero-trusted to block unsafe handovers.
        staleness_factor = 1.0
        if sens_age is not None:
            if sens_age < 0.0:
                staleness_factor = 0.0
            elif sens_age > self.max_staleness_s:
                staleness_factor = float(math.exp(-(sens_age - self.max_staleness_s)))

        track_states: List[TargetTrackState] = []
        for trk in fused_tracks or []:
            vals = (
                trk.est_x_m, trk.est_y_m, trk.est_z_m,
                trk.est_vx_mps, trk.est_vy_mps, trk.est_vz_mps,
                trk.pos_std_m, trk.confidence, trk.timestamp_s,
            )
            if not all(v is not None and math.isfinite(float(v)) for v in vals) or float(trk.pos_std_m) < 0.0:
                continue
            x_cur = np.array(
                [trk.est_x_m, trk.est_y_m, trk.est_z_m, trk.est_vx_mps, trk.est_vy_mps, trk.est_vz_mps],
                dtype=np.float64,
            )
            sp = max(trk.pos_std_m / math.sqrt(3.0), 1.0)
            P_cur = np.diag([sp ** 2, sp ** 2, sp ** 2, 4.0, 4.0, 2.0])

            preds_h: Dict[int, List[float]] = {}
            for h_ms in self.horizons_ms:
                p_h, _, _ = self.rollout.predict_with_uncertainty(x_cur, P_cur, float(h_ms) / 1000.0)
                preds_h[int(h_ms)] = [round(float(v), 3) for v in p_h]

            accel_est: Optional[List[float]] = None
            motion_model = "CV"
            prev = self._prev_vel_by_tid.get(trk.track_id)
            if prev is not None and trk.timestamp_s > prev[0]:
                dt = max(trk.timestamp_s - prev[0], 1e-3)
                a = np.clip((x_cur[3:6] - prev[1]) / dt, -15.0, 15.0)
                accel_est = [round(float(v), 3) for v in a]
                if float(np.linalg.norm(a)) >= 0.8:
                    motion_model = "CA"
            self._prev_vel_by_tid[trk.track_id] = (trk.timestamp_s, x_cur[3:6].copy())

            contrib = trk.sensor_contribution
            prim_active = contrib in ("BOTH", "PRIMARY_ONLY")
            back_active = contrib in ("BOTH", "BACKUP_ONLY")
            eff_conf = round(float(trk.confidence * staleness_factor), 4)

            track_states.append(
                TargetTrackState(
                    track_id=trk.track_id,
                    status=trk.status,
                    position_m=[round(float(trk.est_x_m), 3), round(float(trk.est_y_m), 3), round(float(trk.est_z_m), 3)],
                    velocity_mps=[round(float(trk.est_vx_mps), 3), round(float(trk.est_vy_mps), 3), round(float(trk.est_vz_mps), 3)],
                    motion_model=motion_model,
                    accel_est_mps2=accel_est,
                    position_uncertainty_m=round(float(trk.pos_std_m), 3),
                    track_confidence=eff_conf,
                    primary_sensor_active=prim_active,
                    backup_sensor_active=back_active,
                    sensor_contribution=contrib,
                    predicted_trajectory_m=preds_h,
                )
            )

        comm_state: Optional[CommLinkState] = None
        if comm_obs is not None:
            p_snr = _finite_or_none(comm_obs.get("primary_snr_db"))
            b_snr = _finite_or_none(comm_obs.get("backup_snr_db"))
            comm_state = CommLinkState(
                primary_link_quality=_finite_or_none(comm_obs.get("primary_link_quality")),
                primary_snr_db=p_snr,
                backup_link_quality=_finite_or_none(comm_obs.get("backup_link_quality")),
                backup_snr_db=b_snr,
                los_available=comm_obs.get("los_available"),
                multipath_detected=comm_obs.get("multipath_detected"),
                current_serving_gnb=link_state.serving_gnb_id if link_state else comm_obs.get("serving_gnb_id"),
                current_serving_gnb_idx=link_state.serving_gnb_idx if link_state else comm_obs.get("serving_gnb_idx"),
                current_beam_idx=link_state.serving_beam_idx if link_state else comm_obs.get("serving_beam_idx"),
                delay_spread_ns=_finite_or_none(comm_obs.get("delay_spread_ns")),
            )

        forecast_state: Optional[ChannelForecastState] = None
        if ml_forecast is not None:
            forecast_state = ChannelForecastState(
                predicted_degradation_prob=_finite_or_none(ml_forecast.get("deg_prob")),
                predicted_outage_prob=_finite_or_none(ml_forecast.get("out_prob")),
                predicted_los_to_nlos_prob=_finite_or_none(ml_forecast.get("los_loss_prob")),
                predicted_link_quality=_finite_or_none(ml_forecast.get("lq_pred")),
                predicted_snr_db=_finite_or_none(ml_forecast.get("pred_snr_db")),
                forecast_horizon_ms=int(ml_forecast.get("horizon_ms", 250)) if ml_forecast.get("horizon_ms") is not None else 250,
            )

        ctrl_snap: Optional[ControllerSnapshot] = None
        if link_state is not None:
            cd_steps = link_manager.cooldown_steps if link_manager is not None else 3
            cd_rem = max(0, cd_steps - int(link_state.steps_since_gnb_switch))
            ctrl_snap = ControllerSnapshot(
                policy_mode=policy_mode,
                steps_since_beam_switch=int(link_state.steps_since_beam_switch),
                steps_since_gnb_switch=int(link_state.steps_since_gnb_switch),
                cooldown_remaining_steps=int(cd_rem),
                in_recovery_mode=bool(link_state.in_recovery_mode),
                beam_switch_count=int(link_state.beam_switch_count),
                gnb_switch_count=int(link_state.gnb_switch_count),
            )

        adv_summary: Optional[ThreeStateAdvisorySummary] = None
        if advisory is not None:
            adv_summary = ThreeStateAdvisorySummary(
                advisory_state=advisory.advisory_state,
                predicted_blockage_prob=float(advisory.predicted_blockage_prob),
                estimated_time_to_blockage_s=advisory.estimated_time_to_blockage_s,
                backup_los_prob=float(advisory.backup_link_quality_prob),
                handover_recommended=bool(advisory.handover_recommended and staleness_factor > 0.7),
                decision_confidence=round(float(advisory.advisory_confidence * staleness_factor), 4),
                reason=advisory.reason,
            )

        return UnifiedNetworkState(
            timestamp_s=float(timestamp_s),
            frame_id=int(frame_id),
            trajectory_id=str(trajectory_id),
            source_mode=str(source_mode),
            comm_age_s=comm_age,
            sensing_age_s=sens_age,
            tracks=track_states,
            comm_state=comm_state,
            forecast_state=forecast_state,
            controller_state=ctrl_snap,
            advisory_state=adv_summary,
            sensing_state=sensing_resource or SensingResourceState(),
        )
