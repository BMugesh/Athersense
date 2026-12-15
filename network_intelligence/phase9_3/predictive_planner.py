"""Phase 9.3 Receding-Horizon Multi-Step Predictive Planner & Congestion Forecaster.

Strictly preserves the Phase 8.6 model's 1.0-second supported prediction horizon and
explicitly distinguishes Phase 8.6 forecasts from uncertainty-inflated kinematic rollouts.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
import math
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

from network_intelligence.phase8_5.geometry import GeometricVisibilityKernel, VisibilityStatus
from network_intelligence.phase8_5.propagation.geometric_link_estimator import compute_fspl_db
from network_intelligence.phase9_3.state_model import (
    FleetOptimizationSnapshot,
    GnbResourceState,
    PropagationAiState,
    UavOperationalState,
)
from simulation.channel_feature_extractor import C_LIGHT


@dataclass(frozen=True)
class HorizonForecastStep:
    offset_s: float
    forecast_source: str  # "phase86_1s_direct" | "kinematic_geometric_rollout"
    geom_los: Optional[bool]
    expected_snr_db: Optional[float]
    position_uncertainty_m: float
    risk_score: float


@dataclass(frozen=True)
class PredictivePlanEvaluation:
    uav_id: str
    gnb_id: str
    gnb_idx: int
    ml_used: bool
    ml_invalid_or_ood: bool
    expected_horizon_snr_db: Optional[float]
    aggregated_horizon_risk: float
    projected_los_fraction: float
    steps: Tuple[HorizonForecastStep, ...]

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["steps"] = [asdict(s) for s in self.steps]
        return d


class RecedingHorizonPlanner:
    """Evaluates future connectivity & congestion across bounded causal horizons."""

    def __init__(
        self,
        *,
        vis_kernel: Optional[GeometricVisibilityKernel] = None,
        horizon_offsets_s: Sequence[float] = (0.5, 1.0, 1.5),
        kinematic_accel_unc_mps2: float = 2.0,
        freq_hz: float = 28e9,
    ) -> None:
        self.vis = vis_kernel or GeometricVisibilityKernel()
        self.horizon_offsets_s = tuple(float(t) for t in horizon_offsets_s)
        self.kinematic_accel_unc_mps2 = float(kinematic_accel_unc_mps2)
        self.freq_hz = float(freq_hz)

    def evaluate_pair(
        self,
        *,
        uav: UavOperationalState,
        gnb: GnbResourceState,
        link: PropagationAiState,
        enable_ml: bool = True,
    ) -> PredictivePlanEvaluation:
        """Compute bounded horizon evaluation without ever peeking at future simulation truth."""
        if not uav.available or not gnb.available or uav.position_m is None or link.estimated_best_beam_snr_db is None:
            return PredictivePlanEvaluation(
                uav_id=uav.uav_id,
                gnb_id=gnb.gnb_id,
                gnb_idx=gnb.gnb_idx,
                ml_used=False,
                ml_invalid_or_ood=True,
                expected_horizon_snr_db=None,
                aggregated_horizon_risk=1.0,
                projected_los_fraction=0.0,
                steps=(),
            )

        pos0 = np.asarray(uav.position_m[:3], dtype=np.float64)
        vel0 = (
            np.asarray(uav.velocity_mps[:3], dtype=np.float64)
            if (uav.velocity_known and uav.velocity_mps is not None)
            else np.zeros(3, dtype=np.float64)
        )
        vel_unc_penalty = 0.0 if uav.velocity_known else 1.5

        base_best_snr = float(link.estimated_best_beam_snr_db)
        base_dist = max(1.0, float(math.dist(pos0, gnb.position_m)))
        base_fspl = compute_fspl_db(base_dist, freq_hz=self.freq_hz)
        # Estimate array+tx margin offset above isotropic baseline for causal delta projection
        beam_bonus_offset_db = base_best_snr - (float(link.estimated_snr_db) if link.estimated_snr_db is not None else base_best_snr - 8.0)
        beam_bonus_offset_db = float(np.clip(beam_bonus_offset_db, 0.0, 14.0))

        steps_out: List[HorizonForecastStep] = []
        weighted_snrs: List[Tuple[float, float]] = []
        weighted_risks: List[Tuple[float, float]] = []
        los_hits = 0

        ml_usable = bool(enable_ml and link.prediction_valid and (not uav.stale))

        for k_idx, tau_s in enumerate(self.horizon_offsets_s):
            decay_w = 0.85 ** k_idx
            unc_tau = math.sqrt(
                float(uav.position_std_m) ** 2 + (0.5 * self.kinematic_accel_unc_mps2 * (tau_s ** 2) + vel_unc_penalty * tau_s) ** 2
            )
            unc_conf = 1.0 / (1.0 + 0.12 * unc_tau)

            # Use genuine 1.0s Phase 8.6 model output at tau == 1.0s if valid (never extrapolating ML past 1s)
            if ml_usable and abs(tau_s - 1.0) <= 0.15 and link.predicted_snr_1s_db is not None:
                pred_snr = float(link.predicted_snr_1s_db)
                blk = float(link.predicted_blockage_prob or 0.0)
                deg = float(link.predicted_degradation_prob or 0.0)
                risk_step = float(max(0.05, link.prediction_confidence) * (0.60 * blk + 0.40 * deg))
                if not link.geom_los and pred_snr < 12.0:
                    risk_step = max(risk_step, 0.50)
                if blk < 0.50:
                    los_hits += 1
                steps_out.append(
                    HorizonForecastStep(
                        offset_s=tau_s,
                        forecast_source="phase86_1s_direct",
                        geom_los=(blk < 0.50),
                        expected_snr_db=round(pred_snr, 3),
                        position_uncertainty_m=round(unc_tau, 3),
                        risk_score=round(min(1.0, risk_step), 4),
                    )
                )
                w_tot = decay_w * unc_conf
                weighted_snrs.append((w_tot, pred_snr))
                weighted_risks.append((decay_w, risk_step))
                continue

            # Explicit kinematic + 3D geometry rollout (strictly causal)
            p_proj = pos0 + vel0 * tau_s
            p_proj[2] = max(2.0, float(p_proj[2]))
            vis_tau = self.vis.check_visibility(gnb.gnb_id, gnb.position_m, f"{uav.uav_id}_rh_{tau_s}", tuple(float(x) for x in p_proj))
            los_tau = vis_tau.status == VisibilityStatus.LOS
            if los_tau:
                los_hits += 1

            dist_tau = max(1.0, float(vis_tau.path_distance_m or math.dist(p_proj, gnb.position_m)))
            fspl_tau = compute_fspl_db(dist_tau, freq_hz=self.freq_hz)
            # Adjust current SNR cleanly by path-loss delta & transition penalty
            delta_loss = (fspl_tau - base_fspl)
            if link.geom_los and not los_tau:
                delta_loss += 18.0
            elif (not link.geom_los) and los_tau:
                delta_loss -= 14.0
            proj_snr = float(np.clip(base_best_snr - delta_loss, -30.0, 42.0))

            risk_step = 0.0 if los_tau else 0.55
            if proj_snr < 10.0:
                risk_step = max(risk_step, min(1.0, (12.0 - proj_snr) / 14.0))
            if unc_tau > 6.0:
                # Uncertain rollouts down-weight aggressive switching certainty while logging uncertainty risk
                risk_step = max(risk_step, min(0.65, (unc_tau - 6.0) / 15.0))

            steps_out.append(
                HorizonForecastStep(
                    offset_s=tau_s,
                    forecast_source="kinematic_geometric_rollout",
                    geom_los=los_tau,
                    expected_snr_db=round(proj_snr, 3),
                    position_uncertainty_m=round(unc_tau, 3),
                    risk_score=round(min(1.0, risk_step), 4),
                )
            )
            w_tot = decay_w * unc_conf
            weighted_snrs.append((w_tot, proj_snr))
            weighted_risks.append((decay_w, risk_step))

        exp_snr = (
            sum(w * s for w, s in weighted_snrs) / max(1e-9, sum(w for w, _ in weighted_snrs))
            if weighted_snrs
            else base_best_snr
        )
        agg_risk = (
            sum(w * r for w, r in weighted_risks) / max(1e-9, sum(w for w, _ in weighted_risks))
            if weighted_risks
            else 0.0
        )
        return PredictivePlanEvaluation(
            uav_id=uav.uav_id,
            gnb_id=gnb.gnb_id,
            gnb_idx=gnb.gnb_idx,
            ml_used=ml_usable,
            ml_invalid_or_ood=(enable_ml and not link.prediction_valid),
            expected_horizon_snr_db=round(float(exp_snr), 3),
            aggregated_horizon_risk=round(float(min(1.0, agg_risk)), 4),
            projected_los_fraction=round(float(los_hits / max(1, len(self.horizon_offsets_s))), 4),
            steps=tuple(steps_out),
        )

    def forecast_fleet_congestion(
        self,
        *,
        snapshot: FleetOptimizationSnapshot,
        pair_plans: Dict[Tuple[str, int], PredictivePlanEvaluation],
    ) -> Dict[str, Any]:
        """Identify gNBs facing current or horizon demand above capacity."""
        unconstrained_demand_now: Dict[str, int] = {g.gnb_id: 0 for g in snapshot.gnbs}
        projected_demand_1s: Dict[str, int] = {g.gnb_id: 0 for g in snapshot.gnbs}

        for uav in snapshot.uavs:
            if not uav.available:
                continue
            links = snapshot.links[uav.uav_id]
            avail_links = [lk for lk in links if snapshot.gnbs[lk.gnb_idx].available and lk.estimated_best_beam_snr_db is not None]
            if not avail_links:
                continue
            best_now = max(avail_links, key=lambda l: float(l.estimated_best_beam_snr_db or -999.0))
            unconstrained_demand_now[best_now.gnb_id] = unconstrained_demand_now.get(best_now.gnb_id, 0) + 1

            best_fut = max(
                avail_links,
                key=lambda l: float(
                    (pair_plans[(uav.uav_id, l.gnb_idx)].expected_horizon_snr_db or -999.0)
                    - 10.0 * pair_plans[(uav.uav_id, l.gnb_idx)].aggregated_horizon_risk
                ),
            )
            projected_demand_1s[best_fut.gnb_id] = projected_demand_1s.get(best_fut.gnb_id, 0) + 1

        congested_gnbs = [
            g.gnb_id
            for g in snapshot.gnbs
            if g.available and (
                unconstrained_demand_now.get(g.gnb_id, 0) > g.capacity
                or projected_demand_1s.get(g.gnb_id, 0) > g.capacity
            )
        ]
        return {
            "unconstrained_demand_now": unconstrained_demand_now,
            "projected_demand_1s": projected_demand_1s,
            "congested_gnbs": congested_gnbs,
            "congestion_detected": len(congested_gnbs) > 0,
        }
