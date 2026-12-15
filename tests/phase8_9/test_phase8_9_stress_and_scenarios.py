"""Phase 8.9 End-to-End 20-Scenario Suite, Stress & Performance Budget Tests."""

from __future__ import annotations

from network_intelligence.phase8_9 import run_phase8_9_validation


def test_phase8_9_all_20_scenarios_stress_and_budgets():
    res = run_phase8_9_validation()

    scenarios = res["scenarios"]
    failed = [s["scenario_id"] + ":" + str(s.get("error") or s.get("checks")) for s in scenarios["scenarios"] if not s["passed"]]
    assert scenarios["all_passed"], f"Failed Phase 8.9 scenarios: {failed}"
    assert scenarios["total_scenarios"] == 20

    stress = res["stress"]
    assert stress["passed"], f"Stress checks failed: {stress['checks']}"

    bench = res["benchmarks"]
    assert bench["all_budgets_met"], f"Performance budgets exceeded: {bench['budgets_met']} -> {bench['metrics']}"
