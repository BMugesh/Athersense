"""Phase 9.0 End-to-End Demonstrator verification test."""

from __future__ import annotations

from fastapi.testclient import TestClient

from backend.main import app
from run_phase9_demo import run_phase9_demonstration


def test_phase9_demonstration_e2e():
    rep = run_phase9_demonstration()
    assert rep["overall_passed"] is True
    assert rep["demo_a_proactive_handover"]["passed"] is True
    assert rep["demo_a_proactive_handover"]["handover_event"] is not None
    assert rep["demo_a_proactive_handover"]["verified_improvement"]["outcome_label"] == "IMPROVED"
    assert rep["demo_b_unsafe_rejection"]["passed"] is True
    assert rep["demo_b_unsafe_rejection"]["serving_gnb_after"] == "gNB_primary"
    assert rep["demo_c_multi_node_network"]["passed"] is True


def test_phase9_clean_start_backend_serves_dashboard_and_api():
    with TestClient(app) as client:
        idx = client.get("/")
        assert idx.status_code == 200
        assert "html" in idx.headers.get("content-type", "").lower()

        health = client.get("/api/health")
        assert health.status_code == 200
        assert health.json()["status"] == "ok"

        snap = client.get("/api/snapshot")
        assert snap.status_code == 200
        body = snap.json()
        assert "prediction" in body
        assert "agents" in body
        assert "multi_network" in body
