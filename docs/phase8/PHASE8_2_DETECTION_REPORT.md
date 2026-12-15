# Phase 8.2 — CFAR Detection Report (`PHASE8_2_DETECTION_REPORT.md`)

## 1. Detector Implementation (`sensing/detection/cfar.py`)
- Implemented **2D OS-CFAR** (`os_quantile=0.75`, `guard=(2,2)`, `train=(6,6)`, `train_stride=2` yielding `72` statistically decorrelated training cells) and **2D CA-CFAR** baseline, with $\chi^2(32)$ non-coherent scaling across 16 RX antennas, 8-connected peak clustering, and parabolic sub-bin refinement.
- **Empirical $P_{\text{fa}}$ Verification (Gate 4):** Across 6 target-free noise frames (`1,210,368` RD cells in `[4 m, 300 m]`) at nominal $P_{\text{fa}} = 1.0\times 10^{-4}$, measured $183$ false cells $\implies$ empirical $P_{\text{fa}} = \mathbf{1.51 \times 10^{-4}}$.

## 2. Scenario & Stress Results (`pfa = 1e-5`, `boresight_beam`, `mti_mean_sub`)

| Scenario (`trajectory_id`) | Split | $P_d$ (Overall) | $P_d$ (LoS) | $P_d$ (NLoS) | Precision | F1 | FAR (/frame) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `p8_traj_01_single_approach` | `train` | `1.000` | `1.000` | — | `0.259` | `0.412` | `2.86` |
| `p8_traj_02_single_recession` | `train` | `1.000` | `1.000` | — | `0.259` | `0.412` | `2.86` |
| `p8_traj_03_lateral_crossing` | `val` | `0.762` | `0.762` | — | `0.205` | `0.323` | `2.86` |
| `p8_traj_04_hovering_drone` | `train` | `0.476` | `0.476` | — | `0.143` | `0.220` | `2.86` |
| `p8_traj_05_los_to_nlos` | `test` | `0.609` | `0.824` | `0.000` | `0.173` | `0.269` | `2.91` |
| `p8_traj_06_multi_drone_crossing` | `test` | `0.976` | `0.976` | — | `0.406` | `0.573` | `2.86` |

- **OS-CFAR vs. CA-CFAR (`p8_traj_06`):** Both achieve $P_d = 0.976$ (`41/42`); CA-CFAR had slightly lower FAR (`2.57` vs `2.86`).
- **TX Mode (`p8_traj_01`):** `boresight_beam` (`16`-ant TX) achieves $P_d = 1.000$ vs. `broad_tx_element` ($1$-ant TX) $P_d = 0.667$.
- **SNR / RCS / Clutter Sweeps (`p8_traj_01`):**
  - `HighSNR (+6 dB RCS)`: $P_d = 1.000$; `Nominal`: $1.000$; `MedSNR (NF+6 dB)`: $0.905$; `WeakTarget (-6 dB RCS)`: $0.905$; `LowSNR (NF+12 dB)`: $0.524$.
  - `StrongClutter (+20 dB)` and `HighSICLeak (30 dB SIC)`: $P_d = 1.000$ unchanged under `mti_mean_sub`.

![CFAR Threshold Profile](../../simulation/outputs/phase8_2/02_cfar_threshold_profile.png)
![Pd vs SNR](../../simulation/outputs/phase8_2/07_pd_vs_snr.png)
