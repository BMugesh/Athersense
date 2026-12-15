# Phase 8.0 — Consolidated Engineering Assessment (`PHASE8_FINAL_ASSESSMENT.md`)

## 1. Executive Technical Verdict
**Is AetherSense ready to proceed to Phase 8.1?**  
**Yes — with a clearly scoped, physically grounded engineering plan.** Direct inspection of the `aethersense-rt` environment confirmed that **Sionna RT 2.2.1 natively includes `sionna.rt.rcs` (`TR38901SensingTarget`, `ConstantRCSSensingTarget`, `RCSSolver`)**, including 3GPP TR 38.901 UAV RCS models (`'uav-small-size'` and `'uav-large-size'`), rigid-body velocity Doppler, and antenna-resolved `cfr()` outputs.

## 2. Summary of Key Decisions
1. **Do NOT Repurpose Comm CIR:** Existing Phase 3/7 comm CIRs lack target RCS scattering (`InteractionType.SENSING`). Sensing requires `RCSSolver` (targets) + `PathSolver` (static building clutter) + an explicit noisy OFDM Range-Doppler signal model.
2. **Primary Architecture:** **Monostatic Sensing at `gNB_primary`** (`[8.5, 21, 27]`, $4\times 4$ `PlanarArray`) for Phase 8.1–8.2, using data structures compatible with **bistatic `gNB_backup` fusion** in Phase 8.3 to overcome Neues Rathaus NLoS shadowing.
3. **OFDM ISAC Waveform:** $f_c = 28\text{ GHz}$, $B = 100\text{ MHz}$ ($\Delta R = 1.5\text{ m}$; $200\text{ MHz}$ optional), $\Delta f = 240\text{ kHz}$, $N_{\text{sc}} = 416$ ($R_{\max} = 625\text{ m}$, fixing the `96 m` range aliasing of the 64-subcarrier comm grid), $M = 256$ slow-time pulses at $T_{\text{PRI}} = 60\;\mu\text{s}$ ($\Delta v = 0.35\text{ m/s}$, $v_{\max} = \pm 44.6\text{ m/s}$, $+74.4\text{ dB}$ processing gain).
4. **Signal Processing & Tracking:** Zero-Doppler MTI clutter suppression $\to$ 2D Hann-windowed Range-Doppler FFT $\to$ 2D OS-CFAR $\to$ Bartlett (baseline) / smoothed 2D MUSIC AoA $\to$ 3D Cartesian localization $\to$ Hungarian GNN + 6-state EKF tracker.
5. **Hardware Feasibility (RTX 4050, 6 GB VRAM):** Verified `2.21 s/step` warm `RCSSolver` runtime and `4.47 s` one-time static clutter `PathSolver`. Streaming IQ synthesis from compact `< 50 KB/frame` `Paths` avoids the `~218 MB/frame` full-tensor memory trap. No new Python dependencies or OS/environment changes are required.

## 3. Top Technical Risks & Mitigations
- **Weak Small-UAV Echoes (`-12.81 dBsm`):** Without coherent processing, raw SNR is `~ -35 dB`; mitigated by `+74.4 dB` array + 2D Range-Doppler integration gain, though residual SIC/clutter leakage sensitivity must be swept in Phase 8.2.
- **Hovering Target Suppression (`v_r ≈ 0`):** Zero-Doppler MTI notches stationary hovering UAVs; mitigated by supporting empty-scene clutter subtraction as a comparative baseline and reporting hover $P_d$ separately.
- **Angular Resolution of $4\times 4$ Array:** $\sim 25^\circ$ Bartlett beamwidth limits cross-range accuracy at $> 80\text{ m}$; mitigated via sub-aperture smoothed 2D MUSIC and Phase 8.3 multistatic range-sum fusion with `gNB_backup`.
- **Single-Frame Tangential Velocity Blindness:** Resolved cleanly via multi-frame 6-state EKF tracking.

**Next Action:** Awaiting user approval to begin **Phase 8.1 (Sensing Simulator & Ground-Truth Engine)**.
