# PHASE 8.5.2 — REGRESSION & HISTORICAL PRESERVATION REPORT

## 1. Historical Integrity (SHA-256 Checksum Verification)
Baseline hashes across **190** historical files spanning Phases 2–8.5.1 (`datasets/`, `models/`, `simulation/outputs/phase3_plots..phase8_5_1/`, `simulation/outputs/munich_2d_map.json`, `docs/phase8_5/`, `docs/phase8_5_1/`, `controller/`, `sensing/phase8_3_1/`, `network_intelligence/phase8_4/`) were captured in [`historical_checksums_baseline.json`](file:///c:/Mugi/Projects/Athersense/simulation/outputs/phase8_5_2/historical_checksums_baseline.json) and re-verified after all Stage 8.5.2 edits in [`historical_checksums_verification.json`](file:///c:/Mugi/Projects/Athersense/simulation/outputs/phase8_5_2/historical_checksums_verification.json):
- **Baseline Files Tracked:** `190`
- **Verified Unchanged:** `190`
- **`changed_or_missing`:** `[]` (none)
- **`integrity_preserved`:** `true`

## 2. Full Repository Test Suite (`pytest -q`)
Executed after all Stage 8.5.2 code, frontend, dataset, and cache edits (`C:\Users\Mugi\anaconda3\envs\aethersense-rt\python.exe -m pytest -q`):
- **Historical Phase 2–8.4:** `64` tests
- **Stage 8.5.1 (`tests/phase8_5_1/`):** `18` tests
- **Stage 8.5.2 (`tests/phase8_5_2/`):** `9` tests
- **Total:** **`91 passed in 106.78s`** (`0 failed`, `0 skipped`, exit code `0`).

## 3. Frontend TypeScript & Production Build
Executed after final edit to `dashboard/src/` (`OrchestrationWorkspace.tsx`, `backendAdapter.ts`, `types.ts`, `App.tsx`):
- `npx tsc --noEmit`: exited `0` (zero errors).
- `npm run build` (`vite v6.4.6`): transformed `2252` modules, built in **`6.07 s`** (`dist/assets/index-CXsG93Sm.js` `924.13 kB`).
