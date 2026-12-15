# Phase 8.5 — Environment-Aware Propagation Intelligence (Candidate C Assessment)

**Date:** 2026-12-14  
**Role:** **Hybrid Geometric Kernel included in Phase 8.5 Twin**; **Full Learned Surrogate scheduled for Phase 8.6**.

---

## 1. Diagnosis of Current Propagation Intelligence Gaps

Phase 8.4.7 uncovered two complementary propagation blind spots:
1. **Communication ML is geometry-blind:** Phase 4 models (`los_to_nlos` LogReg, `degradation` RF, `outage` RF, `future_snr_db` Ridge, GRU delay spread) rely purely on 1D RF time series (`snr_proxy_db`, `rms_delay_spread_ns`, `channel_variation`). At `f=05` of Held-Out, a transient `rms_delay_spread_ns` jump (`22.05 -> 76.02 ns`) triggered `los_loss_prob = 0.738` despite clear 3D LoS (`29.62 dB`).
2. **Radar tracking is multipath-reflection-blind:** `filter_and_rank_tracks` in Phase 8.4.7 successfully rejected occluded-wall ghosts (`HFUS_004`, `HFUS_005`), but could not reject **open-plaza 2-bounce specular mirror ghosts** (`HFUS_007` in `tight_crossing_fast` `f=7..11` at `42–52 m` error, where `vis_prim=True` and `vis_back=True`).

---

## 2. Hybrid Architecture: Geometric Reasoning + Lightweight Learned Surrogate

Pure ML surrogates hallucinate outside training corridors; pure Friis geometry misses diffraction and facade roughness. A **hybrid two-stage propagation model** gives the best trade-off:

| Component | Inputs | Mechanism | Role & Latency |
|---|---|---|---|
| **Stage 1: Deterministic 3D Geometric Engine (Phase 8.5 Kernel)** | 125 Munich footprints (`height_m`), gNB poses, `KalmanRolloutPredictor` `[250, 500, 1000] ms` poses, 16-beam DFT codebook | 3D LoS ray-cast (`VisibilityChecker`), Knife-edge/corner Fresnel diffraction margin, 1st-order facade image-source reflection (`mirror_pt`), and range/bearing antenna gain pattern | `< 2 ms/tick`. Powers `INTERACTIVE_GEOMETRIC_TWIN` RF approximation, corroborates Phase 4 ML (`los_to_nlos`), and detects **mirror-reflection ghost hypotheses** (`||p_ghost - mirror(p_real, wall)|| < gate`)! |
| **Stage 2: Lightweight Learned Residual Surrogate (Phase 8.6)** | Stage 1 geometric features (`d_3d`, `fresnel_clearance_m`, `n_reflections`, `beam_az_offset_deg`) + causal CIR history (`rms_delay_spread_ns`, `doppler_hz`) | Compact MLP / GBDT predicting residual path loss & NLoS SNR distribution `N(mu_snr, sigma_snr)` | `< 1 ms/tick`. Calibrated against Sionna RT ground truth across held-out Munich corridors to replace static `1D` RF-only heuristics. |

---

## 3. Solving the Open-Plaza Specular Mirror Ghost Problem

For every confirmed track `T_k` alongside a primary high-confidence `BOTH`-sensor track `T_ref`:
1. Compute 1st-order facade image points `M_w(T_ref)` across nearby Munich building wall planes within `120 m`.
2. Check whether `T_k` lies along the specular reflection delay/AoA locus of `M_w(T_ref)` (`| ||T_k - rx|| - (||T_ref - bounce|| + ||bounce - rx||) | < 6 m` and angular separation `< 10°`).
3. If matched, flag `T_k` as `SPECULAR_MIRROR_GHOST` rather than a second physical UAV—solving the `HFUS_007` limitation identified in Phase 8.4.7 without lowering CFAR sensitivity.
