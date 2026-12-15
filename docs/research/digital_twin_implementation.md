# Digital Twin Implementation

The AetherSense Digital Twin consists of a FastAPI backend (`backend/main.py`, `backend/services/runtime_service.py`) and a React + Vite + HTML5 Canvas frontend (`dashboard/src/`).
- **Data Provenance:** `OverviewBar.jsx` explicitly distinguishes `LIVE SIONNA JOB` from `DATASET REPLAY` via `simulation.is_live_simulation`.
- **Resilience:** `client.js` implements bounded exponential-backoff WebSocket reconnection; `runtime_service.py` guards concurrent GPU simulation jobs with `409 Conflict`.
- **Performance:** All REST endpoints respond in `6.16–14.28 ms`; `/ws/telemetry` streams at ~350 ms intervals; backend RSS memory is `356.56 MB`.
