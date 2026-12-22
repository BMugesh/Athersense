"""Independent runtime service wrapping the `indoor_wifi/` simulation package.

Strictly isolated from UAV `AetherSenseRuntimeService`.
All outputs carry `provenance = "SIMULATED_INDOOR_WIFI_CSI"` and `real_hardware = False`.
Ground-truth human actor positions are returned only under `isolated_ground_truth_actors`
for visualization/evaluation and never passed to the detector, EKF tracker, risk forecaster,
optimizer, or SafetyGate.
"""

from __future__ import annotations

from collections import deque
from dataclasses import asdict
import json
import math
from pathlib import Path
import threading
import uuid
from typing import Any, Deque, Dict, List, Optional, Tuple

import numpy as np

from indoor_wifi.contracts import (
    ControlDecision,
    CounterfactualOutcome,
    CsiFrame,
    DetectedDisturbance,
    HumanActor,
    IndoorTrack,
    PathCandidate,
    RiskForecast,
    RoomLayout,
    SensorDetection,
    SIMULATION_PROVENANCE,
)
from indoor_wifi.control import (
    DeviceLinkState,
    SafetyConfig,
    apply_deterministic_safety_and_execute,
    optimize_indoor_candidates,
    verify_counterfactual_outcome,
)
from indoor_wifi.environments import (
    MATERIALS_5GHZ,
    build_all_layouts,
    get_room_layout,
)
from indoor_wifi.physics_csi import (
    best_beam_for_path,
    compute_room_paths,
    evaluate_link_snr_db,
    simulate_csi_frame,
)
from indoor_wifi.sensing_tracking import (
    CsiMovementDetector,
    MultiObjectEkfTracker,
    synthesize_indoor_sensor_detections,
)
from indoor_wifi.trajectories import (
    generate_ap_schedule,
    generate_dynamic_obstacles_sequence,
    generate_human_trajectory_sequence,
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
INDOOR_BENCHMARK_PATH = PROJECT_ROOT / "indoor_wifi" / "outputs" / "indoor_wifi_benchmark_report.json"

SUPPORTED_SCENARIOS: List[Dict[str, str]] = [
    {
        "scenario_id": "SINGLE_PERSON_CROSSING",
        "name": "Single-Person Crossing",
        "description": "One person walks repeatedly across primary AP-to-client corridors, producing transient Fresnel shadowing.",
    },
    {
        "scenario_id": "MULTI_PERSON",
        "name": "Multi-Person Movement",
        "description": "Three people walk simultaneously along intersecting indoor corridors, creating overlapping CSI disturbances.",
    },
    {
        "scenario_id": "SUDDEN_BLOCKAGE",
        "name": "Sudden Blockage",
        "description": "One person enters quickly from the room corner and stops directly in front of the primary receiver.",
    },
    {
        "scenario_id": "STATIONARY_PERSON",
        "name": "Stationary Person",
        "description": "One stationary person stands in the central link corridor (tests persistent blockage vs. dynamic CSI variance).",
    },
    {
        "scenario_id": "EMPTY_ROOM",
        "name": "Empty Room",
        "description": "Zero human actors present (baseline for movement detector false-positive rate and noise floor).",
    },
    {
        "scenario_id": "DOOR_OBSTRUCTION",
        "name": "Dynamic Door Obstruction",
        "description": "A sliding metal partition/door closes across the central corridor while a subject walks through the room.",
    },
    {
        "scenario_id": "AP_DEGRADATION",
        "name": "AP Power Degradation & Outage",
        "description": "Primary access point experiences scheduled -18 dB transmit power drop and temporary outage with failover.",
    },
    {
        "scenario_id": "DENSE_OCCUPANCY",
        "name": "Dense Occupancy (5 Subjects)",
        "description": "Five moving subjects cross intersecting paths simultaneously, stressing CSI sensing, EKF tracking, and AP selection.",
    },
]

SUPPORTED_HORIZONS_S: List[float] = [0.25, 0.5, 1.0]


def _serialize_layout(layout: RoomLayout) -> Dict[str, Any]:
    return {
        "layout_id": layout.layout_id,
        "width_m": layout.width_m,
        "depth_m": layout.depth_m,
        "height_m": layout.height_m,
        "wall_material": layout.wall_material,
        "is_heldout_layout": layout.is_heldout_layout,
        "split_label": "HELD-OUT EVALUATION" if layout.is_heldout_layout else "TRAINING / IN-DOMAIN",
        "obstacles": [
            {
                "obstacle_id": ob.obstacle_id,
                "x_min": ob.x_min,
                "y_min": ob.y_min,
                "x_max": ob.x_max,
                "y_max": ob.y_max,
                "material": ob.material,
                "penetration_loss_db": MATERIALS_5GHZ[ob.material].penetration_loss_db,
                "reflection_coeff": MATERIALS_5GHZ[ob.material].reflection_coeff,
                "height_m": ob.height_m,
                "is_dynamic": ob.is_dynamic,
            }
            for ob in layout.obstacles
        ],
        "access_points": [
            {
                "ap_id": ap.ap_id,
                "position_m": list(ap.position_m),
                "tx_power_dbm": ap.tx_power_dbm,
                "carrier_freq_hz": ap.carrier_freq_hz,
                "num_beams": ap.num_beams,
                "max_devices": ap.max_devices,
                "available": ap.available,
                "noise_floor_dbm": ap.noise_floor_dbm,
            }
            for ap in layout.access_points
        ],
        "clients": [
            {"client_id": cid, "position_m": list(pos)} for cid, pos in layout.client_positions
        ],
    }


def _safe_float(val: float) -> Optional[float]:
    return round(float(val), 4) if math.isfinite(val) else None


def _serialize_csi_frame(frame: CsiFrame) -> Dict[str, Any]:
    return {
        "frame_id": frame.frame_id,
        "timestamp_s": round(frame.timestamp_s, 3),
        "rx_timestamp_s": round(frame.rx_timestamp_s, 3),
        "ap_id": frame.ap_id,
        "client_id": frame.client_id,
        "beam_idx": frame.beam_idx,
        "subcarrier_freqs_ghz": [round(f / 1e9, 5) for f in frame.subcarrier_freqs_hz],
        "amplitudes": [_safe_float(a) for a in frame.amplitudes],
        "phases_rad": [_safe_float(p) for p in frame.phases_rad],
        "rssi_dbm": _safe_float(frame.rssi_dbm),
        "snr_db": _safe_float(frame.snr_db),
        "rms_delay_spread_ns": _safe_float(frame.rms_delay_spread_ns),
        "path_count": frame.path_count,
        "is_missing": frame.is_missing,
        "is_delayed": frame.is_delayed,
        "provenance": frame.provenance,
        "real_hardware": frame.real_hardware,
    }


def _serialize_path_geom(p: Any) -> Dict[str, Any]:
    return {
        "path_type": p.path_type,
        "length_m": round(float(p.length_m), 3),
        "delay_ns": round(float(p.delay_s) * 1e9, 3),
        "departure_angle_rad": round(float(p.departure_angle_rad), 4),
        "reflection_coeff": round(float(p.reflection_coeff), 3),
        "reflection_point_m": list(p.reflection_point_m) if p.reflection_point_m else None,
        "segments": [[list(a), list(b)] for a, b in p.segments],
        "obstacle_loss_db": round(float(p.obstacle_loss_db), 2),
        "human_loss_db": round(float(p.human_loss_db), 2),
        "los_clear": bool(p.los_clear),
    }


class IndoorWifiRuntimeService:
    """Thread-safe stateful simulation runner for the independent indoor Wi-Fi CSI domain."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.cfg = SafetyConfig()
        self.session_id = ""
        self.layout_id = "SMART_OFFICE"
        self.scenario_type = "SINGLE_PERSON_CROSSING"
        self.horizon_s = 0.5
        self.seed = 2026
        self.total_steps = 80
        self.dt_s = 0.25
        self.tick = 0
        self.use_prediction = True
        self.enable_safety_gate = True
        self.include_reflections = True
        self.packet_drop_prob = 0.03
        self.delay_prob = 0.05
        self.simulate_switch_failure = False
        self.interference_dbm: Optional[float] = None
        self.lifecycle_state: str = "INITIALIZED"
        self.boot_epoch: str = uuid.uuid4().hex[:8]
        self.sequence_id: int = 0

        self._layout: RoomLayout = get_room_layout(self.layout_id)
        self._actor_seq: List[List[HumanActor]] = []
        self._dyn_obs_seq: List[List[Any]] = []
        self._ap_tx_off_seq: List[Dict[str, float]] = []
        self._ap_avail_seq: List[Dict[str, bool]] = []
        self._rng = np.random.default_rng(self.seed)
        self._detector = CsiMovementDetector()
        self._tracker = MultiObjectEkfTracker()
        self._link_states: Dict[str, DeviceLinkState] = {}
        self._history: Deque[Dict[str, Any]] = deque(maxlen=60)
        self._decision_log: Deque[Dict[str, Any]] = deque(maxlen=60)
        self._last_snapshot: Dict[str, Any] = {}
        self._stats: Dict[str, Any] = {}
        self._decision_counter = 0

        self._reset_locked()

    def get_catalog(self) -> Dict[str, Any]:
        layouts = build_all_layouts()
        return {
            "provenance": SIMULATION_PROVENANCE,
            "real_hardware": False,
            "carrier_band": "5 GHz (5.2 GHz OFDM, 20 MHz, 30 subcarriers)",
            "layouts": [_serialize_layout(l) for l in layouts.values()],
            "materials": {
                k: {
                    "name": v.name,
                    "penetration_loss_db": v.penetration_loss_db,
                    "reflection_coeff": v.reflection_coeff,
                    "description": v.description,
                }
                for k, v in MATERIALS_5GHZ.items()
            },
            "scenarios": SUPPORTED_SCENARIOS,
            "horizons_s": SUPPORTED_HORIZONS_S,
            "safety_config": asdict(self.cfg),
            "benchmark_available": INDOOR_BENCHMARK_PATH.exists(),
        }

    def get_benchmark(self) -> Dict[str, Any]:
        if not INDOOR_BENCHMARK_PATH.exists():
            raise FileNotFoundError(f"Benchmark output not found at {INDOOR_BENCHMARK_PATH}")
        with INDOOR_BENCHMARK_PATH.open("r", encoding="utf-8") as f:
            return json.load(f)

    def reset(
        self,
        *,
        layout_id: Optional[str] = None,
        scenario_type: Optional[str] = None,
        horizon_s: Optional[float] = None,
        seed: Optional[int] = None,
        total_steps: Optional[int] = None,
        dt_s: Optional[float] = None,
        use_prediction: Optional[bool] = None,
        enable_safety_gate: Optional[bool] = None,
        include_reflections: Optional[bool] = None,
        packet_drop_prob: Optional[float] = None,
        simulate_switch_failure: Optional[bool] = None,
        interference_dbm: Optional[float] = None,
    ) -> Dict[str, Any]:
        with self._lock:
            if layout_id is not None:
                # Validate before mutating
                _ = get_room_layout(layout_id)
                self.layout_id = layout_id
            if scenario_type is not None:
                valid = {s["scenario_id"] for s in SUPPORTED_SCENARIOS}
                if scenario_type not in valid:
                    raise ValueError(f"Unknown scenario_type '{scenario_type}'. Expected one of {sorted(valid)}.")
                self.scenario_type = scenario_type
            if horizon_s is not None:
                h = float(horizon_s)
                if h not in SUPPORTED_HORIZONS_S:
                    raise ValueError(f"Unsupported horizon_s {h}. Expected one of {SUPPORTED_HORIZONS_S}.")
                self.horizon_s = h
            if seed is not None:
                self.seed = int(seed)
            if total_steps is not None:
                self.total_steps = max(12, min(240, int(total_steps)))
            if dt_s is not None:
                self.dt_s = max(0.1, min(1.0, float(dt_s)))
            if use_prediction is not None:
                self.use_prediction = bool(use_prediction)
            if enable_safety_gate is not None:
                self.enable_safety_gate = bool(enable_safety_gate)
            if include_reflections is not None:
                self.include_reflections = bool(include_reflections)
            if packet_drop_prob is not None:
                self.packet_drop_prob = max(0.0, min(0.35, float(packet_drop_prob)))
            if simulate_switch_failure is not None:
                self.simulate_switch_failure = bool(simulate_switch_failure)
            if interference_dbm is not None:
                val = float(interference_dbm)
                if not math.isfinite(val):
                    self.interference_dbm = None
                else:
                    self.interference_dbm = max(-110.0, min(-40.0, val))

            self._reset_locked()
            return self._last_snapshot

    def update_config(
        self,
        *,
        horizon_s: Optional[float] = None,
        use_prediction: Optional[bool] = None,
        enable_safety_gate: Optional[bool] = None,
        include_reflections: Optional[bool] = None,
        packet_drop_prob: Optional[float] = None,
        simulate_switch_failure: Optional[bool] = None,
        interference_dbm: Optional[float] = None,
        clear_interference: bool = False,
    ) -> Dict[str, Any]:
        with self._lock:
            if horizon_s is not None:
                h = float(horizon_s)
                if h not in SUPPORTED_HORIZONS_S:
                    raise ValueError(f"Unsupported horizon_s {h}. Expected one of {SUPPORTED_HORIZONS_S}.")
                self.horizon_s = h
            if use_prediction is not None:
                self.use_prediction = bool(use_prediction)
            if enable_safety_gate is not None:
                self.enable_safety_gate = bool(enable_safety_gate)
            if include_reflections is not None:
                self.include_reflections = bool(include_reflections)
            if packet_drop_prob is not None:
                self.packet_drop_prob = max(0.0, min(0.35, float(packet_drop_prob)))
            if simulate_switch_failure is not None:
                self.simulate_switch_failure = bool(simulate_switch_failure)
            if clear_interference:
                self.interference_dbm = None
            elif interference_dbm is not None:
                self.interference_dbm = max(-110.0, min(-40.0, float(interference_dbm)))

            # Reflect updated flags cleanly in latest snapshot metadata
            if self._last_snapshot:
                self._last_snapshot = {
                    **self._last_snapshot,
                    "horizon_s": self.horizon_s,
                    "use_prediction": self.use_prediction,
                    "enable_safety_gate": self.enable_safety_gate,
                    "include_reflections": self.include_reflections,
                    "packet_drop_prob": self.packet_drop_prob,
                    "simulate_switch_failure": self.simulate_switch_failure,
                    "interference_dbm": self.interference_dbm,
                }
            return self._last_snapshot

    def start(self) -> Dict[str, Any]:
        with self._lock:
            if self.lifecycle_state == "STOPPED":
                self._reset_locked()
            self.lifecycle_state = "RUNNING"
            self._last_snapshot = {**self._last_snapshot, "lifecycle_state": self.lifecycle_state}
            return self._last_snapshot

    def pause(self) -> Dict[str, Any]:
        with self._lock:
            if self.lifecycle_state != "RUNNING":
                raise RuntimeError(f"Cannot pause indoor session from state '{self.lifecycle_state}'.")
            self.lifecycle_state = "PAUSED"
            self._last_snapshot = {**self._last_snapshot, "lifecycle_state": self.lifecycle_state}
            return self._last_snapshot

    def resume(self) -> Dict[str, Any]:
        with self._lock:
            if self.lifecycle_state != "PAUSED":
                raise RuntimeError(f"Cannot resume indoor session from state '{self.lifecycle_state}'.")
            self.lifecycle_state = "RUNNING"
            self._last_snapshot = {**self._last_snapshot, "lifecycle_state": self.lifecycle_state}
            return self._last_snapshot

    def stop(self) -> Dict[str, Any]:
        with self._lock:
            if self.lifecycle_state == "STOPPED":
                raise RuntimeError("Indoor session is already STOPPED.")
            self.lifecycle_state = "STOPPED"
            self._last_snapshot = {**self._last_snapshot, "lifecycle_state": self.lifecycle_state}
            return self._last_snapshot

    def get_metrics(self) -> Dict[str, Any]:
        with self._lock:
            return {
                "session_id": self.session_id,
                "boot_epoch": self.boot_epoch,
                "sequence_id": self.sequence_id,
                "lifecycle_state": self.lifecycle_state,
                "provenance": SIMULATION_PROVENANCE,
                "real_hardware": False,
                "ground_truth_accessed_in_control": False,
                "layout_id": self.layout_id,
                "scenario_type": self.scenario_type,
                "tick": self.tick,
                "metrics_summary": dict(self._last_snapshot.get("metrics_summary") or {}),
            }

    def get_state(self) -> Dict[str, Any]:
        with self._lock:
            return self._last_snapshot

    def step(self, steps: int = 1) -> Dict[str, Any]:
        n = max(1, min(20, int(steps)))
        with self._lock:
            for _ in range(n):
                if self.tick >= self.total_steps - 1:
                    # Loop cleanly back to tick 0 with same scenario sequence so interactive demos don't stall
                    self._reset_locked()
                else:
                    self.tick += 1
                    self._execute_tick_locked()
            return self._last_snapshot

    def _reset_locked(self) -> None:
        self.session_id = f"indoor_{uuid.uuid4().hex[:8]}"
        self.sequence_id = 0
        self.lifecycle_state = "INITIALIZED"
        self._layout = get_room_layout(self.layout_id)
        self._rng = np.random.default_rng(self.seed + 7919)
        self._actor_seq = generate_human_trajectory_sequence(
            layout=self._layout,
            scenario_type=self.scenario_type,
            num_steps=self.total_steps,
            dt_s=self.dt_s,
            seed=self.seed,
        )
        self._dyn_obs_seq = generate_dynamic_obstacles_sequence(
            layout=self._layout,
            scenario_type=self.scenario_type,
            num_steps=self.total_steps,
        )
        self._ap_tx_off_seq, self._ap_avail_seq = generate_ap_schedule(
            layout=self._layout,
            scenario_type=self.scenario_type,
            num_steps=self.total_steps,
        )
        self._detector.reset()
        self._tracker.reset()
        self._history.clear()
        self._decision_log.clear()
        self._decision_counter = 0
        self.tick = 0
        self._stats = {
            "snr_samples": [],
            "switches_executed": 0,
            "ap_switches": 0,
            "beam_switches": 0,
            "safety_rejections": 0,
            "rollbacks": 0,
            "outage_device_steps": 0,
            "disturbance_steps": 0,
            "total_device_steps": 0,
        }

        # Initialize each client on AP 0 aimed at its direct path
        ap0 = self._layout.access_points[0]
        self._link_states = {}
        for cid, cpos in self._layout.client_positions:
            base_paths = compute_room_paths(
                self._layout, ap0.position_m, cpos, actors=(),
                carrier_freq_hz=ap0.carrier_freq_hz, include_reflections=self.include_reflections,
            )
            b0 = best_beam_for_path(base_paths[0], ap0.num_beams)
            self._link_states[cid] = DeviceLinkState(
                client_id=cid,
                serving_ap_id=ap0.ap_id,
                serving_beam_idx=b0,
                serving_path_type="DIRECT",
                steps_on_link=10,
                cooldown_remaining=0,
            )

        self._execute_tick_locked()

    def _compute_coverage_grid(
        self,
        actors: List[HumanActor],
        extra_obstacles: List[Any] = [],
        tx_offsets: Optional[Dict[str, float]] = None,
        avail_ovr: Optional[Dict[str, bool]] = None,
        cols: int = 18,
        rows: int = 12,
    ) -> Dict[str, Any]:
        """Compute a physics-based coarse 2D best-AP SNR heatmap (dB) for visualization only."""
        w, d = self._layout.width_m, self._layout.depth_m
        values: List[List[float]] = []
        dx = w / cols
        dy = d / rows
        t_off = tx_offsets or {}
        a_ovr = avail_ovr or {}
        for r in range(rows):
            y = (r + 0.5) * dy
            row_vals: List[float] = []
            for c in range(cols):
                x = (c + 0.5) * dx
                best_snr = -10.0
                for ap in self._layout.access_points:
                    if not a_ovr.get(ap.ap_id, ap.available):
                        continue
                    paths = compute_room_paths(
                        self._layout,
                        ap.position_m,
                        (x, y),
                        actors=actors,
                        extra_obstacles=extra_obstacles,
                        carrier_freq_hz=ap.carrier_freq_hz,
                        include_reflections=self.include_reflections,
                    )
                    b_best = best_beam_for_path(paths[0], ap.num_beams)
                    snr_db, _, _ = evaluate_link_snr_db(
                        ap,
                        paths,
                        b_best,
                        include_reflections=self.include_reflections,
                        interference_dbm=self.interference_dbm,
                        tx_power_offset_db=float(t_off.get(ap.ap_id, 0.0)),
                    )
                    if snr_db > best_snr:
                        best_snr = snr_db
                row_vals.append(round(float(best_snr), 1))
            values.append(row_vals)
        return {
            "cols": cols,
            "rows": rows,
            "values_snr_db": values,
            "provenance": "GROUND_TRUTH_SIMULATION_OVERLAY",
        }

    def _execute_tick_locked(self) -> None:
        self.sequence_id += 1
        t_s = round(self.tick * self.dt_s, 3)
        actors = self._actor_seq[self.tick]
        dyn_obs = self._dyn_obs_seq[self.tick] if self.tick < len(self._dyn_obs_seq) else []
        tx_off = self._ap_tx_off_seq[self.tick] if self.tick < len(self._ap_tx_off_seq) else {}
        avail_ovr = self._ap_avail_seq[self.tick] if self.tick < len(self._ap_avail_seq) else {}
        next_idx = min(self.total_steps - 1, self.tick + 1)
        next_actors = self._actor_seq[next_idx]
        next_dyn_obs = self._dyn_obs_seq[next_idx] if next_idx < len(self._dyn_obs_seq) else []
        next_tx_off = self._ap_tx_off_seq[next_idx] if next_idx < len(self._ap_tx_off_seq) else {}
        ap_by_id = {ap.ap_id: ap for ap in self._layout.access_points}

        # 1. Generate noisy simulated ranging detections (strictly separate from ground truth)
        sensor_dets: List[SensorDetection] = synthesize_indoor_sensor_detections(
            timestamp_s=t_s,
            actors=actors,
            layout=self._layout,
            rng=self._rng,
            position_noise_std_m=0.30,
            dropout_prob=0.05,
            clutter_prob=0.08,
        )
        # 2. Update EKF tracker strictly from noisy detections
        tracks: List[IndoorTrack] = self._tracker.step(t_s, sensor_dets)
        # Estimated actor surrogates derived ONLY from causal EKF tracks (zero GT leakage into control!)
        est_actors: List[HumanActor] = [
            HumanActor(actor_id=tr.track_id, position_m=tr.position_m, velocity_mps=tr.velocity_mps)
            for tr in tracks
            if tr.lifecycle_state in ("CONFIRMED", "COASTING")
        ]

        csi_frames_out: List[Dict[str, Any]] = []
        disturbances_out: List[Dict[str, Any]] = []
        links_out: List[Dict[str, Any]] = []
        any_disturbance = False

        # Compute current AP loads before deciding sequentially
        ap_loads: Dict[str, int] = {ap.ap_id: 0 for ap in self._layout.access_points}
        for st in self._link_states.values():
            ap_loads[st.serving_ap_id] = ap_loads.get(st.serving_ap_id, 0) + 1

        primary_frame_data: Optional[Dict[str, Any]] = None
        primary_disturbance: Optional[DetectedDisturbance] = None
        primary_risk: Optional[RiskForecast] = None
        primary_human_loss_db = 0.0
        primary_snr_db: Optional[float] = None
        primary_rssi_dbm: Optional[float] = None

        for idx, (cid, cpos) in enumerate(self._layout.client_positions):
            prev_state = self._link_states[cid]
            serving_ap = ap_by_id[prev_state.serving_ap_id]

            # 3. Simulate 30-subcarrier OFDM CSI frame on current serving AP+beam
            frame = simulate_csi_frame(
                frame_id=f"{self.session_id}_{cid}_{self.tick}",
                timestamp_s=t_s,
                layout=self._layout,
                ap=serving_ap,
                client_id=cid,
                client_pos=cpos,
                beam_idx=prev_state.serving_beam_idx,
                actors=actors,
                rng=self._rng,
                extra_obstacles=dyn_obs,
                packet_drop_prob=self.packet_drop_prob,
                delay_prob=self.delay_prob,
                include_reflections=self.include_reflections,
                interference_dbm=self.interference_dbm,
                tx_power_offset_db=float(tx_off.get(serving_ap.ap_id, 0.0)),
            )
            dist = self._detector.process_frame(frame)
            if dist.disturbance_detected:
                any_disturbance = True

            # Actual current geometry for isolated evaluation/display (never fed to optimizer!)
            cur_paths = compute_room_paths(
                self._layout,
                serving_ap.position_m,
                cpos,
                actors=actors,
                extra_obstacles=dyn_obs,
                carrier_freq_hz=serving_ap.carrier_freq_hz,
                include_reflections=self.include_reflections,
            )
            noiseless_cur_snr, _, _ = evaluate_link_snr_db(
                serving_ap, cur_paths, prev_state.serving_beam_idx,
                include_reflections=self.include_reflections,
                interference_dbm=self.interference_dbm,
                tx_power_offset_db=float(tx_off.get(serving_ap.ap_id, 0.0)),
            )

            # 4. Predict risk & evaluate physically grounded candidates
            # STRICT CAUSAL ISOLATION (Phase 16): optimizer receives EKF-derived `est_actors`
            # and `tracks`, NEVER ground-truth `actors`. Configured `horizon_s` propagates directly.
            candidates, cur_risk = optimize_indoor_candidates(
                layout=self._layout,
                client_id=cid,
                client_pos=cpos,
                state=prev_state,
                tracks=tracks,
                ap_loads=ap_loads,
                cfg=self.cfg,
                timestamp_s=t_s,
                horizon_s=self.horizon_s,
                extra_obstacles=dyn_obs,
                include_reflections=self.include_reflections,
                use_prediction=self.use_prediction,
                cur_actors_for_obs_snr=est_actors,
                interference_dbm=self.interference_dbm,
                ap_tx_power_offsets_db=tx_off,
                ap_availability_override=avail_ovr,
            )

            # 5. Deterministic SafetyGate + Execution
            self._decision_counter += 1
            dec_id = f"IDEC_{self._decision_counter:05d}"
            decision, next_state = apply_deterministic_safety_and_execute(
                decision_id=dec_id,
                timestamp_s=t_s,
                state=prev_state,
                candidates=candidates,
                risk=cur_risk,
                cfg=self.cfg,
                prediction_age_s=0.0,
                enable_safety_gate=self.enable_safety_gate,
                simulate_switch_failure=(self.simulate_switch_failure and idx == 0),
            )

            # Update AP load tracking if switch executed
            if decision.executed and next_state.serving_ap_id != prev_state.serving_ap_id:
                ap_loads[prev_state.serving_ap_id] = max(0, ap_loads.get(prev_state.serving_ap_id, 1) - 1)
                ap_loads[next_state.serving_ap_id] = ap_loads.get(next_state.serving_ap_id, 0) + 1

            self._link_states[cid] = next_state

            # 6. Counterfactual verification at t+1 step (isolated evaluation)
            sel_ap = ap_by_id[next_state.serving_ap_id]
            post_sel_paths = compute_room_paths(
                self._layout, sel_ap.position_m, cpos, actors=next_actors,
                extra_obstacles=next_dyn_obs, carrier_freq_hz=sel_ap.carrier_freq_hz,
                include_reflections=self.include_reflections,
            )
            post_sel_snr, _, _ = evaluate_link_snr_db(
                sel_ap, post_sel_paths, next_state.serving_beam_idx,
                include_reflections=self.include_reflections,
                interference_dbm=self.interference_dbm,
                tx_power_offset_db=float(next_tx_off.get(sel_ap.ap_id, 0.0)),
            )
            post_stay_paths = compute_room_paths(
                self._layout, serving_ap.position_m, cpos, actors=next_actors,
                extra_obstacles=next_dyn_obs, carrier_freq_hz=serving_ap.carrier_freq_hz,
                include_reflections=self.include_reflections,
            )
            post_stay_snr, _, _ = evaluate_link_snr_db(
                serving_ap, post_stay_paths, prev_state.serving_beam_idx,
                include_reflections=self.include_reflections,
                interference_dbm=self.interference_dbm,
                tx_power_offset_db=float(next_tx_off.get(serving_ap.ap_id, 0.0)),
            )
            cf: CounterfactualOutcome = verify_counterfactual_outcome(
                decision=decision,
                pre_switch_snr_db=noiseless_cur_snr,
                actual_post_snr_db=post_sel_snr,
                expected_no_switch_snr_db=post_stay_snr,
                outage_threshold_db=self.cfg.outage_snr_db,
            )

            # Collect proposed alternative path geometry (for truthful ray rendering only)
            prop_ap = ap_by_id[decision.proposed_ap_id]
            prop_paths = compute_room_paths(
                self._layout, prop_ap.position_m, cpos, actors=actors,
                extra_obstacles=dyn_obs, carrier_freq_hz=prop_ap.carrier_freq_hz,
                include_reflections=self.include_reflections,
            )
            best_cand = candidates[0] if candidates else None
            prop_path_geom = next(
                (p for p in prop_paths if best_cand and p.path_type == best_cand.path_type),
                prop_paths[0],
            )
            # Serving paths after execution (for rendering actual active ray)
            exec_paths = compute_room_paths(
                self._layout, sel_ap.position_m, cpos, actors=actors,
                extra_obstacles=dyn_obs, carrier_freq_hz=sel_ap.carrier_freq_hz,
                include_reflections=self.include_reflections,
            )

            # Record stats
            self._stats["total_device_steps"] += 1
            self._stats["snr_samples"].append(float(post_sel_snr))
            if post_sel_snr < self.cfg.outage_snr_db:
                self._stats["outage_device_steps"] += 1
            if decision.executed:
                self._stats["switches_executed"] += 1
                if decision.action_type == "SWITCH_AP":
                    self._stats["ap_switches"] += 1
                elif decision.action_type == "CHANGE_BEAM":
                    self._stats["beam_switches"] += 1
            if not decision.safety_approved and decision.rejections:
                self._stats["safety_rejections"] += 1
            if decision.rolled_back:
                self._stats["rollbacks"] += 1

            # Push notable decisions to timeline log (all switches, rejections, rollbacks, or idx==0 maintain every 4 steps)
            if decision.executed or not decision.safety_approved or decision.rolled_back or (idx == 0 and self.tick % 4 == 0):
                self._decision_log.append(
                    {
                        "decision": asdict(decision),
                        "counterfactual": asdict(cf),
                        "risk": asdict(cur_risk),
                    }
                )

            frame_dict = _serialize_csi_frame(frame)
            csi_frames_out.append(frame_dict)
            disturbances_out.append(asdict(dist))

            if idx == 0:
                primary_frame_data = frame_dict
                primary_disturbance = dist
                primary_risk = cur_risk
                primary_human_loss_db = float(exec_paths[0].human_loss_db)
                primary_snr_db = _safe_float(frame.snr_db)
                primary_rssi_dbm = _safe_float(frame.rssi_dbm)

            links_out.append(
                {
                    "client_id": cid,
                    "client_position_m": list(cpos),
                    "prev_ap_id": prev_state.serving_ap_id,
                    "prev_beam_idx": prev_state.serving_beam_idx,
                    "serving_ap_id": next_state.serving_ap_id,
                    "serving_beam_idx": next_state.serving_beam_idx,
                    "serving_path_type": next_state.serving_path_type,
                    "steps_on_link": next_state.steps_on_link,
                    "cooldown_remaining": next_state.cooldown_remaining,
                    "current_snr_db": round(float(noiseless_cur_snr), 2),
                    "post_action_snr_db": round(float(post_sel_snr), 2),
                    "serving_paths": [_serialize_path_geom(p) for p in exec_paths],
                    "proposed_path": _serialize_path_geom(prop_path_geom),
                    "risk_forecast": asdict(cur_risk),
                    "candidates": [asdict(c) for c in candidates[:8]],
                    "decision": asdict(decision),
                    "counterfactual": asdict(cf),
                    "disturbance": asdict(dist),
                }
            )

        if any_disturbance:
            self._stats["disturbance_steps"] += 1

        self._history.append(
            {
                "tick": self.tick,
                "timestamp_s": t_s,
                "primary_snr_db": primary_snr_db,
                "primary_rssi_dbm": primary_rssi_dbm,
                "predicted_snr_db": round(float(primary_risk.predicted_snr_db), 2) if primary_risk else None,
                "obstructed_prob": round(float(primary_risk.obstructed_prob), 4) if primary_risk else 0.0,
                "disturbance_score": round(float(primary_disturbance.combined_score), 4) if primary_disturbance else 0.0,
                "disturbance_detected": bool(primary_disturbance.disturbance_detected) if primary_disturbance else False,
                "human_loss_db": round(primary_human_loss_db, 2),
            }
        )

        snr_arr = self._stats["snr_samples"]
        metrics_summary = {
            "mean_snr_db": round(float(np.mean(snr_arr)), 2) if snr_arr else None,
            "min_snr_db": round(float(np.min(snr_arr)), 2) if snr_arr else None,
            "p10_snr_db": round(float(np.percentile(snr_arr, 10)), 2) if snr_arr else None,
            "switches_executed": self._stats["switches_executed"],
            "ap_switches": self._stats["ap_switches"],
            "beam_switches": self._stats["beam_switches"],
            "safety_rejections": self._stats["safety_rejections"],
            "rollbacks": self._stats["rollbacks"],
            "outage_device_steps": self._stats["outage_device_steps"],
            "disturbance_steps": self._stats["disturbance_steps"],
            "confirmed_tracks": sum(1 for t in tracks if t.lifecycle_state == "CONFIRMED"),
            "coasting_tracks": sum(1 for t in tracks if t.lifecycle_state == "COASTING"),
            "clutter_detections_this_tick": sum(1 for d in sensor_dets if d.is_clutter),
            "valid_detections_this_tick": sum(1 for d in sensor_dets if not d.is_clutter),
        }

        self._last_snapshot = {
            "session_id": self.session_id,
            "boot_epoch": self.boot_epoch,
            "sequence_id": self.sequence_id,
            "lifecycle_state": self.lifecycle_state,
            "ground_truth_accessed_in_control": False,
            "provenance": SIMULATION_PROVENANCE,
            "real_hardware": False,
            "layout_id": self.layout_id,
            "is_heldout_layout": self._layout.is_heldout_layout,
            "scenario_type": self.scenario_type,
            "horizon_s": self.horizon_s,
            "seed": self.seed,
            "tick": self.tick,
            "total_steps": self.total_steps,
            "dt_s": self.dt_s,
            "timestamp_s": t_s,
            "use_prediction": self.use_prediction,
            "enable_safety_gate": self.enable_safety_gate,
            "include_reflections": self.include_reflections,
            "packet_drop_prob": self.packet_drop_prob,
            "simulate_switch_failure": self.simulate_switch_failure,
            "interference_dbm": self.interference_dbm,
            "dynamic_obstacles": [
                {
                    "obstacle_id": ob.obstacle_id,
                    "x_min": ob.x_min,
                    "y_min": ob.y_min,
                    "x_max": ob.x_max,
                    "y_max": ob.y_max,
                    "material": ob.material,
                    "is_dynamic": True,
                }
                for ob in dyn_obs
            ],
            "ap_tx_power_offsets_db": tx_off,
            "ap_availability_override": avail_ovr,
            "layout": _serialize_layout(self._layout),
            "ap_loads": ap_loads,
            "isolated_ground_truth_actors": [
                {
                    "actor_id": a.actor_id,
                    "position_m": [round(a.position_m[0], 3), round(a.position_m[1], 3)],
                    "velocity_mps": [round(a.velocity_mps[0], 3), round(a.velocity_mps[1], 3)],
                    "body_radius_m": a.body_radius_m,
                    "body_attenuation_db": a.body_attenuation_db,
                }
                for a in actors
            ],
            "sensor_detections": [
                {
                    "timestamp_s": round(d.timestamp_s, 3),
                    "sensor_id": d.sensor_id,
                    "position_m": [round(d.position_m[0], 3), round(d.position_m[1], 3)],
                    "std_m": round(d.std_m, 3),
                    "is_clutter": d.is_clutter,
                }
                for d in sensor_dets
            ],
            "tracks": [
                {
                    "track_id": tr.track_id,
                    "timestamp_s": round(tr.timestamp_s, 3),
                    "position_m": [round(tr.position_m[0], 3), round(tr.position_m[1], 3)],
                    "velocity_mps": [round(tr.velocity_mps[0], 3), round(tr.velocity_mps[1], 3)],
                    "position_std_m": round(tr.position_std_m, 3),
                    "lifecycle_state": tr.lifecycle_state,
                    "missed_updates": tr.missed_updates,
                    "age_steps": tr.age_steps,
                }
                for tr in tracks
            ],
            "csi_frames": csi_frames_out,
            "primary_csi_frame": primary_frame_data,
            "disturbances": disturbances_out,
            "links": links_out,
            "coverage_grid": self._compute_coverage_grid(actors, extra_obstacles=dyn_obs, tx_offsets=tx_off, avail_ovr=avail_ovr),
            "history": list(self._history),
            "decision_log": list(reversed(list(self._decision_log))),
            "metrics_summary": metrics_summary,
        }
