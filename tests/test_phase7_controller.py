"""Phase 7 controller benchmark, stress test, and safety fallback tests."""

from __future__ import annotations

import json
from pathlib import Path
import numpy as np

from controller.predictive_controller import PredictiveController
from simulation.simulation_config import load_config

ROOT = Path(__file__).resolve().parent.parent


def test_phase7_controller_benchmark_artifacts():
    c7 = ROOT / "controller" / "phase7"
    assert (c7 / "controller_benchmark_report.json").exists()
    assert (c7 / "controller_comparison.csv").exists()
    assert (c7 / "threshold_sensitivity.csv").exists()
    assert (c7 / "scenario_results.csv").exists()

    rep = json.loads((c7 / "controller_benchmark_report.json").read_text(encoding="utf-8"))
    assert rep["latency_breakdown_ms"]["end_to_end_step_ms"] > rep["latency_breakdown_ms"]["predictive_decision_only_ms"]
    assert "backup_unavailable" in rep["stress_tests"]
    assert "handover_penalty_3dB" in rep["stress_tests"]


def test_predictive_controller_emergency_fallback():
    cfg = load_config()
    ctrl = PredictiveController(["gNB_primary", "gNB_backup"], cfg.controller)
    state = ctrl.link_manager.init_state(0, 0)
    # Primary beam SNRs in outage (-15 dB), backup strong (+20 dB)
    bsnr = np.full((2, 16), -15.0, dtype=np.float64)
    bsnr[1, 4] = 20.0
    dec = ctrl.step(state, 5, 1.25, bsnr, None, 0.9, 0.9, 0.1, 0.8, -10.0, -15.0)
    assert dec.action == "RECOVERY_MODE"
    assert dec.target_gnb_idx == 1
    assert dec.target_beam_idx == 4
