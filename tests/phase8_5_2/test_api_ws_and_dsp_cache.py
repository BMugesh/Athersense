"""Stage H tests: FastAPI /api/twin/command, WebSocket interactive delta updates, and DSP cache parity."""

from __future__ import annotations

import json

from fastapi.testclient import TestClient

from backend.main import app
from network_intelligence.phase8_5.session import (
    DigitalTwinSession,
    SessionConfig,
    SessionMode,
)


def test_api_interactive_commands_and_ws_delta_evolution():
    with TestClient(app) as client:
        r_reset = client.post(
            "/api/twin/reset",
            json={"mode": "INTERACTIVE_GEOMETRIC_TWIN"},
        )
        assert r_reset.status_code == 200
        body0 = r_reset.json()
        assert body0["mode"] == "INTERACTIVE_GEOMETRIC_TWIN"
        geom_ver = body0["environment_version"]
        assert geom_ver.startswith("munich-mesh-")

        # Send valid SET_WAYPOINT & CHANGE_SPEED
        r_cmd = client.post(
            "/api/twin/command",
            json={
                "command_type": "SET_WAYPOINT",
                "entity_id": "UAV_01",
                "target_pos": [20.0, 55.0, 26.0],
                "speed_mps": 12.0,
            },
        )
        assert r_cmd.status_code == 200
        assert len(r_cmd.json()["command_history"]) == 1

        # Reject excessive speed cleanly with HTTP 400
        r_bad = client.post(
            "/api/twin/command",
            json={"command_type": "CHANGE_SPEED", "entity_id": "UAV_01", "speed_mps": 250.0},
        )
        assert r_bad.status_code == 400

        # Step interactive twin forward and inspect delta over WS
        r_step = client.post("/api/twin/step", json={"dt_s": 0.5})
        assert r_step.status_code == 200
        assert r_step.json()["sequence_id"] == 1
        assert r_step.json()["delta_under_10kb"] is True

        with client.websocket_connect("/ws/telemetry?mode=delta") as ws:
            txt = ws.receive_text()
            assert len(txt.encode("utf-8")) < 10 * 1024
            delta = json.loads(txt)
            assert delta["sequence_id"] == 1
            assert delta["environment_version"] == geom_ver
            assert delta["entities"][0]["entity_id"] == "UAV_01"
            assert delta["link_states"]["primary_snr_db"] is None


def test_paired_cache_dsp_optimization_preserves_exact_outputs():
    s_uncached = DigitalTwinSession(
        SessionConfig(
            session_id="parity_uncached",
            mode=SessionMode.PAIRED_CACHE_LIVE,
            scenario_id="p8_3_1_heldout_backup_viable_blockage",
            enable_async_verification=False,
        )
    )
    s_uncached._use_persistent_dsp_cache = False
    s_uncached.initialize()

    s_cached = DigitalTwinSession(
        SessionConfig(
            session_id="parity_cached",
            mode=SessionMode.PAIRED_CACHE_LIVE,
            scenario_id="p8_3_1_heldout_backup_viable_blockage",
            enable_async_verification=False,
        )
    )
    s_cached._use_persistent_dsp_cache = True
    s_cached.initialize()

    for _ in range(12):
        a = s_uncached.step(0.25).to_dict()
        b = s_cached.step(0.25).to_dict()
        assert a["fused_tracks"] == b["fused_tracks"]
        assert a["decisions"]["selected_action"] == b["decisions"]["selected_action"]
        assert a["link_states"] == b["link_states"]
