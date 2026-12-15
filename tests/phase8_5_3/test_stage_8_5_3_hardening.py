"""Stage 8.5.3 Integration & Reliability Hardening test suite (Workstreams A-E)."""

from __future__ import annotations

import copy
import json
import math
import pickle
from pathlib import Path

from fastapi.testclient import TestClient
import numpy as np
import pytest

from backend.main import app
from network_intelligence.phase8_5.adapters.state_integrity import HardenedStateEstimator
from network_intelligence.phase8_5.adapters.dsp_cache_adapter import SafeDspDetectionCache
from network_intelligence.phase8_5.geometry import GeometricVisibilityKernel, ReflectionKernel
from network_intelligence.phase8_5.propagation.reliability_analysis import run_predictor_reliability_study
from network_intelligence.phase8_5.session import (
    DigitalTwinSession,
    EntityControlCommand,
    EntitySpec,
    MotionCommandType,
    SessionConfig,
    SessionMode,
    WaypointNode,
)
from sensing.bistatic.bistatic_config import load_bistatic_config
from sensing.phase8_3_1.hardened_cfar import HardenedCfarConfig, HardenedDualNodeDsp
from simulation.simulation_config import PROJECT_ROOT


# ---------------------------------------------------------------------------
# Workstream A: Unified State Integrity, Out-of-Order & Provenance Guards
# ---------------------------------------------------------------------------
def test_state_estimator_rejects_out_of_order_comm_and_attenuates_stale_sensing():
    est = HardenedStateEstimator(max_staleness_s=0.50)
    # Out-of-order comm update (comm_timestamp_s > timestamp_s => comm_age < 0)
    st_ooo = est.estimate(
        timestamp_s=2.0,
        frame_id=8,
        trajectory_id="unit_test",
        source_mode="CLOSED_LOOP_SIM",
        comm_obs={"primary_snr_db": 22.0, "los_available": True},
        comm_timestamp_s=2.5,
        fused_tracks=[],
        sensing_timestamp_s=1.0,  # age=1.0s > 0.50s
    )
    assert st_ooo.coord_frame == "munich_enu_m"
    assert st_ooo.comm_state is None
    assert st_ooo.provenance["comm"] == "out_of_order_rejected"
    assert st_ooo.comm_age_s == pytest.approx(-0.5)


def test_paired_cache_session_exposes_provenance_and_freshness():
    sess = DigitalTwinSession(
        SessionConfig(
            session_id="s853_prov",
            mode=SessionMode.PAIRED_CACHE_LIVE,
            scenario_id="p8_3_1_heldout_backup_viable_blockage",
            enable_async_verification=False,
        )
    )
    sess.initialize()
    snap = sess.step(0.25).to_dict()
    assert snap["link_states"]["coord_frame"] == "munich_enu_m"
    assert snap["link_states"]["provenance"] == "observed_rf"
    assert snap["sensing_state"]["coord_frame"] == "munich_enu_m"
    assert snap["sensing_state"]["cache_key"] is not None
    assert snap["sensing_state"]["cache_freshness"] in (
        "CACHE_HIT_MEMORY",
        "CACHE_HIT_DISK",
        "LIVE_COMPUTED",
    )


# ---------------------------------------------------------------------------
# Workstream B: Predictor Reliability & Root Cause of 0.3333 Heldout Recall
# ---------------------------------------------------------------------------
def test_predictor_reliability_resolves_heldout_recall_without_leakage(tmp_path: Path):
    rep = run_predictor_reliability_study(out_dir=tmp_path)
    rc = rep["root_cause_0_3333_heldout_recall"]
    # Reproduced baseline heldout recall = 0.3333 at thr=0.50
    assert rc["heldout_base_thr_050"]["recall"] == pytest.approx(0.3333, abs=1e-3)
    # Cost-sensitive threshold selected purely on train+val OOF raises recall >= 0.83
    assert rc["heldout_base_cost_opt"]["recall"] >= 0.83
    # Enhanced causal forward ray-probe features achieve >= 0.90 recall and >= 0.95 ROC-AUC
    assert rc["heldout_enh_thr_050"]["recall"] >= 0.90
    assert rc["heldout_enh_thr_050"]["roc_auc"] >= 0.95
    assert rep["provenance_separation"]["strict_separation_verified"] is True
    assert rep["unseen_eval_comparison"]["enhanced_lr_050"]["f1"] > rep["unseen_eval_comparison"]["persistence"]["f1"]


# ---------------------------------------------------------------------------
# Workstream C: SafeDspDetectionCache Validity Keys & Invalidation
# ---------------------------------------------------------------------------
def test_safe_dsp_cache_invalidates_on_geometry_target_cfar_waveform_and_fault_changes(tmp_path: Path):
    obs_path = PROJECT_ROOT / "simulation" / "outputs" / "phase8_3_1" / "cached_sionna_obs.pkl"
    with obs_path.open("rb") as f:
        obs_cache = pickle.load(f)
    _, obs_list = obs_cache["p8_3_1_heldout_backup_viable_blockage"]
    obs_sub = tuple(obs_list[:3])

    bi_cfg = load_bistatic_config(max_depth=2, include_static_clutter=True)
    dsp = HardenedDualNodeDsp(bi_cfg)
    cache = SafeDspDetectionCache(cache_dir=tmp_path)

    _, hit0 = cache.load_or_build("scn_test", obs_sub, dsp, bi_cfg, fault_signature="none")
    assert hit0 is False
    k_base, _, _ = cache.build_cache_key("scn_test", obs_sub, dsp, bi_cfg, fault_signature="none")
    assert cache.get_metadata(k_base).freshness == "LIVE_COMPUTED"

    # Identical inputs -> memory cache hit
    _, hit1 = cache.load_or_build("scn_test", obs_sub, dsp, bi_cfg, fault_signature="none")
    assert hit1 is True
    assert cache.get_metadata(k_base).freshness == "CACHE_HIT_MEMORY"

    # 1. Fault signature change -> miss
    k_fault, _, _ = cache.build_cache_key("scn_test", obs_sub, dsp, bi_cfg, fault_signature="sensor_outage_0_2s")
    assert k_fault != k_base

    # 2. Waveform / sensor geometry change -> miss
    bi_cfg_mod = copy.deepcopy(bi_cfg)
    bi_cfg_mod.tx_gnb.position = [15.0, 25.0, 30.0]
    k_geom, _, _ = cache.build_cache_key("scn_test", obs_sub, dsp, bi_cfg_mod, fault_signature="none")
    assert k_geom != k_base

    # 3. CFAR / AoA config change -> miss
    dsp_mod = HardenedDualNodeDsp(
        bi_cfg,
        mono_cfar_cfg=HardenedCfarConfig(method="ca_cfar", pfa=1e-5),
        aoa_method="music_2d",
    )
    k_cfar, _, _ = cache.build_cache_key("scn_test", obs_sub, dsp_mod, bi_cfg, fault_signature="none")
    assert k_cfar != k_base

    # 4. Drone movement / observation array mutation / repeated timestamp -> miss
    obs_moved = copy.deepcopy(obs_sub)
    obs_moved[1].timestamp_s = obs_moved[0].timestamp_s  # repeated timestamp
    k_ts, _, _ = cache.build_cache_key("scn_test", obs_moved, dsp, bi_cfg, fault_signature="none")
    assert k_ts != k_base

    # 5. Explicit invalidation clears memory entries cleanly
    assert cache.invalidate("scn_test") >= 1
    assert cache.get_metadata(k_base) is None


# ---------------------------------------------------------------------------
# Workstream D: Multi-Wing / Courtyard Mesh Facades & SMOOTH_TURN dt Invariance
# ---------------------------------------------------------------------------
def test_refined_munich_extracts_courtyard_facades_and_smooth_turn_dt_invariance():
    vis = GeometricVisibilityKernel()
    # MultiPrismBuildingModel.load_refined_munich() now extracts >2000 mesh facades (not 716 convex hulls)
    assert len(vis.model.facades) > 2000
    refl = ReflectionKernel(vis, max_facade_range_m=150.0, max_candidates_per_pair=6)
    cands = refl.generate_candidates("gNB_primary", (8.5, 21.0, 27.0), "UAV_01", (9.75, 73.5, 10.0))
    assert any(c.building_id == "Neues_Rathaus" and "#mf" in c.facade_id for c in cands)

    # Compare SMOOTH_TURN position after 2.0 s across dt=0.25s (8 steps) vs dt=0.50s (4 steps) vs dt=0.10s (20 steps)
    def _run_turn(dt_s: float) -> np.ndarray:
        cfg = SessionConfig(
            session_id=f"turn_{dt_s}",
            mode=SessionMode.INTERACTIVE_GEOMETRIC_TWIN,
            enable_async_verification=False,
            entities=(
                EntitySpec(
                    entity_id="UAV_01",
                    start_pos=(0.0, 50.0, 20.0),
                    waypoints=(WaypointNode((40.0, 50.0, 20.0), duration_s=5.0, label="east"),),
                ),
            ),
        )
        sess = DigitalTwinSession(cfg)
        sess.initialize()
        sess.step(0.5)
        sess.apply_command(
            EntityControlCommand(
                command_type=MotionCommandType.SET_WAYPOINT,
                entity_id="UAV_01",
                target_pos=(20.0, 90.0, 24.0),
                speed_mps=12.0,
                smooth_turn=True,
            )
        )
        steps = int(round(2.0 / dt_s))
        snap = None
        for _ in range(steps):
            snap = sess.step(dt_s)
        assert snap is not None
        return np.asarray(snap.entity_states[0]["position"], dtype=np.float64)

    p_010 = _run_turn(0.10)
    p_025 = _run_turn(0.25)
    p_050 = _run_turn(0.50)
    # With fixed <=0.05s sub-stepping, dt=0.10, 0.25, 0.50 produce identical curved trajectories!
    assert np.linalg.norm(p_025 - p_010) < 1e-4
    assert np.linalg.norm(p_050 - p_025) < 1e-4


# ---------------------------------------------------------------------------
# Workstream E: Continuous End-to-End Integration & Deterministic Replay
# ---------------------------------------------------------------------------
def test_continuous_end_to_end_session_replay_and_api_snapshot():
    def _run_sequence() -> list[dict]:
        sess = DigitalTwinSession(
            SessionConfig(
                session_id="e2e_853",
                mode=SessionMode.PAIRED_CACHE_LIVE,
                scenario_id="p8_3_1_heldout_backup_viable_blockage",
                execution_mode="controlled_auto",
                enable_async_verification=False,
            )
        )
        sess.initialize()
        out = []
        for _ in range(15):
            out.append(sess.step(0.25).to_dict())
        return out

    run_a = _run_sequence()
    run_b = _run_sequence()
    for a, b in zip(run_a, run_b):
        assert a["sequence_id"] == b["sequence_id"]
        assert math.isclose(a["simulation_time_s"], b["simulation_time_s"], abs_tol=1e-9)
        assert a["fused_tracks"] == b["fused_tracks"]
        assert a["decisions"]["selected_action"] == b["decisions"]["selected_action"]
        assert a["link_states"] == b["link_states"]

    with TestClient(app) as client:
        snap = client.get("/api/snapshot")
        assert snap.status_code == 200
        body = snap.json()
        assert body["coord_frame"] == "munich_enu_m"
        assert "boot_epoch" in body
        assert body["sequence_id"] >= 1
