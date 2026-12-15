"""Audit 04: Backend API Verification, Edge/Failure Cases, E2E Multi-Seed + Negative Controls, and Historical Checksums."""

from __future__ import annotations

import concurrent.futures
import hashlib
import json
import sys
from pathlib import Path
from typing import Any, Dict, List

import numpy as np
from fastapi.testclient import TestClient

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

OUT_DIR = Path(__file__).resolve().parent


def audit_backend_apis() -> Dict[str, Any]:
    from backend.main import app

    checks: Dict[str, Any] = {}
    with TestClient(app) as client:
        # 1. Core GET endpoints
        get_endpoints = [
            "/api/health",
            "/api/simulation/status",
            "/api/drone/state",
            "/api/channel/current",
            "/api/channel/history",
            "/api/predictions/latest",
            "/api/controller/status",
            "/api/controller/decisions",
            "/api/network/events",
            "/api/agents/report",
            "/api/experiments/summary",
            "/api/map/geometry",
            "/api/trajectories",
            "/api/snapshot",
            "/api/sensing/status",
            "/api/orchestration/state",
            "/api/orchestration/decisions",
            "/api/orchestration/benchmark",
            "/api/twin/session",
            "/api/twin/delta",
            "/api/network/multi",
        ]
        get_results = {}
        for ep in get_endpoints:
            r = client.get(ep)
            ok = r.status_code == 200
            body = r.json() if ok else r.text
            get_results[ep] = {"status": r.status_code, "ok": ok, "keys": sorted(body.keys()) if isinstance(body, dict) else type(body).__name__}
        checks["get_endpoints"] = get_results

        # 2. Simulation control POSTs & error validation
        r_start = client.post("/api/simulation/start", json={"mode": "predictive_control", "auto_advance": False})
        r_bad_mode = client.post("/api/simulation/start", json={"mode": "invalid_mode"})
        r_bad_traj = client.post("/api/simulation/start", json={"mode": "replay", "trajectory_id": "nonexistent_traj"})
        r_seek = client.post("/api/simulation/seek", json={"step_index": 5})
        r_bad_seek = client.post("/api/simulation/seek", json={"step_index": -1})
        r_stop = client.post("/api/simulation/stop")
        checks["simulation_control"] = {
            "start_status": r_start.status_code,
            "bad_mode_status": r_bad_mode.status_code,
            "bad_traj_status": r_bad_traj.status_code,
            "seek_status": r_seek.status_code,
            "bad_seek_status": r_bad_seek.status_code,
            "stop_status": r_stop.status_code,
        }

        # 3. Sensing & Orchestration POSTs
        r_sens_bad = client.post("/api/sensing/demo", json={"demo_id": "does_not_exist"})
        r_orch_mode = client.post("/api/orchestration/mode", json={"execution_mode": "advisory_only"})
        r_orch_bad = client.post("/api/orchestration/mode", json={"execution_mode": "yolo_mode"})
        client.post("/api/orchestration/mode", json={"execution_mode": "controlled_auto"})
        checks["sensing_and_orch_posts"] = {
            "bad_sensing_demo_status": r_sens_bad.status_code,
            "orch_mode_status": r_orch_mode.status_code,
            "orch_bad_mode_status": r_orch_bad.status_code,
        }

        # 4. Twin endpoints
        r_trst = client.post("/api/twin/reset", json={"mode": "PAIRED_CACHE_LIVE", "scenario_id": "p8_3_1_heldout_backup_viable_blockage"})
        r_tstep = client.post("/api/twin/step", json={"dt_s": 0.25})
        r_tstep_bad = client.post("/api/twin/step", json={"dt_s": 99.0})
        r_tfault = client.post("/api/twin/fault", json={"fault_type": "SNR_PENALTY", "start_time_s": 1.0, "duration_s": 1.0, "snr_penalty_db": 15.0})
        r_tfault_bad = client.post("/api/twin/fault", json={"fault_type": "BOGUS_FAULT"})
        r_tver = client.post("/api/twin/verify", json={"reason": "api_audit"})
        # Command in PAIRED_CACHE_LIVE should reject cleanly with 400
        r_tcmd_wrong_mode = client.post("/api/twin/command", json={"command_type": "CHANGE_SPEED", "entity_id": "UAV_01", "speed_mps": 10.0})
        # Reset to INTERACTIVE_GEOMETRIC_TWIN and send valid command
        client.post("/api/twin/reset", json={"mode": "INTERACTIVE_GEOMETRIC_TWIN"})
        r_tcmd_ok = client.post("/api/twin/command", json={"command_type": "SET_WAYPOINT", "entity_id": "UAV_01", "target_pos": [15.0, 50.0, 20.0], "speed_mps": 10.0})
        checks["twin_endpoints"] = {
            "reset_status": r_trst.status_code,
            "step_status": r_tstep.status_code,
            "step_bad_dt_status": r_tstep_bad.status_code,
            "fault_status": r_tfault.status_code,
            "fault_bad_status": r_tfault_bad.status_code,
            "verify_status": r_tver.status_code,
            "verify_queued": r_tver.json().get("queued") if r_tver.status_code == 200 else None,
            "cmd_wrong_mode_status": r_tcmd_wrong_mode.status_code,
            "cmd_interactive_ok_status": r_tcmd_ok.status_code,
        }

        # 5. Multi-node endpoints
        r_mrst = client.post("/api/network/multi/reset")
        r_mstep = client.post("/api/network/multi/step", json={"dt_s": 0.25, "include_clutter_ghost": True})
        r_mspawn = client.post("/api/network/multi/spawn", json={"entity_id": "UAV_AUDIT", "start_pos": [10.0, 30.0, 18.0], "priority": "HIGH"})
        r_mhealth = client.post("/api/network/multi/gnb_health", json={"gnb_id": "gNB_east", "health": "OUTAGE"})
        r_mcmd = client.post("/api/network/multi/command", json={"command_type": "CHANGE_SPEED", "entity_id": "UAV_AUDIT", "speed_mps": 14.0})
        r_mdespawn = client.post("/api/network/multi/despawn", json={"entity_id": "UAV_AUDIT"})
        r_mdespawn_bad = client.post("/api/network/multi/despawn", json={"entity_id": "UAV_NONEXISTENT"})
        checks["multi_network_endpoints"] = {
            "reset_status": r_mrst.status_code,
            "step_status": r_mstep.status_code,
            "spawn_status": r_mspawn.status_code,
            "gnb_health_status": r_mhealth.status_code,
            "command_status": r_mcmd.status_code,
            "despawn_status": r_mdespawn.status_code,
            "despawn_nonexistent_status": r_mdespawn_bad.status_code,
        }

        # 6. WebSockets (full & delta)
        with client.websocket_connect("/ws/telemetry?mode=full") as ws_f:
            txt_f = ws_f.receive_text()
            obj_f = json.loads(txt_f)
        with client.websocket_connect("/ws/telemetry?mode=delta") as ws_d:
            txt_d = ws_d.receive_text()
            obj_d = json.loads(txt_d)
        checks["websocket"] = {
            "full_bytes": len(txt_f.encode("utf-8")),
            "full_keys": sorted(obj_f.keys()),
            "delta_bytes": len(txt_d.encode("utf-8")),
            "delta_keys": sorted(obj_d.keys()),
        }

        # 7. Concurrent requests check
        client.post("/api/twin/reset", json={"mode": "PAIRED_CACHE_LIVE", "scenario_id": "p8_3_1_heldout_backup_viable_blockage"})
        def _hit(idx: int) -> int:
            ep = "/api/snapshot" if idx % 2 == 0 else "/api/twin/step"
            return client.get(ep).status_code if idx % 2 == 0 else client.post(ep, json={"dt_s": 0.25}).status_code

        with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
            codes = list(ex.map(_hit, range(12)))
        checks["concurrency"] = {"statuses": codes, "all_200": all(c == 200 for c in codes)}

    return checks


def audit_failure_and_edge_cases() -> Dict[str, Any]:
    from network_intelligence.phase8_6 import AutonomousRecoveryController, CausalPropagationPredictor, SafetyPolicyConfig
    from network_intelligence.phase8_8 import CoordinatedResourceAllocator
    from network_intelligence.phase8_5.session import DigitalTwinSession, SessionConfig, SessionMode
    from network_intelligence.phase8_5.faults import FaultSpec, FaultType
    from agents.workflows import SupervisoryAgentWorkflow

    out: Dict[str, Any] = {}

    # 1. Missing AI model bundle -> fallback behavior
    missing_pred = CausalPropagationPredictor(bundle_path=Path("nonexistent_bundle.joblib"))
    fb_clear = missing_pred.predict_step({"geom_los": True, "prev_verified_snr_db": 20.0})
    fb_blocked = missing_pred.predict_step({"geom_los": False, "prev_verified_snr_db": -5.0})
    out["missing_model_fallback"] = {
        "available": missing_pred.available,
        "clear_pred": fb_clear,
        "blocked_pred": fb_blocked,
    }

    # 2. Empty / single candidate path lists
    ctrl_1gnb = AutonomousRecoveryController(["gNB_primary"], SafetyPolicyConfig())
    ls_1 = ctrl_1gnb.link_manager.init_state(0, 0)
    snrs_1 = np.full((1, 16), -4.0, dtype=float)
    rec_1 = ctrl_1gnb.step(
        link_state=ls_1, step_index=1, timestamp_s=0.25, beam_snrs_t=snrs_1,
        prediction={"blockage_prob": 0.9, "confidence": 0.9}, primary_los_viable=False, backup_los_viable=False,
    )
    alloc = CoordinatedResourceAllocator()
    empty_alloc = alloc.allocate_coordinated(entities=[{"entity_id": "U1", "position": [0, 0, 10]}], gnbs=[])
    out["empty_candidate_paths"] = {
        "single_gnb_action": rec_1.selected_action,
        "single_gnb_after": rec_1.serving_gnb_after,
        "zero_gnb_assignments": len(empty_alloc),
    }

    # 3. Corrupted / NaN beam SNRs & comm_stale=True
    ctrl_nan = AutonomousRecoveryController(["gNB_primary", "gNB_backup"], SafetyPolicyConfig())
    ls_nan = ctrl_nan.link_manager.init_state(0, 0)
    snrs_nan = np.full((2, 16), np.nan, dtype=float)
    rec_nan = ctrl_nan.step(
        link_state=ls_nan, step_index=2, timestamp_s=0.5, beam_snrs_t=snrs_nan,
        prediction={"blockage_prob": 0.95, "confidence": 0.95}, comm_stale=True,
    )
    out["nan_and_stale_inputs"] = {
        "selected_action": rec_nan.selected_action,
        "serving_gnb_after": rec_nan.serving_gnb_after,
        "cur_snr_db": rec_nan.cur_snr_db,
        "safety_approved": rec_nan.safety_approved,
    }

    # 4. DigitalTwinSession Fault Injection (TELEMETRY_DROPOUT + SENSOR_FREEZE)
    faults = [
        FaultSpec("f1", FaultType.TELEMETRY_DROPOUT, start_time_s=0.75, duration_s=1.0, target_entity="comm"),
        FaultSpec("f2", FaultType.SENSOR_CONFIDENCE_DEGRADATION, start_time_s=1.0, duration_s=1.0, target_entity="sensing", conf_multiplier=0.2),
    ]
    sess = DigitalTwinSession(
        SessionConfig(mode=SessionMode.PAIRED_CACHE_LIVE, scenario_id="p8_3_1_heldout_backup_viable_blockage", enable_async_verification=False),
        fault_specs=faults,
    )
    sess.initialize()
    sess.start()
    fault_trace = []
    for _ in range(10):
        sp = sess.step(0.25)
        fault_trace.append({
            "t_s": sp.simulation_time_s,
            "comm_available": sp.link_states.get("comm_available"),
            "comm_stale": sp.link_states.get("comm_stale"),
            "radar_available": sp.sensing_state.get("radar_available"),
            "active_faults": [f["fault_type"] for f in sp.fault_state.get("active_faults", ())],
            "rec_action": (sp.decisions.get("recovery_decision") or {}).get("selected_action"),
        })
    out["fault_injection_resilience"] = fault_trace

    # 5. Agent workflow partial failures (TIMEOUT + RAISE)
    wf = SupervisoryAgentWorkflow()
    res_fail = wf.run({
        "request_id": "audit_fail_1",
        "scenario_id": "audit_fail",
        "trajectory_id": "audit_fail",
        "timestamp_s": 1.0,
        "channel_snapshot": {"snr_proxy_db": 16.0, "los_available": True, "path_count": 3},
        "prediction_snapshot": {"degradation_prob": 0.1, "outage_prob": 0.05, "los_to_nlos_prob": 0.1},
        "controller_state": {"serving_gnb_id": "gNB_primary", "serving_beam_idx": 0, "measured_snr_db": 16.0, "last_action": "MAINTAIN"},
        "beam_candidates": [{"beam_id": 0, "snr_db": 16.0}],
        "sensing_tracks": [],
        "injected_faults": {"PredictionAgent": "TIMEOUT", "NetworkStrategyAgent": "RAISE"},
    })
    out["agent_fault_isolation"] = {
        "failed_agents": res_fail["coordination_report"]["failed_agents"],
        "deterministic_fallback_used": res_fail["supervisory_decision"]["deterministic_fallback_used"],
        "approved_action": res_fail["supervisory_decision"]["approved_action"],
        "escalation_required": res_fail["supervisory_decision"]["escalation_required"],
    }

    return out


def audit_e2e_multi_seed_and_negative_controls() -> Dict[str, Any]:
    from network_intelligence.phase8_5.session import DigitalTwinSession, SessionConfig, SessionMode
    from network_intelligence.phase8_5.faults import FaultSpec, FaultType

    # Run PAIRED_CACHE_LIVE across all available cached scenarios
    import pickle
    with (PROJECT_ROOT / "simulation/outputs/phase8_4/cached_comm_scenarios.pkl").open("rb") as f:
        cc = pickle.load(f)

    scenario_outcomes: Dict[str, Any] = {}
    for sid in sorted(cc.keys()):
        sess = DigitalTwinSession(
            SessionConfig(mode=SessionMode.PAIRED_CACHE_LIVE, scenario_id=sid, enable_async_verification=False)
        )
        sess.initialize()
        sess.start()
        n_frames = len(cc[sid][0])
        snaps = [sess.step(0.25) for _ in range(n_frames)]
        actions = [(s.decisions.get("recovery_decision") or {}).get("selected_action") for s in snaps]
        gnbs = [(s.decisions.get("recovery_decision") or {}).get("serving_gnb_after") for s in snaps]
        cfs = [s.decisions.get("counterfactual_verification") for s in snaps if s.decisions.get("counterfactual_verification")]
        scenario_outcomes[sid] = {
            "steps": n_frames,
            "gnb_switches": sum(1 for i in range(1, len(gnbs)) if gnbs[i] != gnbs[i - 1]),
            "unique_actions": sorted(set(a for a in actions if a)),
            "verifications_count": len(cfs),
            "verification_labels": [c["outcome_label"] for c in cfs],
            "cf_gains_db": [c["counterfactual_gain_db"] for c in cfs],
        }

    # Negative control: multi-seed SNR noise jitter on healthy scenario (should stay stable without spurious switches)
    neg_ctrl_switches = []
    for seed in (7, 42, 99):
        sess = DigitalTwinSession(
            SessionConfig(mode=SessionMode.PAIRED_CACHE_LIVE, scenario_id="p8_3_demo1_obstructed_drone", fault_seed=seed, enable_async_verification=False),
            fault_specs=[FaultSpec("jitter", FaultType.LINK_QUALITY_DEGRADATION, start_time_s=0.5, duration_s=0.5, target_entity="gNB_primary", snr_penalty_db=2.0, seed=seed)],
        )
        sess.initialize()
        sess.start()
        snaps = [sess.step(0.25) for _ in range(12)]
        gnbs = [(s.decisions.get("recovery_decision") or {}).get("serving_gnb_after") for s in snaps]
        neg_ctrl_switches.append(sum(1 for i in range(1, len(gnbs)) if gnbs[i] != gnbs[i - 1]))

    return {
        "all_cached_scenarios_e2e": scenario_outcomes,
        "negative_control_mild_jitter_switches_by_seed": neg_ctrl_switches,
    }


def verify_historical_checksums() -> Dict[str, Any]:
    def _sha256(p: Path) -> str:
        h = hashlib.sha256()
        with p.open("rb") as f:
            for chunk in iter(lambda: f.read(65536), b""):
                h.update(chunk)
        return h.hexdigest()

    results = {}
    for label, rel in [
        ("legacy_190_baseline", "simulation/outputs/phase8_5_2/historical_checksums_baseline.json"),
        ("pre_stage_8_5_3_207_baseline", "simulation/outputs/phase8_5_3/pre_execution_checksums.json"),
    ]:
        p = PROJECT_ROOT / rel
        if not p.exists():
            results[label] = {"exists": False}
            continue
        data = json.loads(p.read_text(encoding="utf-8"))
        files_map = data.get("files", data) if isinstance(data, dict) else {}
        if isinstance(files_map, dict) and "checksums" in files_map:
            files_map = files_map["checksums"]
        changed = []
        missing = []
        checked = 0
        for f_rel, expected in files_map.items():
            if not isinstance(expected, str):
                continue
            checked += 1
            fp = PROJECT_ROOT / f_rel
            if not fp.exists():
                missing.append(f_rel)
            elif _sha256(fp) != expected:
                changed.append(f_rel)
        results[label] = {
            "checked_files": checked,
            "unchanged_files": checked - len(changed) - len(missing),
            "changed": changed,
            "missing": missing,
        }
    return results


def main() -> None:
    report = {
        "backend_api_audit": audit_backend_apis(),
        "failure_and_edge_cases": audit_failure_and_edge_cases(),
        "e2e_multi_seed_and_negative_controls": audit_e2e_multi_seed_and_negative_controls(),
        "historical_checksums": verify_historical_checksums(),
    }
    out_p = OUT_DIR / "evidence_04_api_and_e2e.json"
    out_p.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("Saved:", out_p)
    print("GET endpoints all 200:", all(v["ok"] for v in report["backend_api_audit"]["get_endpoints"].values()))
    print("Concurrency all 200:", report["backend_api_audit"]["concurrency"]["all_200"])
    print("Historical checksums:", report["historical_checksums"])


if __name__ == "__main__":
    main()
