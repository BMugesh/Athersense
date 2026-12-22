"""FastAPI REST and WebSocket routes for AetherSense."""

from __future__ import annotations

import asyncio
import json
import math
from typing import Any, Dict, Optional

from fastapi import APIRouter, Body, HTTPException, WebSocket, WebSocketDisconnect

from backend.schemas.api_models import (
    AgentReportResponse,
    ChannelMeasurementResponse,
    ControllerStatusResponse,
    DroneStateResponse,
    HealthResponse,
    PredictionResponse,
    SimulationSeekRequest,
    SimulationStartRequest,
    SimulationStatusResponse,
)
from backend.services.runtime_service import AetherSenseRuntimeService

router = APIRouter()
runtime_service = AetherSenseRuntimeService()


@router.get("/api/health", response_model=HealthResponse)
def health() -> HealthResponse:
    return HealthResponse(
        status="ok",
        service="AetherSense Digital Twin API",
        version="1.0.0",
        dataset_loaded=not runtime_service.df.empty,
        models_loaded=bool(runtime_service._predictors),
        controller_report_loaded=bool(runtime_service.controller_report),
    )


@router.get("/api/simulation/status", response_model=SimulationStatusResponse)
def simulation_status() -> Dict[str, Any]:
    return runtime_service.get_simulation_status()


@router.post("/api/simulation/start", response_model=SimulationStatusResponse)
def simulation_start(req: SimulationStartRequest) -> Dict[str, Any]:
    valid_modes = {"replay", "new_simulation", "prediction_only", "predictive_control", "reactive_control"}
    if req.mode not in valid_modes:
        raise HTTPException(status_code=400, detail=f"Invalid mode {req.mode}. Expected one of {sorted(valid_modes)}")
    try:
        return runtime_service.start_mode(
            mode=req.mode,
            trajectory_id=req.trajectory_id,
            playback_interval_s=req.playback_interval_s,
            auto_advance=req.auto_advance,
            custom_waypoints=req.custom_waypoints,
            dt_s=req.dt_s,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/api/simulation/stop", response_model=SimulationStatusResponse)
def simulation_stop() -> Dict[str, Any]:
    return runtime_service.stop_playback()


@router.post("/api/simulation/seek")
def simulation_seek(req: SimulationSeekRequest) -> Dict[str, Any]:
    return runtime_service.seek_step(req.step_index)


@router.get("/api/drone/state", response_model=DroneStateResponse)
def drone_state() -> Dict[str, Any]:
    state = runtime_service.get_drone_state()
    if not state:
        raise HTTPException(status_code=404, detail="No trajectory loaded.")
    return state


@router.get("/api/channel/current", response_model=ChannelMeasurementResponse)
def channel_current() -> Dict[str, Any]:
    ch = runtime_service.get_current_channel()
    if not ch:
        raise HTTPException(status_code=404, detail="No channel telemetry loaded.")
    return ch


@router.get("/api/channel/history")
def channel_history() -> Dict[str, Any]:
    return {"trajectory_id": runtime_service.active_trajectory_id, "history": runtime_service.get_channel_history()}


@router.get("/api/predictions/latest", response_model=PredictionResponse)
def predictions_latest() -> Dict[str, Any]:
    pred = runtime_service.get_latest_prediction()
    if not pred:
        raise HTTPException(status_code=404, detail="No predictions available.")
    return pred


@router.get("/api/controller/status", response_model=ControllerStatusResponse)
def controller_status() -> Dict[str, Any]:
    ctrl = runtime_service.get_controller_status()
    if not ctrl:
        raise HTTPException(status_code=404, detail="No controller state available.")
    return ctrl


@router.get("/api/controller/decisions")
def controller_decisions() -> Dict[str, Any]:
    return {"decisions": runtime_service.get_controller_decisions()}


@router.get("/api/network/events")
def network_events() -> Dict[str, Any]:
    return {"events": runtime_service.get_network_events()}


@router.get("/api/agents/report", response_model=AgentReportResponse)
def agents_report() -> Dict[str, Any]:
    rep = runtime_service.get_agent_report()
    if not rep:
        raise HTTPException(status_code=404, detail="No supervisory agent report available.")
    return rep


@router.get("/api/experiments/summary")
def experiments_summary() -> Dict[str, Any]:
    return runtime_service.get_experiments_summary()


@router.get("/api/map/geometry")
def map_geometry() -> Dict[str, Any]:
    return runtime_service.map_geometry


@router.get("/api/trajectories")
def list_trajectories() -> Dict[str, Any]:
    return {
        "active_trajectory_id": runtime_service.active_trajectory_id,
        "trajectories": runtime_service.get_trajectories_index(),
    }


@router.get("/api/snapshot")
def full_snapshot() -> Dict[str, Any]:
    return runtime_service.get_full_snapshot()


@router.get("/api/sensing/status")
def sensing_status() -> Dict[str, Any]:
    return runtime_service.get_sensing_status()


@router.post("/api/sensing/demo")
def select_sensing_demo(payload: Dict[str, Any]) -> Dict[str, Any]:
    demo_id = str(payload.get("demo_id", ""))
    step_idx = payload.get("step_index")
    try:
        return runtime_service.select_sensing_demo(
            demo_id=demo_id,
            step_idx=int(step_idx) if step_idx is not None else None,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/api/orchestration/state")
def orchestration_state() -> Dict[str, Any]:
    return runtime_service.get_orchestration_state()


@router.get("/api/orchestration/decisions")
def orchestration_decisions(limit: int = 50) -> Dict[str, Any]:
    return runtime_service.get_orchestration_decisions(limit=limit)


@router.post("/api/orchestration/mode")
def set_orchestration_mode(payload: Dict[str, Any]) -> Dict[str, Any]:
    try:
        return runtime_service.set_orchestration_mode(
            execution_mode=payload.get("execution_mode"),
            scenario_id=payload.get("scenario_id"),
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/api/orchestration/benchmark")
def orchestration_benchmark() -> Dict[str, Any]:
    return runtime_service.get_orchestration_benchmark()


@router.get("/api/twin/session")
def twin_session_status() -> Dict[str, Any]:
    return runtime_service.get_twin_session_status()


@router.post("/api/twin/step")
def twin_session_step(payload: Optional[Dict[str, Any]] = Body(default=None)) -> Dict[str, Any]:
    dt_s = payload.get("dt_s") if payload else None
    try:
        return runtime_service.step_twin_session(dt_s=dt_s)
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/api/twin/start")
def twin_session_start() -> Dict[str, Any]:
    try:
        return runtime_service.start_twin_session()
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/api/twin/pause")
def twin_session_pause() -> Dict[str, Any]:
    try:
        return runtime_service.pause_twin_session()
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/api/twin/resume")
def twin_session_resume() -> Dict[str, Any]:
    try:
        return runtime_service.resume_twin_session()
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/api/twin/stop")
def twin_session_stop() -> Dict[str, Any]:
    try:
        return runtime_service.stop_twin_session()
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/api/twin/reset")
def twin_session_reset(payload: Optional[Dict[str, Any]] = Body(default=None)) -> Dict[str, Any]:
    body = payload or {}
    try:
        return runtime_service.reset_twin_session(
            mode=body.get("mode"),
            scenario_id=body.get("scenario_id"),
            execution_mode=body.get("execution_mode"),
            fault_seed=body.get("fault_seed"),
            fault_preset=body.get("fault_preset"),
        )
    except (ValueError, KeyError, RuntimeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/api/twin/fault")
def twin_session_inject_fault(payload: Dict[str, Any] = Body(...)) -> Dict[str, Any]:
    try:
        return runtime_service.inject_twin_fault(
            fault_type=str(payload["fault_type"]),
            start_time_s=float(payload.get("start_time_s", 0.0)),
            duration_s=float(payload.get("duration_s", 2.0)),
            target_entity=str(payload.get("target_entity", "UAV_01")),
            snr_penalty_db=float(payload.get("snr_penalty_db", 18.0)),
            delay_s=float(payload.get("delay_s", 1.0)),
            seed=payload.get("seed"),
        )
    except (KeyError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/api/twin/verify")
def twin_session_verify(payload: Optional[Dict[str, Any]] = Body(default=None)) -> Dict[str, Any]:
    reason = str((payload or {}).get("reason", "explicit_api"))
    return runtime_service.request_twin_verification(reason=reason)


@router.post("/api/twin/command")
def twin_session_command(payload: Dict[str, Any] = Body(...)) -> Dict[str, Any]:
    try:
        return runtime_service.apply_twin_command(
            command_type=str(payload["command_type"]),
            entity_id=str(payload.get("entity_id", "UAV_01")),
            target_pos=payload.get("target_pos"),
            velocity=payload.get("velocity"),
            acceleration=payload.get("acceleration"),
            speed_mps=payload.get("speed_mps"),
            altitude_m=payload.get("altitude_m"),
            smooth_turn=bool(payload.get("smooth_turn", True)),
            clear_existing_queue=bool(payload.get("clear_existing_queue", True)),
        )
    except (KeyError, ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/api/twin/delta")
def twin_session_delta(include_static: bool = True) -> Dict[str, Any]:
    return runtime_service.get_twin_delta(include_static_once=include_static)


@router.get("/api/network/multi")
def multi_network_state() -> Dict[str, Any]:
    return runtime_service.get_multi_network_state()


@router.post("/api/network/multi/step")
def multi_network_step(payload: Optional[Dict[str, Any]] = Body(default=None)) -> Dict[str, Any]:
    body = payload or {}
    return runtime_service.step_multi_network(
        dt_s=float(body.get("dt_s", 0.25)),
        include_clutter_ghost=bool(body.get("include_clutter_ghost", False)),
    )


@router.get("/api/network/multi/scenarios")
def multi_network_scenarios() -> Dict[str, Any]:
    return runtime_service.get_multi_network_scenarios()


@router.post("/api/network/multi/reset")
def multi_network_reset(payload: Optional[Dict[str, Any]] = Body(default=None)) -> Dict[str, Any]:
    body = payload or {}
    try:
        return runtime_service.reset_multi_network(
            scenario_id=body.get("scenario_id"),
            fleet_size=int(body.get("fleet_size", 4)),
            seed=int(body.get("seed", 2026)),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/api/network/multi/obstacles")
def multi_network_add_obstacle(payload: Dict[str, Any] = Body(...)) -> Dict[str, Any]:
    try:
        return runtime_service.add_multi_network_obstacle(
            obstacle_id=str(payload["obstacle_id"]),
            center_m=list(payload["center_m"]),
            half_extents_m=list(payload.get("half_extents_m", [4.0, 4.0, 16.0])),
        )
    except (KeyError, ValueError, TypeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/api/network/multi/obstacles/{obstacle_id}")
def multi_network_remove_obstacle(obstacle_id: str) -> Dict[str, Any]:
    try:
        return runtime_service.remove_multi_network_obstacle(obstacle_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/api/network/multi/command")
def multi_network_command(payload: Dict[str, Any] = Body(...)) -> Dict[str, Any]:
    try:
        return runtime_service.command_multi_network_drone(
            command_type=str(payload["command_type"]),
            entity_id=str(payload["entity_id"]),
            target_pos=payload.get("target_pos"),
            velocity=payload.get("velocity"),
            speed_mps=payload.get("speed_mps"),
            altitude_m=payload.get("altitude_m"),
            smooth_turn=bool(payload.get("smooth_turn", True)),
        )
    except (KeyError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/api/network/multi/gnb_health")
def multi_network_gnb_health(payload: Dict[str, Any] = Body(...)) -> Dict[str, Any]:
    try:
        return runtime_service.set_multi_network_gnb_health(
            gnb_id=str(payload["gnb_id"]),
            health=str(payload["health"]),
        )
    except (KeyError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/api/network/multi/spawn")
def multi_network_spawn(payload: Dict[str, Any] = Body(...)) -> Dict[str, Any]:
    try:
        return runtime_service.spawn_multi_network_drone(
            entity_id=str(payload["entity_id"]),
            start_pos=payload["start_pos"],
            waypoint_pos=payload.get("waypoint_pos"),
            duration_s=float(payload.get("duration_s", 6.0)),
            priority=str(payload.get("priority", "NOMINAL")),
        )
    except (KeyError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/api/network/multi/despawn")
def multi_network_despawn(payload: Dict[str, Any] = Body(...)) -> Dict[str, Any]:
    try:
        return runtime_service.despawn_multi_network_drone(entity_id=str(payload["entity_id"]))
    except KeyError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/api/phase9_4/demonstrator")
def phase9_4_demonstrator() -> Dict[str, Any]:
    return runtime_service.get_phase9_4_demonstrator()


def _sanitize_json(obj: Any) -> Any:
    if isinstance(obj, float):
        return obj if math.isfinite(obj) else None
    if isinstance(obj, dict):
        return {k: _sanitize_json(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_sanitize_json(v) for v in obj]
    return obj


@router.websocket("/ws/telemetry")
async def ws_telemetry(websocket: WebSocket, mode: str = "full") -> None:
    await websocket.accept()
    try:
        while True:
            if mode == "delta":
                delta_bundle = runtime_service.get_twin_delta(include_static_once=True)
                payload = delta_bundle["payload_json"]
            else:
                snapshot = runtime_service.get_full_snapshot()
                try:
                    payload = json.dumps(snapshot, allow_nan=False)
                except ValueError:
                    payload = json.dumps(_sanitize_json(snapshot), allow_nan=False)
            await websocket.send_text(payload)
            await asyncio.sleep(0.35)
    except WebSocketDisconnect:
        return
    except Exception:
        return
