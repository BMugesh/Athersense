"""Independent ground-truth trajectory, visibility, and dataset generation for Phase 8.1."""

from sensing.ground_truth.ground_truth_manager import GroundTruthManager
from sensing.ground_truth.trajectory_generator import (
    MultiTargetScenarioSpec,
    TargetMotionSpec,
    build_phase8_1_scenario_suite,
    sample_target_motion,
)
from sensing.ground_truth.visibility_checker import VisibilityChecker

__all__ = [
    "GroundTruthManager",
    "MultiTargetScenarioSpec",
    "TargetMotionSpec",
    "VisibilityChecker",
    "build_phase8_1_scenario_suite",
    "sample_target_motion",
]
