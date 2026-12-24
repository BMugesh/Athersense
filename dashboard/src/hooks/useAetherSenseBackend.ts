import { useCallback, useEffect, useRef, useState } from "react";
import {
  ApiError,
  getExperimentsSummary,
  getHealth,
  getMapGeometry,
  getMultiNetworkScenarios,
  getPhase94Demonstrator,
  getSnapshot,
  getTrajectories,
} from "../services/api";
import { TelemetrySocketClient } from "../services/websocket/telemetrySocket";
import type {
  FullSnapshotResponse,
  HealthResponse,
  MapGeometryResponse,
  MultiScenarioPreset,
  Phase94DemonstratorResponse,
  TrajectorySummary,
  WsConnectionState,
} from "../types/aethersense";

export interface BackendState {
  health: HealthResponse | null;
  healthProbed: boolean;
  backendAvailable: boolean;
  wsStatus: WsConnectionState;
  telemetryStale: boolean;
  lastTelemetryAtMs: number | null;
  snapshot: FullSnapshotResponse | null;
  mapGeometry: MapGeometryResponse | null;
  scenarios: MultiScenarioPreset[];
  activeMultiScenarioId: string;
  trajectories: TrajectorySummary[];
  experimentsSummary: Awaited<ReturnType<typeof getExperimentsSummary>> | null;
  demonstrator: Phase94DemonstratorResponse | null;
  lastError: string | null;
  refreshNow: () => Promise<void>;
  refreshDemonstrator: () => Promise<void>;
  refreshExperiments: () => Promise<void>;
  clearError: () => void;
  setLocalError: (msg: string) => void;
  applyMultiSnapshotPatch: (multiSnap: FullSnapshotResponse["multi_network"]) => void;
  applyTwinSnapshotPatch: (twinSnap: FullSnapshotResponse["twin"]) => void;
}

export function useAetherSenseBackend(enableSocket: boolean): BackendState {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [healthProbed, setHealthProbed] = useState(false);
  const [wsStatus, setWsStatus] = useState<WsConnectionState>("DISCONNECTED");
  const [telemetryStale, setTelemetryStale] = useState(false);
  const [lastTelemetryAtMs, setLastTelemetryAtMs] = useState<number | null>(null);
  const [snapshot, setSnapshot] = useState<FullSnapshotResponse | null>(null);
  const [mapGeometry, setMapGeometry] = useState<MapGeometryResponse | null>(null);
  const [scenarios, setScenarios] = useState<MultiScenarioPreset[]>([]);
  const [activeMultiScenarioId, setActiveMultiScenarioId] = useState("DEFAULT_MUNICH_3UAV");
  const [trajectories, setTrajectories] = useState<TrajectorySummary[]>([]);
  const [experimentsSummary, setExperimentsSummary] =
    useState<Awaited<ReturnType<typeof getExperimentsSummary>> | null>(null);
  const [demonstrator, setDemonstrator] = useState<Phase94DemonstratorResponse | null>(null);
  const [lastError, setLastError] = useState<string | null>(null);

  const socketRef = useRef<TelemetrySocketClient | null>(null);
  const lastTelemetryRef = useRef<number | null>(null);

  const backendAvailable = Boolean(health && health.status === "ok");

  const normalizeErr = (err: unknown): string => {
    if (err instanceof ApiError) return err.message;
    if (err instanceof Error) return err.message;
    return String(err);
  };

  const refreshStaticCatalogs = useCallback(async () => {
    const [mapRes, scenRes, trajRes] = await Promise.allSettled([
      getMapGeometry(),
      getMultiNetworkScenarios(),
      getTrajectories(),
    ]);
    if (mapRes.status === "fulfilled") setMapGeometry(mapRes.value);
    if (scenRes.status === "fulfilled") {
      setScenarios(scenRes.value.scenarios);
      setActiveMultiScenarioId(scenRes.value.active_scenario_id);
    }
    if (trajRes.status === "fulfilled") setTrajectories(trajRes.value.trajectories);
  }, []);

  const refreshNow = useCallback(async () => {
    try {
      const h = await getHealth();
      setHealth(h);
      setHealthProbed(true);
      const snap = await getSnapshot();
      setSnapshot(snap);
      if (snap.multi_network?.scenario_id) {
        setActiveMultiScenarioId(snap.multi_network.scenario_id);
      }
      const now = Date.now();
      lastTelemetryRef.current = now;
      setLastTelemetryAtMs(now);
      setTelemetryStale(false);
      setLastError(null);
      if (!mapGeometry || scenarios.length === 0) {
        await refreshStaticCatalogs();
      }
    } catch (err) {
      setHealth(null);
      setHealthProbed(true);
      setLastError(normalizeErr(err));
    }
  }, [mapGeometry, scenarios.length, refreshStaticCatalogs]);

  const refreshDemonstrator = useCallback(async () => {
    try {
      const d = await getPhase94Demonstrator();
      setDemonstrator(d);
    } catch (err) {
      setLastError(normalizeErr(err));
    }
  }, []);

  const refreshExperiments = useCallback(async () => {
    try {
      const ex = await getExperimentsSummary();
      setExperimentsSummary(ex);
    } catch (err) {
      setLastError(normalizeErr(err));
    }
  }, []);

  // Initial probe + periodic health check (only when disconnected or every 15s)
  useEffect(() => {
    let mounted = true;
    const probe = async () => {
      try {
        const h = await getHealth();
        if (!mounted) return;
        setHealth(h);
        setHealthProbed(true);
      } catch {
        if (!mounted) return;
        setHealth(null);
        setHealthProbed(true);
      }
    };
    probe();
    const id = window.setInterval(probe, 15000);
    return () => {
      mounted = false;
      window.clearInterval(id);
    };
  }, []);

  // Fetch snapshot & static catalogs once backend becomes available
  useEffect(() => {
    if (!backendAvailable) return;
    let mounted = true;
    (async () => {
      try {
        const snap = await getSnapshot();
        if (!mounted) return;
        setSnapshot(snap);
        if (snap.multi_network?.scenario_id) {
          setActiveMultiScenarioId(snap.multi_network.scenario_id);
        }
        const now = Date.now();
        lastTelemetryRef.current = now;
        setLastTelemetryAtMs(now);
        setTelemetryStale(false);
        await refreshStaticCatalogs();
      } catch (err) {
        if (mounted) setLastError(normalizeErr(err));
      }
    })();
    return () => {
      mounted = false;
    };
  }, [backendAvailable, refreshStaticCatalogs]);

  // WebSocket live telemetry lifecycle
  useEffect(() => {
    if (!enableSocket || !backendAvailable) {
      socketRef.current?.disconnect();
      socketRef.current = null;
      return;
    }

    const client = new TelemetrySocketClient({
      onSnapshot: (snap) => {
        setSnapshot(snap);
        if (snap.multi_network?.scenario_id) {
          setActiveMultiScenarioId(snap.multi_network.scenario_id);
        }
        const now = Date.now();
        lastTelemetryRef.current = now;
        setLastTelemetryAtMs(now);
        setTelemetryStale(false);
      },
      onStatusChange: (status) => {
        setWsStatus(status);
        if (status === "RECONNECTING" || status === "DISCONNECTED") {
          setTelemetryStale(true);
        }
      },
      onError: (reason) => {
        setLastError(reason);
      },
    });
    socketRef.current = client;
    client.connect();

    const staleTimer = window.setInterval(() => {
      if (lastTelemetryRef.current !== null && Date.now() - lastTelemetryRef.current > 3500) {
        setTelemetryStale(true);
      }
    }, 1500);

    return () => {
      window.clearInterval(staleTimer);
      client.disconnect();
      socketRef.current = null;
    };
  }, [enableSocket, backendAvailable]);

  const applyMultiSnapshotPatch = useCallback(
    (multiSnap: FullSnapshotResponse["multi_network"]) => {
      if (multiSnap.scenario_id) {
        setActiveMultiScenarioId(multiSnap.scenario_id);
      }
      setSnapshot((prev) => (prev ? { ...prev, multi_network: multiSnap } : prev));
    },
    []
  );

  const applyTwinSnapshotPatch = useCallback(
    (twinSnap: FullSnapshotResponse["twin"]) => {
      setSnapshot((prev) => {
        if (!prev) {
          void refreshNow();
          return prev;
        }
        return { ...prev, twin: twinSnap };
      });
    },
    [refreshNow]
  );

  const clearError = useCallback(() => setLastError(null), []);
  const setLocalError = useCallback((msg: string) => setLastError(msg), []);

  return {
    health,
    healthProbed,
    backendAvailable,
    wsStatus,
    telemetryStale,
    lastTelemetryAtMs,
    snapshot,
    mapGeometry,
    scenarios,
    activeMultiScenarioId,
    trajectories,
    experimentsSummary,
    demonstrator,
    lastError,
    refreshNow,
    refreshDemonstrator,
    refreshExperiments,
    clearError,
    setLocalError,
    applyMultiSnapshotPatch,
    applyTwinSnapshotPatch,
  };
}
