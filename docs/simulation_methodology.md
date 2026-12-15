# Simulation Methodology

## 1. Environment and Radio Configuration

- **Scene**: Built-in NVIDIA Sionna RT `munich` urban environment (`merge_shapes=False` to preserve individual building geometry and object bounds).
- **Carrier Frequency**: 28 GHz, 100 MHz bandwidth, 64 OFDM subcarriers.
- **Base Stations**:
  - `gNB_primary`: `[8.5, 21.0, 27.0]`, 30 dBm TX power, `4x4` `PlanarArray` (`0.5` wavelength spacing, isotropic elements, vertical polarization), aimed toward `[26.0, 75.0, 10.0]`.
  - `gNB_backup`: `[-45.0, 105.0, 28.0]`, 28 dBm TX power, `4x4` `PlanarArray`, aimed toward `[0.0, 60.0, 10.0]`.
- **Drone Receiver**: `1x1` isotropic vertically polarized antenna with instantaneous 3D velocity vector updated at each trajectory sample.

## 2. Phase 2 Discrepancy Resolution (`UE_0032`)

In historical Phase 2 experiments (`datasets/multiposition_channel_dataset_diffraction.csv`), `UE_0032` at `[-11.5, 61.0, 1.5]` exhibited `los_detected = False` while its diffraction-enabled `first_arrival_ns` (`171.730 ns`) closely matched the geometric direct-path delay (`171.721 ns`).

Independent verification (`simulation/resolve_phase2_discrepancies.py`) established:
1. A direct Mitsuba ray from `gNB_primary` to `UE_0032` intersects `Neues_Rathaus-itu_marble` at `t = 42.11 m` (total direct distance `51.48 m`). Thus `los_detected = False` is physically valid.
2. A building edge at `[-7.776, 54.009, 6.016]` lies only `~0.33 m` from the ray-obstruction point, producing a first-order diffraction path (`InteractionType.DIFFRACTION = 8`) with total path length `51.483 m` (`+2.79 mm` / `+0.0093 ns` over direct LoS).
3. Therefore, arrival-delay proximity cannot be used as an LoS test. Dynamic simulation executes a dedicated LoS pass (`max_depth=0, diffraction=False`) separately from the multipath + diffraction pass (`max_depth=2, specular_reflection=True, diffraction=True`).
4. Additionally, `simulation/inspect_nlos_paths.py` previously used legacy code `3` for diffraction instead of Sionna RT 2.2.1's `InteractionType` bitmask (`SPECULAR=1`, `DIFFUSE=2`, `REFRACTION=4`, `DIFFRACTION=8`).

## 3. Geometry-Based Recomputation vs. Doppler Channel Evolution

Sionna RT supports continuous-time Doppler phase rotation via `Paths.cir(sampling_frequency=..., num_time_steps=...)`, evolving path coefficients as $a_p(t) = a_p(0) e^{j 2\pi \nu_p t}$. However, this approximation keeps path delays, path amplitudes, and building visibility fixed to the anchor position.

To maintain physical accuracy across building-corner blockages and urban transitions:
- **Macro trajectory steps (`dt = 0.25 s`)**: Full Sionna RT ray tracing is recomputed at every trajectory position.
- **Short coherent sub-intervals**: `simulation/doppler_analyzer.py` explicitly benchmarks Doppler-only extrapolation against geometry-recomputed Sionna RT channels across both quasi-stationary LoS and shadow-boundary transition regimes.

## 4. Link-Budget Abstraction and Labels

Raw Sionna channel coefficients are dimensionless transfer ratios, not calibrated dBm field measurements. To derive operational link metrics reproducibly:
- Wideband mean CFR gain is mapped via configurable link-budget parameters (`configs/default_config.json`):
  $$\text{SNR}_{\text{proxy}}(\text{dB}) = P_{\text{tx}} + 10\log_{10}(\bar{G}_{\text{CFR}}) + G_{\text{rx}} - L_{\text{impl}} - N_0$$
  where $N_0 = -174 + 10\log_{10}(B) + \text{NF}$.
- `multipath_detected = False` preserves channel metrics as `NaN` (`data_validity = "NO_DETECTED_PATH"`) rather than fabricating zeros.
- `outage_label = 1` iff `not multipath_detected` or `snr_proxy_db < 0 dB` (distinct from NLoS).
- `degradation_label = 1` iff `outage_label == 1`, `snr_proxy_db < 10 dB`, `rms_delay_spread_ns > 200 ns`, or rapid NLoS SNR drop $\ge 6$ dB.
