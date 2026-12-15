"""Unit tests for Phase 5 beam codebook, link switching constraints, and controller evaluation."""

from __future__ import annotations

import json
import numpy as np

from controller.beam_manager import BeamCodebook
from controller.link_manager import LinkManager
from controller.predictive_controller import PredictiveController
from controller.reactive_controller import ReactiveController
from simulation.simulation_config import ControllerConfig, PROJECT_ROOT


def test_beam_codebook_unit_norm_and_shape() -> None:
    cb = BeamCodebook()
    assert cb.num_beams == 16
    norms = np.linalg.norm(cb.W, axis=1)
    np.testing.assert_allclose(norms, np.ones(16), atol=1e-6)


def test_dwell_and_cooldown_prevent_ping_pong() -> None:
    cfg = ControllerConfig(min_dwell_steps=3, cooldown_steps=4, hysteresis_db=2.0, critical_snr_db=2.0)
    ctrl = PredictiveController(["gNB_primary", "gNB_backup"], cfg)
    state = ctrl.link_manager.init_state(0, 0)

    # First switch on step 0 should succeed if gain exceeds cost
    snrs = np.full((2, 16), 8.0)
    snrs[0, 5] = 18.0
    d1 = ctrl.step(state, 0, 0.0, snrs, None, pred_degradation_prob=0.8, pred_outage_prob=0.1, pred_link_quality=0.4)
    assert d1.action == "CHANGE_BEAM"
    assert state.serving_beam_idx == 5

    # Immediately on step 1 (within min_dwell_steps=3), non-emergency beam switch must be blocked
    snrs2 = np.full((2, 16), 12.0)
    snrs2[0, 7] = 19.0
    d2 = ctrl.step(state, 1, 0.25, snrs2, snrs, pred_degradation_prob=0.7, pred_outage_prob=0.1, pred_link_quality=0.5)
    assert state.serving_beam_idx == 5
    assert d2.action in ("MAINTAIN", "REQUEST_OBSERVATION")


def test_controller_evaluation_report_present() -> None:
    rep_path = PROJECT_ROOT / "controller" / "evaluation" / "controller_evaluation_report.json"
    assert rep_path.exists()
    rep = json.loads(rep_path.read_text(encoding="utf-8"))
    for p in ("no_intervention", "reactive", "predictive"):
        assert p in rep["policies"]
        assert "outage_duration_s" in rep["policies"][p]
        assert "mean_snr_db" in rep["policies"][p]
