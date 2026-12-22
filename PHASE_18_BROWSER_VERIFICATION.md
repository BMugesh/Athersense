# Phase 18 — Live Browser Verification Report

**Date**: 2026-12-22  
**Target**: `http://127.0.0.1:8000` (built bundle `dashboard/dist/assets/index-BjntW1aH.js`)  
**Host-Verified Origin**: `http://127.0.0.1:8000` (`blocked_origins: none`)  
**Host-Verified Screenshot**: `C:/Users/Mugi/.gemini/antigravity/brain/ced66dfa-3055-4fb7-8960-96cfbbb82340/browser_evidence/c31a37fa-2c00-4c08-9d5e-4b9199cb233b/final_step_24.png`  
**Verdict**: **PASS**

## Console & Network Health
- **Console errors**: `0` across all 6 routes and tablet check.
- **HTTP errors (`>= 400`) / failed requests**: `0` across all 6 routes and tablet check.

## Route-by-Route Verification
| Route / Viewport | Result | Key Host-Verified Observations |
|---|---|---|
| `#/` (Home) | **PASS** | `BACKEND CONNECTED`, `ONLINE`, `UAV Dataset / Models: LOADED / LOADED`, both domain cards (`28 GHZ URBAN · SIMULATED RF`, `5 GHZ WI-FI CSI · SIMULATED CSI`), simulation-only disclosures visible. |
| `#/uav` (UAV Intelligence) | **PASS** | `BACKEND CONNECTED · WS LIVE`, 2D Munich 125-building canvas (`662.8 × 490.7 px`), 3 gNBs & 3 UAVs; `Step +0.25s` cleanly advanced `TICK #1` → `TICK #2` (`FTRK_0001 TENTATIVE → CONFIRMED`, `29.11 → 29.01 dB`). |
| `#/indoor` (Indoor Intelligence) | **PASS** | SVG floor-plan (`SMART_OFFICE`), badges `SIMULATED CSI`, `HARDWARE NOT CONNECTED`, `ZERO-GT CONTROL`, `TRAINING / IN-DOMAIN LAYOUT`, `INITIALIZED`; Co-Channel Interference selector present (`Off`, `-82`, `-78`, `-72 dBm`); `Step` advanced `Tick 0 → 1` (`0 → 1 confirmed` EKF track, `AP_SW → AP_NW`). Confirmed visually in `final_step_24.png`. |
| `#/research` (`Phase 12–15 Evidence & Runs`) | **PASS** | Rendered `243 / 13` tests, `8 / 8` catalogue (`5` layouts), `120` UAV Holm family, `0` stored runs, Phase 14 generalization/conformal table (`1000 ms` RF F1 `0.8690`, Conformal `90.4% / 85.3%`), Phase 15 adverse-regime benchmark (`STATIC 128` vs `FULL 0` outages), and all 9 Holm-Bonferroni paired comparisons. |
| `#/how-it-works` & `#/about` | **PASS** | Clean layout (`1264.8 px` inside `1280 × 800`), `0` errors. |
| Tablet `768×1024` (`#/indoor`) | **PASS** | Panels stacked cleanly (`752.8 px` inside `768 px`), SVG scaled `724.8 × 510 px`, decision log `709.6 px` wide, zero horizontal overflow or clipping. |

## Verdict
**PASS**
