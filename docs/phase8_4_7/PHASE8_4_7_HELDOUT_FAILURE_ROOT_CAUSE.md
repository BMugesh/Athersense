# Phase 8.4.7 — Held-Out Scenario (`p8_3_1_heldout_backup_viable_blockage`) Root-Cause Trace

**Date:** 2026-12-14  
**Trace Artifact:** [chronological_traces.json](file:///c:/Mugi/Projects/Athersense/simulation/outputs/phase8_4_7/chronological_traces.json)

---

## 1. Baseline Chronological Event Table (Held-Out Scenario)

| Frame (`t`) | GT LoS (P / Bk) | Advisory (Conf) | Primary Best / Serving SNR (dB) | Backup Best SNR (dB) | ML Forecast (`deg`, `los_loss`, `pred_snr`) | Decision (`Action -> Target`) | Baseline `VERIFY` Outcome |
|---:|:---:|---|---:|---:|---|---|---|
| `f=03` (`0.75s`) | T / T | `NORMAL` (`0.878`) | `28.54` (`gNB_p B13`) | `26.31` | `0.053`, `0.057`, `17.21` | `MAINTAIN` | — |
| `f=04` (`1.00s`) | T / T | `NORMAL` (`0.867`) | `29.16` (`gNB_p B13`) | `26.62` | `0.069`, `0.254`, `16.65` | `MAINTAIN` | — |
| **`f=05` (`1.25s`)** | **T / T** | **`NORMAL` (`0.852`)** | **`29.62` (`gNB_p B13`)** | **`26.87`** | **`0.083`, `0.738`, `16.16`** | **`SWITCH_LINK -> gNB_backup B12`** | **`REGRESSED` at `f=06` (`-2.64 dB`, margin `-> +0.75 dB`)** |
| `f=06` (`1.50s`) | T / T | `NORMAL` (`0.271` LOST) | `29.84` / `26.98` (bk) | `26.98` | `0.047`, `0.488`, `16.47` | `MAINTAIN` | `pre=29.62 -> post=26.98` |
| `f=07` (`1.75s`) | T / T | `NORMAL` (`0.259` LOST) | `29.92` / `26.99` (bk) | `26.99` | `0.038`, `0.714`, `16.35` | `MAINTAIN` | — |
| `f=08` (`2.00s`) | T / T | `None` (no tracks) | `29.86` / `26.89` (bk) | `26.89` | `0.037`, `0.408`, `16.56` | `MAINTAIN` | — |
| `f=09` (`2.25s`) | T / T | `CAUTION` (`ttc=1.25s`, `0.750`) | `29.51` / `26.54` (bk) | `26.54` | `0.038`, `0.833`, `15.92` | `MAINTAIN` | — |
| `f=10` (`2.50s`) | T / T | `CAUTION` (`ttc=1.00s`, `0.772`) | `29.07` / `26.01` (bk) | `26.81` | `0.074`, `0.973`, `15.35` | `MAINTAIN` | — |
| `f=11` (`2.75s`) | T / T | `CAUTION` (`ttc=0.75s`, `0.784`) | `28.57` / `25.23` (bk) | `27.59` | `0.212`, `0.995`, `14.62` | `MAINTAIN` | — |
| `f=12` (`3.00s`) | **F / T** | `CRITICAL` (`blkP=0.857`, `0.768`) | `16.48` / `24.10` (bk) | `28.19` | `0.936`, `0.751`, `4.12` | `MAINTAIN` | (Physical blockage starts) |
| `f=13` (`3.25s`) | **F / T** | `CRITICAL` (`blkP=1.000`, `0.751`) | `18.72` / `24.53` (bk) | `28.30` | `0.542`, `0.000`, `10.00` | `MAINTAIN` | (Corner turn `vel=[-1.5,+4.0]`) |
| `f=14` (`3.50s`) | **F / T** | `CAUTION` (`blkP=1.000`, `0.238`) | `20.98` / `24.96` (bk) | `28.40` | `0.257`, `0.006`, `11.71` | `MAINTAIN` | — |
| **`f=15..19`** | **T / T** | **`CAUTION` (`blkP=1.0`, `bkP=0.0`)** | **`23.21..29.51`** | **`28.49..28.68`** | `deg=0.09..0.14` | `MAINTAIN` | **5 false warnings (`0.455`)** |

---

## 2. Exact Root-Cause Attribution (Not Guessing — Code & Trace Verified)

The `0%` outcome rate and `0.455` false-warning rate in Scenario C originate from **four verified interactions**:

1. **Premature ML Blip Trigger at `f=05` (`decision_engine.py:135` + Phase 4 `los_to_nlos` LR):** At `t=1.25 s`, `rms_delay_spread_ns` jumped from `22.05 ns` (`f=04`) to `76.02 ns` (`f=05`) in open LoS (`snr_proxy_db = 18.20 dB`, `gNB_primary B13 = 29.62 dB`). The LogisticRegression `los_to_nlos` classifier spiked to `0.738` and Ridge `future_snr_db` dropped to `16.16 dB`, triggering `los_loss_warning = True` (`-16.0 dB` penalty on primary) **1.75 s (7 frames) before blockage**, despite `advisory_state == "NORMAL"` (`conf = 0.852`).
2. **Insufficient Single-Step `VERIFY` Window Without Counterfactual Horizon (`orchestrator.py:64-103`):** `VERIFY` checked `t+1` (`f=06`, `0.25 s` later), saw `backup (26.98 dB) - primary_pre (29.62 dB) = -2.64 dB <= -1.5 dB`, labeled the single decision in the run `REGRESSED` (`0 / 1 = 0.0`), and tightened `adaptive_margin_offset_db` to `+0.75 dB`.
3. **EKF Post-Corner Shadow Lag at `f=15..19` (`hardened_advisory.py:97-113`, `hardened_tracker.py:91`):** At `f=13`, GT turned 90° (`[-9, -2] -> [-1.5, +4] m/s`). Because primary monostatic detection dropped in NLoS (`f=12..14`), EKF position lagged `2.2–4.0 m` behind the corner (`x = -18.3..-21.3 m`, `vis_now(primary) == False`) with residual westward velocity `-7.6..-5.25 m/s`, emitting `block_prob = 1.0, ttc = 0.25 s` for 5 consecutive frames after LoS had physically recovered (`23.21–29.51 dB`).
4. **Legacy Per-Frame Warning Denominator (`benchmark_runner.py:292`):** Divided those 5 post-exit frames by 11 total warning frames (`5 / 11 = 0.455`).
