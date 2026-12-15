"""Phase 8.9 End-to-End Integration, 20-Scenario Suite & Stress Validation."""

from network_intelligence.phase8_9.scenario_suite import (
    SCENARIO_SPECS,
    run_all_20_scenarios,
    run_scenario,
)
from network_intelligence.phase8_9.stress_and_benchmarks import (
    PERFORMANCE_BUDGETS_MS,
    run_phase8_9_validation,
    run_performance_benchmarks,
    run_stress_tests,
)

__all__ = [
    "PERFORMANCE_BUDGETS_MS",
    "SCENARIO_SPECS",
    "run_all_20_scenarios",
    "run_performance_benchmarks",
    "run_phase8_9_validation",
    "run_scenario",
    "run_stress_tests",
]
