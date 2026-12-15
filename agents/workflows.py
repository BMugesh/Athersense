"""LangGraph hierarchical multi-agent workflow orchestrating Level 1-3 AetherSense agents."""

from __future__ import annotations

from collections import OrderedDict
import threading
import time
from typing import Any, Callable, Dict, Optional

from langgraph.graph import END, START, StateGraph

from agents.channel_analyst import analyze_channel
from agents.coordinator import coordinate_specialists
from agents.prediction_analyst import analyze_predictions
from agents.protocol import SpecialistReport
from agents.recovery_agent import monitor_recovery
from agents.sensing_agent import analyze_sensing
from agents.state import SupervisoryState
from agents.strategy_agent import recommend_strategy
from agents.supervisor import coordinate_summary


def _safe_specialist_wrapper(
    agent_id: str,
    role: str,
    report_key: str,
    fn: Callable[[SupervisoryState], Dict[str, Any]],
    *,
    timeout_ms: float = 250.0,
    max_retries: int = 1,
) -> Callable[[SupervisoryState], Dict[str, Any]]:
    """Wrap Level 1 agent with cancellation, fault-injection, retry, timeout & isolation."""

    def _node(state: SupervisoryState) -> Dict[str, Any]:
        if state.get("cancelled"):
            rep = SpecialistReport(
                agent_id=agent_id,
                level=1,
                role=role,
                status="CANCELLED",
                confidence=0.0,
                recommended_action="MAINTAIN",
                error="Workflow cancelled prior to specialist execution.",
                summary=f"{agent_id} cancelled.",
            )
            return {report_key: rep.to_dict()}

        fault = (state.get("injected_faults") or {}).get(agent_id)
        attempts = 0
        last_err: Optional[str] = None
        while attempts <= max_retries:
            attempts += 1
            t0 = time.perf_counter()
            try:
                if fault == "TIMEOUT":
                    raise TimeoutError(f"{agent_id} exceeded {timeout_ms:.1f} ms budget")
                if fault == "RAISE" or (fault == "TRANSIENT_ONCE" and attempts == 1):
                    raise RuntimeError(f"Injected failure in {agent_id} (attempt {attempts})")
                out = fn(state)
                elapsed_ms = (time.perf_counter() - t0) * 1000.0
                if elapsed_ms > timeout_ms:
                    rep = SpecialistReport(
                        agent_id=agent_id,
                        level=1,
                        role=role,
                        status="TIMEOUT",
                        confidence=0.0,
                        recommended_action="MAINTAIN",
                        error=f"Elapsed {elapsed_ms:.2f} ms > {timeout_ms:.2f} ms",
                        latency_ms=round(elapsed_ms, 4),
                        summary=f"{agent_id} timed out.",
                    )
                    return {report_key: rep.to_dict()}
                return out
            except TimeoutError as exc:
                last_err = str(exc)
                status = "TIMEOUT"
                break
            except Exception as exc:
                last_err = str(exc)
                status = "FAILED"
                if attempts > max_retries:
                    break

        rep = SpecialistReport(
            agent_id=agent_id,
            level=1,
            role=role,
            status=status,
            confidence=0.0,
            recommended_action="MAINTAIN",
            error=last_err,
            summary=f"{agent_id} {status}: {last_err}",
        )
        return {report_key: rep.to_dict()}

    return _node


def build_supervisory_graph(timeout_ms: float = 250.0, max_retries: int = 1):
    """Compile the deterministic 3-level LangGraph hierarchical StateGraph."""
    graph = StateGraph(SupervisoryState)
    graph.add_node(
        "channel_analyst",
        _safe_specialist_wrapper("ChannelIntelligenceAgent", "Channel & propagation", "channel_report", analyze_channel, timeout_ms=timeout_ms, max_retries=max_retries),
    )
    graph.add_node(
        "sensing_agent",
        _safe_specialist_wrapper("IsacSensingAgent", "ISAC sensing", "sensing_report", analyze_sensing, timeout_ms=timeout_ms, max_retries=max_retries),
    )
    graph.add_node(
        "prediction_analyst",
        _safe_specialist_wrapper("PredictionAgent", "Channel prediction", "prediction_report", analyze_predictions, timeout_ms=timeout_ms, max_retries=max_retries),
    )
    graph.add_node(
        "strategy_agent",
        _safe_specialist_wrapper("NetworkStrategyAgent", "Network strategy", "strategy_report", recommend_strategy, timeout_ms=timeout_ms, max_retries=max_retries),
    )
    graph.add_node(
        "recovery_agent",
        _safe_specialist_wrapper("RecoveryAgent", "Recovery & verification", "recovery_report", monitor_recovery, timeout_ms=timeout_ms, max_retries=max_retries),
    )
    graph.add_node("coordination_agent", coordinate_specialists)
    graph.add_node("supervisory_coordinator", coordinate_summary)

    graph.add_edge(START, "channel_analyst")
    graph.add_edge("channel_analyst", "sensing_agent")
    graph.add_edge("sensing_agent", "prediction_analyst")
    graph.add_edge("prediction_analyst", "strategy_agent")
    graph.add_edge("strategy_agent", "recovery_agent")
    graph.add_edge("recovery_agent", "coordination_agent")
    graph.add_edge("coordination_agent", "supervisory_coordinator")
    graph.add_edge("supervisory_coordinator", END)

    return graph.compile()


class SupervisoryAgentWorkflow:
    """Thread-safe wrapper with idempotency cache, failure isolation, and audit history."""

    def __init__(self, timeout_ms: float = 250.0, max_retries: int = 1, cache_size: int = 128) -> None:
        self._lock = threading.RLock()
        self._app = build_supervisory_graph(timeout_ms=timeout_ms, max_retries=max_retries)
        self._idempotency_cache: OrderedDict[str, SupervisoryState] = OrderedDict()
        self._cache_size = max(8, int(cache_size))
        self._audit_history: list[Dict[str, Any]] = []

    def run(self, initial_state: SupervisoryState) -> SupervisoryState:
        ch = initial_state.get("channel_snapshot")
        if isinstance(ch, dict) and ch.get("path_count") is not None:
            int(ch["path_count"])  # Explicit schema validation on malformed channel_snapshot

        req_id = initial_state.get("request_id")
        if req_id:
            with self._lock:
                if req_id in self._idempotency_cache:
                    return dict(self._idempotency_cache[req_id])  # type: ignore[return-value]

        result: SupervisoryState = self._app.invoke(initial_state)

        with self._lock:
            if req_id:
                self._idempotency_cache[req_id] = dict(result)  # type: ignore[assignment]
                if len(self._idempotency_cache) > self._cache_size:
                    self._idempotency_cache.popitem(last=False)
            dec = result.get("supervisory_decision")
            if dec:
                self._audit_history.append(dec)
                if len(self._audit_history) > 200:
                    self._audit_history = self._audit_history[-200:]
        return result

    def get_audit_history(self, limit: int = 50) -> list[Dict[str, Any]]:
        with self._lock:
            return list(self._audit_history[-limit:])
