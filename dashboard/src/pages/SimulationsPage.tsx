import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  AlertTriangle,
  Check,
  ChevronLeft,
  ChevronRight,
  Layers,
  Pause,
  Play,
  Plus,
  RefreshCw,
  RotateCcw,
  SkipForward,
  Square,
  Trash2,
} from "lucide-react";
import {
  addMultiNetworkObstacle,
  commandMultiNetworkDrone,
  despawnMultiNetworkDrone,
  injectTwinFault,
  pauseTwinSession,
  removeMultiNetworkObstacle,
  requestTwinVerification,
  resetMultiNetworkScenario,
  resetTwinSession,
  resumeTwinSession,
  seekSimulation,
  sendTwinCommand,
  setMultiNetworkGnbHealth,
  spawnMultiNetworkDrone,
  startSimulation,
  startTwinSession,
  stepMultiNetwork,
  stepTwinSession,
  stopSimulation,
  stopTwinSession,
} from "../services/api";
import {
  Canvas2DViewport,
  type CanvasGnbNode,
  type CanvasObstacleBox,
  type CanvasReflectionRay,
  type CanvasTrackNode,
  type CanvasUavEntity,
} from "../components/visualization/Canvas2DViewport";
import {
  IntelligenceInspector,
  type TelemetryHistorySample,
} from "../components/inspectors/IntelligenceInspector";
import { DecisionTimelinePanel } from "../components/timeline/DecisionTimelinePanel";
import type {
  AuditableTimelineEntry,
  FullSnapshotResponse,
  MapGeometryResponse,
  MultiNetworkSnapshot,
  MultiScenarioPreset,
  Phase94DemonstratorResponse,
  SessionLifecycleUiState,
  TrajectorySummary,
  TwinSessionSummary,
  WorkspaceDataMode,
  WsConnectionState,
} from "../types/aethersense";
import {
  buildAuditableEntriesFromMulti,
  buildAuditableEntriesFromTwin,
  fmtNum,
  getOptFairness,
} from "../utils/formatting";

interface SimulationsPageProps {
  backendAvailable: boolean;
  wsStatus: WsConnectionState;
  telemetryStale: boolean;
  snapshot: FullSnapshotResponse | null;
  mapGeometry: MapGeometryResponse | null;
  scenarios: MultiScenarioPreset[];
  activeMultiScenarioId: string;
  trajectories: TrajectorySummary[];
  demonstrator: Phase94DemonstratorResponse | null;
  lastError: string | null;
  onClearError: () => void;
  onReportError: (msg: string) => void;
  onRefreshNow: () => Promise<void>;
  onLoadDemonstrator: () => Promise<void>;
  onPatchMulti: (snap: MultiNetworkSnapshot) => void;
  onPatchTwin: (snap: TwinSessionSummary) => void;
}

const ACT_NARRATIVES: Record<number, { title: string; summary: string }> = {
  1: {
    title: "Act 1 · Environment Setup & Normal Network",
    summary:
      "Four UAVs enter the modeled Munich urban corridor served by gNB_primary, gNB_backup, and gNB_east. Cooperative ISAC + GNSS/IMU fusion establishes initial tracks.",
  },
  2: {
    title: "Act 2 · Network Observation & Dynamic Obstruction",
    summary:
      "A moving 3D obstacle (DEMO_DYNAMIC_WALL) sweeps across the primary LoS corridor while observations arrive with explicit timestamps and uncertainty.",
  },
  3: {
    title: "Act 3 · Cooperative Intelligence & Early Prediction",
    summary:
      "Confirmed cooperative tracks feed Phase 8.6 causal propagation models, forecasting rising blockage risk and 1.0 s SNR degradation before outage hits.",
  },
  4: {
    title: "Act 4 · Autonomous Network Optimization",
    summary:
      "Phase 9.3 FleetWideOptimizer proposes proactive link switching and beam adaptation while respecting gNB_primary capacity=2 and maximizing Jain fairness.",
  },
  5: {
    title: "Act 5 · Safety Gate & Network Adaptation",
    summary:
      "DeterministicSafetyGate evaluates hysteresis, confidence, and backup viability, committing UAV_01 handover to gNB_backup cleanly.",
  },
  6: {
    title: "Act 6 · Safety & Counterfactual Verification",
    summary:
      "CounterfactualVerifier compares realized post-handover SNR against staying on the obstructed primary path, confirming positive controller gain.",
  },
  7: {
    title: "Act 7 · Measured Result & Fault Recovery",
    summary:
      "Starts at Tick 16 just before the fault window — press Play or Next to watch gNB_primary outage + UAV_01 sensor dropout (ticks 17–20) and recovery (ticks 21–24).",
  },
};

export function SimulationsPage({
  backendAvailable,
  wsStatus,
  telemetryStale,
  snapshot,
  mapGeometry,
  scenarios,
  activeMultiScenarioId,
  trajectories,
  demonstrator,
  lastError,
  onClearError,
  onReportError,
  onRefreshNow,
  onLoadDemonstrator,
  onPatchMulti,
  onPatchTwin,
}: SimulationsPageProps) {
  const [dataMode, setDataMode] = useState<WorkspaceDataMode>("LIVE_MULTI");
  const [busy, setBusy] = useState(false);

  // Multi-UAV auto-step runner (when user presses Start in LIVE_MULTI)
  const [multiPlaying, setMultiPlaying] = useState(false);
  const [speedMultiplier, setSpeedMultiplier] = useState<0.5 | 1 | 2>(1);
  const [includeClutter, setIncludeClutter] = useState(false);

  // Selected entity/station/obstacle on 2D canvas
  const [selectedObject, setSelectedObject] = useState<{
    kind: "uav" | "gnb" | "obstacle";
    id: string;
  } | null>({ kind: "uav", id: "UAV_01" });

  // Layer visibility toggles
  const [showBuildings, setShowBuildings] = useState(true);
  const [showSignalPaths, setShowSignalPaths] = useState(true);
  const [showTracks, setShowTracks] = useState(true);
  const [showReflections, setShowReflections] = useState(true);
  const [showTruthOverlay, setShowTruthOverlay] = useState(false);

  // Obstacle preview-before-commit state (Section 5.3)
  const [placingObstacle, setPlacingObstacle] = useState(false);
  const [previewObstacle, setPreviewObstacle] = useState<{
    id: string;
    center: [number, number, number];
    halfExtents: [number, number, number];
  } | null>(null);

  // UAV command & spawn form state
  const [wpX, setWpX] = useState("24");
  const [wpY, setWpY] = useState("82");
  const [wpZ, setWpZ] = useState("16");
  const [spawnId, setSpawnId] = useState("UAV_04");
  const [spawnPriority, setSpawnPriority] = useState<"NOMINAL" | "HIGH" | "EMERGENCY">("HIGH");
  const [twinFaultType, setTwinFaultType] = useState("PRIMARY_GNB_LOSS");

  // Guided 7-Act Phase 9.4 Demonstrator state
  const [demoTickIdx, setDemoTickIdx] = useState(0);
  const [demoPlaying, setDemoPlaying] = useState(false);

  // Live history & timeline buffers (accumulated strictly from genuine backend frames for LIVE_MULTI / LIVE_TWIN)
  const [liveHistoryByMode, setLiveHistoryByMode] = useState<{
    LIVE_MULTI: TelemetryHistorySample[];
    LIVE_TWIN: TelemetryHistorySample[];
  }>({ LIVE_MULTI: [], LIVE_TWIN: [] });
  const [liveTimelineByMode, setLiveTimelineByMode] = useState<{
    LIVE_MULTI: AuditableTimelineEntry[];
    LIVE_TWIN: AuditableTimelineEntry[];
  }>({ LIVE_MULTI: [], LIVE_TWIN: [] });
  const lastRecordedSeqRef = useRef<string>("");

  const handleModeSwitch = useCallback((nextMode: WorkspaceDataMode) => {
    setDataMode(nextMode);
    if (nextMode !== "LIVE_MULTI") setMultiPlaying(false);
    if (nextMode !== "GUIDED_DEMO") setDemoPlaying(false);
    if (nextMode !== "RECORDED_REPLAY" && nextMode !== "GUIDED_DEMO") {
      setShowTruthOverlay(false);
    }
  }, []);

  const multi = snapshot?.multi_network ?? null;
  const twin = snapshot?.twin ?? null;
  const simStatus = snapshot?.simulation ?? null;

  // Load demonstrator data when entering GUIDED_DEMO
  useEffect(() => {
    if (dataMode === "GUIDED_DEMO" && backendAvailable && !demonstrator) {
      void onLoadDemonstrator();
    }
  }, [dataMode, backendAvailable, demonstrator, onLoadDemonstrator]);

  // Multi-UAV auto-advance loop (sequential async loop with zero interval resets)
  useEffect(() => {
    if (!multiPlaying || dataMode !== "LIVE_MULTI" || !backendAvailable) return;
    const intervalMs = Math.round(700 / speedMultiplier);
    let cancelled = false;
    let timerId: number | null = null;

    const tickLoop = async () => {
      if (cancelled) return;
      try {
        const updated = await stepMultiNetwork(0.25, includeClutter);
        if (!cancelled) {
          onPatchMulti(updated);
          timerId = window.setTimeout(tickLoop, intervalMs);
        }
      } catch (err) {
        if (!cancelled) {
          setMultiPlaying(false);
          onReportError(err instanceof Error ? err.message : String(err));
        }
      }
    };

    timerId = window.setTimeout(tickLoop, intervalMs);
    return () => {
      cancelled = true;
      if (timerId !== null) window.clearTimeout(timerId);
    };
  }, [multiPlaying, dataMode, backendAvailable, speedMultiplier, includeClutter, onPatchMulti, onReportError]);

  // Guided 7-Act playback timer
  const demoTimeline = useMemo(
    () => demonstrator?.demonstrator_timeline?.timeline ?? [],
    [demonstrator]
  );

  useEffect(() => {
    if (!demoPlaying || dataMode !== "GUIDED_DEMO" || demoTimeline.length === 0) return;
    const intervalMs = Math.round(1100 / speedMultiplier);
    const id = window.setInterval(() => {
      setDemoTickIdx((prev) => {
        if (prev + 1 >= demoTimeline.length) {
          setDemoPlaying(false);
          return prev;
        }
        return prev + 1;
      });
    }, intervalMs);
    return () => window.clearInterval(id);
  }, [demoPlaying, dataMode, demoTimeline.length, speedMultiplier]);

  const currentDemoFrame = demoTimeline[demoTickIdx] ?? null;

  // Accumulate history/timeline samples on genuinely new LIVE_MULTI / LIVE_TWIN backend ticks
  const appendLiveTick = useCallback(
    (kind: "LIVE_MULTI" | "LIVE_TWIN", sample: TelemetryHistorySample, entries: AuditableTimelineEntry[]) => {
      setLiveHistoryByMode((prev) => ({
        ...prev,
        [kind]: [...prev[kind], sample].slice(-40),
      }));
      setLiveTimelineByMode((prev) => ({
        ...prev,
        [kind]: [...entries, ...prev[kind]].slice(0, 120),
      }));
    },
    []
  );

  // Sync incoming WebSocket / REST snapshots into live buffers when sequence advances
  useEffect(() => {
    if (dataMode === "LIVE_MULTI" && multi) {
      const key = `multi-${multi.scenario_id ?? ""}-${multi.sequence_id}-${multi.simulation_time_s}-${multi.environment_version}`;
      if (lastRecordedSeqRef.current === key) return;
      lastRecordedSeqRef.current = key;

      const acts = multi.cooperative_decision?.actions ?? [];
      const estSnrs = acts
        .map((a) => a.estimated_snr_db)
        .filter((v): v is number => v !== null && v !== undefined && Number.isFinite(v));
      const predSnrs = acts
        .map((a) => a.predicted_snr_1s_db)
        .filter((v): v is number => v !== null && v !== undefined && Number.isFinite(v));

      const sample: TelemetryHistorySample = {
        label: `${multi.simulation_time_s.toFixed(1)}s`,
        meanSnr: estSnrs.length ? estSnrs.reduce((a, b) => a + b, 0) / estSnrs.length : null,
        minSnr: estSnrs.length ? Math.min(...estSnrs) : null,
        jainsFairness: getOptFairness(multi.phase9_3_optimization) ?? multi.evaluation_metrics?.jains_fairness ?? null,
        tickLatencyMs: multi.metrics?.tick_latency_ms ?? null,
        trackRmseM: multi.evaluation_metrics?.tracking_pos_rmse_m ?? null,
        predSnr: predSnrs.length ? predSnrs.reduce((a, b) => a + b, 0) / predSnrs.length : null,
      };
      const newEntries = buildAuditableEntriesFromMulti(multi);
      queueMicrotask(() => appendLiveTick("LIVE_MULTI", sample, newEntries));
    } else if (dataMode === "LIVE_TWIN" && twin && twin.session_id) {
      const key = `twin-${twin.session_id}-${twin.mode}-${twin.sequence_id}-${twin.lifecycle_state}`;
      if (lastRecordedSeqRef.current === key) return;
      lastRecordedSeqRef.current = key;

      const geomEst = (twin.link_states?.geometric_estimate ?? null) as Record<string, unknown> | null;
      const curSnr =
        (twin.link_states?.primary_snr_db as number | null | undefined) ??
        (geomEst?.primary_estimated_snr_db as number | null | undefined) ??
        null;
      const pSnr = twin.predictions?.phase8_6_forecast?.predicted_snr_db ?? null;

      const sample: TelemetryHistorySample = {
        label: `${(twin.simulation_time_s ?? 0).toFixed(1)}s`,
        meanSnr: curSnr,
        minSnr: curSnr,
        jainsFairness: null,
        tickLatencyMs: twin.decisions?.recovery_decision?.latency_ms ?? null,
        trackRmseM: null,
        predSnr: pSnr,
      };
      const newEntries = buildAuditableEntriesFromTwin(twin);
      queueMicrotask(() => appendLiveTick("LIVE_TWIN", sample, newEntries));
    }
  }, [dataMode, multi, twin, appendLiveTick]);

  // Derived history & timeline for active mode
  const historySeries: TelemetryHistorySample[] = useMemo(() => {
    if (dataMode === "LIVE_MULTI") return liveHistoryByMode.LIVE_MULTI;
    if (dataMode === "LIVE_TWIN") return liveHistoryByMode.LIVE_TWIN;
    if (dataMode === "RECORDED_REPLAY" && snapshot) {
      return (snapshot.history ?? []).slice(-40).map((h) => ({
        label: `${h.timestamp_s.toFixed(1)}s`,
        meanSnr: h.predictive_snr_db ?? h.snr_proxy_db ?? null,
        minSnr: h.reactive_snr_db ?? h.snr_proxy_db ?? null,
        jainsFairness: null,
        tickLatencyMs: null,
        trackRmseM: null,
        predSnr:
          snapshot.prediction && "predicted_snr_db" in snapshot.prediction
            ? (snapshot.prediction.predicted_snr_db ?? null)
            : null,
      }));
    }
    if (dataMode === "GUIDED_DEMO" && currentDemoFrame) {
      return demoTimeline.slice(0, demoTickIdx + 1).map((fr) => ({
        label: `T${fr.tick}`,
        meanSnr: fr.isolated_evaluation_truth.true_mean_snr_db,
        minSnr: fr.isolated_evaluation_truth.true_min_snr_db,
        jainsFairness: fr.isolated_evaluation_truth.jains_fairness,
        tickLatencyMs: null,
        trackRmseM: fr.isolated_evaluation_truth.tracking_pos_rmse_m,
        predSnr: null,
      }));
    }
    return [];
  }, [dataMode, liveHistoryByMode, snapshot, currentDemoFrame, demoTimeline, demoTickIdx]);

  const timelineEntries: AuditableTimelineEntry[] = useMemo(() => {
    if (dataMode === "LIVE_MULTI") return liveTimelineByMode.LIVE_MULTI;
    if (dataMode === "LIVE_TWIN") return liveTimelineByMode.LIVE_TWIN;
    if (dataMode === "RECORDED_REPLAY" && snapshot) {
      return (snapshot.events ?? [])
        .slice(-15)
        .reverse()
        .map((ev, idx) => ({
          id: `rep-${idx}-${ev.timestamp_s}-${ev.event_type}`,
          tickOrTime: `${ev.timestamp_s.toFixed(2)}s`,
          stageOrder: ev.event_type.includes("PRED") ? 6 : 1,
          eventType: ev.event_type.includes("PRED")
            ? "ACTION_COMMITTED_OR_REJECTED"
            : "OBSERVATION_RECEIVED",
          entityId:
            snapshot.drone && "trajectory_id" in snapshot.drone
              ? snapshot.drone.trajectory_id
              : "UAV",
          statusTag: ev.severity === "ERROR" ? "REJECTED" : "OBSERVED",
          resultSummary: ev.message,
          subsystem: "Sionna RT Replay",
        }));
    }
    if (dataMode === "GUIDED_DEMO" && currentDemoFrame) {
      const acts = currentDemoFrame.operational_estimated_state.actions;
      const cfs = currentDemoFrame.operational_estimated_state.counterfactual_results;
      return [
        {
          id: `demo-t${currentDemoFrame.tick}-obs`,
          tickOrTime: `Tick ${currentDemoFrame.tick} (${currentDemoFrame.timestamp_s.toFixed(2)}s)`,
          stageOrder: 3,
          eventType: "TRACK_STATE_UPDATED",
          entityId: `${currentDemoFrame.operational_estimated_state.track_count} tracks`,
          statusTag: "OBSERVED",
          resultSummary: `${currentDemoFrame.operational_estimated_state.confirmed_tracks} CONFIRMED tracks (${currentDemoFrame.act_name})`,
          subsystem: "Phase 9.4 Demo Trace",
        },
        ...acts.map(
          (a): AuditableTimelineEntry => ({
            id: `demo-t${currentDemoFrame.tick}-${a.uav_id}`,
            tickOrTime: `Tick ${currentDemoFrame.tick}`,
            stageOrder: a.approved_action === "MAINTAIN" ? 4 : 8,
            eventType:
              a.approved_action === "MAINTAIN"
                ? "PREDICTIVE_INFERENCE_COMPLETED"
                : "ACTION_COMMITTED_OR_REJECTED",
            entityId: a.uav_id,
            statusTag: a.safety_approved ? "EXECUTED" : "REJECTED",
            resultSummary: `${a.serving_gnb_id} (${a.approved_action}), est=${fmtNum(a.estimated_snr_db, 1, "dB")}, pred=${fmtNum(a.predicted_snr_1s_db, 1, "dB")}`,
            subsystem: "Phase 9.3 + SafetyGate",
          })
        ),
        ...cfs.map(
          (c): AuditableTimelineEntry => ({
            id: `demo-t${currentDemoFrame.tick}-cf-${c.action_id}`,
            tickOrTime: `Tick ${currentDemoFrame.tick}`,
            stageOrder: 9,
            eventType: "COUNTERFACTUAL_VERIFIED",
            entityId: c.action_id,
            statusTag: "VERIFIED",
            resultSummary: c.summary,
            subsystem: "CounterfactualVerifier",
          })
        ),
      ];
    }
    return [];
  }, [dataMode, liveTimelineByMode, snapshot, currentDemoFrame]);

  // Resolve lifecycle state explicitly (Section 8.4)
  const lifecycleState: SessionLifecycleUiState = useMemo(() => {
    if (!backendAvailable) return wsStatus === "RECONNECTING" ? "RECONNECTING" : "CONNECTING";
    if (dataMode === "LIVE_MULTI") {
      if (!multi) return "NOT_CREATED";
      return multiPlaying ? "RUNNING" : "PAUSED";
    }
    if (dataMode === "LIVE_TWIN") {
      if (!twin || !twin.session_id) return "NOT_CREATED";
      const s = twin.lifecycle_state;
      if (s === "INITIALIZED" || s === "RUNNING" || s === "PAUSED" || s === "STOPPED" || s === "FAILED") {
        return s;
      }
      return "INITIALIZED";
    }
    if (dataMode === "RECORDED_REPLAY") {
      if (!simStatus) return "NOT_CREATED";
      if (simStatus.job_status === "FAILED") return "FAILED";
      return simStatus.running ? "RUNNING" : "PAUSED";
    }
    return demoPlaying ? "RUNNING" : "PAUSED";
  }, [backendAvailable, wsStatus, dataMode, multi, multiPlaying, twin, simStatus, demoPlaying]);

  // Action helper with explicit error surfacing
  const runAction = useCallback(
    async (fn: () => Promise<void>) => {
      setBusy(true);
      onClearError();
      try {
        await fn();
      } catch (err) {
        onReportError(err instanceof Error ? err.message : String(err));
      } finally {
        setBusy(false);
      }
    },
    [onClearError, onReportError]
  );

  // Build 2D Canvas props from the active mode
  const canvasData = useMemo(() => {
    const empty = {
      gnbs: [] as CanvasGnbNode[],
      uavs: [] as CanvasUavEntity[],
      tracks: [] as CanvasTrackNode[],
      obstacles: [] as CanvasObstacleBox[],
      reflections: [] as CanvasReflectionRay[],
      truthOverlay: [] as Array<{ id: string; position: [number, number, number] }>,
    };

    if (!backendAvailable) return empty;

    if (dataMode === "LIVE_MULTI" && multi) {
      const loads = multi.cooperative_decision?.gnb_loads ?? {};
      const acts = multi.cooperative_decision?.actions ?? [];
      const gnbs: CanvasGnbNode[] = multi.gnbs.map((g) => ({
        id: g.gnb_id,
        position: g.position,
        health: g.health,
        available: g.available,
        isPrimary: g.is_primary,
        load: loads[g.gnb_id] ?? 0,
        capacity: g.max_drones,
      }));

      // Operational UAV positions come from fused tracks (falling back to onboard/truth only for display if track not yet confirmed)
      const uavs: CanvasUavEntity[] = acts.map((act) => {
        const trk = multi.cooperative_fused_tracks.find(
          (t) => t.associated_uav_label === act.uav_id || t.track_id === act.track_id
        );
        const gt = multi.ground_truth_entities.find((e) => e.entity_id === act.uav_id);
        const pos = trk?.estimated_position_m ?? gt?.position ?? [0, 60, 15];
        const vel = trk?.estimated_velocity_mps ?? gt?.velocity ?? [0, 0, 0];
        const vis = multi.visibility_matrix?.[act.uav_id]?.[act.serving_gnb_id];
        return {
          id: act.uav_id,
          position: pos,
          velocity: vel,
          headingRad: gt?.heading_rad,
          servingGnbId: act.serving_gnb_id,
          snrDb: act.estimated_snr_db,
          los: vis ? vis.status === "LOS" : true,
          blockProb: act.predicted_blockage_prob,
          action: act.approved_action,
          handoverActive: act.approved_action === "SWITCH_LINK",
          predictedPath: trk?.predicted_trajectory_m
            ? Object.values(trk.predicted_trajectory_m).map((p) => [p[0], p[1]] as [number, number])
            : undefined,
        };
      });

      const tracks: CanvasTrackNode[] = multi.cooperative_fused_tracks.map((t) => ({
        trackId: t.track_id,
        position: t.estimated_position_m,
        uncertaintyM: Number(t.position_std_m ?? t.pos_std_m ?? 1.5),
        lifecycleState: t.lifecycle_state,
        label: t.associated_uav_label,
      }));

      const obstacles: CanvasObstacleBox[] = (multi.dynamic_obstacles ?? []).map((o) => ({
        id: o.obstacle_id,
        minX: o.min_xyz[0],
        minY: o.min_xyz[1],
        maxX: o.max_xyz[0],
        maxY: o.max_xyz[1],
        label: o.obstacle_id,
      }));

      if (previewObstacle) {
        obstacles.push({
          id: previewObstacle.id,
          minX: previewObstacle.center[0] - previewObstacle.halfExtents[0],
          minY: previewObstacle.center[1] - previewObstacle.halfExtents[1],
          maxX: previewObstacle.center[0] + previewObstacle.halfExtents[0],
          maxY: previewObstacle.center[1] + previewObstacle.halfExtents[1],
          isPreview: true,
          label: `PREVIEW: ${previewObstacle.id}`,
        });
      }

      return {
        gnbs,
        uavs,
        tracks,
        obstacles,
        reflections: [],
        truthOverlay: multi.ground_truth_entities.map((e) => ({
          id: e.entity_id,
          position: e.position,
        })),
      };
    }

    if (dataMode === "LIVE_TWIN" && twin) {
      const mapGnbs = mapGeometry?.gnbs ?? [];
      const gnbs: CanvasGnbNode[] = mapGnbs.map((g) => ({
        id: g.gnb_id,
        position: g.position,
        health: "ONLINE",
        available: true,
        isPrimary: g.is_primary,
      }));
      const ent = twin.entity_states?.[0];
      const srvId = String(twin.link_states?.serving_gnb_id ?? "gNB_primary");
      const geomEst = (twin.link_states?.geometric_estimate ?? null) as Record<string, unknown> | null;
      const snr =
        (twin.link_states?.primary_snr_db as number | null | undefined) ??
        (geomEst?.primary_estimated_snr_db as number | null | undefined) ??
        null;
      const los =
        (twin.link_states?.los_available as boolean | null | undefined) ??
        (geomEst?.primary_los_geometric as boolean | null | undefined) ??
        true;

      const uavs: CanvasUavEntity[] = ent
        ? [
            {
              id: ent.entity_id,
              position: ent.position,
              velocity: ent.velocity,
              headingRad: ent.heading_rad,
              servingGnbId: srvId,
              snrDb: snr,
              los,
              blockProb: twin.predictions?.phase8_6_forecast?.blockage_prob ?? null,
              handoverActive: srvId !== "gNB_primary",
            },
          ]
        : [];

      const reflections: CanvasReflectionRay[] = [];
      if (ent) {
        for (const c of twin.geometric_visibility?.reflection_candidates ?? []) {
          const srcG = gnbs.find((g) => g.id === c.tx_id) ?? gnbs[0];
          if (srcG && c.reflection_point_m) {
            reflections.push({
              id: c.candidate_id,
              txPos: [srcG.position[0], srcG.position[1]],
              bouncePos: [c.reflection_point_m[0], c.reflection_point_m[1]],
              rxPos: [ent.position[0], ent.position[1]],
            });
          }
        }
      }

      const twinTracks: CanvasTrackNode[] = (twin.fused_tracks ?? [])
        .filter((t) => Array.isArray(t.position_m))
        .map((t) => ({
          trackId: String(t.track_id ?? "HFUS"),
          position: t.position_m as [number, number, number],
          uncertaintyM: Number(t.position_uncertainty_m ?? 1.5),
          lifecycleState: String(t.status ?? "CONFIRMED"),
        }));

      const leadTwinPred = twin.fused_tracks?.[0]?.predicted_trajectory_m as
        | Record<string, [number, number, number]>
        | undefined;
      if (uavs[0] && leadTwinPred) {
        uavs[0].predictedPath = Object.values(leadTwinPred).map(
          (p) => [p[0], p[1]] as [number, number]
        );
      }

      return { gnbs, uavs, tracks: twinTracks, obstacles: [], reflections, truthOverlay: [] };
    }

    if (dataMode === "RECORDED_REPLAY" && snapshot) {
      const mapGnbs = mapGeometry?.gnbs ?? [];
      const gnbs: CanvasGnbNode[] = mapGnbs.map((g) => ({
        id: g.gnb_id,
        position: g.position,
        health: "ONLINE",
        available: true,
        isPrimary: g.is_primary,
      }));
      const dr = snapshot.drone && "position" in snapshot.drone ? snapshot.drone : null;
      const ch = snapshot.channel && "link_quality_proxy" in snapshot.channel ? snapshot.channel : null;
      const ctrl = snapshot.controller && "serving_gnb_id" in snapshot.controller ? snapshot.controller : null;
      const trail = (snapshot.history ?? []).map((h) => [h.drone_x, h.drone_y] as [number, number]);

      const uavs: CanvasUavEntity[] = dr
        ? [
            {
              id: dr.trajectory_id,
              position: dr.position,
              velocity: dr.velocity,
              headingRad: dr.heading_rad,
              servingGnbId: ctrl?.serving_gnb_id ?? "gNB_primary",
              snrDb: ctrl?.measured_snr_db ?? ch?.snr_proxy_db ?? null,
              los: ch?.los_available ?? true,
              trail,
              handoverActive: (ctrl?.serving_gnb_id ?? "gNB_primary") !== "gNB_primary",
            },
          ]
        : [];

      const tracks: CanvasTrackNode[] = (snapshot.sensing?.fused_tracks ?? []).map((t) => ({
        trackId: t.track_id,
        position: t.pos,
        uncertaintyM: t.pos_std_m,
        lifecycleState: t.status,
      }));

      return { gnbs, uavs, tracks, obstacles: [], reflections: [], truthOverlay: [] };
    }

    if (dataMode === "GUIDED_DEMO" && currentDemoFrame) {
      const demoGnbs = demonstrator?.demo_gnbs ?? [];
      const loads = currentDemoFrame.operational_estimated_state.gnb_loads;
      const healthMap = currentDemoFrame.environment.gnb_health;
      const gnbs: CanvasGnbNode[] = demoGnbs.map((g) => {
        const h = healthMap[g.gnb_id] ?? "ONLINE";
        return {
          id: g.gnb_id,
          position: g.position,
          health: h,
          available: h !== "OUTAGE",
          load: loads[g.gnb_id] ?? 0,
          capacity: g.gnb_id === "gNB_primary" ? 2 : g.max_drones,
        };
      });

      const frac = currentDemoFrame.tick / 24;
      const corridors = demonstrator?.demo_uav_corridors ?? {};
      const uavs: CanvasUavEntity[] = currentDemoFrame.operational_estimated_state.actions.map((a) => {
        const corr = corridors[a.uav_id];
        const pos: [number, number, number] = corr
          ? [
              corr.start[0] + frac * (corr.end[0] - corr.start[0]),
              corr.start[1] + frac * (corr.end[1] - corr.start[1]),
              corr.start[2] + frac * (corr.end[2] - corr.start[2]),
            ]
          : [14, 70, 15];
        return {
          id: a.uav_id,
          position: pos,
          servingGnbId: a.serving_gnb_id,
          snrDb: a.estimated_snr_db,
          los: (a.estimated_snr_db ?? 20) > 10,
          blockProb: a.predicted_blockage_prob,
          action: a.approved_action,
          handoverActive: a.approved_action === "SWITCH_LINK",
        };
      });

      const obstacles: CanvasObstacleBox[] = Object.entries(
        currentDemoFrame.environment.dynamic_obstacles ?? {}
      ).map(([oid, [bmin, bmax]]) => ({
        id: oid,
        minX: bmin[0],
        minY: bmin[1],
        maxX: bmax[0],
        maxY: bmax[1],
        label: oid,
      }));

      return { gnbs, uavs, tracks: [], obstacles, reflections: [], truthOverlay: [] };
    }

    return empty;
  }, [backendAvailable, dataMode, multi, twin, snapshot, mapGeometry, previewObstacle, currentDemoFrame, demonstrator]);

  const dataModeBadge =
    dataMode === "LIVE_MULTI"
      ? "LIVE SIMULATION · MULTI-UAV FLEET"
      : dataMode === "LIVE_TWIN"
        ? `LIVE SIMULATION · ${twin?.mode ?? "DIGITAL TWIN"}`
        : dataMode === "RECORDED_REPLAY"
          ? "RECORDED REPLAY · CACHED SIONNA RT"
          : "GUIDED DEMONSTRATION · PHASE 9.4 (SEED 2026)";

  const dataSourceNote = !backendAvailable
    ? "BACKEND DISCONNECTED"
    : dataMode === "LIVE_MULTI"
      ? `3D MESH + ANALYTICAL ISAC/RF · TICK #${multi?.sequence_id ?? 0}`
      : dataMode === "LIVE_TWIN" && twin?.mode === "INTERACTIVE_GEOMETRIC_TWIN"
        ? "GEOMETRIC ESTIMATE (UNVERIFIED)"
        : dataMode === "RECORDED_REPLAY"
          ? simStatus?.data_source_label ?? "CACHED SIONNA RT"
          : dataMode === "GUIDED_DEMO"
            ? `ACT ${currentDemoFrame?.act_number ?? 1}/7 · RECORDED TRACE`
            : "PAIRED CACHE + LIVE FUSION";

  const resetMultiLiveBuffers = useCallback(() => {
    lastRecordedSeqRef.current = "";
    setLiveHistoryByMode((prev) => ({ ...prev, LIVE_MULTI: [] }));
    setLiveTimelineByMode((prev) => ({ ...prev, LIVE_MULTI: [] }));
  }, []);

  return (
    <main className="sim-workspace">
      {/* Top Simulation Toolbar */}
      <div className="sim-toolbar">
        <div className="sim-toolbar-group">
          <h1 className="mono" style={{ margin: 0, fontSize: 12.5, fontWeight: 700, letterSpacing: "0.06em" }}>
            2D DIGITAL TWIN WORKSPACE
          </h1>
          <span
            className={`badge ${
              lifecycleState === "RUNNING"
                ? "badge-emerald"
                : lifecycleState === "FAILED"
                  ? "badge-red"
                  : lifecycleState === "STOPPED"
                    ? "badge-amber"
                    : "badge-cyan"
            }`}
          >
            SESSION: {lifecycleState}
          </span>
          {telemetryStale && backendAvailable && dataMode !== "GUIDED_DEMO" && (
            <span className="badge badge-amber">TELEMETRY STALE</span>
          )}
          {busy && (
            <span className="badge badge-violet" role="status" aria-live="polite">
              UPDATING...
            </span>
          )}
        </div>

        {/* Mode Switcher */}
        <div className="sim-toolbar-group" role="group" aria-label="Workspace Data Mode">
          {(
            [
              { id: "LIVE_MULTI", label: "Live Multi-UAV" },
              { id: "LIVE_TWIN", label: "Live Twin Session" },
              { id: "RECORDED_REPLAY", label: "Recorded Replay" },
              { id: "GUIDED_DEMO", label: "Phase 9.4 7-Act Demo" },
            ] as Array<{ id: WorkspaceDataMode; label: string }>
          ).map((m) => (
            <button
              key={m.id}
              type="button"
              className={`btn btn-xs ${dataMode === m.id ? "btn-primary" : ""}`}
              onClick={() => handleModeSwitch(m.id)}
            >
              {m.label}
            </button>
          ))}
        </div>

        {/* Session Controls */}
        <div className="sim-toolbar-group">
          {dataMode === "LIVE_MULTI" && (
            <>
              <button
                type="button"
                className="btn btn-xs btn-primary"
                disabled={!backendAvailable || busy}
                onClick={() => setMultiPlaying((p) => !p)}
              >
                {multiPlaying ? <Pause size={12} /> : <Play size={12} />}
                <span>{multiPlaying ? "Pause" : "Start"}</span>
              </button>
              <button
                type="button"
                className="btn btn-xs"
                disabled={!backendAvailable || busy || multiPlaying}
                onClick={() =>
                  void runAction(async () => {
                    const next = await stepMultiNetwork(0.25, includeClutter);
                    onPatchMulti(next);
                  })
                }
              >
                <SkipForward size={12} />
                <span>Step +0.25s</span>
              </button>
              <button
                type="button"
                className="btn btn-xs"
                disabled={!backendAvailable || busy}
                onClick={() =>
                  void runAction(async () => {
                    setMultiPlaying(false);
                    setPreviewObstacle(null);
                    const next = await resetMultiNetworkScenario({
                      scenario_id: activeMultiScenarioId,
                    });
                    resetMultiLiveBuffers();
                    onPatchMulti(next);
                  })
                }
              >
                <RotateCcw size={12} />
                <span>Reset</span>
              </button>
            </>
          )}

          {dataMode === "LIVE_TWIN" && (
            <>
              <button
                type="button"
                className="btn btn-xs btn-primary"
                disabled={!backendAvailable || busy}
                onClick={() =>
                  void runAction(async () => {
                    const res =
                      lifecycleState === "PAUSED"
                        ? await resumeTwinSession()
                        : await startTwinSession();
                    onPatchTwin(res);
                  })
                }
              >
                <Play size={12} />
                <span>{lifecycleState === "PAUSED" ? "Resume" : "Start"}</span>
              </button>
              <button
                type="button"
                className="btn btn-xs"
                disabled={!backendAvailable || busy || lifecycleState !== "RUNNING"}
                title={
                  lifecycleState !== "RUNNING"
                    ? "Session must be RUNNING to pause"
                    : "Pause Twin session"
                }
                onClick={() =>
                  void runAction(async () => {
                    onPatchTwin(await pauseTwinSession());
                  })
                }
              >
                <Pause size={12} />
                <span>Pause</span>
              </button>
              <button
                type="button"
                className="btn btn-xs"
                disabled={
                  !backendAvailable ||
                  busy ||
                  (lifecycleState !== "RUNNING" && lifecycleState !== "INITIALIZED")
                }
                title={
                  lifecycleState !== "RUNNING" && lifecycleState !== "INITIALIZED"
                    ? "Resume or start session to step"
                    : "Advance Twin session by 0.25 s"
                }
                onClick={() =>
                  void runAction(async () => {
                    onPatchTwin(await stepTwinSession(0.25));
                  })
                }
              >
                <SkipForward size={12} />
                <span>Step</span>
              </button>
              <button
                type="button"
                className="btn btn-xs"
                disabled={
                  !backendAvailable ||
                  busy ||
                  !lifecycleState ||
                  lifecycleState === "STOPPED" ||
                  lifecycleState === "FAILED"
                }
                onClick={() =>
                  void runAction(async () => {
                    onPatchTwin(await stopTwinSession());
                  })
                }
              >
                <Square size={12} />
                <span>Stop</span>
              </button>
              <button
                type="button"
                className="btn btn-xs"
                disabled={!backendAvailable || busy}
                onClick={() =>
                  void runAction(async () => {
                    onPatchTwin(await resetTwinSession());
                  })
                }
              >
                <RotateCcw size={12} />
                <span>Reset</span>
              </button>
            </>
          )}

          {dataMode === "RECORDED_REPLAY" && (
            <>
              <button
                type="button"
                className="btn btn-xs btn-primary"
                disabled={!backendAvailable || busy}
                onClick={() =>
                  void runAction(async () => {
                    if (simStatus?.running) {
                      await stopSimulation();
                    } else {
                      await startSimulation({
                        mode: "predictive_control",
                        trajectory_id: simStatus?.active_trajectory_id,
                        playback_interval_s: 0.45 / speedMultiplier,
                        auto_advance: true,
                      });
                    }
                    await onRefreshNow();
                  })
                }
              >
                {simStatus?.running ? <Pause size={12} /> : <Play size={12} />}
                <span>{simStatus?.running ? "Pause Replay" : "Start Replay"}</span>
              </button>
              <button
                type="button"
                className="btn btn-xs"
                disabled={!backendAvailable || busy}
                onClick={() =>
                  void runAction(async () => {
                    await stopSimulation();
                    await seekSimulation(0);
                    await onRefreshNow();
                  })
                }
              >
                <RotateCcw size={12} />
                <span>Reset</span>
              </button>
            </>
          )}

          {dataMode === "GUIDED_DEMO" && (
            <>
              <button
                type="button"
                className="btn btn-xs"
                disabled={demoTickIdx <= 0}
                onClick={() => setDemoTickIdx((i) => Math.max(0, i - 1))}
              >
                <ChevronLeft size={13} />
                <span>Prev</span>
              </button>
              <button
                type="button"
                className="btn btn-xs btn-primary"
                disabled={demoTimeline.length === 0}
                onClick={() => setDemoPlaying((p) => !p)}
              >
                {demoPlaying ? <Pause size={12} /> : <Play size={12} />}
                <span>{demoPlaying ? "Pause" : "Play 7-Act"}</span>
              </button>
              <button
                type="button"
                className="btn btn-xs"
                disabled={demoTickIdx + 1 >= demoTimeline.length}
                onClick={() => setDemoTickIdx((i) => Math.min(demoTimeline.length - 1, i + 1))}
              >
                <span>Next</span>
                <ChevronRight size={13} />
              </button>
              <button
                type="button"
                className="btn btn-xs"
                onClick={() => {
                  setDemoPlaying(false);
                  setDemoTickIdx(0);
                }}
              >
                <RotateCcw size={12} />
                <span>Restart</span>
              </button>
            </>
          )}

          <select
            className="eng-select"
            style={{ width: 68, padding: "3px 6px", fontSize: 11.5 }}
            aria-label="Simulation speed"
            value={speedMultiplier}
            onChange={(e) => setSpeedMultiplier(Number(e.target.value) as 0.5 | 1 | 2)}
          >
            <option value={0.5}>0.5x</option>
            <option value={1}>1.0x</option>
            <option value={2}>2.0x</option>
          </select>

          <button
            type="button"
            className="btn btn-xs"
            onClick={() => void onRefreshNow()}
            title="Refresh backend snapshot"
            aria-label="Refresh backend snapshot"
          >
            <RefreshCw size={12} />
          </button>
        </div>
      </div>

      {/* Explicit Mode & Error Banner */}
      <div className="sim-mode-bar">
        <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
          <span
            className={`badge ${
              dataMode === "GUIDED_DEMO"
                ? "badge-violet"
                : dataMode === "RECORDED_REPLAY"
                  ? "badge-amber"
                  : "badge-emerald"
            }`}
          >
            {dataModeBadge}
          </span>
          <span style={{ color: "var(--text-secondary)" }}>
            {dataMode === "LIVE_MULTI" &&
              "Real backend multi-UAV cooperative fusion, Phase 8.6 prediction & Phase 9.3 fleet optimization (simulated ISAC/RF)."}
            {dataMode === "LIVE_TWIN" &&
              "Authoritative DigitalTwinSession with lifecycle guards, fault injection, and optional async Sionna verification."}
            {dataMode === "RECORDED_REPLAY" &&
              "Cached 28 GHz Sionna RT trajectory replay comparing Predictive vs Reactive vs No-Intervention policies."}
            {dataMode === "GUIDED_DEMO" &&
              "Recorded Phase 9.4 7-Act evaluation trace (Seed 2026) — clearly separated from live simulation."}
          </span>
        </div>
        {lastError && (
          <div
            role="alert"
            style={{
              display: "flex",
              alignItems: "center",
              gap: 8,
              color: "#fca5a5",
              fontSize: 11.5,
            }}
          >
            <AlertTriangle size={14} />
            <span className="mono">{lastError}</span>
            <button type="button" className="btn btn-xs" onClick={onClearError}>
              Dismiss
            </button>
          </div>
        )}
      </div>

      {!backendAvailable && (
        <div
          style={{
            padding: "10px 14px",
            background: "rgba(239, 68, 68, 0.1)",
            borderBottom: "1px solid rgba(239, 68, 68, 0.35)",
            color: "#fecaca",
            fontSize: 12.5,
          }}
        >
          Backend is disconnected. Start FastAPI (
          <code className="inline-code">python run_aethersense.py serve</code>) to load Munich
          geometry, run simulations, and stream{" "}
          <code className="inline-code">/ws/telemetry</code>. No fake simulation values are shown.
        </div>
      )}

      {/* Main 3-Column Workspace */}
      <div className="sim-body-grid">
        {/* LEFT PANEL: Environment, Scenario Presets, Controls */}
        <aside className="sim-side-panel" aria-label="Environment and Controls">
          {dataMode === "LIVE_MULTI" && (
            <>
              <div className="eng-card" style={{ padding: 12 }}>
                <div className="eng-card-header">
                  <span>Scenario Presets</span>
                  <span className="badge badge-cyan">{scenarios.length}</span>
                </div>
                <select
                  className="eng-select"
                  aria-label="Select scenario preset"
                  value={activeMultiScenarioId}
                  disabled={!backendAvailable || busy}
                  onChange={(e) => {
                    const sid = e.target.value;
                    void runAction(async () => {
                      setMultiPlaying(false);
                      setPreviewObstacle(null);
                      const snap = await resetMultiNetworkScenario({ scenario_id: sid });
                      resetMultiLiveBuffers();
                      onPatchMulti(snap);
                    });
                  }}
                >
                  {scenarios.map((s) => (
                    <option key={s.scenario_id} value={s.scenario_id}>
                      {s.name} ({s.scenario_id})
                    </option>
                  ))}
                </select>
                <p style={{ margin: "8px 0 0", fontSize: 11.5, color: "var(--text-secondary)" }}>
                  {scenarios.find((s) => s.scenario_id === activeMultiScenarioId)?.description ??
                    "Select a backend scenario preset."}
                </p>
              </div>

              <div className="eng-card" style={{ padding: 12 }}>
                <div className="eng-card-header">
                  <span>Environment Obstacles</span>
                  <span className="badge">{multi?.dynamic_obstacles?.length ?? 0} ACTIVE</span>
                </div>
                <div style={{ display: "flex", gap: 6, marginBottom: 8 }}>
                  <button
                    type="button"
                    className={`btn btn-xs ${placingObstacle ? "btn-primary" : ""}`}
                    disabled={!backendAvailable}
                    onClick={() => setPlacingObstacle((v) => !v)}
                  >
                    <Plus size={12} />
                    <span>{placingObstacle ? "Cancel Placement" : "Place Obstacle"}</span>
                  </button>
                  <label
                    style={{
                      display: "inline-flex",
                      alignItems: "center",
                      gap: 4,
                      fontSize: 11,
                      color: "var(--text-secondary)",
                    }}
                  >
                    <input
                      type="checkbox"
                      checked={includeClutter}
                      onChange={(e) => setIncludeClutter(e.target.checked)}
                    />
                    Clutter
                  </label>
                </div>

                {previewObstacle && (
                  <div
                    style={{
                      padding: 8,
                      border: "1px dashed var(--accent-amber)",
                      borderRadius: 4,
                      marginBottom: 8,
                      fontSize: 11,
                    }}
                  >
                    <div className="mono" style={{ color: "#fbbf24", marginBottom: 4 }}>
                      LOCAL PREVIEW (UNCOMMITTED)
                    </div>
                    <div className="mono" style={{ color: "var(--text-secondary)", marginBottom: 6 }}>
                      {previewObstacle.id} @ ({previewObstacle.center[0]}, {previewObstacle.center[1]})
                    </div>
                    <div style={{ display: "flex", gap: 6 }}>
                      <button
                        type="button"
                        className="btn btn-xs btn-primary"
                        disabled={busy}
                        onClick={() =>
                          void runAction(async () => {
                            const next = await addMultiNetworkObstacle({
                              obstacle_id: previewObstacle.id,
                              center_m: previewObstacle.center,
                              half_extents_m: previewObstacle.halfExtents,
                            });
                            setPreviewObstacle(null);
                            onPatchMulti(next);
                          })
                        }
                      >
                        <Check size={12} />
                        <span>Commit to Backend</span>
                      </button>
                      <button
                        type="button"
                        className="btn btn-xs"
                        onClick={() => setPreviewObstacle(null)}
                      >
                        Discard
                      </button>
                    </div>
                  </div>
                )}

                {(multi?.user_obstacles ?? []).map((ob) => (
                  <div
                    key={ob.obstacle_id}
                    className="mono"
                    style={{
                      display: "flex",
                      justifyContent: "space-between",
                      alignItems: "center",
                      fontSize: 11,
                      padding: "4px 0",
                      borderTop: "1px solid var(--border-subtle)",
                    }}
                  >
                    <span>
                      {ob.obstacle_id} ({ob.center_m[0].toFixed(0)},{ob.center_m[1].toFixed(0)})
                    </span>
                    <button
                      type="button"
                      className="btn btn-xs btn-danger"
                      disabled={busy}
                      onClick={() =>
                        void runAction(async () => {
                          onPatchMulti(await removeMultiNetworkObstacle(ob.obstacle_id));
                        })
                      }
                      aria-label={`Remove ${ob.obstacle_id}`}
                    >
                      <Trash2 size={11} />
                    </button>
                  </div>
                ))}
              </div>

              <div className="eng-card" style={{ padding: 12 }}>
                <div className="eng-card-header">
                  <span>UAV &amp; Station Controls</span>
                </div>
                <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                  <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: 4 }}>
                    <label style={{ display: "flex", flexDirection: "column", gap: 2, fontSize: 10, color: "var(--text-muted)" }}>
                      <span className="mono">X (m)</span>
                      <input
                        className="eng-input mono"
                        value={wpX}
                        onChange={(e) => setWpX(e.target.value)}
                        placeholder="X (m)"
                        aria-label="Waypoint X meters"
                      />
                    </label>
                    <label style={{ display: "flex", flexDirection: "column", gap: 2, fontSize: 10, color: "var(--text-muted)" }}>
                      <span className="mono">Y (m)</span>
                      <input
                        className="eng-input mono"
                        value={wpY}
                        onChange={(e) => setWpY(e.target.value)}
                        placeholder="Y (m)"
                        aria-label="Waypoint Y meters"
                      />
                    </label>
                    <label style={{ display: "flex", flexDirection: "column", gap: 2, fontSize: 10, color: "var(--text-muted)" }}>
                      <span className="mono">Z (m)</span>
                      <input
                        className="eng-input mono"
                        value={wpZ}
                        onChange={(e) => setWpZ(e.target.value)}
                        placeholder="Z (m)"
                        aria-label="Waypoint Z meters"
                      />
                    </label>
                  </div>
                  <button
                    type="button"
                    className="btn btn-xs btn-primary"
                    disabled={!backendAvailable || busy}
                    onClick={() =>
                      void runAction(async () => {
                        const targetId =
                          selectedObject?.kind === "uav"
                            ? selectedObject.id
                            : multi?.ground_truth_entities[0]?.entity_id ?? "UAV_01";
                        const res = await commandMultiNetworkDrone({
                          command_type: "SET_WAYPOINT",
                          entity_id: targetId,
                          target_pos: [Number(wpX), Number(wpY), Number(wpZ)],
                          speed_mps: 10,
                        });
                        onPatchMulti(res.state);
                      })
                    }
                  >
                    Move Selected UAV to Waypoint
                  </button>

                  <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 6, marginTop: 4 }}>
                    <input
                      className="eng-input mono"
                      value={spawnId}
                      onChange={(e) => setSpawnId(e.target.value)}
                      aria-label="Spawn UAV ID"
                    />
                    <select
                      className="eng-select"
                      value={spawnPriority}
                      onChange={(e) =>
                        setSpawnPriority(e.target.value as "NOMINAL" | "HIGH" | "EMERGENCY")
                      }
                      aria-label="Spawn UAV Priority"
                    >
                      <option value="NOMINAL">NOMINAL</option>
                      <option value="HIGH">HIGH</option>
                      <option value="EMERGENCY">EMERGENCY</option>
                    </select>
                  </div>
                  <div style={{ display: "flex", gap: 6 }}>
                    <button
                      type="button"
                      className="btn btn-xs"
                      disabled={!backendAvailable || busy}
                      onClick={() =>
                        void runAction(async () => {
                          const next = await spawnMultiNetworkDrone({
                            entity_id: spawnId,
                            start_pos: [12, 42, 16],
                            waypoint_pos: [18, 76, 18],
                            priority: spawnPriority,
                          });
                          onPatchMulti(next);
                        })
                      }
                    >
                      Spawn UAV
                    </button>
                    <button
                      type="button"
                      className="btn btn-xs btn-danger"
                      disabled={!backendAvailable || busy || selectedObject?.kind !== "uav"}
                      onClick={() =>
                        void runAction(async () => {
                          if (selectedObject?.kind === "uav") {
                            onPatchMulti(await despawnMultiNetworkDrone(selectedObject.id));
                          }
                        })
                      }
                    >
                      Despawn Selected
                    </button>
                  </div>

                  <div style={{ marginTop: 6, paddingTop: 6, borderTop: "1px solid var(--border-subtle)" }}>
                    <div className="mono" style={{ fontSize: 10.5, color: "var(--text-muted)", marginBottom: 4 }}>
                      gNB STATION HEALTH
                    </div>
                    {(multi?.gnbs ?? []).map((g) => (
                      <div
                        key={g.gnb_id}
                        style={{
                          display: "flex",
                          justifyContent: "space-between",
                          alignItems: "center",
                          gap: 4,
                          marginBottom: 4,
                        }}
                      >
                        <span className="mono" style={{ fontSize: 11 }}>
                          {g.gnb_id}
                        </span>
                        <select
                          className="eng-select"
                          style={{ width: 105, padding: "2px 6px", fontSize: 11 }}
                          value={g.health}
                          disabled={busy}
                          onChange={(e) => {
                            const health = e.target.value as "ONLINE" | "DEGRADED" | "OUTAGE";
                            void runAction(async () => {
                              onPatchMulti(await setMultiNetworkGnbHealth(g.gnb_id, health));
                            });
                          }}
                        >
                          <option value="ONLINE">ONLINE</option>
                          <option value="DEGRADED">DEGRADED</option>
                          <option value="OUTAGE">OUTAGE</option>
                        </select>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            </>
          )}

          {dataMode === "LIVE_TWIN" && (
            <div className="eng-card" style={{ padding: 12 }}>
              <div className="eng-card-header" style={{ flexWrap: "wrap" }}>
                <span>Twin Session Controls</span>
                <span
                  className="badge badge-violet"
                  style={{ fontSize: 9.5, overflowWrap: "anywhere", whiteSpace: "normal", textAlign: "left" }}
                >
                  {twin?.mode ?? "NONE"}
                </span>
              </div>
              {twin?.session_id && twin.lifecycle_state === "INITIALIZED" && (twin.sequence_id ?? 0) === 0 && (
                <div
                  style={{
                    marginBottom: 8,
                    padding: "6px 8px",
                    borderRadius: 4,
                    background: "rgba(34, 211, 238, 0.08)",
                    border: "1px solid rgba(34, 211, 238, 0.3)",
                    fontSize: 11,
                    color: "var(--text-secondary)",
                  }}
                >
                  Session ready at t = 0.00 s. Press <strong className="mono">Start</strong> or <strong className="mono">Step</strong> above to populate link &amp; prediction readouts.
                </div>
              )}
              <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                <button
                  type="button"
                  className="btn btn-xs"
                  disabled={!backendAvailable || busy}
                  onClick={() =>
                    void runAction(async () => {
                      onPatchTwin(
                        await resetTwinSession({
                          mode: "INTERACTIVE_GEOMETRIC_TWIN",
                          execution_mode: "controlled_auto",
                        })
                      );
                    })
                  }
                >
                  Load Interactive Geometric Twin
                </button>
                <button
                  type="button"
                  className="btn btn-xs"
                  disabled={!backendAvailable || busy}
                  onClick={() =>
                    void runAction(async () => {
                      onPatchTwin(
                        await resetTwinSession({
                          mode: "PAIRED_CACHE_LIVE",
                          scenario_id: "p8_3_1_heldout_backup_viable_blockage",
                          execution_mode: "controlled_auto",
                        })
                      );
                    })
                  }
                >
                  Load Paired Cache Live Twin
                </button>

                <div style={{ paddingTop: 6, borderTop: "1px solid var(--border-subtle)" }}>
                  <div className="mono" style={{ fontSize: 10.5, color: "var(--text-muted)", marginBottom: 4 }}>
                    INTERACTIVE UAV MOTION
                  </div>
                  <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: 4, marginBottom: 6 }}>
                    <label style={{ display: "flex", flexDirection: "column", gap: 2, fontSize: 10, color: "var(--text-muted)" }}>
                      <span className="mono">X (m)</span>
                      <input
                        className="eng-input mono"
                        value={wpX}
                        onChange={(e) => setWpX(e.target.value)}
                        placeholder="X (m)"
                        aria-label="Twin waypoint X meters"
                      />
                    </label>
                    <label style={{ display: "flex", flexDirection: "column", gap: 2, fontSize: 10, color: "var(--text-muted)" }}>
                      <span className="mono">Y (m)</span>
                      <input
                        className="eng-input mono"
                        value={wpY}
                        onChange={(e) => setWpY(e.target.value)}
                        placeholder="Y (m)"
                        aria-label="Twin waypoint Y meters"
                      />
                    </label>
                    <label style={{ display: "flex", flexDirection: "column", gap: 2, fontSize: 10, color: "var(--text-muted)" }}>
                      <span className="mono">Z (m)</span>
                      <input
                        className="eng-input mono"
                        value={wpZ}
                        onChange={(e) => setWpZ(e.target.value)}
                        placeholder="Z (m)"
                        aria-label="Twin waypoint Z meters"
                      />
                    </label>
                  </div>
                  <button
                    type="button"
                    className="btn btn-xs btn-primary"
                    disabled={
                      !backendAvailable ||
                      busy ||
                      twin?.mode !== "INTERACTIVE_GEOMETRIC_TWIN"
                    }
                    title={
                      twin?.mode !== "INTERACTIVE_GEOMETRIC_TWIN"
                        ? "Switch to Interactive Geometric Twin to issue motion commands"
                        : "Send SET_WAYPOINT command"
                    }
                    onClick={() =>
                      void runAction(async () => {
                        onPatchTwin(
                          await sendTwinCommand({
                            command_type: "SET_WAYPOINT",
                            entity_id: "UAV_01",
                            target_pos: [Number(wpX), Number(wpY), Number(wpZ)],
                            speed_mps: 10,
                          })
                        );
                      })
                    }
                  >
                    Set Waypoint (Interactive Mode)
                  </button>
                </div>

                <div style={{ paddingTop: 6, borderTop: "1px solid var(--border-subtle)" }}>
                  <div className="mono" style={{ fontSize: 10.5, color: "var(--text-muted)", marginBottom: 4 }}>
                    FAULT INJECTION &amp; SIONNA VERIFY
                  </div>
                  <select
                    className="eng-select"
                    value={twinFaultType}
                    onChange={(e) => setTwinFaultType(e.target.value)}
                    style={{ marginBottom: 6 }}
                  >
                    <option value="PRIMARY_GNB_LOSS">PRIMARY_GNB_LOSS</option>
                    <option value="BACKUP_GNB_LOSS">BACKUP_GNB_LOSS</option>
                    <option value="SENSOR_CONFIDENCE_DEGRADATION">SENSOR_CONFIDENCE_DEGRADATION</option>
                    <option value="COMM_DROPOUT">COMM_DROPOUT</option>
                  </select>
                  <div style={{ display: "flex", gap: 6 }}>
                    <button
                      type="button"
                      className="btn btn-xs btn-danger"
                      disabled={!backendAvailable || busy}
                      onClick={() =>
                        void runAction(async () => {
                          await injectTwinFault({
                            fault_type: twinFaultType,
                            start_time_s: twin?.simulation_time_s ?? 0,
                            duration_s: 3.0,
                          });
                          await onRefreshNow();
                        })
                      }
                    >
                      Inject Fault
                    </button>
                    <button
                      type="button"
                      className="btn btn-xs btn-violet"
                      disabled={!backendAvailable || busy}
                      onClick={() =>
                        void runAction(async () => {
                          await requestTwinVerification("ui_operator");
                          await onRefreshNow();
                        })
                      }
                    >
                      Async Sionna Verify
                    </button>
                  </div>
                </div>
              </div>
            </div>
          )}

          {dataMode === "RECORDED_REPLAY" && (
            <div className="eng-card" style={{ padding: 12 }}>
              <div className="eng-card-header">
                <span>Sionna RT Trajectories</span>
                <span className="badge badge-amber">{trajectories.length}</span>
              </div>
              <select
                className="eng-select"
                value={simStatus?.active_trajectory_id ?? ""}
                disabled={!backendAvailable || busy}
                onChange={(e) => {
                  const tid = e.target.value;
                  void runAction(async () => {
                    await startSimulation({
                      mode: "predictive_control",
                      trajectory_id: tid,
                      auto_advance: false,
                    });
                    await onRefreshNow();
                  });
                }}
              >
                {trajectories.map((t) => (
                  <option key={t.trajectory_id} value={t.trajectory_id}>
                    {t.trajectory_id} ({t.split}, {t.num_samples} steps)
                  </option>
                ))}
              </select>

              {simStatus && simStatus.total_steps > 0 && (
                <div style={{ marginTop: 10 }}>
                  <div className="mono" style={{ fontSize: 11, marginBottom: 4 }}>
                    Step {simStatus.current_step_index} / {simStatus.total_steps - 1} (
                    {simStatus.timestamp_s.toFixed(2)}s)
                  </div>
                  <input
                    type="range"
                    min={0}
                    max={Math.max(0, simStatus.total_steps - 1)}
                    value={simStatus.current_step_index}
                    style={{ width: "100%" }}
                    onChange={(e) => {
                      const step = Number(e.target.value);
                      void runAction(async () => {
                        await seekSimulation(step);
                        await onRefreshNow();
                      });
                    }}
                  />
                </div>
              )}
            </div>
          )}

          {dataMode === "GUIDED_DEMO" && (
            <div className="eng-card" style={{ padding: 12 }}>
              <div className="eng-card-header">
                <span>Phase 9.4 Guided 7-Act</span>
                <span className="badge badge-violet">
                  {currentDemoFrame ? `ACT ${currentDemoFrame.act_number}/7` : "LOADING"}
                </span>
              </div>
              {currentDemoFrame ? (
                <>
                  <div style={{ fontWeight: 600, fontSize: 13, color: "var(--accent-cyan)", marginBottom: 6 }}>
                    {ACT_NARRATIVES[currentDemoFrame.act_number]?.title ?? currentDemoFrame.act_name}
                  </div>
                  <p style={{ margin: "0 0 10px", fontSize: 12.5, color: "var(--text-secondary)" }}>
                    {ACT_NARRATIVES[currentDemoFrame.act_number]?.summary}
                  </p>
                  <div className="mono" style={{ fontSize: 11, color: "var(--text-muted)", marginBottom: 8 }}>
                    Tick {currentDemoFrame.tick} / 24 · t = {currentDemoFrame.timestamp_s.toFixed(2)}s
                  </div>
                  <div style={{ display: "grid", gridTemplateColumns: "repeat(7, 1fr)", gap: 4 }}>
                    {[1, 2, 3, 4, 5, 6, 7].map((actNum) => (
                      <button
                        key={actNum}
                        type="button"
                        className={`btn btn-xs ${
                          currentDemoFrame.act_number === actNum ? "btn-primary" : ""
                        }`}
                        onClick={() => {
                          const idx = demoTimeline.findIndex((f) => f.act_number === actNum);
                          if (idx >= 0) setDemoTickIdx(idx);
                        }}
                      >
                        {actNum}
                      </button>
                    ))}
                  </div>
                </>
              ) : (
                <p className="mono" style={{ margin: 0, fontSize: 12, color: "var(--text-muted)" }}>
                  {backendAvailable
                    ? "Loading Phase 9.4 demonstrator timeline..."
                    : "Backend required to load Phase 9.4 demonstrator timeline."}
                </p>
              )}
            </div>
          )}

          {/* Layer Visibility Controls */}
          <div className="eng-card" style={{ padding: 12 }}>
            <div className="eng-card-header">
              <span>2D Map Layers</span>
              <Layers size={13} />
            </div>
            <div style={{ display: "flex", flexDirection: "column", gap: 6, fontSize: 12 }}>
              <label style={{ display: "flex", alignItems: "center", gap: 6 }}>
                <input
                  type="checkbox"
                  checked={showBuildings}
                  onChange={(e) => setShowBuildings(e.target.checked)}
                />
                Munich 125 Buildings
              </label>
              <label style={{ display: "flex", alignItems: "center", gap: 6 }}>
                <input
                  type="checkbox"
                  checked={showSignalPaths}
                  onChange={(e) => setShowSignalPaths(e.target.checked)}
                />
                Signal Paths &amp; Handovers
              </label>
              <label style={{ display: "flex", alignItems: "center", gap: 6 }}>
                <input
                  type="checkbox"
                  checked={showTracks}
                  onChange={(e) => setShowTracks(e.target.checked)}
                />
                Fused Tracks &amp; Uncertainty
              </label>
              <label style={{ display: "flex", alignItems: "center", gap: 6 }}>
                <input
                  type="checkbox"
                  checked={showReflections}
                  onChange={(e) => setShowReflections(e.target.checked)}
                />
                Geometric Reflection Estimates
              </label>
              {(dataMode === "RECORDED_REPLAY" || dataMode === "GUIDED_DEMO" || dataMode === "LIVE_MULTI") && (
                <label
                  style={{
                    display: "flex",
                    alignItems: "center",
                    gap: 6,
                    color: "#c4b5fd",
                  }}
                >
                  <input
                    type="checkbox"
                    checked={showTruthOverlay}
                    onChange={(e) => setShowTruthOverlay(e.target.checked)}
                  />
                  Eval Ground Truth (Isolated)
                </label>
              )}
            </div>
          </div>
        </aside>

        {/* CENTER: Strictly 2D Canvas */}
        <Canvas2DViewport
          buildings={mapGeometry?.buildings ?? []}
          gnbs={canvasData.gnbs}
          uavs={canvasData.uavs}
          tracks={canvasData.tracks}
          obstacles={canvasData.obstacles}
          reflections={canvasData.reflections}
          truthOverlayEntities={canvasData.truthOverlay}
          selectedObject={selectedObject}
          onSelectObject={setSelectedObject}
          showBuildings={showBuildings}
          showSignalPaths={showSignalPaths}
          showTracks={showTracks}
          showReflections={showReflections}
          showTruthOverlay={showTruthOverlay}
          placingObstacleMode={placingObstacle}
          onPlacePreviewAt={(pt) => {
            setPlacingObstacle(false);
            setPreviewObstacle({
              id: `USER_OBS_${Date.now().toString().slice(-4)}`,
              center: [pt[0], pt[1], 14],
              halfExtents: [5, 3, 16],
            });
          }}
          dataModeBadge={dataModeBadge}
          dataSourceNote={dataSourceNote}
        />

        {/* RIGHT PANEL: Intelligence Inspector */}
        <IntelligenceInspector
          mode={dataMode}
          selectedObject={selectedObject}
          snapshot={snapshot}
          multiSnap={multi}
          demoFrame={currentDemoFrame}
          demonstrator={demonstrator}
          telemetryHistory={historySeries}
          showEvaluationTruth={showTruthOverlay || dataMode === "GUIDED_DEMO"}
        />
      </div>

      {/* BOTTOM PANEL: Auditable Decision & Event Timeline */}
      <DecisionTimelinePanel entries={timelineEntries} />
    </main>
  );
}
