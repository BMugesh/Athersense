# Phase 13 — Simulation Fidelity Audit & Report

**Date**: 2026-12-22  
**Verdict**: **PASS**

---

## 1. Objectives
Audit and improve physical credibility, configurability, determinism, and scenario coverage for both AetherSense wireless simulation domains (Urban UAV 28 GHz mmWave and Indoor Wi-Fi 5 GHz CSI) without claiming unmodeled hardware or RF mechanisms.

## 2. Existing Baseline
- **Domain A (Urban UAV 28 GHz)**: Munich 3D mesh (`munich-mesh-2366m-38934t-711df398abe1`, 125 buildings), Sionna RT cached/async verification (`configs/default_config.json`: `28 GHz`, `100 MHz` BW, `64` subcarriers, `4×4` gNB arrays, `1×1` RX array, `max_depth=2`, `los=true`, `specular_reflection=true`, `diffuse_reflection=false`, `refraction=false`, `diffraction=true`, `edge_diffraction=false`, `synthetic_array=true`), and `DynamicObstacleVisibilityKernel` supporting `D1–D8`.
- **Domain B (Indoor Wi-Fi 5 GHz)**: `indoor_wifi/` 2D floor-plan model with direct + single-bounce specular wall reflections, `MATERIALS_5GHZ` penetration/reflection losses, Fresnel human-body shadowing, 30-subcarrier complex OFDM CFR, and 5 layouts (`LIVING_ROOM`, `SMART_OFFICE`, `INDUSTRIAL_BAY` train; `CONFERENCE_ROOM`, `CORRIDOR_LAB` held-out unseen).

### Documented Physical Assumptions & Approximations
| Mechanism | UAV Domain (28 GHz) | Indoor Domain (5 GHz) |
|---|---|---|
| Direct LoS + free-space path loss | Sionna RT (cached/async) & analytical 3D mesh geometric estimate | Exact Friis formula at 5.2 GHz |
| Specular wall/building reflections | Sionna RT (`max_depth=2`); geometric proxy in interactive fleet ticks | Single-bounce image-source method (4 room walls) |
| Diffuse scattering / refraction | **Disabled** (`diffuse_reflection=false`, `refraction=false`) | **Not modeled** (no 3D ceiling/floor scattering or diffraction) |
| Diffraction | `diffraction=true`, `edge_diffraction=false`, `diffraction_lit_region=true` (Sionna RT) | **Not modeled** |
| Antenna array / beamforming | 4×4 planar array (`iso` element), 16-beam codebook (8 az × 2 el) | 8-sector directional main-lobe proxy (`+6.5 dBi` main, `-8 dBi` side/back) |
| Mobility / Doppler | Dynamic 3D waypoints (`dt=0.25 s`), Sionna Doppler substeps (`5`) | Discrete-time waypoints (`dt=0.25 s`), multi-segment proximity Doppler phase perturbation |
| Noise & interference | `kTB + NF = -174 + 80 + 7 = -87.0 dBm`, `3 dB` impl. loss, configurable dropouts/clutter | Thermal noise floor + configurable `interference_dbm` (linear mW sum), packet drop, delay, phase jitter |
| Hardware measurements | **None (simulation-only)** | **None (simulation-only)** |

## 3. Changes Made
1. **Multi-segment Doppler (`indoor_wifi/physics_csi.py`)**: Updated Doppler phase perturbation to check the closest approach across **all** segments of every path (`direct` plus both incident and reflected segments on specular bounces).
2. **Configurable Co-Channel Interference & AP Tx-Power Offset (`indoor_wifi/physics_csi.py`)**: Added `effective_noise_floor_dbm()`, `interference_dbm`, and `tx_power_offset_db` to `evaluate_link_snr_db()` and `simulate_csi_frame()` with linear mW power combination.
3. **Horizon Propagation (`indoor_wifi/control.py`)**: Removed hardcoded `horizon_s=0.5` inside `optimize_indoor_candidates()`; added `horizon_s`, `interference_dbm`, `ap_tx_power_offsets_db`, and `ap_availability_override` arguments so candidate ranking and risk forecasting stay strictly synchronized.
4. **New Indoor Scenarios (`indoor_wifi/trajectories.py`)**: Added `DOOR_OBSTRUCTION` (paired with `generate_dynamic_obstacles_sequence()`), `AP_DEGRADATION` (paired with `generate_ap_schedule()`), and `DENSE_OCCUPANCY` (5 simultaneous crossing subjects).
5. **Process-Stable Determinism (`indoor_wifi/prediction.py`, `indoor_wifi/benchmark.py`)**: Replaced Python's salted `hash(...)` with `zlib.crc32(...)` so seeds reproduce identically across Python processes.
6. **Centralized Dual-Domain Scenario Catalogue (`simulation/scenario_catalogue.py`)**: Unified all `8` UAV (`D1–D8`) and `8` Indoor scenarios across `5` layouts into `PHASE_13_SCENARIO_CATALOGUE.json`.
7. **Physics-Invariant Test Suite (`tests/test_phase13_physics_fidelity.py`)**: Verified wavelength, thermal noise floor, Friis `20 log10(3)` scaling, material attenuation ordering, law of reflection (equal incidence/reflection angles), multi-segment Doppler sensitivity, SINR interference monotonicity, horizon propagation, and new scenarios.

## 4. Files Modified / Created
- Modified: `indoor_wifi/physics_csi.py`, `indoor_wifi/control.py`, `indoor_wifi/trajectories.py`, `indoor_wifi/prediction.py`, `indoor_wifi/benchmark.py`
- Created: `simulation/scenario_catalogue.py`, `PHASE_13_SCENARIO_CATALOGUE.json`, `tests/test_phase13_physics_fidelity.py`, `PHASE_13_SIMULATION_FIDELITY_REPORT.md`

## 5. Tests Executed & Results
- `python simulation/scenario_catalogue.py` — generated `PHASE_13_SCENARIO_CATALOGUE.json` (`8` UAV + `8` Indoor scenarios, `5` indoor layouts, `real_hardware=false`).
- `pytest -q tests/test_phase13_physics_fidelity.py tests/indoor_wifi/` — **12 passed, 0 failed** in `17.51 s`.

## 6. Scientific Evidence
- Verified 28 GHz wavelength (`10.71 mm`) and 100 MHz noise floor (`-87.0 dBm`) match `configs/default_config.json`.
- Verified 5.2 GHz Friis path-loss drop across `3×` distance equals `9.54 dB` (`±0.2 dB`), material ordering (`metal_rack > concrete > wood > drywall > glass`), and equal incidence/reflection angles on north-wall specular bounce.
- Verified moving subject near the second bounce segment changes unwrapped CFR phase (`not allclose`).
- Verified `interference_dbm = -75.0 dBm` reduces SNR by `> 5 dB` and equal noise+interference raises floor by `+3.01 dB`.

## 7. Known Limitations
- Interactive UAV fleet ticks use geometric 3D mesh visibility + analytical link budget (cached/async Sionna RT verification remains separate).
- Indoor 2D simulator omits 3D ceiling/floor reflections, diffraction, and pure device-free CSI-only localization (auxiliary ranging detections feed the EKF tracker).
- All outputs remain strictly software-simulated.

## 8. Remaining Work
- Phase 14: Re-evaluate indoor forecasting with the `snr_delta_1` leakage fix, add uncertainty intervals, calibration (Brier/ECE/reliability diagrams), and noise/shift robustness; audit UAV Phase 8.6 frozen model calibration.
- Phase 15: Paired benchmarking across adverse regimes + Holm-Bonferroni correction.

## 9. Verdict
**PASS**
