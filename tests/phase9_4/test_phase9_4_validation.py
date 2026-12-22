"""Phase 9.4 Comprehensive Automated Validation Suite (Stages A, C, D, G, H, I, K, L, M)."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from backend.main import app
from network_intelligence.phase9_4.demonstrator import run_autonomous_7act_demonstration
from network_intelligence.phase9_4.metrics import compute_paired_statistics
from network_intelligence.phase9_4.policies import (
    ABLATION_VARIANTS,
    COMPARISON_POLICIES,
    SharedPhase94Kernels,
    run_phase94_episode,
)
from network_intelligence.phase9_4.scenarios import (
    ALL_SCENARIOS_D1_D8,
    DynamicBoxObstacle,
    DynamicObstacleVisibilityKernel,
    build_scenario_spec,
)


@pytest.fixture(scope="module")
def shared_kernels() -> SharedPhase94Kernels:
    return SharedPhase94Kernels.create_default()


def test_dynamic_obstacle_visibility_invalidates_and_blocks(shared_kernels: SharedPhase94Kernels) -> None:
    dyn = DynamicObstacleVisibilityKernel(shared_kernels.base_vis)
    obs = [
        DynamicBoxObstacle(
            obstacle_id="TEST_WALL",
            center_start_m=(20.0, 74.0, 14.0),
            center_end_m=(20.0, 74.0, 14.0),
            half_extents_m=(2.0, 4.0, 10.0),
            start_tick=3,
            end_tick=6,
        )
    ]
    dyn.set_obstacles(1, obs)
    r1 = dyn.check_visibility("gNB_primary", (14.0, 74.0, 14.0), "UAV_01", (28.0, 74.0, 14.0))
    assert r1.status.value == "LOS"

    v_before = dyn.geometry_version
    dyn.set_obstacles(4, obs)
    assert dyn.geometry_version != v_before
    r4 = dyn.check_visibility("gNB_primary", (14.0, 74.0, 14.0), "UAV_01", (28.0, 74.0, 14.0))
    assert r4.status.value == "NLOS"
    assert r4.obstructing_building_id == "TEST_WALL"


@pytest.mark.parametrize("scenario_id", ALL_SCENARIOS_D1_D8)
def test_all_eight_scenarios_execute_cleanly_for_full_aethersense(
    shared_kernels: SharedPhase94Kernels, scenario_id: str
) -> None:
    res = run_phase94_episode(
        policy="FULL_AETHERSENSE",
        scenario_id=scenario_id,
        fleet_size=4,
        seed=2099,
        steps=10,
        kernels=shared_kernels,
        capture_traces=(scenario_id == "D8_COMBINED_ADVERSE"),
    )
    assert res["ground_truth_accessed"] is False
    assert res["excluded"] is False
    assert res["commits_succeeded"] > 0
    if scenario_id == "D1_OPEN_ENVIRONMENT":
        assert res["unnecessary_handovers"] == 0
        assert res["outage_entity_ticks"] == 0
    if scenario_id == "D8_COMBINED_ADVERSE":
        traces = res["decision_traces"]
        assert len(traces) == 40
        required_keys = {
            "estimated_env_state",
            "observation_confidence",
            "fused_track_info",
            "current_link_estimate",
            "predicted_future_link",
            "prediction_uncertainty",
            "candidate_alternatives",
            "objective_contributions",
            "selected_action",
            "safety_gate_decision",
            "commit_result",
            "measured_outcome",
        }
        assert required_keys.issubset(traces[0].keys())


@pytest.mark.parametrize("policy_id", COMPARISON_POLICIES)
def test_all_comparison_policies_run_fairly_without_truth_leakage(
    shared_kernels: SharedPhase94Kernels, policy_id: str
) -> None:
    res = run_phase94_episode(
        policy=policy_id,
        scenario_id="D4_DENSE_NETWORK",
        fleet_size=4,
        seed=2001,
        steps=12,
        kernels=shared_kernels,
    )
    assert res["ground_truth_accessed"] is False
    assert res["policy"] == policy_id
    if policy_id == "FULL_AETHERSENSE":
        assert res["capacity_violations"] == 0
        assert res["min_snr_db"] > 15.0


@pytest.mark.parametrize("ablation_id", ABLATION_VARIANTS)
def test_all_ablation_variants_preserve_safety_and_correctness(
    shared_kernels: SharedPhase94Kernels, ablation_id: str
) -> None:
    res = run_phase94_episode(
        policy=ablation_id,
        scenario_id="D2_URBAN_OBSTRUCTION",
        fleet_size=4,
        seed=4001,
        steps=8,
        kernels=shared_kernels,
    )
    assert res["ground_truth_accessed"] is False
    assert res["excluded"] is False
    assert res["commits_succeeded"] > 0


def test_paired_bootstrap_and_wilcoxon_statistics() -> None:
    a = [27.5, 28.1, 26.9, 27.8, 28.4, 27.2, 27.9, 28.0, 27.7, 28.2]
    b = [24.1, 25.0, 23.8, 24.4, 25.2, 23.9, 24.7, 24.6, 24.2, 24.9]
    stats = compute_paired_statistics(a, b, higher_is_better=True, n_boot=2000, seed=42)
    assert stats["valid"] is True
    assert stats["n_pairs"] == 10
    assert stats["wins_a"] == 10
    assert stats["losses_a"] == 0
    assert stats["mean_diff_a_minus_b"] > 2.5
    assert stats["significant_0_05"] is True


def test_reproducible_7act_demonstrator_end_to_end(shared_kernels: SharedPhase94Kernels, tmp_path: Path) -> None:
    kpis = run_autonomous_7act_demonstration(seed=2026, out_dir=tmp_path, kernels=shared_kernels)
    assert kpis["ground_truth_isolated_operationally"] is True
    m = kpis["full_aethersense_7act_metrics"]
    assert m["capacity_violations"] == 0
    assert m["outage_entity_ticks"] == 0
    assert m["min_snr_db"] > 0.0
    assert m["p10_snr_db"] > 20.0
    assert m["mean_snr_db"] > 24.0
    assert len(kpis["act_highlights"]) == 7
    assert (tmp_path / "phase9_4_demo_timeline.json").exists()
    assert (tmp_path / "phase9_4_demo_kpis.json").exists()
    assert (tmp_path / "phase9_4_demo_decision_report.md").exists()


def test_backend_api_stage_l_and_websocket_contracts() -> None:
    with TestClient(app) as client:
        for path in (
            "/api/health",
            "/api/snapshot",
            "/api/twin/session",
            "/api/network/multi",
            "/api/orchestration/state",
            "/api/controller/status",
            "/api/predictions/latest",
            "/api/channel/current",
            "/api/map/geometry",
            "/api/phase9_4/demonstrator",
        ):
            r = client.get(path)
            assert r.status_code == 200, f"GET {path} failed: {r.text}"

        demo_body = client.get("/api/phase9_4/demonstrator").json()
        assert demo_body["api_version"] == "phase9_4_v1"
        assert demo_body["ground_truth_isolated_operationally"] is True
        op = demo_body["live_operational_state"]
        ev = demo_body["isolated_evaluation_truth"]
        assert "cooperative_fused_tracks" in op
        assert "cooperative_decision" in op
        assert ev["provenance"] == "EVALUATION_TRUTH_ONLY"

        step_r = client.post("/api/network/multi/step", json={"dt_s": 0.25})
        assert step_r.status_code == 200
        assert step_r.json()["ground_truth_isolated"] is True

        twin_r = client.post("/api/twin/step", json={"dt_s": 0.25})
        assert twin_r.status_code == 200

        with client.websocket_connect("/ws/telemetry?mode=full") as ws:
            msg = ws.receive_json()
            assert "multi_network" in msg
            assert "twin" in msg
            assert "prediction" in msg
            assert "sequence_id" in msg
