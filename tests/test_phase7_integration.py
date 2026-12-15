"""Phase 7 end-to-end fast demonstration integration test."""

from __future__ import annotations

from run_phase7_demo import run_demo


def test_phase7_fast_demo_end_to_end():
    rep = run_demo(mode="fast")
    assert rep["mode"] == "fast"
    demo = rep["steps"]["fast_runtime_demo"]
    assert demo["is_live_simulation"] is False
    assert demo["agent_validation_passed"] is True
    assert demo["serving_gnb"] in ("gNB_primary", "gNB_backup")
