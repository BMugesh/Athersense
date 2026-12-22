"""FastAPI application entrypoint for AetherSense."""

from __future__ import annotations

import logging
import sys
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.api.routes import router
from backend.api.indoor_routes import indoor_router
from backend.api.research_routes import research_router

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)

app = FastAPI(
    title="AetherSense 6G Predictive Digital Twin API",
    version="1.0.0",
    description="Backend API for Sionna RT dynamic drone channel telemetry, ML forecasting, deterministic network control, and LangGraph supervisory agents.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router)
app.include_router(indoor_router)
app.include_router(research_router)

# Serve built dashboard assets if available
dashboard_dist = PROJECT_ROOT / "dashboard" / "dist"
if dashboard_dist.exists():
    app.mount("/", StaticFiles(directory=str(dashboard_dist), html=True), name="dashboard")
