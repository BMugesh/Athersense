"""Phase 9.3.3 Systematic Memory & Resource Stability Layer (Stage C).

Provides explicit retention policies, bounded buffer enforcement, idempotent
session cleanup, context-manager resource scoping, and multi-session isolation
without deleting active tracks or pending valid work.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
import gc
import threading
from typing import Any, Dict, Optional


@dataclass(frozen=True)
class ResourceBoundPolicy:
    max_link_history: int = 128
    max_recovery_history: int = 256
    max_verification_history: int = 256
    max_audit_log: int = 256
    max_past_history: int = 32
    max_verification_jobs: int = 256
    max_telemetry_history: int = 256


@dataclass(frozen=True)
class ResourceInspectionSnapshot:
    session_id: str
    link_history_entries: int
    link_history_limit: int
    recovery_history_entries: int
    recovery_history_limit: int
    verification_history_entries: int
    verification_history_limit: int
    audit_log_entries: int
    audit_log_limit: int
    vis_cache_entries: int
    vis_cache_limit: int
    refl_cache_entries: int
    refl_cache_limit: int
    pred_cache_entries: int
    pred_cache_limit: int
    seen_obs_entries: int
    seen_obs_limit: int
    expired_track_entries: int
    expired_track_limit: int
    verification_jobs_stored: int
    verification_jobs_limit: int
    active_threads: int
    all_bounded: bool

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def trim_link_state_history(link_state: Any, max_history: int = 128) -> int:
    """Trim LinkState.history cleanly to [-max_history:] while keeping monotonic step counter."""
    hist = getattr(link_state, "history", None)
    if hist is None:
        return 0
    cap = max(1, int(max_history))
    cur_len = len(hist)
    prev_total = int(getattr(link_state, "total_steps", 0))
    if cur_len > prev_total:
        setattr(link_state, "total_steps", cur_len)
    if cur_len > cap:
        del hist[:-cap]
        return cur_len - cap
    return 0


def enforce_session_bounds(session: Any, policy: Optional[ResourceBoundPolicy] = None) -> Dict[str, int]:
    """Apply bounded retention across session-owned histories without touching sibling sessions."""
    pol = policy or ResourceBoundPolicy()
    trimmed: Dict[str, int] = {"link_history": 0, "recovery": 0, "audit_log": 0, "past_history": 0}

    # MultiDroneNetworkSession orchestrator states
    orch = getattr(session, "phase9_3_orchestrator", None)
    if orch is not None:
        u_states = getattr(orch, "_uav_states", None)
        if isinstance(u_states, dict):
            for st in u_states.values():
                ls = getattr(st, "link_state", None)
                if ls is not None:
                    trimmed["link_history"] += trim_link_state_history(ls, pol.max_link_history)
                for attr in ("past_vis", "past_snr"):
                    seq = getattr(st, attr, None)
                    if isinstance(seq, list) and len(seq) > pol.max_past_history:
                        trimmed["past_history"] += len(seq) - pol.max_past_history
                        del seq[:-pol.max_past_history]

    # CooperativeNetworkCoordinator states
    coord = getattr(session, "coop_coordinator", None)
    if coord is not None and isinstance(getattr(coord, "_uav_states", None), dict):
        for st in coord._uav_states.values():
            ls = getattr(st, "link_state", None)
            if ls is not None:
                trimmed["link_history"] += trim_link_state_history(ls, pol.max_link_history)
            for attr in ("past_vis", "past_snr"):
                seq = getattr(st, attr, None)
                if isinstance(seq, list) and len(seq) > pol.max_past_history:
                    trimmed["past_history"] += len(seq) - pol.max_past_history
                    del seq[:-pol.max_past_history]

    # DigitalTwinSession link state & recovery controller
    rec_ls = getattr(session, "_recovery_link_state", None)
    if rec_ls is not None:
        trimmed["link_history"] += trim_link_state_history(rec_ls, pol.max_link_history)

    rec_ctrl = getattr(session, "_recovery_ctrl", None)
    if rec_ctrl is not None:
        dh = getattr(rec_ctrl, "decision_history", None)
        if isinstance(dh, list) and len(dh) > pol.max_recovery_history:
            trimmed["recovery"] += len(dh) - pol.max_recovery_history
            del dh[:-pol.max_recovery_history]
        vh = getattr(rec_ctrl, "verification_history", None)
        if isinstance(vh, list) and len(vh) > pol.max_verification_history:
            trimmed["recovery"] += len(vh) - pol.max_verification_history
            del vh[:-pol.max_verification_history]

    # Paired mode ClosedLoopOrchestrator
    cl_orch = getattr(session, "_orchestrator", None)
    if cl_orch is not None:
        alog = getattr(cl_orch, "audit_log", None)
        if isinstance(alog, list) and len(alog) > pol.max_audit_log:
            trimmed["audit_log"] += len(alog) - pol.max_audit_log
            del alog[:-pol.max_audit_log]

    return trimmed


def inspect_session_resources(session: Any, policy: Optional[ResourceBoundPolicy] = None) -> ResourceInspectionSnapshot:
    """Inspect current cache, history, queue, and thread occupancy against explicit bounds."""
    pol = policy or ResourceBoundPolicy()
    sid = str(getattr(session, "session_id", f"multi_{id(session)}"))

    link_hist_n = 0
    orch = getattr(session, "phase9_3_orchestrator", None)
    if orch is not None and isinstance(getattr(orch, "_uav_states", None), dict):
        link_hist_n += sum(len(getattr(st.link_state, "history", ())) for st in orch._uav_states.values())
    rec_ls = getattr(session, "_recovery_link_state", None)
    if rec_ls is not None:
        link_hist_n += len(getattr(rec_ls, "history", ()))

    rec_ctrl = getattr(session, "_recovery_ctrl", None)
    rec_n = len(getattr(rec_ctrl, "decision_history", ())) if rec_ctrl is not None else 0
    ver_h_n = len(getattr(rec_ctrl, "verification_history", ())) if rec_ctrl is not None else 0

    cl_orch = getattr(session, "_orchestrator", None)
    alog_n = len(getattr(cl_orch, "audit_log", ())) if cl_orch is not None else 0

    p932 = getattr(session, "phase9_3_2_pipeline", None)
    geom = getattr(p932, "geom_engine", None) if p932 is not None else None
    vis_n = len(getattr(geom, "_vis_cache", ())) if geom is not None else 0
    vis_lim = int(getattr(geom, "max_vis_cache", 0)) if geom is not None else 0
    refl_n = len(getattr(geom, "_refl_cache", ())) if geom is not None else 0
    refl_lim = int(getattr(geom, "max_refl_cache", 0)) if geom is not None else 0

    pred_c = getattr(orch, "pred_cache", None) if orch is not None else None
    pred_n = len(getattr(pred_c, "_entries", ())) if pred_c is not None else 0
    pred_lim = int(getattr(pred_c, "max_entries", 0)) if pred_c is not None else 0

    sp = getattr(session, "sensor_pipeline", None)
    seen_n = len(getattr(sp, "_seen_ids", ())) if sp is not None else 0
    seen_lim = int(getattr(sp, "max_seen_cache", 0)) if sp is not None else 0

    cf = getattr(session, "coop_fusion", None)
    exp_n = len(getattr(cf, "_expired_history", ())) if cf is not None else 0
    exp_lim = int(getattr(cf, "max_expired_history", pol.max_telemetry_history)) if cf is not None else 0

    ver_svc = getattr(session, "_verification_service", None)
    vjobs_n = len(getattr(ver_svc, "_jobs", ())) if ver_svc is not None else 0

    uav_cnt = max(1, len(getattr(orch, "_uav_states", ())) if orch is not None else 1)
    link_lim_total = pol.max_link_history * uav_cnt

    bounded = (
        link_hist_n <= link_lim_total
        and rec_n <= pol.max_recovery_history
        and ver_h_n <= pol.max_verification_history
        and alog_n <= pol.max_audit_log
        and (vis_lim == 0 or vis_n <= vis_lim)
        and (refl_lim == 0 or refl_n <= refl_lim)
        and (pred_lim == 0 or pred_n <= pred_lim)
        and (seen_lim == 0 or seen_n <= seen_lim)
        and (exp_lim == 0 or exp_n <= exp_lim)
        and vjobs_n <= pol.max_verification_jobs
    )

    return ResourceInspectionSnapshot(
        session_id=sid,
        link_history_entries=link_hist_n,
        link_history_limit=link_lim_total,
        recovery_history_entries=rec_n,
        recovery_history_limit=pol.max_recovery_history,
        verification_history_entries=ver_h_n,
        verification_history_limit=pol.max_verification_history,
        audit_log_entries=alog_n,
        audit_log_limit=pol.max_audit_log,
        vis_cache_entries=vis_n,
        vis_cache_limit=vis_lim,
        refl_cache_entries=refl_n,
        refl_cache_limit=refl_lim,
        pred_cache_entries=pred_n,
        pred_cache_limit=pred_lim,
        seen_obs_entries=seen_n,
        seen_obs_limit=seen_lim,
        expired_track_entries=exp_n,
        expired_track_limit=exp_lim,
        verification_jobs_stored=vjobs_n,
        verification_jobs_limit=pol.max_verification_jobs,
        active_threads=threading.active_count(),
        all_bounded=bounded,
    )


def safe_close_session(session: Any, *, collect_gc: bool = False) -> None:
    """Idempotently release session-owned resources without disrupting other sessions."""
    if session is None:
        return
    if hasattr(session, "close") and callable(session.close):
        try:
            session.close()
        except Exception:
            pass
    if collect_gc:
        gc.collect()


class ManagedSessionContext:
    """Context manager guaranteeing idempotent cleanup on exit or exception."""

    def __init__(self, session: Any, *, collect_gc_on_exit: bool = False) -> None:
        self.session = session
        self.collect_gc_on_exit = bool(collect_gc_on_exit)

    def __enter__(self) -> Any:
        return self.session

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> bool:
        safe_close_session(self.session, collect_gc=self.collect_gc_on_exit)
        return False
