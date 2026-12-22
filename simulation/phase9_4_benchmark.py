"""Phase 9.4 Comprehensive Benchmark, Fleet Scaling, Ablation & Statistical Suite (Stages E, G, H, I).

Executes the pre-registered Phase 9.4 experiment matrix cleanly across worker processes
while keeping each worker's operational kernels initialized once and isolated from runtime traces.
"""

from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor, as_completed
import json
from pathlib import Path
import sys
import time
from typing import Any, Dict, List, Optional, Sequence, Tuple

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from network_intelligence.phase9_4.analysis import (
    aggregate_policy_scenario_distributions,
    compute_ablation_comparisons,
    compute_fleet_scaling_summary,
    compute_paired_policy_comparisons,
)
from network_intelligence.phase9_4.policies import (
    ABLATION_VARIANTS,
    COMPARISON_POLICIES,
    SharedPhase94Kernels,
    run_phase94_episode,
)
from network_intelligence.phase9_4.scenarios import ALL_SCENARIOS_D1_D8

OUT_DIR = PROJECT_ROOT / "simulation" / "outputs" / "phase9_4"

_WORKER_KERNELS: Optional[SharedPhase94Kernels] = None


def _init_worker() -> None:
    global _WORKER_KERNELS
    _WORKER_KERNELS = SharedPhase94Kernels.create_default()


def _run_task(task: Tuple[str, str, int, int, int]) -> Dict[str, Any]:
    policy, scenario_id, fleet_size, seed, steps = task
    try:
        return run_phase94_episode(
            policy=policy,
            scenario_id=scenario_id,
            fleet_size=fleet_size,
            seed=seed,
            steps=steps,
            dt_s=0.25,
            kernels=_WORKER_KERNELS,
            capture_traces=False,
        )
    except Exception as exc:
        return {
            "policy": policy,
            "scenario": scenario_id,
            "fleet_size": fleet_size,
            "seed": seed,
            "steps": steps,
            "excluded": True,
            "exclusion_reason": f"{type(exc).__name__}: {exc}",
        }


def _execute_parallel_tasks(
    tasks: Sequence[Tuple[str, str, int, int, int]],
    *,
    max_workers: int = 6,
    label: str = "study",
) -> List[Dict[str, Any]]:
    t0 = time.perf_counter()
    results: List[Dict[str, Any]] = []
    total = len(tasks)
    with ProcessPoolExecutor(max_workers=max_workers, initializer=_init_worker) as pool:
        futs = {pool.submit(_run_task, t): t for t in tasks}
        done = 0
        for fut in as_completed(futs):
            results.append(fut.result())
            done += 1
            if done % 120 == 0 or done == total:
                print(f"[{label}] {done}/{total} episodes finished ({time.perf_counter() - t0:.1f}s)", flush=True)
    # Canonical deterministic order
    results.sort(key=lambda r: (str(r["scenario"]), int(r["fleet_size"]), int(r["seed"]), str(r["policy"])))
    return results


def run_all_phase94_studies(max_workers: int = 6) -> Dict[str, Any]:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    t_all = time.perf_counter()

    # Study 1: Primary 30-seed paired N=4 comparison across all 8 scenarios x 6 policies (1,440 episodes)
    primary_tasks: List[Tuple[str, str, int, int, int]] = [
        (pol, sc, 4, sd, 20)
        for sc in ALL_SCENARIOS_D1_D8
        for sd in range(2001, 2031)
        for pol in COMPARISON_POLICIES
    ]
    primary_eps = _execute_parallel_tasks(primary_tasks, max_workers=max_workers, label="Study1_N4_30seeds")
    (OUT_DIR / "phase9_4_primary_n4_episodes.json").write_text(
        json.dumps({"study": "primary_n4_30seeds", "episodes": primary_eps}, indent=2),
        encoding="utf-8",
    )

    # Study 2: Multi-fleet scaling N = 2, 3, 6, 8, 10 across D2, D4, D6, D8 x 5 seeds x 6 policies (600 episodes)
    scale_scenarios = ("D2_URBAN_OBSTRUCTION", "D4_DENSE_NETWORK", "D6_GNB_OUTAGE", "D8_COMBINED_ADVERSE")
    scaling_tasks: List[Tuple[str, str, int, int, int]] = [
        (pol, sc, fl, sd, 16)
        for fl in (2, 3, 6, 8, 10)
        for sc in scale_scenarios
        for sd in range(3001, 3006)
        for pol in COMPARISON_POLICIES
    ]
    scaling_only_eps = _execute_parallel_tasks(scaling_tasks, max_workers=max_workers, label="Study2_FleetScale")
    # Combine with matching N=4 scenarios (first 5 seeds 2001..2005) for seamless N=2..10 summary
    n4_scale_slice = [
        e for e in primary_eps
        if e.get("scenario") in scale_scenarios and 2001 <= int(e.get("seed", 0)) <= 2005
    ]
    all_scaling_eps = scaling_only_eps + n4_scale_slice
    (OUT_DIR / "phase9_4_fleet_scaling_episodes.json").write_text(
        json.dumps({"study": "fleet_scale_n2_to_n10", "episodes": all_scaling_eps}, indent=2),
        encoding="utf-8",
    )

    # Study 3: Controlled Ablations (N=4, 15 paired seeds on accelerated ablations + 5 seeds on unaccelerated)
    abl_scenarios = (
        "D2_URBAN_OBSTRUCTION",
        "D3_DYNAMIC_OBSTRUCTION",
        "D4_DENSE_NETWORK",
        "D7_SENSOR_DEGRADATION",
        "D8_COMBINED_ADVERSE",
    )
    abl_tasks: List[Tuple[str, str, int, int, int]] = []
    for var in ABLATION_VARIANTS:
        if var == "ABL_UNACCELERATED":
            for sc in ("D2_URBAN_OBSTRUCTION", "D8_COMBINED_ADVERSE"):
                for sd in range(4001, 4006):
                    abl_tasks.append((var, sc, 4, sd, 20))
        else:
            for sc in abl_scenarios:
                for sd in range(4001, 4016):
                    abl_tasks.append((var, sc, 4, sd, 20))

    ablation_eps = _execute_parallel_tasks(abl_tasks, max_workers=max_workers, label="Study3_Ablations")
    (OUT_DIR / "phase9_4_ablation_episodes.json").write_text(
        json.dumps({"study": "controlled_ablations_n4", "episodes": ablation_eps}, indent=2),
        encoding="utf-8",
    )

    # Statistical analysis across all studies (Stage H)
    primary_dist = aggregate_policy_scenario_distributions(primary_eps)
    primary_paired = compute_paired_policy_comparisons(primary_eps)
    ablation_stats = compute_ablation_comparisons(ablation_eps)
    scaling_summary = compute_fleet_scaling_summary(all_scaling_eps)

    stats_payload = {
        "analysis_version": "phase9_4_stats_v1",
        "total_wall_time_s": round(time.perf_counter() - t_all, 2),
        "episode_counts": {
            "primary_n4": len(primary_eps),
            "fleet_scale_new": len(scaling_only_eps),
            "ablations": len(ablation_eps),
            "total_new_episodes": len(primary_eps) + len(scaling_only_eps) + len(ablation_eps),
        },
        "primary_n4_distributions": primary_dist,
        "primary_n4_paired_comparisons": primary_paired,
        "ablation_comparisons": ablation_stats,
        "fleet_scaling_summary": scaling_summary,
    }
    (OUT_DIR / "phase9_4_statistical_analysis.json").write_text(
        json.dumps(stats_payload, indent=2),
        encoding="utf-8",
    )

    # Stage I: Auditable Decision Explainability Traces
    k_local = SharedPhase94Kernels.create_default()
    trace_cases = (
        ("D1_OPEN_ENVIRONMENT", "FULL_AETHERSENSE", 4, 2001),
        ("D3_DYNAMIC_OBSTRUCTION", "FULL_AETHERSENSE", 4, 2001),
        ("D5_SUDDEN_LINK_DEGRADATION", "FULL_AETHERSENSE", 4, 2001),
        ("D6_GNB_OUTAGE", "FULL_AETHERSENSE", 4, 2001),
        ("D7_SENSOR_DEGRADATION", "FULL_AETHERSENSE", 4, 2001),
        ("D8_COMBINED_ADVERSE", "FULL_AETHERSENSE", 4, 2001),
        ("D8_COMBINED_ADVERSE", "REACTIVE_SELECTION", 4, 2001),
    )
    traces_out: Dict[str, Any] = {}
    for sc, pol, fl, sd in trace_cases:
        res = run_phase94_episode(
            policy=pol,
            scenario_id=sc,
            fleet_size=fl,
            seed=sd,
            steps=20,
            kernels=k_local,
            capture_traces=True,
        )
        key = f"{sc}__{pol}"
        all_t = res.pop("decision_traces", [])
        # Extract key decision moments (switches, rejections, holds, counterfactuals, and normal maintain)
        key_events = [
            tr for tr in all_t
            if (tr["selected_action"]["approved"] != "MAINTAIN")
            or (not tr["safety_gate_decision"]["approved"])
            or (tr["counterfactual_expected_improvement_db"] is not None)
            or tr["tick"] in (1, 8, 12, 19)
        ]
        traces_out[key] = {
            "summary": res,
            "sample_traces": key_events[:40],
        }
    (OUT_DIR / "phase9_4_decision_traces.json").write_text(
        json.dumps(traces_out, indent=2),
        encoding="utf-8",
    )
    return stats_payload


if __name__ == "__main__":
    summary = run_all_phase94_studies(max_workers=6)
    print(f"Completed all Phase 9.4 benchmark studies in {summary['total_wall_time_s']}s")
    print("Episode counts:", summary["episode_counts"])
