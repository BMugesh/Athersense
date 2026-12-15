"""Phase 8.4.7 controlled safety, ghost filtering, warning taxonomy & counterfactual verification."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

from sensing.fusion.track_fusion import FusedTrackSnapshot
from sensing.ground_truth.visibility_checker import VisibilityChecker
from sensing.phase8_3_1.hardened_advisory import HardenedSensingAdvisory


@dataclass
class TrackSafetyAssessment:
    """Result of physical geometric consistency check on fused tracks."""

    valid_tracks: List[FusedTrackSnapshot]
    rejected_ghost_ids: List[str]
    rejection_reasons: Dict[str, str]


def filter_and_rank_tracks(
    tracks: Sequence[FusedTrackSnapshot],
    vis_checker: Optional[VisibilityChecker] = None,
    primary_pos: Optional[Sequence[float]] = None,
    backup_pos: Optional[Sequence[float]] = None,
) -> TrackSafetyAssessment:
    """Rank tracks by multi-sensor agreement and reject physically occluded single-sensor ghosts.

    A single-sensor track (PRIMARY_ONLY or BACKUP_ONLY) whose estimated 3D position has
    no geometric line-of-sight to its *own* reporting sensor (e.g. a two-bounce multipath echo
    projected behind a building) is flagged as a suspected multipath ghost and excluded from
    driving blockage advisories or handover decisions.
    """
    if not tracks:
        return TrackSafetyAssessment([], [], {})

    p_pos = np.asarray(primary_pos, dtype=np.float64) if primary_pos is not None else None
    b_pos = np.asarray(backup_pos, dtype=np.float64) if backup_pos is not None else None

    valid: List[FusedTrackSnapshot] = []
    rejected_ids: List[str] = []
    reasons: Dict[str, str] = {}

    has_confirmed_dual = any(
        t.status == "CONFIRMED" and t.sensor_contribution == "BOTH" for t in tracks
    )

    for trk in tracks:
        pos = np.array([[trk.est_x_m, trk.est_y_m, max(0.5, trk.est_z_m)]], dtype=np.float64)
        contrib = trk.sensor_contribution

        # 1. Geometric visibility consistency against reporting sensor
        if vis_checker is not None and trk.status == "CONFIRMED":
            if contrib == "PRIMARY_ONLY" and p_pos is not None:
                los_p = bool(vis_checker.check_visibility_batch(p_pos, pos)[0]["gt_los_visible"])
                if not los_p and trk.age_frames <= 8:
                    rejected_ids.append(trk.track_id)
                    reasons[trk.track_id] = "PRIMARY_ONLY track occluded from primary sensor (suspected multipath ghost)"
                    continue
            elif contrib == "BACKUP_ONLY" and b_pos is not None:
                los_b = bool(vis_checker.check_visibility_batch(b_pos, pos)[0]["gt_los_visible"])
                if not los_b:
                    rejected_ids.append(trk.track_id)
                    reasons[trk.track_id] = "BACKUP_ONLY track occluded from backup sensor (suspected multipath ghost)"
                    continue

        # 2. High-uncertainty unconfirmed single-sensor track when a BOTH-sensor track exists
        if has_confirmed_dual and contrib in ("BACKUP_ONLY", "PRIMARY_ONLY") and trk.pos_std_m > 10.0:
            rejected_ids.append(trk.track_id)
            reasons[trk.track_id] = f"High-uncertainty ({trk.pos_std_m:.1f} m) single-sensor track suppressed alongside dual-node lock"
            continue

        valid.append(trk)

    def _score(t: FusedTrackSnapshot) -> Tuple[int, int, float]:
        status_rank = 2 if t.status == "CONFIRMED" else (1 if t.status == "LOST" else 0)
        contrib_rank = {"BOTH": 3, "PRIMARY_ONLY": 2, "BACKUP_ONLY": 1, "COASTING": 0}.get(t.sensor_contribution, 0)
        quality = float(t.confidence) / max(float(t.pos_std_m), 0.5)
        return (status_rank, contrib_rank, quality)

    valid.sort(key=_score, reverse=True)
    return TrackSafetyAssessment(valid_tracks=valid, rejected_ghost_ids=rejected_ids, rejection_reasons=reasons)


def apply_rf_geometry_consistency(
    adv: HardenedSensingAdvisory,
    track: FusedTrackSnapshot,
    vis_checker: Optional[VisibilityChecker],
    primary_pos: Optional[Sequence[float]],
    primary_best_snr_db: Optional[float],
    deg_prob: float,
) -> HardenedSensingAdvisory:
    """Suppress post-corner EKF shadow-lag false warnings contradicted by strong LoS RF SNR.

    After a sharp 90-degree turn out of a building shadow, EKF momentum can momentarily leave
    the estimated track behind the building corner (`vis_now == False`) even though the real
    UAV has already re-entered full LoS (`primary_best_snr_db >= 20 dB`, `deg_prob < 0.25`).
    """
    if (
        adv.advisory_state != "CAUTION"
        or vis_checker is None
        or primary_pos is None
        or primary_best_snr_db is None
        or not np.isfinite(primary_best_snr_db)
    ):
        return adv

    if primary_best_snr_db < 20.0 or deg_prob >= 0.25:
        return adv

    p_pos = np.asarray(primary_pos, dtype=np.float64)
    cur_pt = np.array([[track.est_x_m, track.est_y_m, max(0.5, track.est_z_m)]], dtype=np.float64)
    vis_now = bool(vis_checker.check_visibility_batch(p_pos, cur_pt)[0]["gt_los_visible"])
    if not vis_now:
        return HardenedSensingAdvisory(
            timestamp_s=adv.timestamp_s,
            track_id=adv.track_id,
            advisory_state="NORMAL",
            predicted_pos_m=adv.predicted_pos_m,
            horizon_s=adv.horizon_s,
            predicted_blockage_prob=0.0,
            prediction_uncertainty_m=adv.prediction_uncertainty_m,
            estimated_time_to_blockage_s=None,
            primary_link_degradation_forecast=adv.primary_link_degradation_forecast,
            backup_link_quality_prob=adv.backup_link_quality_prob,
            backup_link_snr_db=adv.backup_link_snr_db,
            handover_margin_db=adv.handover_margin_db,
            switching_cooldown_s=adv.switching_cooldown_s,
            advisory_confidence=adv.advisory_confidence,
            source_sensor_info=adv.source_sensor_info,
            handover_recommended=False,
            reason=(
                f"NORMAL (RF-geometry consistency): primary SNR={primary_best_snr_db:.1f} dB & "
                f"deg_p={deg_prob:.2f} contradict EKF corner-lag shadow ({track.track_id})."
            ),
        )
    return adv


def evaluate_warning_taxonomy(
    frames: Sequence[Dict[str, Any]],
    raw_los: np.ndarray,
    horizon_frames: int = 6,
) -> Dict[str, Any]:
    """Compute consistent per-frame AND event-level blockage warning metrics.

    Distinguishes:
      1. true_positive_pre_blockage_frames (LoS=True now, NLoS begins within horizon)
      2. in_blockage_monitoring_frames (LoS=False already at warning time)
      3. false_positive_frames (LoS=True now and stays True across horizon; no handover prevented it)
      4. late_warning_episodes (blockage episode occurred before any pre-blockage warning)
      5. duplicate_warning_frames (repeated pre-blockage frames for same episode)
      6. non_actionable_backup_warnings (warning issued when backup_los_prob < 0.60)
    """
    n_t = len(raw_los)
    episodes: List[Tuple[int, int]] = []
    in_ep = False
    ep_start = 0
    for i, los in enumerate(raw_los):
        if not los and not in_ep:
            in_ep = True
            ep_start = i
        elif los and in_ep:
            in_ep = False
            episodes.append((ep_start, i - 1))
    if in_ep:
        episodes.append((ep_start, n_t - 1))

    tp_pre = fp_no_blk = in_blk_mon = non_actionable = 0
    warned_episodes = set()
    duplicate_pre = 0
    lead_times_pre_s: List[float] = []

    for fr in frames:
        fid = int(fr["frame_id"])
        adv = fr.get("advisory_state")
        if adv not in ("CAUTION", "CRITICAL"):
            continue
        if float(fr.get("backup_los_prob") or 0.0) < 0.60:
            non_actionable += 1

        if not bool(raw_los[fid]):
            in_blk_mon += 1
            continue

        fut_end = min(n_t, fid + horizon_frames)
        fut_nlos_indices = [j for j in range(fid + 1, fut_end) if not bool(raw_los[j])]
        if fut_nlos_indices:
            tp_pre += 1
            first_nlos = fut_nlos_indices[0]
            # Map to episode
            for e_idx, (es, ee) in enumerate(episodes):
                if es <= first_nlos <= ee:
                    if e_idx in warned_episodes:
                        duplicate_pre += 1
                    else:
                        warned_episodes.add(e_idx)
                        lead_times_pre_s.append((es - fid) * 0.25)
                    break
        else:
            fp_no_blk += 1

    late_episodes = max(0, len(episodes) - len(warned_episodes))
    total_pre_and_fp = tp_pre + fp_no_blk
    total_all_warn = tp_pre + in_blk_mon + fp_no_blk
    return {
        "physical_blockage_episodes": len(episodes),
        "warned_episodes": len(warned_episodes),
        "late_episodes": late_episodes,
        "true_positive_pre_blockage_frames": tp_pre,
        "duplicate_pre_blockage_frames": duplicate_pre,
        "in_blockage_monitoring_frames": in_blk_mon,
        "false_positive_frames": fp_no_blk,
        "non_actionable_backup_warnings": non_actionable,
        "per_frame_false_warning_rate_all": round(fp_no_blk / max(total_all_warn, 1), 3) if total_all_warn > 0 else 0.0,
        "pre_blockage_false_warning_rate": round(fp_no_blk / max(total_pre_and_fp, 1), 3) if total_pre_and_fp > 0 else 0.0,
        "event_episode_recall": round(len(warned_episodes) / max(len(episodes), 1), 3) if episodes else 1.0,
        "true_lead_times_s": lead_times_pre_s,
    }
