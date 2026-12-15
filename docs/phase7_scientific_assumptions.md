# AetherSense Phase 7 — Scientific Assumptions & Definitions

This document records the exact physical, mathematical, and operational assumptions verified in the AetherSense codebase.

## 1. Propagation Simulation (Sionna RT 2.2.1)
- **Scene:** Built-in `rt.scene.munich` at $f_c = 28\text{ GHz}$, bandwidth $B = 100\text{ MHz}$, $N_{\text{sc}} = 64$ subcarriers ($\Delta f = 1.5625\text{ MHz}$).
- **Base Stations:**
  - `gNB_primary`: $[8.5, 21.0, 27.0]\text{ m}$, $P_{\text{tx}} = 30\text{ dBm}$, $4\times 4$ planar array (`iso`, `V` polarization).
  - `gNB_backup`: $[-45.0, 105.0, 28.0]\text{ m}$, $P_{\text{tx}} = 28\text{ dBm}$, $4\times 4$ planar array (`iso`, `V` polarization).
- **Receiver:** Single isotropic element (`1x1`, `iso`, `V` polarization) on the drone.
- **Ray Tracing:** `max_depth = 2`, `samples_per_src = 10000`, `los = True`, `specular_reflection = True`, `diffraction = True`, `diffuse_reflection = False`, `refraction = False`, `edge_diffraction = False`, `synthetic_array = True`.
- **Doppler vs. Geometry:** Continuous-time Doppler extrapolation in Sionna RT keeps path visibility, delays, and amplitudes fixed from the anchor step; therefore, dynamic trajectories recompute full geometry at every sample $\Delta t$.

## 2. Link-Budget & Throughput Proxies
- **Noise Floor:**
  $$N_0 = -174 + 10\log_{10}(B) + \text{NF} = -174 + 80 + 7 = -87\text{ dBm}$$
- **SNR Proxy (from wideband mean CFR gain $\bar{G}_{\text{CFR}}$):**
  $$P_{\text{rx}} = P_{\text{tx}} + 10\log_{10}(\bar{G}_{\text{CFR}}) + G_{\text{rx}} - L_{\text{impl}}, \quad \text{SNR} = P_{\text{rx}} - N_0$$
  where $G_{\text{rx}} = 0\text{ dBi}$ and $L_{\text{impl}} = 3\text{ dB}$.
- **Link Quality Proxy:** $\text{LQ} = \text{clip}((\text{SNR} + 5) / 40, 0, 1) \in [0, 1]$.
- **Throughput Proxy:**
  $$R = \begin{cases} 0 & \text{if } \text{SNR} < 0\text{ dB or non-finite} \\ B \cdot \min\left(6.0,\; 0.75 \log_2(1 + 10^{\text{SNR}/10})\right) \times 10^{-6}\text{ Mbps} & \text{otherwise} \end{cases}$$
- **Note:** These are reproducible link-budget abstractions over dimensionless Sionna RT voltage transfer ratios, not calibrated over-the-air field measurements.

## 3. Operational Labels (Isotropic Element 0)
- `outage_label = 1` iff $\text{SNR} < 0.0\text{ dB}$ or non-finite.
- `degradation_label = 1` iff `outage_label == 1`, OR $\text{SNR} < 10.0\text{ dB}$, OR $\tau_{\text{rms}} > 200.0\text{ ns}$, OR ($\Delta\text{SNR}_{\text{drop}} \ge 6.0\text{ dB}$ and `los_available == False`).
- **Important:** Labels reflect the *isotropic* channel, while the Phase 5/7 controllers steer a *16-beam* ($4\times 4$) codebook (`beam_snrs_db`), which provides up to $\sim 12\text{ dBi}$ array gain.

## 4. Beam Codebook & Control Assumptions
- **Codebook:** $8$ azimuth angles spanning $[-70^\circ, +70^\circ]$ $\times$ $2$ zenith angles $[84^\circ, 96^\circ]$ ($16$ unit-norm steering vectors aligned with Sionna's `PlanarArray` element coordinates).
- **Beam Evaluation:** Computed directly from antenna-resolved Sionna CFR $H(f) \in \mathbb{C}^{16 \times 64}$ via $\frac{1}{N_{\text{sc}}}\sum_f |\mathbf{w}_b^H \mathbf{h}(f)|^2$.
- **Handover Constraints:** `min_dwell_steps = 2`, `cooldown_steps = 3`, `hysteresis_db = 2.0`, `beam_switch_cost_db = 1.5`, `gnb_switch_cost_db = 4.0`.
- **Limitation:** Standard evaluation measures raw Sionna beam SNR at $t+1$ after a decision at $t$ without deducting handover interruption time; Phase 7 adds explicit handover-cost sensitivity testing.
