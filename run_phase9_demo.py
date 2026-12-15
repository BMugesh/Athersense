"""Reproducible Phase 9.0 End-to-End AetherSense Integrated Demonstrator.

Demonstrates the complete closed feedback loop from a clean start:
  Observe -> Understand -> Predict -> Decide -> Execute -> Verify -> Adapt

Includes:
  Demo A: Munich urban drone trajectory with proactive building-obstruction
          prediction, safety-gated handover to gNB_backup, hierarchical multi-agent
          supervision, and counterfactual verification (IMPROVED).
  Demo B: Simultaneous dual-link blockage where backup gNB is non-viable,
          proving deterministic safety-gate and supervisory rejection of unsafe
          handover.
  Demo C: Multi-node 3-gNB, 4-UAV coordinated ISAC tracking, ghost suppression,
          and congestion-balanced beam/link allocation.
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
import time
from pathlib import Path
from typing import Any, Dict, List

import numpy as np

PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from agents.workflows import SupervisoryAgentWorkflow
from controller.link_manager import LinkState
from network_intelligence.phase8_5.session import (
    DigitalTwinSession,
    SessionConfig,
    SessionMode,
)
from network_intelligence.phase8_6 import (
    AutonomousRecoveryController,
    SafetyPolicyConfig,
)
from network_intelligence.phase8_5.session import EntitySpec, WaypointNode
from network_intelligence.phase8_8 import DronePriority, MultiDroneNetworkSession

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger("phase9_demo")


def run_demo_a_proactive_handover() -> Dict[str, Any]:
    """Demo A: Munich obstruction prediction -> agent coordination -> backup handover -> verification."""
    wf = SupervisoryAgentWorkflow()
    sess = DigitalTwinSession(
        SessionConfig(
            mode=SessionMode.PAIRED_CACHE_LIVE,
            scenario_id="p8_3_1_heldout_backup_viable_blockage",
            execution_mode="controlled_auto",
            enable_async_verification=False,
        )
    )
    sess.initialize()
    sess.start()

    timeline: List[Dict[str, Any]] = []
    handover_step = None
    verified_outcome = None

    for step_idx in range(36):
        snap = sess.step(0.25)
        fc = snap.predictions.get("phase8_6_forecast") or {}
        rec = snap.decisions.get("recovery_decision") or {}
        cf = snap.decisions.get("counterfactual_verification") or {}
        sup_in = {
            "request_id": f"p9_demo_a_{step_idx}",
            "scenario_id": "p9_demo_a_proactive_handover",
            "trajectory_id": "p8_3_1_heldout",
            "timestamp_s": float(snap.simulation_time_s),
            "channel_snapshot": {
                "snr_proxy_db": float(snap.link_states.get("primary_snr_db") or 0.0),
                "los_available": bool(snap.link_states.get("los_available", True)),
                "path_count": 4,
                "backup_los_available": (snap.link_states.get("backup_snr_db") or -10.0) > 2.0,
                "backup_best_beam_snr_db": float(snap.link_states.get("backup_snr_db") or -10.0),
            },
            "prediction_snapshot": {
                "degradation_prob": float(fc.get("degradation_prob") or 0.0),
                "outage_prob": float(fc.get("outage_prob") or 0.0),
                "los_to_nlos_prob": float(fc.get("blockage_prob") or 0.0),
                "predicted_snr_db": fc.get("predicted_snr_db"),
                "predicted_link_quality": float(fc.get("predicted_link_quality") or 0.6),
            },
            "controller_state": {
                "serving_gnb_id": snap.link_states.get("serving_gnb_id", "gNB_primary"),
                "serving_beam_idx": int(snap.link_states.get("serving_beam_idx") or 0),
                "measured_snr_db": float(snap.link_states.get("primary_snr_db") or 0.0),
                "last_action": str(rec.get("selected_action", "MAINTAIN")),
            },
            "beam_candidates": [
                {"beam_id": int(snap.link_states.get("serving_beam_idx") or 0), "snr_db": float(snap.link_states.get("primary_snr_db") or 0.0)}
            ],
            "sensing_tracks": [dict(t) for t in snap.fused_tracks],
            "three_state_advisory": dict(snap.predictions.get("advisory") or {}),
            "sensing_meta": {"radar_available": True, "sensing_stale": False},
        }
        ag = wf.run(sup_in)
        sup_dec = ag["supervisory_decision"]

        if handover_step is None and rec.get("serving_gnb_after") == "gNB_backup":
            handover_step = {
                "sequence_id": snap.sequence_id,
                "sim_time_s": snap.simulation_time_s,
                "action": rec.get("selected_action"),
                "blockage_prob": fc.get("blockage_prob"),
                "agent_approved": sup_dec.get("approved_action"),
            }
        if cf and cf.get("outcome_label") == "IMPROVED" and verified_outcome is None:
            verified_outcome = dict(cf)

        timeline.append(
            {
                "seq": snap.sequence_id,
                "t_s": snap.simulation_time_s,
                "observed_primary_snr_db": snap.link_states.get("primary_snr_db"),
                "observed_backup_snr_db": snap.link_states.get("backup_snr_db"),
                "predicted_blockage_prob": fc.get("blockage_prob"),
                "serving_gnb": rec.get("serving_gnb_after"),
                "recovery_action": rec.get("selected_action"),
                "agent_approved_action": sup_dec.get("approved_action"),
                "llm_in_critical_loop": sup_dec.get("llm_in_critical_loop"),
                "verification_label": (cf or {}).get("outcome_label"),
            }
        )

    return {
        "passed": bool(handover_step is not None and verified_outcome is not None and not timeline[-1]["llm_in_critical_loop"]),
        "steps_executed": len(timeline),
        "handover_event": handover_step,
        "verified_improvement": verified_outcome,
        "sample_timeline": timeline[:3] + ([timeline[handover_step["sequence_id"] - 1]] if handover_step else []) + timeline[-2:],
    }


def run_demo_b_unsafe_rejection() -> Dict[str, Any]:
    """Demo B: Reject unsafe handover when both primary and backup gNBs are blocked."""
    ctrl = AutonomousRecoveryController(["gNB_primary", "gNB_backup"], SafetyPolicyConfig())
    wf = SupervisoryAgentWorkflow()
    ls = ctrl.link_manager.init_state(0, 0)

    # Primary & backup links both blocked/NLoS
    blocked_snrs = np.full((2, 16), -8.5, dtype=np.float32)
    rec = ctrl.step(
        link_state=ls,
        step_index=8,
        timestamp_s=2.0,
        beam_snrs_t=blocked_snrs,
        prediction={"blockage_prob": 0.94, "confidence": 0.91, "predicted_snr_db": -9.0},
        primary_los_viable=False,
        backup_los_viable=False,
    )
    ag = wf.run(
        {
            "request_id": "p9_demo_b_unsafe",
            "scenario_id": "p9_demo_b_unsafe_rejection",
            "trajectory_id": "p9_unsafe",
            "timestamp_s": 2.0,
            "channel_snapshot": {
                "snr_proxy_db": -8.5,
                "los_available": False,
                "path_count": 2,
                "backup_los_available": False,
                "backup_best_beam_snr_db": -8.5,
            },
            "prediction_snapshot": {
                "degradation_prob": 0.95,
                "outage_prob": 0.92,
                "los_to_nlos_prob": 0.94,
                "predicted_snr_db": -9.0,
                "predicted_link_quality": 0.12,
            },
            "controller_state": {
                "serving_gnb_id": "gNB_primary",
                "serving_beam_idx": 0,
                "measured_snr_db": -8.5,
                "last_action": rec.selected_action,
            },
            "beam_candidates": [{"beam_id": 0, "snr_db": -8.5}],
            "sensing_tracks": [{"track_id": "FUS_001", "status": "CONFIRMED", "track_confidence": 0.85, "position_uncertainty_m": 1.1}],
            "three_state_advisory": {"advisory_state": "CRITICAL", "predicted_blockage_prob": 0.94, "handover_recommended": False},
            "sensing_meta": {"radar_available": True, "sensing_stale": False},
        }
    )
    sup_dec = ag["supervisory_decision"]
    rejected_switch = rec.serving_gnb_after == "gNB_primary" and sup_dec["approved_action"] != "SWITCH_LINK"
    return {
        "passed": bool(rejected_switch and not sup_dec["llm_in_critical_loop"]),
        "recovery_action": rec.selected_action,
        "serving_gnb_after": rec.serving_gnb_after,
        "agent_approved_action": sup_dec["approved_action"],
        "rationale": rec.rationale,
    }


def run_demo_c_multi_node_network() -> Dict[str, Any]:
    """Demo C: 3-gNB Munich network, dynamic UAV_04 spawn, ghost suppression & load balancing."""
    mn = MultiDroneNetworkSession()
    mn.step(0.25, include_clutter_ghost=True)
    mn.spawn_drone(
        EntitySpec(
            entity_id="UAV_04",
            start_pos=(10.0, 26.0, 18.0),
            waypoints=(WaypointNode((16.0, 68.0, 20.0), duration_s=4.0, label="demo_p9"),),
        ),
        priority=DronePriority.HIGH,
    )
    snap = mn.step(0.25, include_clutter_ghost=True)
    m = snap["metrics"]
    return {
        "passed": bool(
            m["drone_count"] == 4
            and m["active_gnb_count"] == 3
            and m["fused_track_count"] == 4
            and m["suppressed_ghost_or_dup_count"] >= 1
            and m["coordinated_max_gnb_load"] <= 2
        ),
        "metrics": m,
        "raw_obs_count": len(snap["raw_sensor_observations"]),
        "fused_track_count": len(snap["fused_tracks"]),
    }


def run_phase9_demonstration() -> Dict[str, Any]:
    t0 = time.perf_counter()
    demo_a = run_demo_a_proactive_handover()
    demo_b = run_demo_b_unsafe_rejection()
    demo_c = run_demo_c_multi_node_network()
    elapsed_s = round(time.perf_counter() - t0, 3)

    report = {
        "demonstrator_version": "AetherSense Phase 9.0 Integrated Demonstrator (Simulation-Based)",
        "elapsed_s": elapsed_s,
        "overall_passed": bool(demo_a["passed"] and demo_b["passed"] and demo_c["passed"]),
        "demo_a_proactive_handover": demo_a,
        "demo_b_unsafe_rejection": demo_b,
        "demo_c_multi_node_network": demo_c,
    }

    out_dir = PROJECT_ROOT / "simulation" / "outputs" / "phase9_0"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / "phase9_demo_report.json"
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2)

    logger.info(
        "Phase 9.0 Demo completed in %.2fs | overall_passed=%s | DemoA=%s DemoB=%s DemoC=%s",
        elapsed_s,
        report["overall_passed"],
        demo_a["passed"],
        demo_b["passed"],
        demo_c["passed"],
    )
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="AetherSense Phase 9.0 End-to-End Demonstrator")
    parser.add_argument("--serve", action="store_true", help="Run verification demo then launch FastAPI + UI server")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()

    rep = run_phase9_demonstration()
    if not rep["overall_passed"]:
        sys.exit(1)

    if args.serve:
        import uvicorn

        uvicorn.run("backend.main:app", host=args.host, port=args.port, reload=False)


if __name__ == "__main__":
    main()
