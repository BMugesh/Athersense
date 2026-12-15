"""Phase 8.6 Deterministic Safety Gate enforcing constraints, cooldowns, hysteresis, and rollback."""

from __future__ import annotations

from dataclasses import dataclass, field
import math
from typing import Any, Dict, List, Optional, Sequence

from controller.link_manager import LinkManager, LinkState


@dataclass(frozen=True)
class SafetyPolicyConfig:
    """Deterministic safety bounds that learned models may recommend within but NEVER bypass."""

    min_action_confidence: float = 0.60
    min_backup_viable_snr_db: float = 8.0
    min_return_primary_snr_db: float = 14.0
    return_hysteresis_db: float = 3.0
    return_min_dwell_steps: int = 4
    handover_hysteresis_db: float = 2.0
    gnb_switch_cost_db: float = 4.0
    beam_switch_cost_db: float = 1.5
    min_dwell_steps: int = 2
    cooldown_steps: int = 3
    critical_snr_db: float = 2.0
    reactive_snr_threshold_db: float = 10.0
    max_recovery_duration_s: float = 5.0
    require_backup_visibility_or_rf: bool = True


@dataclass(frozen=True)
class SafetyRejection:
    action: str
    gate_name: str
    reason: str


@dataclass
class SafetyDecision:
    approved: bool
    approved_action: str
    target_gnb_idx: int
    target_beam_idx: int
    rejections: List[SafetyRejection] = field(default_factory=list)
    emergency_override: bool = False
    rollback_recommended: bool = False
    audit_notes: List[str] = field(default_factory=list)


class DeterministicSafetyGate:
    """Validates every proposed recovery or predictive action against deterministic physical & protocol rules."""

    def __init__(
        self,
        gnb_ids: Sequence[str],
        policy: Optional[SafetyPolicyConfig] = None,
    ) -> None:
        self.gnb_ids = list(gnb_ids)
        self.policy = policy or SafetyPolicyConfig()

    def evaluate(
        self,
        *,
        proposed_action: str,
        target_gnb_idx: int,
        target_beam_idx: int,
        link_state: LinkState,
        link_manager: LinkManager,
        cur_snr_db: float,
        target_snr_db: float,
        prediction_confidence: float,
        backup_los_viable: Optional[bool],
        primary_los_viable: Optional[bool],
        primary_best_snr_db: Optional[float],
        recovery_elapsed_s: float = 0.0,
        comm_stale: bool = False,
        beam_snrs_available: bool = True,
        prediction_valid: bool = True,
    ) -> SafetyDecision:
        cur_g = int(link_state.serving_gnb_idx)
        cur_b = int(link_state.serving_beam_idx)
        rejections: List[SafetyRejection] = []
        notes: List[str] = []

        actual_critical = (not math.isfinite(cur_snr_db)) or (cur_snr_db < self.policy.critical_snr_db)
        recovery_timed_out = link_state.in_recovery_mode and (recovery_elapsed_s >= self.policy.max_recovery_duration_s)

        if recovery_timed_out:
            notes.append(
                f"Recovery timeout ({recovery_elapsed_s:.2f}s >= {self.policy.max_recovery_duration_s:.2f}s): forcing re-evaluation / fallback."
            )

        # 1. Missing/stale comm telemetry: allow emergency fallback ONLY if backup RF is actually known viable;
        # never perform speculative predictive handover on stale telemetry!
        if comm_stale and proposed_action in ("SWITCH_LINK", "RETURN_TO_PREFERRED"):
            rejections.append(
                SafetyRejection(
                    action=proposed_action,
                    gate_name="TELEMETRY_FRESHNESS_GATE",
                    reason="Communication telemetry is missing or stale; speculative gNB handover blocked.",
                )
            )
            return SafetyDecision(
                approved=False,
                approved_action="MAINTAIN" if not actual_critical else "RECOVERY_MODE",
                target_gnb_idx=cur_g,
                target_beam_idx=cur_b,
                rejections=rejections,
                emergency_override=actual_critical,
                audit_notes=notes,
            )

        # 1b. Invalid / OOD AI prediction must never authorize speculative proactive actions
        if (not prediction_valid) and proposed_action in ("HANDOVER_PREPARE", "SWITCH_LINK", "RETURN_TO_PREFERRED") and not actual_critical:
            rejections.append(
                SafetyRejection(
                    action=proposed_action,
                    gate_name="PREDICTION_VALIDITY_GATE",
                    reason="ML prediction marked invalid/OOD; autonomous predictive handover blocked.",
                )
            )
            return SafetyDecision(
                approved=False,
                approved_action="MAINTAIN",
                target_gnb_idx=cur_g,
                target_beam_idx=cur_b,
                rejections=rejections,
                audit_notes=notes,
            )

        # 2. HANDOVER_PREPARE is non-disruptive (no link switch executed) -> always safe when confidence >= 0.45
        if proposed_action == "HANDOVER_PREPARE":
            if prediction_confidence < 0.45:
                rejections.append(
                    SafetyRejection(
                        action="HANDOVER_PREPARE",
                        gate_name="CONFIDENCE_GATE",
                        reason=f"Prediction confidence {prediction_confidence:.2f} < 0.45 for handover preparation.",
                    )
                )
                return SafetyDecision(
                    approved=False,
                    approved_action="MAINTAIN",
                    target_gnb_idx=cur_g,
                    target_beam_idx=cur_b,
                    rejections=rejections,
                    audit_notes=notes,
                )
            return SafetyDecision(
                approved=True,
                approved_action="HANDOVER_PREPARE",
                target_gnb_idx=cur_g,
                target_beam_idx=cur_b,
                audit_notes=["Handover preparation armed without switching serving link."],
            )

        # 3. SWITCH_LINK / backup selection requires verified backup viability + confidence + cooldown/dwell
        if proposed_action == "SWITCH_LINK":
            if target_gnb_idx == cur_g:
                rejections.append(
                    SafetyRejection("SWITCH_LINK", "NO_OP_GATE", "Target gNB matches current serving gNB.")
                )
            elif not beam_snrs_available or not math.isfinite(target_snr_db):
                rejections.append(
                    SafetyRejection("SWITCH_LINK", "BACKUP_TELEMETRY_GATE", "Target link SNR missing/non-finite; unsafe handover rejected.")
                )
            elif target_snr_db < self.policy.min_backup_viable_snr_db:
                rejections.append(
                    SafetyRejection(
                        "SWITCH_LINK",
                        "BACKUP_VIABILITY_GATE",
                        f"Target link SNR {target_snr_db:.2f} dB < minimum viable {self.policy.min_backup_viable_snr_db:.2f} dB.",
                    )
                )
            elif self.policy.require_backup_visibility_or_rf and backup_los_viable is False and target_snr_db < self.policy.reactive_snr_threshold_db + 2.0:
                rejections.append(
                    SafetyRejection(
                        "SWITCH_LINK",
                        "BACKUP_OCCLUSION_GATE",
                        f"Target gNB blocked (LoS=False) with insufficient margin ({target_snr_db:.2f} dB).",
                    )
                )
            elif not actual_critical and prediction_confidence < self.policy.min_action_confidence:
                rejections.append(
                    SafetyRejection(
                        "SWITCH_LINK",
                        "CONFIDENCE_GATE",
                        f"Prediction confidence {prediction_confidence:.2f} < threshold {self.policy.min_action_confidence:.2f}.",
                    )
                )
            elif not link_manager.can_switch_gnb(link_state, emergency=actual_critical):
                rejections.append(
                    SafetyRejection(
                        "SWITCH_LINK",
                        "COOLDOWN_DWELL_GATE",
                        f"gNB cooldown/dwell active (steps_since_gnb_switch={link_state.steps_since_gnb_switch}).",
                    )
                )

            if rejections:
                return SafetyDecision(
                    approved=False,
                    approved_action="COOLDOWN_HOLD" if link_state.steps_since_gnb_switch < self.policy.cooldown_steps else "MAINTAIN",
                    target_gnb_idx=cur_g,
                    target_beam_idx=cur_b,
                    rejections=rejections,
                    audit_notes=notes,
                )
            return SafetyDecision(
                approved=True,
                approved_action="SWITCH_LINK",
                target_gnb_idx=target_gnb_idx,
                target_beam_idx=target_beam_idx,
                audit_notes=["All backup viability, confidence, and cooldown gates passed."],
            )

        # 4. RETURN_TO_PREFERRED (from backup gNB back to gNB_primary) requires verified stability + hysteresis + dwell
        if proposed_action == "RETURN_TO_PREFERRED":
            if cur_g == 0:
                rejections.append(
                    SafetyRejection("RETURN_TO_PREFERRED", "ALREADY_PRIMARY", "Already served by preferred gNB_primary.")
                )
            elif primary_los_viable is False:
                rejections.append(
                    SafetyRejection("RETURN_TO_PREFERRED", "PRIMARY_NLOS_GATE", "Primary link still geometrically occluded (NLoS).")
                )
            elif primary_best_snr_db is None or not math.isfinite(primary_best_snr_db) or primary_best_snr_db < self.policy.min_return_primary_snr_db:
                rejections.append(
                    SafetyRejection(
                        "RETURN_TO_PREFERRED",
                        "PRIMARY_QUALITY_GATE",
                        f"Primary SNR {primary_best_snr_db} < return floor {self.policy.min_return_primary_snr_db:.1f} dB.",
                    )
                )
            elif math.isfinite(cur_snr_db) and primary_best_snr_db < (cur_snr_db + self.policy.return_hysteresis_db):
                rejections.append(
                    SafetyRejection(
                        "RETURN_TO_PREFERRED",
                        "RETURN_HYSTERESIS_GATE",
                        f"Primary SNR ({primary_best_snr_db:.2f} dB) lacks +{self.policy.return_hysteresis_db:.1f} dB return hysteresis over backup ({cur_snr_db:.2f} dB).",
                    )
                )
            elif link_state.steps_since_gnb_switch < max(self.policy.cooldown_steps, self.policy.return_min_dwell_steps):
                rejections.append(
                    SafetyRejection(
                        "RETURN_TO_PREFERRED",
                        "RETURN_DWELL_GATE",
                        f"Return dwell active ({link_state.steps_since_gnb_switch} < {max(self.policy.cooldown_steps, self.policy.return_min_dwell_steps)}).",
                    )
                )

            if rejections:
                return SafetyDecision(
                    approved=False,
                    approved_action="MAINTAIN",
                    target_gnb_idx=cur_g,
                    target_beam_idx=cur_b,
                    rejections=rejections,
                    audit_notes=notes,
                )
            return SafetyDecision(
                approved=True,
                approved_action="RETURN_TO_PREFERRED",
                target_gnb_idx=0,
                target_beam_idx=target_beam_idx,
                audit_notes=["Primary link stability, LoS, hysteresis, and dwell verified for return."],
            )

        # 5. CHANGE_BEAM
        if proposed_action == "CHANGE_BEAM":
            if not link_manager.can_switch_beam(link_state, emergency=actual_critical):
                rejections.append(
                    SafetyRejection("CHANGE_BEAM", "BEAM_DWELL_GATE", "Beam dwell constraint active.")
                )
                return SafetyDecision(
                    approved=False,
                    approved_action="MAINTAIN",
                    target_gnb_idx=cur_g,
                    target_beam_idx=cur_b,
                    rejections=rejections,
                    audit_notes=notes,
                )
            if math.isfinite(cur_snr_db) and math.isfinite(target_snr_db):
                gain = target_snr_db - cur_snr_db
                if gain <= self.policy.beam_switch_cost_db and not actual_critical:
                    rejections.append(
                        SafetyRejection(
                            "CHANGE_BEAM",
                            "BEAM_HYSTERESIS_GATE",
                            f"Beam gain {gain:.2f} dB <= switching cost {self.policy.beam_switch_cost_db:.2f} dB.",
                        )
                    )
                    return SafetyDecision(
                        approved=False,
                        approved_action="MAINTAIN",
                        target_gnb_idx=cur_g,
                        target_beam_idx=cur_b,
                        rejections=rejections,
                        audit_notes=notes,
                    )
            return SafetyDecision(
                approved=True,
                approved_action="CHANGE_BEAM",
                target_gnb_idx=cur_g,
                target_beam_idx=target_beam_idx,
                audit_notes=["Beam switch satisfies dwell and switching-cost margin."],
            )

        # 6. RECOVERY_MODE / RE_EVALUATE / COOLDOWN_HOLD / MAINTAIN
        return SafetyDecision(
            approved=True,
            approved_action=proposed_action,
            target_gnb_idx=target_gnb_idx if proposed_action == "RECOVERY_MODE" else cur_g,
            target_beam_idx=target_beam_idx if proposed_action == "RECOVERY_MODE" else cur_b,
            emergency_override=actual_critical,
            rollback_recommended=recovery_timed_out,
            audit_notes=notes or [f"Action {proposed_action} permitted under safety policy."],
        )
