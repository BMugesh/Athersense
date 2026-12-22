"""Phase 8.6 Autonomous Safety-Constrained Recovery Controller."""

from __future__ import annotations

import copy
from dataclasses import asdict, dataclass, field
from enum import Enum
import math
import time
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

from controller.link_manager import LinkManager, LinkState
from network_intelligence.phase8_6.counterfactual_verifier import (
    CounterfactualVerificationResult,
    CounterfactualVerifier,
)
from network_intelligence.phase8_6.safety_gate import (
    DeterministicSafetyGate,
    SafetyDecision,
    SafetyPolicyConfig,
    SafetyRejection,
)


class RecoveryActionType(str, Enum):
    MAINTAIN = "MAINTAIN"
    CHANGE_BEAM = "CHANGE_BEAM"
    HANDOVER_PREPARE = "HANDOVER_PREPARE"
    SWITCH_LINK = "SWITCH_LINK"
    RECOVERY_MODE = "RECOVERY_MODE"
    COOLDOWN_HOLD = "COOLDOWN_HOLD"
    RE_EVALUATE = "RE_EVALUATE"
    RETURN_TO_PREFERRED = "RETURN_TO_PREFERRED"


class RecoveryState(str, Enum):
    NOMINAL = "NOMINAL"
    HANDOVER_PREPARED = "HANDOVER_PREPARED"
    FAILOVER_ACTIVE = "FAILOVER_ACTIVE"
    EMERGENCY_RECOVERY = "EMERGENCY_RECOVERY"
    COOLDOWN = "COOLDOWN"


@dataclass
class RecoveryDecisionRecord:
    """Immutable audit record for one autonomous recovery evaluation tick."""

    action_id: str
    timestamp_s: float
    step_index: int
    recovery_state: str
    proposed_action: str
    selected_action: str
    safety_approved: bool
    serving_gnb_before: str
    serving_beam_before: int
    serving_gnb_after: str
    serving_beam_after: int
    cur_snr_db: Optional[float]
    predicted_snr_db: Optional[float]
    blockage_prob: float
    prediction_confidence: float
    executed: bool
    rolled_back: bool
    rejections: List[Dict[str, str]] = field(default_factory=list)
    rationale: List[str] = field(default_factory=list)
    verification: Optional[Dict[str, Any]] = None
    latency_ms: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class AutonomousRecoveryController:
    """Safety-constrained controller orchestrating predictive handover, recovery, return, and verification."""

    def __init__(
        self,
        gnb_ids: Sequence[str],
        policy: Optional[SafetyPolicyConfig] = None,
        max_history: int = 256,
    ) -> None:
        self.gnb_ids = list(gnb_ids)
        self.policy = policy or SafetyPolicyConfig()
        self.max_history = max(16, int(max_history))
        self.link_manager = LinkManager(
            gnb_ids=self.gnb_ids,
            min_dwell_steps=self.policy.min_dwell_steps,
            cooldown_steps=self.policy.cooldown_steps,
            hysteresis_db=self.policy.handover_hysteresis_db,
        )
        self.safety_gate = DeterministicSafetyGate(self.gnb_ids, self.policy)
        self.verifier = CounterfactualVerifier()

        self.recovery_state: RecoveryState = RecoveryState.NOMINAL
        self._recovery_entered_at_s: Optional[float] = None
        self._prepared_target: Optional[Tuple[int, int]] = None
        self._action_seq: int = 0
        self._pending_verify: Optional[Dict[str, Any]] = None
        self.decision_history: List[RecoveryDecisionRecord] = []
        self.verification_history: List[CounterfactualVerificationResult] = []
        self.adaptive_margin_offset_db: float = 0.0

    def _verify_pending(
        self,
        *,
        timestamp_s: float,
        cur_snr_db: float,
        beam_snrs_t: np.ndarray,
        outage_threshold_db: float,
    ) -> Optional[CounterfactualVerificationResult]:
        if self._pending_verify is None:
            return None
        pv = self._pending_verify
        pv["steps_elapsed"] += 1

        prev_g = int(pv["prev_g"])
        prev_b = int(pv["prev_b"])
        cf_snr = float(beam_snrs_t[prev_g, prev_b]) if (0 <= prev_g < beam_snrs_t.shape[0] and 0 <= prev_b < beam_snrs_t.shape[1]) else float("nan")
        best_possible = float(np.nanmax(beam_snrs_t)) if np.any(np.isfinite(beam_snrs_t)) else float("nan")
        outage_now = (not math.isfinite(cur_snr_db)) or (cur_snr_db < outage_threshold_db)
        pv["any_outage"] = bool(pv["any_outage"] or outage_now)

        if math.isfinite(cur_snr_db) and math.isfinite(cf_snr):
            inst_gain = cur_snr_db - cf_snr
            pv["best_cf_gain"] = inst_gain if pv["best_cf_gain"] is None else max(pv["best_cf_gain"], inst_gain)

        if pv["action_type"] in ("SWITCH_LINK", "RETURN_TO_PREFERRED") and not outage_now and pv["steps_elapsed"] < pv["horizon_steps"]:
            return None

        self._pending_verify = None
        res = self.verifier.verify(
            action_id=pv["action_id"],
            action_type=pv["action_type"],
            issued_at_s=pv["issued_at_s"],
            verified_at_s=timestamp_s,
            pre_action_snr_db=pv["pre_snr"],
            expected_snr_db=pv["expected_snr"],
            actual_snr_db=cur_snr_db if math.isfinite(cur_snr_db) else None,
            counterfactual_snr_db=cf_snr if math.isfinite(cf_snr) else None,
            switching_cost_db=pv["switching_cost_db"],
            outage_threshold_db=outage_threshold_db,
            any_outage_during_window=pv["any_outage"],
            best_counterfactual_gain_db=pv["best_cf_gain"],
            best_possible_snr_db=best_possible if math.isfinite(best_possible) else None,
        )
        pv["record"].verification = res.to_dict()
        self.verification_history.append(res)

        # Gate adaptive margin updates strictly on verified outcomes
        if res.verified_for_learning and pv["action_type"] == "SWITCH_LINK":
            if res.outcome_label == "REGRESSED":
                self.adaptive_margin_offset_db = min(4.0, round(self.adaptive_margin_offset_db + 0.75, 3))
            elif res.outcome_label == "IMPROVED" and self.adaptive_margin_offset_db > 0.0:
                self.adaptive_margin_offset_db = max(0.0, round(self.adaptive_margin_offset_db - 0.25, 3))
        return res

    def step(
        self,
        *,
        link_state: LinkState,
        step_index: int,
        timestamp_s: float,
        beam_snrs_t: np.ndarray,
        prediction: Dict[str, Any],
        primary_los_viable: Optional[bool] = None,
        backup_los_viable: Optional[bool] = None,
        comm_stale: bool = False,
        outage_threshold_db: float = 0.0,
        execute_actions: bool = True,
        inject_exec_failure: bool = False,
    ) -> RecoveryDecisionRecord:
        t0 = time.perf_counter()
        cur_g = int(link_state.serving_gnb_idx)
        cur_b = int(link_state.serving_beam_idx)
        cur_snr = float(beam_snrs_t[cur_g, cur_b]) if np.any(np.isfinite(beam_snrs_t)) else float("nan")

        # 1. Verify prior pending action outcome
        self._verify_pending(
            timestamp_s=timestamp_s,
            cur_snr_db=cur_snr,
            beam_snrs_t=beam_snrs_t,
            outage_threshold_db=outage_threshold_db,
        )

        # 2. Extract predictive & link candidates (respect explicit validity & 0.0 confidence)
        pred_valid = bool(prediction.get("valid", True))
        raw_blk = prediction.get("blockage_prob")
        raw_deg = prediction.get("degradation_prob")
        raw_out = prediction.get("outage_prob")
        blk_p = float(raw_blk) if (pred_valid and raw_blk is not None and math.isfinite(float(raw_blk))) else 0.0
        deg_p = float(raw_deg) if (pred_valid and raw_deg is not None and math.isfinite(float(raw_deg))) else 0.0
        out_p = float(raw_out) if (pred_valid and raw_out is not None and math.isfinite(float(raw_out))) else 0.0
        pred_snr = prediction.get("predicted_snr_db") if pred_valid else None
        raw_conf = prediction.get("confidence")
        pred_conf = float(raw_conf) if (raw_conf is not None and math.isfinite(float(raw_conf))) else 0.5
        if not pred_valid:
            pred_conf = min(pred_conf, 0.0)
        blk_thr = float(prediction.get("blockage_threshold") if prediction.get("blockage_threshold") is not None else 0.40)

        finite_all = np.any(np.isfinite(beam_snrs_t))
        best_cur_b = int(np.nanargmax(beam_snrs_t[cur_g])) if np.any(np.isfinite(beam_snrs_t[cur_g])) else cur_b
        best_cur_snr = float(beam_snrs_t[cur_g, best_cur_b]) if np.any(np.isfinite(beam_snrs_t[cur_g])) else float("nan")

        best_alt_g = cur_g
        best_alt_b = cur_b
        best_alt_snr = -1e9
        for g_idx in range(len(self.gnb_ids)):
            if g_idx == cur_g or not np.any(np.isfinite(beam_snrs_t[g_idx])):
                continue
            b_idx = int(np.nanargmax(beam_snrs_t[g_idx]))
            val = float(beam_snrs_t[g_idx, b_idx])
            if val > best_alt_snr:
                best_alt_snr = val
                best_alt_g = g_idx
                best_alt_b = b_idx

        prim_best_b = int(np.nanargmax(beam_snrs_t[0])) if np.any(np.isfinite(beam_snrs_t[0])) else 0
        prim_best_snr = float(beam_snrs_t[0, prim_best_b]) if np.any(np.isfinite(beam_snrs_t[0])) else None

        recovery_elapsed_s = (
            max(0.0, timestamp_s - self._recovery_entered_at_s)
            if (self._recovery_entered_at_s is not None and link_state.in_recovery_mode)
            else 0.0
        )

        # 3. Propose candidate action (learned prediction recommends, safety gate adjudicates)
        proposed_action = RecoveryActionType.MAINTAIN.value
        prop_g = cur_g
        prop_b = cur_b
        prop_snr = cur_snr
        rationale: List[str] = []
        if not pred_valid:
            rationale.append(f"Invalid/OOD AI prediction ({prediction.get('invalid_reason', 'invalid')}) ignored; relying on deterministic safety rules.")

        critical_now = (not math.isfinite(cur_snr)) or (cur_snr < self.policy.critical_snr_db)
        imminent_blockage = pred_valid and (cur_g == 0) and (blk_p >= blk_thr or deg_p >= 0.55 or out_p >= 0.50)

        if link_state.in_recovery_mode and recovery_elapsed_s >= self.policy.max_recovery_duration_s:
            proposed_action = RecoveryActionType.RE_EVALUATE.value
            rationale.append(f"Recovery timeout ({recovery_elapsed_s:.2f}s) triggered re-evaluation.")
        elif critical_now:
            proposed_action = RecoveryActionType.RECOVERY_MODE.value
            if best_alt_g != cur_g and best_alt_snr > best_cur_snr + self.policy.handover_hysteresis_db:
                prop_g, prop_b, prop_snr = best_alt_g, best_alt_b, best_alt_snr
                rationale.append(f"Critical SNR ({cur_snr:.2f} dB): emergency failover to {self.gnb_ids[prop_g]} B{prop_b:02d}.")
            elif best_cur_b != cur_b and best_cur_snr > cur_snr + 0.5:
                prop_g, prop_b, prop_snr = cur_g, best_cur_b, best_cur_snr
                rationale.append(f"Critical SNR ({cur_snr:.2f} dB): emergency beam switch to B{prop_b:02d}.")
            else:
                rationale.append(f"Critical SNR ({cur_snr:.2f} dB): holding best available beam.")
        elif cur_g != 0 and prim_best_snr is not None and (primary_los_viable is not False) and prim_best_snr >= self.policy.min_return_primary_snr_db:
            proposed_action = RecoveryActionType.RETURN_TO_PREFERRED.value
            prop_g, prop_b, prop_snr = 0, prim_best_b, prim_best_snr
            rationale.append(f"Primary link recovered ({prim_best_snr:.2f} dB, LoS={primary_los_viable}): proposing return to preferred gNB_primary.")
        elif imminent_blockage or (math.isfinite(cur_snr) and cur_snr < self.policy.reactive_snr_threshold_db):
            eff_cost = self.policy.gnb_switch_cost_db + self.policy.handover_hysteresis_db + self.adaptive_margin_offset_db
            if cur_g == 0 and blk_p >= blk_thr:
                eff_cost = 1.5 + self.adaptive_margin_offset_db
            if best_alt_g != cur_g and best_alt_snr >= self.policy.min_backup_viable_snr_db and (best_alt_snr - cur_snr) > eff_cost:
                proposed_action = RecoveryActionType.SWITCH_LINK.value
                prop_g, prop_b, prop_snr = best_alt_g, best_alt_b, best_alt_snr
                rationale.append(
                    f"Predicted risk (P_blk={blk_p:.2f}, P_deg={deg_p:.2f}): proposing handover to {self.gnb_ids[prop_g]} B{prop_b:02d} ({prop_snr:.2f} dB)."
                )
            elif cur_g == 0 and blk_p >= 0.30 and best_alt_g != cur_g:
                proposed_action = RecoveryActionType.HANDOVER_PREPARE.value
                self._prepared_target = (best_alt_g, best_alt_b)
                rationale.append(f"Early blockage risk (P_blk={blk_p:.2f}): arming handover preparation toward {self.gnb_ids[best_alt_g]}.")
            elif best_cur_b != cur_b and math.isfinite(best_cur_snr) and (best_cur_snr - cur_snr) > self.policy.beam_switch_cost_db:
                proposed_action = RecoveryActionType.CHANGE_BEAM.value
                prop_g, prop_b, prop_snr = cur_g, best_cur_b, best_cur_snr
                rationale.append(f"Beam B{prop_b:02d} offers +{prop_snr - cur_snr:.2f} dB gain.")
        elif best_cur_b != cur_b and math.isfinite(best_cur_snr) and math.isfinite(cur_snr) and (best_cur_snr - cur_snr) > self.policy.beam_switch_cost_db + 0.5:
            proposed_action = RecoveryActionType.CHANGE_BEAM.value
            prop_g, prop_b, prop_snr = cur_g, best_cur_b, best_cur_snr
            rationale.append(f"Proactive beam alignment to B{prop_b:02d} (+{prop_snr - cur_snr:.2f} dB).")
        else:
            rationale.append(f"Serving link {self.gnb_ids[cur_g]} B{cur_b:02d} ({cur_snr:.2f} dB) nominal.")

        # 4. Deterministic Safety Gate adjudication
        safety_dec: SafetyDecision = self.safety_gate.evaluate(
            proposed_action=proposed_action,
            target_gnb_idx=prop_g,
            target_beam_idx=prop_b,
            link_state=link_state,
            link_manager=self.link_manager,
            cur_snr_db=cur_snr,
            target_snr_db=prop_snr,
            prediction_confidence=pred_conf,
            backup_los_viable=backup_los_viable,
            primary_los_viable=primary_los_viable,
            primary_best_snr_db=prim_best_snr,
            recovery_elapsed_s=recovery_elapsed_s,
            comm_stale=comm_stale,
            beam_snrs_available=finite_all,
            prediction_valid=pred_valid,
        )
        rationale.extend(safety_dec.audit_notes)
        for rej in safety_dec.rejections:
            rationale.append(f"Safety rejected {rej.action} [{rej.gate_name}]: {rej.reason}")

        final_action = safety_dec.approved_action
        final_g = safety_dec.target_gnb_idx
        final_b = safety_dec.target_beam_idx

        # 5. Execute with atomic rollback protection
        self._action_seq += 1
        action_id = f"rec_{self._action_seq:05d}"
        executed = False
        rolled_back = False
        before_gnb = self.gnb_ids[cur_g]

        if execute_actions:
            ckpt = copy.deepcopy(link_state)
            try:
                if inject_exec_failure:
                    raise RuntimeError("Injected execution failure for rollback verification")

                if final_action in (
                    RecoveryActionType.CHANGE_BEAM.value,
                    RecoveryActionType.SWITCH_LINK.value,
                    RecoveryActionType.RETURN_TO_PREFERRED.value,
                    RecoveryActionType.RECOVERY_MODE.value,
                ):
                    lm_action = "SWITCH_LINK" if final_action == RecoveryActionType.RETURN_TO_PREFERRED.value else final_action
                    self.link_manager.apply_action(
                        link_state,
                        action=lm_action,
                        target_gnb_idx=final_g,
                        target_beam_idx=final_b,
                        reason="; ".join(rationale[:2]),
                        step_idx=step_index,
                        timestamp_s=timestamp_s,
                        measured_snr_db=cur_snr if math.isfinite(cur_snr) else float("nan"),
                    )
                    if final_action == RecoveryActionType.RECOVERY_MODE.value:
                        self.recovery_state = RecoveryState.EMERGENCY_RECOVERY
                        if self._recovery_entered_at_s is None:
                            self._recovery_entered_at_s = timestamp_s
                    elif final_action == RecoveryActionType.SWITCH_LINK.value:
                        self.recovery_state = RecoveryState.FAILOVER_ACTIVE
                        self._recovery_entered_at_s = timestamp_s
                    elif final_action == RecoveryActionType.RETURN_TO_PREFERRED.value:
                        self.recovery_state = RecoveryState.NOMINAL
                        self._recovery_entered_at_s = None
                    executed = True
                else:
                    self.link_manager.apply_action(
                        link_state,
                        action="MAINTAIN",
                        target_gnb_idx=cur_g,
                        target_beam_idx=cur_b,
                        reason="; ".join(rationale[:2]),
                        step_idx=step_index,
                        timestamp_s=timestamp_s,
                        measured_snr_db=cur_snr if math.isfinite(cur_snr) else float("nan"),
                    )
                    if final_action == RecoveryActionType.HANDOVER_PREPARE.value:
                        self.recovery_state = RecoveryState.HANDOVER_PREPARED
                    elif final_action == RecoveryActionType.COOLDOWN_HOLD.value:
                        self.recovery_state = RecoveryState.COOLDOWN
                    elif final_action == RecoveryActionType.RE_EVALUATE.value:
                        link_state.in_recovery_mode = False
                        self._recovery_entered_at_s = None
                        self.recovery_state = RecoveryState.NOMINAL
                    executed = final_action != RecoveryActionType.MAINTAIN.value
            except Exception as exc:
                link_state.__dict__.update(ckpt.__dict__)
                rolled_back = True
                executed = False
                rationale.append(f"Execution failed ({exc}); LinkState atomically rolled back.")

        rec = RecoveryDecisionRecord(
            action_id=action_id,
            timestamp_s=round(float(timestamp_s), 4),
            step_index=int(step_index),
            recovery_state=self.recovery_state.value,
            proposed_action=proposed_action,
            selected_action=final_action,
            safety_approved=safety_dec.approved,
            serving_gnb_before=before_gnb,
            serving_beam_before=cur_b,
            serving_gnb_after=self.gnb_ids[link_state.serving_gnb_idx],
            serving_beam_after=int(link_state.serving_beam_idx),
            cur_snr_db=round(cur_snr, 3) if math.isfinite(cur_snr) else None,
            predicted_snr_db=round(float(pred_snr), 3) if pred_snr is not None and math.isfinite(float(pred_snr)) else None,
            blockage_prob=round(blk_p, 4),
            prediction_confidence=round(pred_conf, 4),
            executed=executed,
            rolled_back=rolled_back,
            rejections=[{"action": r.action, "gate": r.gate_name, "reason": r.reason} for r in safety_dec.rejections],
            rationale=rationale,
            verification=None,
            latency_ms=round((time.perf_counter() - t0) * 1000.0, 4),
        )
        self.decision_history.append(rec)
        if len(self.decision_history) > self.max_history:
            del self.decision_history[: -self.max_history]
        if len(self.verification_history) > self.max_history:
            del self.verification_history[: -self.max_history]

        if executed and final_action in (
            RecoveryActionType.CHANGE_BEAM.value,
            RecoveryActionType.SWITCH_LINK.value,
            RecoveryActionType.RETURN_TO_PREFERRED.value,
            RecoveryActionType.RECOVERY_MODE.value,
        ):
            sw_cost = (
                self.policy.gnb_switch_cost_db
                if final_action in ("SWITCH_LINK", "RETURN_TO_PREFERRED", "RECOVERY_MODE") and final_g != cur_g
                else self.policy.beam_switch_cost_db
            )
            self._pending_verify = {
                "action_id": action_id,
                "action_type": final_action,
                "issued_at_s": timestamp_s,
                "pre_snr": cur_snr if math.isfinite(cur_snr) else None,
                "expected_snr": prop_snr if math.isfinite(prop_snr) else None,
                "prev_g": cur_g,
                "prev_b": cur_b,
                "switching_cost_db": sw_cost,
                "steps_elapsed": 0,
                "horizon_steps": 4 if final_action in ("SWITCH_LINK", "RETURN_TO_PREFERRED") else 1,
                "best_cf_gain": None,
                "any_outage": False,
                "record": rec,
            }

        return rec
