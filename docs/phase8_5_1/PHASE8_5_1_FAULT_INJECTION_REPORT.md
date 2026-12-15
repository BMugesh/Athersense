# PHASE 8.5.1 — FAULT INJECTION REPORT

## 1. Architecture & Isolation
Implemented under [`network_intelligence/phase8_5/faults/`](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_5/faults/__init__.py):
- [`fault_models.py`](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_5/faults/fault_models.py): Defines 10 explicit `FaultType` variants (`BUILDING_BLOCKAGE`, `SUDDEN_LOS_TO_NLOS`, `PRIMARY_GNB_LOSS`, `BACKUP_GNB_LOSS`, `TELEMETRY_DROPOUT`, `DELAYED_TELEMETRY`, `OUT_OF_ORDER_TELEMETRY`, `SENSOR_CONFIDENCE_DEGRADATION`, `LINK_QUALITY_DEGRADATION`, `RECOVERY_RESTORATION`), immutable `FaultSpec`, `FaultEvent`, and `ActiveFaultState` (`is_simulation_fault=True`).
- [`fault_injector.py`](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_5/faults/fault_injector.py): Implements deterministic SHA-256 keyed jitter (`_deterministic_jitter(spec, sim_time_s)`) and non-mutating `apply_to_inputs(...)` (operates only on deep-copied arrays/dicts; never fabricates radar detections).
- [`fault_scenarios.py`](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_5/faults/fault_scenarios.py) & [`fault_replay.py`](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_5/faults/fault_replay.py): Pre-built repeatable fault schedules and timeline verification helpers.

## 2. Verified Reproducibility & Semantics
Verified in [`tests/phase8_5_1/test_fault_injection.py`](file:///c:/Mugi/Projects/Athersense/tests/phase8_5_1/test_fault_injection.py):
- Identical `(seed, FaultSpec)` yields bit-identical fault schedules, start/end timestamps, injected SNR penalties, and session `decision_record` outputs across independent runs and `session.reset()`.
- Different seeds (`seed=101` vs `seed=202`) preserve exact fault window boundaries while producing deterministically distinct perturbation factors.
- Simultaneous faults (`BACKUP_GNB_LOSS`, `SENSOR_CONFIDENCE_DEGRADATION`, `TELEMETRY_DROPOUT`, `DELAYED_TELEMETRY`) stack cleanly, tag communication payloads (`simulated_fault_tag`), emit `FAULT_STARTED` and `FAULT_ENDED` into `event_history`, and restore nominal pass-through once elapsed (`t = 6.0 s`).
- Source cache arrays remain strictly unmodified during and after faulted runs.
