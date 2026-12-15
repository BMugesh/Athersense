"""Stage G: Safe deterministic intermediate detection cache & sub-stage profiler for PAIRED_CACHE_LIVE."""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import pickle
import time
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import psutil

from sensing.bistatic.bistatic_config import load_bistatic_config
from sensing.dsp.clutter_suppression import apply_clutter_suppression
from sensing.dsp.received_signal_model import NoiseAndClutterParams
from sensing.phase8_3_1.hardened_cfar import HardenedDualNodeDsp
from simulation.simulation_config import PROJECT_ROOT

DEFAULT_DSP_CACHE_DIR = PROJECT_ROOT / "simulation" / "outputs" / "phase8_5_3" / "dsp_cache"


@dataclass(frozen=True)
class CacheEntryMetadata:
    """Explicit validity and freshness metadata for a SafeDspDetectionCache entry."""

    cache_key: str
    scenario_id: str
    freshness: str  # "CACHE_HIT_MEMORY" | "CACHE_HIT_DISK" | "LIVE_COMPUTED"
    obs_digest: str
    config_hash: str
    fault_signature: str
    frame_count: int
    validated_at_wall_s: float


def _fingerprint_single_obs(obs: Any) -> str:
    """Fast deterministic digest of a SensingFrameObservation (targets, geometry, paths)."""
    if obs is None:
        return "none"
    h = hashlib.sha256()
    h.update(f"{getattr(obs, 'frame_id', -1)}|{float(getattr(obs, 'timestamp_s', 0.0)):.6f}".encode("utf-8"))
    for attr in ("tx_pos", "rx_pos", "gnb_pos", "sensor_pos"):
        v = getattr(obs, attr, None)
        if v is not None:
            h.update(np.asarray(v, dtype=np.float64).tobytes())
    targets = getattr(obs, "targets", None) or getattr(obs, "target_observations", None) or ()
    h.update(f"nt={len(targets)}".encode("utf-8"))
    for tgt in targets:
        tid = getattr(tgt, "target_id", "")
        h.update(str(tid).encode("utf-8"))
        for fld in ("pos_m", "vel_mps", "rcs_dbsm", "snr_db", "range_m", "delay_s", "doppler_hz", "path_gains", "path_delays"):
            val = getattr(tgt, fld, None)
            if val is not None:
                h.update(np.asarray(val, dtype=np.float64).tobytes())
    for arr_attr in ("path_a", "path_tau", "clutter_a", "clutter_tau", "channel_est", "cir_a", "cir_tau"):
        arr = getattr(obs, arr_attr, None)
        if arr is not None:
            a_np = np.asarray(arr)
            h.update(f"{arr_attr}:{a_np.shape}:{a_np.dtype}".encode("utf-8"))
            h.update(a_np.tobytes())
    return h.hexdigest()[:16]


def _fingerprint_obs_list(obs_list: Tuple[Any, ...]) -> str:
    h = hashlib.sha256()
    h.update(f"n={len(obs_list)}".encode("utf-8"))
    for idx, dual in enumerate(obs_list):
        fid = getattr(dual, "frame_id", idx)
        ts = float(getattr(dual, "timestamp_s", 0.0))
        m_sig = _fingerprint_single_obs(getattr(dual, "monostatic_obs", None))
        b_sig = _fingerprint_single_obs(getattr(dual, "bistatic_obs", None))
        h.update(f"{idx}:{fid}:{ts:.6f}:{m_sig}:{b_sig}|".encode("utf-8"))
    return h.hexdigest()[:20]


class SafeDspDetectionCache:
    """Deterministic key-verified intermediate cache of HardenedDualNodeDsp detections.

    Strictly preserves bit-exact historical HardenedDualNodeDsp outputs while avoiding
    redundant O(1.5 s/frame) 2D RD-FFT / OS-CFAR / MUSIC recomputation across identical
    immutable cached Sionna radar observations. Every entry carries full validity hashing
    over observation content, target roster, sensor geometry, waveform, CFAR/AoA/clutter
    configuration, and active fault signature.
    """

    def __init__(self, cache_dir: Optional[Path] = None) -> None:
        self.cache_dir = Path(cache_dir) if cache_dir else DEFAULT_DSP_CACHE_DIR
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self._mem_cache: Dict[str, Dict[int, Tuple[List[Any], List[Any]]]] = {}
        self._metadata: Dict[str, CacheEntryMetadata] = {}

    @staticmethod
    def _build_config_hash(
        dsp: HardenedDualNodeDsp,
        bi_cfg: Any,
        noise_clutter_sig: str = "default",
    ) -> str:
        wf = getattr(bi_cfg, "waveform", None)
        wf_parts = (
            getattr(wf, "carrier_freq_hz", None),
            getattr(wf, "bandwidth_hz", None),
            getattr(wf, "num_subcarriers", None),
            getattr(wf, "num_ofdm_symbols", None),
            getattr(wf, "subcarrier_spacing_hz", None),
        )
        det_m = getattr(dsp, "det_m", None)
        det_b = getattr(dsp, "det_b", None)
        cfg_m = getattr(det_m, "cfg", None)
        cfg_b = getattr(det_b, "cfg", None)
        rdp = getattr(dsp, "rdp", None)
        payload = json.dumps(
            {
                "wf": wf_parts,
                "seed": getattr(bi_cfg, "seed", None),
                "tx_pos": list(getattr(getattr(bi_cfg, "tx_gnb", None), "position", ())),
                "mono_pos": list(getattr(getattr(bi_cfg, "mono_rx_gnb", None), "position", ())),
                "bi_pos": list(getattr(getattr(bi_cfg, "bistatic_rx_gnb", None), "position", ())),
                "det_m": [
                    getattr(cfg_m, "method", None),
                    getattr(cfg_m, "pfa", None),
                    getattr(cfg_m, "min_range_m", None),
                    getattr(cfg_m, "max_range_m", None),
                    getattr(cfg_m, "min_snr_db", None),
                    getattr(cfg_m, "floor_clamp_ratio", None),
                ],
                "det_b": [
                    getattr(cfg_b, "method", None),
                    getattr(cfg_b, "pfa", None),
                    getattr(cfg_b, "min_range_m", None),
                    getattr(cfg_b, "max_range_m", None),
                    getattr(cfg_b, "min_snr_db", None),
                    getattr(cfg_b, "floor_clamp_ratio", None),
                ],
                "aoa_method": getattr(dsp, "aoa_method", None),
                "clutter_method": getattr(dsp, "clutter_method", None),
                "rdp": [
                    getattr(rdp, "range_oversample", None),
                    getattr(rdp, "doppler_oversample", None),
                    getattr(rdp, "window", None),
                ],
                "noise_clutter_sig": noise_clutter_sig,
            },
            sort_keys=True,
        )
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]

    @classmethod
    def build_cache_key(
        cls,
        scenario_id: str,
        obs_list: Tuple[Any, ...],
        dsp: HardenedDualNodeDsp,
        bi_cfg: Any,
        *,
        fault_signature: str = "none",
        noise_clutter_sig: str = "default",
    ) -> Tuple[str, str, str]:
        obs_digest = _fingerprint_obs_list(obs_list)
        cfg_hash = cls._build_config_hash(dsp, bi_cfg, noise_clutter_sig=noise_clutter_sig)
        raw = f"{scenario_id}|{obs_digest}|{cfg_hash}|{fault_signature}"
        full_key = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:20]
        return full_key, obs_digest, cfg_hash

    @staticmethod
    def _build_cache_key(scenario_id: str, dsp: HardenedDualNodeDsp, bi_cfg: Any) -> str:
        """Legacy compatibility key helper (retained for callers inspecting old signature)."""
        obs_path = PROJECT_ROOT / "simulation" / "outputs" / "phase8_3_1" / "cached_sionna_obs.pkl"
        obs_sig = f"{obs_path.stat().st_size}:{int(obs_path.stat().st_mtime)}" if obs_path.exists() else "none"
        raw = (
            f"{scenario_id}|{obs_sig}|{dsp.det_m.cfg.method}|{dsp.det_m.cfg.pfa}|"
            f"{dsp.aoa_method}|{dsp.clutter_method}|{getattr(bi_cfg, 'tx_gnb', '')}"
        )
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]

    def invalidate(self, scenario_id: Optional[str] = None) -> int:
        """Invalidate in-memory cache entries (all or for a specific scenario_id)."""
        if scenario_id is None:
            cnt = len(self._mem_cache)
            self._mem_cache.clear()
            self._metadata.clear()
            return cnt
        to_del = [k for k, m in self._metadata.items() if m.scenario_id == scenario_id]
        for k in to_del:
            self._mem_cache.pop(k, None)
            self._metadata.pop(k, None)
        return len(to_del)

    def get_metadata(self, cache_key: str) -> Optional[CacheEntryMetadata]:
        return self._metadata.get(cache_key)

    def load_or_build(
        self,
        scenario_id: str,
        obs_list: Tuple[Any, ...],
        dsp: HardenedDualNodeDsp,
        bi_cfg: Any,
        *,
        fault_signature: str = "none",
        noise_clutter_sig: str = "default",
        allow_disk_cache: bool = True,
    ) -> Tuple[Dict[int, Tuple[List[Any], List[Any]]], bool]:
        """Load verified cached detections `(m_ad, b_ad)` or compute once and save cleanly."""
        key, obs_digest, cfg_hash = self.build_cache_key(
            scenario_id,
            obs_list,
            dsp,
            bi_cfg,
            fault_signature=fault_signature,
            noise_clutter_sig=noise_clutter_sig,
        )
        if key in self._mem_cache:
            self._metadata[key] = CacheEntryMetadata(
                cache_key=key,
                scenario_id=scenario_id,
                freshness="CACHE_HIT_MEMORY",
                obs_digest=obs_digest,
                config_hash=cfg_hash,
                fault_signature=fault_signature,
                frame_count=len(obs_list),
                validated_at_wall_s=time.time(),
            )
            return self._mem_cache[key], True

        pkl_path = self.cache_dir / f"{scenario_id}_{key}_detections.pkl"
        if allow_disk_cache and pkl_path.exists():
            with pkl_path.open("rb") as f:
                data = pickle.load(f)
            if (
                isinstance(data, dict)
                and data.get("cache_key") == key
                and data.get("obs_digest") == obs_digest
                and data.get("config_hash") == cfg_hash
                and data.get("fault_signature", "none") == fault_signature
                and len(data.get("frames", {})) == len(obs_list)
            ):
                frames = data["frames"]
                self._mem_cache[key] = frames
                self._metadata[key] = CacheEntryMetadata(
                    cache_key=key,
                    scenario_id=scenario_id,
                    freshness="CACHE_HIT_DISK",
                    obs_digest=obs_digest,
                    config_hash=cfg_hash,
                    fault_signature=fault_signature,
                    frame_count=len(obs_list),
                    validated_at_wall_s=time.time(),
                )
                return frames, True

        frames_out: Dict[int, Tuple[List[Any], List[Any]]] = {}
        for idx, dual in enumerate(obs_list):
            m_ad = dsp.process_monostatic(dual.monostatic_obs)
            b_ad = dsp.process_bistatic(dual.bistatic_obs)
            frames_out[idx] = (m_ad, b_ad)

        if allow_disk_cache:
            with pkl_path.open("wb") as f:
                pickle.dump(
                    {
                        "cache_key": key,
                        "scenario_id": scenario_id,
                        "obs_digest": obs_digest,
                        "config_hash": cfg_hash,
                        "fault_signature": fault_signature,
                        "frames": frames_out,
                    },
                    f,
                )
        self._mem_cache[key] = frames_out
        self._metadata[key] = CacheEntryMetadata(
            cache_key=key,
            scenario_id=scenario_id,
            freshness="LIVE_COMPUTED",
            obs_digest=obs_digest,
            config_hash=cfg_hash,
            fault_signature=fault_signature,
            frame_count=len(obs_list),
            validated_at_wall_s=time.time(),
        )
        return frames_out, False


def _stats_ms(arr: List[float]) -> Dict[str, float]:
    a = np.asarray(arr, dtype=np.float64)
    return {
        "count": int(a.size),
        "p50_ms": round(float(np.percentile(a, 50)), 4),
        "p95_ms": round(float(np.percentile(a, 95)), 4),
        "p99_ms": round(float(np.percentile(a, 99)), 4),
        "max_ms": round(float(np.max(a)), 4),
        "mean_ms": round(float(np.mean(a)), 4),
    }


def profile_paired_cache_dsp_stages(
    scenario_id: str = "p8_3_1_heldout_backup_viable_blockage",
    out_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """Profile every sub-stage of PAIRED_CACHE_LIVE DSP + Before/After session ticks."""
    target_dir = Path(out_dir) if out_dir else DEFAULT_DSP_CACHE_DIR.parent / "dsp_profile"
    target_dir.mkdir(parents=True, exist_ok=True)
    proc = psutil.Process()
    rss0 = proc.memory_info().rss / (1024.0 * 1024.0)

    t0 = time.perf_counter()
    obs_path = PROJECT_ROOT / "simulation" / "outputs" / "phase8_3_1" / "cached_sionna_obs.pkl"
    with obs_path.open("rb") as f:
        obs_cache = pickle.load(f)
    _, obs_list = obs_cache[scenario_id]
    obs_load_ms = (time.perf_counter() - t0) * 1000.0

    bi_cfg = load_bistatic_config(max_depth=2, include_static_clutter=True)
    dsp = HardenedDualNodeDsp(bi_cfg)
    nc_m = NoiseAndClutterParams(tx_mode="boresight_beam", sic_attenuation_db=90.0)
    nc_b = NoiseAndClutterParams(tx_mode="boresight_beam", sic_attenuation_db=0.0)

    wf_ms: List[float] = []
    synth_m_ms: List[float] = []
    clut_rdp_m_ms: List[float] = []
    cfar_m_ms: List[float] = []
    aoa_m_ms: List[float] = []
    synth_b_ms: List[float] = []
    clut_rdp_b_ms: List[float] = []
    cfar_b_ms: List[float] = []
    aoa_b_ms: List[float] = []

    raw_det_pairs: List[Tuple[List[Any], List[Any]]] = []

    for dual in obs_list:
        fid = dual.frame_id
        t = time.perf_counter()
        wf = dsp.wf_gen.generate(fid)
        wf_ms.append((time.perf_counter() - t) * 1000.0)

        t = time.perf_counter()
        cube_m = dsp.rsm_m.synthesize(dual.monostatic_obs, wf, nc_m, frame_seed_offset=fid)
        synth_m_ms.append((time.perf_counter() - t) * 1000.0)

        t = time.perf_counter()
        nvar_m = cube_m.noise_power_per_re_w / max(cube_m.tx_power_per_re_w, 1e-18)
        rd_m = dsp.rdp.process(apply_clutter_suppression(cube_m.channel_est, dsp.clutter_method), noise_var_re_channel=nvar_m)
        clut_rdp_m_ms.append((time.perf_counter() - t) * 1000.0)

        t = time.perf_counter()
        dets_m, _, _ = dsp.det_m.detect(rd_m, dof_per_cell=32)
        cfar_m_ms.append((time.perf_counter() - t) * 1000.0)

        t = time.perf_counter()
        for d in dets_m:
            _ = dsp.aoa_m.estimate_music_2d(d.spatial_snapshot) if dsp.aoa_method == "music_2d" else dsp.aoa_m.estimate_bartlett(d.spatial_snapshot)
        aoa_m_ms.append((time.perf_counter() - t) * 1000.0)

        # Bistatic sub-stages
        t = time.perf_counter()
        cube_b = dsp.rsm_b.synthesize(dual.bistatic_obs, wf, nc_b, frame_seed_offset=fid + 5000)
        synth_b_ms.append((time.perf_counter() - t) * 1000.0)

        t = time.perf_counter()
        nvar_b = cube_b.noise_power_per_re_w / max(cube_b.tx_power_per_re_w, 1e-18)
        rd_b = dsp.rdp.process(apply_clutter_suppression(cube_b.channel_est, dsp.clutter_method), noise_var_re_channel=nvar_b)
        clut_rdp_b_ms.append((time.perf_counter() - t) * 1000.0)

        t = time.perf_counter()
        dets_b, _, _ = dsp.det_b.detect(rd_b, dof_per_cell=32)
        cfar_b_ms.append((time.perf_counter() - t) * 1000.0)

        t = time.perf_counter()
        for d in dets_b:
            _ = dsp.aoa_b.estimate_music_2d(d.spatial_snapshot) if dsp.aoa_method == "music_2d" else dsp.aoa_b.estimate_bartlett(d.spatial_snapshot)
        aoa_b_ms.append((time.perf_counter() - t) * 1000.0)

        raw_det_pairs.append(([], []))

    # Also skip duplicate dsp.process_* calls in profiler loop cleanly (already sub-stage timed above!)
    # Compare full DigitalTwinSession ticks BEFORE (uncached live DSP) vs AFTER (SafeDspDetectionCache)
    from network_intelligence.phase8_5.session import DigitalTwinSession, SessionConfig, SessionMode

    # Uncached cold run
    sess_cold = DigitalTwinSession(
        SessionConfig(session_id="prof_cold", mode=SessionMode.PAIRED_CACHE_LIVE, scenario_id=scenario_id, enable_async_verification=False)
    )
    sess_cold._use_persistent_dsp_cache = False  # force live DSP computation per frame
    sess_cold.initialize()
    cold_tick_ms: List[float] = []
    cold_snaps = []
    n_steps = min(20, len(obs_list))
    for _ in range(n_steps):
        ts0 = time.perf_counter()
        snap = sess_cold.step(0.25)
        cold_tick_ms.append((time.perf_counter() - ts0) * 1000.0)
        cold_snaps.append(snap.to_dict())

    # Safe cached run (pre-populates/uses SafeDspDetectionCache)
    cache_mgr = SafeDspDetectionCache()
    cache_mgr.load_or_build(scenario_id, tuple(obs_list), dsp, bi_cfg)

    sess_warm = DigitalTwinSession(
        SessionConfig(session_id="prof_warm", mode=SessionMode.PAIRED_CACHE_LIVE, scenario_id=scenario_id, enable_async_verification=False)
    )
    sess_warm._use_persistent_dsp_cache = True
    sess_warm.initialize()
    warm_tick_ms: List[float] = []
    warm_snaps = []
    for _ in range(n_steps):
        ts0 = time.perf_counter()
        snap = sess_warm.step(0.25)
        warm_tick_ms.append((time.perf_counter() - ts0) * 1000.0)
        warm_snaps.append(snap.to_dict())

    # Verify exact semantic parity of fused tracks & orchestration decisions
    exact_parity = all(
        (c["fused_tracks"] == w["fused_tracks"])
        and (c["decisions"]["selected_action"] == w["decisions"]["selected_action"])
        and (c["link_states"] == w["link_states"])
        for c, w in zip(cold_snaps, warm_snaps)
    )

    rss1 = proc.memory_info().rss / (1024.0 * 1024.0)
    report = {
        "scenario_id": scenario_id,
        "frames_profiled": len(obs_list),
        "obs_pickle_load_ms": round(obs_load_ms, 3),
        "dsp_substage_latencies": {
            "wf_generate": _stats_ms(wf_ms),
            "rsm_synthesize_mono": _stats_ms(synth_m_ms),
            "clutter_and_rdp_mono": _stats_ms(clut_rdp_m_ms),
            "os_cfar_detect_mono": _stats_ms(cfar_m_ms),
            "aoa_localization_mono": _stats_ms(aoa_m_ms),
            "rsm_synthesize_bistatic": _stats_ms(synth_b_ms),
            "clutter_and_rdp_bistatic": _stats_ms(clut_rdp_b_ms),
            "os_cfar_detect_bistatic": _stats_ms(cfar_b_ms),
            "aoa_localization_bistatic": _stats_ms(aoa_b_ms),
        },
        "paired_cache_live_tick_before_uncached_dsp": _stats_ms(cold_tick_ms),
        "paired_cache_live_tick_after_safe_dsp_cache": _stats_ms(warm_tick_ms),
        "speedup_p50_x": round(float(np.percentile(cold_tick_ms, 50) / max(1e-6, np.percentile(warm_tick_ms, 50))), 2),
        "exact_track_and_decision_parity": exact_parity,
        "cpu_rss_mb": {"before": round(rss0, 2), "after": round(rss1, 2), "delta": round(rss1 - rss0, 2)},
    }
    (target_dir / "dsp_profile_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report
