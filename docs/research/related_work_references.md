# Related Work & Verified Technical Foundations

AetherSense builds upon the following verified software and methodological foundations used directly in this repository:

- **Sionna RT (NVIDIA Sionna 2.2.1)** & **Mitsuba 3.9.1 / Dr.Jit 1.5.0**: Differentiable/GPU-accelerated 3D ray-tracing engine used for deterministic Munich urban scene propagation, specular reflection, diffraction, and antenna-resolved Channel Frequency Response (CFR) computation.
- **Causal Time-Series Forecasting**: Persistence baselines, regularized linear models (`LogisticRegression`, `Ridge`), tree ensembles (`RandomForest`, `HistGradientBoosting` via `scikit-learn`), and compact recurrent networks (`GRU` via `PyTorch`).
- **Supervisory Multi-Agent Orchestration**: `LangGraph` deterministic `StateGraph` coordinating specialized analytical nodes outside the real-time control loop.

*Note: External literature citations are intentionally omitted unless directly verified; all experimental claims in this documentation refer exclusively to AetherSense's reproducible simulations and benchmarks.*
