"""GroundTruthManager combining independent kinematics, geometric visibility, and clearance validation."""

from __future__ import annotations

from typing import Any, Dict, Sequence

import pandas as pd

from sensing.ground_truth.trajectory_generator import MultiTargetScenarioSpec, sample_target_motion
from sensing.ground_truth.visibility_checker import VisibilityChecker
from sensing.utils.validation_utils import validate_ground_truth_dataframe


class GroundTruthManager:
    """Produces validated, simulator-independent ground truth for sensing scenarios."""

    def __init__(
        self,
        visibility_checker: VisibilityChecker | None = None,
        clearance_m: float = 1.0,
    ) -> None:
        self.visibility_checker = visibility_checker or VisibilityChecker()
        self.clearance_m = float(clearance_m)

    def generate_scenario_ground_truth(
        self,
        scenario: MultiTargetScenarioSpec,
        dt_s: float,
        sensor_pos: Sequence[float],
        carrier_hz: float = 28.0e9,
    ) -> pd.DataFrame:
        """Sample all targets in `scenario` and attach independent LoS visibility & clearance flags."""
        target_dfs = []
        for motion in scenario.targets:
            tdf = sample_target_motion(motion, dt_s=dt_s, sensor_pos=sensor_pos, carrier_hz=carrier_hz)
            pts = tdf[["pos_x_m", "pos_y_m", "pos_z_m"]].to_numpy(dtype=float)

            vis_rows = self.visibility_checker.check_visibility_batch(sensor_pos, pts)
            tdf["gt_los_visible"] = [v["gt_los_visible"] for v in vis_rows]
            tdf["gt_obstruction_distance_m"] = [v["obstruction_distance_m"] for v in vis_rows]

            clr_ok, clr_issues = self.visibility_checker.check_building_clearance(pts, clearance_m=self.clearance_m)
            bad_indices = {iss["sample_idx"] for iss in clr_issues}
            tdf["min_clearance_valid"] = [idx not in bad_indices for idx in range(len(tdf))]

            tdf["scenario_id"] = scenario.scenario_id
            tdf["trajectory_id"] = scenario.trajectory_id
            tdf["split"] = scenario.split
            tdf["scenario_type"] = scenario.scenario_type
            tdf["sensor_pos_x_m"] = float(sensor_pos[0])
            tdf["sensor_pos_y_m"] = float(sensor_pos[1])
            tdf["sensor_pos_z_m"] = float(sensor_pos[2])
            target_dfs.append(tdf)

        out = pd.concat(target_dfs, ignore_index=True)
        # Reorder columns cleanly
        cols = [
            "scenario_id", "trajectory_id", "split", "scenario_type",
            "frame_id", "timestamp_s", "target_id", "target_model", "trajectory_type", "flight_phase",
            "pos_x_m", "pos_y_m", "pos_z_m", "vel_x_mps", "vel_y_mps", "vel_z_mps",
            "accel_x_mps2", "accel_y_mps2", "accel_z_mps2", "speed_mps", "heading_rad",
            "gt_range_m", "gt_radial_vel_mps", "gt_expected_doppler_hz",
            "gt_azimuth_phi_deg", "gt_zenith_theta_deg", "gt_elevation_deg",
            "gt_los_visible", "min_clearance_valid",
            "sensor_pos_x_m", "sensor_pos_y_m", "sensor_pos_z_m",
            "gt_obstruction_distance_m",
        ]
        return out[cols]

    @staticmethod
    def validate(df: pd.DataFrame) -> Dict[str, Any]:
        # Ignore optional obstruction distance NaN when validating numeric finiteness
        check_df = df.drop(columns=["gt_obstruction_distance_m"], errors="ignore")
        return validate_ground_truth_dataframe(check_df)
