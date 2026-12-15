# AetherSense Phase 9.0 — Architecture & Data-Flow Specification

**Scope:** Simulation-based 6G predictive digital twin & autonomous self-healing network intelligence demonstrator operating over Munich urban geometry and cached/verified Sionna RT wireless channels.  
**Operational Caveat:** AetherSense is a research & engineering simulation demonstrator — not a deployed hardware 6G network or certified 3GPP implementation.

---

## 1. System Architecture Diagram

```mermaid
flowchart LR
    subgraph PhysicalTwin["Simulation & Munich Environment"]
        M["Munich Geometry & 8,366 Facades\n(GeometricVisibilityKernel + ReflectionKernel)"]
        S["Sionna RT / Paired Cache + Motion\n(DigitalTwinSession + MultiDroneNetworkSession)"]
        M <--> S
    end

    subgraph Sensing["ISAC Sensing & Tracking"]
        D["Monostatic / Bistatic DSP + SafeDspDetectionCache"]
        F["EKF / Covariance-Aware Multi-Node Fusion\n(Ghost & Clutter Suppression)"]
        D --> F
    end

    subgraph Intelligence["Predictive AI & Hierarchical Agents"]
        P["Phase 8.6 Causal Predictors\n(HistGB Blockage, CalibratedRF Deg/Outage, GBR SNR)"]
        A1["Level 1 Specialists (5)\nChannel | ISAC | Prediction | Strategy | Recovery"]
        A2["Level 2 Coordination Agent\n(Conflict Resolution & Evidence Audit)"]
        A3["Level 3 Supervisory Agent\n(Policy Approval & Escalation, llm_in_critical_loop=False)"]
        P --> A1 --> A2 --> A3
    end

    subgraph ControlVerify["Safety-Constrained Control & Verification"]
        SG["DeterministicSafetyGate\n(Confidence, Backup Viability, Hysteresis, Cooldown)"]
        RC["AutonomousRecoveryController\n(Atomic Rollback + Recovery Timeout)"]
        CV["CounterfactualVerifier\n(Actual vs Counterfactual SNR Gain + Attribution)"]
        A3 --> SG --> RC --> CV
    end

    subgraph Delivery["Backend API & Particle World UI"]
        API["FastAPI + /ws/telemetry (full & delta)"]
        UI["React + Three.js Particle World (60k/20k/6k + 2D Fallback)\nOrbit/FPV/Free/Top/Side/Follow/gNB POV"]
        API <--> UI
    end

    S --> D
    S --> P
    F --> P
    F --> A1
    RC --> S
    CV --> S
    S --> API
```

---

## 2. Closed Intelligence Loop (`Observe → Understand → Predict → Decide → Execute → Verify → Adapt`)

1. **Observe:** [`DigitalTwinSession`](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_5/session/digital_twin_session.py) advances simulated drone kinematics and ingests channel/sensor snapshots with strict provenance tags (`observed_rf` vs `geometric_estimate`) and sequence numbers.
2. **Understand:** [`SafeDspDetectionCache`](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_5/adapters/dsp_cache_adapter.py), [`GeometricVisibilityKernel`](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_5/geometry/visibility_kernel.py), [`ReflectionKernel`](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_5/geometry/reflection_kernel.py), and [`CovarianceAwareMultiNodeFusion`](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_8/multi_node_isac.py) produce confirmed target tracks while suppressing clutter ghosts and out-of-order frames (`comm_age < 0`).
3. **Predict:** [`CausalPropagationPredictor`](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_6/predictive_models.py) evaluates causal lookback + forward-ray geometry features across a 1.0 s horizon (`blockage_prob`, `degradation_prob`, `outage_prob`, `predicted_snr_db`, `predicted_link_quality`).
4. **Decide:** Five Level-1 agents emit typed [`SpecialistReport`](file:///c:/Mugi/Projects/Athersense/agents/protocol.py) structures to [`coordinate_specialists`](file:///c:/Mugi/Projects/Athersense/agents/coordinator.py) (Level 2) and [`SupervisoryCoordinator`](file:///c:/Mugi/Projects/Athersense/agents/supervisor.py) (Level 3), with deterministic fallback (`llm_in_critical_loop = False`).
5. **Execute:** [`AutonomousRecoveryController`](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_6/recovery_controller.py) passes every recommendation through [`DeterministicSafetyGate`](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_6/safety_gate.py) and applies beam switches, handover preparation, link failover, or recovery holds under atomic rollback protection.
6. **Verify:** [`CounterfactualVerifier`](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_6/counterfactual_verifier.py) evaluates actual post-action SNR against the counterfactual pre-action link SNR over the verification horizon, distinguishing `CONTROLLER_SUCCESS`, `ENVIRONMENTAL_FAILURE`, and `CONTROLLER_FAILURE`.
7. **Adapt:** Adaptive handover margin (`adaptive_margin_offset_db`) only updates from verified learning records, closing the adaptation loop without unsafe churn.
