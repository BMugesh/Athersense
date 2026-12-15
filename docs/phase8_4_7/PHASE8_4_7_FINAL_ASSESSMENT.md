# Phase 8.4.7 — Final Assessment

**Stage:** Phase 8.4.7 — Held-Out Warning & Outcome-Verification Failure Investigation  
**Date:** 2026-12-14  
**Status:** **COMPLETE — Ready for Gate 2 Review**

---

## 1. Gate 2 Required Reporting Summary

1. **What was inspected:** Phase 8.4 `benchmark_runner.py`, `orchestrator.py`, `decision_engine.py`, `decision_log.py`, Phase 8.3.1 `hardened_advisory.py`, `hardened_tracker.py`, `hardened_cfar.py`, `experiment_runner.py`, and cached Sionna/communication datasets across Scenarios A, B, C, Demo 2, and `tight_crossing_fast`.
2. **What was independently verified:**
   - Exact numerical reproduction of Phase 8.4 baseline metrics (`23.8341 / 19.8278 / 26.5488 dB`, `0.0 / 0.25 / 0.0 s` outage, `1.0 / 0.5 / 0.0` outcome rates, `0.0 / 0.0 / 0.455` false-warning rates).
   - Full chronological trace extraction, true-target vs. ghost-track NEES separation (`Demo 2` true-target NEES `0.120` vs. ghost `HFUS_011` NEES `66.329`), and Before/After paired benchmarks.
3. **Failures diagnosed & root causes:**
   - **Held-Out `0%` outcome rate:** Premature ML `los_to_nlos` blip (`0.738`) at `f=05` (`29.62 dB`, `NORMAL` sensing) combined with `t+1` (`0.25 s`) counterfactual-free `VERIFY`.
   - **Demo 3 `0.5` outcome rate:** `CHANGE_BEAM` at `f=15` (`+12.97 dB`) was penalized as `REGRESSED` when physical blockage hit at `f=16` (`-6.44 dB` environmental shift).
   - **Held-Out `0.455` false-warning rate:** `5 / 11` warning frames (`f=15..19`) triggered by EKF post-corner shadow lag (`x = -18.3..-21.3 m`, `vis_now=False`) contradicting strong LoS RF (`23.21–29.51 dB`).
   - **Demo 2 `NEES = 16.67`:** Caused by unrejected multipath ghost track `HFUS_011` (`44.5–60.0 m` error), not true-target covariance overconfidence.
4. **What changed:** Added [safety_and_verification.py](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_4/safety_and_verification.py), extended [decision_log.py](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_4/decision_log.py), [decision_engine.py](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_4/decision_engine.py), [orchestrator.py](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_4/orchestrator.py), and [test_phase8_4_7_fixes.py](file:///c:/Mugi/Projects/Athersense/tests/phase8_4/test_phase8_4_7_fixes.py). Original `simulation/outputs/phase8_4/` files were left untouched.
5. **Tests executed and results:**
   - `C:\Users\Mugi\anaconda3\envs\aethersense-rt\python.exe -m pytest -q`: **`64 passed in 44.65s`** (50 historical + 6 Phase 8.4 + 3 Phase 8.4.6 + 5 Phase 8.4.7 tests).
6. **Resource usage:** Diagnostic & Before/After scripts ran offline in CPU/Sionna-cache mode (`3m 40s`–`4m 24s` per multi-scenario pass, zero GPU OOM, zero modifications to frontend bundle).
7. **Historical preservation evidence:** `103 / 103` historical SHA-256 checksums re-verified unchanged (`changed_or_missing: []`).
8. **Remaining limitations:**
   - Open-plaza unoccluded specular mirror ghosts (e.g., `HFUS_007` in `tight_crossing_fast` `f=7..11` where `vis_prim=True, vis_back=True`) require multi-bounce facade-reflection modeling (deferred to Phase 8.5).
   - `N = 3` closed-loop benchmark trajectories cannot support broad statistical generalization claims.
   - `decision_engine.py:160` trajectory-beam azimuth tie-breaker (`_az_diff_deg(b.azimuth_deg, 0.0)`) remains unreferenced to target azimuth (small `<= 0.2 dB` tie-breaker).
9. **Recommended next action:** Review Phase 8.4.7 findings and authorize **Gate 2 -> Phase 8.5 (Next Intelligence Capability Assessment & Architecture Proposal — planning only, no implementation)**.
