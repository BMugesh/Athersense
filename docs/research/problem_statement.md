# Problem Statement

Given a moving UAV following trajectory $\mathbf{p}(t) \in \mathbb{R}^3$ with velocity $\mathbf{v}(t) \in \mathbb{R}^3$ in an urban 28 GHz environment served by a primary base station (`gNB_primary`) and a backup base station (`gNB_backup`), each equipped with a $4\times 4$ planar array and a 16-beam codebook $\mathcal{B} = \{\mathbf{w}_0, \dots, \mathbf{w}_{15}\}$:

1. **Causal Forecasting Problem:** Using only observations up to time $t$, predict future link degradation $y_{\text{deg}}(t + \Delta)$, outage $y_{\text{out}}(t + \Delta)$, LoS-to-NLoS transition $y_{\text{los}\to\text{nlos}}(t + \Delta)$, link quality, SNR, and RMS delay spread at horizons $\Delta \in \{250, 500, 1000\}\text{ ms}$ without temporal data leakage.
2. **Predictive Control Problem:** Select serving gNB $g_t \in \{0, 1\}$ and beam $b_t \in \{0, \dots, 15\}$ at time $t$ to maximize link continuity and SNR at $t+1$ while respecting minimum dwell time, handover cooldown, and hysteresis constraints.
3. **Supervisory Intelligence Problem:** Provide grounded, human-interpretable situational awareness and recovery diagnostics via LangGraph agents without introducing LLM latency or non-determinism into the real-time control loop.
