"""Stage 8.5.3 state integrity guard & HardenedStateEstimator preserving Phase 8.4 immutability."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence

from controller.link_manager import LinkManager, LinkState
from network_intelligence.phase8_4.state_estimator import StateEstimator
from network_intelligence.phase8_4.unified_state import (
    SensingResourceState,
    UnifiedNetworkState,
)
from sensing.fusion.track_fusion import FusedTrackSnapshot
from sensing.phase8_3_1.hardened_advisory import HardenedSensingAdvisory


class HardenedStateEstimator(StateEstimator):
    """Wraps StateEstimator with out-of-order comm rejection, explicit coord_frame, and provenance."""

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

        comm_out_of_order = comm_age is not None and comm_age < 0.0
        comm_is_stale = comm_age is None or comm_out_of_order or comm_age > self.max_staleness_s
        comm_obs_eff = None if comm_out_of_order else comm_obs

        u_state = super().estimate(
            timestamp_s=timestamp_s,
            frame_id=frame_id,
            trajectory_id=trajectory_id,
            source_mode=source_mode,
            fused_tracks=fused_tracks,
            sensing_timestamp_s=sensing_timestamp_s,
            comm_obs=comm_obs_eff,
            comm_timestamp_s=comm_timestamp_s,
            ml_forecast=ml_forecast,
            link_state=link_state,
            link_manager=link_manager,
            policy_mode=policy_mode,
            advisory=advisory,
            sensing_resource=sensing_resource,
        )
        # Attach non-breaking runtime metadata attributes cleanly
        u_state.coord_frame = "munich_enu_m"  # type: ignore[attr-defined]
        u_state.provenance = {  # type: ignore[attr-defined]
            "comm": "out_of_order_rejected" if comm_out_of_order else ("stale_or_missing" if comm_is_stale else "observed_rf"),
            "sensing": "out_of_order_rejected" if (sens_age is not None and sens_age < 0.0) else ("estimated_fused_tracks" if u_state.tracks else "unavailable"),
            "forecast": str(ml_forecast.get("provenance", "causal_ml_forecast")) if ml_forecast is not None else "unavailable",
        }
        return u_state
