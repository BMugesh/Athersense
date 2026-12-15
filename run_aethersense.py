"""Unified CLI orchestrator for AetherSense Phases 3-6."""

from __future__ import annotations

import argparse
import json
import logging
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("run_aethersense")


def cmd_pipeline(mode: str, skip_sim: bool = False) -> None:
    from agents.workflows import SupervisoryAgentWorkflow
    from controller.controller_evaluation import run_controller_comparison
    from models.training.train_predictors import train_and_evaluate
    from simulation.dataset_generator import run_dataset_generation
    from simulation.resolve_phase2_discrepancies import main as run_phase2_audit

    logger.info("=== STAGE 2: Resolving Phase 2 Discrepancies ===")
    run_phase2_audit()

    if not skip_sim:
        logger.info("=== STAGE 3-4: Dynamic Simulation & Dataset Generation (mode=%s) ===", mode)
        dq = run_dataset_generation(mode=mode, use_cache=True, run_doppler_study=(mode == "full"))
        if not dq.get("validation_passed", False):
            raise RuntimeError(f"Dataset validation failed: {dq.get('issues')}")
    else:
        logger.info("Skipping simulation (--skip-sim); using existing datasets/dynamic_drone_channel_dataset.csv")

    logger.info("=== STAGE 5: Training & Evaluating Phase 4 Predictors ===")
    ml_rep = train_and_evaluate()
    p_h = str(ml_rep["primary_horizon_steps"])
    logger.info("Primary horizon ML summary (%s ms):", ml_rep["horizons"][p_h]["horizon_ms"])
    for tname, tdata in ml_rep["horizons"][p_h]["tasks"].items():
        bname = tdata["best_model"]
        logger.info("  Task %-22s -> best=%-22s test=%s", tname, bname, tdata["models"][bname]["test_metrics"])

    logger.info("=== STAGE 6-7: Evaluating Phase 5 Predictive vs Reactive Controllers ===")
    ctrl_rep = run_controller_comparison(split_filter="test")
    logger.info("Controller Gains: %s", json.dumps(ctrl_rep["predictive_gains"], indent=2))

    logger.info("=== STAGE 8: Verifying LangGraph Supervisory Agents ===")
    from backend.services.runtime_service import AetherSenseRuntimeService

    svc = AetherSenseRuntimeService()
    rep = svc.get_agent_report()
    logger.info("Supervisory Summary: %s", rep.get("supervisory_summary", {}).get("unified_narrative"))
    logger.info("End-to-end AetherSense pipeline completed successfully.")


def cmd_serve(host: str, port: int) -> None:
    import uvicorn

    logger.info("Launching AetherSense FastAPI backend + built dashboard on http://%s:%d", host, port)
    uvicorn.run("backend.main:app", host=host, port=port, reload=False)


def main() -> None:
    parser = argparse.ArgumentParser(description="AetherSense 6G Predictive Digital Twin Runner")
    sub = parser.add_subparsers(dest="command", required=True)

    p_pipe = sub.add_parser("pipeline", help="Run full or smoke E2E pipeline (simulate, train, control, agents)")
    p_pipe.add_argument("--mode", choices=["smoke", "full"], default="smoke")
    p_pipe.add_argument("--skip-sim", action="store_true")

    p_serve = sub.add_parser("serve", help="Start FastAPI server (and serve built dashboard)")
    p_serve.add_argument("--host", default="127.0.0.1")
    p_serve.add_argument("--port", type=int, default=8000)

    args = parser.parse_args()
    if args.command == "pipeline":
        cmd_pipeline(mode=args.mode, skip_sim=args.skip_sim)
    elif args.command == "serve":
        cmd_serve(host=args.host, port=args.port)


if __name__ == "__main__":
    main()
