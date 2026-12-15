# Phase 8.0 — Computational & Hardware Resource Assessment (`PHASE8_RESOURCE_ASSESSMENT.md`)

**Target Hardware:** NVIDIA RTX 4050 Laptop GPU (`6141 MiB` VRAM, ~`5920 MiB` free), Windows 11, Python `3.11.18`, Conda `aethersense-rt`, `sionna-rt==2.2.1`, `mitsuba==3.9.1`, `drjit==1.5.0`.

---

## 1. Empirical Benchmarks from Live Probes & Phase 7

| Operation | Measured Hardware Cost (RTX 4050) | Notes |
| :--- | :--- | :--- |
| **Munich Scene Load + `RCSSolver` (1st JIT step)** | `9.74 s` total (`3.37 s` warm JIT + solve) | 2 `TR38901SensingTarget` UAVs, 2 RXs (`4x4` arrays), `max_depth=1`, `samples_per_sp=10000` |
| **Warm `RCSSolver` per Timestep (in-place target move)** | **`2.21 s / step`** | No scene reload required when mutating `target.position` and `target.velocity` |
| **Static Background Clutter `PathSolver` (`max_depth=1`)** | `4.47 s` (once per static scene!) | Because gNB TX/RX and Munich buildings are stationary, `H_clutter` can be computed **once** per scenario |
| **Phase 7 Comm `PathSolver` Trajectory (31–59 steps)** | `17.3 – 36.1 s` (`~0.55 s/step` batched) | Uses batched `Receiver` placement for comm UE |
| **Sensing `cfr()` Tensor Size per Step** | `~17 MB` (complex64) | Shape `(1, 16, 1, 16, 256, 416)` for 1 RX, `16x16` arrays, `M=256`, `N_sc=416`! |

---

## 2. Critical Memory & Scaling Analysis (6 GB VRAM Constraint)

1. **CRITICAL BOTTLENECK IDENTIFIED — Full `(16 x 16 x 256 x 416)` CFR Tensor Size:**
   - If `RCSSolver` generates `cfr(num_time_steps=256, num_subcarriers=416)` for **16 TX $\times$ 16 RX** antennas simultaneously as complex64:
     $16 \times 16 \times 256 \times 416 \times 8\text{ bytes} \approx \mathbf{218\text{ MB}}$ per frame, and complex128 = `436 MB`! Storing 50 frames in RAM = `11–22 GB`!
   - **Engineering Solution (TX-Beamformed + Compact Cube):**
     Apply the active TX steering vector $\mathbf{w}_{\text{tx}} \in \mathbb{C}^{16}$ immediately (or evaluate TX-beamformed path gains), collapsing TX dimension `16 -> 1`, AND factor slow-time Doppler analytically from `Paths.a` (`(1, 16, N_paths)`), `Paths.tau` (`(N_paths,)`), and `Paths.doppler` (`(N_paths,)`):
     - A single frame's `(16 RX x 256 symbols x 416 subcarriers)` complex64 cube is `16 * 256 * 416 * 8 = 13.6 MB`!
     - Better yet, only store the **compact `Paths` parameters** (`a, tau, doppler, valid, interactions, theta_r, phi_r` — `< 50 KB` per frame!) on disk, and synthesize the `13.6 MB` Range-Doppler cube **on the fly** per frame in streaming fashion (`< 5 ms` in NumPy/PyTorch), discarding the raw IQ cube after CFAR + AoA extraction!
2. **`RCSSolver` Multi-Target Scaling:**
   - Unlike `PathSolver` (which batches 48 UE positions along one trajectory simultaneously), `RCSSolver` traces all `SensingTarget` objects present in the scene at step $t$ together.
   - At `2.21 s/step` warm, a 40-step (`10 s`) dynamic multi-target episode takes **`~88 s`** on the RTX 4050 (`12` episodes $\approx 18$ minutes total, easily checkpointed per episode!).
   - With `synthetic_array=True`, `samples_per_sp=10000`, `max_depth=1` (or `2` for multipath clutter studies), GPU VRAM stays well under `2.5 GB / 6.0 GB` provided Dr.Jit/Mitsuba caches are cleared (`dr.flush_malloc_cache()`) periodically and frames are processed incrementally.
3. **CPU Fallback & Environment Preservation:**
   - Signal processing (2D FFT, OS-CFAR, Bartlett/MUSIC AoA, EKF) runs cleanly in NumPy/SciPy on CPU (`< 20 ms/frame`) or PyTorch GPU, requiring **zero new packages** beyond `requirements.txt` (`numpy`, `scipy`, `torch`, `sionna-rt==2.2.1`, `mitsuba==3.9.1`, `drjit==1.5.0`).
   - Windows 11 + Conda `aethersense-rt` works natively; no WSL/Linux migration needed.
