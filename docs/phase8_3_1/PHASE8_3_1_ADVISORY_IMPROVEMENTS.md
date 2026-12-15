# Phase 8.3.1 — Stage D: Three-State Blockage Advisory & Decoupled Comm Control

**Implemented Module:** `sensing/phase8_3_1/hardened_advisory.py`

---

## 1. Three-State Architecture (`NORMAL` / `CAUTION` / `CRITICAL`)
Phase 8.3 collapsed blockage monitoring and handover triggering into a single boolean (`recommended_caution`), causing an unwanted early handover in Demo 3 even when `gNB_backup` was also obstructed (`bk_los = 0.0`). Phase 8.3.1 explicitly separates warning states from handover authority:

| State | Trigger Condition | `handover_recommended` | Operational Role |
|---|---|---|---|
| `NORMAL` | `predicted_blockage_prob < 0.35` and `ttc_s > 1.25 s` (or `None`) | `False` | Routine tracking & reporting |
| `CAUTION` | Impending/uncertain blockage risk, inactive ML corroboration, cooldown active, or **insufficient backup LoS / SNR margin** | **`False` (Locked)** | Early warning & dashboard alert only; **never triggers handover** |
| `CRITICAL` | `CONFIRMED` track + `advisory_confidence >= 0.68` + `unc <= 8.0 m` + `ttc_s <= 0.75 s` + `block_prob >= 0.70` + `primary_deg_forecast >= 0.35` + `backup_los >= 0.60` + zero cooldown + margin satisfied | **`True`** | Authorizes sensing boost into `PredictiveController` |

Every `HardenedSensingAdvisory` records `estimated_time_to_blockage_s` (ray-casted over `[0.25, 0.50, 0.75, 1.00, 1.25] s`), `prediction_uncertainty_m`, `primary_link_degradation_forecast`, `backup_link_quality_prob`, `backup_link_snr_db`, `handover_margin_db`, `switching_cooldown_s`, and `advisory_confidence`.

---

## 2. Three-Policy Communication Benchmark Results

### Scenario A — Original Demo 3 (`p8_3_demo3_blockage_advisory`, Backup Also Blocked at Corner)
| Control Policy | Outage (s) | Mean SNR (dB) | P10 SNR (dB) | Mean Throughput (Mbps) | Beam / Link Switches | False / Unnec. Interventions | Advisory States (N / C / CRIT) | `CAUTION` Auto-HO |
|---|---:|---:|---:|---:|---|---:|---|---:|
| *Phase 8.3 Unhardened Advisory (ref)* | *0.25* | *18.4224* | *11.3224* | *445.19* | *3 / 2* | *0 / —* | *—* | *—* |
| 1. `comm_only_predictive` | 0.25 | **19.8278** | **11.4166** | **457.24** | 2 / 0 | 0 / 0 | 0 / 0 / 0 | 0 |
| 2. `sensing_advisory_no_handover` | 0.25 | **19.8278** | **11.4166** | **457.24** | 2 / 0 | 0 / 0 | 8 / 7 / **0** | **0** |
| 3. `confidence_gated_sensing_predictive` | 0.25 | **19.8278** | **11.4166** | **457.24** | 2 / 0 | 0 / 0 | 8 / 7 / **0** | **0** |

**Analysis:** Because `gNB_backup` lacks LoS at the deep corner (`bk_los = 0.0`), the three-state generator emits `7 CAUTION` warnings and **zero `CRITICAL` triggers**, completely eliminating Phase 8.3's `-1.41 dB` premature handover penalty (`18.42 -> 19.83 dB`, `2 -> 0` link switches).

### Scenario B — Held-Out Backup-Viable Transition (`p8_3_1_heldout_backup_viable_blockage`)
| Control Policy | Outage (s) | Mean SNR (dB) | P10 SNR (dB) | Mean Throughput (Mbps) | Beam / Link Switches | False / Unnec. Interventions | Advisory States (N / C / CRIT) | `CAUTION` Auto-HO |
|---|---:|---:|---:|---:|---|---:|---|---:|
| 1. `comm_only_predictive` | 0.0 | 26.5488 | 24.8340 | 600.00 | 1 / 1 | 1 / 1 | 0 / 0 / 0 | 0 |
| 2. `sensing_advisory_no_handover` | 0.0 | 26.5488 | 24.8340 | 600.00 | 1 / 1 | 1 / 1 | 5 / 9 / 2 | **0** |
| 3. `confidence_gated_sensing_predictive` | 0.0 | 26.5488 | 24.8340 | 600.00 | 1 / 1 | 1 / 1 | 5 / 9 / 2 | **0** |

**Honest Finding:** On the held-out backup-viable scenario, `HardenedBlockageAdvisoryGenerator` accurately escalated through `5 NORMAL -> 9 CAUTION -> 2 CRITICAL` warnings (`0 CAUTION` auto-handovers). However, `PredictiveController` (using the Phase 4 ML predictors) had already maintained `0.0 s` outage and `26.55 dB` mean SNR, so all three policies produced identical RF outcomes. While sensing-assisted control **no longer causes harm**, it does not outperform `comm_only_predictive` in SNR on these specific geometries.
