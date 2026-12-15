export type Vec3 = [number, number, number];

export type ViewMode = "3d" | "2d";

export type ParticleTier = "full" | "balanced" | "reduced";

export type ExecutionMode = "dry_run" | "advisory_only" | "controlled_auto";

export type CameraMode =
  | "orbit"
  | "first_person"
  | "free"
  | "top"
  | "side"
  | "follow"
  | "gnb_follow";

export interface CameraSettings {
  mode: CameraMode;
  moveSensitivity: number; // 0.4 .. 2.2
  zoomSpeed: number; // 0.4 .. 2.2
  resetNonce: number;
  followEntityId?: string;
  followGnbId?: string;
}

export interface SavedCameraPose {
  mode: CameraMode;
  position: Vec3;
  target: Vec3;
  yaw: number;
  pitch: number;
}

export type ConceptId =
  | "direct"
  | "reflected"
  | "obstruction"
  | "tracking"
  | "fusion";

export type StoryStepId = 1 | 2 | 3 | 4 | 5 | 6;

export interface BuildingObstacle {
  id: string;
  label: string;
  center: Vec3; // [x, y_base + height/2, z]
  size: Vec3; // [width_x, height_y, depth_z]
  footprint: [number, number][]; // 2D [x, z] polygon corners
  height: number;
}

export interface SignalPath {
  id: string;
  kind: "direct" | "reflected" | "obstructed" | "sensing_echo";
  fromId: string;
  toId: string;
  points: Vec3[]; // 2 points for direct/obstructed, 3+ points for reflected
  bouncePoint?: Vec3;
  obstructionPoint?: Vec3;
  obstructionBuildingId?: string;
  strengthDbm: number;
  attenuationFactor: number; // 0..1
  delayNs: number;
  label: string;
  estimated?: boolean;
  redirected?: boolean;
  degrading?: boolean;
}

export interface SensorObservation {
  sensorId: string;
  sensorLabel: string;
  position: Vec3;
  estimatedTargetPos: Vec3;
  uncertaintyRadiusM: number;
  losToTarget: boolean;
  snrDb: number;
  status: "LOCKED" | "DEGRADED" | "SHADOWED";
}

export interface SimulationConfig {
  playing: boolean;
  speed: 0.5 | 1 | 2;
  viewMode: ViewMode;
  camera: CameraSettings;
  showSignalPaths: boolean;
  showObstacles: boolean;
  enableSecondReceiver: boolean;
  showTrajectory: boolean;
  selectedConcept: ConceptId | null;
  storyStep: StoryStepId | null;
  dataSource: "demo" | "backend";
  particleTier?: ParticleTier;
  showGeometricVisibility?: boolean;
  showReflectionCandidates?: boolean;
}

export interface OrchestrationTrackItem {
  track_id: string;
  status: string;
  position_m: number[];
  velocity_mps: number[];
  position_uncertainty_m: number;
  track_confidence: number;
  sensor_contribution: string;
  predicted_trajectory_m?: Record<string, number[]> | null;
}

export interface OrchestrationDecisionItem {
  decision_id: string;
  timestamp_s: number;
  selected_action: string;
  target_gnb_id?: string | null;
  target_beam_idx?: number | null;
  execution_status: string;
  decision_latency_ms: number;
  recommended_sensing_cadence: string;
  rationale_bullets: string[];
  rejected_alternatives: Array<{ action: string; reason: string }>;
  state_summary?: {
    adaptive_margin_offset_db?: number | null;
  };
  post_action_verification?: {
    delta_snr_db?: number | null;
    outcome_label: string;
    adaptation_applied?: string | null;
  } | null;
}

export interface OrchestrationOverlay {
  available: boolean;
  executionMode: ExecutionMode;
  activeScenarioId: string;
  availableScenarios: string[];
  advisoryState: "NORMAL" | "CAUTION" | "CRITICAL" | null;
  predictedBlockageProb: number | null;
  estimatedTimeToBlockageS: number | null;
  handoverRecommended: boolean | null;
  selectedAction: string;
  executionStatus?: string | null;
  servingGnb: string | null;
  servingBeamIdx: number | null;
  beamSnrsServing: number[];
  adaptiveMarginDb: number | null;
  sensingCadence: string;
  tracks: OrchestrationTrackItem[];
  recentDecisions: OrchestrationDecisionItem[];
}

export interface SimulationTelemetry {
  sourceLabel: "SIMULATED" | "BACKEND SIMULATED";
  signalStrengthDbm: number;
  snrDb: number;
  activePathCount: number;
  directPathCount: number;
  reflectedPathCount: number;
  obstructedPathCount: number;
  objectPosition: Vec3;
  estimatedPosition: Vec3;
  munichPositionM?: Vec3;
  estimatedVelocityMps: number;
  velocityVec: Vec3;
  trackingConfidencePct: number;
  trackingStatus: "OBJECT TRACKED" | "UNCERTAIN ESTIMATE" | "REACQUIRING";
  activeSensors: number;
  positionErrorM: number | null;
  stale?: boolean;
}

export interface SimulationState {
  simTimeS: number;
  stepCount: number;
  transmitter: {
    id: string;
    label: string;
    position: Vec3;
  };
  receivers: Array<{
    id: string;
    label: string;
    position: Vec3;
    active: boolean;
  }>;
  buildings: BuildingObstacle[];
  drone: {
    position: Vec3;
    velocity: Vec3;
    headingRad: number;
    trail: Vec3[];
    predictedTrajectory: Vec3[];
  };
  signalPaths: SignalPath[];
  sensorObservations: SensorObservation[];
  fusedEstimate: {
    position: Vec3;
    uncertaintyRadiusM: number;
    confidence: number; // 0..1
    trail: Vec3[];
  };
  telemetry: SimulationTelemetry;
  orchestration?: OrchestrationOverlay;
  twinSession?: {
    initialized: boolean;
    sessionId: string | null;
    sequenceId: number | null;
    mode: string;
    lifecycleState: string;
    environmentVersion?: string;
    activeFaults: string[];
    reflectionCandidateCount: number;
    verificationStatus: string | null;
    verificationResultAgeS: number | null;
    deltaByteSize?: number | null;
  };
  phase86Forecast?: {
    blockageProb: number;
    degradationProb: number;
    outageProb: number;
    predictedSnrDb: number | null;
    predictedLinkQuality: number;
    confidence: number;
    provenance: string;
  };
  recoveryDecision?: {
    state: string;
    proposedAction: string;
    selectedAction: string;
    safetyApproved: boolean;
    rolledBack: boolean;
    rationale: string[];
    rejections: Array<{ action: string; gate: string; reason: string }>;
    verification?: {
      outcome_label: string;
      failure_attribution: string;
      counterfactual_gain_db?: number | null;
      snr_change_db?: number | null;
      actual_snr_db?: number | null;
      counterfactual_snr_db?: number | null;
      helped?: boolean;
    } | null;
  };
  agentReport?: {
    alertLevel: string;
    approvedAction: string;
    policyApproved: boolean;
    escalationRequired: boolean;
    escalationReason?: string | null;
    llmInCriticalLoop: boolean;
    unifiedNarrative: string;
    auditTrace: Array<{
      level: number;
      agent: string;
      status: string;
      action: string;
      conf?: number;
    }>;
  };
  multiNetwork?: {
    available: boolean;
    sequenceId: number;
    simulationTimeS: number;
    gnbs: Array<{
      gnb_id: string;
      position: Vec3;
      health: string;
      available: boolean;
      is_primary: boolean;
      max_drones: number;
    }>;
    drones: Array<{
      entity_id: string;
      position: Vec3;
      munichPositionM: Vec3;
      velocityMps: number;
      servingGnbId: string;
      beamIdx: number;
      beamLabel: string;
      geomLos: boolean;
      estimatedMarginDb: number;
      sensingCadence: string;
      priority: string;
      congestionOffloaded: boolean;
    }>;
    rawObsCount: number;
    suppressedCount: number;
    coordinatedMeanMarginDb: number;
    baselineMeanMarginDb: number;
  };
  channelMetrics?: {
    snrProxyDb: number | null;
    rmsDelaySpreadNs: number | null;
    dopplerHz: number | null;
    pathCount: number;
    diffractionCount: number;
    losAvailable: boolean;
    backupSnrDb: number | null;
    backupLosAvailable: boolean | null;
    provenance: string;
  };
  simulationControl?: {
    running: boolean;
    mode: string;
    dataSourceLabel: string;
    activeTrajectoryId: string;
    scenarioId: string;
    currentStepIndex: number;
    totalSteps: number;
    playbackIntervalS: number;
  };
}
