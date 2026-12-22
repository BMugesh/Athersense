"""Runtime service orchestrating replay, live simulation jobs, ML inference, controllers, and LangGraph agents."""

from __future__ import annotations

import json
import logging
import math
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd

from agents.workflows import SupervisoryAgentWorkflow
from controller.beam_manager import BeamCodebook
from controller.predictive_controller import PredictiveController
from controller.reactive_controller import NoInterventionBaseline, ReactiveController
from models.degradation_predictor import predict_with_candidate
from models.feature_engineering import build_causal_dataset
from models.model_registry import SAVED_DIR, load_saved_predictor
from network_intelligence.phase8_5.adapters.runtime_adapter import TwinRuntimeAdapter
from network_intelligence.phase8_5.geometry import GeometricVisibilityKernel
from network_intelligence.phase8_8.multi_drone_network import (
    MultiDroneNetworkSession,
    NetworkGnbConfig,
)
from network_intelligence.phase8_8.multi_node_isac import SensorNodeHealth
from network_intelligence.phase8_8.resource_coordinator import DronePriority
from network_intelligence.phase8_5.session.session_config import EntitySpec, WaypointNode
from network_intelligence.phase8_5.session.trajectory_models import EntityControlCommand, MotionCommandType
from network_intelligence.phase9_4.scenarios import (
    ALL_SCENARIOS_D1_D8,
    DynamicBoxObstacle,
    DynamicObstacleVisibilityKernel,
    Phase94ScenarioSpec,
    build_scenario_spec,
)
from simulation.simulation_config import PROJECT_ROOT, load_config
from simulation.trajectory_generator import TrajectorySpec, WaypointSegment

logger = logging.getLogger("runtime_service")


def _clean_float(val: Any) -> Optional[float]:
    if val is None:
        return None
    f = float(val)
    return f if math.isfinite(f) else None


class AetherSenseRuntimeService:
    """Thread-safe state container decoupling GPU simulation from FastAPI HTTP/WebSocket handlers."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self.config = load_config()
        self.codebook = BeamCodebook(
            num_rows=self.config.primary_gnb.array_rows,
            num_cols=self.config.primary_gnb.array_cols,
            num_azimuth_beams=self.config.codebook.num_azimuth_beams,
            num_elevation_beams=self.config.codebook.num_elevation_beams,
            azimuth_span_deg=self.config.codebook.azimuth_span_deg,
            zenith_angles_deg=tuple(self.config.codebook.elevation_angles_deg),
        )
        self.workflow = SupervisoryAgentWorkflow()

        self.df: pd.DataFrame = pd.DataFrame()
        self.beam_snrs_all: np.ndarray = np.zeros((0, 2, 16), dtype=np.float64)
        self.gnb_ids: List[str] = [g.gnb_id for g in self.config.gnbs]
        self.map_geometry: Dict[str, Any] = {"buildings": [], "gnbs": []}
        self.dataset_quality: Dict[str, Any] = {}
        self.model_metadata: Dict[str, Any] = {}
        self.eval_report: Dict[str, Any] = {}
        self.controller_report: Dict[str, Any] = {}

        self._predictors: Dict[str, Any] = {}
        self._preprocessor = None

        # Active simulation / replay state
        self.running: bool = False
        self.mode: str = "predictive_control"  # replay | new_simulation | prediction_only | predictive_control | reactive_control
        self.is_live_simulation: bool = False
        self.active_trajectory_id: str = ""
        self.current_step: int = 0
        self.playback_interval_s: float = 0.5
        self.job_status: str = "IDLE"
        self.job_error: Optional[str] = None

        self._traj_rows: pd.DataFrame = pd.DataFrame()
        self._traj_beam_snrs: np.ndarray = np.zeros((0, 2, 16), dtype=np.float64)
        self._traj_preds: Dict[int, Dict[str, float]] = {}
        self._pred_trace: List[Dict[str, Any]] = []
        self._react_trace: List[Dict[str, Any]] = []
        self._base_trace: List[Dict[str, Any]] = []
        self._events: List[Dict[str, Any]] = []
        self._latest_agent_report: Dict[str, Any] = {}
        self._sensing_demos: Dict[str, Any] = {}
        self._active_sensing_demo_id: str = ""
        self._sensing_step_idx: Optional[int] = None
        self._orch_traces: Dict[str, Any] = {}
        self._active_orch_scenario_id: str = ""
        self._orch_execution_mode: str = "controlled_auto"
        self._orch_benchmark: Dict[str, Any] = {}
        self._snapshot_seq: int = 0
        self._boot_epoch: str = f"boot_{int(time.time() * 1000)}"
        self._twin_adapter: Optional[TwinRuntimeAdapter] = None
        self._multi_net: Optional[MultiDroneNetworkSession] = None
        self._multi_net_snap: Optional[Dict[str, Any]] = None
        self._multi_net_scenario_id: str = "DEFAULT_MUNICH_3UAV"
        self._multi_net_spec: Optional[Phase94ScenarioSpec] = None
        self._multi_net_dyn_vis: Optional[DynamicObstacleVisibilityKernel] = None
        self._multi_net_user_obstacles: List[DynamicBoxObstacle] = []

        self._stop_event = threading.Event()
        self._playback_thread: Optional[threading.Thread] = None
        self._sim_job_thread: Optional[threading.Thread] = None

        self.reload_artifacts()

    def reload_artifacts(self) -> None:
        with self._lock:
            csv_path = PROJECT_ROOT / "datasets" / "dynamic_drone_channel_dataset.csv"
            npz_path = PROJECT_ROOT / "datasets" / "dynamic_drone_channel_dataset.npz"
            if csv_path.exists() and npz_path.exists():
                self.df = pd.read_csv(csv_path)
                npz_d = np.load(npz_path, allow_pickle=False)
                self.beam_snrs_all = np.asarray(npz_d["beam_snrs_db"], dtype=np.float64)
                self.gnb_ids = [str(x) for x in npz_d["gnb_ids"]]
                self.df["global_row_idx"] = np.arange(len(self.df), dtype=int)

            map_path = PROJECT_ROOT / "simulation" / "outputs" / "munich_2d_map.json"
            if map_path.exists():
                with map_path.open("r", encoding="utf-8") as f:
                    self.map_geometry = json.load(f)

            dq_path = PROJECT_ROOT / "datasets" / "dataset_quality_report.json"
            if dq_path.exists():
                with dq_path.open("r", encoding="utf-8") as f:
                    self.dataset_quality = json.load(f)

            meta_path = SAVED_DIR / "model_metadata.json"
            if meta_path.exists():
                with meta_path.open("r", encoding="utf-8") as f:
                    self.model_metadata = json.load(f)
                for task_name in ("degradation", "outage", "link_quality", "los_to_nlos", "future_snr_db"):
                    if task_name in self.model_metadata.get("tasks", {}):
                        cand, prep, _ = load_saved_predictor(task_name)
                        self._predictors[task_name] = cand
                        self._preprocessor = prep

            eval_path = SAVED_DIR / "evaluation_report.json"
            if eval_path.exists():
                with eval_path.open("r", encoding="utf-8") as f:
                    self.eval_report = json.load(f)

            ctrl_path = PROJECT_ROOT / "controller" / "evaluation" / "controller_evaluation_report.json"
            if ctrl_path.exists():
                with ctrl_path.open("r", encoding="utf-8") as f:
                    self.controller_report = json.load(f)

            sensing_demo_path = PROJECT_ROOT / "simulation" / "outputs" / "phase8_3" / "phase8_3_demo_traces.json"
            if sensing_demo_path.exists():
                with sensing_demo_path.open("r", encoding="utf-8") as f:
                    self._sensing_demos = json.load(f)
                if not self._active_sensing_demo_id and self._sensing_demos:
                    self._active_sensing_demo_id = sorted(self._sensing_demos.keys())[0]

            orch_trace_path = PROJECT_ROOT / "simulation" / "outputs" / "phase8_4" / "phase8_4_orchestration_traces.json"
            if orch_trace_path.exists():
                with orch_trace_path.open("r", encoding="utf-8") as f:
                    self._orch_traces = json.load(f)
                if not self._active_orch_scenario_id and self._orch_traces:
                    self._active_orch_scenario_id = sorted(self._orch_traces.keys())[0]

            orch_bench_path = PROJECT_ROOT / "simulation" / "outputs" / "phase8_4" / "phase8_4_benchmark_report.json"
            if orch_bench_path.exists():
                with orch_bench_path.open("r", encoding="utf-8") as f:
                    self._orch_benchmark = json.load(f)

            if not self.df.empty:
                # Default to a test trajectory if present, else first trajectory
                test_trajs = self.df[self.df["split"] == "test"]["trajectory_id"].unique().tolist()
                default_tid = test_trajs[0] if test_trajs else str(self.df["trajectory_id"].iloc[0])
                self.select_trajectory(default_tid)

    def select_trajectory(self, trajectory_id: str) -> None:
        with self._lock:
            if self.df.empty:
                return
            sub = self.df[self.df["trajectory_id"] == trajectory_id].sort_values("sample_id").reset_index(drop=True)
            if sub.empty:
                raise ValueError(f"Unknown trajectory_id: {trajectory_id}")

            self.active_trajectory_id = trajectory_id
            self._traj_rows = sub
            g_idx = sub["global_row_idx"].to_numpy(dtype=int)
            self._traj_beam_snrs = self.beam_snrs_all[g_idx]
            self._compute_trajectory_ml_and_control()
            self.current_step = min(max(self.config.ml.history_steps - 1, 0), max(len(sub) - 1, 0))
            self._refresh_agent_report_locked()

    def _compute_trajectory_ml_and_control(self) -> None:
        sub = self._traj_rows
        self._traj_preds = {}
        if self._predictors and self._preprocessor is not None and len(sub) >= self.config.ml.history_steps + 1:
            bundle = build_causal_dataset(
                sub,
                history_steps=self.config.ml.history_steps,
                horizon_steps=1,
                tx_pos=self.config.primary_gnb.position,
            )
            X_tab_s = self._preprocessor.transform_tabular(bundle.X_tabular)
            X_seq_s = self._preprocessor.transform_sequence(bundle.X_seq)

            _, deg_p, _ = predict_with_candidate(self._predictors["degradation"], bundle.X_tabular, X_tab_s, X_seq_s)
            _, out_p, _ = predict_with_candidate(self._predictors["outage"], bundle.X_tabular, X_tab_s, X_seq_s)
            lq_p, _, _ = predict_with_candidate(self._predictors["link_quality"], bundle.X_tabular, X_tab_s, X_seq_s)
            _, los_p, _ = (
                predict_with_candidate(self._predictors["los_to_nlos"], bundle.X_tabular, X_tab_s, X_seq_s)
                if "los_to_nlos" in self._predictors
                else (None, None, 0.0)
            )
            snr_p, _, _ = (
                predict_with_candidate(self._predictors["future_snr_db"], bundle.X_tabular, X_tab_s, X_seq_s)
                if "future_snr_db" in self._predictors
                else (None, None, 0.0)
            )

            for i, mrow in bundle.meta_df.iterrows():
                sid = int(mrow["sample_id"])
                self._traj_preds[sid] = {
                    "degradation_prob": float(deg_p[i]) if deg_p is not None else 0.0,
                    "outage_prob": float(out_p[i]) if out_p is not None else 0.0,
                    "los_to_nlos_prob": float(los_p[i]) if los_p is not None else 0.0,
                    "predicted_link_quality": float(lq_p[i]),
                    "predicted_snr_db": float(snr_p[i]) if snr_p is not None else None,
                }

        # Simulate Predictive, Reactive, and No-Intervention traces deterministically on real beam SNRs
        n_t = len(sub)
        t0 = min(self.config.ml.history_steps - 1, max(0, n_t - 1))
        init_beam = int(np.argmax(self._traj_beam_snrs[t0, 0])) if n_t > 0 else 0

        pred_ctrl = PredictiveController(self.gnb_ids, self.config.controller)
        react_ctrl = ReactiveController(self.gnb_ids, self.config.controller)
        base_ctrl = NoInterventionBaseline(self.gnb_ids)

        p_state = pred_ctrl.link_manager.init_state(0, init_beam)
        r_state = react_ctrl.link_manager.init_state(0, init_beam)
        b_state = base_ctrl.link_manager.init_state(0, init_beam)

        self._pred_trace = []
        self._react_trace = []
        self._base_trace = []
        self._events = []

        for t in range(n_t):
            sid = int(sub.loc[t, "sample_id"])
            ts = float(sub.loc[t, "timestamp_s"])
            pinfo = self._traj_preds.get(
                sid,
                {"degradation_prob": 0.0, "outage_prob": 0.0, "los_to_nlos_prob": 0.0, "predicted_link_quality": float(sub.loc[t, "link_quality_proxy"]), "predicted_snr_db": _clean_float(sub.loc[t, "snr_proxy_db"])},
            )

            p_snr = float(self._traj_beam_snrs[t, p_state.serving_gnb_idx, p_state.serving_beam_idx])
            r_snr = float(self._traj_beam_snrs[t, r_state.serving_gnb_idx, r_state.serving_beam_idx])
            b_snr = float(self._traj_beam_snrs[t, b_state.serving_gnb_idx, b_state.serving_beam_idx])

            if t < t0:
                self._pred_trace.append({
                    "step": t, "timestamp_s": ts, "serving_gnb_id": p_state.serving_gnb_id, "serving_gnb_idx": p_state.serving_gnb_idx,
                    "serving_beam_idx": p_state.serving_beam_idx, "measured_snr_db": p_snr, "action": "WARMUP",
                    "reason": "Collecting causal history window.", "beam_switch_count": 0, "gnb_switch_count": 0, "in_recovery_mode": False,
                })
                self._react_trace.append({
                    "step": t, "timestamp_s": ts, "serving_gnb_id": r_state.serving_gnb_id, "serving_gnb_idx": r_state.serving_gnb_idx,
                    "serving_beam_idx": r_state.serving_beam_idx, "measured_snr_db": r_snr, "action": "WARMUP",
                    "reason": "Collecting causal history window.", "beam_switch_count": 0, "gnb_switch_count": 0, "in_recovery_mode": False,
                })
                self._base_trace.append({"step": t, "timestamp_s": ts, "measured_snr_db": b_snr})
                continue

            cur_iso_snr = _clean_float(sub.loc[t, "snr_proxy_db"])
            pd_dec = pred_ctrl.step(
                p_state, t, ts, self._traj_beam_snrs[t],
                self._traj_beam_snrs[t - 1] if t > 0 else None,
                pinfo["degradation_prob"], pinfo["outage_prob"], pinfo["predicted_link_quality"],
                pred_los_to_nlos_prob=pinfo.get("los_to_nlos_prob", 0.0),
                pred_snr_db=pinfo.get("predicted_snr_db"),
                cur_iso_snr_db=cur_iso_snr,
            )
            rd_dec = react_ctrl.step(r_state, t, ts, self._traj_beam_snrs[t])
            base_ctrl.step(b_state, t, ts, self._traj_beam_snrs[t])

            self._pred_trace.append({
                "step": t, "timestamp_s": ts, "serving_gnb_id": p_state.serving_gnb_id, "serving_gnb_idx": p_state.serving_gnb_idx,
                "serving_beam_idx": p_state.serving_beam_idx, "measured_snr_db": p_snr, "action": pd_dec.action,
                "reason": pd_dec.reason, "beam_switch_count": p_state.beam_switch_count, "gnb_switch_count": p_state.gnb_switch_count,
                "in_recovery_mode": p_state.in_recovery_mode,
            })
            self._react_trace.append({
                "step": t, "timestamp_s": ts, "serving_gnb_id": r_state.serving_gnb_id, "serving_gnb_idx": r_state.serving_gnb_idx,
                "serving_beam_idx": r_state.serving_beam_idx, "measured_snr_db": r_snr, "action": rd_dec.action,
                "reason": rd_dec.reason, "beam_switch_count": r_state.beam_switch_count, "gnb_switch_count": r_state.gnb_switch_count,
                "in_recovery_mode": r_state.in_recovery_mode,
            })
            self._base_trace.append({"step": t, "timestamp_s": ts, "measured_snr_db": b_snr})

            if not bool(sub.loc[t, "los_available"]) and (t == 0 or bool(sub.loc[t - 1, "los_available"])):
                self._events.append({"timestamp_s": ts, "severity": "WARN", "event_type": "LOS_TO_NLOS", "message": "Direct LoS blocked by urban geometry."})
            elif bool(sub.loc[t, "los_available"]) and t > 0 and not bool(sub.loc[t - 1, "los_available"]):
                self._events.append({"timestamp_s": ts, "severity": "INFO", "event_type": "LOS_RECOVERY", "message": "Direct LoS recovered."})
            if pd_dec.action in ("CHANGE_BEAM", "SWITCH_LINK", "RECOVERY_MODE"):
                self._events.append({"timestamp_s": ts, "severity": "INFO", "event_type": f"PRED_{pd_dec.action}", "message": pd_dec.reason})
            if p_snr < self.config.link_budget.snr_outage_threshold_db:
                self._events.append({"timestamp_s": ts, "severity": "ERROR", "event_type": "LINK_OUTAGE", "message": f"Serving SNR dropped to {p_snr:.2f} dB."})

    def _refresh_agent_report_locked(self) -> None:
        if self._traj_rows.empty:
            return
        idx = self.current_step
        row = self._traj_rows.iloc[idx]
        sid = int(row["sample_id"])
        pinfo = self._traj_preds.get(
            sid,
            {"degradation_prob": 0.0, "outage_prob": 0.0, "los_to_nlos_prob": 0.0, "predicted_link_quality": float(row["link_quality_proxy"]), "predicted_snr_db": _clean_float(row["snr_proxy_db"])},
        )
        ctrl_row = self._react_trace[idx] if self.mode == "reactive_control" else self._pred_trace[idx]
        recent_hist = self._traj_rows.iloc[max(0, idx - 4) : idx + 1].to_dict(orient="records")
        recent_decs = (self._react_trace if self.mode == "reactive_control" else self._pred_trace)[max(0, idx - 6) : idx + 1]

        g_idx = int(ctrl_row["serving_gnb_idx"])
        beam_snrs = self._traj_beam_snrs[idx, g_idx]
        beam_cands = [
            {
                "beam_id": b.beam_id,
                "label": b.label,
                "azimuth_deg": b.azimuth_deg,
                "snr_db": float(beam_snrs[b.beam_id]),
            }
            for b in self.codebook.beams
        ]
        deg_meta = self.model_metadata.get("tasks", {}).get("degradation", {})
        sensing_st = self.get_sensing_status()
        state_in = {
            "request_id": f"{row['trajectory_id']}_s{idx}_{self.mode}",
            "scenario_id": str(row["scenario_id"]),
            "trajectory_id": str(row["trajectory_id"]),
            "timestamp_s": float(row["timestamp_s"]),
            "drone_state": {"position": [float(row["drone_x"]), float(row["drone_y"]), float(row["drone_z"])], "speed_mps": float(row["speed_mps"])},
            "channel_snapshot": {k: (None if isinstance(v, float) and not math.isfinite(v) else v) for k, v in row.to_dict().items()},
            "recent_history": recent_hist,
            "prediction_snapshot": {
                **pinfo,
                "horizon_ms": int(deg_meta.get("horizon_ms", 250)),
                "model_name": str(deg_meta.get("model_name", "hist_gradient_boosting")),
            },
            "controller_state": {
                "serving_gnb_id": ctrl_row["serving_gnb_id"],
                "serving_beam_idx": ctrl_row["serving_beam_idx"],
                "measured_snr_db": ctrl_row["measured_snr_db"],
                "last_action": ctrl_row["action"],
            },
            "recent_decisions": recent_decs,
            "beam_candidates": beam_cands,
            "sensing_tracks": sensing_st.get("fused_tracks", []),
            "three_state_advisory": sensing_st.get("advisory") or {},
            "sensing_meta": {"radar_available": sensing_st.get("available", False)},
        }
        res = self.workflow.run(state_in)
        self._latest_agent_report = {
            "timestamp_s": float(row["timestamp_s"]),
            "channel_report": res.get("channel_report", {}),
            "sensing_report": res.get("sensing_report", {}),
            "prediction_report": res.get("prediction_report", {}),
            "strategy_report": res.get("strategy_report", {}),
            "recovery_report": res.get("recovery_report", {}),
            "specialist_reports": res.get("specialist_reports", []),
            "coordination_report": res.get("coordination_report", {}),
            "supervisory_decision": res.get("supervisory_decision", {}),
            "supervisory_summary": res.get("supervisory_summary", {}),
        }

    def start_mode(
        self,
        mode: str,
        trajectory_id: Optional[str] = None,
        playback_interval_s: float = 0.5,
        auto_advance: bool = True,
        custom_waypoints: Optional[List[List[float]]] = None,
        dt_s: float = 0.25,
    ) -> Dict[str, Any]:
        self.stop_playback()
        with self._lock:
            self.mode = mode
            self.playback_interval_s = playback_interval_s
            self.job_error = None

            if mode == "new_simulation":
                if self.job_status == "RUNNING_SIONNA_JOB" and self._sim_job_thread is not None and self._sim_job_thread.is_alive():
                    raise RuntimeError("A Sionna simulation job is already running.")
                self.is_live_simulation = True
                self.job_status = "RUNNING_SIONNA_JOB"
                self._sim_job_thread = threading.Thread(
                    target=self._run_live_sionna_job,
                    args=(custom_waypoints, dt_s, auto_advance),
                    daemon=True,
                )
                self._sim_job_thread.start()
                return self.get_simulation_status()

            self.is_live_simulation = False
            self.job_status = "READY"
            if trajectory_id:
                self.select_trajectory(trajectory_id)
            else:
                self.current_step = min(max(self.config.ml.history_steps - 1, 0), max(len(self._traj_rows) - 1, 0))
                self._refresh_agent_report_locked()

            if auto_advance and not self._traj_rows.empty:
                self._start_playback_thread()

            return self.get_simulation_status()

    def _run_live_sionna_job(
        self,
        custom_waypoints: Optional[List[List[float]]],
        dt_s: float,
        auto_advance: bool,
    ) -> None:
        try:
            from simulation.dynamic_channel_simulator import DynamicChannelSimulator

            wps = custom_waypoints or [[40.0, 82.0, 7.0], [10.0, 68.0, 4.5], [-18.0, 61.5, 2.5], [-10.0, 82.0, 6.0]]
            segs = [
                WaypointSegment(target_pos=wp, duration_s=3.0, mode="linear", label=f"live_leg_{i+1}")
                for i, wp in enumerate(wps[1:])
            ]
            spec = TrajectorySpec(
                scenario_id="LIVE_SIONNA_CUSTOM",
                trajectory_id="live_custom_trajectory",
                split="live",
                start_pos=wps[0],
                segments=segs,
                description="On-demand asynchronous Sionna RT trajectory job.",
            )
            sim = DynamicChannelSimulator(config=self.config)
            df_new, arr_new, _ = sim.simulate_trajectory(spec, dt_s=dt_s, cache_dir=None)
            with self._lock:
                # Replace or append live trajectory in active memory without overwriting historical/saved datasets
                if not self.df.empty:
                    base_df = self.df[self.df["trajectory_id"] != "live_custom_trajectory"].copy()
                    # Keep alignment of beam_snrs_all
                    keep_idx = base_df["global_row_idx"].to_numpy(dtype=int)
                    base_beams = self.beam_snrs_all[keep_idx]
                    base_df["global_row_idx"] = np.arange(len(base_df), dtype=int)
                    df_new["global_row_idx"] = np.arange(len(base_df), len(base_df) + len(df_new), dtype=int)
                    self.df = pd.concat([base_df, df_new], ignore_index=True)
                    self.beam_snrs_all = np.concatenate([base_beams, arr_new["beam_snrs_db"]], axis=0)
                else:
                    df_new["global_row_idx"] = np.arange(len(df_new), dtype=int)
                    self.df = df_new
                    self.beam_snrs_all = arr_new["beam_snrs_db"]

                self.select_trajectory("live_custom_trajectory")
                self.job_status = "COMPLETED"
                if auto_advance:
                    self._start_playback_thread()
        except Exception as exc:
            logger.exception("Live Sionna simulation job failed")
            with self._lock:
                self.job_status = "FAILED"
                self.job_error = str(exc)

    def _start_playback_thread(self) -> None:
        self._stop_event.clear()
        self.running = True
        self._playback_thread = threading.Thread(target=self._playback_loop, daemon=True)
        self._playback_thread.start()

    def _playback_loop(self) -> None:
        while not self._stop_event.is_set():
            time.sleep(self.playback_interval_s)
            if self._stop_event.is_set():
                break
            with self._lock:
                if self._traj_rows.empty:
                    self.running = False
                    break
                if self.current_step + 1 < len(self._traj_rows):
                    self.current_step += 1
                    self._refresh_agent_report_locked()
                else:
                    # Loop cleanly or stop at end
                    self.current_step = min(self.config.ml.history_steps - 1, len(self._traj_rows) - 1)
                    self._refresh_agent_report_locked()

    def stop_playback(self) -> Dict[str, Any]:
        self._stop_event.set()
        with self._lock:
            self.running = False
        if self._playback_thread and self._playback_thread.is_alive():
            self._playback_thread.join(timeout=1.0)
        return self.get_simulation_status()

    def seek_step(self, step_index: int) -> Dict[str, Any]:
        with self._lock:
            if not self._traj_rows.empty:
                self.current_step = int(np.clip(step_index, 0, len(self._traj_rows) - 1))
                self._refresh_agent_report_locked()
            return self.get_full_snapshot()

    def get_simulation_status(self) -> Dict[str, Any]:
        with self._lock:
            ts = float(self._traj_rows.iloc[self.current_step]["timestamp_s"]) if not self._traj_rows.empty else 0.0
            scn = str(self._traj_rows.iloc[self.current_step]["scenario_id"]) if not self._traj_rows.empty else "NONE"
            return {
                "running": self.running,
                "mode": self.mode,
                "is_live_simulation": self.is_live_simulation,
                "data_source_label": "LIVE SIONNA RT JOB" if self.is_live_simulation else "RECORDED SIONNA RT DATASET REPLAY",
                "active_trajectory_id": self.active_trajectory_id,
                "scenario_id": scn,
                "current_step_index": self.current_step,
                "total_steps": int(len(self._traj_rows)),
                "timestamp_s": ts,
                "playback_interval_s": self.playback_interval_s,
                "job_status": self.job_status,
                "job_error": self.job_error,
            }

    def get_drone_state(self) -> Dict[str, Any]:
        with self._lock:
            if self._traj_rows.empty:
                return {}
            r = self._traj_rows.iloc[self.current_step]
            return {
                "trajectory_id": str(r["trajectory_id"]),
                "scenario_id": str(r["scenario_id"]),
                "timestamp_s": float(r["timestamp_s"]),
                "position": [float(r["drone_x"]), float(r["drone_y"]), float(r["drone_z"])],
                "velocity": [float(r["velocity_x"]), float(r["velocity_y"]), float(r["velocity_z"])],
                "speed_mps": float(r["speed_mps"]),
                "heading_rad": float(r["heading_rad"]),
                "distance_to_primary_gnb_m": float(r["distance_to_gnb_m"]),
                "distance_to_backup_gnb_m": _clean_float(r.get("backup_distance_m")),
                "flight_phase": str(r.get("flight_phase", "cruise")),
            }

    def get_current_channel(self) -> Dict[str, Any]:
        with self._lock:
            if self._traj_rows.empty:
                return {}
            r = self._traj_rows.iloc[self.current_step]
            return {
                "timestamp_s": float(r["timestamp_s"]),
                "los_available": bool(r["los_available"]),
                "multipath_detected": bool(r["multipath_detected"]),
                "path_count": int(r["path_count"]),
                "diffraction_path_count": int(r.get("diffraction_path_count", 0)),
                "first_arrival_delay_ns": _clean_float(r["first_arrival_delay_ns"]),
                "strongest_path_amplitude": _clean_float(r["strongest_path_amplitude"]),
                "total_path_power_statistic": _clean_float(r["total_path_power_statistic"]),
                "rms_delay_spread_ns": _clean_float(r["rms_delay_spread_ns"]),
                "mean_excess_delay_ns": _clean_float(r["mean_excess_delay_ns"]),
                "doppler_hz": _clean_float(r["doppler_hz"]),
                "doppler_spread_hz": _clean_float(r.get("doppler_spread_hz")),
                "snr_proxy_db": _clean_float(r.get("snr_proxy_db")),
                "link_quality_proxy": float(r["link_quality_proxy"]),
                "channel_variation": _clean_float(r["channel_variation"]),
                "data_validity": str(r["data_validity"]),
                "degradation_label": int(r["degradation_label"]),
                "outage_label": int(r["outage_label"]),
                "backup_los_available": bool(r["backup_los_available"]) if "backup_los_available" in r else None,
                "backup_snr_proxy_db": _clean_float(r.get("backup_snr_proxy_db")),
            }

    def get_channel_history(self) -> List[Dict[str, Any]]:
        with self._lock:
            if self._traj_rows.empty:
                return []
            rows = []
            for i in range(self.current_step + 1):
                r = self._traj_rows.iloc[i]
                sid = int(r["sample_id"])
                pinfo = self._traj_preds.get(sid, {})
                pred_snr = self._pred_trace[i]["measured_snr_db"] if i < len(self._pred_trace) else _clean_float(r.get("snr_proxy_db"))
                react_snr = self._react_trace[i]["measured_snr_db"] if i < len(self._react_trace) else _clean_float(r.get("snr_proxy_db"))
                base_snr = self._base_trace[i]["measured_snr_db"] if i < len(self._base_trace) else _clean_float(r.get("snr_proxy_db"))
                rows.append({
                    "step": i,
                    "timestamp_s": float(r["timestamp_s"]),
                    "drone_x": float(r["drone_x"]),
                    "drone_y": float(r["drone_y"]),
                    "drone_z": float(r["drone_z"]),
                    "los_available": bool(r["los_available"]),
                    "path_count": int(r["path_count"]),
                    "strongest_path_amplitude": _clean_float(r["strongest_path_amplitude"]),
                    "rms_delay_spread_ns": _clean_float(r["rms_delay_spread_ns"]),
                    "doppler_hz": _clean_float(r["doppler_hz"]),
                    "snr_proxy_db": _clean_float(r.get("snr_proxy_db")),
                    "link_quality_proxy": float(r["link_quality_proxy"]),
                    "degradation_prob": float(pinfo.get("degradation_prob", 0.0)),
                    "outage_prob": float(pinfo.get("outage_prob", 0.0)),
                    "predictive_snr_db": pred_snr,
                    "reactive_snr_db": react_snr,
                    "no_intervention_snr_db": base_snr,
                })
            return rows

    def get_latest_prediction(self) -> Dict[str, Any]:
        with self._lock:
            if self._traj_rows.empty:
                return {}
            r = self._traj_rows.iloc[self.current_step]
            sid = int(r["sample_id"])
            pinfo = self._traj_preds.get(
                sid,
                {"degradation_prob": 0.0, "outage_prob": 0.0, "los_to_nlos_prob": 0.0, "predicted_link_quality": float(r["link_quality_proxy"]), "predicted_snr_db": _clean_float(r.get("snr_proxy_db"))},
            )
            deg_meta = self.model_metadata.get("tasks", {}).get("degradation", {})
            p_deg = float(pinfo["degradation_prob"])
            p_out = float(pinfo["outage_prob"])
            conf = min(0.99, 0.5 + max(abs(p_deg - 0.5), abs(p_out - 0.5)))

            # Transparent interpretable driver summary from current causal telemetry
            drivers = [
                {"feature": "los_available", "value": bool(r["los_available"])},
                {"feature": "snr_proxy_db", "value": _clean_float(r.get("snr_proxy_db"))},
                {"feature": "rms_delay_spread_ns", "value": _clean_float(r.get("rms_delay_spread_ns"))},
                {"feature": "distance_to_gnb_m", "value": float(r["distance_to_gnb_m"])},
                {"feature": "channel_variation", "value": _clean_float(r.get("channel_variation"))},
            ]
            return {
                "timestamp_s": float(r["timestamp_s"]),
                "horizon_ms": int(deg_meta.get("horizon_ms", 250)),
                "model_name": str(deg_meta.get("model_name", "hist_gradient_boosting")),
                "model_version": str(self.model_metadata.get("model_version", "1.0.0")),
                "degradation_prob": p_deg,
                "outage_prob": p_out,
                "los_to_nlos_prob": float(pinfo.get("los_to_nlos_prob", 0.0)),
                "predicted_link_quality": float(pinfo["predicted_link_quality"]),
                "predicted_snr_db": _clean_float(pinfo.get("predicted_snr_db")),
                "confidence": round(conf, 3),
                "top_contributing_features": drivers,
            }

    def get_controller_status(self) -> Dict[str, Any]:
        with self._lock:
            if self._traj_rows.empty:
                return {}
            idx = self.current_step
            active_trace = self._react_trace if self.mode == "reactive_control" else self._pred_trace
            cur = active_trace[idx]
            other = self._pred_trace[idx] if self.mode == "reactive_control" else self._react_trace[idx]
            g_idx = int(cur["serving_gnb_idx"])
            beam_snrs = self._traj_beam_snrs[idx, g_idx]
            beams = [
                {
                    "beam_id": b.beam_id,
                    "label": b.label,
                    "azimuth_deg": b.azimuth_deg,
                    "elevation_deg": round(90.0 - b.zenith_deg, 2),
                    "snr_db": float(beam_snrs[b.beam_id]),
                    "is_serving": b.beam_id == int(cur["serving_beam_idx"]),
                }
                for b in self.codebook.beams
            ]
            b_idx = int(cur["serving_beam_idx"])
            return {
                "policy_mode": "REACTIVE" if self.mode == "reactive_control" else ("PREDICTION_ONLY" if self.mode == "prediction_only" else "PREDICTIVE"),
                "serving_gnb_id": cur["serving_gnb_id"],
                "serving_gnb_idx": g_idx,
                "serving_beam_idx": b_idx,
                "serving_beam_label": self.codebook.beams[b_idx].label,
                "measured_snr_db": float(cur["measured_snr_db"]),
                "beam_switch_count": int(cur["beam_switch_count"]),
                "gnb_switch_count": int(cur["gnb_switch_count"]),
                "in_recovery_mode": bool(cur["in_recovery_mode"]),
                "last_action": cur["action"],
                "last_reason": cur["reason"],
                "reactive_counterpart_action": other["action"],
                "reactive_counterpart_snr_db": float(other["measured_snr_db"]),
                "available_beams": beams,
            }

    def get_controller_decisions(self) -> List[Dict[str, Any]]:
        with self._lock:
            trace = self._react_trace if self.mode == "reactive_control" else self._pred_trace
            return trace[: self.current_step + 1]

    def get_network_events(self) -> List[Dict[str, Any]]:
        with self._lock:
            if self._traj_rows.empty:
                return []
            cur_ts = float(self._traj_rows.iloc[self.current_step]["timestamp_s"])
            return [e for e in self._events if e["timestamp_s"] <= cur_ts]

    def get_agent_report(self) -> Dict[str, Any]:
        with self._lock:
            return self._latest_agent_report

    def get_experiments_summary(self) -> Dict[str, Any]:
        with self._lock:
            return {
                "dataset_quality": self.dataset_quality,
                "ml_evaluation": self.eval_report,
                "controller_evaluation": self.controller_report,
                "model_metadata": self.model_metadata,
            }

    def get_trajectories_index(self) -> List[Dict[str, Any]]:
        with self._lock:
            if self.df.empty:
                return []
            out = []
            for tid, grp in self.df.groupby("trajectory_id", sort=False):
                g = grp.sort_values("sample_id")
                out.append({
                    "trajectory_id": str(tid),
                    "scenario_id": str(g["scenario_id"].iloc[0]),
                    "split": str(g["split"].iloc[0]),
                    "num_samples": int(len(g)),
                    "duration_s": float(g["timestamp_s"].iloc[-1]),
                    "los_fraction": float(g["los_available"].mean()),
                    "degradation_fraction": float(g["degradation_label"].mean()),
                    "outage_fraction": float(g["outage_label"].mean()),
                    "points": g[["drone_x", "drone_y", "drone_z", "los_available"]].to_dict(orient="records"),
                })
            return out

    def select_sensing_demo(self, demo_id: str, step_idx: Optional[int] = None) -> Dict[str, Any]:
        with self._lock:
            if not self._sensing_demos:
                self.reload_artifacts()
            if demo_id and demo_id in self._sensing_demos:
                self._active_sensing_demo_id = demo_id
            elif demo_id and self._sensing_demos:
                raise KeyError(f"Unknown sensing demo_id: {demo_id}")
            self._sensing_step_idx = step_idx
            return self.get_sensing_status()

    def get_sensing_status(self) -> Dict[str, Any]:
        with self._lock:
            if not self._sensing_demos:
                sensing_demo_path = PROJECT_ROOT / "simulation" / "outputs" / "phase8_3" / "phase8_3_demo_traces.json"
                if sensing_demo_path.exists():
                    with sensing_demo_path.open("r", encoding="utf-8") as f:
                        self._sensing_demos = json.load(f)
                    if not self._active_sensing_demo_id and self._sensing_demos:
                        self._active_sensing_demo_id = sorted(self._sensing_demos.keys())[0]

            if not self._sensing_demos or self._active_sensing_demo_id not in self._sensing_demos:
                return {
                    "available": False,
                    "active_demo_id": "",
                    "available_demos": [],
                    "step_index": 0,
                    "num_frames": 0,
                    "tx_gnb": list(self.config.primary_gnb.position),
                    "backup_gnb": list(self.config.backup_gnbs[0].position) if self.config.backup_gnbs else [],
                    "gt_targets": [],
                    "mono_detections": [],
                    "bi_detections": [],
                    "fused_tracks": [],
                    "advisory": None,
                }

            demo = self._sensing_demos[self._active_sensing_demo_id]
            frames = demo.get("frames", [])
            if not frames:
                return {
                    "available": False,
                    "active_demo_id": self._active_sensing_demo_id,
                    "available_demos": sorted(self._sensing_demos.keys()),
                    "step_index": 0,
                    "num_frames": 0,
                    "tx_gnb": demo.get("tx_gnb", list(self.config.primary_gnb.position)),
                    "backup_gnb": demo.get("backup_gnb", list(self.config.backup_gnbs[0].position) if self.config.backup_gnbs else []),
                    "gt_targets": [],
                    "mono_detections": [],
                    "bi_detections": [],
                    "fused_tracks": [],
                    "advisory": None,
                }

            idx = (self._sensing_step_idx if self._sensing_step_idx is not None else self.current_step) % len(frames)
            frame = frames[idx]
            history_tracks = []
            for prev in frames[: idx + 1]:
                history_tracks.append(
                    {
                        "frame_id": prev.get("frame_id"),
                        "fused_tracks": prev.get("fused_tracks", []),
                    }
                )
            return {
                "available": True,
                "active_demo_id": self._active_sensing_demo_id,
                "available_demos": sorted(self._sensing_demos.keys()),
                "step_index": int(idx),
                "num_frames": len(frames),
                "timestamp_s": float(frame.get("timestamp_s", 0.0)),
                "tx_gnb": demo.get("tx_gnb", list(self.config.primary_gnb.position)),
                "backup_gnb": demo.get("backup_gnb", list(self.config.backup_gnbs[0].position) if self.config.backup_gnbs else []),
                "gt_targets": frame.get("gt_targets", []),
                "mono_detections": frame.get("mono_detections", []),
                "bi_detections": frame.get("bi_detections", []),
                "fused_tracks": frame.get("fused_tracks", []),
                "advisory": frame.get("advisory"),
                "track_history": history_tracks,
            }

    def _ensure_orch_loaded_locked(self) -> None:
        if not self._orch_traces:
            p = PROJECT_ROOT / "simulation" / "outputs" / "phase8_4" / "phase8_4_orchestration_traces.json"
            if p.exists():
                with p.open("r", encoding="utf-8") as f:
                    self._orch_traces = json.load(f)
                if not self._active_orch_scenario_id and self._orch_traces:
                    self._active_orch_scenario_id = sorted(self._orch_traces.keys())[0]
        if not self._orch_benchmark:
            bp = PROJECT_ROOT / "simulation" / "outputs" / "phase8_4" / "phase8_4_benchmark_report.json"
            if bp.exists():
                with bp.open("r", encoding="utf-8") as f:
                    self._orch_benchmark = json.load(f)

    def set_orchestration_mode(self, execution_mode: Optional[str] = None, scenario_id: Optional[str] = None) -> Dict[str, Any]:
        with self._lock:
            self._ensure_orch_loaded_locked()
            if execution_mode is not None:
                if execution_mode not in ("dry_run", "advisory_only", "controlled_auto"):
                    raise ValueError(f"Unsupported execution_mode: {execution_mode}")
                self._orch_execution_mode = execution_mode
            if scenario_id is not None:
                if scenario_id not in self._orch_traces:
                    raise KeyError(f"Unknown orchestration scenario_id: {scenario_id}")
                self._active_orch_scenario_id = scenario_id
                if scenario_id in self._sensing_demos:
                    self._active_sensing_demo_id = scenario_id
            return self.get_orchestration_state()

    def _apply_orch_mode_view(
        self,
        unified_state: Optional[Dict[str, Any]],
        decision_record: Optional[Dict[str, Any]],
    ) -> tuple[Optional[Dict[str, Any]], Optional[Dict[str, Any]]]:
        """Project active execution_mode onto replay traces without mutating cached records."""
        mode = self._orch_execution_mode
        u_copy = dict(unified_state) if isinstance(unified_state, dict) else None
        if u_copy is not None and isinstance(u_copy.get("controller_state"), dict):
            ctrl = dict(u_copy["controller_state"])
            ctrl["policy_mode"] = f"closed_loop_{mode}"
            u_copy["controller_state"] = ctrl

        d_copy = dict(decision_record) if isinstance(decision_record, dict) else None
        if d_copy is not None:
            d_copy["execution_mode"] = mode
            if mode == "dry_run":
                d_copy["execution_status"] = "SKIPPED_DRY_RUN"
            elif mode == "advisory_only":
                d_copy["execution_status"] = "ADVISORY_ONLY"
        return u_copy, d_copy

    def get_orchestration_state(self) -> Dict[str, Any]:
        with self._lock:
            self._ensure_orch_loaded_locked()
            if not self._orch_traces or self._active_orch_scenario_id not in self._orch_traces:
                return {
                    "available": False,
                    "execution_mode": self._orch_execution_mode,
                    "active_scenario_id": "",
                    "available_scenarios": [],
                    "step_index": 0,
                    "num_frames": 0,
                    "unified_state": None,
                    "latest_decision": None,
                    "gt_pos": None,
                    "beam_snrs_serving": [],
                }
            scn = self._orch_traces[self._active_orch_scenario_id]
            frames = scn.get("frames", [])
            if not frames:
                return {
                    "available": False,
                    "execution_mode": self._orch_execution_mode,
                    "active_scenario_id": self._active_orch_scenario_id,
                    "available_scenarios": sorted(self._orch_traces.keys()),
                    "step_index": 0,
                    "num_frames": 0,
                    "unified_state": None,
                    "latest_decision": None,
                    "gt_pos": None,
                    "beam_snrs_serving": [],
                }
            idx = self.current_step % len(frames)
            fr = frames[idx]
            u_view, d_view = self._apply_orch_mode_view(
                fr.get("unified_state"),
                fr.get("decision_record"),
            )
            return {
                "available": True,
                "execution_mode": self._orch_execution_mode,
                "active_scenario_id": self._active_orch_scenario_id,
                "available_scenarios": sorted(self._orch_traces.keys()),
                "step_index": int(idx),
                "num_frames": len(frames),
                "tx_gnb": scn.get("tx_gnb", list(self.config.primary_gnb.position)),
                "backup_gnb": scn.get("backup_gnb", list(self.config.backup_gnbs[0].position) if self.config.backup_gnbs else []),
                "unified_state": u_view,
                "latest_decision": d_view,
                "gt_pos": fr.get("gt_pos"),
                "beam_snrs_serving": fr.get("beam_snrs_serving", []),
            }

    def get_orchestration_decisions(self, limit: int = 50) -> Dict[str, Any]:
        with self._lock:
            self._ensure_orch_loaded_locked()
            if not self._orch_traces or self._active_orch_scenario_id not in self._orch_traces:
                return {"available": False, "active_scenario_id": "", "decisions": []}
            frames = self._orch_traces[self._active_orch_scenario_id].get("frames", [])
            if not frames:
                return {"available": False, "active_scenario_id": self._active_orch_scenario_id, "decisions": []}
            idx = self.current_step % len(frames)
            decs = []
            for fr in frames[: idx + 1]:
                rec = fr.get("decision_record")
                if rec:
                    _, d_view = self._apply_orch_mode_view(None, rec)
                    if d_view is not None:
                        decs.append(d_view)
            return {
                "available": True,
                "active_scenario_id": self._active_orch_scenario_id,
                "execution_mode": self._orch_execution_mode,
                "decisions": decs[-max(1, int(limit)) :],
            }

    def get_orchestration_benchmark(self) -> Dict[str, Any]:
        with self._lock:
            self._ensure_orch_loaded_locked()
            return self._orch_benchmark or {"available": False}

    def get_full_snapshot(self) -> Dict[str, Any]:
        with self._lock:
            self._snapshot_seq += 1
            return {
                "sequence_id": self._snapshot_seq,
                "boot_epoch": self._boot_epoch,
                "coord_frame": "munich_enu_m",
                "server_timestamp_s": round(time.time(), 4),
                "simulation": self.get_simulation_status(),
                "drone": self.get_drone_state(),
                "channel": self.get_current_channel(),
                "history": self.get_channel_history(),
                "prediction": self.get_latest_prediction(),
                "controller": self.get_controller_status(),
                "decisions": self.get_controller_decisions(),
                "events": self.get_network_events(),
                "agents": self.get_agent_report(),
                "sensing": self.get_sensing_status(),
                "orchestration": self.get_orchestration_state(),
                "twin": self.get_twin_snapshot_metadata(),
                "multi_network": self.get_multi_network_state(),
            }

    def _ensure_twin_adapter(self) -> TwinRuntimeAdapter:
        with self._lock:
            if self._twin_adapter is None:
                default_sid = (
                    self._active_orch_scenario_id
                    if self._active_orch_scenario_id
                    else "p8_3_1_heldout_backup_viable_blockage"
                )
                self._twin_adapter = TwinRuntimeAdapter(default_scenario_id=default_sid)
            return self._twin_adapter

    def get_twin_snapshot_metadata(self) -> Dict[str, Any]:
        with self._lock:
            if self._twin_adapter is None:
                return {
                    "initialized": False,
                    "session_id": None,
                    "sequence_id": None,
                    "mode": "LEGACY_REPLAY",
                    "lifecycle_state": "NOT_STARTED",
                }
            return self._twin_adapter.get_status_summary()

    def get_twin_session_status(self) -> Dict[str, Any]:
        return self._ensure_twin_adapter().get_status_summary()

    def step_twin_session(self, dt_s: Optional[float] = None) -> Dict[str, Any]:
        return self._ensure_twin_adapter().step(dt_s=dt_s)

    def start_twin_session(self) -> Dict[str, Any]:
        return self._ensure_twin_adapter().start()

    def pause_twin_session(self) -> Dict[str, Any]:
        return self._ensure_twin_adapter().pause()

    def resume_twin_session(self) -> Dict[str, Any]:
        return self._ensure_twin_adapter().resume()

    def stop_twin_session(self) -> Dict[str, Any]:
        return self._ensure_twin_adapter().stop()

    def reset_twin_session(
        self,
        *,
        mode: Optional[str] = None,
        scenario_id: Optional[str] = None,
        execution_mode: Optional[str] = None,
        fault_seed: Optional[int] = None,
        fault_preset: Optional[str] = None,
    ) -> Dict[str, Any]:
        return self._ensure_twin_adapter().configure_and_reset(
            mode=mode,
            scenario_id=scenario_id,
            execution_mode=execution_mode,
            fault_seed=fault_seed,
            fault_preset=fault_preset,
        )

    def inject_twin_fault(
        self,
        *,
        fault_type: str,
        start_time_s: float,
        duration_s: float,
        target_entity: str = "UAV_01",
        snr_penalty_db: float = 18.0,
        delay_s: float = 1.0,
        seed: Optional[int] = None,
    ) -> Dict[str, Any]:
        return self._ensure_twin_adapter().inject_fault(
            fault_type=fault_type,
            start_time_s=start_time_s,
            duration_s=duration_s,
            target_entity=target_entity,
            snr_penalty_db=snr_penalty_db,
            delay_s=delay_s,
            seed=seed,
        )

    def request_twin_verification(self, reason: str = "explicit_api") -> Dict[str, Any]:
        return self._ensure_twin_adapter().request_verification(reason=reason)

    def apply_twin_command(
        self,
        *,
        command_type: str,
        entity_id: str = "UAV_01",
        target_pos: Optional[List[float]] = None,
        velocity: Optional[List[float]] = None,
        acceleration: Optional[List[float]] = None,
        speed_mps: Optional[float] = None,
        altitude_m: Optional[float] = None,
        smooth_turn: bool = True,
        clear_existing_queue: bool = True,
    ) -> Dict[str, Any]:
        return self._ensure_twin_adapter().apply_command(
            command_type=command_type,
            entity_id=entity_id,
            target_pos=target_pos,
            velocity=velocity,
            acceleration=acceleration,
            speed_mps=speed_mps,
            altitude_m=altitude_m,
            smooth_turn=smooth_turn,
            clear_existing_queue=clear_existing_queue,
        )

    def get_twin_delta(self, include_static_once: bool = True) -> Dict[str, Any]:
        return self._ensure_twin_adapter().get_delta_payload(
            include_static_once=include_static_once
        )

    # ------------------------------------------------------------------
    # Phase 8.8 Multi-Node, Multi-Drone Network Intelligence
    # ------------------------------------------------------------------
    _MULTI_SCENARIO_CATALOG: List[Dict[str, Any]] = [
        {
            "scenario_id": "DEFAULT_MUNICH_3UAV",
            "name": "Munich Baseline 3-UAV Fleet",
            "category": "baseline",
            "description": "Default 3-UAV crossing trajectories across urban Munich with 3 gNBs (max_drones=2 each).",
            "default_fleet_size": 3,
            "gnb_count": 3,
        },
        {
            "scenario_id": "D1_OPEN_ENVIRONMENT",
            "name": "Open Environment",
            "category": "preset",
            "description": "Open plaza LoS corridor with relaxed gNB capacity and zero dynamic obstruction.",
            "default_fleet_size": 4,
            "gnb_count": 3,
        },
        {
            "scenario_id": "D2_URBAN_OBSTRUCTION",
            "name": "Urban Environment",
            "category": "preset",
            "description": "Munich 3D urban building shadows forcing NLoS transitions and cooperative rerouting.",
            "default_fleet_size": 4,
            "gnb_count": 3,
        },
        {
            "scenario_id": "D4_DENSE_NETWORK",
            "name": "Dense Network",
            "category": "preset",
            "description": "Contested gNB capacity bottleneck (gNB_primary capacity=1) requiring fleet-wide load balancing.",
            "default_fleet_size": 4,
            "gnb_count": 3,
        },
        {
            "scenario_id": "D3_DYNAMIC_OBSTRUCTION",
            "name": "Obstruction Scenario",
            "category": "preset",
            "description": "Moving 3D dynamic obstacle intersecting the primary gNB LoS corridor.",
            "default_fleet_size": 4,
            "gnb_count": 3,
        },
        {
            "scenario_id": "D6_GNB_OUTAGE",
            "name": "gNB Outage Scenario",
            "category": "preset",
            "description": "Scheduled primary and secondary gNB outage events with autonomous recovery and re-entry.",
            "default_fleet_size": 4,
            "gnb_count": 3,
        },
        {
            "scenario_id": "D5_SUDDEN_LINK_DEGRADATION",
            "name": "Sudden Link Degradation",
            "category": "extended",
            "description": "Approaching 3D blocker causing rapid LoS-to-NLoS link degradation.",
            "default_fleet_size": 4,
            "gnb_count": 3,
        },
        {
            "scenario_id": "D7_SENSOR_DEGRADATION",
            "name": "Sensor Degradation & Clutter",
            "category": "extended",
            "description": "Partial ISAC and onboard GNSS/IMU dropout with elevated clutter returns.",
            "default_fleet_size": 4,
            "gnb_count": 3,
        },
        {
            "scenario_id": "D8_COMBINED_ADVERSE",
            "name": "Combined Adverse Stress",
            "category": "extended",
            "description": "Simultaneous urban blockage, dynamic obstacle, tight capacity, sensor dropout, and gNB outage.",
            "default_fleet_size": 4,
            "gnb_count": 3,
        },
    ]

    def get_multi_network_scenarios(self) -> Dict[str, Any]:
        with self._lock:
            return {
                "active_scenario_id": self._multi_net_scenario_id,
                "scenarios": list(self._MULTI_SCENARIO_CATALOG),
            }

    def _annotate_multi_snap(self, snap: Dict[str, Any]) -> Dict[str, Any]:
        snap["scenario_id"] = self._multi_net_scenario_id
        snap["user_obstacles"] = [
            {
                "obstacle_id": ob.obstacle_id,
                "center_m": list(ob.center_start_m),
                "half_extents_m": list(ob.half_extents_m),
            }
            for ob in self._multi_net_user_obstacles
        ]
        return snap

    def _sync_multi_net_obstacles_locked(self, tick: int) -> None:
        if self._multi_net_dyn_vis is None:
            return
        scen_obs = list(self._multi_net_spec.dynamic_obstacles) if self._multi_net_spec else []
        all_obs = scen_obs + list(self._multi_net_user_obstacles)
        self._multi_net_dyn_vis.set_obstacles(tick, all_obs)
        if self._multi_net is not None:
            self._multi_net.phase9_3_orchestrator.bump_state_version()

    def _init_multi_net_locked(
        self,
        scenario_id: Optional[str] = None,
        fleet_size: int = 4,
        seed: int = 2026,
    ) -> Dict[str, Any]:
        target_sid = scenario_id or "DEFAULT_MUNICH_3UAV"
        base_vis = GeometricVisibilityKernel()
        dyn_vis = DynamicObstacleVisibilityKernel(base_vis)
        self._multi_net_dyn_vis = dyn_vis
        self._multi_net_user_obstacles = []

        if target_sid == "DEFAULT_MUNICH_3UAV":
            self._multi_net_scenario_id = "DEFAULT_MUNICH_3UAV"
            self._multi_net_spec = None
            self._multi_net = MultiDroneNetworkSession(visibility_kernel=dyn_vis)
        elif target_sid in ALL_SCENARIOS_D1_D8:
            spec = build_scenario_spec(
                target_sid,
                fleet_size=max(1, min(10, int(fleet_size))),
                seed=int(seed),
                steps=24,
                dt_s=0.25,
            )
            self._multi_net_scenario_id = target_sid
            self._multi_net_spec = spec
            gnb_objs = [
                NetworkGnbConfig(
                    gnb_id=str(g["gnb_id"]),
                    position=tuple(float(v) for v in g["position"]),  # type: ignore[arg-type]
                    look_at=tuple(float(v) for v in g["look_at"]),  # type: ignore[arg-type]
                    tx_power_dbm=float(g.get("tx_power_dbm", 30.0)),
                    coverage_radius_m=float(g.get("coverage_radius_m", 220.0)),
                    is_primary=bool(g.get("is_primary", False)),
                    sensing_capable=bool(g.get("sensing_capable", True)),
                    max_drones=int(g.get("max_drones", 2)),
                    health=str(g.get("health", SensorNodeHealth.ONLINE.value)),
                    available=bool(g.get("available", True)),
                    handover_neighbors=tuple(g.get("handover_neighbors", ())),
                )
                for g in spec.gnb_configs
            ]
            self._multi_net = MultiDroneNetworkSession(
                drone_specs=spec.uav_specs,
                gnb_configs=gnb_objs,
                visibility_kernel=dyn_vis,
            )
        else:
            raise ValueError(f"Unsupported multi-network scenario_id: {target_sid}")

        self._sync_multi_net_obstacles_locked(0)
        self._multi_net_snap = self._annotate_multi_snap(self._multi_net.step(0.0))
        return self._multi_net_snap

    def _ensure_multi_net(self) -> MultiDroneNetworkSession:
        with self._lock:
            if self._multi_net is None:
                self._init_multi_net_locked("DEFAULT_MUNICH_3UAV")
            assert self._multi_net is not None
            return self._multi_net

    def get_multi_network_state(self) -> Dict[str, Any]:
        with self._lock:
            self._ensure_multi_net()
            assert self._multi_net_snap is not None
            return self._multi_net_snap

    def step_multi_network(self, dt_s: float = 0.25, include_clutter_ghost: bool = False) -> Dict[str, Any]:
        with self._lock:
            net = self._ensure_multi_net()
            next_tick = net.sequence_id + 1
            self._sync_multi_net_obstacles_locked(next_tick)

            dropout_ids = None
            clutter = bool(include_clutter_ghost)
            if self._multi_net_spec is not None:
                spec = self._multi_net_spec
                if next_tick in spec.gnb_schedule:
                    gnb_keys = list(net.gnbs.keys())
                    for g_idx, health_str, avail_bool in spec.gnb_schedule[next_tick]:
                        if 0 <= int(g_idx) < len(gnb_keys):
                            net.set_gnb_health(
                                gnb_keys[int(g_idx)],
                                SensorNodeHealth(health_str),
                                available=bool(avail_bool),
                            )
                if next_tick in spec.sensor_dropout_schedule:
                    dropout_ids = set(spec.sensor_dropout_schedule[next_tick])
                if spec.clutter_ghost_interval > 0 and (next_tick % spec.clutter_ghost_interval == 0):
                    clutter = True

            self._multi_net_snap = self._annotate_multi_snap(
                net.step(
                    dt_s=dt_s,
                    include_clutter_ghost=clutter,
                    dropout_uav_ids=dropout_ids,
                )
            )
            return self._multi_net_snap

    def reset_multi_network(
        self,
        scenario_id: Optional[str] = None,
        fleet_size: int = 4,
        seed: int = 2026,
    ) -> Dict[str, Any]:
        with self._lock:
            if self._multi_net is not None:
                self._multi_net.close()
            return self._init_multi_net_locked(
                scenario_id=scenario_id,
                fleet_size=fleet_size,
                seed=seed,
            )

    def add_multi_network_obstacle(
        self,
        *,
        obstacle_id: str,
        center_m: List[float],
        half_extents_m: List[float],
    ) -> Dict[str, Any]:
        with self._lock:
            net = self._ensure_multi_net()
            if len(center_m) < 3 or len(half_extents_m) < 3:
                raise ValueError("center_m and half_extents_m must have 3 coordinates [x, y, z].")
            cx, cy, cz = float(center_m[0]), float(center_m[1]), float(center_m[2])
            hx, hy, hz = abs(float(half_extents_m[0])), abs(float(half_extents_m[1])), abs(float(half_extents_m[2]))
            if min(hx, hy, hz) <= 0.1:
                raise ValueError("Obstacle half_extents_m must be > 0.1 m.")
            self._multi_net_user_obstacles = [
                ob for ob in self._multi_net_user_obstacles if ob.obstacle_id != obstacle_id
            ]
            self._multi_net_user_obstacles.append(
                DynamicBoxObstacle(
                    obstacle_id=obstacle_id,
                    center_start_m=(cx, cy, cz),
                    center_end_m=(cx, cy, cz),
                    half_extents_m=(hx, hy, hz),
                    start_tick=0,
                    end_tick=1_000_000,
                )
            )
            self._sync_multi_net_obstacles_locked(net.sequence_id)
            self._multi_net_snap = self._annotate_multi_snap(net.step(0.0))
            return self._multi_net_snap

    def remove_multi_network_obstacle(self, obstacle_id: str) -> Dict[str, Any]:
        with self._lock:
            net = self._ensure_multi_net()
            before = len(self._multi_net_user_obstacles)
            self._multi_net_user_obstacles = [
                ob for ob in self._multi_net_user_obstacles if ob.obstacle_id != obstacle_id
            ]
            if len(self._multi_net_user_obstacles) == before:
                raise KeyError(f"Unknown obstacle_id: {obstacle_id}")
            self._sync_multi_net_obstacles_locked(net.sequence_id)
            self._multi_net_snap = self._annotate_multi_snap(net.step(0.0))
            return self._multi_net_snap

    def command_multi_network_drone(
        self,
        *,
        command_type: str,
        entity_id: str,
        target_pos: Optional[List[float]] = None,
        velocity: Optional[List[float]] = None,
        speed_mps: Optional[float] = None,
        altitude_m: Optional[float] = None,
        smooth_turn: bool = True,
    ) -> Dict[str, Any]:
        with self._lock:
            net = self._ensure_multi_net()
            cmd = EntityControlCommand(
                command_type=MotionCommandType(command_type),
                entity_id=entity_id,
                target_pos=tuple(float(x) for x in target_pos) if target_pos is not None else None,  # type: ignore[arg-type]
                velocity=tuple(float(x) for x in velocity) if velocity is not None else None,  # type: ignore[arg-type]
                speed_mps=float(speed_mps) if speed_mps is not None else None,
                altitude_m=float(altitude_m) if altitude_m is not None else None,
                smooth_turn=bool(smooth_turn),
            )
            res = net.apply_drone_command(cmd)
            self._multi_net_snap = self._annotate_multi_snap(net.step(0.0))
            return {"command": res, "state": self._multi_net_snap}

    def set_multi_network_gnb_health(self, gnb_id: str, health: str) -> Dict[str, Any]:
        with self._lock:
            net = self._ensure_multi_net()
            net.set_gnb_health(gnb_id, SensorNodeHealth(health))
            self._multi_net_snap = self._annotate_multi_snap(net.step(0.0))
            return self._multi_net_snap

    def spawn_multi_network_drone(
        self,
        *,
        entity_id: str,
        start_pos: List[float],
        waypoint_pos: Optional[List[float]] = None,
        duration_s: float = 6.0,
        priority: str = "NOMINAL",
    ) -> Dict[str, Any]:
        with self._lock:
            net = self._ensure_multi_net()
            wps = (WaypointNode(tuple(float(x) for x in waypoint_pos), duration_s=duration_s, label="api_wp"),) if waypoint_pos else ()  # type: ignore[arg-type]
            spec = EntitySpec(
                entity_id=entity_id,
                start_pos=tuple(float(x) for x in start_pos),  # type: ignore[arg-type]
                waypoints=wps,
            )
            net.spawn_drone(spec, priority=DronePriority(priority))
            self._multi_net_snap = self._annotate_multi_snap(net.step(0.0))
            return self._multi_net_snap

    def despawn_multi_network_drone(self, entity_id: str) -> Dict[str, Any]:
        with self._lock:
            net = self._ensure_multi_net()
            net.despawn_drone(entity_id)
            self._multi_net_snap = self._annotate_multi_snap(net.step(0.0))
            return self._multi_net_snap

    def get_phase9_4_demonstrator(self) -> Dict[str, Any]:
        """Additive read-only Phase 9.4 backend demonstrator state (no fabricated/UI-only logic)."""
        with self._lock:
            multi = self.get_multi_network_state()
            kpis_path = PROJECT_ROOT / "simulation" / "outputs" / "phase9_4" / "phase9_4_demo_kpis.json"
            timeline_path = PROJECT_ROOT / "simulation" / "outputs" / "phase9_4" / "phase9_4_demo_timeline.json"
            stats_path = PROJECT_ROOT / "simulation" / "outputs" / "phase9_4" / "phase9_4_statistical_analysis.json"
            demo_kpis = json.loads(kpis_path.read_text(encoding="utf-8")) if kpis_path.exists() else None
            demo_timeline = json.loads(timeline_path.read_text(encoding="utf-8")) if timeline_path.exists() else None
            stats_meta = None
            if stats_path.exists():
                raw_s = json.loads(stats_path.read_text(encoding="utf-8"))
                stats_meta = {
                    "analysis_version": raw_s.get("analysis_version"),
                    "episode_counts": raw_s.get("episode_counts"),
                }
            return {
                "api_version": "phase9_4_v1",
                "ground_truth_isolated_operationally": True,
                "live_operational_state": {
                    "sequence_id": multi.get("sequence_id"),
                    "simulation_time_s": multi.get("simulation_time_s"),
                    "coord_frame": multi.get("coord_frame"),
                    "gnbs": multi.get("gnbs", []),
                    "cooperative_fused_tracks": multi.get("cooperative_fused_tracks", []),
                    "cooperative_track_counts": multi.get("cooperative_track_counts", {}),
                    "cooperative_decision": multi.get("cooperative_decision", {}),
                    "phase9_3_optimization": multi.get("phase9_3_optimization"),
                    "phase9_3_commit_status": multi.get("phase9_3_commit_status"),
                    "telemetry": multi.get("phase9_3_2_telemetry") or multi.get("phase9_3_1_telemetry"),
                },
                "isolated_evaluation_truth": {
                    "provenance": "EVALUATION_TRUTH_ONLY",
                    "ground_truth_entities": multi.get("ground_truth_entities", []),
                    "evaluation_metrics": multi.get("evaluation_metrics", {}),
                },
                "demonstrator_kpis": demo_kpis,
                "demonstrator_timeline": demo_timeline,
                "demo_gnbs": [
                    {
                        "gnb_id": g.gnb_id,
                        "position": list(g.position),
                        "max_drones": 2,
                    }
                    for g in [
                        NetworkGnbConfig(
                            gnb_id=self.config.primary_gnb.gnb_id,
                            position=tuple(float(x) for x in self.config.primary_gnb.position),
                            look_at=tuple(float(x) for x in self.config.primary_gnb.look_at),
                            is_primary=True,
                        ),
                        NetworkGnbConfig(
                            gnb_id=self.config.backup_gnbs[0].gnb_id,
                            position=tuple(float(x) for x in self.config.backup_gnbs[0].position),
                            look_at=tuple(float(x) for x in self.config.backup_gnbs[0].look_at),
                        ),
                        NetworkGnbConfig(
                            gnb_id="gNB_east",
                            position=(78.0, 48.0, 30.0),
                            look_at=(15.0, 62.0, 12.0),
                        ),
                    ]
                ],
                "demo_uav_corridors": {
                    "UAV_01": {"start": [10.0, 68.0, 14.0], "end": [18.0, 74.0, 14.0]},
                    "UAV_02": {"start": [18.0, 66.0, 16.0], "end": [24.0, 72.0, 16.0]},
                    "UAV_03": {"start": [6.0, 71.0, 17.0], "end": [14.0, 78.0, 17.0]},
                    "UAV_04": {"start": [22.0, 72.0, 15.0], "end": [30.0, 80.0, 15.0]},
                },
                "validation_study_summary": stats_meta,
            }
