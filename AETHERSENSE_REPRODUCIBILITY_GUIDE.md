# AetherSense Research Edition — Reproducibility Guide

## Reference Verified Environments

### A. Original Development Environment (`aethersense-rt`)
- OS: Windows 11 Home Single Language (`10.0.26300`, 64-bit)
- CPU / RAM: AMD Ryzen 7 7445HS (`6` cores / `12` logical processors), `15.23 GB` RAM
- Python Environment: `C:\Users\Mugi\anaconda3\envs\aethersense-rt\python.exe` (`Python 3.11.18`)
- Node.js / npm: `v24.12.0` / `11.6.2`
- Physical RF hardware: **None required**

### B. Independent Clean-Start Environment Verification (Executed 2026-12-22)
Verified from a fresh `git clone` of `06abece` into an isolated scratch directory with a brand-new Conda Python `3.11.18` environment (`pip 26.2.2`) and fresh `npm ci` install (no reuse of `aethersense-rt` or existing `node_modules`):
- Python packages installed cleanly via `pip install --no-input -r requirements.txt` (`exit 0`):
  - `sionna-rt==2.2.1`, `mitsuba==3.9.1`, `drjit==1.5.0`, `torch==2.16.0+cpu`, `numpy==2.4.6`, `scipy==1.17.1`, `pandas==3.1.2`, `scikit-learn==1.9.1`, `fastapi==0.168.4`, `uvicorn==0.58.0`, `pydantic==2.14.4`, `websockets==17.4`, `langgraph==1.3.5`, `httpx==0.29.0`, `pytest==9.2.0`.
- Frontend fresh install/verify/build (`exit 0`, `0` vulnerabilities):
  - `npm ci` (`236` packages, `24 s`) → `npm run typecheck` → `npm run lint` → `npm run test` (`13/13` Vitest) → `npm run build` (`dist/assets/index-C0rhh2cp.js` `470.73 kB`).
- Live clean-start server (`http://127.0.0.1:8012`):
  - `GET /api/health` (`200`), `GET /` (`200`, `index-C0rhh2cp.js`), `GET/POST /api/network/multi` + `/step` (`200`), Indoor `catalog`/`reset`/`start`/`step` (`200`, `ground_truth_accessed_in_control: false`), Research API `/api/research/uav-artifacts`, `/phase12-19`, `/phase20-21` (`200`), Experiment CRUD `POST`/`GET`/`DELETE` (`200`), and deterministic dataset smoke check (`EXACT_MATCH`).
- **Real Bug Found & Fixed During Clean-Start**: On a fresh clone of `06abece`, `test_frozen_phase10_scientific_artifact_hashes_intact` failed on **2 of 61** JSON files under Windows `core.autocrlf=true` (`datasets/phase7/audit_findings.json` and `simulation/outputs/phase9_4/phase9_4_experiment_manifest.json`) — and **35 of 61** text files under `core.autocrlf=false` — solely due to LF↔CRLF line-ending conversion (content was `100%` identical after LF normalization). Fixed by adding a surgical `.gitattributes` pinning the exact original EOL of all `38` frozen text artifacts (`3` LF, `35` CRLF) plus `binary` rules for the `23` binary artifacts, **without modifying any frozen artifact or `baseline_manifest.json`**.

---

## Clean-Start Installation & Verification Commands (Windows PowerShell)

```powershell
# 1. Clone repository into a fresh folder
git clone <repo-url> AetherSense_Clean
cd AetherSense_Clean

# 2. Create isolated Python 3.11 environment & install dependencies
conda create -p .\.py311_env python=3.11 pip -y
$PY = (Resolve-Path ".\.py311_env\python.exe").Path
& $PY -m pip install --no-input -r requirements.txt

# 3. Install dependencies, check, test, and build frontend
Push-Location dashboard
npm ci
npm run typecheck
npm run lint
npm run test
npm run build
Pop-Location

# 4. Run Phase 13-21 backend verification suite (includes 61/61 SHA-256 checks)
& $PY -m pytest -v tests/test_phase13_physics_fidelity.py tests/indoor_wifi/ tests/test_indoor_api_integration.py tests/test_phase16_backend_consolidation.py tests/test_phase18_e2e_and_negative.py tests/test_phase21_reproducibility_and_isolation.py

# 5. Launch platform (backend + built 2D UI) on http://127.0.0.1:8000
& $PY run_aethersense.py serve --host 127.0.0.1 --port 8000
```

## Full Scientific Experiment Reproduction Commands
```powershell
# Verify frozen Phase 10.1 SHA-256 hashes & dataset/isolation invariants
& $PY -m pytest -q tests/test_phase21_reproducibility_and_isolation.py

# Phase 13 centralized scenario catalogue (~15 s)
& $PY simulation\scenario_catalogue.py

# Phase 14 generalization, conformal & robustness evaluation (~40 s)
& $PY simulation\phase14_generalization_eval.py

# Phase 15 adverse-regime Indoor benchmark + Holm-Bonferroni stats (~100 s)
& $PY simulation\phase15_benchmark.py

# Phase 20 Delta-SNR, causal ACI & Pareto frontier experiments (~90 s)
& $PY simulation\phase20_scientific_strengthening.py

# Phase 21 dataset manifest, registry schema & CSV/JSON bundles (~5 s)
& $PY simulation\phase21_reproducibility.py

# Phase 24 Multi-AP CSI robustness sensitivity sweep (8 workers, ~140 s)
& $PY simulation\phase24_multi_ap_csi_robustness.py

# Phase 18 API/WS/RSS profiler (~25 s)
& $PY simulation\phase18_profile.py
```

## Environment-Specific Limitations & Troubleshooting
- Always use a **Python 3.11** environment (not system Python 3.13) for PyTorch/Sionna RT tests.
- On Windows without LLVM installed, `jitc_llvm_init(): LLVM API initialization failed ..` from Dr.Jit/Sionna RT is benign and does not affect Indoor, geometric, or unit/integration tests.
- `DeprecationWarning` on legacy Phase 4 `los_to_nlos` is expected when historical replay models load.
- Clean-start verification was executed on Windows 11 with a fresh local Conda env and fresh `git clone` of `06abece`. Independent Linux/macOS VM execution has **not** yet been run (`.gitattributes` is designed to ensure cross-platform EOL hash parity once checked out from `closure/final-acceptance`).
- Minor doc note: `GET /api/health` does not include a top-level `real_hardware` boolean field (unlike Indoor and Research API responses).
