"""Phase 8.6 Predictive Propagation Intelligence, Safety-Constrained Recovery & Counterfactual Verification."""

from network_intelligence.phase8_6.counterfactual_verifier import (
    CounterfactualVerificationResult,
    CounterfactualVerifier,
    FailureAttribution,
)
from network_intelligence.phase8_6.predictive_models import (
    CausalPropagationPredictor,
    build_phase8_6_propagation_dataset,
    train_and_benchmark_phase8_6_models,
)
from network_intelligence.phase8_6.recovery_controller import (
    AutonomousRecoveryController,
    RecoveryActionType,
    RecoveryDecisionRecord,
    RecoveryState,
)
from network_intelligence.phase8_6.safety_gate import (
    DeterministicSafetyGate,
    SafetyDecision,
    SafetyPolicyConfig,
    SafetyRejection,
)

__all__ = [
    "AutonomousRecoveryController",
    "CausalPropagationPredictor",
    "CounterfactualVerificationResult",
    "CounterfactualVerifier",
    "DeterministicSafetyGate",
    "FailureAttribution",
    "RecoveryActionType",
    "RecoveryDecisionRecord",
    "RecoveryState",
    "SafetyDecision",
    "SafetyPolicyConfig",
    "SafetyRejection",
    "build_phase8_6_propagation_dataset",
    "train_and_benchmark_phase8_6_models",
]
