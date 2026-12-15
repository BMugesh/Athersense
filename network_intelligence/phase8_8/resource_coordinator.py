"""Phase 8.8 Coordinated Multi-Drone, Multi-gNB Resource Intelligence."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
import math
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

from controller.beam_manager import BeamCodebook
from network_intelligence.phase8_5.geometry import GeometricVisibilityKernel, VisibilityStatus


class DronePriority(str, Enum):
    EMERGENCY = "EMERGENCY"
    HIGH = "HIGH"
    NOMINAL = "NOMINAL"


def _reject_truth_leakage(entities: Sequence[Dict[str, Any]]) -> None:
    """Enforce Phase 9.2 operational boundary: reject simulator truth entities."""
    for idx, ent in enumerate(entities):
        if not isinstance(ent, dict):
            continue
        prov = str(ent.get("provenance", "")).lower()
        if "ground_truth" in prov or "simulator_truth" in prov:
            raise ValueError(f"ground_truth_leakage_detected at entities[{idx}].provenance={prov}")
        for k in ent.keys():
            kl = str(k).lower()
            if "truth" in kl or "oracle" in kl:
                raise ValueError(f"ground_truth_leakage_detected at entities[{idx}].{k}")
        if "state_source" not in ent and "provenance" not in ent and "waypoints_remaining" in ent:
            raise ValueError(f"ground_truth_leakage_detected: raw truth entity dict passed at entities[{idx}]")


@dataclass(frozen=True)
class DroneLinkAssignment:
    """Coordinated association, beam allocation, and sensing cadence for one UAV."""

    entity_id: str
    serving_gnb_id: str
    allocated_beam_idx: int
    allocated_beam_label: str
    priority: str
    sensing_cadence: str  # "PRIORITY_HIGH_CONF" | "NOMINAL_4HZ"
    geom_los: bool
    estimated_fspl_db: float
    estimated_link_margin_db: float
    congestion_offloaded: bool
    provenance: str = "geometric_estimate"
    rationale: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class CoordinatedResourceAllocator:
    """Allocates gNBs, DFT codebook beams, and ISAC sensing cadence with congestion & priority awareness."""

    def __init__(
        self,
        visibility_kernel: Optional[GeometricVisibilityKernel] = None,
        codebook: Optional[BeamCodebook] = None,
        freq_hz: float = 28e9,
    ) -> None:
        self.vis = visibility_kernel or GeometricVisibilityKernel()
        self.codebook = codebook or BeamCodebook()
        self.freq_hz = float(freq_hz)
        self._lam_m = 299_792_458.0 / self.freq_hz
        self._prev_serving: Dict[str, str] = {}

    def _estimate_link_score(
        self,
        gnb: Dict[str, Any],
        entity_pos: Sequence[float],
    ) -> Tuple[bool, float, float, int, str]:
        g_pos = np.asarray(gnb["position"], dtype=np.float64)
        e_pos = np.asarray(entity_pos[:3], dtype=np.float64)
        look_at = np.asarray(gnb.get("look_at", [0.0, 60.0, 10.0]), dtype=np.float64)
        res = self.vis.check_visibility(str(gnb["gnb_id"]), g_pos, "uav", e_pos)
        is_los = res.status == VisibilityStatus.LOS
        dist = max(1.0, float(res.path_distance_m or np.linalg.norm(e_pos - g_pos)))
        fspl_db = 20.0 * math.log10(4.0 * math.pi * dist / self._lam_m)

        # Estimate best aligned codebook beam azimuth/zenith from gNB boresight to drone
        bore = look_at - g_pos
        rel = e_pos - g_pos
        az_bore = math.degrees(math.atan2(bore[1], bore[0]))
        az_rel = math.degrees(math.atan2(rel[1], rel[0]))
        d_az = ((az_rel - az_bore + 180.0) % 360.0) - 180.0
        horiz = max(1e-3, math.hypot(rel[0], rel[1]))
        zen_rel = 90.0 - math.degrees(math.atan2(rel[2], horiz))

        best_b = min(
            self.codebook.beams,
            key=lambda b: abs(b.azimuth_deg - d_az) + 0.5 * abs(b.zenith_deg - zen_rel),
        )
        ang_err = abs(best_b.azimuth_deg - d_az)
        # Geometric link margin proxy (tx_power + array gain - fspl - nlos_loss - pointing_loss + noise floor ref)
        tx_p = float(gnb.get("tx_power_dbm", 30.0))
        nlos_pen = 0.0 if is_los else 18.0
        point_pen = min(8.0, 0.12 * ang_err)
        margin_db = (tx_p + 12.0 - fspl_db) - (-97.0) - nlos_pen - point_pen
        return is_los, fspl_db, margin_db, best_b.beam_id, best_b.label

    def allocate_nearest_baseline(
        self,
        *,
        entities: Sequence[Dict[str, Any]],
        gnbs: Sequence[Dict[str, Any]],
    ) -> List[DroneLinkAssignment]:
        """Deterministic nearest-available-gNB baseline (no congestion or LoS balancing)."""
        _reject_truth_leakage(entities)
        avail_gnbs = [g for g in gnbs if g.get("available", True) and g.get("health", "ONLINE") != "OUTAGE"]
        if not avail_gnbs:
            return []
        out: List[DroneLinkAssignment] = []
        for ent in entities:
            eid = str(ent["entity_id"])
            ep = ent["position"]
            nearest = min(avail_gnbs, key=lambda g: math.dist(g["position"], ep))
            is_los, fspl, margin, bid, blab = self._estimate_link_score(nearest, ep)
            out.append(
                DroneLinkAssignment(
                    entity_id=eid,
                    serving_gnb_id=str(nearest["gnb_id"]),
                    allocated_beam_idx=bid,
                    allocated_beam_label=blab,
                    priority=DronePriority.NOMINAL.value,
                    sensing_cadence="NOMINAL_4HZ",
                    geom_los=is_los,
                    estimated_fspl_db=round(fspl, 2),
                    estimated_link_margin_db=round(margin, 2),
                    congestion_offloaded=False,
                    rationale="Nearest available gNB baseline.",
                )
            )
        return out

    def allocate_coordinated(
        self,
        *,
        entities: Sequence[Dict[str, Any]],
        gnbs: Sequence[Dict[str, Any]],
        track_uncertainties: Optional[Dict[str, float]] = None,
        priorities: Optional[Dict[str, DronePriority]] = None,
        hysteresis_db: float = 2.0,
    ) -> List[DroneLinkAssignment]:
        """Priority- and congestion-aware gNB, beam, and sensing cadence allocation."""
        _reject_truth_leakage(entities)
        avail_gnbs = [g for g in gnbs if g.get("available", True) and g.get("health", "ONLINE") != "OUTAGE"]
        if not avail_gnbs or not entities:
            return []

        cap_map = {str(g["gnb_id"]): int(g.get("max_drones", 2)) for g in avail_gnbs}
        load_map = {str(g["gnb_id"]): 0 for g in avail_gnbs}
        unc_map = track_uncertainties or {}
        prio_map = priorities or {}

        # Rank entities by priority (EMERGENCY > HIGH > NOMINAL) so critical UAVs get first pick
        prio_order = {DronePriority.EMERGENCY: 0, DronePriority.HIGH: 1, DronePriority.NOMINAL: 2}
        scored_ents: List[Tuple[int, str, Dict[str, Any], List[Tuple[float, Dict[str, Any], bool, float, float, int, str]]]] = []

        for ent in entities:
            eid = str(ent["entity_id"])
            ep = ent["position"]
            pr = prio_map.get(eid, DronePriority.NOMINAL)
            cands: List[Tuple[float, Dict[str, Any], bool, float, float, int, str]] = []
            prev_g = self._prev_serving.get(eid)
            for g in avail_gnbs:
                gid = str(g["gnb_id"])
                is_los, fspl, margin, bid, blab = self._estimate_link_score(g, ep)
                hyst_bonus = hysteresis_db if gid == prev_g else 0.0
                score = margin + hyst_bonus + (4.0 if is_los else -6.0)
                cands.append((score, g, is_los, fspl, margin, bid, blab))
            cands.sort(key=lambda x: x[0], reverse=True)
            # Elevate priority automatically if best link margin is tight or drone is NLoS
            if pr == DronePriority.NOMINAL and cands and not cands[0][2]:
                pr = DronePriority.HIGH
            scored_ents.append((prio_order[pr], eid, ent, cands))

        scored_ents.sort(key=lambda x: (x[0], x[1]))

        assignments: List[DroneLinkAssignment] = []
        for p_rank, eid, ent, cands in scored_ents:
            pr_label = [k for k, v in prio_order.items() if v == p_rank][0].value
            chosen = None
            offloaded = False
            for idx, item in enumerate(cands):
                gid = str(item[1]["gnb_id"])
                if load_map[gid] < cap_map[gid]:
                    chosen = item
                    offloaded = idx > 0
                    break
            if chosen is None:
                # All gNBs at soft cap -> fall back to highest-score gNB
                chosen = cands[0]

            _, g_obj, is_los, fspl, margin, bid, blab = chosen
            gid = str(g_obj["gnb_id"])
            load_map[gid] += 1
            self._prev_serving[eid] = gid

            unc = float(unc_map.get(f"TRK_{eid}", unc_map.get(eid, 1.0)))
            cadence = "PRIORITY_HIGH_CONF" if (not is_los or unc >= 2.5 or pr_label != DronePriority.NOMINAL.value) else "NOMINAL_4HZ"
            rationale = (
                f"Offloaded from congested {cands[0][1]['gnb_id']} to {gid} ({'LoS' if is_los else 'NLoS'}, margin={margin:.1f} dB)."
                if offloaded
                else f"Assigned {gid} B{bid:02d} ({'LoS' if is_los else 'NLoS'}, margin={margin:.1f} dB, prio={pr_label})."
            )
            assignments.append(
                DroneLinkAssignment(
                    entity_id=eid,
                    serving_gnb_id=gid,
                    allocated_beam_idx=bid,
                    allocated_beam_label=blab,
                    priority=pr_label,
                    sensing_cadence=cadence,
                    geom_los=is_los,
                    estimated_fspl_db=round(fspl, 2),
                    estimated_link_margin_db=round(margin, 2),
                    congestion_offloaded=offloaded,
                    rationale=rationale,
                )
            )
        assignments.sort(key=lambda a: a.entity_id)
        return assignments
