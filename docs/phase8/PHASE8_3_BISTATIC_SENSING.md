# Phase 8.3 — Bistatic Sensing Architecture & Sionna RT Verification

## 1. Dual-Node Geometry & Configuration
Phase 8.3 extends the validated Phase 8.1/8.2 monostatic sensing pipeline to a simultaneous dual-node ISAC topology anchored to the existing Munich scene (`configs/default_config.json`):

| Node Role | Identifier | World Position (m) | Array | Look-At Point (m) |
|---|---|---|---|---|
| Transmitter + Primary Mono RX | `gNB_primary` | `[8.5, 21.0, 27.0]` | 4x4 PlanarArray (28 GHz) | `[26.0, 75.0, 10.0]` |
| Backup Bistatic RX | `gNB_backup` | `[-45.0, 105.0, 28.0]` | 4x4 PlanarArray (28 GHz) | `[0.0, 60.0, 10.0]` |

Configuration is loaded deterministically via `sensing/bistatic/bistatic_config.py` (`load_bistatic_config`) so static waveform (`B = 100 MHz`, `N_sc = 416`, `df = 240 kHz`, `N_p = 256`, `PRI = 60 us`) and gNB parameters remain synchronized with `simulation/simulation_config.py`.

## 2. Physical Bistatic Equations & Sign Conventions
Monostatic round-trip formulas (`R = c * tau / 2`) are invalid for spatially separated TX/RX pairs. `sensing/bistatic/bistatic_geometry.py` implements exact bistatic delay, Doppler, ray-ellipsoid localization, and analytical measurement Jacobians:

- **Bistatic Path-Length Sum & Delay (`compute_bistatic_path_length_and_delay`)**:
  $$L_{\text{bi}}(\mathbf{p}) = \|\mathbf{p} - \mathbf{p}_{\text{tx}}\|_2 + \|\mathbf{p} - \mathbf{p}_{\text{rx}}\|_2, \qquad \tau_{\text{bi}} = \frac{L_{\text{bi}}}{c}$$
- **Bistatic Range-Rate & Doppler (`compute_bistatic_doppler`)**:
  With unit vectors pointing from the respective gNBs toward the target,
  $$\hat{\mathbf{u}}_{\text{tx}} = \frac{\mathbf{p} - \mathbf{p}_{\text{tx}}}{\|\mathbf{p} - \mathbf{p}_{\text{tx}}\|_2}, \qquad \hat{\mathbf{u}}_{\text{rx}} = \frac{\mathbf{p} - \mathbf{p}_{\text{rx}}}{\|\mathbf{p} - \mathbf{p}_{\text{rx}}\|_2},$$
  $$v_{\text{bi}} = \mathbf{v} \cdot (\hat{\mathbf{u}}_{\text{tx}} + \hat{\mathbf{u}}_{\text{rx}}), \qquad f_{d,\text{bi}} = -\frac{f_c}{c}\,v_{\text{bi}}$$
- **Ray-Ellipsoid 3D Inversion (`invert_bistatic_ray_ellipsoid`)**:
  Using baseline vector $\mathbf{b} = \mathbf{p}_{\text{tx}} - \mathbf{p}_{\text{rx}}$ and RX arrival ray $\hat{\mathbf{u}}_{\text{rx}}(\theta_{\text{rx}}, \phi_{\text{rx}})$:
  $$R_{\text{rx}} = \frac{L_{\text{bi}}^2 - \|\mathbf{b}\|_2^2}{2\,(L_{\text{bi}} - \mathbf{b}\cdot \hat{\mathbf{u}}_{\text{rx}})}, \qquad \mathbf{p}_{\text{est}} = \mathbf{p}_{\text{rx}} + R_{\text{rx}}\,\hat{\mathbf{u}}_{\text{rx}}$$

## 3. Single-Pass Sionna RT 2.2.1 Dual-Node Simulation
`DualNodeIsacSimulator` (`sensing/bistatic/bistatic_simulator.py`) loads the Munich scene once per run (`scene_loads_count == 1`), adds `gNB_primary_tx`, `gNB_primary_mono_rx`, and `gNB_backup_bi_rx`, caches static clutter for both receivers (`PathSolver(max_depth=1)`), and executes `RCSSolver(max_depth=2)` once per frame across both receivers (`paths.valid.shape == (2, 1, P)`).

For every trajectory frame, `check_dual_leg_visibility` independently evaluates geometric LoS along both TX-to-target and target-to-backup-RX legs without revealing visibility flags to the DSP or tracking pipelines.

## 4. Bistatic DSP & NLoS Specular Bounce Behavior
`BistaticDspPipeline` (`sensing/bistatic/bistatic_dsp.py`) feeds bistatic CIRs through the Phase 8.2 OFDM cube synthesizer (`sic_attenuation_db=0.0` because `gNB_backup` is physically separated by `99.6 m`), MTI mean subtraction, Range-Doppler FFT, OS-CFAR (`min_range_m=55 m` covering `L_bi >= 110 m`), and a `gNB_backup`-oriented `ArrayAoaEstimator` (`phi in [-140, 40] deg`, `theta in [65, 145] deg`).

When the primary monostatic link is occluded behind Neues Rathaus (`x < -10 m`) with `max_depth=2`, `gNB_backup` can still capture a specular building-bounce echo (`interactions = [1, 16]` or `[16, 1]`). Such NLoS paths carry positive excess path length (for example `+32 m`), which invalidates direct ellipsoid range inversion; Section 2 of `PHASE8_3_SENSOR_FUSION.md` documents how AoA-only gating prevents range-bias divergence during such echoes.
