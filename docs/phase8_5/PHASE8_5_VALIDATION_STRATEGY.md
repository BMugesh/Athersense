# Phase 8.5 — Validation Strategy

**Date:** 2026-12-14  
**Principle:** Never validate a Digital Twin or geometric surrogate solely on development scenarios; preserve strict separation between **paired cache equivalence**, **untouched held-out Sionna RT ground truth**, **fault-injection determinism**, and **UI live-state fidelity**.

---

## 1. Four-Pillar Validation Protocol for Phase 8.5

| Validation Pillar | Method & Baseline | Acceptance Criteria |
|---|---|---|
| **1. Paired Cache Equivalence (`PAIRED_CACHE_LIVE` vs. Offline `benchmark_runner.py`)** | Step `DigitalTwinSession` in `PAIRED_CACHE_LIVE` across Demos 1–3 & Held-Out and compare every frame's `UnifiedNetworkState` and `DecisionRecord` against offline Phase 8.4.7 runs. | **100% bit-for-bit identical** decisions, SNR traces, warning counts, and verification outcomes (`controlled_auto`); `dry_run` & `advisory_only` produce zero `LinkState` mutations. |
| **2. Surrogate-vs-Sionna RT Ground-Truth Audit** | Generate `>= 6` **new unseen held-out Munich trajectories** (never used in surrogate fitting, including sharp 90° corners, high-altitude flights, and canyon turns); evaluate `INTERACTIVE_GEOMETRIC_TWIN` against `ASYNC_SIONNA_VERIFY` ground truth. | Explicit reporting of LoS-classification F1, geometric SNR MAE (dB), and handover timing agreement—no claiming generalization from `N=3` trajectories. |
| **3. Live Fault-Injection & Resilience Suite** | Inject deterministic faults mid-flight inside `DigitalTwinSession`: (a) `gNB_primary` sudden outage, (b) `gNB_backup` disappearance (`None`), (c) sensor blackout (`1.5 s`), (d) specular mirror ghost echo injection, (e) WebSocket disconnect/reconnect. | Zero crashes or `NaN` JSON; `backup_missing` blocks speculative handover; stale/ghost tracks never trigger handovers; fault recovery executes within bounded cooldown. |
| **4. Particle World Visual & Performance Acceptance** | Run live Chrome DevTools + `pytest` across `60k`/`20k`/`6k`/`2D` tiers with multiple active tracks, injected faults, and active `/ws/telemetry` delta streaming. | `>= 60 FPS` on `60k` tier, `< 10 KB` average WS delta payload, zero `tracks[0]`-only shortcuts, clean 2D fallback on context loss, and `0` regressions in all 64 historical + Phase 8.4.x tests. |

---

## 2. Explicit Anti-Cheating & Statistical Guards

- **Held-Out Separation:** Keep `p8_3_1_heldout_backup_viable_blockage`, `p8_3_1_tight_crossing_fast`, and newly generated Phase 8.5 unseen corridors strictly out-of-sample for any surrogate calibration.
- **No Unverified Claims:** Report raw RF SNR separately from sensing-adjusted effective throughput (`eta_s`), and separate operational execution success from counterfactual communication benefit.
