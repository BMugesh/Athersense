# AetherSense Research Edition — Final Acceptance Report (Phases 19–24)

**Date**: 2026-12-22  
**Release Name**: AetherSense Research Edition (`1.0.0-research`)  
**Base Commit**: `0e7a4d7` (`main`, preserving Phase 12 baseline `f2b777e` and frozen `phase10.0-baseline`)  
**Overall Verdict**: **PARTIAL PASS**  
*(Phases 20, 21, 22, 23, and Phase 24 documentation/verification all **PASS** with executed evidence. **Phase 19** live human usability testing remains honestly **`PENDING`** with `0 / 3–5` external human participants — preventing a full `PASS` verdict.)*

---

## 1. Phase-by-Phase Acceptance Matrix

| Phase | Objective | Verdict | Key Evidence |
|---|---|---|---|
| **19** | Human Usability Study | **PENDING** | 5-task protocol + empty CSV schemas + formative analysis plan ready (`PHASE_19_USABILITY_PROTOCOL.md`, `PHASE_19_PARTICIPANT_LOG.csv`, `PHASE_19_TASK_RESULTS.csv`, `PHASE_19_FINAL_REPORT.md`). `0 / 3–5` external human participants tested; zero fabricated feedback. |
| **20** | Scientific Strengthening | **PASS** | Diagnosed `76%–94%` abs-RF layout memorization; Delta-Ridge cuts `-82 dBm` interference MAE **`11.14 → 1.86 dB`** (persistence `1.53 dB` still leads clean unseen rooms); `delta_rf_causal_aci` restores **`90.1%–90.8%`** coverage vs `0.29%–4.31%` abs-RF collapse; `MULTI_AP_CSI_SENSING` raises F1 **`0.2448 → 0.9008`** at `51.38 dB` SNR parity (`-0.0057 dB`, `p_holm = 0.754`). (`PHASE_20_FINAL_REPORT.md`) |
| **21** | Reproducibility & Registry | **PASS** | Frozen dataset manifest (`PHASE_21_DATASET_MANIFEST.json`), JSON Schema Draft 2020-12 registry (`PHASE_21_EXPERIMENT_REGISTRY_SCHEMA.json`), provenance-separated CSV/JSON bundles (`PHASE_21_BENCHMARK_RESULTS.csv`), `4/4` isolation/determinism/hash tests pass. (`PHASE_21_FINAL_REPORT.md`) |
| **22** | Final Frontend Research Demo | **PASS** | Added `/api/research/phase20-21` & full **Phase 20–21** tables in `Phase 12–21 Evidence & Runs` tab; verified live in Chromium at `1440×900` desktop & `768×1024` tablet (`0` console errors, `0` HTTP `>= 400` errors, zero overflow). (`PHASE_22_UI_VERIFICATION.md`) |
| **23** | Final Integration & Audit | **PASS** | `33/33` backend regression/E2E/isolation/concurrency tests pass; `13/13` frontend Vitest + `tsc` + ESLint + Vite build (`index-C0rhh2cp.js` `470.73 kB`) pass; `0` secret hits; `61/61` frozen SHA-256 artifacts intact. (`PHASE_23_FINAL_ACCEPTANCE_REPORT.md`) |
| **24** | Research Edition Release | **PARTIAL PASS** | All 9 release docs delivered (`AETHERSENSE_RESEARCH_EDITION_README.md`, Architecture, Methodology, Benchmark, Limitations, Reproducibility, User Guide, API Reference, Release Notes). Clean-checkout external install test & Phase 19 human participants remain outstanding. |

## 2. Preserved Scientific & Technical Limitations
1. Simulation-only platform — zero physical UAV, SDR, antenna, or Wi-Fi NIC hardware validation.
2. `N=10` UAV runtime remains **`258.64 ms` p95** vs `250 ms` target under uncooled laptop thermal throttling.
3. Indoor unseen-layout scalar SNR regression (`1.86 dB` Delta-Ridge vs `1.53 dB` persistence at `1000 ms`).
4. Conformal coverage guarantees do not extend to arbitrary non-exchangeable distribution shifts.
5. `MULTI_AP_CSI_SENSING` assumes passive multi-AP CSI observation without modeling physical backhaul/sync overhead.
6. Phase 19 live human usability study remains **`PENDING`** (`0 / 3–5`).

## 3. Clean-Start Note
Verified locally inside the `aethersense-rt` Conda environment + built `dashboard/dist/` (`http://127.0.0.1:8000`); a separate fresh-clone/fresh-VM dependency install was not executed during this session and is recorded honestly as pending external verification.
