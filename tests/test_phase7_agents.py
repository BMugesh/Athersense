"""Phase 7 agentic AI grounding and missing-telemetry handling tests."""

from __future__ import annotations

import json
from pathlib import Path

from agents.phase7_agent_validation import run_agent_validation

ROOT = Path(__file__).resolve().parent.parent


def test_phase7_agent_validation_all_cases():
    rep = run_agent_validation()
    assert rep["all_cases_passed"] is True
    assert rep["num_cases"] == 9
    assert rep["llm_in_critical_loop"] is False
    assert (ROOT / "agents" / "phase7" / "agent_validation_report.json").exists()
