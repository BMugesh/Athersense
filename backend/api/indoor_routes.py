"""Independent FastAPI routes for the AetherSense Indoor Wi-Fi CSI domain."""

from __future__ import annotations

import asyncio
import json
from typing import Any, Dict, Optional

from fastapi import APIRouter, Body, HTTPException, WebSocket, WebSocketDisconnect

from backend.services.indoor_service import IndoorWifiRuntimeService

indoor_router = APIRouter(prefix="/api/indoor", tags=["Indoor Wi-Fi CSI"])
indoor_service = IndoorWifiRuntimeService()


@indoor_router.get("/catalog")
def indoor_catalog() -> Dict[str, Any]:
    return indoor_service.get_catalog()


@indoor_router.get("/state")
def indoor_state() -> Dict[str, Any]:
    return indoor_service.get_state()


@indoor_router.get("/metrics")
def indoor_metrics() -> Dict[str, Any]:
    return indoor_service.get_metrics()


@indoor_router.post("/start")
def indoor_start() -> Dict[str, Any]:
    try:
        return indoor_service.start()
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@indoor_router.post("/pause")
def indoor_pause() -> Dict[str, Any]:
    try:
        return indoor_service.pause()
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@indoor_router.post("/resume")
def indoor_resume() -> Dict[str, Any]:
    try:
        return indoor_service.resume()
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@indoor_router.post("/stop")
def indoor_stop() -> Dict[str, Any]:
    try:
        return indoor_service.stop()
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@indoor_router.post("/reset")
def indoor_reset(payload: Optional[Dict[str, Any]] = Body(default=None)) -> Dict[str, Any]:
    body = payload or {}
    try:
        return indoor_service.reset(
            layout_id=body.get("layout_id"),
            scenario_type=body.get("scenario_type"),
            horizon_s=body.get("horizon_s"),
            seed=body.get("seed"),
            total_steps=body.get("total_steps"),
            dt_s=body.get("dt_s"),
            use_prediction=body.get("use_prediction"),
            enable_safety_gate=body.get("enable_safety_gate"),
            include_reflections=body.get("include_reflections"),
            packet_drop_prob=body.get("packet_drop_prob"),
            simulate_switch_failure=body.get("simulate_switch_failure"),
            interference_dbm=body.get("interference_dbm"),
        )
    except (KeyError, ValueError, TypeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@indoor_router.post("/step")
def indoor_step(payload: Optional[Dict[str, Any]] = Body(default=None)) -> Dict[str, Any]:
    body = payload or {}
    try:
        return indoor_service.step(steps=int(body.get("steps", 1)))
    except (ValueError, TypeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@indoor_router.post("/config")
def indoor_config(payload: Optional[Dict[str, Any]] = Body(default=None)) -> Dict[str, Any]:
    body = payload or {}
    try:
        return indoor_service.update_config(
            horizon_s=body.get("horizon_s"),
            use_prediction=body.get("use_prediction"),
            enable_safety_gate=body.get("enable_safety_gate"),
            include_reflections=body.get("include_reflections"),
            packet_drop_prob=body.get("packet_drop_prob"),
            simulate_switch_failure=body.get("simulate_switch_failure"),
            interference_dbm=body.get("interference_dbm"),
            clear_interference=bool(body.get("clear_interference", False)),
        )
    except (ValueError, TypeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@indoor_router.get("/benchmark")
def indoor_benchmark() -> Dict[str, Any]:
    try:
        return indoor_service.get_benchmark()
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@indoor_router.websocket("/ws")
async def ws_indoor(websocket: WebSocket) -> None:
    """Bounded read-only WebSocket stream for Indoor Wi-Fi CSI telemetry snapshots."""
    await websocket.accept()
    last_seq = -1
    last_epoch = ""
    try:
        while True:
            st = indoor_service.get_state()
            seq = int(st.get("sequence_id", 0))
            epoch = str(st.get("boot_epoch", ""))
            # Send full snapshot on new sequence/epoch; lightweight heartbeat otherwise.
            if seq != last_seq or epoch != last_epoch:
                last_seq = seq
                last_epoch = epoch
                payload = json.dumps({"type": "indoor_state", "data": st}, allow_nan=False)
            else:
                payload = json.dumps(
                    {
                        "type": "heartbeat",
                        "session_id": st.get("session_id"),
                        "boot_epoch": epoch,
                        "sequence_id": seq,
                        "lifecycle_state": st.get("lifecycle_state"),
                    },
                    allow_nan=False,
                )
            await websocket.send_text(payload)
            await asyncio.sleep(0.5)
    except WebSocketDisconnect:
        return
    except Exception:
        return
