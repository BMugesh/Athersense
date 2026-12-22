# Phase 21 — Reproducibility Report

**Date**: 2026-12-22

- **Frozen Dataset & Split Manifest**: `PHASE_21_DATASET_MANIFEST.json` records SHA-256 hashes for all 5 frozen UAV CSV datasets, exact Phase 8.6 split counts (`0` trajectory overlap, `0` duplicates), and strictly disjoint Indoor splits (`train: 11–14`, `val: 15`, `cal: 16`, `unseen_traj: 21–23`, `unseen_layouts: 31–33`, `layout_split_disjoint: true`, deterministic `zlib.crc32` seeding).
- **Experiment Registry Schema**: `PHASE_21_EXPERIMENT_REGISTRY_SCHEMA.json` defines JSON Schema Draft 2020-12 contract matching `backend/services/experiment_store.py`.
- **Machine-Readable Benchmarks**: `PHASE_21_BENCHMARK_RESULTS.csv` & `PHASE_21_BENCHMARK_RESULTS.json` (`17` separated, provenance-tagged rows spanning frozen UAV Phase 9.4 `D8`, Phase 15 adverse Indoor, and Phase 20C Pareto results).
- **Reproduction Commands**:
  ```powershell
  $PY = "C:\Users\Mugi\anaconda3\envs\aethersense-rt\python.exe"
  & $PY simulation\scenario_catalogue.py
  & $PY simulation\phase14_generalization_eval.py
  & $PY simulation\phase15_benchmark.py
  & $PY simulation\phase20_scientific_strengthening.py
  & $PY simulation\phase21_reproducibility.py
  & $PY -m pytest -q tests/test_phase21_reproducibility_and_isolation.py
  ```
- **Hardware Requirement**: Zero physical RF/UAV/Wi-Fi hardware required (CPU-only compatible for Indoor/Phase 20–21; GPU optional for fresh Sionna RT ray tracing).
