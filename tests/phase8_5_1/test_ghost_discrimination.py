"""Stage 8.5.1 tests: Controlled reflection/ghost evidence discrimination and Munich fixtures."""

from __future__ import annotations

import pytest

from network_intelligence.phase8_5.geometry import (
    BuildingPrism,
    GeometricVisibilityKernel,
    GhostEvidenceLabel,
    MunichFacadeModel,
    ReflectionKernel,
)
import numpy as np


def _make_plaza_model() -> MunichFacadeModel:
    return MunichFacadeModel(
        buildings=[
            {
                "id": "plaza_east_facade",
                "min_z": 0.0,
                "max_z": 40.0,
                "height_m": 40.0,
                "polygon": [[-12.0, -60.0], [0.0, -60.0], [0.0, 60.0], [-12.0, 60.0]],
            },
            {
                "id": "corner_block",
                "min_z": 0.0,
                "max_z": 30.0,
                "height_m": 30.0,
                "polygon": [[45.0, -40.0], [65.0, -40.0], [65.0, -10.0], [45.0, -10.0]],
            },
        ],
        geometry_version="plaza_fixture_v1",
    )


def test_controlled_ghost_discrimination_fixtures():
    vis = GeometricVisibilityKernel(_make_plaza_model())
    refl = ReflectionKernel(vis, max_facade_range_m=150.0, max_candidates_per_pair=6)

    tx_pos = (30.0, 0.0, 25.0)
    rx_nodes = {"gNB_primary": tx_pos, "gNB_backup": (35.0, 45.0, 26.0)}
    real_uav = (20.0, 10.0, 22.0)

    # Mirror image of real_uav across x=0 facade is (-20.0, 10.0, 22.0) -> behind facade wall!
    mirror_ghost = (-20.0, 10.0, 22.0)

    # 1. Open-plaza mirror ghost (single sensor, occluded direct LoS behind wall, mirror-consistent)
    res_ghost = refl.assess_track_reflection_evidence(
        track_id="GHOST_PLAZA_01",
        measured_pos=mirror_ghost,
        predicted_pos=mirror_ghost,
        tx_pos=tx_pos,
        rx_nodes=rx_nodes,
        primary_observed=True,
        backup_observed=False,
        track_confidence=0.65,
        reference_targets=[("UAV_01", real_uav)],
    )
    assert res_ghost.label == GhostEvidenceLabel.REFLECTION_CONSISTENT_GHOST
    assert res_ghost.matched_facade_id is not None

    # 2. Genuine LoS target near building edge -> MUST NOT be rejected
    edge_real_uav = (42.0, -8.0, 22.0)
    res_edge_real = refl.assess_track_reflection_evidence(
        track_id="UAV_EDGE_LOS",
        measured_pos=edge_real_uav,
        predicted_pos=edge_real_uav,
        tx_pos=tx_pos,
        rx_nodes=rx_nodes,
        primary_observed=True,
        backup_observed=True,
        track_confidence=0.92,
        reference_targets=[("UAV_01", real_uav)],
    )
    assert res_edge_real.label == GhostEvidenceLabel.GEOMETRICALLY_PLAUSIBLE_TARGET

    # 3. Genuine NLoS target behind corner_block -> NOT automatically rejected without reflection match
    nlos_real_uav = (72.0, -35.0, 18.0)
    res_nlos_real = refl.assess_track_reflection_evidence(
        track_id="UAV_GENUINE_NLOS",
        measured_pos=nlos_real_uav,
        predicted_pos=nlos_real_uav,
        tx_pos=tx_pos,
        rx_nodes=rx_nodes,
        primary_observed=False,
        backup_observed=True,
        track_confidence=0.78,
        reference_targets=[("UAV_01", real_uav)],
    )
    assert res_nlos_real.label in (
        GhostEvidenceLabel.GEOMETRICALLY_PLAUSIBLE_TARGET,
        GhostEvidenceLabel.AMBIGUOUS_CANDIDATE,
    )
    assert res_nlos_real.label != GhostEvidenceLabel.REFLECTION_CONSISTENT_GHOST

    # 4. Ambiguous candidate: even if geometrically aligned with a reflection candidate, if BOTH
    # sensors observe the target in clear direct LoS with high confidence, keep as AMBIGUOUS (never reject blindly!)
    # Check candidate slightly above wall rooftop edge where direct LoS clears (z=41.5m) or in open plaza
    ambig_pos = (-20.0, 10.0, 41.5)
    res_ambig = refl.assess_track_reflection_evidence(
        track_id="UAV_BOTH_SENSORS_CROSS",
        measured_pos=ambig_pos,
        predicted_pos=ambig_pos,
        tx_pos=tx_pos,
        rx_nodes=rx_nodes,
        primary_observed=True,
        backup_observed=True,
        track_confidence=0.95,
        reference_targets=[("UAV_01", real_uav)],
    )
    assert res_ambig.label != GhostEvidenceLabel.REFLECTION_CONSISTENT_GHOST

    # 5. Missing position gracefully reports INSUFFICIENT_GEOMETRY
    res_missing = refl.assess_track_reflection_evidence(
        track_id="TRK_MISSING",
        measured_pos=None,
        predicted_pos=None,
        tx_pos=tx_pos,
        rx_nodes=rx_nodes,
        primary_observed=False,
        backup_observed=False,
        track_confidence=0.0,
    )
    assert res_missing.label == GhostEvidenceLabel.INSUFFICIENT_GEOMETRY


def test_controlled_fixture_precision_recall_metrics():
    vis = GeometricVisibilityKernel(_make_plaza_model())
    refl = ReflectionKernel(vis)
    tx_pos = (30.0, 0.0, 25.0)
    rx_nodes = {"gNB_primary": tx_pos, "gNB_backup": (35.0, 45.0, 26.0)}
    uav_ref = ("UAV_MAIN", (20.0, 10.0, 22.0))

    # Compute exact bistatic reflection apparent position along gNB_backup -> reflection_point ray
    bk_pos = np.asarray(rx_nodes["gNB_backup"], dtype=np.float64)
    p_tx = np.asarray(tx_pos, dtype=np.float64)
    p_uav = np.asarray(uav_ref[1], dtype=np.float64)
    bk_cands = [c for c in refl.generate_candidates(uav_ref[0], uav_ref[1], "gNB_backup", rx_nodes["gNB_backup"]) if c.building_id == "plaza_east_facade"]
    assert bk_cands
    r_pt = np.asarray(bk_cands[0].reflection_point_m, dtype=np.float64)
    dir_bk_r = (r_pt - bk_pos) / np.linalg.norm(r_pt - bk_pos)
    # Place bistatic mirror ghost along gNB_backup -> reflection_point ray matching bistatic path length
    l_target = float(np.linalg.norm(p_uav - p_tx)) + bk_cands[0].path_length_m
    lo, hi = 1.0, 80.0
    for _ in range(30):
        mid = 0.5 * (lo + hi)
        cand_pt = r_pt + mid * dir_bk_r
        l_cand = float(np.linalg.norm(cand_pt - p_tx)) + float(np.linalg.norm(cand_pt - bk_pos))
        if l_cand < l_target:
            lo = mid
        else:
            hi = mid
    g3_bistatic_pos = tuple((r_pt + 0.5 * (lo + hi) * dir_bk_r).tolist())

    # Controlled suite: 3 mirror ghosts (ground-truth ghost=True), 4 genuine targets (ghost=False)
    fixtures = [
        ("G1", (-20.0, 10.0, 22.0), True, False, 0.62, True),
        ("G2", (-20.0, 10.0, 21.5), True, False, 0.58, True),
        ("G3", g3_bistatic_pos, False, True, 0.60, True),
        ("R1", (42.0, -8.0, 22.0), True, True, 0.94, False),   # grazing edge LoS
        ("R2", (72.0, -35.0, 18.0), False, True, 0.78, False), # genuine NLoS
        ("R3", (22.0, 14.0, 22.0), True, True, 0.90, False),   # crossing second UAV
        ("R4", (25.0, -25.0, 22.0), True, True, 0.88, False),  # open LoS second UAV
    ]

    tp = fp = fn = tn = 0
    for tid, pos, p_obs, b_obs, conf, is_ghost in fixtures:
        out = refl.assess_track_reflection_evidence(
            track_id=tid,
            measured_pos=pos,
            predicted_pos=pos,
            tx_pos=tx_pos,
            rx_nodes=rx_nodes,
            primary_observed=p_obs,
            backup_observed=b_obs,
            track_confidence=conf,
            reference_targets=[uav_ref],
        )
        pred_ghost = out.label == GhostEvidenceLabel.REFLECTION_CONSISTENT_GHOST
        if is_ghost and pred_ghost:
            tp += 1
        elif not is_ghost and pred_ghost:
            fp += 1
        elif is_ghost and not pred_ghost:
            fn += 1
        else:
            tn += 1

    precision = tp / max(1, tp + fp)
    recall = tp / max(1, tp + fn)
    false_rejection_rate = fp / max(1, fp + tn)
    false_acceptance_rate = fn / max(1, fn + tp)
    assert precision == pytest.approx(1.0)
    assert recall == pytest.approx(1.0)
    assert false_rejection_rate == pytest.approx(0.0)
    assert false_acceptance_rate == pytest.approx(0.0)
