"""Phase 8.3 automated tests: bistatic geometry, dual-sensor association & track fusion."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from sensing.bistatic.bistatic_geometry import (
    bistatic_h_and_jacobian,
    compute_bistatic_doppler,
    compute_bistatic_path_length_and_delay,
    invert_bistatic_ray_ellipsoid,
)
from sensing.bistatic.bistatic_observation_models import BistaticDetectionRecord
from sensing.detection.detection_models import DetectionRecord
from sensing.fusion.multi_sensor_association import (
    associate_bistatic_to_tracks,
    associate_mono_to_bistatic_detections,
)
from sensing.fusion.track_fusion import MultiSensorFusionTracker, covariance_intersection_fuse
from sensing.ground_truth.visibility_checker import VisibilityChecker


TX_POS = np.array([8.5, 21.0, 27.0], dtype=np.float64)
MONO_RX = np.array([8.5, 21.0, 27.0], dtype=np.float64)
BI_RX = np.array([-45.0, 105.0, 28.0], dtype=np.float64)
C_LIGHT = 299792458.0


def test_bistatic_delay_and_ellipsoid_inversion() -> None:
    tgt = np.array([24.0, 75.0, 10.0], dtype=np.float64)
    l_bi, tau = compute_bistatic_path_length_and_delay(TX_POS, BI_RX, tgt)
    expected_l = float(np.linalg.norm(tgt - TX_POS) + np.linalg.norm(tgt - BI_RX))
    assert np.isclose(l_bi, expected_l, atol=1e-9)
    assert np.isclose(tau, expected_l / C_LIGHT, rtol=1e-12)
    # Must NOT equal monostatic round-trip delay
    r_mono = float(np.linalg.norm(tgt - TX_POS))
    assert abs(l_bi - 2.0 * r_mono) > 10.0

    # Forward RX look angle -> ellipsoid inversion recovers exact target position
    rel = tgt - BI_RX
    r_rx = float(np.linalg.norm(rel))
    theta_deg = float(np.degrees(np.arccos(np.clip(rel[2] / r_rx, -1.0, 1.0))))
    phi_deg = float(np.degrees(np.arctan2(rel[1], rel[0])))
    rec = invert_bistatic_ray_ellipsoid(TX_POS, BI_RX, l_bi, theta_deg, phi_deg)
    assert rec is not None
    assert np.allclose(rec, tgt, atol=1e-6)


def test_bistatic_doppler_and_analytical_jacobian() -> None:
    tgt = np.array([20.0, 70.0, 12.0], dtype=np.float64)
    u_tx = (tgt - TX_POS) / np.linalg.norm(tgt - TX_POS)
    u_rx = (tgt - BI_RX) / np.linalg.norm(tgt - BI_RX)
    bisector = u_tx + u_rx
    bisector /= np.linalg.norm(bisector)

    # Moving away along bistatic bisector -> negative Doppler
    v_recede = 8.0 * bisector
    v_bi, fd_recede = compute_bistatic_doppler(TX_POS, BI_RX, tgt, v_recede, carrier_hz=28e9)
    assert v_bi > 0.0
    assert fd_recede < 0.0

    # Velocity orthogonal to bisector -> zero bistatic Doppler
    perp = np.cross(bisector, np.array([0.0, 0.0, 1.0]))
    _, fd_perp = compute_bistatic_doppler(TX_POS, BI_RX, tgt, perp, carrier_hz=28e9)
    assert abs(fd_perp) < 1e-9

    # Verify analytical Jacobian H_4x6 against finite differences
    x = np.array([20.0, 70.0, 12.0, -3.5, 4.2, 0.7], dtype=np.float64)
    _, H = bistatic_h_and_jacobian(x, TX_POS, BI_RX)
    eps = 1e-5
    H_fd = np.zeros_like(H)
    for k in range(6):
        dx = np.zeros(6, dtype=np.float64)
        dx[k] = eps
        zp, _ = bistatic_h_and_jacobian(x + dx, TX_POS, BI_RX)
        zm, _ = bistatic_h_and_jacobian(x - dx, TX_POS, BI_RX)
        diff = zp - zm
        diff[1] = np.arctan2(np.sin(diff[1]), np.cos(diff[1]))
        H_fd[:, k] = diff / (2.0 * eps)
    assert np.allclose(H, H_fd, atol=1e-4)


def test_munich_dual_leg_visibility() -> None:
    vc = VisibilityChecker()
    # Plaza target visible to both gNBs
    plaza = np.array([[24.0, 75.0, 10.0]])
    v_tx = vc.check_visibility_batch(TX_POS, plaza)[0]["gt_los_visible"]
    v_bi = vc.check_visibility_batch(BI_RX, plaza)[0]["gt_los_visible"]
    assert v_tx is True
    assert v_bi is True

    # NW corner obstructed from primary TX at 10 m height
    shadow = np.array([[-20.0, 65.0, 10.0]])
    v_tx_s = vc.check_visibility_batch(TX_POS, shadow)[0]["gt_los_visible"]
    assert v_tx_s is False


def test_cross_sensor_association_and_nlos_aoa_fallback() -> None:
    p1 = np.array([20.0, 68.0, 10.0])
    p2 = np.array([50.0, 96.0, 14.0])

    def _mk_mono(did: str, ts: float, p: np.ndarray) -> DetectionRecord:
        r = float(np.linalg.norm(p - MONO_RX))
        return DetectionRecord(did, 0, ts, r, 0.0, 0.0, 80.0, 45.0, 10.0, p[0], p[1], p[2], 20.0, 0.9, "bartlett")

    def _mk_bi(did: str, ts: float, p: np.ndarray, excess_l: float = 0.0) -> BistaticDetectionRecord:
        l_bi, _ = compute_bistatic_path_length_and_delay(TX_POS, BI_RX, p)
        rel = p - BI_RX
        th = float(np.degrees(np.arccos(np.clip(rel[2] / np.linalg.norm(rel), -1.0, 1.0))))
        ph = float(np.degrees(np.arctan2(rel[1], rel[0])))
        return BistaticDetectionRecord(
            did, 0, ts, "gNB_backup", l_bi + excess_l, 0.0, 0.0, th, ph, 90.0 - th, p[0], p[1], p[2], 18.0, 0.9, "bartlett"
        )

    # Deliberately reverse bistatic order & check pairing without GT IDs
    m_dets = [_mk_mono("m0", 1.0, p1), _mk_mono("m1", 1.0, p2)]
    b_dets = [_mk_bi("b0", 1.01, p2), _mk_bi("b1", 1.01, p1)]
    pairs, um, ub = associate_mono_to_bistatic_detections(m_dets, b_dets, TX_POS, BI_RX)
    assert set(pairs) == {(0, 1), (1, 0)}
    assert um == [] and ub == []

    # Timestamp mismatch exceeding tolerance -> no pairing
    b_stale = [_mk_bi("b_old", 1.50, p1)]
    pairs_stale, _, _ = associate_mono_to_bistatic_detections([m_dets[0]], b_stale, TX_POS, BI_RX, max_time_diff_s=0.05)
    assert pairs_stale == []

    # Specular wall bounce with +45m excess path length triggers aoa_only mode (never discarded)
    x_trk = np.array([p1[0], p1[1], p1[2], 0.0, 0.0, 0.0], dtype=np.float64)
    P_trk = np.diag([4.0, 4.0, 4.0, 2.0, 2.0, 2.0])
    R_bi = np.diag([1.5 ** 2, np.radians(5.0) ** 2, np.radians(5.0) ** 2, 4.0])
    b_bounce = _mk_bi("b_nlos", 1.0, p1, excess_l=45.0)
    matches, _, _ = associate_bistatic_to_tracks([("TRK-001", x_trk, P_trk)], [b_bounce], TX_POS, BI_RX, R_bi)
    assert len(matches) == 1
    assert matches[0][2] == "aoa_only"


def test_covariance_intersection_and_multi_sensor_fusion_recovery() -> None:
    x1 = np.array([10.0, 20.0, 10.0, 1.0, 0.0, 0.0])
    x2 = np.array([11.0, 19.5, 10.0, 1.2, 0.1, 0.0])
    P1 = np.diag([4.0, 9.0, 4.0, 1.0, 1.0, 1.0])
    P2 = np.diag([9.0, 4.0, 4.0, 1.0, 1.0, 1.0])
    x_ci, P_ci, w = covariance_intersection_fuse(x1, P1, x2, P2)
    assert 0.0 <= w <= 1.0
    assert np.trace(P_ci) <= min(np.trace(P1), np.trace(P2)) + 1e-6
    assert 10.0 <= x_ci[0] <= 11.0

    # Sequential EKF fusion across dual-sensor crossing + primary dropout segment
    tracker = MultiSensorFusionTracker(TX_POS, MONO_RX, BI_RX)
    rng = np.random.default_rng(123)
    dt = 0.25
    track_ids_seen = set()

    for f in range(16):
        ts = f * dt
        p = np.array([15.0 - 2.0 * ts, 70.0 - 0.5 * ts, 10.0], dtype=np.float64)
        v = np.array([-2.0, -0.5, 0.0], dtype=np.float64)

        # Simulate primary blind spot during frames 6..10
        mono_dets = []
        if not (6 <= f <= 10):
            pn = p + rng.normal(0.0, 0.3, size=3)
            rel_m = pn - MONO_RX
            r_m = float(np.linalg.norm(rel_m))
            th_m = float(np.degrees(np.arccos(np.clip(rel_m[2] / r_m, -1.0, 1.0))))
            ph_m = float(np.degrees(np.arctan2(rel_m[1], rel_m[0])))
            vr = float(np.dot(v, rel_m / r_m))
            mono_dets.append(
                DetectionRecord("m", f, ts, r_m, -2.0 * vr * 28e9 / C_LIGHT, vr, th_m, ph_m, 90.0 - th_m, pn[0], pn[1], pn[2], 20.0, 0.9, "bartlett")
            )

        l_bi, _ = compute_bistatic_path_length_and_delay(TX_POS, BI_RX, p)
        v_bi, fd_bi = compute_bistatic_doppler(TX_POS, BI_RX, p, v, 28e9)
        rel_b = p - BI_RX
        th_b = float(np.degrees(np.arccos(np.clip(rel_b[2] / np.linalg.norm(rel_b), -1.0, 1.0))))
        ph_b = float(np.degrees(np.arctan2(rel_b[1], rel_b[0])))
        bi_dets = [
            BistaticDetectionRecord("b", f, ts, "gNB_backup", l_bi, fd_bi, v_bi, th_b, ph_b, 90.0 - th_b, p[0], p[1], p[2], 18.0, 0.9, "bartlett")
        ]

        snaps = tracker.step(f, ts, mono_dets, bi_dets)
        # M/N confirmation logic (confirm_m=3) publishes track starting at f >= 2
        if f < 2:
            assert len(snaps) == 0
            continue
        assert len(snaps) == 1
        track_ids_seen.add(snaps[0].track_id)
        if 6 <= f <= 10 and f >= 3:
            assert snaps[0].sensor_contribution == "BACKUP_ONLY"
        if f >= 12:
            assert snaps[0].sensor_contribution == "BOTH"
            err = float(np.linalg.norm([snaps[0].est_x_m - p[0], snaps[0].est_y_m - p[1], snaps[0].est_z_m - p[2]]))
            assert err < 2.0

    # Same persistent track ID across primary dropout and recovery
    assert len(track_ids_seen) == 1


def test_phase8_3_validation_artifacts_present_and_consistent() -> None:
    report_path = Path("simulation/outputs/phase8_3/phase8_3_validation_report.json")
    traces_path = Path("simulation/outputs/phase8_3/phase8_3_demo_traces.json")
    assert report_path.exists()
    assert traces_path.exists()
    rep = json.loads(report_path.read_text(encoding="utf-8"))
    assert rep["phase"] == "8.3"
    assert rep["scene_loads_count"] == 1
    d1 = rep["scenarios"]["p8_3_demo1_obstructed_drone"]
    assert d1["fused_tracking"]["track_continuity"] > d1["primary_only_tracking"]["track_continuity"]
    assert d1["sensor_contributions"].get("BACKUP_ONLY", 0) > 0
    d2 = rep["scenarios"]["p8_3_demo2_two_node_crossing"]
    assert d2["fused_tracking"]["id_switches"] == 0
    assert d2["fused_tracking"]["tracked_pos_3d_rmse_m"] < d2["primary_only_tracking"]["tracked_pos_3d_rmse_m"]

