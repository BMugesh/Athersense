"""Stage 8.5.2 offline predictive propagation intelligence foundation (non-control)."""

from network_intelligence.phase8_5.propagation.baseline_predictors import (
    GEOM_FEATURE_COLS,
    train_and_evaluate_baselines,
)
from network_intelligence.phase8_5.propagation.propagation_dataset import build_propagation_dataset
from network_intelligence.phase8_5.propagation.propagation_evaluation import (
    compute_ece,
    evaluate_binary_predictor,
    evaluate_continuous_predictor,
)
from network_intelligence.phase8_5.propagation.propagation_features import (
    extract_causal_propagation_features,
)
from network_intelligence.phase8_5.propagation.verification_labeler import (
    attach_verified_rf_labels,
    compute_lookahead_transition_labels,
)

__all__ = [
    "GEOM_FEATURE_COLS",
    "build_propagation_dataset",
    "train_and_evaluate_baselines",
    "compute_ece",
    "evaluate_binary_predictor",
    "evaluate_continuous_predictor",
    "extract_causal_propagation_features",
    "attach_verified_rf_labels",
    "compute_lookahead_transition_labels",
]
