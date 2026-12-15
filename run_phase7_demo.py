"""Reproducible Phase 7 End-to-End AetherSense Demonstration Runner.

Supports:
  --mode fast : Runs end-to-end pipeline on existing/cached Phase 7 trajectories (<10s).
  --mode full : Runs expanded simulation, ML benchmark, controller benchmark, agent validation, and exports summary.
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
import time
from pathlib import Path
from typing import Any, Dict

PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger("phase7_demo")


def run_demo(mode: str = "fast") -> Dict[str, Any]:
    t0 = time.perf_counter()
    from agents.phase7_agent_validation import run_agent_validation
    from backend.services.runtime_service import AetherSenseRuntimeService
    from controller.phase7_benchmark import run_phase7_controller_benchmark
    from models.phase7_benchmark import run_phase7_ml_benchmark
    from simulation.phase7_expanded_dataset import run_expanded_generation

    summary: Dict[str, Any] = {"mode": mode, "steps": {}}

    if mode == "full":
        logger.info("Step 1/4: Running expanded Sionna RT simulation...")
        ds_rep = run_expanded_generation(mode="full", use_cache=True)
        summary["steps"]["dataset"] = {
            "total_rows": ds_rep["total_rows"],
            "num_trajectories": ds_rep["num_trajectories"],
            "validation_passed": ds_rep["validation_passed"],
        }

        logger.info("Step 2/4: Running AI generalization & robustness benchmark...")
        ml_rep = run_phase7_ml_benchmark()
        summary["steps"]["ml"] = {"protocols": len(ml_rep["generalization_protocols"])}

        logger.info("Step 3/4: Running Predictive vs. Reactive controller benchmark...")
        ctrl_rep = run_phase7_controller_benchmark()
        summary["steps"]["controller"] = ctrl_rep["main_comparison"]["all_16_trajectories"]

        logger.info("Step 4/4: Running 5-agent supervisory validation...")
        ag_rep = run_agent_validation()
        summary["steps"]["agents"] = {"all_cases_passed": ag_rep["all_cases_passed"]}
    else:
        # Fast demonstration mode: exercise runtime service + controller + agents on held-out trajectory
        svc = AetherSenseRuntimeService()
        svc.start_mode(mode="predictive_control", trajectory_id="traj_07_test_west_transition", auto_advance=False)
        snap = svc.get_full_snapshot()
        ag_rep = run_agent_validation()
        summary["steps"]["fast_runtime_demo"] = {
            "active_trajectory_id": snap["simulation"]["active_trajectory_id"],
            "is_live_simulation": snap["simulation"]["is_live_simulation"],
            "drone_position": snap["drone"]["position"],
            "channel_regime": snap["agents"]["channel_report"]["regime"],
            "predicted_degradation_prob": snap["prediction"]["degradation_prob"],
            "controller_action": snap["controller"]["last_action"],
            "serving_gnb": snap["controller"]["serving_gnb_id"],
            "serving_beam_idx": snap["controller"]["serving_beam_idx"],
            "agent_validation_passed": ag_rep["all_cases_passed"],
        }

    summary["elapsed_s"] = round(time.perf_counter() - t0, 3)
    out_path = PROJECT_ROOT / "docs" / "phase7_demo_report.json"
    with out_path.open("w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)
    logger.info("Phase 7 %s demo complete in %.2fs -> %s", mode, summary["elapsed_s"], out_path)
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run AetherSense Phase 7 end-to-end demonstration.")
    parser.add_argument("--mode", choices=["fast", "full"], default="fast")
    args = parser.parse_args()
    run_demo(mode=args.mode)
