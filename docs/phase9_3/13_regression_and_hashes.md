# Phase 9.3 — Regression & Historical Hash Verification

**Machine-Readable Evidence:** [phase9_3_regression_and_hashes.json](file:///c:/Mugi/Projects/Athersense/simulation/outputs/phase9_3/phase9_3_regression_and_hashes.json)  
**JUnit XML:** [phase9_3_pytest_results.xml](file:///c:/Mugi/Projects/Athersense/simulation/outputs/phase9_3/phase9_3_pytest_results.xml)

## 1. Full Repository Pytest Suite

Executed `python -m pytest -q --tb=short --junitxml=simulation\outputs\phase9_3\phase9_3_pytest_results.xml`:
- **Passed:** **159 / 159** (`0` failed, `0` errors, `0` skipped, runtime `213.81s`).
- Covers: all historical suites (`tests/`, `sensing/tests/`), Phase 8.8 (`3/3`), Phase 8.9 (`1/1`), Phase 9.0 (`2/2`), Phase 9.1 (`12/12` in `simulation/tests/phase9_1/`), Phase 9.2 (`19/19`), and Phase 9.3 (`17/17`).

## 2. Historical & Cross-Phase Checksum Integrity

- **Phase 8.4.6 Historical Baseline:** **103 / 103** files matched SHA-256 identically.
- **Phase 8.5.2 Baseline:** **190 / 190** files matched SHA-256 identically.
- **Phase 8.6 Model Bundle (`phase8_6_predictors.joblib`):** SHA-256 unchanged (`b545babd3c1ff41772fdb666f8762ad38da6f0446011966189092f46499a325f`).
- **Phase 9.2 Benchmark Artifact (`phase9_2_benchmark_results.json`):** SHA-256 intact (`a8661a8506e863a2a99fb82ff8bacbeea3d85c5ab39bb8ba344ab41c181ee697`).
- **Frontend & Phase 9.1 Evidence:** Untouched.
