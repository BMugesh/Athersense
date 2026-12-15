# Scientific Assumptions and Prototype Limitations

1. **Research Prototype Scope**: AetherSense is a ray-tracing simulation and algorithmic prototype. It has not been validated with physical 28 GHz RF hardware, real drone flight controllers, or full 3GPP NR L1/L2 signaling compliance.
2. **Link-Budget Abstraction**: Because Sionna RT outputs dimensionless complex channel gains, operational RSSI/SNR and throughput values depend on explicit link-budget assumptions (`tx_power_dbm`, `bandwidth_hz=100 MHz`, `noise_figure_db=7 dB`, `implementation_loss_db=3 dB`). Changing these parameters shifts degradation/outage thresholds.
3. **Propagation Solver Bounds**:
   - Ray tracing runs with `max_depth=2`, `specular_reflection=True`, `diffraction=True`, and `diffuse_reflection=False`, `refraction=False`.
   - Zero detected paths (`NO_DETECTED_PATH`) means no ray satisfied the configured solver depth/interaction budget; it does not prove physical RF energy is identically zero.
   - Materials and building geometries come from Sionna's built-in Munich mesh without foliage, dynamic vehicles, or weather attenuation.
4. **Doppler vs. Non-Stationary Geometry**: Doppler-based CIR evolution holds visibility and delays fixed. While validated on short quasi-stationary LoS sub-intervals, non-stationary transitions (corner diffraction, blockage) require full geometry recomputation.
5. **Collision vs. Aviation Clearance**: `validate_trajectory_geometry` checks coordinates and consecutive segments against Munich building meshes (`>= 0.5 m` or `1.0 m` clearance). This is strictly a geometric simulation check, not an aviation-certified flight plan.
6. **Beamforming Assumptions**: The 16-beam codebook evaluates complex inner products on Sionna RT's `4x4` `synthetic_array=True` frequency response assuming ideal phase-shifter quantization and negligible mutual coupling.
7. **Supervisory AI Agents**: LangGraph agents analyze simulated/recorded telemetry using deterministic local rules when external LLM credentials are omitted; they advise operators and never actuate real-time beam switches.
