# Phase 19 — Usability Issue Resolution Log

**Date**: 2026-12-22  
**Status**: **READY FOR HUMAN-STUDY FINDINGS (0 new human-session issues logged yet)**

## Previously Identified Pre-Human Audit Defects (Resolved Before Study)
From Phase 10.2 automated inspection (`PHASE_10_2_FINAL_REPORT.md`) and verified resolved in Phases 17–18:

| ID | Severity | Original Issue | Resolution Status | Verification |
|---|---|---|---|---|
| `U-01` | P0 | `.kv-v` clipping of `phase8_6_causal_propagation_bundle_v1` at `1280×720`/`1440×900` | **RESOLVED** | `.kv-list` grid + `overflow-wrap: anywhere` in `index.css` |
| `Stage F #6` | P0 | Counterfactual stay baseline labeled `MEASURED` | **RESOLVED** | Relabeled `COUNTERFACTUAL ESTIMATE` in `IntelligenceInspector.tsx` |
| `U-02` | P1 | `LIVE_TWIN` `Step`/`Pause` enabled while `PAUSED` causing HTTP `400` | **RESOLVED** | Lifecycle-guarded disabled buttons in `SimulationsPage.tsx` |
| `U-05` | P1 | `1280×720` TL/TR canvas overlay overlap | **RESOLVED** | `max-width: calc(100% - 156px)` on `.sim-canvas-overlay-tl` |
| `U-07` | P2 | Passive wheel zoom listener console errors | **RESOLVED** | `{ passive: false }` native listener in `Canvas2DViewport.tsx` |
| `Stage F #4` | P2 | Missing `Proposed` vs `Approved` columns in fleet table | **RESOLVED** | Both columns rendered side-by-side in `IntelligenceInspector.tsx` |

## New Human-Study Issues (Tasks 1–5)
*Pending external human sessions (`0 / 3–5` participants completed). New P0–P3 issues will be logged here with original evidence and separate retest outcomes.*
