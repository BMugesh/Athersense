export type PrimaryRoute =
  | "/"
  | "/uav"
  | "/indoor"
  | "/how-it-works"
  | "/research"
  | "/about";

export type WorkspaceDataMode =
  | "LIVE_MULTI"
  | "LIVE_TWIN"
  | "RECORDED_REPLAY"
  | "GUIDED_DEMO";

export type SessionLifecycleUiState =
  | "NOT_CREATED"
  | "INITIALIZED"
  | "RUNNING"
  | "PAUSED"
  | "STOPPED"
  | "FAILED"
  | "CONNECTING"
  | "RECONNECTING";

export type WsConnectionState =
  | "DISCONNECTED"
  | "CONNECTING"
  | "CONNECTED"
  | "RECONNECTING";

export interface HealthResponse {
  status: string;
  service: string;
  version: string;
  dataset_loaded: boolean;
  models_loaded: boolean;
  controller_report_loaded: boolean;
}

export interface BuildingFootprint {
  id: string;
  base_name?: string;
  min_x: number;
  min_y: number;
  max_x: number;
  max_y: number;
  min_z?: number;
  max_z?: number;
  height_m: number;
  polygon?: Array<[number, number]>;
}

export interface MapGnbInfo {
  gnb_id: string;
  position: [number, number, number];
  look_at?: [number, number, number];
  tx_power_dbm?: number;
  is_primary?: boolean;
}

export interface MapGeometryResponse {
  x_bounds?: [number, number];
  y_bounds?: [number, number];
  building_count?: number;
  buildings: BuildingFootprint[];
  gnbs: MapGnbInfo[];
}

export interface SimulationStatusResponse {
  running: boolean;
  mode: string;
  is_live_simulation: boolean;
  data_source_label: string;
  active_trajectory_id: string;
  scenario_id: string;
  current_step_index: number;
  total_steps: number;
  timestamp_s: number;
  playback_interval_s: number;
  job_status: string;
  job_error?: string | null;
}

export interface DroneStateResponse {
  trajectory_id: string;
  scenario_id: string;
  timestamp_s: number;
  position: [number, number, number];
  velocity: [number, number, number];
  speed_mps: number;
  heading_rad: number;
  distance_to_primary_gnb_m: number;
  distance_to_backup_gnb_m?: number | null;
  flight_phase: string;
}

export interface ChannelMeasurementResponse {
  timestamp_s: number;
  los_available: boolean;
  multipath_detected: boolean;
  path_count: number;
  diffraction_path_count: number;
  first_arrival_delay_ns?: number | null;
  strongest_path_amplitude?: number | null;
  total_path_power_statistic?: number | null;
  rms_delay_spread_ns?: number | null;
  mean_excess_delay_ns?: number | null;
  doppler_hz?: number | null;
  doppler_spread_hz?: number | null;
  snr_proxy_db?: number | null;
  link_quality_proxy: number;
  channel_variation?: number | null;
  data_validity: string;
  degradation_label: number;
  outage_label: number;
  backup_los_available?: boolean | null;
  backup_snr_proxy_db?: number | null;
}

export interface ChannelHistoryPoint {
  step: number;
  timestamp_s: number;
  drone_x: number;
  drone_y: number;
  drone_z: number;
  los_available: boolean;
  path_count: number;
  strongest_path_amplitude?: number | null;
  rms_delay_spread_ns?: number | null;
  doppler_hz?: number | null;
  snr_proxy_db?: number | null;
  link_quality_proxy: number;
  degradation_prob: number;
  outage_prob: number;
  predictive_snr_db?: number | null;
  reactive_snr_db?: number | null;
  no_intervention_snr_db?: number | null;
}

export interface PredictionResponse {
  timestamp_s: number;
  horizon_ms: number;
  model_name: string;
  model_version: string;
  degradation_prob: number;
  outage_prob: number;
  los_to_nlos_prob: number;
  predicted_link_quality: number;
  predicted_snr_db?: number | null;
  confidence: number;
  top_contributing_features: Array<{ feature: string; value: unknown }>;
}

export interface ControllerBeamInfo {
  beam_id: number;
  label: string;
  azimuth_deg: number;
  elevation_deg: number;
  snr_db: number;
  is_serving: boolean;
}

export interface ControllerStatusResponse {
  policy_mode: string;
  serving_gnb_id: string;
  serving_gnb_idx: number;
  serving_beam_idx: number;
  serving_beam_label: string;
  measured_snr_db: number;
  beam_switch_count: number;
  gnb_switch_count: number;
  in_recovery_mode: boolean;
  last_action: string;
  last_reason: string;
  reactive_counterpart_action: string;
  reactive_counterpart_snr_db: number;
  available_beams: ControllerBeamInfo[];
}

export interface SensingTrack {
  track_id: string;
  status: string;
  pos: [number, number, number];
  vel: [number, number, number];
  pos_std_m: number;
  confidence: number;
  sensor_contribution: string;
  predicted_trajectory_m?: Record<string, [number, number, number]>;
}

export interface SensingStatusResponse {
  available: boolean;
  active_demo_id: string;
  available_demos: string[];
  step_index: number;
  num_frames: number;
  timestamp_s?: number;
  tx_gnb: [number, number, number];
  backup_gnb: [number, number, number];
  gt_targets: Array<Record<string, unknown>>;
  mono_detections: Array<Record<string, unknown>>;
  bi_detections: Array<Record<string, unknown>>;
  fused_tracks: SensingTrack[];
  advisory: Record<string, unknown> | null;
}

export interface MultiNetworkGnb {
  gnb_id: string;
  position: [number, number, number];
  look_at?: [number, number, number];
  tx_power_dbm?: number;
  coverage_radius_m?: number;
  is_primary?: boolean;
  max_drones: number;
  health: "ONLINE" | "DEGRADED" | "OUTAGE" | string;
  available: boolean;
}

export interface CooperativeFusedTrack {
  track_id: string;
  lifecycle_state: "TENTATIVE" | "CONFIRMED" | "COASTING" | "STALE" | "EXPIRED" | string;
  estimated_position_m: [number, number, number];
  estimated_velocity_mps?: [number, number, number] | null;
  position_std_m?: number;
  pos_std_m?: number;
  confidence: number;
  associated_uav_label?: string | null;
  source_uav_ids?: string[];
  valid: boolean;
  sensor_contributions?: string[];
  predicted_trajectory_m?: Record<string, [number, number, number]>;
}

export interface CooperativeAllocationAction {
  uav_id: string;
  track_id?: string | null;
  lifecycle_state: string;
  serving_gnb_id: string;
  serving_beam_idx: number;
  proposed_action: string;
  approved_action: string;
  safety_approved: boolean;
  safety_rejections: string[];
  estimated_snr_db?: number | null;
  predicted_snr_1s_db?: number | null;
  predicted_blockage_prob?: number | null;
  predicted_degradation_prob?: number | null;
  prediction_valid: boolean;
  prediction_confidence: number;
  utility_score: number;
  priority_weight: number;
  action_applied: boolean;
  degraded_reason?: string | null;
  separation_safe?: boolean;
  min_peer_effective_sep_m?: number | null;
  provenance: string;
}

export interface CounterfactualResult {
  action_id: string;
  action_type: string;
  issued_at_s: number;
  verified_at_s: number;
  expected_snr_db: number | null;
  actual_snr_db: number | null;
  counterfactual_snr_db: number | null;
  pre_action_snr_db: number | null;
  snr_change_db: number | null;
  counterfactual_gain_db: number | null;
  environmental_shift_db: number | null;
  helped: boolean;
  outcome_label: string;
  failure_attribution: string;
  summary: string;
}

export interface ObjectiveBreakdown {
  total_objective?: number;
  fleet_link_utility?: number;
  worst_case_link_utility?: number;
  jains_fairness_index?: number;
  capacity_violations?: number;
}

export interface MultiNetworkOptimizationRecord {
  cycle_id?: string;
  decision_id?: string;
  timestamp_s?: number;
  policy_mode?: string;
  solver_method?: string;
  solver_status?: string;
  objective_before?: ObjectiveBreakdown | number;
  objective_after?: ObjectiveBreakdown | number;
  objective_improvement?: number;
  jains_fairness?: number;
  retained_current_plan?: boolean;
  per_uav_explanations?: Array<{
    uav_id: string;
    selected_gnb_id?: string;
    reason?: string;
    rationale?: string;
  }>;
  rejection_notes?: string[];
  reason_summary?: string;
}

export interface MultiNetworkSnapshot {
  sequence_id: number;
  simulation_time_s: number;
  coord_frame: string;
  environment_version: string;
  scenario_id?: string;
  dynamic_obstacles?: Array<{
    obstacle_id: string;
    min_xyz: [number, number, number];
    max_xyz: [number, number, number];
  }>;
  user_obstacles?: Array<{
    obstacle_id: string;
    center_m: [number, number, number];
    half_extents_m: [number, number, number];
  }>;
  gnbs: MultiNetworkGnb[];
  ground_truth_entities: Array<{
    entity_id: string;
    position: [number, number, number];
    velocity: [number, number, number];
    speed_mps: number;
    heading_rad: number;
    motion_mode?: string;
    target_waypoint?: [number, number, number] | null;
  }>;
  visibility_matrix: Record<
    string,
    Record<
      string,
      {
        status: "LOS" | "NLOS" | string;
        distance_m: number;
        obstructing_building_id?: string | null;
      }
    >
  >;
  raw_sensor_observations: Array<Record<string, unknown>>;
  uav_onboard_observations: Array<Record<string, unknown>>;
  suppressed_observation_ids: string[];
  fused_tracks: Array<Record<string, unknown>>;
  cooperative_fused_tracks: CooperativeFusedTrack[];
  cooperative_track_counts: Record<string, number>;
  cooperative_decision: {
    timestamp_s: number;
    policy_mode: string;
    actions: CooperativeAllocationAction[];
    gnb_loads: Record<string, number>;
    resource_conflicts_resolved: number;
    separation_warnings: Array<Record<string, unknown>>;
    degraded_uavs: string[];
    counterfactual_results: CounterfactualResult[];
    fusion_latency_ms: number;
    allocation_latency_ms: number;
    committed_to_simulation: boolean;
  };
  phase9_3_optimization?: MultiNetworkOptimizationRecord | null;
  phase9_3_commit_status?: string;
  phase9_3_1_telemetry?: Record<string, unknown> | null;
  phase9_3_2_telemetry?: Record<string, unknown> | null;
  evaluation_metrics?: {
    tracking_pos_rmse_m?: number;
    tracking_vel_rmse_mps?: number;
    track_availability?: number;
    true_mean_snr_db?: number;
    true_min_snr_db?: number;
    jains_fairness?: number;
    capacity_violations?: number;
  };
  ground_truth_isolated?: boolean;
  resource_assignments: Array<{
    entity_id: string;
    serving_gnb_id: string;
    allocated_beam_idx: number;
    allocated_beam_label: string;
    geom_los: boolean;
    estimated_link_margin_db: number;
    sensing_cadence: string;
    priority: string;
    congestion_offloaded: boolean;
  }>;
  baseline_assignments: Array<Record<string, unknown>>;
  metrics: {
    drone_count: number;
    active_gnb_count: number;
    raw_obs_count: number;
    fused_track_count: number;
    suppressed_ghost_or_dup_count: number;
    coordinated_mean_margin_db: number;
    baseline_mean_margin_db: number;
    coordinated_max_gnb_load: number;
    baseline_max_gnb_load: number;
    congestion_offload_count: number;
    tick_latency_ms: number;
  };
}

export interface TwinSessionSummary {
  initialized?: boolean;
  session_id: string | null;
  sequence_id: number | null;
  simulation_time_s?: number;
  lifecycle_state: string;
  mode: string;
  environment_version?: string;
  source_record_mapping?: Record<string, unknown>;
  entity_states?: Array<{
    entity_id: string;
    position: [number, number, number];
    velocity: [number, number, number];
    speed_mps: number;
    heading_rad: number;
    motion_mode?: string;
    target_waypoint?: [number, number, number] | null;
    paused?: boolean;
    stopped?: boolean;
  }>;
  geometric_visibility?: {
    geometry_version?: string;
    per_entity?: Record<
      string,
      Record<
        string,
        {
          status: string;
          path_distance_m?: number;
          obstructing_building_id?: string | null;
          distance_to_obstruction_m?: number | null;
        }
      >
    >;
    reflection_candidates?: Array<{
      candidate_id: string;
      tx_id: string;
      rx_id: string;
      facade_id?: string;
      reflection_point_m?: [number, number, number];
      excess_delay_ns?: number;
      valid: boolean;
    }>;
  };
  link_states?: Record<string, unknown>;
  sensing_state?: Record<string, unknown>;
  fused_tracks?: Array<Record<string, unknown>>;
  predictions?: {
    advisory?: Record<string, unknown> | null;
    channel_forecast?: Record<string, unknown> | null;
    phase8_6_forecast?: {
      valid?: boolean;
      invalid_reason?: string | null;
      blockage_prob?: number | null;
      degradation_prob?: number | null;
      outage_prob?: number | null;
      predicted_snr_db?: number | null;
      predicted_link_quality?: number | null;
      confidence?: number | null;
      blockage_threshold?: number | null;
      horizon_s?: number | null;
      prediction_timestamp_s?: number | null;
      provenance?: string;
      model_identity?: string;
      model_name?: string;
    } | null;
    feature_meta?: Record<string, unknown>;
    geometric_estimate?: Record<string, unknown>;
  };
  decisions?: {
    execution_mode?: string;
    selected_action?: string | null;
    executed?: boolean;
    rejected_unsafe_count?: number;
    decision_record?: Record<string, unknown> | null;
    recovery_decision?: {
      state?: string;
      recovery_state?: string;
      proposed_action?: string;
      selected_action?: string;
      serving_gnb_before?: string;
      serving_gnb_after?: string;
      safety_approved?: boolean;
      executed?: boolean;
      rolled_back?: boolean;
      rationale?: string[];
      rejections?: Array<Record<string, unknown>>;
      latency_ms?: number;
    } | null;
    counterfactual_verification?: CounterfactualResult | null;
  };
  fault_state?: {
    active_faults?: Array<Record<string, unknown>>;
  };
  verification_state?: {
    mode?: string;
    active_job?: Record<string, unknown> | null;
    latest_result?: Record<string, unknown> | null;
    result_age_sim_s?: number | null;
  };
  event_history?: Array<{
    sequence_id: number;
    simulation_time_s: number;
    event_type: string;
    severity?: string;
    source?: string;
    message: string;
  }>;
}

export interface FullSnapshotResponse {
  sequence_id: number;
  boot_epoch: string;
  coord_frame: string;
  server_timestamp_s: number;
  simulation: SimulationStatusResponse;
  drone: DroneStateResponse | Record<string, never>;
  channel: ChannelMeasurementResponse | Record<string, never>;
  history: ChannelHistoryPoint[];
  prediction: PredictionResponse | Record<string, never>;
  controller: ControllerStatusResponse | Record<string, never>;
  decisions: Array<Record<string, unknown>>;
  events: Array<{
    timestamp_s: number;
    severity: string;
    event_type: string;
    message: string;
  }>;
  agents: Record<string, unknown>;
  sensing: SensingStatusResponse;
  orchestration: Record<string, unknown>;
  twin: TwinSessionSummary;
  multi_network: MultiNetworkSnapshot;
}

export interface MultiScenarioPreset {
  scenario_id: string;
  name: string;
  category: string;
  description: string;
  default_fleet_size: number;
  gnb_count: number;
}

export interface Phase94TimelineFrame {
  tick: number;
  timestamp_s: number;
  act_number: number;
  act_name: string;
  environment: {
    dynamic_obstacles: Record<string, [[number, number, number], [number, number, number]]>;
    gnb_health: Record<string, string>;
    sensor_dropout_uavs: string[];
  };
  operational_estimated_state: {
    ground_truth_used_operationally: boolean;
    track_count: number;
    confirmed_tracks: number;
    gnb_loads: Record<string, number>;
    objective_before: number;
    objective_after: number;
    actions: CooperativeAllocationAction[];
    counterfactual_results: CounterfactualResult[];
  };
  isolated_evaluation_truth: {
    provenance: string;
    true_uav_snrs_db: Record<string, number>;
    true_mean_snr_db: number;
    true_min_snr_db: number;
    tracking_pos_rmse_m: number;
    jains_fairness: number;
    capacity_violations: number;
  };
}

export interface Phase94DemonstratorResponse {
  api_version: string;
  ground_truth_isolated_operationally: boolean;
  live_operational_state: Record<string, unknown>;
  isolated_evaluation_truth: Record<string, unknown>;
  demonstrator_kpis: {
    demo_version: string;
    seed: number;
    steps: number;
    dt_s: number;
    full_aethersense_7act_metrics: Record<string, unknown>;
    paired_d8_comparison_same_seed: Record<string, Record<string, number | string | boolean | null>>;
    act_highlights: Record<string, Phase94TimelineFrame>;
  } | null;
  demonstrator_timeline?: {
    seed: number;
    timeline: Phase94TimelineFrame[];
  } | null;
  demo_gnbs?: Array<{ gnb_id: string; position: [number, number, number]; max_drones: number }>;
  demo_uav_corridors?: Record<
    string,
    { start: [number, number, number]; end: [number, number, number] }
  >;
  validation_study_summary: {
    analysis_version?: string;
    episode_counts?: Record<string, number>;
  } | null;
}

export interface TrajectorySummary {
  trajectory_id: string;
  scenario_id: string;
  split: string;
  num_samples: number;
  duration_s: number;
  los_fraction: number;
  degradation_fraction: number;
  outage_fraction: number;
  points: Array<{ drone_x: number; drone_y: number; drone_z: number; los_available: boolean }>;
}

export interface AuditableTimelineEntry {
  id: string;
  tickOrTime: string;
  stageOrder: number;
  eventType:
    | "OBSERVATION_RECEIVED"
    | "SENSOR_FUSION_UPDATED"
    | "TRACK_STATE_UPDATED"
    | "PREDICTIVE_INFERENCE_COMPLETED"
    | "DEGRADATION_IDENTIFIED"
    | "ALTERNATIVE_PROPOSED"
    | "SAFETY_GATE_EVALUATED"
    | "ACTION_COMMITTED_OR_REJECTED"
    | "COUNTERFACTUAL_VERIFIED"
    | "DIGITAL_TWIN_UPDATED";
  entityId: string;
  statusTag: "PROPOSED" | "APPROVED" | "EXECUTED" | "REJECTED" | "VERIFIED" | "OBSERVED";
  resultSummary: string;
  subsystem: string;
}
