# Phase 8.0 — Sensing Validation Framework (`PHASE8_VALIDATION_PLAN.md`)

To prove genuine sensing performance (and avoid interpreting comm telemetry or oracle simulator tags as detections), Phase 8.1+ must pass quantitative metrics across five dimensions.

---

## 1. Detection Metrics (Frame-Level, Hungarian-Matched within Gating Radius $R_{\text{gate}} = 5.0\text{ m}$)
- **Probability of Detection ($P_d$):** $\frac{\text{TP}}{\text{TP} + \text{FN}}$ evaluated separately for `gt_los_visible == True` and `gt_los_visible == False` (NLoS/occluded).
- **Probability of False Alarm ($P_{\text{fa}}$):** Measured both per Range–Doppler cell on noise+clutter-only frames ($\frac{N_{\text{false cells}}}{N_{\text{total RD cells}}}$) and as false-alarms-per-frame ($\text{FAR} = \frac{\text{FP}}{N_{\text{frames}}}$).
- **Precision, Recall, F1-Score:** Standard frame-level detection F1 across target sizes (`uav-small-size` vs. `uav-large-size`).

## 2. Localization Metrics
- **Range RMSE:** $\sqrt{\frac{1}{N}\sum (\hat{R}_i - R_{\text{gt},i})^2}$ (benchmark against Cramér–Rao / bandwidth bin $\Delta R = 1.5\text{ m}$).
- **Angular RMSE (Azimuth $\phi$, Zenith $\theta$):** Evaluated separately for Bartlett vs. 2D MUSIC.
- **3D Position RMSE & Median Error:** $\sqrt{\|\hat{\mathbf{p}}_i - \mathbf{p}_{\text{gt},i}\|_2^2}$ and separate horizontal (X–Y) vs. vertical (Z) error.
- **Detection Coverage:** Spatial map of Munich showing `(x, y)` cells where `gNB_primary` monostatic detection achieves $P_d \ge 0.8$ vs. building shadow blind spots.

## 3. Velocity & Doppler Estimation Metrics
- **Doppler Frequency Error (Hz):** $|\hat{f}_{D,i} - f_{D,\text{gt},i}|$.
- **Radial Velocity RMSE (m/s):** From single-frame Doppler peak.
- **3D Tracked Velocity RMSE & Heading Error (deg):** From multi-frame EKF state $[\hat{v}_x, \hat{v}_y, \hat{v}_z]^T$ (proving that temporal tracking recovers full 3D velocity even though single-step radar only measures radial velocity).

## 4. Multi-Target Tracking Metrics (CLEAR MOT + Identity Metrics)
- **MOTA (Multiple Object Tracking Accuracy):** $1 - \frac{\sum_t (\text{FN}_t + \text{FP}_t + \text{IDSW}_t)}{\sum_t \text{GT}_t}$.
- **IDF1 (ID F1-Score):** Global optimal trajectory-to-track bipartite matching precision/recall (penalizes identity swaps during crossing trajectories).
- **Identity Switches ($\text{IDSW}$)** & **Track Fragmentation ($\text{FRAG}$):** Count of track breaks during occlusion or crossing.
- **Track Continuity:** Fraction of ground-truth lifetime covered by a consistently matched track ID.

## 5. Robustness Stress Matrix
All metrics must be stratified and reported across:
1. **SNR / Noise Sweep:** Thermal noise figure variations ($\text{NF} \in \{7, 12, 17\}\text{ dB}$) and SIC residual leakage levels ($\alpha_{\text{SIC}} \in \{-80, -60, -40\}\text{ dB}$).
2. **RCS Weak-Target Test:** `uav-small-size` (`-12.81 dBsm`) vs. `uav-large-size` (`-5.85 dBsm`).
3. **Target Density:** $1, 2, 3, 4$ simultaneous targets (including crossing and close-formation pairs).
4. **Kinematics:** Low speed (`3 m/s`), hover (`0 m/s` MTI stress), high speed (`20–25 m/s`), and LoS $\leftrightarrow$ NLoS building occlusion transitions.

**Acceptance Principle:** No metric may be reported without specifying its target class, LoS visibility condition, and clutter/noise assumptions.
