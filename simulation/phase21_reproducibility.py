"""Phase 21 frozen dataset manifest, experiment registry schema & machine-readable benchmark export."""

from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from typing import Any, Dict, List

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from indoor_wifi.environments import build_all_layouts, list_heldout_layout_ids, list_train_layout_ids


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _git_head() -> str:
    try:
        return subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=PROJECT_ROOT, text=True).strip()
    except Exception:
        return "unknown"


def build_phase21_artifacts() -> Dict[str, Any]:
    git_commit = _git_head()
    cfg_path = PROJECT_ROOT / "configs" / "default_config.json"
    cfg_hash = _sha256(cfg_path) if cfg_path.exists() else "missing"

    # 1. Dataset & Split Manifest (strict train / val / cal / final eval separation)
    uav_datasets = [
        "datasets/dynamic_drone_channel_dataset.csv",
        "datasets/phase7/expanded_dynamic_dataset.csv",
        "simulation/outputs/phase8_6/propagation_phase8_6_dataset.csv",
        "datasets/phase8/ground_truth/phase8_1_ground_truth.csv",
        "datasets/static_channel_baseline.csv",
    ]
    uav_ds_entries: List[Dict[str, Any]] = []
    for rel in uav_datasets:
        p = PROJECT_ROOT / rel
        if p.exists():
            uav_ds_entries.append(
                {
                    "path": rel,
                    "size_bytes": p.stat().st_size,
                    "sha256": _sha256(p),
                    "domain": "URBAN_UAV_28GHZ",
                    "provenance": "FROZEN_SIMULATION_DATASET",
                }
            )

    p86_manifest_path = PROJECT_ROOT / "simulation" / "outputs" / "phase8_6" / "dataset_manifest.json"
    p86_manifest = json.loads(p86_manifest_path.read_text(encoding="utf-8")) if p86_manifest_path.exists() else {}

    layouts = build_all_layouts()
    dataset_manifest = {
        "manifest_version": "phase21_dataset_manifest_v1",
        "git_commit": git_commit,
        "config_sha256": cfg_hash,
        "simulation_only": True,
        "real_hardware": False,
        "uav_28ghz": {
            "frozen_files": uav_ds_entries,
            "phase8_6_splits": p86_manifest.get("split_counts"),
            "train_eval_trajectory_overlap": p86_manifest.get("leakage_checks", {}).get("train_eval_trajectory_overlap", []),
            "duplicate_rows": p86_manifest.get("leakage_checks", {}).get("duplicate_session_seq_rows", 0),
        },
        "indoor_5ghz_csi": {
            "generator_module": "indoor_wifi/prediction.py:build_indoor_forecasting_dataset",
            "deterministic_seed_method": "zlib.crc32 (process-stable, independent of PYTHONHASHSEED)",
            "splits": {
                "train": {"layouts": list_train_layout_ids(), "seeds": [11, 12, 13, 14]},
                "validation": {"layouts": list_train_layout_ids(), "seeds": [15]},
                "calibration": {"layouts": list_train_layout_ids(), "seeds": [16]},
                "unseen_trajectories_eval": {"layouts": list_train_layout_ids(), "seeds": [21, 22, 23]},
                "unseen_layouts_final_eval": {"layouts": list_heldout_layout_ids(), "seeds": [31, 32, 33]},
            },
            "layout_split_disjoint": set(list_train_layout_ids()).isdisjoint(set(list_heldout_layout_ids())),
            "layout_count": len(layouts),
            "exclusions": "Pure device-free CSI-only localization without auxiliary ranging detections is not included.",
        },
    }
    (PROJECT_ROOT / "PHASE_21_DATASET_MANIFEST.json").write_text(
        json.dumps(dataset_manifest, indent=2), encoding="utf-8"
    )

    # 2. Experiment Registry JSON Schema
    registry_schema = {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": "AetherSense Experiment Registry Record",
        "type": "object",
        "required": [
            "experiment_id",
            "created_at_utc",
            "domain",
            "scenario_id",
            "seed",
            "policy",
            "model_version",
            "dataset_version",
            "status",
            "provenance",
            "real_hardware",
            "config",
            "metrics",
        ],
        "properties": {
            "experiment_id": {"type": "string", "pattern": "^[A-Za-z0-9_-]{4,64}$"},
            "created_at_utc": {"type": "string", "format": "date-time"},
            "git_commit": {"type": "string"},
            "software_version": {"type": "string"},
            "config_sha256": {"type": "string"},
            "model_sha256": {"type": "string"},
            "dataset_sha256": {"type": "string"},
            "domain": {"type": "string", "enum": ["URBAN_UAV_28GHZ", "INDOOR_WIFI_5GHZ_CSI"]},
            "scenario_id": {"type": "string", "minLength": 1, "maxLength": 128},
            "layout_id": {"type": ["string", "null"]},
            "seed": {"type": "integer"},
            "policy": {"type": "string"},
            "horizon_s": {"type": ["number", "null"]},
            "model_version": {"type": "string"},
            "dataset_version": {"type": "string"},
            "status": {"type": "string", "enum": ["COMPLETED", "RUNNING", "PAUSED", "FAILED", "CANCELLED"]},
            "provenance": {"type": "string"},
            "real_hardware": {"type": "boolean", "const": False},
            "config": {"type": "object"},
            "metrics": {"type": "object"},
            "runtime_ms": {"type": ["number", "null"]},
            "artifact_paths": {"type": "array", "items": {"type": "string"}},
            "event_trace_count": {"type": "integer", "minimum": 0, "maximum": 200},
            "notes": {"type": "string", "maxLength": 1000},
        },
        "additionalProperties": True,
    }
    (PROJECT_ROOT / "PHASE_21_EXPERIMENT_REGISTRY_SCHEMA.json").write_text(
        json.dumps(registry_schema, indent=2), encoding="utf-8"
    )

    # 3. Consolidated Machine-Readable Benchmark Results (explicitly separated by domain & phase)
    p15_path = PROJECT_ROOT / "PHASE_15_BENCHMARK_RESULTS.json"
    p20_path = PROJECT_ROOT / "PHASE_20_GENERALIZATION_BENCHMARK.json"
    p94_path = PROJECT_ROOT / "simulation" / "outputs" / "phase9_4" / "phase9_4_statistical_analysis.json"

    p15 = json.loads(p15_path.read_text(encoding="utf-8")) if p15_path.exists() else {}
    p20 = json.loads(p20_path.read_text(encoding="utf-8")) if p20_path.exists() else {}
    p94 = json.loads(p94_path.read_text(encoding="utf-8")) if p94_path.exists() else {}

    csv_rows: List[Dict[str, Any]] = []

    # Frozen UAV Phase 9.4 N=4 D8 summary (reference, unmodified)
    d8_map = ((p94.get("primary_n4_distributions") or {}).get("by_scenario_and_policy") or {}).get("D8_COMBINED_ADVERSE") or {}
    for pol, entry in d8_map.items():
        ms = entry.get("metrics") or {}
        csv_rows.append(
            {
                "phase": "PHASE_9_4_FROZEN",
                "domain": "URBAN_UAV_28GHZ",
                "scope": "D8_COMBINED_ADVERSE_N4",
                "policy_or_model": pol,
                "episodes_or_n": entry.get("n_episodes"),
                "mean_snr_db": (ms.get("mean_snr_db") or {}).get("mean"),
                "p10_or_min_snr_db": (ms.get("min_snr_db") or {}).get("mean"),
                "outage_count": (ms.get("outage_entity_ticks") or {}).get("mean"),
                "secondary_metric": "cap_violations_mean",
                "secondary_value": (ms.get("capacity_violations") or {}).get("mean"),
                "provenance": "FROZEN_SIMULATION_BENCHMARK",
            }
        )

    # Phase 15 adverse indoor policy benchmark
    for pol, entry in ((p15.get("indoor_experiment") or {}).get("policy_summary") or {}).items():
        csv_rows.append(
            {
                "phase": "PHASE_15_INDOOR_ADVERSE",
                "domain": "INDOOR_WIFI_5GHZ_CSI",
                "scope": "6_CASES_X_5_SEEDS_ZERO_GT",
                "policy_or_model": pol,
                "episodes_or_n": entry.get("episodes"),
                "mean_snr_db": entry.get("mean_snr_db"),
                "p10_or_min_snr_db": entry.get("p10_snr_db"),
                "outage_count": entry.get("total_outage_device_steps"),
                "secondary_metric": "pdr",
                "secondary_value": entry.get("pdr"),
                "provenance": "SIMULATION_BENCHMARK_ZERO_GT",
            }
        )

    # Phase 20 sensing-vs-communication Pareto results
    for pol, entry in ((p20.get("stage_20c_sensing_comm_tradeoff") or {}).get("summary_by_policy") or {}).items():
        csv_rows.append(
            {
                "phase": "PHASE_20C_TRADEOFF",
                "domain": "INDOOR_WIFI_5GHZ_CSI",
                "scope": "SENSING_VS_COMM_PARETO",
                "policy_or_model": pol,
                "episodes_or_n": entry.get("episodes"),
                "mean_snr_db": entry.get("mean_snr_db"),
                "p10_or_min_snr_db": entry.get("p10_snr_db"),
                "outage_count": entry.get("total_outage_steps"),
                "secondary_metric": "movement_f1",
                "secondary_value": entry.get("movement_f1"),
                "provenance": "SIMULATION_BENCHMARK_ZERO_GT",
            }
        )

    csv_path = PROJECT_ROOT / "PHASE_21_BENCHMARK_RESULTS.csv"
    fieldnames = [
        "phase",
        "domain",
        "scope",
        "policy_or_model",
        "episodes_or_n",
        "mean_snr_db",
        "p10_or_min_snr_db",
        "outage_count",
        "secondary_metric",
        "secondary_value",
        "provenance",
    ]
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(csv_rows)

    bench_json = {
        "benchmark_bundle_version": "phase21_benchmark_results_v1",
        "git_commit": git_commit,
        "config_sha256": cfg_hash,
        "real_hardware": False,
        "row_count": len(csv_rows),
        "rows": csv_rows,
        "note": "Each phase/domain row block is explicitly separated; do not merge incompatible metrics into a single aggregate score.",
    }
    (PROJECT_ROOT / "PHASE_21_BENCHMARK_RESULTS.json").write_text(
        json.dumps(bench_json, indent=2), encoding="utf-8"
    )
    return {"dataset_manifest_ok": True, "registry_schema_ok": True, "benchmark_rows": len(csv_rows)}


if __name__ == "__main__":
    print(json.dumps(build_phase21_artifacts(), indent=2))
