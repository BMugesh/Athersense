import type {
  BuildingObstacle,
  ExecutionMode,
  OrchestrationDecisionItem,
  OrchestrationOverlay,
  SignalPath,
  SimulationConfig,
  SimulationState,
  Vec3,
} from "../simulation/types";
import { DEMO_BUILDINGS } from "../simulation/simulationEngine";

export interface BackendHealth {
  available: boolean;
  datasetLoaded: boolean;
  modelsLoaded: boolean;
  trajectoryId?: string;
}

export async function probeBackendHealth(): Promise<BackendHealth> {
  const port = window.location.port;
  const shouldProbe =
    import.meta.env.DEV || port === "8000" || window.location.search.includes("backend=1");
  if (!shouldProbe) {
    return { available: false, datasetLoaded: false, modelsLoaded: false };
  }

  const controller = new AbortController();
  const timer = window.setTimeout(() => controller.abort(), 1200);
  try {
    const res = await fetch("/api/health", { signal: controller.signal });
    const ct = res.headers.get("content-type") ?? "";
    if (!res.ok || !ct.includes("application/json")) {
      return { available: false, datasetLoaded: false, modelsLoaded: false };
    }
    const data = await res.json();
    return {
      available: data.status === "ok",
      datasetLoaded: Boolean(data.dataset_loaded),
      modelsLoaded: Boolean(data.models_loaded),
    };
  } catch {
    return { available: false, datasetLoaded: false, modelsLoaded: false };
  } finally {
    window.clearTimeout(timer);
  }
}

export async function fetchBackendSnapshot(
  includeMapGeometry = true
): Promise<{
  snapshot: Record<string, unknown>;
  mapGeometry?: Record<string, unknown>;
  decisions?: OrchestrationDecisionItem[];
} | null> {
  try {
    const [snapRes, mapRes, decRes] = await Promise.all([
      fetch("/api/snapshot"),
      includeMapGeometry ? fetch("/api/map/geometry") : Promise.resolve(null),
      fetch("/api/orchestration/decisions?limit=20").catch(() => null),
    ]);
    if (!snapRes.ok) return null;
    const snapshot = await snapRes.json();
    const mapGeometry = mapRes && mapRes.ok ? await mapRes.json() : undefined;
    const decJson = decRes && decRes.ok ? await decRes.json() : null;
    const decisions = Array.isArray(decJson?.decisions) ? decJson.decisions : [];
    return { snapshot, mapGeometry, decisions };
  } catch {
    return null;
  }
}

export async function setOrchestrationMode(
  executionMode?: ExecutionMode,
  scenarioId?: string
): Promise<boolean> {
  try {
    const res = await fetch("/api/orchestration/mode", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        execution_mode: executionMode,
        scenario_id: scenarioId,
      }),
    });
    return res.ok;
  } catch {
    return false;
  }
}

export async function sendTwinCommand(
  payload: Record<string, any>
): Promise<{ ok: boolean; data?: any; error?: string }> {
  try {
    const res = await fetch("/api/twin/command", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await res.json().catch(() => null);
    return res.ok ? { ok: true, data } : { ok: false, error: data?.detail ?? `HTTP ${res.status}` };
  } catch (err: any) {
    return { ok: false, error: String(err?.message ?? err) };
  }
}

export async function stepTwinSession(dt_s = 0.25): Promise<{ ok: boolean; data?: any }> {
  try {
    const res = await fetch("/api/twin/step", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ dt_s }),
    });
    const data = await res.json().catch(() => null);
    return res.ok ? { ok: true, data } : { ok: false };
  } catch {
    return { ok: false };
  }
}

export async function controlSimulation(
  action: "start" | "stop",
  playbackIntervalS?: number
): Promise<boolean> {
  try {
    const res = await fetch(`/api/simulation/${action}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(
        playbackIntervalS != null ? { playback_interval_s: playbackIntervalS } : {}
      ),
    });
    return res.ok;
  } catch {
    return false;
  }
}

export async function injectTwinFault(
  faultType: string,
  targetEntity = "comm",
  startTimeS = 0.0,
  durationS = 4.0
): Promise<boolean> {
  try {
    const res = await fetch("/api/twin/fault", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        fault_type: faultType,
        target_entity: targetEntity,
        start_time_s: startTimeS,
        duration_s: durationS,
      }),
    });
    return res.ok;
  } catch {
    return false;
  }
}

export async function stepMultiNetwork(dt_s = 0.25, includeClutter = true): Promise<boolean> {
  try {
    const res = await fetch("/api/network/multi/step", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ dt_s, include_clutter_ghost: includeClutter }),
    });
    return res.ok;
  } catch {
    return false;
  }
}

export async function setMultiGnbHealth(
  gnbId: string,
  health: "ONLINE" | "DEGRADED" | "OUTAGE"
): Promise<boolean> {
  try {
    const res = await fetch("/api/network/multi/gnb_health", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ gnb_id: gnbId, health }),
    });
    return res.ok;
  } catch {
    return false;
  }
}

export async function spawnMultiDrone(
  entityId: string,
  priority: "EMERGENCY" | "HIGH" | "NOMINAL" = "HIGH",
  startPos: [number, number, number] = [14, 34, 18],
  waypointPos: [number, number, number] = [18, 72, 22]
): Promise<boolean> {
  try {
    const res = await fetch("/api/network/multi/spawn", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        entity_id: entityId,
        start_pos: startPos,
        waypoint_pos: waypointPos,
        duration_s: 6.0,
        priority,
      }),
    });
    return res.ok;
  } catch {
    return false;
  }
}

export async function resetMultiNetwork(): Promise<boolean> {
  try {
    const res = await fetch("/api/network/multi/reset", { method: "POST" });
    return res.ok;
  } catch {
    return false;
  }
}

export async function resetTwinSession(payload: Record<string, any> = {}): Promise<boolean> {
  try {
    const res = await fetch("/api/twin/reset", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    return res.ok;
  } catch {
    return false;
  }
}

export async function requestTwinVerification(reason = "ui_operator"): Promise<boolean> {
  try {
    const res = await fetch("/api/twin/verify", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ reason }),
    });
    return res.ok;
  } catch {
    return false;
  }
}

export function subscribeBackendTelemetry(
  onSnapshot: (snapshot: Record<string, any>) => void,
  onStatus?: (connected: boolean) => void
): () => void {
  let ws: WebSocket | null = null;
  let closed = false;
  let retryMs = 800;
  let retryTimer: number | null = null;

  const connect = () => {
    if (closed) return;
    const proto = window.location.protocol === "https:" ? "wss" : "ws";
    ws = new WebSocket(`${proto}://${window.location.host}/ws/telemetry`);
    ws.onopen = () => {
      retryMs = 800;
      onStatus?.(true);
    };
    ws.onmessage = (ev) => {
      try {
        onSnapshot(JSON.parse(ev.data));
      } catch {
        // Ignore malformed telemetry payload
      }
    };
    ws.onclose = () => {
      onStatus?.(false);
      if (!closed) {
        retryTimer = window.setTimeout(connect, retryMs);
        retryMs = Math.min(8000, retryMs * 1.6);
      }
    };
    ws.onerror = () => ws?.close();
  };

  connect();
  return () => {
    closed = true;
    if (retryTimer !== null) window.clearTimeout(retryTimer);
    ws?.close();
  };
}

export function munichToScene(pt: number[]): Vec3 {
  const x = (pt[0] ?? 0) - 12;
  const y = Math.max(1.5, pt[2] ?? 8);
  const z = (pt[1] ?? 60) - 65;
  return [x * 0.65, y * 0.65, z * 0.65];
}

export function adaptBackendSnapshot(
  snapshot: Record<string, any>,
  mapGeometry: Record<string, any> | undefined,
  config: SimulationConfig,
  recentDecisions: OrchestrationDecisionItem[] = [],
  wsConnected = true
): SimulationState {
  const droneRaw = snapshot.drone ?? {};
  const channelRaw = snapshot.channel ?? {};
  const sensingRaw = snapshot.sensing ?? {};
  const orchRaw = snapshot.orchestration ?? {};
  const ctrlRaw = snapshot.controller ?? {};
  const historyRaw: Array<Record<string, any>> = Array.isArray(snapshot.history)
    ? snapshot.history
    : [];

  // Resolve real gNB coordinates from mapGeometry or backend payload (no hardcoded rx1!)
  const mapGnbs: Array<Record<string, any>> = Array.isArray(mapGeometry?.gnbs)
    ? mapGeometry.gnbs
    : [];
  const primGnb = mapGnbs.find((g) => g.is_primary) ?? mapGnbs[0];
  const backGnb = mapGnbs.find((g) => !g.is_primary) ?? mapGnbs[1];

  const txMunich = primGnb?.position ?? orchRaw.tx_gnb ?? sensingRaw.tx_gnb ?? [8.5, 21.0, 27.0];
  const rx2Munich = backGnb?.position ?? orchRaw.backup_gnb ?? sensingRaw.backup_gnb ?? [-45.0, 105.0, 28.0];
  const txPos = munichToScene(txMunich);
  const rx1Pos = txPos; // Monostatic primary RX shares gNB_primary array
  const rx2Pos = munichToScene(rx2Munich);

  // Use ALL 125 Munich buildings from mapGeometry when obstacles enabled (never slice 28!)
  const buildings: BuildingObstacle[] = config.showObstacles
    ? (Array.isArray(mapGeometry?.buildings) && mapGeometry.buildings.length > 0
        ? mapGeometry.buildings.map((b: any, idx: number) => {
            const minX = ((b.min_x ?? 0) - 12) * 0.65;
            const maxX = ((b.max_x ?? 10) - 12) * 0.65;
            const minZ = ((b.min_y ?? 50) - 65) * 0.65;
            const maxZ = ((b.max_y ?? 60) - 65) * 0.65;
            const h = Math.max(2.6, (b.height_m ?? 16) * 0.65);
            return {
              id: String(b.id ?? `munich_${idx}`),
              label: String(b.base_name ?? `Building ${idx + 1}`),
              center: [(minX + maxX) / 2, h / 2, (minZ + maxZ) / 2] as Vec3,
              size: [Math.max(3, maxX - minX), h, Math.max(3, maxZ - minZ)] as Vec3,
              height: h,
              footprint: Array.isArray(b.polygon)
                ? b.polygon.map((p: number[]) => [
                    ((p[0] ?? 0) - 12) * 0.65,
                    ((p[1] ?? 60) - 65) * 0.65,
                  ])
                : [
                    [minX, minZ],
                    [maxX, minZ],
                    [maxX, maxZ],
                    [minX, maxZ],
                  ],
            };
          })
        : DEMO_BUILDINGS)
    : [];

  const uState = orchRaw.unified_state ?? null;
  const uComm = uState?.comm_state ?? null;
  const uAdv = uState?.advisory_state ?? null;
  const rawSensingTracks: any[] = Array.isArray(sensingRaw.fused_tracks)
    ? sensingRaw.fused_tracks.map((t: any) => ({
        track_id: String(t.track_id ?? "FUS_001"),
        status: String(t.status ?? "CONFIRMED"),
        position_m: Array.isArray(t.pos) ? t.pos : [0, 60, 8],
        velocity_mps: Array.isArray(t.vel) ? t.vel : [0, 0, 0],
        position_uncertainty_m: Number(t.pos_std_m ?? 1.5),
        track_confidence: Number(t.confidence ?? 0.8),
        sensor_contribution: String(t.sensor_contribution ?? "BOTH"),
        predicted_trajectory_m: t.predicted_trajectory_m ?? null,
      }))
    : [];
  const uTracks: any[] =
    Array.isArray(uState?.tracks) && uState.tracks.length > 0
      ? uState.tracks
      : rawSensingTracks;
  const leadOrchTrk = uTracks[0] ?? null;

  const droneMunich = orchRaw.gt_pos ?? leadOrchTrk?.position_m ?? droneRaw.position ?? [14, 74, 10];
  const dronePos = munichToScene(droneMunich);
  const droneVelRaw = leadOrchTrk?.velocity_mps ?? droneRaw.velocity ?? [0.0, 0.0, 0.0];
  // Physical ENU velocity in m/s (scene axes use X, Z_up, Y with 0.65 world scale)
  const droneVelPhysicalMps: Vec3 = [
    Number(droneVelRaw[0] ?? 0),
    Number(droneVelRaw[1] ?? 0),
    Number(droneVelRaw[2] ?? 0),
  ];
  const droneVel: Vec3 = [
    droneVelPhysicalMps[0],
    droneVelPhysicalMps[2],
    droneVelPhysicalMps[1],
  ];
  const computedSpeed = Math.hypot(droneVelPhysicalMps[0], droneVelPhysicalMps[1], droneVelPhysicalMps[2]);
  const computedHeading =
    Math.hypot(droneVel[0], droneVel[2]) > 0.1
      ? Math.atan2(droneVel[2], droneVel[0])
      : Number(droneRaw.heading_rad ?? 0);

  const fusedRaw = rawSensingTracks[0] ?? null;
  const fusedMunich = leadOrchTrk?.position_m ?? fusedRaw?.position_m ?? droneMunich;
  const fusedPos = munichToScene(fusedMunich);

  const realUncertainty =
    leadOrchTrk?.position_uncertainty_m != null
      ? Number(leadOrchTrk.position_uncertainty_m)
      : null;

  const commAge = uState?.comm_age_s != null ? Number(uState.comm_age_s) : null;
  const sensAge = uState?.sensing_age_s != null ? Number(uState.sensing_age_s) : null;
  const isStale =
    !wsConnected ||
    (commAge !== null && (commAge > 1.0 || commAge < 0.0)) ||
    (sensAge !== null && (sensAge > 1.0 || sensAge < 0.0));

  const losAvailable = Boolean(uComm?.los_available ?? channelRaw.los_available ?? true);
  const snrDb = Number(uComm?.primary_snr_db ?? channelRaw.snr_proxy_db ?? ctrlRaw.measured_snr_db ?? 15.0);
  const backupSnr = uComm?.backup_snr_db ?? channelRaw.backup_best_beam_snr_db ?? null;
  const pathCount = orchRaw.available
    ? (losAvailable ? 2 : 1) + (uComm?.multipath_detected ? 1 : 0)
    : Number(channelRaw.path_count ?? (losAvailable ? 3 : 2));

  const trail: Vec3[] = historyRaw
    .slice(-50)
    .map((h) => munichToScene([h.drone_x ?? 0, h.drone_y ?? 60, h.drone_z ?? 8]));

  const predTrajScene: Vec3[] = [];
  if (leadOrchTrk?.predicted_trajectory_m) {
    for (const hKey of ["250", "500", "1000"]) {
      const pt = leadOrchTrk.predicted_trajectory_m[hKey];
      if (Array.isArray(pt) && pt.length >= 3) {
        predTrajScene.push(munichToScene(pt));
      }
    }
  } else {
    predTrajScene.push(
      munichToScene([
        Number(droneMunich[0] ?? 0) + droneVelPhysicalMps[0] * 0.5,
        Number(droneMunich[1] ?? 60) + droneVelPhysicalMps[1] * 0.5,
        Number(droneMunich[2] ?? 8) + droneVelPhysicalMps[2] * 0.5,
      ]),
      munichToScene([
        Number(droneMunich[0] ?? 0) + droneVelPhysicalMps[0] * 1.0,
        Number(droneMunich[1] ?? 60) + droneVelPhysicalMps[1] * 1.0,
        Number(droneMunich[2] ?? 8) + droneVelPhysicalMps[2] * 1.0,
      ])
    );
  }

  const servingGnbId = String(uComm?.current_serving_gnb ?? ctrlRaw.serving_gnb_id ?? "gNB_primary");
  const isRedirected = servingGnbId === "gNB_backup";
  const blockProbVal = Number(
    uAdv?.predicted_blockage_prob ??
      snapshot.twin?.predictions?.phase8_6_forecast?.blockage_prob ??
      snapshot.prediction?.los_to_nlos_prob ??
      snapshot.prediction?.blockage_prob ??
      0
  );
  const isDegrading = !losAvailable || blockProbVal >= 0.45;

  const signalPaths: SignalPath[] = [
    {
      id: "backend_primary_link",
      kind: losAvailable ? ("direct" as const) : ("obstructed" as const),
      fromId: "tx_primary",
      toId: "rx_primary",
      points: [txPos, dronePos],
      obstructionPoint: losAvailable
        ? undefined
        : ([
            (txPos[0] + dronePos[0]) * 0.5,
            (txPos[1] + dronePos[1]) * 0.5,
            (txPos[2] + dronePos[2]) * 0.5,
          ] as Vec3),
      strengthDbm: Number((-90 + snrDb).toFixed(1)),
      attenuationFactor: losAvailable ? (isRedirected ? 0.45 : 1.0) : 0.28,
      delayNs: Number(channelRaw.first_arrival_delay_ns ?? 160),
      label: losAvailable
        ? isDegrading
          ? "Primary Link (Degrading)"
          : "Primary Direct Signal (Sionna RT)"
        : "Primary Obstructed (NLoS)",
      degrading: isDegrading && !isRedirected,
    },
  ];

  const secondRxOn = config.enableSecondReceiver || Boolean(leadOrchTrk?.backup_sensor_active) || isRedirected;
  if (secondRxOn) {
    const bkLos = uAdv?.backup_los_prob != null ? uAdv.backup_los_prob >= 0.5 : Boolean(channelRaw.backup_los_available ?? true);
    signalPaths.push({
      id: "backend_backup_link",
      kind: bkLos ? ("direct" as const) : ("obstructed" as const),
      fromId: isRedirected ? "rx_secondary" : "tx_primary",
      toId: "rx_secondary",
      points: isRedirected ? [rx2Pos, dronePos] : [txPos, dronePos, rx2Pos],
      strengthDbm: Number((-90 + (backupSnr ?? 12)).toFixed(1)),
      attenuationFactor: bkLos ? (isRedirected ? 1.0 : 0.78) : 0.35,
      delayNs: 195,
      label: isRedirected ? "Redirected Backup Link (ACTIVE)" : "Backup Bistatic Path",
      redirected: isRedirected && bkLos,
    });
  }

  const twinRaw = (snapshot.twin ?? {}) as Record<string, any>;
  const twinInitialized = Boolean(twinRaw.session_id);
  const rawTwinRefs: any[] = Array.isArray(twinRaw.geometric_visibility?.reflection_candidates)
    ? twinRaw.geometric_visibility.reflection_candidates
    : [];
  const showRefl = config.showReflectionCandidates !== false;
  if (showRefl) {
    for (const cand of rawTwinRefs.slice(0, 3)) {
      const rPt = cand?.reflection_point_m;
      if (Array.isArray(rPt) && rPt.length >= 3) {
        const bouncePos = munichToScene(rPt);
        const srcPos = cand.tx_id === "gNB_backup" ? rx2Pos : txPos;
        signalPaths.push({
          id: `twin_ref_${cand.candidate_id}`,
          kind: "reflected",
          fromId: String(cand.tx_id ?? "tx_primary"),
          toId: String(cand.rx_id ?? "rx_primary"),
          points: [srcPos, bouncePos, dronePos],
          bouncePoint: bouncePos,
          strengthDbm: Number((-96 + snrDb).toFixed(1)),
          attenuationFactor: 0.65,
          delayNs: Number(160 + Number(cand.excess_delay_ns ?? 15)),
          label: `Geometric Reflection Estimate (${cand.facade_id ?? "facade"}, unverified)`,
          estimated: true,
        });
      }
    }
  }

  const twinActiveFaults: string[] = Array.isArray(twinRaw.fault_state?.active_faults)
    ? twinRaw.fault_state.active_faults.map((f: any) => String(f?.fault_id ?? f))
    : [];
  const twinVerRaw = twinRaw.verification_state ?? {};
  const twinVerStatus =
    twinVerRaw.active_job?.state ??
    twinVerRaw.latest_result?.status ??
    twinVerRaw.mode ??
    null;

  const confidence = Number(
    leadOrchTrk?.track_confidence ?? (losAvailable ? 0.91 : secondRxOn ? 0.78 : 0.45)
  );

  const latestDec: OrchestrationDecisionItem | null = orchRaw.latest_decision ?? null;
  const mergedDecs =
    latestDec && !recentDecisions.some((d) => d.decision_id === latestDec.decision_id)
      ? [...recentDecisions, latestDec].slice(-20)
      : recentDecisions;

  const orchestration: OrchestrationOverlay = {
    available: Boolean(orchRaw.available),
    executionMode: (orchRaw.execution_mode ?? "controlled_auto") as ExecutionMode,
    activeScenarioId: String(orchRaw.active_scenario_id ?? ""),
    availableScenarios: Array.isArray(orchRaw.available_scenarios) ? orchRaw.available_scenarios : [],
    advisoryState: uAdv?.advisory_state ?? null,
    predictedBlockageProb: uAdv?.predicted_blockage_prob ?? null,
    estimatedTimeToBlockageS: uAdv?.estimated_time_to_blockage_s ?? null,
    handoverRecommended: uAdv?.handover_recommended ?? null,
    selectedAction: latestDec?.selected_action ?? String(ctrlRaw.last_action ?? "MAINTAIN"),
    executionStatus: latestDec?.execution_status ?? null,
    servingGnb: uComm?.current_serving_gnb ?? ctrlRaw.serving_gnb_id ?? null,
    servingBeamIdx: uComm?.current_beam_idx ?? ctrlRaw.serving_beam_idx ?? null,
    beamSnrsServing: Array.isArray(orchRaw.beam_snrs_serving) ? orchRaw.beam_snrs_serving : [],
    adaptiveMarginDb: latestDec?.state_summary?.adaptive_margin_offset_db ?? null,
    sensingCadence: uState?.sensing_state?.cadence_mode ?? "NOMINAL_4HZ",
    tracks: uTracks,
    recentDecisions: mergedDecs,
  };

  const twinPred = twinRaw.predictions?.phase8_6_forecast ?? null;
  const predRaw = twinPred ?? snapshot.prediction ?? {};
  const recRaw = twinRaw.decisions?.recovery_decision ?? snapshot.decisions?.recovery_decision ?? null;
  const verRaw = twinRaw.decisions?.counterfactual_verification ?? snapshot.decisions?.counterfactual_verification ?? null;
  const agentRaw = snapshot.agents ?? null;
  const supRaw = agentRaw?.supervisory_decision ?? agentRaw;
  const multiRaw = snapshot.multi_network ?? null;
  const simRaw = snapshot.simulation ?? {};

  const phase86Forecast =
    predRaw &&
    (predRaw.blockage_prob != null ||
      predRaw.los_to_nlos_prob != null ||
      predRaw.blockage_probability != null ||
      predRaw.blockage_prob_1s != null)
      ? {
          blockageProb: Number(
            predRaw.blockage_prob ??
              predRaw.los_to_nlos_prob ??
              predRaw.blockage_prob_1s ??
              predRaw.blockage_probability ??
              0
          ),
          degradationProb: Number(predRaw.degradation_prob ?? predRaw.degradation_prob_1s ?? 0),
          outageProb: Number(predRaw.outage_prob ?? predRaw.outage_prob_1s ?? predRaw.outage_probability ?? 0),
          predictedSnrDb:
            predRaw.predicted_snr_db != null
              ? Number(predRaw.predicted_snr_db)
              : predRaw.predicted_snr_db_1s != null
                ? Number(predRaw.predicted_snr_db_1s)
                : null,
          predictedLinkQuality: Number(predRaw.predicted_link_quality ?? 0),
          confidence: Number(predRaw.confidence ?? uAdv?.confidence ?? 0.75),
          provenance: String(predRaw.provenance ?? (twinPred ? "phase8_6_causal_ml" : "causal_ml_forecast")),
        }
      : undefined;

  const recoveryDecision = recRaw
    ? {
        state: String(recRaw.state ?? "NOMINAL"),
        proposedAction: String(recRaw.proposed_action ?? "MAINTAIN"),
        selectedAction: String(recRaw.selected_action ?? "MAINTAIN"),
        safetyApproved: Boolean(recRaw.safety_approved ?? true),
        rolledBack: Boolean(recRaw.rolled_back ?? false),
        rationale: Array.isArray(recRaw.rationale) ? recRaw.rationale.map(String) : [],
        rejections: Array.isArray(recRaw.rejections) ? recRaw.rejections : [],
        verification: verRaw
          ? {
              outcome_label: String(verRaw.outcome_label ?? "PENDING"),
              failure_attribution: String(verRaw.failure_attribution ?? "NONE"),
              counterfactual_gain_db:
                verRaw.counterfactual_gain_db != null
                  ? Number(verRaw.counterfactual_gain_db)
                  : null,
              snr_change_db: verRaw.snr_change_db != null ? Number(verRaw.snr_change_db) : null,
              actual_snr_db: verRaw.actual_snr_db != null ? Number(verRaw.actual_snr_db) : null,
              counterfactual_snr_db:
                verRaw.counterfactual_snr_db != null ? Number(verRaw.counterfactual_snr_db) : null,
              helped: Boolean(verRaw.helped ?? false),
            }
          : null,
      }
    : undefined;

  const agentReport = supRaw
    ? {
        alertLevel: String(supRaw.alert_level ?? "LOW"),
        approvedAction: String(supRaw.approved_action ?? "MONITOR"),
        policyApproved: Boolean(supRaw.policy_approved ?? true),
        escalationRequired: Boolean(supRaw.escalation_required ?? false),
        escalationReason: supRaw.escalation_reason ?? null,
        llmInCriticalLoop: Boolean(supRaw.llm_in_critical_loop ?? false),
        unifiedNarrative: String(supRaw.unified_narrative ?? agentRaw?.supervisory_summary?.unified_narrative ?? ""),
        auditTrace: Array.isArray(supRaw.audit_trace) ? supRaw.audit_trace : [],
      }
    : undefined;

  const multiNetwork =
    multiRaw && Array.isArray(multiRaw.gnbs)
      ? {
          available: true,
          sequenceId: Number(multiRaw.sequence_id ?? 0),
          simulationTimeS: Number(multiRaw.simulation_time_s ?? 0),
          gnbs: multiRaw.gnbs.map((g: any) => ({
            gnb_id: String(g.gnb_id),
            position: munichToScene(g.position ?? [0, 0, 25]),
            health: String(g.health ?? "ONLINE"),
            available: Boolean(g.available ?? true),
            is_primary: Boolean(g.is_primary ?? false),
            max_drones: Number(g.max_drones ?? 2),
          })),
          drones: Array.isArray(multiRaw.resource_assignments)
            ? multiRaw.resource_assignments.map((a: any) => {
                const gt = (multiRaw.ground_truth_entities ?? []).find(
                  (e: any) => e.entity_id === a.entity_id
                );
                const rawPos = gt?.position ?? gt?.pos_m;
                const posM: [number, number, number] = Array.isArray(rawPos)
                  ? [Number(rawPos[0]), Number(rawPos[1]), Number(rawPos[2])]
                  : [0, 50, 18];
                return {
                  entity_id: String(a.entity_id),
                  position: munichToScene(posM),
                  munichPositionM: posM,
                  velocityMps: Number(gt?.speed_mps ?? 0),
                  servingGnbId: String(a.serving_gnb_id ?? "gNB_primary"),
                  beamIdx: Number(a.allocated_beam_idx ?? a.beam_idx ?? 0),
                  beamLabel: String(a.allocated_beam_label ?? a.beam_label ?? "B0"),
                  geomLos: Boolean(a.geom_los ?? true),
                  estimatedMarginDb: Number(a.estimated_link_margin_db ?? a.estimated_margin_db ?? 0),
                  sensingCadence: String(a.sensing_cadence ?? "NOMINAL_4HZ"),
                  priority: String(a.priority ?? "NOMINAL"),
                  congestionOffloaded: Boolean(a.congestion_offloaded ?? false),
                };
              })
            : [],
          rawObsCount: Array.isArray(multiRaw.raw_sensor_observations)
            ? multiRaw.raw_sensor_observations.length
            : 0,
          suppressedCount: Number(multiRaw.metrics?.suppressed_ghost_or_dup_count ?? 0),
          coordinatedMeanMarginDb: Number(multiRaw.metrics?.coordinated_mean_margin_db ?? 0),
          baselineMeanMarginDb: Number(multiRaw.metrics?.baseline_mean_margin_db ?? 0),
        }
      : undefined;

  const channelMetrics = {
    snrProxyDb: channelRaw.snr_proxy_db != null ? Number(channelRaw.snr_proxy_db) : snrDb,
    rmsDelaySpreadNs:
      channelRaw.rms_delay_spread_ns != null ? Number(channelRaw.rms_delay_spread_ns) : null,
    dopplerHz: channelRaw.doppler_hz != null ? Number(channelRaw.doppler_hz) : null,
    pathCount,
    diffractionCount: Number(channelRaw.diffraction_count ?? 0),
    losAvailable,
    backupSnrDb: uComm?.backup_snr_db != null ? Number(uComm.backup_snr_db) : null,
    backupLosAvailable:
      uComm?.backup_los_available != null ? Boolean(uComm.backup_los_available) : null,
    provenance: String(channelRaw.provenance ?? "observed_rf"),
  };

  const simulationControl = {
    running: Boolean(simRaw.running ?? false),
    mode: String(simRaw.mode ?? "DYNAMIC_TWIN"),
    dataSourceLabel: String(simRaw.data_source_label ?? "BACKEND"),
    activeTrajectoryId: String(simRaw.active_trajectory_id ?? ""),
    scenarioId: String(simRaw.scenario_id ?? ""),
    currentStepIndex: Number(simRaw.current_step_index ?? 0),
    totalSteps: Number(simRaw.total_steps ?? 0),
    playbackIntervalS: Number(simRaw.playback_interval_s ?? 0.25),
  };

  return {
    simTimeS: Number(uState?.timestamp_s ?? snapshot.simulation?.timestamp_s ?? 0),
    stepCount: Number(orchRaw.step_index ?? snapshot.simulation?.current_step_index ?? 0),
    transmitter: { id: "tx_primary", label: "gNB_primary TX", position: txPos },
    receivers: [
      { id: "rx_primary", label: "gNB_primary Mono", position: rx1Pos, active: true },
      { id: "rx_secondary", label: "gNB_backup Bi", position: rx2Pos, active: secondRxOn },
    ],
    buildings,
    drone: {
      position: dronePos,
      velocity: droneVel,
      headingRad: computedHeading,
      trail,
      predictedTrajectory: predTrajScene,
    },
    signalPaths,
    sensorObservations: [
      {
        sensorId: "rx_primary",
        sensorLabel: "gNB_primary",
        position: rx1Pos,
        estimatedTargetPos: fusedPos,
        uncertaintyRadiusM: realUncertainty ?? (losAvailable ? 1.5 : 4.2),
        losToTarget: losAvailable,
        snrDb,
        status: losAvailable ? "LOCKED" : "SHADOWED",
      },
    ],
    fusedEstimate: {
      position: fusedPos,
      uncertaintyRadiusM: realUncertainty ?? (secondRxOn ? 1.4 : 2.8),
      confidence,
      trail,
    },
    telemetry: {
      sourceLabel: "BACKEND SIMULATED",
      signalStrengthDbm: Number((-90 + snrDb).toFixed(1)),
      snrDb: Number(snrDb.toFixed(1)),
      activePathCount: pathCount,
      directPathCount: losAvailable ? 1 : 0,
      reflectedPathCount: Math.max(0, pathCount - (losAvailable ? 1 : 0)),
      obstructedPathCount: losAvailable ? 0 : 1,
      objectPosition: dronePos,
      estimatedPosition: fusedPos,
      munichPositionM: [
        Number(fusedMunich[0] ?? 0),
        Number(fusedMunich[1] ?? 0),
        Number(fusedMunich[2] ?? 0),
      ],
      estimatedVelocityMps: Number((leadOrchTrk ? computedSpeed : Number(droneRaw.speed_mps ?? computedSpeed)).toFixed(2)),
      velocityVec: droneVel,
      trackingConfidencePct: Math.round(confidence * 100),
      trackingStatus: isStale
        ? "REACQUIRING"
        : leadOrchTrk?.status === "LOST"
          ? "REACQUIRING"
          : confidence >= 0.72
            ? "OBJECT TRACKED"
            : "UNCERTAIN ESTIMATE",
      activeSensors: secondRxOn ? 2 : 1,
      positionErrorM: realUncertainty,
      stale: isStale,
    },
    orchestration,
    twinSession: {
      initialized: twinInitialized,
      sessionId: twinRaw.session_id ?? null,
      sequenceId: twinRaw.sequence_id != null ? Number(twinRaw.sequence_id) : null,
      mode: String(twinRaw.mode ?? "LEGACY_REPLAY"),
      lifecycleState: String(twinRaw.lifecycle_state ?? "NOT_STARTED"),
      environmentVersion: twinRaw.environment_version,
      activeFaults: twinActiveFaults,
      reflectionCandidateCount: rawTwinRefs.length,
      verificationStatus: twinVerStatus ? String(twinVerStatus) : null,
      verificationResultAgeS:
        twinVerRaw.result_age_sim_s != null ? Number(twinVerRaw.result_age_sim_s) : null,
      deltaByteSize: twinRaw.delta_byte_size != null ? Number(twinRaw.delta_byte_size) : null,
    },
    phase86Forecast,
    recoveryDecision,
    agentReport,
    multiNetwork,
    channelMetrics,
    simulationControl,
  };
}
