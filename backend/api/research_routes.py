"""Read-only FastAPI route surfacing real, unmodified UAV research artifacts."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Body, HTTPException

from backend.services.experiment_store import ExperimentStore

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
research_router = APIRouter(prefix="/api/research", tags=["Research Artifacts"])
experiment_store = ExperimentStore()


def _read_json(rel_path: str) -> Any:
    p = PROJECT_ROOT / rel_path
    if not p.exists():
        return None
    with p.open("r", encoding="utf-8") as f:
        return json.load(f)


def _metric_mean(d: Any) -> Any:
    if isinstance(d, dict) and "mean" in d:
        return d.get("mean")
    return d


@research_router.get("/uav-artifacts")
def get_uav_research_artifacts() -> Dict[str, Any]:
    """Return compact verified summaries read directly from saved UAV benchmark artifacts."""
    p86 = _read_json("simulation/outputs/phase8_6/predictive_models_benchmark.json")
    p93 = _read_json("simulation/outputs/phase9_3/phase9_3_benchmark_results.json")
    p933 = _read_json("simulation/outputs/phase9_3_3/phase9_3_3_regression_and_hashes.json")
    p94_stat = _read_json("simulation/outputs/phase9_4/phase9_4_statistical_analysis.json")
    p94_ready = _read_json("simulation/outputs/phase9_4/phase9_4_runtime_readiness.json")
    p94_demo = _read_json("simulation/outputs/phase9_4/phase9_4_demo_kpis.json")
    p94_hashes = _read_json("simulation/outputs/phase9_4/phase9_4_regression_and_hashes.json")

    p86_summary: Dict[str, Any] | None = None
    if isinstance(p86, dict):
        tasks: Dict[str, Any] = {}
        for key in (
            "blockage_1s_benchmark",
            "rf_degradation_1s_benchmark",
            "rf_outage_1s_benchmark",
            "future_snr_1s_benchmark",
        ):
            t = p86.get(key)
            if isinstance(t, dict):
                tasks[key] = {
                    "task": t.get("task"),
                    "selected_model": t.get("selected_model"),
                    "selected_threshold": t.get("selected_threshold"),
                    "models": [
                        {
                            k: m.get(k)
                            for k in (
                                "model",
                                "samples",
                                "f1",
                                "precision",
                                "recall",
                                "roc_auc",
                                "brier_score",
                                "ece",
                                "mae_db",
                                "rmse_db",
                                "r2",
                            )
                            if k in m
                        }
                        for m in (t.get("models") or [])
                    ],
                }
        p86_summary = {
            "manifest": p86.get("dataset_manifest"),
            "tasks": tasks,
        }

    p94_compact: Dict[str, Any] | None = None
    if isinstance(p94_stat, dict):
        primary_rows: List[Dict[str, Any]] = []
        bsp = (p94_stat.get("primary_n4_distributions") or {}).get("by_scenario_and_policy") or {}
        for sc_id, pol_map in bsp.items():
            for pol_id, entry in pol_map.items():
                ms = entry.get("metrics") or {}
                primary_rows.append(
                    {
                        "scenario_id": sc_id,
                        "policy": pol_id,
                        "n_episodes": entry.get("n_episodes"),
                        "mean_snr_db": _metric_mean(ms.get("mean_snr_db")),
                        "mean_snr_std_db": (ms.get("mean_snr_db") or {}).get("std") if isinstance(ms.get("mean_snr_db"), dict) else None,
                        "p10_snr_db": _metric_mean(ms.get("p10_snr_db")),
                        "min_snr_db": _metric_mean(ms.get("min_snr_db")),
                        "worst_uav_snr_db": _metric_mean(ms.get("worst_case_uav_mean_snr_db")),
                        "jains_fairness": _metric_mean(ms.get("jains_fairness_mean")),
                        "outage_entity_ticks": _metric_mean(ms.get("outage_entity_ticks")),
                        "capacity_violations": _metric_mean(ms.get("capacity_violations")),
                        "handovers": _metric_mean(ms.get("handovers")),
                    }
                )

        ablation_rows: List[Dict[str, Any]] = []
        for comp_name, comp in (p94_stat.get("ablation_comparisons") or {}).items():
            ms = comp.get("metrics") or {}
            row: Dict[str, Any] = {
                "comparison": comp_name,
                "n_paired_runs": comp.get("n_paired_runs"),
            }
            for mk in (
                "mean_snr_db",
                "min_snr_db",
                "worst_case_uav_mean_snr_db",
                "capacity_violations",
                "tick_latency_p95_ms",
            ):
                mobj = ms.get(mk)
                if isinstance(mobj, dict):
                    row[mk] = {
                        "mean_diff": mobj.get("mean_diff_a_minus_b"),
                        "ci95": mobj.get("bootstrap_95ci"),
                        "wilcoxon_p": mobj.get("wilcoxon_p_value") or mobj.get("wilcoxon_p"),
                    }
            ablation_rows.append(row)

        scaling_rows: List[Dict[str, Any]] = []
        for n_str, pol_map in (p94_stat.get("fleet_scaling_summary") or {}).items():
            for pol_id, entry in pol_map.items():
                scaling_rows.append(
                    {
                        "fleet_size": int(n_str),
                        "policy": pol_id,
                        "n_episodes": entry.get("n_episodes"),
                        "mean_snr_db": _metric_mean(entry.get("mean_snr_db")),
                        "min_snr_db": _metric_mean(entry.get("min_snr_db")),
                        "p10_snr_db": _metric_mean(entry.get("p10_snr_db")),
                        "jains_fairness": _metric_mean(entry.get("jains_fairness_mean")),
                        "capacity_violations_sum": entry.get("capacity_violations_sum"),
                        "outage_entity_ticks_sum": entry.get("outage_entity_ticks_sum"),
                        "tick_latency_p95_ms": _metric_mean(entry.get("tick_latency_p95_ms")),
                    }
                )

        p94_compact = {
            "analysis_version": p94_stat.get("analysis_version"),
            "total_wall_time_s": p94_stat.get("total_wall_time_s"),
            "episode_counts": p94_stat.get("episode_counts"),
            "primary_n4_rows": primary_rows,
            "ablation_rows": ablation_rows,
            "fleet_scaling_rows": scaling_rows,
        }

    p93_summary: Dict[str, Any] | None = None
    if isinstance(p93, dict):
        p93_summary = {
            "benchmark_version": p93.get("benchmark_version"),
            "policies": p93.get("policies"),
            "comparative_fleet_sizes": p93.get("comparative_fleet_sizes"),
            "scaling_fleet_sizes": p93.get("scaling_fleet_sizes"),
            "seeds": p93.get("seeds"),
            "scenarios": p93.get("scenarios"),
            "peak_memory_mb_n10": p93.get("peak_memory_mb_n10"),
            "policy_summary": p93.get("policy_summary") or [],
            "scaling_summary": p93.get("scaling_summary") or [],
        }

    return {
        "provenance": "SIMULATION_ONLY_SAVED_ARTIFACTS",
        "real_hardware": False,
        "phase8_6": p86_summary,
        "phase9_3": p93_summary,
        "phase9_3_3_hashes": p933,
        "phase9_4_stats": p94_compact,
        "phase9_4_runtime_readiness": p94_ready,
        "phase9_4_demo_kpis": {
            "demo_version": p94_demo.get("demo_version"),
            "seed": p94_demo.get("seed"),
            "steps": p94_demo.get("steps"),
            "full_aethersense_7act_metrics": p94_demo.get("full_aethersense_7act_metrics"),
            "paired_d8_comparison_same_seed": p94_demo.get("paired_d8_comparison_same_seed"),
        }
        if isinstance(p94_demo, dict)
        else None,
        "phase9_4_hashes": p94_hashes,
        "caveats": [
            "All UAV research evidence is simulation-only (cached Sionna RT + analytical 3D Munich mesh visibility). No physical UAV or RF hardware validation has been performed.",
            "The Phase 8.6 SNR domain calibration adapter (network_intelligence/phase8_6/domain_calibration.py) is a separate adapter and is NOT part of the default live Phase 9.4 predictor.",
            "Because the frozen Phase 8.6 future_snr_1s regressor was trained on Sionna RT scale (~17 dB nominal) vs. 16-beam geometric beamforming (~28-29 dB), direct scalar SNR prediction carries an expected ~11 dB domain offset while blockage/degradation classifiers retain strong risk-warning capability.",
            "Unconstrained greedy/reactive policies can appear +0.2 to +1.2 dB higher in mean SNR solely by violating gNB max_drones capacity limits (30-50 violations/episode).",
            "On the reference uncooled Windows laptop, N=10 standalone ResilientMultiDroneSession p95 reached 258.64 ms (+8.6 ms above 250 ms target) under thermal throttling, while isolated 1,000-tick MultiDroneNetworkSession achieved 180.48 ms.",
        ],
    }


@research_router.get("/phase12-19")
def get_phase12_19_artifacts() -> Dict[str, Any]:
    """Return read-only Phase 12-15 evidence bundles generated from the upgraded pipeline."""
    return {
        "provenance": "SIMULATION_ONLY_PHASE_12_19_ARTIFACTS",
        "real_hardware": False,
        "phase12_tests": _read_json("PHASE_12_TEST_RESULTS.json"),
        "phase13_catalogue": _read_json("PHASE_13_SCENARIO_CATALOGUE.json"),
        "phase14_model_comparison": _read_json("PHASE_14_MODEL_COMPARISON.json"),
        "phase14_calibration": _read_json("PHASE_14_PREDICTION_CALIBRATION.json"),
        "phase15_benchmark": _read_json("PHASE_15_BENCHMARK_RESULTS.json"),
        "phase15_ablations": _read_json("PHASE_15_ABLATION_RESULTS.json"),
        "phase15_stats": _read_json("PHASE_15_STATISTICAL_ANALYSIS.json"),
        "phase20_generalization": _read_json("PHASE_20_GENERALIZATION_BENCHMARK.json"),
        "phase21_dataset_manifest": _read_json("PHASE_21_DATASET_MANIFEST.json"),
    }


@research_router.get("/phase20-21")
def get_phase20_21_artifacts() -> Dict[str, Any]:
    """Return read-only Phase 20 scientific strengthening & Phase 21 reproducibility bundles."""
    return {
        "provenance": "SIMULATION_ONLY_PHASE_20_21_ARTIFACTS",
        "real_hardware": False,
        "phase20_generalization": _read_json("PHASE_20_GENERALIZATION_BENCHMARK.json"),
        "phase21_dataset_manifest": _read_json("PHASE_21_DATASET_MANIFEST.json"),
        "phase21_benchmark_results": _read_json("PHASE_21_BENCHMARK_RESULTS.json"),
    }


@research_router.get("/experiments")
def list_experiment_runs(domain: Optional[str] = None, limit: int = 50) -> Dict[str, Any]:
    """List persisted simulation experiment runs."""
    try:
        items = experiment_store.list_experiments(domain=domain, limit=limit)
        return {"count": len(items), "experiments": items, "real_hardware": False}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@research_router.post("/experiments")
def create_experiment_run(payload: Dict[str, Any] = Body(...)) -> Dict[str, Any]:
    """Persist a reproducible simulation experiment record."""
    try:
        return experiment_store.save_experiment(
            domain=str(payload["domain"]),
            scenario_id=str(payload["scenario_id"]),
            seed=int(payload.get("seed", 2026)),
            config=payload.get("config"),
            policy=str(payload.get("policy", "FULL_AETHERSENSE")),
            model_version=str(payload.get("model_version", "unspecified")),
            dataset_version=str(payload.get("dataset_version", "unspecified")),
            metrics=payload.get("metrics"),
            status=str(payload.get("status", "COMPLETED")),
            event_traces=payload.get("event_traces"),
            notes=str(payload.get("notes", "")),
        )
    except (KeyError, ValueError, TypeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@research_router.get("/experiments/{experiment_id}")
def get_experiment_run(experiment_id: str) -> Dict[str, Any]:
    try:
        return experiment_store.get_experiment(experiment_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@research_router.delete("/experiments/{experiment_id}")
def delete_experiment_run(experiment_id: str) -> Dict[str, Any]:
    try:
        deleted = experiment_store.delete_experiment(experiment_id)
        if not deleted:
            raise HTTPException(status_code=404, detail=f"Experiment '{experiment_id}' not found.")
        return {"deleted": True, "experiment_id": experiment_id}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
