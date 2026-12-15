# PHASE 8.5.1 — REGRESSION & HISTORICAL PRESERVATION REPORT

## 1. Historical Integrity (SHA-256 Checksum Audit)
Baseline SHA-256 hashes were captured across all **103** established historical files covering Phases 2–8.4 (`datasets/`, `models/`, `simulation/outputs/phase3_plots..phase8_4/`, `simulation/outputs/munich_2d_map.json`, `controller/evaluation/`) in [`historical_checksums_baseline.json`](file:///c:/Mugi/Projects/Athersense/simulation/outputs/phase8_5_1/historical_checksums_baseline.json) and re-verified after all Stage 8.5.1 code edits in [`historical_checksums_verification.json`](file:///c:/Mugi/Projects/Athersense/simulation/outputs/phase8_5_1/historical_checksums_verification.json).

- **Baseline files:** `103`
- **Verified unchanged:** `103`
- **Modified or missing (`changed_or_missing`):** `[]` (none)
- **`integrity_preserved`:** `true`

## 2. Full Python Regression Test Suite (`pytest -q`)
Executed after final backend and verification edits (`C:\Users\Mugi\anaconda3\envs\aethersense-rt\python.exe -m pytest -q`):
- **Total Tests Executed:** `82` (`64` existing Phase 2–8.4 tests + `18` new Stage 8.5.1 tests under [`tests/phase8_5_1/`](file:///c:/Mugi/Projects/Athersense/tests/phase8_5_1/test_session_lifecycle_and_stepping.py))
- **Result:** **`82 passed in 114.93s`** (`0 failed`, `0 skipped`, exit code `0`).

## 3. Frontend TypeScript Check & Production Build
Executed after final [`backendAdapter.ts`](file:///c:/Mugi/Projects/Athersense/dashboard/src/api/backendAdapter.ts) edit (`npx tsc --noEmit` + `npm run build` in `dashboard/`):
- **TypeScript (`tsc --noEmit`):** Exit code `0` (zero diagnostics).
- **Vite Production Build (`vite v6.4.6`):** Exit code `0`, `2252 modules transformed`, built in **`6.44 s`** (`dist/assets/index-ioxwhRjs.js` `917.61 kB`).
- Existing 2D Canvas fallback, 60k/20k/6k particle tiers, and WebGL error handling remain unchanged and intact.
