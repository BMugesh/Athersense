"""Phase 7 FastAPI backend schema, error handling, and WebSocket tests."""

from __future__ import annotations

from fastapi.testclient import TestClient
from backend.main import app


def test_backend_error_handling_and_snapshot():
    client = TestClient(app)
    assert client.get("/api/health").status_code == 200
    assert client.post("/api/simulation/start", json={"mode": "nonexistent"}).status_code == 400
    assert client.post("/api/simulation/start", json={"mode": "replay", "trajectory_id": "unknown_traj"}).status_code == 404
    snap = client.get("/api/snapshot")
    assert snap.status_code == 200
    data = snap.json()
    for key in ("simulation", "drone", "channel", "history", "prediction", "controller", "agents"):
        assert key in data
