# 10. Historical Phase Regression & Integrity Audit Report

**Audit Date:** 2026-12-15  
**Scope:** Execution of full historical test suites, SHA-256 verification of historical datasets/models/reports, and backwards compatibility across Phases 1–9.  
**Overall Historical Regression Status:** `PARTIAL` (Tests & checksums `PASS`; Phase 4 -> Phase 7 ML generalization `PARTIAL`/`FAIL`)

---

## 1. Automated Pytest Regression Results & Artifact Checksums

All historical pytest suites and SHA-256 baselines were executed without modifying any project code, dataset, or model artifact:

| Test ID | Suite / Baseline | Verification Command / Artifact | Expected | Actual Observed Result | Status |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **REG-01** | **Full Repository Pytest Suite** | `aethersense-rt/python.exe -m pytest -v --tb=short` | All tests pass with 0 failures/skips | **`111 passed in 178.28s`** (`29` in `sensing/tests/`, `82` in `tests/`, `0` failures, `0` skipped) | `PASS` |
| **REG-02** | **ISAC Sensing Regression Suite** | `aethersense-rt/python.exe -m pytest sensing/tests -v --tb=short` | All sensing DSP/CFAR/EKF tests pass | **`29 passed in 26.05s`** | `PASS` |
| **REG-03** | **Legacy 190-File SHA-256 Baseline** | `simulation/outputs/phase8_5_2/historical_checksums_baseline.json` (checked in `audit_04`) | `190/190` unchanged, `0` missing | **`checked=190, unchanged=190, changed=[], missing=[]`** | `PASS` |
| **REG-04** | **Pre-Stage-8.5.3 207-File SHA-256 Baseline** | `simulation/outputs/phase8_5_3/pre_execution_checksums.json` (checked in `audit_04`) | `207/207` unchanged, `0` missing | **`checked=207, unchanged=207, changed=[], missing=[]`** | `PASS` |

---

## 2. Functional Cross-Phase Regression Findings

1. **Earlier Sensing & Datasets Preserved:** All Phase 1–2 CSVs, Phase 3 CSV/NPZ (`424` rows), Phase 7 CSV/NPZ (`616` rows), Phase 8.1 radar `.csv/.npz`, Phase 8.3.1/8.4 `.pkl` caches, and Phase 8.5/8.6 artifacts load cleanly with zero corruption (`evidence_01` L1–794).
2. **Legacy Phase 4/5 Controller Regression on Phase 7 Dataset:** When historical `models/saved/` (`Phase 4`) models drive `PredictiveController` on the Phase 7 unseen trajectories (`evidence_03` L520–557), outdated `los_to_nlos` false positives (`15.64%` clear FPR) raise outage steps from `2` (Reactive) to `5`, degradation steps from `20` to `27`, and switches from `1` to `10`.
3. **Phase 8.4 -> Phase 8.5 Orchestrator Regression:** Refactoring `DigitalTwinSession` broken-wired `deg_prob * 0.0` (`digital_twin_session.py#L936`) into Phase 8.4 `ClosedLoopOrchestrator`, disabling proactive ML responsiveness in that orchestrator branch.
4. **Deprecated / Broken Checkpoints Untouched:** `future_delay_spread_ns_pytorch_gru.pt` remains non-predictive (`R² = -0.47` to `-0.69`), and `GruTrajectoryPredictor` remains unbacked by trained weights.
