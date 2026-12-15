# Phase 8.0 — Sensing Signal-Processing Pipeline Design (`PHASE8_SIGNAL_PROCESSING_DESIGN.md`)

## 1. Waveform Selection: OFDM vs. FMCW

| Aspect | OFDM Sensing (5G NR FR2 Aligned) | FMCW Radar |
| :--- | :--- | :--- |
| **ISAC Reuse** | **True ISAC:** Same waveform carries 28 GHz communication data and pilot subcarriers; maps directly onto Sionna RT `Paths.cfr(frequencies=...)`. | Dedicated radar waveform; incompatible with standard 5G/6G communication subcarrier grids. |
| **Range–Doppler Decoupling** | Subcarrier FFT/IFFT and slow-time Doppler FFT are naturally orthogonal across frequency and symbol indices. | Range-Doppler coupling occurs on triangular/sawtooth chirps unless stretch processing is modeled separately. |
| **Selected Waveform** | **OFDM ISAC Waveform** ($f_c = 28\text{ GHz}$, $B = 100\text{ MHz}$ default or $200\text{ MHz}$ high-res, $\Delta f = 240\text{ kHz}$, $N_{\text{sc}} = 416$, $T_{\text{PRI}} = 60\;\mu\text{s}$, $M = 256$ slow-time symbols). | Rejected for primary pipeline (can be added later as an optional comparative baseline). |

### Physical Resolution Budget (at $f_c = 28\text{ GHz}$, $B = 100\text{ MHz}$, $\Delta f = 240\text{ kHz}$, $N_{\text{sc}} = 416$, $T_{\text{PRI}} = 60\;\mu\text{s}$, $M = 256$)
- **Range Resolution:** $\Delta R = \frac{c}{2B} = 1.50\text{ m}$ ($0.75\text{ m}$ at $200\text{ MHz}$).
- **Unambiguous Range:** $R_{\max} = \frac{c}{2\Delta f} = 625\text{ m}$ (eliminates the $96\text{ m}$ aliasing of the Phase 3–7 `64`-subcarrier comm grid).
- **Velocity Resolution:** $\Delta v = \frac{\lambda}{2 M T_{\text{PRI}}} \approx 0.35\text{ m/s}$ ($\text{CPI} = 15.36\text{ ms}$, range migration $< 0.3\text{ m}$ at $20\text{ m/s}$).
- **Unambiguous Radial Velocity:** $v_{\max} = \pm \frac{\lambda}{4 T_{\text{PRI}}} \approx \pm 44.6\text{ m/s}$.
- **Coherent Processing Gain:** $10\log_{10}(N_{\text{sc}} M \cdot 16_{\text{TX}} \cdot 16_{\text{RX}}) = 26.2 + 24.1 + 24.1 \approx +74.4\text{ dB}$, lifting a `-12.8 dBsm` small UAV at `60–100 m` from $\sim -35\text{ dB}$ raw element SNR to $> +30\text{ dB}$ post-integration SNR.

---

## 2. End-to-End Signal-Processing Pipeline

```mermaid
flowchart LR
    W["1. OFDM Grid\nX[k,m]"] --> P["2. Sionna RT\nRCSSolver + PathSolver"]
    P --> R["3. Noisy RX Cube\nY[k,m,n_rx]"]
    R --> C["4. Clutter & SIC\nZero-Doppler MTI"]
    C --> RD["5. 2D Range-Doppler\nHann + 2D FFT"]
    RD --> CFAR["6. 2D CA/OS-CFAR\nDetection & Clustering"]
    CFAR --> AOA["7. Spatial AoA\nBartlett / 2D MUSIC"]
    AOA --> LOC["8. Polar-to-3D\n(R, theta, phi) -> (x,y,z)"]
    LOC --> TRK["9. Multi-Target\nGNN + 6-State EKF"]
    TRK --> AI["10. Trajectory AI\n& Comm Sharing"]
```

### Stage-by-Stage Specification

| Stage | Input | Processing Method | Output | Dependencies | Validation Method |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **1. Waveform & TX Beam** | `SensingConfig`, active TX weight $\mathbf{w}_{\text{tx}}$ | Unit-power QPSK/Zadoff-Chu pilot grid $X[k,m]$; TX beam steering | $X \in \mathbb{C}^{N_{\text{sc}} \times M}$, $\mathbf{w}_{\text{tx}} \in \mathbb{C}^{16}$ | `numpy`, `BeamCodebook` | Verify unit power and zero-autocorrelation sidelobes |
| **2. Channel & Echo Synthesis** | Scene, target poses, clutter `PathSolver`, `RCSSolver` | Evaluate $H_{\text{target}}[k, m, n_{\text{rx}}]$ + static clutter $H_{\text{clutter}}[k, n_{\text{rx}}]$ via `cfr()` | Clean multi-antenna echo + clutter CFR | `sionna.rt.rcs`, `PathSolver` | Verify $\tau = 2R/c$ and $f_D = -2f_c v_r / c$ against target pose |
| **3. Thermal Noise & SIC Residual** | Clean CFR, $P_{\text{tx}}$, $N_0 = -87\text{ dBm}$, SIC factor | Element-level reception: $Y = \sqrt{P_{\text{tx}}}(H_{\text{target}} + \alpha_{\text{SIC}} H_{\text{clutter}}) X + W$, $W \sim \mathcal{CN}(0, \sigma_n^2)$ | Noisy 3D data cube $Y \in \mathbb{C}^{N_{\text{sc}} \times M \times 16}$ | `numpy` | Check empirical noise variance $\approx N_0$ |
| **4. Reciprocal Filtering & Clutter Suppression** | $Y[k, m, n_{\text{rx}}]$, known $X[k, m]$ | Element-wise division $Z = Y / X$ (zero-forcing channel estimate) + slow-time mean subtraction / MTI notch at $f_D \approx 0$ | Clutter-suppressed channel tensor $Z \in \mathbb{C}^{N_{\text{sc}} \times M \times 16}$ | `numpy` | Verify $> 30\text{ dB}$ suppression of static building clutter ($f_D = 0$) |
| **5. Range–Doppler Processing** | $Z[k, m, n_{\text{rx}}]$ | Apply 2D Hann window; `IFFT` across $N_{\text{sc}}$ (zero-padded $4\times$ for sub-bin parabolic interpolation) and `FFT` across $M$; beamform/non-coherent combine across RX antennas | 2D Range–Doppler power map $P_{\text{RD}}[r, d]$ and complex antenna vector $\mathbf{z}_{r,d} \in \mathbb{C}^{16}$ | `numpy.fft` / `scipy` | Verify peak range/Doppler error $< 0.5\Delta R, 0.5\Delta v$ |
| **6. Target Detection** | $P_{\text{RD}}[r, d]$ | **2D OS-CFAR** (Ordered-Statistic CFAR, robust to closely spaced multi-drone masking; CA-CFAR as baseline) + 8-connected peak clustering | Detections $\{(r_i, d_i, \text{SNR}_i, \mathbf{z}_i)\}$ | `scipy.ndimage` | Measure empirical $P_{\text{fa}}$ on noise-only frames vs. nominal $10^{-5}$ |
| **7. Angle Estimation (AoA)** | $\mathbf{z}_i \in \mathbb{C}^{16}$, array geometry | **Bartlett 2D beamscan** baseline; **2D MUSIC / Root-MUSIC** on single-snapshot or sub-aperture smoothed covariance for higher angular accuracy | $(\hat{\theta}_i, \hat{\phi}_i)$ in world frame | `BeamCodebook` / `scipy.linalg` | Verify angular RMSE $< 5^\circ$ at $\text{SNR} \ge 15\text{ dB}$ |
| **8. Position & Velocity Inversion** | $(\hat{R}_i, \hat{v}_{r,i}, \hat{\theta}_i, \hat{\phi}_i)$, $\mathbf{p}_{\text{rx}}$ | $\hat{\mathbf{p}}_i = \mathbf{p}_{\text{rx}} + \hat{R}_i [\sin\hat{\theta}_i\cos\hat{\phi}_i, \sin\hat{\theta}_i\sin\hat{\phi}_i, \cos\hat{\theta}_i]^T$ | 3D Cartesian point cloud + radial velocity | `numpy` | Check 3D localization RMSE vs. ground truth |
| **9. Multi-Target Tracking** | Time-stamped detections at $t_k$ | Global Nearest Neighbor (GNN / `scipy.optimize.linear_sum_assignment` Hungarian) with Mahalanobis gating + **6-State EKF** $\mathbf{x}=[x,y,z,v_x,v_y,v_z]^T$ + M/N track confirmation/deletion | Confirmed track IDs, smoothed $\hat{\mathbf{p}}, \hat{\mathbf{v}}$, covariances $P_k$ | `scipy.optimize` | Track MOTA, IDF1, ID switches, velocity RMSE |
| **10. AI Prediction & Comm Handoff** | Track histories $\hat{\mathbf{x}}_{k-H+1:k}$ | Trajectory forecasting + predicted blockage/trajectory advisory | Future track states $\hat{\mathbf{x}}_{k+\Delta}$, risk flags | `PyTorch`, `PredictiveController`, `agents` | Compare displacement error vs. Constant-Velocity KF |

---

## 3. Critical Signal-Processing Caveats Documented for Phase 8.1
1. **Tangential Velocity Blindness in Single-Step Measurement:** Monostatic Doppler measures only radial velocity $v_r$. Full 3D velocity $(v_x, v_y, v_z)$ is recovered **only across consecutive frames** via the EKF state transition model!
2. **Stationary Hovering Targets:** When a target hovers ($v_r \approx 0\text{ Hz}$), aggressive zero-Doppler clutter cancellation can attenuate the target echo. Phase 8.1 must preserve an empty-scene background subtraction option (or narrow notch) alongside MTI and evaluate hover detection degradation explicitly.
3. **RX Spatial Snapshot Rank:** A single `(r, d)` cell provides 1 spatial snapshot $\mathbf{z}_i \in \mathbb{C}^{16}$. Standard MUSIC requires forward-backward spatial smoothing on the $4\times 4$ UPA (e.g., $2\times 2$ or $3\times 3$ sub-arrays) to restore covariance rank; Bartlett beamscan works on rank-1 snapshots directly and should be implemented first as the baseline before MUSIC.
