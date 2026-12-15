"""Phase 9.2 Strictly Isolated Evaluation Harness (Simulation Ground Truth Only).

Never imported or called by the operational sensor fusion or cooperative coordinator.
Evaluates track fusion precision/recall/RMSE/continuity/fragmentation/ID-switches,
network SNR/outages/handovers against ground truth, and an evaluation-only Oracle bound.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import math
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

from controller.beam_manager import BeamCodebook
from network_intelligence.phase8_5.geometry import GeometricVisibilityKernel, ReflectionKernel
from network_intelligence.phase8_5.propagation.geometric_link_estimator import estimate_geometric_link_for_gnb
from network_intelligence.phase9_2.cooperative_fusion import (
    FusedEnvironmentalTrack,
    TrackLifecycleState,
)
from simulation.simulation_config import LinkBudgetConfig


@dataclass
class MultiDroneEvaluationReport:
    timestamp_s: float
    truth_count: int
    active_track_count: int
    matched_count: int
    track_precision: float
    track_recall: float
    position_rmse_m: Optional[float]
    velocity_rmse_mps: Optional[float]
    duplicate_track_rate: float
    stale_track_rate: float
    identity_switch_count: int
    identity_switch_rate: float
    true_mean_snr_db: Optional[float]
    true_min_snr_db: Optional[float]
    true_outage_count: int
    oracle_mean_snr_db: Optional[float]
    matches: Dict[str, str] = field(default_factory=dict)  # entity_id -> track_id

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class OracleReferenceAllocator:
    """Evaluation-only upper-bound oracle baseline using simulator truth.

    STRICT RULE: Used ONLY for offline/benchmark upper-bound comparison, never operationally.
    """

    def __init__(
        self,
        *,
        vis_kernel: Optional[GeometricVisibilityKernel] = None,
        refl_kernel: Optional[ReflectionKernel] = None,
        codebook: Optional[BeamCodebook] = None,
        freq_hz: float = 28e9,
    ) -> None:
        self.vis = vis_kernel or GeometricVisibilityKernel()
        self.refl = refl_kernel or ReflectionKernel(self.vis)
        self.codebook = codebook or BeamCodebook()
        self.freq_hz = float(freq_hz)
        self.link_budget = LinkBudgetConfig()

    def evaluate_upper_bound(
        self,
        *,
        truth_entities: Sequence[Dict[str, Any]],
        gnb_configs: Sequence[Dict[str, Any]],
    ) -> Dict[str, Any]:
        loads: Dict[str, int] = {str(g["gnb_id"]): 0 for g in gnb_configs}
        caps: Dict[str, int] = {str(g["gnb_id"]): max(1, int(g.get("max_drones", 2))) for g in gnb_configs}
        active_gnbs = [g for g in gnb_configs if str(g.get("health", "ACTIVE")) != "OUTAGE"]
        snrs: List[float] = []
        assignments: Dict[str, str] = {}

        for ent in truth_entities:
            uid = str(ent["entity_id"])
            pos = tuple(float(x) for x in ent["position"][:3])
            vel = tuple(float(x) for x in ent.get("velocity", (0.0, 0.0, 0.0))[:3])
            cands: List[Tuple[float, str]] = []
            for g in active_gnbs:
                gid = str(g["gnb_id"])
                vis_r = self.vis.check_visibility(gid, g["position"], uid, pos)
                est = estimate_geometric_link_for_gnb(
                    gnb_id=gid,
                    gnb_pos=g["position"],
                    gnb_look_at=g.get("look_at", pos),
                    tx_power_dbm=float(g.get("tx_power_dbm", 30.0)),
                    target_id=uid,
                    target_pos=pos,
                    target_vel=vel,
                    vis_res=vis_r,
                    reflection_candidates=(),
                    codebook=self.codebook,
                    link_budget=self.link_budget,
                    freq_hz=self.freq_hz,
                )
                cands.append((float(est.estimated_best_beam_snr_db), gid))
            cands.sort(reverse=True)
            chosen = next(((s, gid) for s, gid in cands if loads[gid] < caps[gid]), cands[0] if cands else (-60.0, "none"))
            loads[chosen[1]] = loads.get(chosen[1], 0) + 1
            assignments[uid] = chosen[1]
            snrs.append(float(chosen[0]))

        return {
            "oracle_assignments": assignments,
            "oracle_mean_snr_db": round(float(np.mean(snrs)), 3) if snrs else None,
            "oracle_min_snr_db": round(float(np.min(snrs)), 3) if snrs else None,
        }


def evaluate_fusion_and_network_against_truth(
    *,
    timestamp_s: float,
    truth_entities: Sequence[Dict[str, Any]],
    fused_tracks: Sequence[FusedEnvironmentalTrack],
    operational_assignments: Dict[str, str],  # uav_id -> serving_gnb_id
    gnb_configs: Sequence[Dict[str, Any]],
    vis_kernel: GeometricVisibilityKernel,
    refl_kernel: ReflectionKernel,
    codebook: BeamCodebook,
    prev_entity_to_track: Optional[Dict[str, str]] = None,
    match_gate_m: float = 15.0,
    outage_threshold_db: float = 0.0,
    freq_hz: float = 28e9,
) -> Tuple[MultiDroneEvaluationReport, Dict[str, str]]:
    """Evaluate operational tracks & serving decisions against simulator truth (read-only metrics)."""
    active_tracks = [t for t in fused_tracks if t.lifecycle_state != TrackLifecycleState.EXPIRED]
    stale_tracks = [t for t in active_tracks if t.lifecycle_state == TrackLifecycleState.STALE]

    # Optimal bipartite greedy matching by Euclidean distance against ground-truth positions
    pairs: List[Tuple[float, int, int]] = []
    for ei, ent in enumerate(truth_entities):
        ep = np.asarray(ent["position"][:3], dtype=np.float64)
        for ti, trk in enumerate(active_tracks):
            tp = np.asarray(trk.estimated_position_m[:3], dtype=np.float64)
            d = float(np.linalg.norm(ep - tp))
            if d <= match_gate_m:
                pairs.append((d, ei, ti))
    pairs.sort(key=lambda item: item[0])

    used_e: set = set()
    used_t: set = set()
    pos_errs: List[float] = []
    vel_errs: List[float] = []
    matches: Dict[str, str] = {}
    for d, ei, ti in pairs:
        if ei in used_e or ti in used_t:
            continue
        used_e.add(ei)
        used_t.add(ti)
        ent = truth_entities[ei]
        trk = active_tracks[ti]
        matches[str(ent["entity_id"])] = trk.track_id
        pos_errs.append(d)
        if trk.estimated_velocity_mps is not None and ent.get("velocity") is not None:
            ev = np.asarray(ent["velocity"][:3], dtype=np.float64)
            tv = np.asarray(trk.estimated_velocity_mps[:3], dtype=np.float64)
            vel_errs.append(float(np.linalg.norm(ev - tv)))

    # Count extra active tracks gating within match_gate_m of already-matched truth entities as duplicates
    dup_count = 0
    for ti, trk in enumerate(active_tracks):
        if ti in used_t:
            continue
        tp = np.asarray(trk.estimated_position_m[:3], dtype=np.float64)
        if any(float(np.linalg.norm(tp - np.asarray(e["position"][:3]))) <= match_gate_m for e in truth_entities):
            dup_count += 1

    id_switches = 0
    if prev_entity_to_track:
        for eid, tid in matches.items():
            if eid in prev_entity_to_track and prev_entity_to_track[eid] != tid:
                id_switches += 1

    # Evaluate true achieved SNR under the operational serving gNB assignment
    gnb_map = {str(g["gnb_id"]): g for g in gnb_configs}
    link_budget = LinkBudgetConfig()
    true_snrs: List[float] = []
    outage_cnt = 0
    for ent in truth_entities:
        eid = str(ent["entity_id"])
        gid = operational_assignments.get(eid)
        g = gnb_map.get(gid) if gid else None
        if g is None or str(g.get("health", "ACTIVE")) == "OUTAGE":
            true_snrs.append(-30.0)
            outage_cnt += 1
            continue
        epos = tuple(float(x) for x in ent["position"][:3])
        vis_r = vis_kernel.check_visibility(str(g["gnb_id"]), g["position"], eid, epos)
        est = estimate_geometric_link_for_gnb(
            gnb_id=str(g["gnb_id"]),
            gnb_pos=g["position"],
            gnb_look_at=g.get("look_at", epos),
            tx_power_dbm=float(g.get("tx_power_dbm", 30.0)),
            target_id=eid,
            target_pos=epos,
            target_vel=tuple(float(x) for x in ent.get("velocity", (0.0, 0.0, 0.0))[:3]),
            vis_res=vis_r,
            reflection_candidates=(),
            codebook=codebook,
            link_budget=link_budget,
            freq_hz=freq_hz,
        )
        true_snrs.append(float(est.estimated_best_beam_snr_db))
        if est.estimated_best_beam_snr_db < outage_threshold_db:
            outage_cnt += 1

    oracle = OracleReferenceAllocator(vis_kernel=vis_kernel, refl_kernel=refl_kernel, codebook=codebook, freq_hz=freq_hz).evaluate_upper_bound(
        truth_entities=truth_entities,
        gnb_configs=gnb_configs,
    )

    n_truth = len(truth_entities)
    n_trk = len(active_tracks)
    precision = len(matches) / n_trk if n_trk > 0 else (1.0 if n_truth == 0 else 0.0)
    recall = len(matches) / n_truth if n_truth > 0 else 1.0
    pos_rmse = math.sqrt(float(np.mean([e * e for e in pos_errs]))) if pos_errs else None
    vel_rmse = math.sqrt(float(np.mean([e * e for e in vel_errs]))) if vel_errs else None

    report = MultiDroneEvaluationReport(
        timestamp_s=round(float(timestamp_s), 4),
        truth_count=n_truth,
        active_track_count=n_trk,
        matched_count=len(matches),
        track_precision=round(precision, 4),
        track_recall=round(recall, 4),
        position_rmse_m=round(pos_rmse, 4) if pos_rmse is not None else None,
        velocity_rmse_mps=round(vel_rmse, 4) if vel_rmse is not None else None,
        duplicate_track_rate=round(dup_count / max(1, n_trk), 4),
        stale_track_rate=round(len(stale_tracks) / max(1, n_trk), 4),
        identity_switch_count=id_switches,
        identity_switch_rate=round(id_switches / max(1, len(matches)), 4),
        true_mean_snr_db=round(float(np.mean(true_snrs)), 3) if true_snrs else None,
        true_min_snr_db=round(float(np.min(true_snrs)), 3) if true_snrs else None,
        true_outage_count=outage_cnt,
        oracle_mean_snr_db=oracle["oracle_mean_snr_db"],
        matches=matches,
    )
    return report, matches
