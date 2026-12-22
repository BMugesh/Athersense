"""Asynchronous single-worker Sionna RT verification service (ASYNC_SIONNA_VERIFY)."""

from __future__ import annotations

from concurrent.futures import Future, ThreadPoolExecutor, TimeoutError as FuturesTimeout
from dataclasses import dataclass
import gc
import threading
import time
from typing import Any, Callable, Dict, Optional
import uuid

import numpy as np

from network_intelligence.phase8_5.verification.verification_config import VerificationConfig
from network_intelligence.phase8_5.verification.verification_job import (
    ImmutableVerificationInput,
    VerificationJob,
    VerificationJobState,
)
from network_intelligence.phase8_5.verification.verification_queue import (
    QueuedJobItem,
    VerificationQueue,
)
from network_intelligence.phase8_5.verification.verification_result import VerificationResult

VerificationRunner = Callable[[ImmutableVerificationInput], Dict[str, Any]]


@dataclass
class _SessionVerificationTrack:
    session_id: str
    latest_sequence_id: int = -1
    latest_sim_time_s: float = 0.0
    latest_accepted_result: Optional[VerificationResult] = None
    last_completed_result: Optional[VerificationResult] = None
    accepted_sequence_watermark: int = -1


class DefaultSionnaSinglePointRunner:
    """Lazy single-frame Sionna RT verification runner reusing one cached Munich scene."""

    def __init__(self, reuse_cached_scene: bool = True) -> None:
        self._reuse_cached_scene = bool(reuse_cached_scene)
        self._lock = threading.Lock()
        self._sim: Any = None
        self._base_scene: Any = None
        self._solver: Any = None
        self._freqs: Any = None
        self._receiver_name = "UE_VERIFY"
        self._backend_kind = "sionna_rt_gpu"

    def _ensure_initialized(self) -> None:
        if self._sim is not None and self._base_scene is not None and self._reuse_cached_scene:
            return
        from controller.beam_manager import BeamCodebook
        from simulation.dynamic_channel_simulator import DynamicChannelSimulator
        from simulation.simulation_config import load_config
        import sionna.rt as rt

        cfg = load_config()
        sim = DynamicChannelSimulator(config=cfg, batch_size=1)
        scene = sim._configure_base_scene()
        lam_m = 299_792_458.0 / float(cfg.frequency_hz)
        pos_lam = np.array(scene.tx_array.positions(scene.wavelength)) / lam_m
        sim.codebook = BeamCodebook(
            num_rows=cfg.primary_gnb.array_rows,
            num_cols=cfg.primary_gnb.array_cols,
            num_azimuth_beams=cfg.codebook.num_azimuth_beams,
            num_elevation_beams=cfg.codebook.num_elevation_beams,
            azimuth_span_deg=cfg.codebook.azimuth_span_deg,
            zenith_angles_deg=tuple(cfg.codebook.elevation_angles_deg),
            antenna_positions_wavelengths=pos_lam,
        )
        n_sub = cfg.num_subcarriers
        df_sub = cfg.bandwidth_hz / float(n_sub)
        self._freqs = rt.subcarrier_frequencies(n_sub, df_sub)
        self._solver = rt.PathSolver(deterministic=True)
        self._sim = sim
        self._base_scene = scene

    @staticmethod
    def _gpu_memory_mb() -> Optional[float]:
        try:
            import subprocess

            out = subprocess.check_output(
                [
                    "nvidia-smi",
                    "--query-gpu=memory.used",
                    "--format=csv,noheader,nounits",
                ],
                timeout=1.5,
                text=True,
            ).strip()
            if out:
                return float(out.splitlines()[0].strip())
        except Exception:
            pass
        try:
            import torch

            if torch.cuda.is_available():
                return float(torch.cuda.max_memory_allocated() / (1024.0 * 1024.0))
        except Exception:
            pass
        return None

    def __call__(self, snap: ImmutableVerificationInput) -> Dict[str, Any]:
        with self._lock:
            import sionna.rt as rt
            from simulation.channel_feature_extractor import extract_link_features_for_receiver

            if not self._reuse_cached_scene:
                self.close()
            self._ensure_initialized()

            scene = self._base_scene
            cfg = self._sim.config
            slv = cfg.solver

            # Reuse a single UE receiver object cleanly without duplicating geometry
            existing_rx = None
            try:
                existing_rx = scene.get(self._receiver_name)
            except Exception:
                existing_rx = None

            if existing_rx is not None:
                existing_rx.position = list(snap.drone_position)
                existing_rx.velocity = list(snap.drone_velocity)
            else:
                scene.add(
                    rt.Receiver(
                        name=self._receiver_name,
                        position=list(snap.drone_position),
                        velocity=list(snap.drone_velocity),
                    )
                )

            los_paths = self._solver(
                scene=scene,
                max_depth=0,
                samples_per_src=slv.samples_per_src,
                max_num_paths_per_src=slv.max_num_paths_per_src,
                los=True,
                specular_reflection=False,
                diffuse_reflection=False,
                refraction=False,
                diffraction=False,
                edge_diffraction=False,
                synthetic_array=slv.synthetic_array,
                seed=slv.seed,
            )
            los_valid = np.asarray(los_paths.valid.numpy(), dtype=bool)

            full_paths = self._solver(
                scene=scene,
                max_depth=slv.max_depth,
                samples_per_src=slv.samples_per_src,
                max_num_paths_per_src=slv.max_num_paths_per_src,
                los=slv.los,
                specular_reflection=slv.specular_reflection,
                diffuse_reflection=slv.diffuse_reflection,
                refraction=slv.refraction,
                diffraction=slv.diffraction,
                edge_diffraction=slv.edge_diffraction,
                diffraction_lit_region=slv.diffraction_lit_region,
                synthetic_array=slv.synthetic_array,
                seed=slv.seed,
            )

            a_cir, tau_cir = full_paths.cir(normalize_delays=False, out_type="numpy")
            cfr = full_paths.cfr(frequencies=self._freqs, normalize_delays=False, out_type="numpy")
            valid_mask = np.asarray(full_paths.valid.numpy(), dtype=bool)
            interactions = np.asarray(full_paths.interactions.numpy())
            dopplers = np.asarray(full_paths.doppler.numpy())

            rx_pos = np.asarray(snap.drone_position, dtype=float)
            primary_feats: Dict[str, Any] = {}
            backup_feats: Optional[Dict[str, Any]] = None
            for g_idx, gnb in enumerate(cfg.gnbs):
                los_flag = bool(np.any(los_valid[0, g_idx, :]))
                feats, _, _ = extract_link_features_for_receiver(
                    rx_idx=0,
                    tx_idx=g_idx,
                    tx_pos=np.asarray(gnb.position, dtype=float),
                    rx_pos=rx_pos,
                    los_valid_flag=los_flag,
                    a_cir=a_cir,
                    tau_cir=tau_cir,
                    valid_mask=valid_mask,
                    interactions=interactions,
                    dopplers=dopplers,
                    cfr=cfr,
                    codebook=self._sim.codebook,
                    link_budget=cfg.link_budget,
                    tx_power_dbm=gnb.tx_power_dbm,
                    prev_snr_db=None,
                    prev_total_power=None,
                )
                if gnb.is_primary:
                    primary_feats = feats
                elif backup_feats is None:
                    backup_feats = feats

            p_los = bool(primary_feats.get("los_available", False))
            b_los = bool(backup_feats.get("los_available", False)) if backup_feats else None
            vis_agree: Optional[bool] = None
            if snap.visibility_summary:
                geom_p = snap.visibility_summary.get("primary")
                if geom_p in ("LOS", "NLOS"):
                    vis_agree = (geom_p == "LOS") == p_los

            return {
                "backend_kind": self._backend_kind,
                "primary_los": p_los,
                "backup_los": b_los,
                "primary_snr_db": float(primary_feats.get("snr_proxy_db", 0.0)),
                "backup_snr_db": (
                    float(backup_feats.get("snr_proxy_db", 0.0))
                    if backup_feats is not None
                    else None
                ),
                "primary_delay_spread_ns": float(primary_feats.get("rms_delay_spread_ns", primary_feats.get("delay_spread_ns", 0.0))),
                "backup_delay_spread_ns": (
                    float(backup_feats.get("rms_delay_spread_ns", backup_feats.get("delay_spread_ns", 0.0)))
                    if backup_feats is not None
                    else None
                ),
                "visibility_agreement": vis_agree,
                "gpu_memory_peak_mb": self._gpu_memory_mb(),
            }

    def close(self) -> None:
        self._base_scene = None
        self._sim = None
        self._solver = None
        self._freqs = None
        try:
            import drjit as dr

            dr.flush_malloc_cache()
        except Exception:
            pass
        gc.collect()


class SionnaVerificationService:
    """Asynchronous, non-blocking single-concurrency Sionna RT verification manager."""

    def __init__(
        self,
        config: Optional[VerificationConfig] = None,
        runner: Optional[VerificationRunner] = None,
    ) -> None:
        self.config = config or VerificationConfig()
        self._runner: VerificationRunner = (
            runner
            if runner is not None
            else DefaultSionnaSinglePointRunner(
                reuse_cached_scene=self.config.reuse_cached_scene
            )
        )
        self._queue = VerificationQueue(max_size=self.config.max_queue_size)
        self._executor = ThreadPoolExecutor(
            max_workers=1,
            thread_name_prefix="aethersense-sionna-verify",
        )
        self._lock = threading.Lock()
        self._jobs: Dict[str, VerificationJob] = {}
        self._results: Dict[str, VerificationResult] = {}
        self._sessions: Dict[str, _SessionVerificationTrack] = {}
        self._dedup_index: Dict[str, str] = {}
        self._running_job_id: Optional[str] = None
        self._running_future: Optional[Future] = None
        self._cancelled_job_ids: set[str] = set()
        self._shutdown = False
        self._max_observed_concurrent = 0
        self._current_concurrent = 0
        self._max_retained_jobs = max(64, int(getattr(self.config, "max_retained_jobs", 256)))

    def _prune_finished_jobs_locked(self) -> None:
        if len(self._jobs) <= self._max_retained_jobs:
            return
        terminal_states = (
            VerificationJobState.COMPLETED,
            VerificationJobState.FAILED,
            VerificationJobState.CANCELLED,
        )
        victims = [
            jid
            for jid, job in self._jobs.items()
            if jid != self._running_job_id and job.state in terminal_states
        ]
        excess = len(self._jobs) - self._max_retained_jobs
        for jid in victims[: max(0, excess)]:
            job = self._jobs.pop(jid, None)
            self._results.pop(jid, None)
            self._cancelled_job_ids.discard(jid)
            if job is not None and job.dedup_key and self._dedup_index.get(job.dedup_key) == jid:
                self._dedup_index.pop(job.dedup_key, None)

    def register_session_state(
        self,
        session_id: str,
        latest_sequence_id: int,
        latest_sim_time_s: float,
    ) -> None:
        with self._lock:
            track = self._sessions.get(session_id)
            if track is None:
                track = _SessionVerificationTrack(session_id=session_id)
                self._sessions[session_id] = track
            track.latest_sequence_id = max(track.latest_sequence_id, int(latest_sequence_id))
            track.latest_sim_time_s = float(latest_sim_time_s)

    def reset_session(self, session_id: str) -> None:
        cancelled_queued = self._queue.cancel_session_jobs(session_id)
        with self._lock:
            for c_job in cancelled_queued:
                self._jobs[c_job.job_id] = c_job
                self._cancelled_job_ids.add(c_job.job_id)
            if self._running_job_id is not None:
                running_job = self._jobs.get(self._running_job_id)
                if running_job is not None and running_job.session_id == session_id:
                    self._cancelled_job_ids.add(running_job.job_id)
            self._sessions[session_id] = _SessionVerificationTrack(session_id=session_id)

    def submit_verification(
        self,
        snapshot_input: ImmutableVerificationInput,
    ) -> VerificationJob:
        """Queue a non-blocking ASYNC_SIONNA_VERIFY job from an immutable snapshot."""
        with self._lock:
            if self._shutdown:
                raise RuntimeError("SionnaVerificationService has been shut down.")
            track = self._sessions.setdefault(
                snapshot_input.session_id,
                _SessionVerificationTrack(session_id=snapshot_input.session_id),
            )
            track.latest_sequence_id = max(
                track.latest_sequence_id, snapshot_input.source_sequence_id
            )
            track.latest_sim_time_s = float(snapshot_input.simulation_time_s)

            dedup_key = VerificationQueue.build_dedup_key(
                snapshot_input.session_id, snapshot_input.source_sequence_id
            )
            if self.config.deduplicate_by_sequence:
                ex_jid = self._dedup_index.get(dedup_key)
                if ex_jid is not None:
                    existing = self._jobs.get(ex_jid)
                    if existing is not None and existing.state in (
                        VerificationJobState.QUEUED,
                        VerificationJobState.RUNNING,
                        VerificationJobState.COMPLETED,
                    ):
                        return existing

            now_s = time.time()
            job = VerificationJob(
                job_id=f"ver_{uuid.uuid4().hex[:12]}",
                session_id=snapshot_input.session_id,
                source_sequence_id=snapshot_input.source_sequence_id,
                simulation_time_s=snapshot_input.simulation_time_s,
                state=VerificationJobState.QUEUED,
                created_wall_time_s=now_s,
                dedup_key=dedup_key,
            )

        accepted, existing_id, evicted = self._queue.enqueue(
            job=job,
            snapshot_input=snapshot_input,
            deduplicate=self.config.deduplicate_by_sequence,
        )
        with self._lock:
            if not accepted and existing_id and existing_id in self._jobs:
                return self._jobs[existing_id]
            if evicted is not None:
                self._jobs[evicted.job.job_id] = VerificationJob(
                    job_id=evicted.job.job_id,
                    session_id=evicted.job.session_id,
                    source_sequence_id=evicted.job.source_sequence_id,
                    simulation_time_s=evicted.job.simulation_time_s,
                    state=VerificationJobState.CANCELLED,
                    created_wall_time_s=evicted.job.created_wall_time_s,
                    finished_wall_time_s=time.time(),
                    dedup_key=evicted.job.dedup_key,
                    error_message="Evicted by verification queue capacity.",
                )
            self._jobs[job.job_id] = job
            if dedup_key:
                self._dedup_index[dedup_key] = job.job_id
            self._prune_finished_jobs_locked()
            self._maybe_dispatch_next_locked()
            return self._jobs[job.job_id]

    def cancel_job(self, job_id: str) -> Optional[VerificationJob]:
        cancelled = self._queue.cancel_queued(job_id)
        with self._lock:
            if cancelled is not None:
                self._jobs[job_id] = cancelled
                self._cancelled_job_ids.add(job_id)
                return cancelled
            job = self._jobs.get(job_id)
            if job is None:
                return None
            if job.state == VerificationJobState.RUNNING:
                self._cancelled_job_ids.add(job_id)
                updated = VerificationJob(
                    job_id=job.job_id,
                    session_id=job.session_id,
                    source_sequence_id=job.source_sequence_id,
                    simulation_time_s=job.simulation_time_s,
                    state=VerificationJobState.CANCELLED,
                    created_wall_time_s=job.created_wall_time_s,
                    started_wall_time_s=job.started_wall_time_s,
                    finished_wall_time_s=time.time(),
                    dedup_key=job.dedup_key,
                    error_message="Cancellation requested while running.",
                )
                self._jobs[job_id] = updated
                return updated
            return job

    def _maybe_dispatch_next_locked(self) -> None:
        if self._shutdown or self._running_job_id is not None:
            return
        item = self._queue.pop_next()
        if item is None:
            return
        if item.job.job_id in self._cancelled_job_ids:
            self._maybe_dispatch_next_locked()
            return

        started_job = VerificationJob(
            job_id=item.job.job_id,
            session_id=item.job.session_id,
            source_sequence_id=item.job.source_sequence_id,
            simulation_time_s=item.job.simulation_time_s,
            state=VerificationJobState.RUNNING,
            created_wall_time_s=item.job.created_wall_time_s,
            started_wall_time_s=time.time(),
            dedup_key=item.job.dedup_key,
        )
        self._jobs[started_job.job_id] = started_job
        self._running_job_id = started_job.job_id
        self._running_future = self._executor.submit(
            self._execute_item, QueuedJobItem(job=started_job, snapshot_input=item.snapshot_input)
        )

    def _execute_item(self, item: QueuedJobItem) -> None:
        job = item.job
        snap = item.snapshot_input
        t_exec_start = time.perf_counter()
        queue_delay_ms = (
            ((job.started_wall_time_s or time.time()) - job.created_wall_time_s) * 1000.0
        )

        with self._lock:
            self._current_concurrent += 1
            if self._current_concurrent > self._max_observed_concurrent:
                self._max_observed_concurrent = self._current_concurrent

        status = VerificationJobState.COMPLETED
        payload: Dict[str, Any] = {}
        err_msg: Optional[str] = None
        # Execute runner inside isolated sub-worker guard for timeout without blocking session
        inner_pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="sionna-timeout-guard")
        try:
            fut = inner_pool.submit(self._runner, snap)
            payload = fut.result(timeout=self.config.job_timeout_s)
        except FuturesTimeout:
            status = VerificationJobState.FAILED
            err_msg = f"Verification timed out after {self.config.job_timeout_s:.1f}s."
        except Exception as exc:
            status = VerificationJobState.FAILED
            err_msg = f"{type(exc).__name__}: {exc}"
        finally:
            inner_pool.shutdown(wait=False)
            with self._lock:
                self._current_concurrent = max(0, self._current_concurrent - 1)

        exec_ms = (time.perf_counter() - t_exec_start) * 1000.0
        finished_wall = time.time()

        with self._lock:
            if job.job_id in self._cancelled_job_ids:
                status = VerificationJobState.CANCELLED
                err_msg = err_msg or "Cancelled during execution."

            track = self._sessions.setdefault(
                job.session_id,
                _SessionVerificationTrack(session_id=job.session_id),
            )

            stale_discarded = False
            stale_reason: Optional[str] = None
            if status == VerificationJobState.COMPLETED:
                sim_age = track.latest_sim_time_s - snap.simulation_time_s
                if snap.source_sequence_id < track.accepted_sequence_watermark:
                    stale_discarded = True
                    stale_reason = (
                        f"Superseded by newer verification sequence "
                        f"({track.accepted_sequence_watermark})."
                    )
                elif sim_age > self.config.max_result_age_s:
                    stale_discarded = True
                    stale_reason = (
                        f"Result age {sim_age:.2f}s exceeds max_result_age_s "
                        f"({self.config.max_result_age_s:.2f}s)."
                    )

            result = VerificationResult(
                job_id=job.job_id,
                session_id=job.session_id,
                source_sequence_id=job.source_sequence_id,
                simulation_time_s=snap.simulation_time_s,
                status=status,
                backend_kind=str(payload.get("backend_kind", "mock_or_custom")),
                primary_los=payload.get("primary_los"),
                backup_los=payload.get("backup_los"),
                primary_snr_db=payload.get("primary_snr_db"),
                backup_snr_db=payload.get("backup_snr_db"),
                primary_delay_spread_ns=payload.get("primary_delay_spread_ns"),
                backup_delay_spread_ns=payload.get("backup_delay_spread_ns"),
                visibility_agreement=payload.get("visibility_agreement"),
                stale_discarded=stale_discarded,
                stale_reason=stale_reason,
                queue_delay_ms=max(0.0, queue_delay_ms),
                execution_duration_ms=exec_ms,
                gpu_memory_peak_mb=payload.get("gpu_memory_peak_mb"),
                completed_wall_time_s=finished_wall,
                error_message=err_msg,
            )

            finished_job = VerificationJob(
                job_id=job.job_id,
                session_id=job.session_id,
                source_sequence_id=job.source_sequence_id,
                simulation_time_s=job.simulation_time_s,
                state=status,
                created_wall_time_s=job.created_wall_time_s,
                started_wall_time_s=job.started_wall_time_s,
                finished_wall_time_s=finished_wall,
                dedup_key=job.dedup_key,
                error_message=err_msg,
            )
            self._jobs[job.job_id] = finished_job
            self._results[job.job_id] = result
            track.last_completed_result = result
            if status == VerificationJobState.COMPLETED and not stale_discarded:
                track.accepted_sequence_watermark = max(
                    track.accepted_sequence_watermark, snap.source_sequence_id
                )
                track.latest_accepted_result = result

            self._running_job_id = None
            self._running_future = None
            self._maybe_dispatch_next_locked()

    def wait_for_job(self, job_id: str, timeout_s: float = 5.0) -> Optional[VerificationResult]:
        deadline = time.perf_counter() + float(timeout_s)
        while time.perf_counter() < deadline:
            with self._lock:
                res = self._results.get(job_id)
                job = self._jobs.get(job_id)
                if res is not None:
                    return res
                if job is not None and job.state in (
                    VerificationJobState.FAILED,
                    VerificationJobState.CANCELLED,
                ):
                    return self._results.get(job_id)
            time.sleep(0.01)
        return None

    def get_job(self, job_id: str) -> Optional[VerificationJob]:
        with self._lock:
            return self._jobs.get(job_id)

    def get_session_verification_state(
        self,
        session_id: str,
        current_sim_time_s: float,
    ) -> Dict[str, Any]:
        with self._lock:
            track = self._sessions.get(session_id)
            running = (
                self._jobs.get(self._running_job_id)
                if self._running_job_id is not None
                else None
            )
            queued_for_session = [
                j.to_dict()
                for j in self._jobs.values()
                if j.session_id == session_id and j.state == VerificationJobState.QUEUED
            ]
            latest_acc = track.latest_accepted_result if track else None
            last_comp = track.last_completed_result if track else None
            return {
                "mode": "ASYNC_SIONNA_VERIFY",
                "max_concurrent_jobs": self.config.max_concurrent_jobs,
                "max_observed_concurrent": self._max_observed_concurrent,
                "queue_depth": self._queue.size(),
                "active_job": (
                    running.to_dict()
                    if running is not None and running.session_id == session_id
                    else None
                ),
                "queued_jobs": queued_for_session,
                "latest_result": (
                    latest_acc.to_dict(current_sim_time_s=current_sim_time_s)
                    if latest_acc is not None
                    else None
                ),
                "last_completed_result": (
                    last_comp.to_dict(current_sim_time_s=current_sim_time_s)
                    if last_comp is not None
                    else None
                ),
                "result_age_sim_s": (
                    round(latest_acc.age_s(current_sim_time_s), 4)
                    if latest_acc is not None
                    else None
                ),
            }

    def shutdown(self, wait: bool = False) -> None:
        with self._lock:
            self._shutdown = True
            for sid in list(self._sessions.keys()):
                self._queue.cancel_session_jobs(sid)
        self._executor.shutdown(wait=wait)
        if hasattr(self._runner, "close"):
            try:
                self._runner.close()
            except Exception:
                pass
