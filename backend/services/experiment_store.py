"""Lightweight persistent JSON experiment store for AetherSense research runs.

Stores reproducible simulation experiment metadata, configurations, policies,
model/dataset versions, metrics, and bounded event traces under
`simulation/outputs/experiments/` without introducing an external database dependency.
"""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import re
import threading
import uuid
from typing import Any, Dict, List, Optional

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
DEFAULT_STORE_DIR = PROJECT_ROOT / "simulation" / "outputs" / "experiments"
VALID_DOMAINS = {"URBAN_UAV_28GHZ", "INDOOR_WIFI_5GHZ_CSI"}
VALID_STATUSES = {"COMPLETED", "RUNNING", "PAUSED", "FAILED", "CANCELLED"}
_ID_RE = re.compile(r"^[A-Za-z0-9_-]{4,64}$")
MAX_TRACES = 200


class ExperimentStore:
    """Thread-safe file-backed experiment registry with strict input validation."""

    def __init__(self, store_dir: Path = DEFAULT_STORE_DIR) -> None:
        self._store_dir = Path(store_dir)
        self._lock = threading.Lock()
        self._store_dir.mkdir(parents=True, exist_ok=True)

    def _safe_path(self, experiment_id: str) -> Path:
        if not _ID_RE.match(experiment_id):
            raise ValueError(f"Invalid experiment_id format: '{experiment_id}'.")
        p = (self._store_dir / f"{experiment_id}.json").resolve()
        if p.parent != self._store_dir.resolve():
            raise ValueError("Invalid experiment path.")
        return p

    def save_experiment(
        self,
        *,
        domain: str,
        scenario_id: str,
        seed: int,
        config: Optional[Dict[str, Any]] = None,
        policy: str = "FULL_AETHERSENSE",
        model_version: str = "unspecified",
        dataset_version: str = "unspecified",
        metrics: Optional[Dict[str, Any]] = None,
        status: str = "COMPLETED",
        event_traces: Optional[List[Dict[str, Any]]] = None,
        notes: str = "",
        experiment_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        if domain not in VALID_DOMAINS:
            raise ValueError(f"Invalid domain '{domain}'. Expected one of {sorted(VALID_DOMAINS)}.")
        if status not in VALID_STATUSES:
            raise ValueError(f"Invalid status '{status}'. Expected one of {sorted(VALID_STATUSES)}.")
        if not scenario_id or len(scenario_id) > 128:
            raise ValueError("scenario_id must be a non-empty string (<= 128 chars).")

        exp_id = experiment_id or f"exp_{uuid.uuid4().hex[:12]}"
        path = self._safe_path(exp_id)
        traces = list(event_traces or [])[:MAX_TRACES]

        record: Dict[str, Any] = {
            "experiment_id": exp_id,
            "created_at_utc": datetime.now(timezone.utc).isoformat(),
            "domain": domain,
            "scenario_id": str(scenario_id),
            "seed": int(seed),
            "policy": str(policy),
            "model_version": str(model_version),
            "dataset_version": str(dataset_version),
            "status": status,
            "provenance": "SIMULATION_ONLY_STORED_EXPERIMENT",
            "real_hardware": False,
            "config": dict(config or {}),
            "metrics": dict(metrics or {}),
            "event_trace_count": len(traces),
            "event_traces": traces,
            "notes": str(notes)[:1000],
        }
        with self._lock:
            self._store_dir.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(record, indent=2), encoding="utf-8")
        return record

    def list_experiments(
        self,
        *,
        domain: Optional[str] = None,
        limit: int = 50,
    ) -> List[Dict[str, Any]]:
        if domain is not None and domain not in VALID_DOMAINS:
            raise ValueError(f"Invalid domain filter '{domain}'.")
        eff_limit = max(1, min(200, int(limit)))
        with self._lock:
            files = sorted(
                self._store_dir.glob("exp_*.json"),
                key=lambda p: p.stat().st_mtime,
                reverse=True,
            )
            items: List[Dict[str, Any]] = []
            for fp in files:
                try:
                    data = json.loads(fp.read_text(encoding="utf-8"))
                except Exception:
                    continue
                if domain is not None and data.get("domain") != domain:
                    continue
                # Omit full event_traces in list view for compact payloads
                summary = {k: v for k, v in data.items() if k != "event_traces"}
                items.append(summary)
                if len(items) >= eff_limit:
                    break
        return items

    def get_experiment(self, experiment_id: str) -> Dict[str, Any]:
        path = self._safe_path(experiment_id)
        with self._lock:
            if not path.exists():
                raise KeyError(f"Experiment '{experiment_id}' not found.")
            return json.loads(path.read_text(encoding="utf-8"))

    def delete_experiment(self, experiment_id: str) -> bool:
        path = self._safe_path(experiment_id)
        with self._lock:
            if not path.exists():
                return False
            path.unlink()
            return True
