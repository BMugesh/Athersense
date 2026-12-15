# Phase 8.0 — Sionna RT 2.2.1 Sensing Feasibility Assessment (`PHASE8_SIONNA_RT_FEASIBILITY.md`)

**Verified Environment:** `sionna-rt==2.2.1`, `mitsuba==3.9.1`, `drjit==1.5.0`, Python `3.11.18`, Conda `aethersense-rt`, Windows 11, NVIDIA RTX 4050 Laptop GPU (`6141 MiB` VRAM).  
**Verification Method:** Direct source inspection of `sionna.rt.rcs` & `sionna.rt.path_solvers` plus live in-memory GPU execution probes in the Munich scene (`rt.scene.munich`, `28 GHz`).

---

## 1. Key Discovery: Native `sionna.rt.rcs` Module in Sionna RT 2.2.1

Inspection of the installed `sionna.rt` 2.2.1 package reveals that Sionna RT includes a dedicated Radar Cross-Section (RCS) and sensing subsystem (`sionna.rt.rcs`) alongside `PathSolver`:

| Component | Verified API / Behavior in `sionna-rt==2.2.1` |
| :--- | :--- |
| **`SensingTarget` & `ConstantRCSSensingTarget`** | Subclasses `SceneObject`; supports `position`, `orientation`, `velocity`, custom mesh or cuboid dimensions, and constant bistatic RCS $\sigma$ ($\text{m}^2$) + cross-polarization ratio `xpr_db`. |
| **`TR38901SensingTarget`** | Built-in 3GPP TR 38.901 ISAC target models (`sionna.rt.rcs.tr38901.OBJECT_TYPES`): `'uav-small-size'` (`model_type=1`, $\sigma_m = -12.81\text{ dBsm}$, $\sigma_s = 3.74\text{ dB}$, $0.3\times 0.4\times 0.2\text{ m}$), `'uav-large-size'` (`model_type=2`, $\sigma_m = -5.85\text{ dBsm}$, 6 directional lobes, $1.6\times 1.5\times 0.7\text{ m}$), plus `'human'`, `'vehicle-*'`, `'agv-*'`. |
| **`RCSSolver`** | Computes $\text{TX} \to \dots \to \text{SP} \to \dots \to \text{RX}$ paths through target scattering points (`SP`). Supports LoS, specular reflection, refraction, `synthetic_array=True`, and rigid-body `velocity` Doppler shifts. Requires `max_depth >= 1` (`max_depth=0` raises `ValueError`). |
| **`PathSolver` Interaction** | `PathSolver` computes non-target paths ($\text{TX} \to \text{buildings/LoS} \to \text{RX}$). Sensing targets act as **absorbers** in `PathSolver` (they block/shadow communication paths, **but `PathSolver` does NOT compute target reflections**). |
| **`Paths.concat`** | Verified present (`rt.Paths.concat`); combines `PathSolver` clutter/comm paths with `RCSSolver` target paths. |

---

## 2. Feasibility Probe Results (Live RTX 4050 Verification)

An in-memory test placed two `TR38901SensingTarget` drones (`uav1` `'uav-small-size'` at `[24, 75, 10]` with $\mathbf{v}=[6,-2,0]$, `uav2` `'uav-large-size'` at `[-10, 82, 14]` with $\mathbf{v}=[-4,5,0]$) in Munich (`28 GHz`, $4\times 4$ `PlanarArray` TX/RX) with a co-located monostatic receiver `gNB_mono_rx` at `[8.5, 21.0, 27.0]` and a bistatic receiver `gNB_bi_rx` at `[-45.0, 105.0, 28.0]`:

1. **Target Reflection & Separation:**
   - `RCSSolver(max_depth=1)` returned `2` valid target echoes per receiver (`p_rcs.valid.shape == (2, 1, 2)`).
   - `p_rcs.interactions` = `[[16, 16]]` (`InteractionType.SENSING == 16`).
   - `p_rcs.objects` = `[[0, 1]]` cleanly indexes `uav1` (`0`) and `uav2` (`1`).
   - **Important:** `p_rcs.objects` is ground-truth simulator metadata; the sensing signal-processing pipeline **must NOT read `p_rcs.objects` or `p_rcs.tau`/`doppler` directly as detections**. It must extract targets from noisy synthesized CFR/OFDM signals.
2. **Physical Accuracy of Delay, Doppler & AoA:**
   - `uav1` ($d = 58.70\text{ m}$): `RCSSolver` gave $\tau = 391.58\text{ ns}$ ($2d/c = 391.58\text{ ns}$) and $f_D = +47.74\text{ Hz}$ ($-2 f_c v_r / c = +47.71\text{ Hz}$).
   - `uav2` ($d = 65.06\text{ m}$): `RCSSolver` gave $\tau = 434.01\text{ ns}$ and $f_D = -1088.23\text{ Hz}$.
   - Arrival angles `theta_r`, `phi_r` and antenna-resolved `cfr` of shape `(2, 16, 1, 16, 16, 64)` were produced directly with `synthetic_array=True`.
3. **In-Place Motion & Runtime:**
   - First `RCSSolver` call (JIT compile): `3.37 s`; warm call after updating `uav1.position` and `uav1.velocity` in-place (without reloading Munich): **`2.21 s`**; background `PathSolver` clutter pass: **`4.47 s`**.
4. **Echo Power & Link Budget Reality Check:**
   - Measured monostatic element-level CFR mean gain for the two UAVs was `9.21e-16` (`-150.4 dB`).
   - At $P_{\text{tx}} = 30\text{ dBm}$, received single-element power is `-120.4 dBm`, which is **`-33.4 dB` below** the `100 MHz` thermal noise floor (`-87 dBm`).
   - **Implication:** Coherent TX/RX beamforming ($+24.1\text{ dB}$ for $4\times 4$ TX + $4\times 4$ RX) **plus** 2D OFDM Range-Doppler coherent integration (e.g., $N_{\text{sc}} = 256 \implies +24.1\text{ dB}$, $M = 64$ symbols $\implies +18.1\text{ dB}$) yields **`+66.3 dB` total processing gain**, lifting the post-processed echo SNR to **`~+32.9 dB`** for detectable range-Doppler peaks.
5. **Clutter & Self-Interference:**
   - `PathSolver` on the co-located monostatic pair returned `2` static paths (`tau = 6.67 ns` near-field/ground bounce and `519.50 ns` building clutter), both with `doppler = 0.0 Hz`. Thus, background clutter + TX-RX leakage can be physically simulated via `PathSolver` and suppressed via zero-Doppler MTI/clutter cancellation!

---

## 3. Critical Technical Distinction: Existing Comm CIR vs. Sensing Simulation

| Question | Verified Engineering Answer |
| :--- | :--- |
| **Can existing Phase 3/7 communication CIR be reused for sensing?** | **No.** Existing Phase 3/7 CIRs (`PathSolver` with `Transmitter` at gNB and `Receiver` on the drone UE) model **one-way downlink communication** to a cooperative receiver. They contain **zero** `TR38901SensingTarget` objects, **zero** RCS scattering events (`InteractionType.SENSING`), and cannot represent passive target detection or multi-target radar echoes. |
| **Is a separate sensing waveform / signal model needed?** | **Yes.** `RCSSolver.cfr()` provides noise-free, unit-amplitude complex channel frequency responses across subcarriers and fast-time/slow-time Doppler steps. To constitute genuine radar/ISAC sensing rather than oracle metadata lookup, AetherSense must synthesize a noisy OFDM sensing resource grid $Y[k, m, n_{\text{rx}}] = H_{\text{echo}} X[k, m] + H_{\text{clutter}} X[k, m] + W[k, m, n_{\text{rx}}]$, perform clutter removal, 2D Range-Doppler FFT, spatial AoA beamforming, and CFAR detection. |
| **What does Sionna RT NOT model natively?** | (1) Propeller micro-Doppler (only rigid-body translation `velocity` is modeled); (2) finite ADC saturation / realistic hardware phase noise / analog self-interference leakage (must be parameterized analytically in the signal model); (3) diffraction around sensing targets in `RCSSolver` (`RCSSolver` explicitly excludes `diffraction` and `diffuse_reflection`). |
| **Bandwidth & Subcarrier Constraint in Existing Config** | Existing `default_config.json` uses $B = 100\text{ MHz}$ ($\Delta R = c/(2B) = 1.5\text{ m}$) and $N_{\text{sc}} = 64$ ($\Delta f = 1.5625\text{ MHz} \implies R_{\max} = c/(2\Delta f) = 96\text{ m}$). Because Munich trajectories reach $\sim 140\text{ m}$, `64` subcarriers cause **range aliasing** beyond `96 m`. Sensing requires $N_{\text{sc}} \ge 256$ ($\Delta f = 390.625\text{ kHz} \implies R_{\max} = 384\text{ m}$) or 5G NR FR2 $\Delta f = 120\text{ kHz}$ ($R_{\max} = 1250\text{ m}$). |
