"""Pre-defined reproducible fault scenario builders."""

from __future__ import annotations

from typing import List

from network_intelligence.phase8_5.faults.fault_models import FaultSpec, FaultType


def build_fault_scenario(name: str, seed: int = 42) -> List[FaultSpec]:
    if name == "sudden_blockage_and_recovery":
        return [
            FaultSpec(
                fault_id="FLT_BLOCK_01",
                fault_type=FaultType.SUDDEN_LOS_TO_NLOS,
                start_time_s=1.5,
                duration_s=1.25,
                target_entity="gNB_primary",
                seed=seed,
                snr_penalty_db=16.0,
                description="Simulated sudden urban blockage on gNB_primary.",
            ),
            FaultSpec(
                fault_id="FLT_RESTORE_01",
                fault_type=FaultType.RECOVERY_RESTORATION,
                start_time_s=2.75,
                duration_s=0.5,
                target_entity="gNB_primary",
                seed=seed,
                description="Simulated restoration window following blockage.",
            ),
        ]
    if name == "dual_telemetry_and_backup_loss":
        return [
            FaultSpec(
                fault_id="FLT_BK_LOSS",
                fault_type=FaultType.BACKUP_GNB_LOSS,
                start_time_s=1.0,
                duration_s=1.0,
                target_entity="gNB_backup",
                seed=seed,
                description="Simulated backup gNB observation loss.",
            ),
            FaultSpec(
                fault_id="FLT_SENS_DEG",
                fault_type=FaultType.SENSOR_CONFIDENCE_DEGRADATION,
                start_time_s=1.25,
                duration_s=1.0,
                target_entity="sensing",
                seed=seed,
                conf_multiplier=0.4,
                description="Simulated sensing confidence degradation.",
            ),
            FaultSpec(
                fault_id="FLT_SENS_OOO",
                fault_type=FaultType.OUT_OF_ORDER_TELEMETRY,
                start_time_s=2.5,
                duration_s=0.75,
                target_entity="sensing",
                seed=seed,
                delay_s=1.5,
                description="Simulated out-of-order sensing timestamps.",
            ),
        ]
    if name == "telemetry_dropout_and_delay":
        return [
            FaultSpec(
                fault_id="FLT_DROP_SENS",
                fault_type=FaultType.TELEMETRY_DROPOUT,
                start_time_s=1.0,
                duration_s=0.75,
                target_entity="sensing",
                seed=seed,
                description="Temporary sensing telemetry dropout.",
            ),
            FaultSpec(
                fault_id="FLT_DELAY_COMM",
                fault_type=FaultType.DELAYED_TELEMETRY,
                start_time_s=2.0,
                duration_s=1.0,
                target_entity="comm",
                seed=seed,
                delay_s=1.25,
                description="Delayed communication telemetry.",
            ),
        ]
    raise KeyError(f"Unknown fault scenario preset: {name}")
