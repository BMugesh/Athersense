"""Phase 9.3.1 Strictly Validated Bounded Prediction Reuse Cache (Stage D).

Guarantees:
- Entries are keyed on (uav_id, gnb_id, model_identity, horizon_s, geometry_version,
  network_state_token, ordered feature vector values).
- Never reuses expired entries (now_s - source_timestamp_s > max_age_s).
- Never caches invalid/OOD predictions as valid hits.
- Bounded memory via OrderedDict LRU eviction.
"""

from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass
import math
import threading
from typing import Any, Dict, Iterable, Optional, Sequence, Tuple


@dataclass
class CacheStatistics:
    hits: int = 0
    misses: int = 0
    invalidations: int = 0
    expirations: int = 0
    evictions: int = 0

    def hit_rate(self) -> float:
        tot = self.hits + self.misses
        return round(float(self.hits / tot), 4) if tot > 0 else 0.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "hits": int(self.hits),
            "misses": int(self.misses),
            "invalidations": int(self.invalidations),
            "expirations": int(self.expirations),
            "evictions": int(self.evictions),
            "hit_rate": self.hit_rate(),
        }


@dataclass(frozen=True)
class _CacheEntry:
    value: Dict[str, Any]
    source_timestamp_s: float
    stored_wall_s: float
    uav_id: str
    gnb_id: str
    model_identity: str
    horizon_s: float


def _canon_feature_val(v: Any) -> Any:
    if v is None:
        return None
    if isinstance(v, bool):
        return bool(v)
    try:
        fv = float(v)
        if not math.isfinite(fv):
            return ("nonfinite", str(v))
        return round(fv, 6)
    except (TypeError, ValueError):
        return str(v)


class ControlledPredictionCache:
    """Thread-safe bounded LRU prediction cache with explicit provenance & TTL checks."""

    def __init__(
        self,
        *,
        max_entries: int = 512,
        max_source_age_s: float = 0.50,
    ) -> None:
        self.max_entries = max(1, int(max_entries))
        self.max_source_age_s = max(0.0, float(max_source_age_s))
        self._lock = threading.RLock()
        self._entries: "OrderedDict[Tuple[Any, ...], _CacheEntry]" = OrderedDict()
        self.stats = CacheStatistics()

    def build_key(
        self,
        *,
        uav_id: str,
        gnb_id: str,
        model_identity: str,
        horizon_s: float,
        geometry_version: str,
        network_state_token: str,
        feature_cols: Sequence[str],
        feature_row: Dict[str, Any],
    ) -> Tuple[Any, ...]:
        feat_sig = tuple((c, _canon_feature_val(feature_row.get(c))) for c in feature_cols)
        return (
            str(uav_id),
            str(gnb_id),
            str(model_identity),
            round(float(horizon_s), 4),
            str(geometry_version),
            str(network_state_token),
            feat_sig,
        )

    def get(
        self,
        key: Tuple[Any, ...],
        *,
        current_observation_ts_s: float,
        prediction_timestamp_s: Optional[float] = None,
    ) -> Optional[Dict[str, Any]]:
        with self._lock:
            entry = self._entries.get(key)
            if entry is None:
                self.stats.misses += 1
                return None

            # Enforce strict temporal freshness against current observation timestamp
            age_s = float(current_observation_ts_s) - float(entry.source_timestamp_s)
            if age_s < -1e-6 or age_s > self.max_source_age_s:
                del self._entries[key]
                self.stats.expirations += 1
                self.stats.invalidations += 1
                self.stats.misses += 1
                return None

            if not bool(entry.value.get("valid", False)):
                # Never allow invalid forecasts to act as usable cached hits
                del self._entries[key]
                self.stats.invalidations += 1
                self.stats.misses += 1
                return None

            self._entries.move_to_end(key)
            self.stats.hits += 1
            out = dict(entry.value)
            out["cache_hit"] = True
            out["source_observation_timestamp_s"] = current_observation_ts_s
            if prediction_timestamp_s is not None:
                out["prediction_timestamp_s"] = prediction_timestamp_s
            return out

    def put(
        self,
        key: Tuple[Any, ...],
        *,
        value: Dict[str, Any],
        source_timestamp_s: float,
        wall_time_s: float,
        uav_id: str,
        gnb_id: str,
        model_identity: str,
        horizon_s: float,
    ) -> None:
        # Never cache invalid/failed predictions as reusable valid entries
        if not bool(value.get("valid", False)):
            return
        with self._lock:
            if key in self._entries:
                self._entries.move_to_end(key)
            self._entries[key] = _CacheEntry(
                value=dict(value),
                source_timestamp_s=float(source_timestamp_s),
                stored_wall_s=float(wall_time_s),
                uav_id=str(uav_id),
                gnb_id=str(gnb_id),
                model_identity=str(model_identity),
                horizon_s=float(horizon_s),
            )
            while len(self._entries) > self.max_entries:
                self._entries.popitem(last=False)
                self.stats.evictions += 1

    def invalidate_uav(self, uav_id: str) -> int:
        with self._lock:
            dead = [k for k, v in self._entries.items() if v.uav_id == uav_id]
            for k in dead:
                del self._entries[k]
            self.stats.invalidations += len(dead)
            return len(dead)

    def invalidate_gnb(self, gnb_id: str) -> int:
        with self._lock:
            dead = [k for k, v in self._entries.items() if v.gnb_id == gnb_id]
            for k in dead:
                del self._entries[k]
            self.stats.invalidations += len(dead)
            return len(dead)

    def invalidate_all(self) -> int:
        with self._lock:
            n = len(self._entries)
            self._entries.clear()
            self.stats.invalidations += n
            return n

    def size(self) -> int:
        with self._lock:
            return len(self._entries)
