# Phase 24 — Multi-AP CSI Sensing Robustness Sensitivity Report

**Date**: 2026-12-22  
**Experiment ID**: `PHASE_24_MULTI_AP_CSI_ROBUSTNESS_SENSITIVITY_V1`  
**Script**: [phase24_multi_ap_csi_robustness.py](file:///c:/Mugi/Projects/Athersense/simulation/phase24_multi_ap_csi_robustness.py)  
**Machine-Readable Results**:
- [PHASE_24_MULTI_AP_CSI_ROBUSTNESS_RESULTS.json](file:///c:/Mugi/Projects/Athersense/PHASE_24_MULTI_AP_CSI_ROBUSTNESS_RESULTS.json) (`83` condition × policy rows, `2,490` matched episodes)
- [PHASE_24_MULTI_AP_CSI_ROBUSTNESS_RESULTS.csv](file:///c:/Mugi/Projects/Athersense/PHASE_24_MULTI_AP_CSI_ROBUSTNESS_RESULTS.csv)

**Provenance**: `SIMULATION_ONLY_INDEPENDENT_SENSITIVITY_EXPERIMENT` (`real_hardware: false`)  
**Ground-Truth Isolation**: `STRICT_OFFLINE_EVALUATION_ONLY` (`gt_mov` evaluated exclusively after detector outputs finalize; never fed to detectors or controllers).  
**Runtime**: `139.46 s` across 8 worker processes.

---

## 1. Phase 20C Baseline Preservation & Exact Parity Check

Frozen Phase 20C artifacts (`PHASE_20_GENERALIZATION_BENCHMARK.json`, `PHASE_20_SENSING_COMMUNICATION_TRADEOFF.md`, `PHASE_20_ABLATION_RESULTS.csv`) were left **strictly unmodified**. Re-running the baseline configuration (`noise_std_db = 0.8`, `phase_jitter_rad = 0.04`, `packet_drop_prob = 0.03`, all 3 APs, ideal sync, `OR` fusion, `6` cases × `5` deterministic seeds `301–305` = `30` episodes/policy) reproduced Phase 20C **exactly**:

| Policy | Movement F1 | Precision | Recall | FPR | Mean SNR (dB) | P10 SNR (dB) | Outage Steps | Any-AP Avail | Per-AP Slot Avail | EKF RMSE (m) |
|---|---|---|---|---|---|---|---|---|---|---|
| `STATIC` | `0.8328` | `0.9967` | `0.7151` | `0.0115` | `35.7082` | `21.0461` | `128` | `0.9637` | `0.9637` | `0.3581` |
| `FULL_COMM_PRIORITY` | `0.2448` | `1.0000` | `0.1395` | `0.0000` | `51.3869` | `47.1466` | `0` | `0.9637` | `0.9637` | `0.3581` |
| `SENSING_AWARE_BALANCED` | `0.5676` | `0.9941` | `0.3972` | `0.0115` | `48.9387` | `41.8420` | `0` | `0.9637` | `0.9637` | `0.3581` |
| **`MULTI_AP_CSI_SENSING`** | **`0.9008`** | **`0.9971`** | **`0.8215`** | **`0.0115`** | **`51.3812`** | **`47.1968`** | **`0`** | **`1.0000`** | **`0.9688`** | **`0.3368`** |

*Exact parity flag vs. `PHASE_20_GENERALIZATION_BENCHMARK.json`*: **`true`** on all metrics.  
*(Note: The Phase 20C markdown summary `PHASE_20_SENSING_COMMUNICATION_TRADEOFF.md` printed slightly older rounded figures for P10 SNR / Prec / Rec / RMSE than `PHASE_20_GENERALIZATION_BENCHMARK.json`; this report uses the exact machine-readable JSON ground record and preserves the historical markdown untouched.)*

---

## 2. Sensitivity Results

### 2.1 Sweep A1 — CSI Amplitude/RSSI Observation Noise (`noise_std_db`: `0.8 → 6.0 dB`)

| `noise_std_db` | Policy | Movement F1 | Precision | Recall | FPR | Mean SNR (dB) | P10 SNR (dB) | Outages |
|---|---|---|---|---|---|---|---|---|
| `0.8` (base) | `STATIC` | `0.8328` | `0.9967` | `0.7151` | `0.0115` | `35.71` | `21.05` | `128` |
| `0.8` (base) | `MULTI_AP_CSI_SENSING` | `0.9008` | `0.9971` | `0.8215` | `0.0115` | `51.38` | `47.20` | `0` |
| `1.5` | `STATIC` | `0.8734` | `0.9940` | `0.7790` | `0.0230` | `35.71` | `21.05` | `128` |
| `1.5` | `MULTI_AP_CSI_SENSING` | `0.9374` | `0.9960` | `0.8853` | `0.0172` | `51.38` | `47.20` | `0` |
| `2.5` | `MULTI_AP_CSI_SENSING` | `0.9519` | `0.9961` | `0.9113` | `0.0172` | `51.38` | `47.20` | `0` |
| `4.0` | `MULTI_AP_CSI_SENSING` | `0.9557` | `0.9962` | `0.9184` | `0.0172` | `51.38` | `47.20` | `0` |
| `6.0` | `STATIC` | `0.8968` | `0.9942` | `0.8168` | `0.0230` | `35.71` | `21.05` | `128` |
| `6.0` | `FULL_COMM_PRIORITY` | `0.2822` | `1.0000` | `0.1643` | `0.0000` | `51.39` | `47.15` | `0` |
| `6.0` | `SENSING_AWARE_BALANCED` | `0.6356` | `0.9950` | `0.4669` | `0.0115` | `48.94` | `41.84` | `0` |
| `6.0` | `MULTI_AP_CSI_SENSING` | `0.9602` | `0.9949` | `0.9279` | **`0.0230`** | `51.38` | `47.20` | `0` |

> [!WARNING]
> **Methodological Finding — Noise-Induced Score Inflation (Not True Improvement)**: Raising `noise_std_db` from `0.8` to `6.0 dB` **doubled** `MULTI_AP_CSI_SENSING` FPR (`0.0115 → 0.0230`, `2 → 4` false alarms on `174` empty ticks) and `STATIC` FPR (`0.0115 → 0.0230`). Apparent F1 increased *solely* because `CsiMovementDetector`'s fixed `0.55` threshold adds `0.30 * rssi_score` (window `max - min` RSSI delta), which saturates upward under high noise, lifting recall in a benchmark whose positive class (`moving`) comprises `82.9%` (`846 / 1,020`) of evaluated ticks. In low-occupancy deployments, noise-adaptive thresholding or CFAR normalization is required.

### 2.2 Sweep A2 — Common-Mode Carrier/LO Phase Jitter (`phase_jitter_rad`: `0.04 → 0.60 rad`)

All 4 policies produced **bit-identical** metrics across `0.04`, `0.15`, `0.30`, and `0.60 rad` (`MULTI_AP_CSI_SENSING` F1 = `0.9008`, FPR = `0.0115`).  
**Cause & Limit**: `CsiMovementDetector` computes first-order differential subcarrier phase (`np.diff(phases, axis=1)`), which mathematically cancels uniform per-frame CFO/LO phase rotation (`exp(j * cfo_phase)`). It does **not** prove immunity to real-world *per-subcarrier* phase distortion, sampling frequency offset (SFO), or AGC step artifacts, which are not modeled in `simulate_csi_frame`.

### 2.3 Sweep B — Random Per-AP CSI Frame Dropout (`3% → 90%`)

*Frame dropout is the dominant cause of sensing degradation across all policies, while communication SNR stays invariant (`51.35–51.39 dB`, `0` outages).*

| Drop Prob | Policy | Movement F1 | Precision | Recall | FPR | Mean SNR (dB) | Outages | Any-AP Avail | Per-AP Slot Avail |
|---|---|---|---|---|---|---|---|---|---|
| `3%` | `MULTI_AP_CSI_SENSING` | **`0.9008`** | `0.9971` | `0.8215` | `0.0115` | `51.38` | `0` | `1.0000` | `0.9688` |
| `25%` | `STATIC` | `0.7004` | `0.9956` | `0.5402` | `0.0115` | `35.71` | `128` | `0.7461` | `0.7461` |
| `25%` | `FULL_COMM_PRIORITY` | `0.1962` | `1.0000` | `0.1087` | `0.0000` | `51.38` | `0` | `0.7461` | `0.7461` |
| `25%` | `SENSING_AWARE_BALANCED` | `0.4497` | `0.9919` | `0.2908` | `0.0115` | `49.01` | `0` | `0.7461` | `0.7461` |
| `25%` | `MULTI_AP_CSI_SENSING` | **`0.8290`** | `0.9950` | `0.7104` | `0.0172` | `51.37` | `0` | `0.9902` | `0.7479` |
| `50%` | `STATIC` | `0.5571` | `0.9970` | `0.3865` | `0.0057` | `35.71` | `128` | `0.4882` | `0.4882` |
| `50%` | `FULL_COMM_PRIORITY` | `0.1569` | `1.0000` | `0.0851` | `0.0000` | `51.36` | `1` | `0.4882` | `0.4882` |
| `50%` | `SENSING_AWARE_BALANCED` | `0.3569` | `0.9946` | `0.2175` | `0.0057` | `48.93` | `0` | `0.4882` | `0.4882` |
| `50%` | `MULTI_AP_CSI_SENSING` | **`0.6934`** | `0.9956` | `0.5319` | `0.0115` | `51.36` | `0` | `0.8755` | `0.5055` |
| `75%` | `STATIC` | `0.3080` | `1.0000` | `0.1820` | `0.0000` | `35.71` | `128` | `0.2412` | `0.2412` |
| `75%` | `FULL_COMM_PRIORITY` | `0.0816` | `1.0000` | `0.0426` | `0.0000` | `51.36` | `0` | `0.2412` | `0.2412` |
| `75%` | `SENSING_AWARE_BALANCED` | `0.1826` | `1.0000` | `0.1005` | `0.0000` | `48.98` | `0` | `0.2412` | `0.2412` |
| `75%` | `MULTI_AP_CSI_SENSING` | **`0.4344`** | `0.9958` | `0.2778` | `0.0057` | `51.39` | `0` | `0.5451` | `0.2365` |
| `90%` | `STATIC` | `0.1074` | `1.0000` | `0.0567` | `0.0000` | `35.71` | `128` | `0.0912` | `0.0912` |
| `90%` | `FULL_COMM_PRIORITY` | `0.0141` | `1.0000` | `0.0071` | `0.0000` | `51.37` | `0` | `0.0912` | `0.0912` |
| `90%` | `SENSING_AWARE_BALANCED` | `0.0641` | `1.0000` | `0.0331` | `0.0000` | `48.95` | `0` | `0.0912` | `0.0912` |
| `90%` | `MULTI_AP_CSI_SENSING` | **`0.2150`** | `0.9903` | `0.1206` | `0.0057` | `51.35` | `0` | `0.2706` | `0.1002` |

### 2.4 Sweep C — Reduced AP Visibility (`MULTI_AP_CSI_SENSING`, 3 APs per layout)

| Visible AP Subset | Movement F1 | Precision | Recall | FPR | Mean SNR (dB) | Outages | Any-AP Avail |
|---|---|---|---|---|---|---|---|
| `ALL_3_AP` (baseline) | **`0.9008`** | `0.9971` | `0.8215` | `0.0115` | `51.38` | `0` | `1.0000` |
| `TWO_AP_FARTHEST` | **`0.8916`** | `0.9956` | `0.8073` | `0.0172` | `51.39` | `0` | `0.9980` |
| `TWO_AP_NEAREST` | `0.6724` | `0.9977` | `0.5071` | `0.0057` | `51.39` | `0` | `0.9990` |
| `ONE_AP_NON_SERVING_BEST` | `0.6339` | `0.9975` | `0.4645` | `0.0057` | `51.39` | `0` | `0.9637` |
| `ONE_AP_PRIMARY_SERVING` | `0.2448` | `1.0000` | `0.1395` | `0.0000` | `51.39` | `0` | `0.9637` |

**Insight**: Spatial/geometric diversity dominates raw AP count. Two *farthest* APs traverse broader room Fresnel cross-sections and retain **`99.0%`** of full 3-AP F1 (`0.8916` vs `0.9008`), whereas two *nearest* APs drop `-0.2284` F1 (`0.6724`). Restricting observation to the primary serving AP reproduces `FULL_COMM_PRIORITY` (`0.2448`).

### 2.5 Sweep D — Imperfect Multi-AP Synchronization & Backhaul Skew (`MULTI_AP_CSI_SENSING`)

Modeled via continuous-time actor/obstacle interpolation at skewed per-AP observation timestamps (`t_obs = t_s + clock_bias_ap + jitter`), optional backhaul stale-frame dropping, and carrier phase jitter:

| Condition | Mean Abs Skew (s) | Slot Avail | Any-AP Avail | Movement F1 | Precision | Recall | FPR | Mean SNR (dB) | Outages |
|---|---|---|---|---|---|---|---|---|---|
| `ideal_sync` (base) | `0.0000` | `0.9688` | `1.0000` | `0.9008` | `0.9971` | `0.8215` | `0.0115` | `51.38` | `0` |
| `sync_jitter_125ms` | `0.0609` | `0.9688` | `1.0000` | `0.8958` | `0.9971` | `0.8132` | `0.0115` | `51.38` | `0` |
| `sync_jitter_250ms` | `0.1218` | `0.9688` | `1.0000` | `0.8966` | `0.9971` | `0.8144` | `0.0115` | `51.38` | `0` |
| `sync_jitter_500ms_drop15` | `0.2430` | `0.8226` | `0.9912` | `0.8431` | `0.9968` | `0.7305` | `0.0115` | `51.40` | `0` |
| `sync_jitter_1000ms_drop30` | `0.4784` | `0.6849` | `0.9735` | `0.8140` | `0.9966` | `0.6879` | `0.0115` | `51.33` | `0` |
| `clock_bias_500ms_drift_drop20` | `0.2735` | `0.7695` | `0.9902` | `0.8365` | `0.9984` | `0.7199` | `0.0057` | `51.37` | `0` |

**Interpretation**: Because the detector evaluates incoherent per-AP 4-frame variance for slow human walking (`~1 m/s`), sub-second clock jitter (`±125–250 ms`) changes F1 by only **`-0.004 to -0.005`**. Larger losses (`-0.058` to `-0.087` F1) stem primarily from **stale-frame backhaul drops (`15%–30%`)**. *This invariance does NOT apply to coherent multi-static phase-aligned sensing or precise TDoA localization.*

### 2.6 Sweep E — Combined Observation Availability & Degradation Budget

Each level applies `noise_std_db = 1.5 dB`, `phase_jitter_rad = 0.10 rad`, `sync_jitter_s = ±125 ms`, plus target frame drop (`25%, 50%, 75%, 90%`):

| Effective Per-AP Slot Avail (`MULTI_AP`) | `STATIC` F1 | `FULL_COMM` F1 | `BALANCED` F1 | **`MULTI_AP` F1** | `MULTI_AP` FPR | `MULTI_AP` Mean SNR (dB) | `MULTI_AP` Outages |
|---|---|---|---|---|---|---|---|
| `0.7479` (~75% target) | `0.7446` | `0.2057` | `0.4938` | **`0.8733`** | `0.0172` | `51.37` | `0` |
| `0.5055` (~50% target) | `0.5808` | `0.1609` | `0.3743` | **`0.7390`** | `0.0115` | `51.36` | `0` |
| `0.2365` (~25% target) | `0.3264` | `0.0860` | `0.1962` | **`0.4752`** | `0.0057` | `51.39` | `0` |
| `0.1002` (~10% target) | `0.1158` | `0.0141` | `0.0751` | **`0.2352`** | `0.0115` | `51.35` | `0` |

### 2.7 Diagnostic F — Fusion Rule Comparison (`OR` vs. `QUORUM_2` vs. `STRICT_QUORUM_2`)

| Condition | `OR` F1 (FPR) | `QUORUM_2` F1 (FPR) | `STRICT_QUORUM_2` F1 (FPR) |
|---|---|---|---|
| Baseline (`0.8 dB`, `3%` drop) | **`0.9008`** (`0.0115`) | `0.5538` (`0.0000`) | `0.5514` (`0.0000`) |
| `2.5 dB` noise | **`0.9519`** (`0.0172`) | `0.6556` (`0.0057`) | `0.6523` (`0.0057`) |
| `4.0 dB` noise | **`0.9557`** (`0.0172`) | `0.6714` (`0.0057`) | `0.6672` (`0.0057`) |
| `6.0 dB` noise | **`0.9602`** (`0.0230`) | `0.6807` (`0.0057`) | `0.6766` (`0.0057`) |
| `50%` dropout (`0.8 dB`) | **`0.6934`** (`0.0115`) | `0.4947` (`0.0000`) | `0.2664` (`0.0000`) |

`QUORUM_2` cuts FPR roughly in half (or to `0.0000`), but sacrifices `0.20–0.35` F1 because localized human motion frequently crosses only a single AP's Fresnel zone per tick.

---

## 3. Simulation Assumptions & Explicit Limitations

1. **Simulation-only 2D geometry**: Direct + single-bounce specular wall reflections; no 3D ceiling/floor scattering, diffraction, or real Wi-Fi NIC CSI quantization.
2. **Backhaul & MAC airtime unmodeled**: Passive CSI sounding overhead, Wi-Fi channel contention, packet-aggregation delays, and CSI compression losses are **not** simulated.
3. **Sync model scope**: Imperfect synchronization is modeled via per-AP continuous-time actor/obstacle offsets and stale-frame dropping; real PTP/802.11 TSF clock protocols, sampling frequency offset (SFO), and per-subcarrier phase nonlinearity are **not** modeled.
4. **Fixed 3-AP layouts & fixed `0.55` threshold**: All 5 layouts have exactly 3 APs; enterprise scaling (10+ APs) and adaptive/CFAR noise-floor normalization are not evaluated here.
5. **Class balance**: Moving ticks account for `846 / 1,020` (`82.9%`) of evaluated ticks, amplifying F1 sensitivity to recall changes relative to FPR changes.
6. **Practical conclusion**: `MULTI_AP_CSI_SENSING` remains Pareto-dominant across all tested degradation regimes (`10%–100%` availability) while preserving full communication SNR (`~51.37 dB`, `0` outages). However, real-world deployment requires **>=50–75% per-AP frame availability**, **wide AP geometric spread**, **noise-adaptive thresholding**, and physical hardware validation of multi-AP capture overhead.
