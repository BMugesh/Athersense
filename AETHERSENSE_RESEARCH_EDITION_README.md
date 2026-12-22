# AetherSense Research Edition — README

**Version**: `1.0.0-research`  
**Scope**: Simulation-Only Dual-Domain Predictive Wireless Intelligence Platform  
**Status**: **PARTIAL PASS** *(All engineering, simulation, AI generalization, conformal calibration, Pareto benchmarking, backend, frontend, and automated QA gates pass; external human usability testing with 3–5 participants remains `PENDING`.)*

---

## Overview
AetherSense investigates whether predictive AI-driven wireless intelligence can anticipate communication degradation and adapt simulated wireless network decisions before link performance severely deteriorates.

Two independent, strictly separated simulation domains share unified API, experiment-registry, and 2D web visualization infrastructure:
- **Domain A — Urban UAV Wireless Intelligence (28 GHz mmWave)**: Munich 3D building mesh (`125` buildings), cached/async Sionna RT ray tracing, dynamic obstacles, cooperative EKF + Covariance Intersection fusion, Phase 8.6 causal predictors, Phase 9.3 fleet optimizer, Deterministic SafetyGate, and counterfactual verification.
- **Domain B — Indoor 5 GHz Wi-Fi CSI Intelligence**: 5 room layouts (`3` training, `2` held-out unseen), direct + single-bounce specular wall reflections, Fresnel human-body shadowing, dynamic door/AP faults, configurable co-channel interference, 30-subcarrier synthetic OFDM CSI, movement detection, EKF tracking, shift-invariant Delta-SNR & causal ACI calibration, and zero-ground-truth live control.

> **Simulation-Only Disclosure**: AetherSense does **not** connect to physical UAVs, SDRs, antennas, Wi-Fi NICs, or real base stations. All RF channels, CSI waveforms, and control actions are software-simulated.

## Quick Start (Windows PowerShell)
```powershell
# Start FastAPI backend + built 2D React Research UI on http://127.0.0.1:8000
C:\Users\Mugi\anaconda3\envs\aethersense-rt\python.exe run_aethersense.py serve --host 127.0.0.1 --port 8000

# Run Phase 13-21 backend verification suite
C:\Users\Mugi\anaconda3\envs\aethersense-rt\python.exe -m pytest -q tests/test_phase13_physics_fidelity.py tests/indoor_wifi/ tests/test_indoor_api_integration.py tests/test_phase16_backend_consolidation.py tests/test_phase18_e2e_and_negative.py tests/test_phase21_reproducibility_and_isolation.py

# Frontend verification & build
Push-Location dashboard; npm run typecheck; npm run lint; npm run test; npm run build; Pop-Location
```

## Key Documentation
- [Architecture](AETHERSENSE_ARCHITECTURE.md)
- [Research Methodology](AETHERSENSE_RESEARCH_METHODOLOGY.md)
- [Benchmark Report](AETHERSENSE_BENCHMARK_REPORT.md)
- [Limitations](AETHERSENSE_LIMITATIONS.md)
- [Reproducibility Guide](AETHERSENSE_REPRODUCIBILITY_GUIDE.md)
- [User Guide](AETHERSENSE_USER_GUIDE.md)
- [API Reference](AETHERSENSE_API_REFERENCE.md)
- [Release Notes](AETHERSENSE_RELEASE_NOTES.md)
