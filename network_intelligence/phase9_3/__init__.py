"""Phase 9.3 Autonomous Network Optimization & Predictive Resource Orchestration."""

from network_intelligence.phase9_3.state_model import (
    FleetOptimizationSnapshot,
    GnbResourceState,
    PropagationAiState,
    UavOperationalState,
    build_fleet_optimization_snapshot,
)
from network_intelligence.phase9_3.objective import (
    ObjectiveBreakdown,
    ObjectiveWeights,
    compute_jains_fairness_index,
    evaluate_fleet_objective,
    snr_to_normalized_utility,
)
from network_intelligence.phase9_3.predictive_planner import (
    HorizonForecastStep,
    PredictivePlanEvaluation,
    RecedingHorizonPlanner,
)
from network_intelligence.phase9_3.fleet_optimizer import (
    ExactSmallFleetReference,
    FleetOptimizationResult,
    FleetWideOptimizer,
    OptimizationDecisionRecord,
    UavOptimizationExplanation,
)
from network_intelligence.phase9_3.orchestrator import (
    Phase93NetworkOrchestrator,
)

__all__ = [
    "ExactSmallFleetReference",
    "FleetOptimizationResult",
    "FleetOptimizationSnapshot",
    "FleetWideOptimizer",
    "GnbResourceState",
    "HorizonForecastStep",
    "ObjectiveBreakdown",
    "ObjectiveWeights",
    "OptimizationDecisionRecord",
    "Phase93NetworkOrchestrator",
    "PredictivePlanEvaluation",
    "PropagationAiState",
    "RecedingHorizonPlanner",
    "UavOperationalState",
    "UavOptimizationExplanation",
    "build_fleet_optimization_snapshot",
    "compute_jains_fairness_index",
    "evaluate_fleet_objective",
    "snr_to_normalized_utility",
]
