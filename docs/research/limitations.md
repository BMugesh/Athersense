# Limitations

1. **Simulation vs. Physical Deployment:** Results rely on `Sionna RT 2.2.1` ray tracing in the built-in Munich scene; no over-the-air (OTA) RF measurements or hardware-in-the-loop SDR tests were performed.
2. **Link-Budget & Throughput Abstractions:** SNR and Mbps throughput are computed from dimensionless CFR power gains using a fixed link budget and bounded Shannon proxy, not a full 5G NR/6G MAC/PHY stack.
3. **Isotropic Labels vs. Beamformed Control:** ML labels (`degradation_label`, `outage_label`) reflect single-element isotropic CFR, whereas controllers steer a 16-beam array.
4. **Scene & Trajectory Scope:** All 24 trajectories (8 Phase 3 + 16 Phase 7) share the Munich urban geometry; cross-city generalization was not tested because no second 3D urban scene was configured.
5. **Handover Modeling:** Standard evaluation does not simulate physical beam-training overhead or control-plane signaling delay, though a 3 dB handover penalty stress test was conducted.
6. **Deterministic Agents:** The 5-agent LangGraph workflow uses deterministic rule-based nodes by default when LLM credentials are not configured.
