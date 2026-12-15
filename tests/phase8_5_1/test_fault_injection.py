"""Stage 8.5.1 tests: Deterministic, reproducible fault injection and session replay."""

from __future__ import annotations

import numpy as np

from network_intelligence.phase8_5.faults import (
    FaultInjector,
    FaultSpec,
    FaultType,
    build_fault_scenario,
    replay_fault_schedule,
)
from network_intelligence.phase8_5.session import (
    DigitalTwinSession,
    SessionConfig,
    SessionMode,
)


def test_fault_schedule_reproducibility_and_seed_sensitivity():
    t_grid = [round(0.25 * k, 3) for k in range(1, 25)]
    specs_a = build_fault_scenario("sudden_blockage_and_recovery", seed=101)
    specs_b = build_fault_scenario("sudden_blockage_and_recovery", seed=101)
    specs_c = build_fault_scenario("sudden_blockage_and_recovery", seed=202)

    out_a1 = replay_fault_schedule(specs_a, t_grid, seed=101)
    out_a2 = replay_fault_schedule(specs_b, t_grid, seed=101)
    out_c = replay_fault_schedule(specs_c, t_grid, seed=202)

    assert out_a1 == out_a2
    # Different seed yields identical timing windows cleanly, while jitter factor differs in apply_to_inputs
    inj_a = FaultInjector(seed=101, specs=specs_a)
    inj_c = FaultInjector(seed=202, specs=specs_c)
    snrs = np.full((2, 16), 25.0, dtype=float)
    s_a, _, _, _, _, _, _ = inj_a.apply_to_inputs(1.5, snrs, {"primary_snr_db": 25.0}, 1.5, [], 1.5)
    s_c, _, _, _, _, _, _ = inj_c.apply_to_inputs(1.5, snrs, {"primary_snr_db": 25.0}, 1.5, [], 1.5)
    assert not np.allclose(s_a, s_c)


def test_multiple_simultaneous_faults_and_dropout_restoration():
    specs = build_fault_scenario("dual_telemetry_and_backup_loss", seed=7) + build_fault_scenario(
        "telemetry_dropout_and_delay", seed=7
    )
    inj = FaultInjector(seed=7, specs=specs)
    snrs = np.full((2, 16), 24.0, dtype=float)

    # Active at t = 1.6s (dropout on sensing + sensor_confidence_degradation + backup_loss active)
    _, comm_mid, c_ts_mid, tracks_mid, s_ts_mid, fstate_mid, evs_mid = inj.apply_to_inputs(
        1.6, snrs, {"primary_snr_db": 24.0, "backup_snr_db": 20.0}, 1.6, [], 1.6
    )
    assert comm_mid is not None
    assert comm_mid["backup_snr_db"] is None
    assert tracks_mid is None
    assert s_ts_mid is None
    assert fstate_mid.active_count >= 2
    assert any(e.event_type == "FAULT_STARTED" for e in evs_mid)

    # After all windows end (t = 6.0s), telemetry is restored cleanly
    _, comm_end, c_ts_end, tracks_end, s_ts_end, fstate_end, evs_end = inj.apply_to_inputs(
        6.0, snrs, {"primary_snr_db": 24.0, "backup_snr_db": 20.0}, 6.0, [], 6.0
    )
    assert comm_end["backup_snr_db"] == 20.0
    assert tracks_end == []
    assert s_ts_end == 6.0
    assert fstate_end.active_count == 0
    assert any(e.event_type == "FAULT_ENDED" for e in evs_end)


def test_session_fault_injection_reset_reproducibility():
    specs = [
        FaultSpec(
            fault_id="test_block",
            fault_type=FaultType.SUDDEN_LOS_TO_NLOS,
            start_time_s=0.5,
            duration_s=1.0,
            target_entity="gNB_primary",
            snr_penalty_db=22.0,
            seed=55,
        )
    ]
    sess = DigitalTwinSession(
        SessionConfig(
            session_id="fault_sess",
            mode=SessionMode.PAIRED_CACHE_LIVE,
            scenario_id="p8_3_1_heldout_backup_viable_blockage",
            fault_seed=55,
        ),
        fault_specs=specs,
    )
    sess.initialize()
    run1 = [sess.step(0.25).to_dict() for _ in range(8)]

    sess.reset()
    run2 = [sess.step(0.25).to_dict() for _ in range(8)]

    for r1, r2 in zip(run1, run2):
        assert r1["fault_state"] == r2["fault_state"]
        assert r1["link_states"]["primary_snr_db"] == r2["link_states"]["primary_snr_db"]
        assert r1["decisions"]["selected_action"] == r2["decisions"]["selected_action"]

    # Confirm fault_started and fault_ended appear in event log at expected steps
    all_ev_types = [e["event_type"] for e in run1[-1]["event_history"]]
    assert "FAULT_STARTED" in all_ev_types
    assert "FAULT_ENDED" in all_ev_types
