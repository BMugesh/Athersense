"""Phase 8.9 Versioned 20-Scenario Integration Suite."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import math
import time
from typing import Any, Callable, Dict, List, Optional, Tuple

import numpy as np

from agents.workflows import SupervisoryAgentWorkflow
from controller.link_manager import LinkState
from network_intelligence.phase8_5.adapters.state_integrity import HardenedStateEstimator
from network_intelligence.phase8_5.faults import FaultSpec, FaultType
from network_intelligence.phase8_5.geometry import (
    GeometricVisibilityKernel,
    ReflectionKernel,
    VisibilityStatus,
)
from network_intelligence.phase8_5.geometry.multi_prism_model import extract_vertical_facades_from_mesh
from network_intelligence.phase8_5.session import (
    DigitalTwinSession,
    EntityControlCommand,
    EntitySpec,
    MotionCommandType,
    SessionConfig,
    SessionMode,
    WaypointNode,
)
from network_intelligence.phase8_6 import (
    AutonomousRecoveryController,
    CausalPropagationPredictor,
    SafetyPolicyConfig,
)
from network_intelligence.phase8_8 import (
    DronePriority,
    MultiDroneNetworkSession,
    SensorNodeHealth,
)


@dataclass
class ScenarioOutcome:
    scenario_id: str
    title: str
    passed: bool
    duration_ms: float
    checks: Dict[str, bool] = field(default_factory=dict)
    metrics: Dict[str, Any] = field(default_factory=dict)
    error: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "scenario_id": self.scenario_id,
            "title": self.title,
            "passed": self.passed,
            "duration_ms": self.duration_ms,
            "checks": dict(self.checks),
            "metrics": self.metrics,
            "error": self.error,
        }


def _shared_munich_geom() -> Tuple[GeometricVisibilityKernel, ReflectionKernel]:
    geom = GeometricVisibilityKernel()
    refl = ReflectionKernel(visibility_kernel=geom)
    return geom, refl


def _run_01_open_los() -> Tuple[Dict[str, bool], Dict[str, Any]]:
    geom, _ = _shared_munich_geom()
    vis = geom.check_visibility("gNB_primary", (8.5, 21.0, 27.0), "UAV_01", (12.0, 35.0, 32.0))
    return (
        {"open_los": vis.status == VisibilityStatus.LOS, "no_blocker": vis.obstructing_building_id is None},
        {"status": vis.status.value, "distance_m": round(vis.path_distance_m, 2)},
    )


def _run_02_urban_los() -> Tuple[Dict[str, bool], Dict[str, Any]]:
    sess = DigitalTwinSession(
        SessionConfig(
            mode=SessionMode.INTERACTIVE_GEOMETRIC_TWIN,
            enable_async_verification=False,
            entities=(
                EntitySpec(
                    entity_id="UAV_01",
                    start_pos=(10.0, 42.0, 24.0),
                    waypoints=(WaypointNode((18.0, 62.0, 24.0), duration_s=3.0),),
                ),
            ),
        )
    )
    sess.initialize()
    sess.start()
    snap = sess.step(0.25)
    vis = snap.geometric_visibility["per_entity"]["UAV_01"].get("gNB_primary", {})
    return (
        {"urban_los_active": vis.get("status") == "LOS", "valid_seq": snap.sequence_id >= 1},
        {"status": vis.get("status"), "seq": snap.sequence_id},
    )


def _run_03_urban_nlos() -> Tuple[Dict[str, bool], Dict[str, Any]]:
    geom, _ = _shared_munich_geom()
    vis = geom.check_visibility("gNB_primary", (8.5, 21.0, 27.0), "UAV_01", (185.0, 25.0, 12.0))
    return (
        {"urban_nlos_blocked": vis.status != VisibilityStatus.LOS, "has_blocker": vis.obstructing_building_id is not None},
        {"status": vis.status.value, "blocker": vis.obstructing_building_id},
    )


def _run_04_building_edge_diffraction() -> Tuple[Dict[str, bool], Dict[str, Any]]:
    geom, _ = _shared_munich_geom()
    # Probe altitudes sweeping across Alter_Hof roofline (max_z ~ 30.6m) for grazing/diffraction clearance
    low_vis = geom.check_visibility("gNB_primary", (8.5, 21.0, 27.0), "UAV_low", (185.0, 25.0, 20.0))
    high_vis = geom.check_visibility("gNB_primary", (8.5, 21.0, 27.0), "UAV_high", (185.0, 25.0, 42.0))
    return (
        {
            "low_obstructed": low_vis.status == VisibilityStatus.NLOS,
            "high_clears_roof": high_vis.status == VisibilityStatus.LOS,
        },
        {
            "low_status": low_vis.status.value,
            "high_status": high_vis.status.value,
            "blocker": low_vis.obstructing_building_id,
        },
    )


def _run_05_reflection_dominated() -> Tuple[Dict[str, bool], Dict[str, Any]]:
    geom, refl = _shared_munich_geom()
    cands = refl.generate_candidates("gNB_primary", (8.5, 21.0, 27.0), "UAV_01", (-20.0, 72.0, 14.0))
    return (
        {"extracted_facades_gt_1000": len(geom.model.facades) > 1000, "found_reflection_candidates": len(cands) >= 1},
        {"facade_count": len(geom.model.facades), "candidate_count": len(cands)},
    )


def _run_06_los_to_nlos_transition() -> Tuple[Dict[str, bool], Dict[str, Any]]:
    sess = DigitalTwinSession(
        SessionConfig(
            mode=SessionMode.PAIRED_CACHE_LIVE,
            scenario_id="p8_3_1_heldout_backup_viable_blockage",
            enable_async_verification=False,
        )
    )
    sess.initialize()
    sess.start()
    blocks: List[float] = []
    actions: List[str] = []
    for _ in range(16):
        snap = sess.step(0.25)
        fc = snap.predictions.get("phase8_6_forecast") or {}
        rec = snap.decisions.get("recovery_decision") or {}
        if fc.get("blockage_prob") is not None:
            blocks.append(float(fc["blockage_prob"]))
        actions.append(str(rec.get("selected_action", "MAINTAIN")))
    return (
        {"max_block_prob_gt_0_3": (max(blocks) if blocks else 0.0) > 0.3, "steps_ok": len(actions) == 16},
        {"max_block_prob": round(max(blocks) if blocks else 0.0, 4), "unique_actions": sorted(set(actions))},
    )


def _run_07_approach_and_recession() -> Tuple[Dict[str, bool], Dict[str, Any]]:
    mn = MultiDroneNetworkSession()
    d0 = mn.step(0.25)
    pos0 = d0["ground_truth_entities"][0]["position"]
    mn.step(1.0)
    d1 = mn.step(1.0)
    pos1 = d1["ground_truth_entities"][0]["position"]
    dist = math.dist(pos0, pos1)
    return (
        {"drone_moved_gt_2m": dist > 2.0},
        {"displacement_m": round(dist, 2)},
    )


def _run_08_multiple_crossing_drones() -> Tuple[Dict[str, bool], Dict[str, Any]]:
    mn = MultiDroneNetworkSession()
    snap = mn.step(0.5)
    tracks = snap["fused_tracks"]
    assignments = snap["resource_assignments"]
    return (
        {"3_drones_tracked": len(tracks) == 3, "all_assigned": len(assignments) == 3},
        {"track_ids": [t["track_id"] for t in tracks]},
    )


def _run_09_simultaneous_multi_gnb_blockage() -> Tuple[Dict[str, bool], Dict[str, Any]]:
    ctrl = AutonomousRecoveryController(["gNB_primary", "gNB_backup"], SafetyPolicyConfig())
    snrs = np.full((2, 16), -8.0, dtype=np.float32)
    ls = ctrl.link_manager.init_state(0, 0)
    rec = ctrl.step(
        link_state=ls,
        step_index=6,
        timestamp_s=1.5,
        beam_snrs_t=snrs,
        prediction={"blockage_prob": 0.95, "confidence": 0.90, "predicted_snr_db": -10.0},
        primary_los_viable=False,
        backup_los_viable=False,
    )
    return (
        {
            "rejected_unsafe_handover": rec.serving_gnb_after == "gNB_primary",
            "entered_recovery_hold": rec.selected_action in ("RECOVERY_MODE", "MAINTAIN", "RE_EVALUATE"),
        },
        {"selected_action": rec.selected_action, "rejections": len(rec.rejections)},
    )


def _run_10_primary_failure_backup_recovery() -> Tuple[Dict[str, bool], Dict[str, Any]]:
    ctrl = AutonomousRecoveryController(["gNB_primary", "gNB_backup"], SafetyPolicyConfig(handover_hysteresis_db=1.5))
    snrs_fail = np.zeros((2, 16), dtype=np.float32)
    snrs_fail[0, :] = 2.0  # severely degraded primary link ahead of blockage
    snrs_fail[1, :] = 19.5
    ls = ctrl.link_manager.init_state(0, 0)
    rec1 = ctrl.step(
        link_state=ls,
        step_index=6,
        timestamp_s=1.5,
        beam_snrs_t=snrs_fail,
        prediction={"blockage_prob": 0.92, "confidence": 0.88, "predicted_snr_db": -4.0},
        primary_los_viable=False,
        backup_los_viable=True,
    )
    for step_offset in range(4):
        ctrl.step(
            link_state=ls,
            step_index=7 + step_offset,
            timestamp_s=1.75 + step_offset * 0.25,
            beam_snrs_t=snrs_fail,
            prediction={"blockage_prob": 0.1, "confidence": 0.9, "predicted_snr_db": 19.0},
            primary_los_viable=False,
            backup_los_viable=True,
        )
    ver_label = ctrl.verification_history[-1].outcome_label if ctrl.verification_history else None
    return (
        {
            "switched_to_backup": ls.serving_gnb_idx == 1,
            "verified_improved": ver_label == "IMPROVED",
        },
        {"action1": rec1.selected_action, "verification": ver_label},
    )


def _run_11_multi_node_fusion() -> Tuple[Dict[str, bool], Dict[str, Any]]:
    mn = MultiDroneNetworkSession()
    snap = mn.step(0.25)
    multi_src = [t for t in snap["fused_tracks"] if len(t["sensor_contributions"]) >= 2]
    return (
        {"multi_sensor_track_present": len(multi_src) >= 1},
        {"multi_sensor_tracks": len(multi_src)},
    )


def _run_12_sensor_outage() -> Tuple[Dict[str, bool], Dict[str, Any]]:
    mn = MultiDroneNetworkSession()
    mn.set_gnb_health("gNB_backup", SensorNodeHealth.OUTAGE)
    snap = mn.step(0.25)
    assigned = {a["serving_gnb_id"] for a in snap["resource_assignments"]}
    return (
        {"no_outage_gnb_assigned": "gNB_backup" not in assigned, "active_gnbs_eq_2": snap["metrics"]["active_gnb_count"] == 2},
        {"assigned_gnbs": sorted(assigned)},
    )


def _run_13_telemetry_loss() -> Tuple[Dict[str, bool], Dict[str, Any]]:
    sess = DigitalTwinSession(
        SessionConfig(enable_async_verification=False),
        fault_specs=[
            FaultSpec(
                fault_id="f_drop",
                fault_type=FaultType.TELEMETRY_DROPOUT,
                start_time_s=0.0,
                duration_s=5.0,
                target_entity="comm",
            )
        ],
    )
    sess.initialize()
    sess.start()
    snap = sess.step(0.25)
    active = [dict(f) for f in snap.fault_state.get("active_faults", ())]
    return (
        {"fault_active": "f_drop" in str(active)},
        {"active_faults": active},
    )


def _run_14_delayed_out_of_order_obs() -> Tuple[Dict[str, bool], Dict[str, Any]]:
    est = HardenedStateEstimator()
    obs_ok = est.estimate(
        timestamp_s=2.0,
        frame_id=1,
        trajectory_id="s14",
        source_mode="test",
        comm_obs={"serving_gnb": "gNB_primary", "beam_idx": 1, "snr_db": 18.0},
        comm_timestamp_s=1.8,
    )
    obs_ooo = est.estimate(
        timestamp_s=2.0,
        frame_id=2,
        trajectory_id="s14",
        source_mode="test",
        comm_obs={"serving_gnb": "gNB_primary", "beam_idx": 1, "snr_db": 18.0},
        comm_timestamp_s=3.5,
    )
    return (
        {
            "valid_age_accepted": obs_ok.provenance["comm"] == "observed_rf" and abs(float(obs_ok.comm_age_s or 0.0) - 0.2) < 1e-6,
            "future_ts_rejected_stale": obs_ooo.provenance["comm"] == "out_of_order_rejected" and float(obs_ooo.comm_age_s or 0.0) < 0.0 and obs_ooo.comm_state is None,
        },
        {"ok_prov": obs_ok.provenance["comm"], "ooo_prov": obs_ooo.provenance["comm"], "ooo_age_s": obs_ooo.comm_age_s},
    )


def _run_15_high_clutter_sensing() -> Tuple[Dict[str, bool], Dict[str, Any]]:
    mn = MultiDroneNetworkSession()
    snap = mn.step(0.25, include_clutter_ghost=True)
    return (
        {
            "ghosts_suppressed": snap["metrics"]["suppressed_ghost_or_dup_count"] >= 1,
            "tracks_clean_eq_3": snap["metrics"]["fused_track_count"] == 3,
        },
        {"suppressed": snap["metrics"]["suppressed_ghost_or_dup_count"]},
    )


def _run_16_low_rcs_target() -> Tuple[Dict[str, bool], Dict[str, Any]]:
    mn = MultiDroneNetworkSession()
    mn.set_gnb_health("gNB_east", SensorNodeHealth.DEGRADED)
    snap = mn.step(0.25)
    raw = [o for o in snap["raw_sensor_observations"] if o["sensor_id"] == "gNB_east"]
    return (
        {"degraded_sensor_observed": all(o["sensor_health"] == "DEGRADED" for o in raw)},
        {"degraded_obs": len(raw)},
    )


def _run_17_high_mobility() -> Tuple[Dict[str, bool], Dict[str, Any]]:
    sess = DigitalTwinSession(
        SessionConfig(
            mode=SessionMode.INTERACTIVE_GEOMETRIC_TWIN,
            enable_async_verification=False,
            entities=(
                EntitySpec(
                    entity_id="UAV_FAST",
                    start_pos=(0.0, 20.0, 20.0),
                    waypoints=(WaypointNode((180.0, 20.0, 24.0), duration_s=8.0, mode="smooth_turn"),),
                ),
            ),
        )
    )
    sess.initialize()
    sess.start()
    sess.apply_command(
        EntityControlCommand(
            command_type=MotionCommandType.CHANGE_SPEED,
            entity_id="UAV_FAST",
            speed_mps=24.0,
        )
    )
    for _ in range(12):
        snap = sess.step(0.25)
    spd = snap.entity_states[0]["speed_mps"]
    return (
        {"high_speed_sustained": spd >= 18.0},
        {"speed_mps": round(spd, 2)},
    )


def _run_18_conflicting_agent_recommendations() -> Tuple[Dict[str, bool], Dict[str, Any]]:
    wf = SupervisoryAgentWorkflow()
    res = wf.run({
        "request_id": "s18_conflict_check",
        "scenario_id": "conflict_check",
        "trajectory_id": "s18",
        "timestamp_s": 2.0,
        "channel_snapshot": {
            "snr_proxy_db": 4.0,
            "los_available": False,
            "path_count": 3,
            "diffraction_path_count": 1,
            "rms_delay_spread_ns": 110.0,
            "doppler_hz": -35.0,
            "backup_los_available": False,
            "backup_best_beam_snr_db": -3.0,
            "backup_best_beam_idx": 0,
        },
        "recent_history": [{"los_available": True}, {"los_available": False}],
        "prediction_snapshot": {
            "degradation_prob": 0.90,
            "outage_prob": 0.85,
            "los_to_nlos_prob": 0.92,
            "predicted_link_quality": 0.22,
            "predicted_snr_db": -1.5,
            "horizon_ms": 1000,
        },
        "controller_state": {
            "serving_gnb_id": "gNB_primary",
            "serving_beam_idx": 0,
            "measured_snr_db": 4.0,
            "last_action": "MAINTAIN",
        },
        "beam_candidates": [{"beam_id": 0, "snr_db": 4.0}],
        "sensing_tracks": [{"track_id": "T1", "status": "TENTATIVE", "track_confidence": 0.42, "position_uncertainty_m": 4.5}],
        "three_state_advisory": {"advisory_state": "CRITICAL", "predicted_blockage_prob": 0.90, "handover_recommended": True, "backup_los_prob": 0.05},
        "sensing_meta": {"radar_available": True, "sensing_stale": False},
    })
    sup = res["supervisory_decision"]
    return (
        {"blocks_unsafe_switch": sup["approved_action"] != "SWITCH_LINK", "deterministic_loop": not sup["llm_in_critical_loop"]},
        {"approved_action": sup["approved_action"], "conflicts": res["coordination_report"].get("conflicts", [])},
    )


def _run_19_recovery_action_failure_rollback() -> Tuple[Dict[str, bool], Dict[str, Any]]:
    ctrl = AutonomousRecoveryController(["gNB_primary", "gNB_backup"], SafetyPolicyConfig())
    snrs = np.zeros((2, 16), dtype=np.float32)
    snrs[0, :] = 15.0
    snrs[1, :] = 20.0
    ls = ctrl.link_manager.init_state(0, 0)
    rec1 = ctrl.step(
        link_state=ls,
        step_index=6,
        timestamp_s=1.5,
        beam_snrs_t=snrs,
        prediction={"blockage_prob": 0.85, "confidence": 0.90, "predicted_snr_db": 4.0},
        primary_los_viable=True,
        backup_los_viable=True,
        inject_exec_failure=True,
    )
    return (
        {"rolled_back": bool(rec1.rolled_back), "stayed_on_primary": ls.serving_gnb_idx == 0},
        {"rolled_back": rec1.rolled_back, "action": rec1.selected_action},
    )


def _run_20_full_integrated_long_duration() -> Tuple[Dict[str, bool], Dict[str, Any]]:
    wf = SupervisoryAgentWorkflow()
    sess = DigitalTwinSession(
        SessionConfig(
            mode=SessionMode.PAIRED_CACHE_LIVE,
            scenario_id="p8_3_1_heldout_backup_viable_blockage",
            enable_async_verification=False,
        )
    )
    sess.initialize()
    sess.start()
    verifications = 0
    agent_decisions = 0
    for step_idx in range(36):
        snap = sess.step(0.25)
        rec = snap.decisions.get("recovery_decision") or {}
        if snap.decisions.get("counterfactual_verification"):
            verifications += 1
        fc = snap.predictions.get("phase8_6_forecast") or {}
        adv = snap.predictions.get("advisory") or {}
        sup = wf.run({
            "request_id": f"s20_step_{step_idx}",
            "scenario_id": "long_duration",
            "trajectory_id": "s20",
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
                "predicted_link_quality": float(fc.get("predicted_link_quality") or 0.5),
            },
            "controller_state": {
                "serving_gnb_id": snap.link_states.get("serving_gnb_id", "gNB_primary"),
                "serving_beam_idx": int(snap.link_states.get("serving_beam_idx") or 0),
                "measured_snr_db": float(snap.link_states.get("primary_snr_db") or 0.0),
                "last_action": str(rec.get("selected_action", "MAINTAIN")),
            },
            "beam_candidates": [{"beam_id": 0, "snr_db": float(snap.link_states.get("primary_snr_db") or 0.0)}],
            "sensing_tracks": [dict(t) for t in snap.fused_tracks],
            "three_state_advisory": dict(adv),
            "sensing_meta": {"radar_available": True, "sensing_stale": False},
        })
        if sup["supervisory_decision"]["approved_action"]:
            agent_decisions += 1
    return (
        {"completed_36_ticks": sess.sequence_id == 36, "agent_loop_active": agent_decisions == 36},
        {"seq": sess.sequence_id, "verifications": verifications, "agent_decisions": agent_decisions},
    )


SCENARIO_SPECS: List[Tuple[str, str, Callable[[], Tuple[Dict[str, bool], Dict[str, Any]]]]] = [
    ("S01_open_los", "01. Open-area LoS", _run_01_open_los),
    ("S02_urban_los", "02. Urban LoS", _run_02_urban_los),
    ("S03_urban_nlos", "03. Urban NLoS", _run_03_urban_nlos),
    ("S04_edge_diffraction", "04. Building-edge diffraction", _run_04_building_edge_diffraction),
    ("S05_reflection_dominated", "05. Reflection-dominated propagation", _run_05_reflection_dominated),
    ("S06_los_to_nlos_transition", "06. LoS-to-NLoS transition", _run_06_los_to_nlos_transition),
    ("S07_approach_recession", "07. Drone approach & recession", _run_07_approach_and_recession),
    ("S08_crossing_drones", "08. Multiple crossing drones", _run_08_multiple_crossing_drones),
    ("S09_multi_gnb_blockage", "09. Simultaneous multi-gNB blockage", _run_09_simultaneous_multi_gnb_blockage),
    ("S10_primary_fail_backup", "10. Primary failure with backup recovery", _run_10_primary_failure_backup_recovery),
    ("S11_multi_node_fusion", "11. Multiple sensing-node fusion", _run_11_multi_node_fusion),
    ("S12_sensor_outage", "12. Sensor outage", _run_12_sensor_outage),
    ("S13_telemetry_loss", "13. Telemetry loss", _run_13_telemetry_loss),
    ("S14_delayed_ooo_obs", "14. Delayed & out-of-order observations", _run_14_delayed_out_of_order_obs),
    ("S15_high_clutter", "15. High-clutter sensing", _run_15_high_clutter_sensing),
    ("S16_low_rcs_target", "16. Low-RCS / degraded sensor target", _run_16_low_rcs_target),
    ("S17_high_mobility", "17. High-mobility smooth-turn trajectory", _run_17_high_mobility),
    ("S18_conflicting_agents", "18. Conflicting agent recommendations", _run_18_conflicting_agent_recommendations),
    ("S19_recovery_failure_rollback", "19. Recovery action failure & rollback", _run_19_recovery_action_failure_rollback),
    ("S20_long_duration_integrated", "20. Full integrated long-duration scenario", _run_20_full_integrated_long_duration),
]


def run_scenario(scenario_id: str) -> ScenarioOutcome:
    for sid, title, fn in SCENARIO_SPECS:
        if sid == scenario_id:
            t0 = time.perf_counter()
            try:
                checks, metrics = fn()
                return ScenarioOutcome(
                    scenario_id=sid,
                    title=title,
                    passed=all(checks.values()),
                    duration_ms=round((time.perf_counter() - t0) * 1000.0, 3),
                    checks=checks,
                    metrics=metrics,
                )
            except Exception as exc:
                return ScenarioOutcome(
                    scenario_id=sid,
                    title=title,
                    passed=False,
                    duration_ms=round((time.perf_counter() - t0) * 1000.0, 3),
                    error=str(exc),
                )
    raise KeyError(f"Unknown Phase 8.9 scenario_id={scenario_id!r}")


def run_all_20_scenarios() -> Dict[str, Any]:
    results = [run_scenario(sid).to_dict() for sid, _, _ in SCENARIO_SPECS]
    passed = sum(1 for r in results if r["passed"])
    return {
        "total_scenarios": len(results),
        "passed_scenarios": passed,
        "failed_scenarios": len(results) - passed,
        "all_passed": passed == len(results),
        "scenarios": results,
    }
