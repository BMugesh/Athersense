"""Stage 8.5.1 tests: Delta serializer < 10 KB budget, FastAPI REST routes, and WebSocket."""

from __future__ import annotations

import json

from fastapi.testclient import TestClient

from backend.main import app
from network_intelligence.phase8_5.adapters import DeltaSerializer
from network_intelligence.phase8_5.session import (
    DigitalTwinSession,
    SessionConfig,
    SessionMode,
)


def test_delta_serializer_under_10kb_budget_and_null_semantics():
    sess = DigitalTwinSession(
        SessionConfig(
            session_id="ws_budget_test",
            mode=SessionMode.PAIRED_CACHE_LIVE,
            scenario_id="p8_3_1_heldout_backup_viable_blockage",
        )
    )
    sess.initialize()
    ser = DeltaSerializer()

    max_bytes = 0
    for k in range(1, 21):
        snap = sess.step(0.25)
        payload, n_bytes, field_bytes = ser.serialize_delta(snap, include_static_once=True)
        max_bytes = max(max_bytes, n_bytes)
        parsed = json.loads(payload)
        assert parsed["sequence_id"] == k
        assert n_bytes < DeltaSerializer.PAYLOAD_BUDGET_BYTES, (
            f"Delta frame {k} exceeded 10 KB budget: {n_bytes} B, breakdown={field_bytes}"
        )
        if k > 1:
            assert parsed["frame_kind"] == "delta"
            assert "gnb_nodes" not in parsed
    assert max_bytes < 10 * 1024

    # Check null semantics in INTERACTIVE_GEOMETRIC_TWIN mode
    geo_sess = DigitalTwinSession(
        SessionConfig(session_id="ws_geo_null", mode=SessionMode.INTERACTIVE_GEOMETRIC_TWIN)
    )
    geo_sess.initialize()
    g_snap = geo_sess.step(0.25)
    payload_g, n_bytes_g, _ = DeltaSerializer().serialize_delta(g_snap)
    parsed_g = json.loads(payload_g)
    assert n_bytes_g < 10 * 1024
    assert parsed_g["link_states"]["primary_snr_db"] is None
    assert parsed_g["sensing_state"]["radar_available"] is False


def test_backend_routes_and_delta_websocket_backward_compatibility():
    with TestClient(app) as client:
        # 1. Legacy routes remain completely intact
        r_health = client.get("/api/health")
        assert r_health.status_code == 200
        r_snap = client.get("/api/snapshot")
        assert r_snap.status_code == 200
        snap_body = r_snap.json()
        for legacy_key in ("sequence_id", "simulation", "drone", "channel", "orchestration"):
            assert legacy_key in snap_body

        # 2. Additive Stage 8.5.1 REST endpoints work deterministically
        r_reset = client.post(
            "/api/twin/reset",
            json={
                "mode": "PAIRED_CACHE_LIVE",
                "scenario_id": "p8_3_1_heldout_backup_viable_blockage",
                "fault_seed": 42,
            },
        )
        assert r_reset.status_code == 200
        assert r_reset.json()["sequence_id"] == 0

        r_step = client.post("/api/twin/step", json={"dt_s": 0.25})
        assert r_step.status_code == 200
        step_body = r_step.json()
        assert step_body["sequence_id"] == 1
        assert step_body["delta_under_10kb"] is True

        r_delta = client.get("/api/twin/delta")
        assert r_delta.status_code == 200
        d_body = r_delta.json()
        assert d_body["under_10kb_budget"] is True
        assert d_body["byte_size"] < 10 * 1024

        # 3. WebSocket delta mode streams valid < 10 KB frames with sequence_id
        with client.websocket_connect("/ws/telemetry?mode=delta") as ws:
            msg = ws.receive_text()
            assert len(msg.encode("utf-8")) < 10 * 1024
            obj = json.loads(msg)
            assert obj["sequence_id"] == 1
            assert obj["session_id"] == "twin_primary"

        # 4. Existing WebSocket default mode stays intact
        with client.websocket_connect("/ws/telemetry") as ws_full:
            msg_full = ws_full.receive_text()
            obj_full = json.loads(msg_full)
            assert "orchestration" in obj_full
            assert "twin" in obj_full
