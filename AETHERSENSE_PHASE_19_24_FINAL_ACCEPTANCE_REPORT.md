# AetherSense Research Edition — Final Acceptance Report (Phases 19–24 Closure)

**Date**: 2026-12-22  
**Release Name**: AetherSense Research Edition (`1.0.0-research` — version retained)  
**Baseline Release Commit**: `06abece` (`main`, preserving `0e7a4d7`, `f2b777e`, and frozen `phase10.0-baseline`)  
**Closure Work Branch**: `closure/final-acceptance`  
**Overall Verdict**: **PARTIAL PASS**

> [!IMPORTANT]
> Under the Final Acceptance Rule, an overall **`PASS`** requires real external human participant evidence (Phase 19) **and** a clean-start reproduction workflow alongside all engineering and scientific checks. Because **Phase 19 remains `PENDING` (`0 / 3–5` external human participants)** — with zero fabricated records — the honest overall release verdict remains **`PARTIAL PASS`**.

---

## 1. Domain-by-Domain Acceptance Status

| Category | Verdict | Evidence Summary |
|---|---|---|
| **Engineering** | **PASS** | `closure/final-acceptance` isolated; `61/61` frozen Phase 10.1 SHA-256 artifacts intact; surgical `.gitattributes` added to preserve cross-platform EOL hash parity; `0` secrets; Phase 20–23 reports untouched. |
| **Scientific** | **PASS** | Phase 20A/20B/20C preserved intact; new Phase 24 independent **Multi-AP CSI Robustness Sensitivity** experiment (`2,490` matched episodes) achieves **exact Phase 20C parity** (`F1 = 0.9008`, `FPR = 0.0115`, `Mean SNR = 51.3812 dB`, `0` outages) and quantifies noise-inflation, dropout, geometry, sync skew, and fusion trade-offs. |
| **Backend** | **PASS** *(1 pre-existing RNG-order flaky unit test noted)* | Full `pytest -v tests/`: **`218 passed, 1 failed` (`219` collected)**. Sole failure (`test_phase7_models.py::test_gru_regressor_target_standardization`, `MAE = 20.90` vs `< 20.0`) **passes standalone** (`1 passed`) — root cause is `PyTorchGRUWrapper.__init__` initializing weights before `torch.manual_seed(self.seed)` in `fit()`. All Phase 13–21, ground-truth isolation, hash, indoor API, and E2E tests **pass**. |
| **Frontend** | **PASS** | `tsc --noEmit` (`0`), `eslint src` (`0`), `vitest run` (`13/13` passed, `5` files), `vite build` (`dist/assets/index-C0rhh2cp.js` `470.73 kB`). Live Chromium check across `#/`, `#/uav`, `#/indoor`, `#/research`: **`0` console errors, `0` HTTP `>= 400` errors** (`29` requests). |
| **Clean-Start Verification** | **PASS (Windows 11)** / **PENDING (Linux/macOS VM)** | Fresh `git clone` of `06abece` + fresh isolated Conda Python `3.11.18` env (`pip install -r requirements.txt`, `exit 0`) + fresh `npm ci` / `typecheck` / `lint` / `13/13` Vitest / `vite build` + live server smoke test on port `8012` (UAV, Indoor zero-GT, Research API, Experiment CRUD, determinism check all `200`). Caught & fixed EOL hash mismatch via `.gitattributes` (verified `match=True` on both `core.autocrlf=true` and `false`). |
| **Human Usability (Phase 19)** | **PENDING** | 5-task protocol, header-only CSV schemas, analysis plan, and issue log ready (`0 / 3–5` external human participants tested; zero fabricated data). |

---

## 2. Phase-by-Phase Acceptance Matrix

| Phase | Objective | Verdict | Key Evidence |
|---|---|---|---|
| **19** | Human Usability Study | **PENDING** | [PHASE_19_USABILITY_PROTOCOL.md](file:///c:/Mugi/Projects/Athersense/PHASE_19_USABILITY_PROTOCOL.md), [PHASE_19_PARTICIPANT_LOG.csv](file:///c:/Mugi/Projects/Athersense/PHASE_19_PARTICIPANT_LOG.csv) (header-only), [PHASE_19_TASK_RESULTS.csv](file:///c:/Mugi/Projects/Athersense/PHASE_19_TASK_RESULTS.csv) (header-only), [PHASE_19_USABILITY_ANALYSIS.md](file:///c:/Mugi/Projects/Athersense/PHASE_19_USABILITY_ANALYSIS.md), [PHASE_19_ISSUE_RESOLUTION.md](file:///c:/Mugi/Projects/Athersense/PHASE_19_ISSUE_RESOLUTION.md), [PHASE_19_FINAL_REPORT.md](file:///c:/Mugi/Projects/Athersense/PHASE_19_FINAL_REPORT.md). |
| **20** | Scientific Strengthening | **PASS** | [PHASE_20_FINAL_REPORT.md](file:///c:/Mugi/Projects/Athersense/PHASE_20_FINAL_REPORT.md), [PHASE_20_GENERALIZATION_BENCHMARK.json](file:///c:/Mugi/Projects/Athersense/PHASE_20_GENERALIZATION_BENCHMARK.json) (preserved untouched). |
| **21** | Reproducibility & Registry | **PASS** | [PHASE_21_DATASET_MANIFEST.json](file:///c:/Mugi/Projects/Athersense/PHASE_21_DATASET_MANIFEST.json), [PHASE_21_EXPERIMENT_REGISTRY_SCHEMA.json](file:///c:/Mugi/Projects/Athersense/PHASE_21_EXPERIMENT_REGISTRY_SCHEMA.json), [test_phase21_reproducibility_and_isolation.py](file:///c:/Mugi/Projects/Athersense/tests/test_phase21_reproducibility_and_isolation.py) (`4/4` pass). |
| **22** | Final Frontend Research Demo | **PASS** | [PHASE_22_UI_VERIFICATION.md](file:///c:/Mugi/Projects/Athersense/PHASE_22_UI_VERIFICATION.md); re-verified live on `http://127.0.0.1:8014` (`0` console / `0` HTTP errors). |
| **23** | Final Integration & Audit | **PASS** | [PHASE_23_FINAL_ACCEPTANCE_REPORT.md](file:///c:/Mugi/Projects/Athersense/PHASE_23_FINAL_ACCEPTANCE_REPORT.md) (preserved untouched). |
| **24** | Release, Clean-Start & Multi-AP Sensitivity | **PASS (Engineering & Clean-Start Win11)** | All 9 release docs verified; clean-start executed on Windows 11 ([AETHERSENSE_REPRODUCIBILITY_GUIDE.md](file:///c:/Mugi/Projects/Athersense/AETHERSENSE_REPRODUCIBILITY_GUIDE.md)); new robustness study in [PHASE_24_MULTIP_AP_CSI_ROBUSTNESS_REPORT.md](file:///c:/Mugi/Projects/Athersense/PHASE_24_MULTIP_AP_CSI_ROBUSTNESS_REPORT.md). |

---

## 3. Clean-Start Evidence Index (Executed 2026-12-22)

- **Host Specs**: Windows 11 Home Single Language (`10.0.26300`, 64-bit), AMD Ryzen 7 7445HS (`6` cores / `12` logical CPUs), `15.23 GB` RAM, `50.89 GB` free disk on `C:`.
- **Isolated Versions**: Fresh Conda `Python 3.11.18` (`pip 26.2.2`), `Node.js v24.12.0` / `npm 11.6.2`.
- **Key Installed Packages**: `sionna-rt==2.2.1`, `mitsuba==3.9.1`, `drjit==1.5.0`, `torch==2.16.0+cpu`, `numpy==2.4.6`, `scipy==1.17.1`, `pandas==3.1.2`, `scikit-learn==1.9.1`, `fastapi==0.168.4`, `uvicorn==0.58.0`, `pydantic==2.14.4`, `websockets==17.4`, `langgraph==1.3.5`, `httpx==0.29.0`, `pytest==9.2.0`.
- **Clean-Start Logs (scratch evidence)**:
  - `clean_pip_install.log`: `PIP_EXIT_CODE=0`
  - `clean_frontend.log`: `npm_ci=0 tsc=0 lint=0 test=0 build=0` (`13/13` Vitest, `index-C0rhh2cp.js` `470.73 kB`, `0` npm vulnerabilities)
  - `clean_verify_runtime.log`: `26/27` Phase 13–21 pytest initially passed; `1` failure (`test_frozen_phase10_scientific_artifact_hashes_intact`) traced to Windows `core.autocrlf=true` converting LF→CRLF on `2/61` JSON files (`datasets/phase7/audit_findings.json`, `simulation/outputs/phase9_4/phase9_4_experiment_manifest.json`) and `35/61` under `core.autocrlf=false`. Fixed via `.gitattributes` without modifying any frozen artifact or `baseline_manifest.json`.
  - Live server on `http://127.0.0.1:8012`: `/api/health` (`200`), `/` (`200`, `index-C0rhh2cp.js`), UAV `GET`/`step` (`200`), Indoor `catalog`/`reset`/`start`/`step` (`200`, `ground_truth_accessed_in_control: false`), Research API `uav-artifacts` / `phase12-19` / `phase20-21` (`200`), Experiment CRUD `POST`/`GET`/`DELETE` (`200`), deterministic dataset smoke check (`EXACT_MATCH`).

---

## 4. Phase 24 Multi-AP CSI Robustness Highlights

Full report: [PHASE_24_MULTIP_AP_CSI_ROBUSTNESS_REPORT.md](file:///c:/Mugi/Projects/Athersense/PHASE_24_MULTIP_AP_CSI_ROBUSTNESS_REPORT.md) | Data: [PHASE_24_MULTI_AP_CSI_ROBUSTNESS_RESULTS.json](file:///c:/Mugi/Projects/Athersense/PHASE_24_MULTI_AP_CSI_ROBUSTNESS_RESULTS.json) & [PHASE_24_MULTI_AP_CSI_ROBUSTNESS_RESULTS.csv](file:///c:/Mugi/Projects/Athersense/PHASE_24_MULTI_AP_CSI_ROBUSTNESS_RESULTS.csv)

- **Exact Phase 20C Parity**: `F1 = 0.9008`, `Prec = 0.9971`, `Rec = 0.8215`, `FPR = 0.0115`, `Mean SNR = 51.3812 dB`, `P10 SNR = 47.1968 dB`, `0` outages.
- **Noise (`0.8 → 6.0 dB`)**: Fixed `0.55` threshold causes **noise-induced score inflation** (`FPR` doubles `0.0115 → 0.0230`; apparent F1 rises `0.9008 → 0.9602` due to `82.9%` moving-tick prevalence). Requires adaptive/CFAR thresholding in real deployments.
- **Common-Mode Phase Jitter (`0.04 → 0.60 rad`)**: Bit-invariant due to differential subcarrier phase (does **not** test per-subcarrier SFO/hardware nonlinearity).
- **Random AP Dropout (`3% → 90%`)**: Dominant degradation — F1 drops `0.9008 → 0.8290` (`25%`) → `0.6934` (`50%`) → `0.4344` (`75%`) → `0.2150` (`90%`), while communication SNR holds at `51.35–51.39 dB` (`0` outages).
- **AP Visibility Geometry**: `TWO_AP_FARTHEST` retains `0.8916` F1 (`99.0%` of 3-AP), while `TWO_AP_NEAREST` falls to `0.6724` and `ONE_AP_PRIMARY_SERVING` collapses to `0.2448`.
- **Imperfect Sync Skew**: Pure sub-second jitter (`±125–250 ms`) changes F1 by only `-0.004 to -0.005`; backhaul stale-frame dropping dominates (`0.8140` at `±1000 ms + 30%` drop).
- **Fusion Rule (`OR` vs `QUORUM_2`)**: `QUORUM_2` halves/eliminates FPR (`0.0000–0.0057`) but drops F1 by `0.20–0.35`.

---

## 5. Preserved Limitations & Remaining Blockers

### Remaining Acceptance Blockers (Preventing Overall `PASS`)
1. **Phase 19 External Human Usability Study (`PENDING`)**: `0 / 3–5` real independent human participants recruited/tested. Must execute [PHASE_19_USABILITY_PROTOCOL.md](file:///c:/Mugi/Projects/Athersense/PHASE_19_USABILITY_PROTOCOL.md) with real participants, log actual responses in the CSVs, resolve any P0/P1 defects, and re-verify before promoting overall status to `PASS`.

### Preserved Non-Blocking Technical/Scientific Limitations & Minor Findings
2. **Simulation-Only Platform**: Zero physical UAV, SDR, antenna, or Wi-Fi NIC hardware validation.
3. **Preserved `N=10` UAV Runtime**: **`258.64 ms` p95** vs `250 ms` target under uncooled laptop thermal throttling (not superseded).
4. **Cross-OS Clean-Start Scope**: Verified on Windows 11; independent Linux/macOS VM clean-start run not yet executed.
5. **Pre-Existing Flaky Unit Test**: `tests/test_phase7_models.py::test_gru_regressor_target_standardization` failed in full-suite run (`MAE = 20.90` vs `< 20.0`) and **passed standalone** due to `PyTorchGRUWrapper.__init__` running before `torch.manual_seed(self.seed)` in `fit()`.
6. **Indoor Unseen-Layout SNR Regression**: Delta-Ridge `1.86 dB` vs persistence `1.53 dB` at `1000 ms`.
7. **Conformal Coverage Boundary**: Non-exchangeable physical distribution shifts break finite-sample guarantees.
8. **Multi-AP Backhaul/MAC Overhead**: Physical CSI sounding airtime, PTP/TSF protocols, and per-subcarrier phase nonlinearity are not modeled.
9. **Minor Doc/UI Notes**: `GET /api/health` omits a top-level `real_hardware` field (unlike Indoor/Research endpoints); on `#/uav` at `847 px` width, `"About AetherSense"` slightly clips in the header when `WS LIVE` is active and central UAV labels slightly overlap at tick 1 (P3 polish).
