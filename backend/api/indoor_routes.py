"""Independent FastAPI routes for the AetherSense Indoor Wi-Fi CSI domain."""

from __future__ import annotations

from typing import Any, Dict, Optional

from fastapi import APIRouter, Body, HTTPException

from backend.services.indoor_service import IndoorWifiRuntimeService

indoor_router = APIRouter(prefix="/api/indoor", tags=["Indoor Wi-Fi CSI"])
indoor_service = IndoorWifiRuntimeService()


@indoor_router.get("/catalog")
def indoor_catalog() -> Dict[str, Any]:
    return indoor_service.get_catalog()


@indoor_router.get("/state")
def indoor_state() -> Dict[str, Any]:
    return indoor_service.get_state()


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
        )
    except (ValueError, TypeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@indoor_router.get("/benchmark")
def indoor_benchmark() -> Dict[str, Any]:
    try:
        return indoor_service.get_benchmark()
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
