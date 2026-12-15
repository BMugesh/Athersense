# Phase 8.2 — OFDM Radar Signal Processing (`PHASE8_2_SIGNAL_PROCESSING.md`)

## 1. Signal Model & Physical Calibration
Implemented in `sensing/dsp/waveform_generator.py` and `sensing/dsp/received_signal_model.py`:
- **OFDM Waveform:** $f_c = 28\text{ GHz}$, $B = 100\text{ MHz}$, $\Delta f = 240\text{ kHz}$, $N_{\text{sc}} = 416$ (occupied $B_{\text{occ}} = 99.84\text{ MHz}$), $M = 256$ pulses, $\text{PRI} = 60\;\mu\text{s}$ ($\text{CPI} = 15.36\text{ ms}$). Unit-power QPSK symbols $X[k, m]$.
- **Theoretical Ambiguities & Resolutions:** $\Delta R = 1.499\text{ m}$, $R_{\max} = 624.57\text{ m}$, $\Delta v = 0.3485\text{ m/s}$, $v_{\max} = \pm 44.61\text{ m/s}$.
- **Physical Amplitude & Thermal Noise Calibration:**
  $$P_{\text{tx}} = 30\text{ dBm} = 1.0\text{ W}, \quad P_{\text{tx,RE}} = \frac{P_{\text{tx}}}{N_{\text{sc}}}, \quad \sigma_{n,\text{RE}}^2 = k_B T \Delta f F L_{\text{impl}}$$
  with $k_B T = -174\text{ dBm/Hz}$, $\Delta f = 240\text{ kHz}$, $\text{NF} = 7\text{ dB}$, $L_{\text{impl}} = 3\text{ dB}$. Verified empirical-to-theoretical noise variance ratio = **`1.000`** (`0.98–1.02`).
- **Static Clutter & Self-Interference:** Cached `PathSolver` outputs (`tau = 6.67 ns` near-field leak at `-43.3 dB` and `519.5 ns` building bounce at `-87.4 dB`) are added with configurable `sic_attenuation_db` (nominal `90 dB`) and `clutter_gain_db`.

## 2. Range-Doppler Processing & Clutter Suppression
Implemented in `sensing/dsp/range_doppler_processor.py` and `sensing/dsp/clutter_suppression.py`:
- **2D Hann-Windowed FFT (`range_oversample=2`, `doppler_oversample=2`):** Coherent sum-normalized Hann windows preserve physical unit amplitudes.
- **Gate 2 Synthetic Verification:**
  - `(60.0 m, +750.0 Hz)` $\to$ `(60.05 m, +748.7 Hz)`
  - `(85.0 m, -1200.0 Hz)` $\to$ `(84.83 m, -1204.4 Hz)`
  - `(45.0 m, 0.0 Hz)` $\to$ `(45.04 m, 0.0 Hz)`
- **Clutter Suppression Impact on Hovering Drone (`p8_traj_04_hovering_drone`):**
  - `none`: $P_d = 1.000$, **$\text{FAR} = 12.76\text{ /frame}$** (static clutter overwhelms detector).
  - `mti_mean_sub`: $\text{FAR} = 2.86\text{ /frame}$, **$P_d = 0.476$** (zero-Doppler notch attenuates stationary hover).
  - `empty_scene_subtraction`: **$P_d = 1.000$**, $\text{FAR} = 2.57\text{ /frame}$ (preserves zero-Doppler hover when static reference is available).

![Range-Doppler Heatmaps](../../simulation/outputs/phase8_2/01_range_doppler_heatmaps.png)
