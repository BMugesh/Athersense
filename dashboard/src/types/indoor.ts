export interface IndoorMaterialSpec {
  name: string;
  penetration_loss_db: number;
  reflection_coeff: number;
  description: string;
}

export interface IndoorObstacle {
  obstacle_id: string;
  x_min: number;
  y_min: number;
  x_max: number;
  y_max: number;
  material: string;
  penetration_loss_db: number;
  reflection_coeff: number;
  height_m: number;
  is_dynamic: boolean;
}

export interface IndoorAccessPoint {
  ap_id: string;
  position_m: [number, number];
  tx_power_dbm: number;
  carrier_freq_hz: number;
  num_beams: number;
  max_devices: number;
  available: boolean;
  noise_floor_dbm: number;
}

export interface IndoorClientDef {
  client_id: string;
  position_m: [number, number];
}

export interface IndoorRoomLayout {
  layout_id: string;
  width_m: number;
  depth_m: number;
  height_m: number;
  wall_material: string;
  is_heldout_layout: boolean;
  split_label: "HELD-OUT EVALUATION" | "TRAINING / IN-DOMAIN" | string;
  obstacles: IndoorObstacle[];
  access_points: IndoorAccessPoint[];
  clients: IndoorClientDef[];
}

export interface IndoorScenarioDef {
  scenario_id: string;
  name: string;
  description: string;
}

export interface IndoorCatalogResponse {
  provenance: string;
  real_hardware: boolean;
  carrier_band: string;
  layouts: IndoorRoomLayout[];
  materials: Record<string, IndoorMaterialSpec>;
  scenarios: IndoorScenarioDef[];
  horizons_s: number[];
  safety_config: Record<string, number>;
  benchmark_available: boolean;
}

export interface IndoorHumanActorTruth {
  actor_id: string;
  position_m: [number, number];
  velocity_mps: [number, number];
  body_radius_m: number;
  body_attenuation_db: number;
}

export interface IndoorSensorDetection {
  timestamp_s: number;
  sensor_id: string;
  position_m: [number, number];
  std_m: number;
  is_clutter: boolean;
}

export interface IndoorTrack {
  track_id: string;
  timestamp_s: number;
  position_m: [number, number];
  velocity_mps: [number, number];
  position_std_m: number;
  lifecycle_state: "TENTATIVE" | "CONFIRMED" | "COASTING" | "EXPIRED" | string;
  missed_updates: number;
  age_steps: number;
}

export interface IndoorCsiFrame {
  frame_id: string;
  timestamp_s: number;
  rx_timestamp_s: number;
  ap_id: string;
  client_id: string;
  beam_idx: number;
  subcarrier_freqs_ghz: number[];
  amplitudes: Array<number | null>;
  phases_rad: Array<number | null>;
  rssi_dbm: number | null;
  snr_db: number | null;
  rms_delay_spread_ns: number | null;
  path_count: number;
  is_missing: boolean;
  is_delayed: boolean;
  provenance: string;
  real_hardware: boolean;
}

export interface IndoorDisturbance {
  timestamp_s: number;
  ap_id: string;
  client_id: string;
  disturbance_detected: boolean;
  amplitude_var_score: number;
  phase_var_score: number;
  rssi_delta_db: number;
  combined_score: number;
  confidence: number;
}

export interface IndoorPathGeometry {
  path_type: string;
  length_m: number;
  delay_ns: number;
  departure_angle_rad: number;
  reflection_coeff: number;
  reflection_point_m: [number, number] | null;
  segments: Array<[[number, number], [number, number]]>;
  obstacle_loss_db: number;
  human_loss_db: number;
  los_clear: boolean;
}

export interface IndoorRiskForecast {
  timestamp_s: number;
  horizon_s: number;
  client_id: string;
  ap_id: string;
  obstructed_prob: number;
  predicted_snr_db: number;
  expected_snr_drop_db: number;
  outage_prob: number;
  persistent_blockage: boolean;
  uncertainty_db: number;
  confidence: number;
  valid: boolean;
  model_name: string;
  invalid_reason: string;
}

export interface IndoorPathCandidate {
  ap_id: string;
  beam_idx: number;
  path_type: string;
  expected_snr_db: number;
  current_snr_db: number;
  predicted_snr_db: number;
  obstructed_prob: number;
  outage_prob: number;
  switching_cost_db: number;
  load_penalty_db: number;
  uncertainty_penalty_db: number;
  utility_score: number;
  physically_valid: boolean;
}

export interface IndoorControlDecision {
  decision_id: string;
  timestamp_s: number;
  client_id: string;
  proposed_ap_id: string;
  proposed_beam_idx: number;
  selected_ap_id: string;
  selected_beam_idx: number;
  selected_path_type: string;
  action_type: "MAINTAIN" | "CHANGE_BEAM" | "SWITCH_AP" | "FALLBACK_HOLD" | string;
  safety_approved: boolean;
  executed: boolean;
  execution_failed: boolean;
  rolled_back: boolean;
  switching_latency_ms: number;
  rationale: string[];
  rejections: string[];
  llm_in_critical_loop: boolean;
  provenance: string;
}

export interface IndoorCounterfactualOutcome {
  decision_id: string;
  timestamp_s: number;
  client_id: string;
  action_type: string;
  pre_switch_snr_db: number;
  actual_post_snr_db: number;
  expected_no_switch_snr_db: number;
  snr_gain_vs_stay_db: number;
  outage_avoided: boolean;
  unnecessary_switch: boolean;
  outcome_label: string;
  evidence: Record<string, number>;
}

export interface IndoorClientLink {
  client_id: string;
  client_position_m: [number, number];
  prev_ap_id: string;
  prev_beam_idx: number;
  serving_ap_id: string;
  serving_beam_idx: number;
  serving_path_type: string;
  steps_on_link: number;
  cooldown_remaining: number;
  current_snr_db: number;
  post_action_snr_db: number;
  serving_paths: IndoorPathGeometry[];
  proposed_path: IndoorPathGeometry;
  risk_forecast: IndoorRiskForecast;
  candidates: IndoorPathCandidate[];
  decision: IndoorControlDecision;
  counterfactual: IndoorCounterfactualOutcome;
  disturbance: IndoorDisturbance;
}

export interface IndoorHistoryPoint {
  tick: number;
  timestamp_s: number;
  primary_snr_db: number | null;
  primary_rssi_dbm: number | null;
  predicted_snr_db: number | null;
  obstructed_prob: number;
  disturbance_score: number;
  disturbance_detected: boolean;
  human_loss_db: number;
}

export interface IndoorDecisionLogEntry {
  decision: IndoorControlDecision;
  counterfactual: IndoorCounterfactualOutcome;
  risk: IndoorRiskForecast;
}

export interface IndoorStateResponse {
  session_id: string;
  boot_epoch?: string;
  sequence_id?: number;
  lifecycle_state?: "INITIALIZED" | "RUNNING" | "PAUSED" | "STOPPED" | string;
  ground_truth_accessed_in_control?: boolean;
  provenance: string;
  real_hardware: boolean;
  layout_id: string;
  is_heldout_layout: boolean;
  scenario_type: string;
  horizon_s: number;
  seed: number;
  tick: number;
  total_steps: number;
  dt_s: number;
  timestamp_s: number;
  use_prediction: boolean;
  enable_safety_gate: boolean;
  include_reflections: boolean;
  packet_drop_prob: number;
  simulate_switch_failure: boolean;
  interference_dbm?: number | null;
  dynamic_obstacles?: Array<{
    obstacle_id: string;
    x_min: number;
    y_min: number;
    x_max: number;
    y_max: number;
    material: string;
    is_dynamic: boolean;
  }>;
  ap_tx_power_offsets_db?: Record<string, number>;
  ap_availability_override?: Record<string, boolean>;
  layout: IndoorRoomLayout;
  ap_loads: Record<string, number>;
  isolated_ground_truth_actors: IndoorHumanActorTruth[];
  sensor_detections: IndoorSensorDetection[];
  tracks: IndoorTrack[];
  csi_frames: IndoorCsiFrame[];
  primary_csi_frame: IndoorCsiFrame | null;
  disturbances: IndoorDisturbance[];
  links: IndoorClientLink[];
  coverage_grid: {
    cols: number;
    rows: number;
    values_snr_db: number[][];
    provenance?: string;
  };
  history: IndoorHistoryPoint[];
  decision_log: IndoorDecisionLogEntry[];
  metrics_summary: {
    mean_snr_db: number | null;
    min_snr_db: number | null;
    p10_snr_db: number | null;
    switches_executed: number;
    ap_switches: number;
    beam_switches: number;
    safety_rejections: number;
    rollbacks: number;
    outage_device_steps: number;
    disturbance_steps: number;
    confirmed_tracks: number;
    coasting_tracks: number;
    clutter_detections_this_tick: number;
    valid_detections_this_tick: number;
  };
}

export interface IndoorClfMetric {
  n: number;
  pos_rate: number;
  f1: number;
  precision: number;
  recall: number;
  roc_auc: number;
  brier: number;
  ece: number;
}

export interface IndoorRegMetric {
  n: number;
  mae_db: number;
  rmse_db: number;
  r2: number;
}

export interface IndoorHorizonEval {
  unseen_trajectories: {
    obstruction_classification: Record<string, IndoorClfMetric>;
    snr_regression: Record<string, IndoorRegMetric>;
  };
  unseen_layouts: {
    obstruction_classification: Record<string, IndoorClfMetric>;
    snr_regression: Record<string, IndoorRegMetric>;
  };
}

export interface IndoorControlPolicySummary {
  episodes: number;
  mean_snr_db: number;
  p10_snr_db: number;
  min_snr_db: number;
  pdr: number;
  mean_throughput_mbps: number;
  jains_fairness: number;
  total_outage_device_steps: number;
  mean_switches: number;
}

export interface IndoorPairedComparison {
  mean_diff_b_minus_a: number;
  ci95_low: number;
  ci95_high: number;
  wilcoxon_p: number;
  cohens_d: number;
}

export interface IndoorBenchmarkReport {
  provenance: string;
  real_hardware: boolean;
  runtime_seconds: number;
  sensing_and_tracking: {
    movement_detector: {
      tp: number;
      fp: number;
      tn: number;
      fn: number;
      accuracy: number;
      precision: number;
      recall: number;
      f1: number;
      fpr: number;
      fnr: number;
    };
    ekf_tracking: {
      mean_position_rmse_m: number;
      mean_position_mae_m: number;
      mean_match_recall: number;
      mean_false_confirmed_tracks: number;
    };
  };
  forecasting: {
    train_layouts: string[];
    heldout_layouts: string[];
    split_sizes: {
      train: number;
      unseen_trajectories: number;
      unseen_layouts: number;
    };
    horizons: Record<string, IndoorHorizonEval>;
  };
  control_summary_by_policy: Record<string, IndoorControlPolicySummary>;
  paired_statistical_comparisons: Record<string, IndoorPairedComparison>;
  limitations: string[];
}

export interface UavResearchArtifactsResponse {
  provenance: string;
  real_hardware: boolean;
  phase8_6: {
    manifest: Record<string, unknown>;
    tasks: Record<
      string,
      {
        task: string;
        selected_model: string;
        selected_threshold?: number;
        models: Array<Record<string, number | string | null>>;
      }
    >;
  } | null;
  phase9_3: {
    benchmark_version?: string;
    policies?: string[];
    comparative_fleet_sizes?: number[];
    scaling_fleet_sizes?: number[];
    seeds?: number[];
    scenarios?: string[];
    peak_memory_mb_n10?: number;
    policy_summary?: Array<Record<string, number | string>>;
    scaling_summary?: Array<Record<string, number | string>>;
  } | null;
  phase9_3_3_hashes: Record<string, unknown> | null;
  phase9_4_stats: {
    analysis_version?: string;
    total_wall_time_s?: number;
    episode_counts?: Record<string, number>;
    primary_n4_rows?: Array<{
      scenario_id: string;
      policy: string;
      n_episodes: number | null;
      mean_snr_db: number | null;
      mean_snr_std_db: number | null;
      p10_snr_db: number | null;
      min_snr_db: number | null;
      worst_uav_snr_db: number | null;
      jains_fairness: number | null;
      outage_entity_ticks: number | null;
      capacity_violations: number | null;
      handovers: number | null;
    }>;
    ablation_rows?: Array<{
      comparison: string;
      n_paired_runs: number | null;
      mean_snr_db?: { mean_diff: number | null; ci95: number[] | null; wilcoxon_p: number | null };
      min_snr_db?: { mean_diff: number | null; ci95: number[] | null; wilcoxon_p: number | null };
      worst_case_uav_mean_snr_db?: { mean_diff: number | null; ci95: number[] | null; wilcoxon_p: number | null };
      capacity_violations?: { mean_diff: number | null; ci95: number[] | null; wilcoxon_p: number | null };
      tick_latency_p95_ms?: { mean_diff: number | null; ci95: number[] | null; wilcoxon_p: number | null };
    }>;
    fleet_scaling_rows?: Array<{
      fleet_size: number;
      policy: string;
      n_episodes: number | null;
      mean_snr_db: number | null;
      min_snr_db: number | null;
      p10_snr_db: number | null;
      jains_fairness: number | null;
      capacity_violations_sum: number | null;
      outage_entity_ticks_sum: number | null;
      tick_latency_p95_ms: number | null;
    }>;
  } | null;
  phase9_4_runtime_readiness: {
    runtime_version?: string;
    environment?: Record<string, unknown>;
    fleet_readiness?: Array<Record<string, unknown>>;
    all_fleet_sizes_p95_under_250ms?: boolean;
  } | null;
  phase9_4_demo_kpis: {
    demo_version?: string;
    seed?: number;
    steps?: number;
    full_aethersense_7act_metrics?: Record<string, unknown>;
    paired_d8_comparison_same_seed?: Record<string, Record<string, number | string | boolean | null>>;
  } | null;
  phase9_4_hashes: Record<string, unknown> | null;
  caveats: string[];
}

export interface StoredExperimentRecord {
  experiment_id: string;
  created_at_utc: string;
  domain: "URBAN_UAV_28GHZ" | "INDOOR_WIFI_5GHZ_CSI" | string;
  scenario_id: string;
  seed: number;
  policy: string;
  model_version: string;
  dataset_version: string;
  status: string;
  provenance: string;
  real_hardware: boolean;
  config: Record<string, unknown>;
  metrics: Record<string, unknown>;
  event_trace_count: number;
  notes: string;
}

export interface Phase12To19Response {
  provenance: string;
  real_hardware: boolean;
  phase12_tests: {
    backend_pytest?: { passed: number; failed: number; duration_s: number };
    frontend?: { typecheck: string; eslint: string; vitest_tests_passed: number; vite_build: string };
  } | null;
  phase13_catalogue: {
    uav_scenario_count: number;
    indoor_scenario_count: number;
    indoor_layout_count: number;
  } | null;
  phase14_model_comparison: {
    leakage_fix_applied?: string;
    indoor?: {
      split_sizes?: Record<string, number>;
      horizons?: Record<
        string,
        {
          unseen_trajectories: {
            obstruction_classification: Record<string, { f1: number; roc_auc: number | null; brier: number; ece: number }>;
            snr_regression: Record<string, { mae_db: number; rmse_db: number; r2: number }>;
          };
          unseen_layouts: {
            obstruction_classification: Record<string, { f1: number; roc_auc: number | null; brier: number; ece: number }>;
            snr_regression: Record<string, { mae_db: number; rmse_db: number; r2: number }>;
          };
        }
      >;
      robustness_unseen_layouts_rf?: Record<
        string,
        Record<string, { obstruction_rf: { f1: number; ece: number }; snr_rf: { mae_db: number } }>
      >;
    };
  } | null;
  phase14_calibration: {
    indoor_calibration_and_conformal?: Record<
      string,
      {
        rf_conformal_90pct_unseen_trajectories?: { target_coverage: number; empirical_coverage: number; mean_interval_width_db: number };
        rf_conformal_90pct_unseen_layouts?: { target_coverage: number; empirical_coverage: number; mean_interval_width_db: number };
      }
    >;
  } | null;
  phase15_benchmark: {
    indoor_experiment?: {
      strict_no_gt_in_control?: boolean;
      policy_summary?: Record<
        string,
        {
          episodes: number;
          mean_snr_db: number;
          p10_snr_db: number;
          min_snr_db: number;
          pdr: number;
          mean_throughput_mbps: number;
          jains_fairness: number;
          total_outage_device_steps: number;
          mean_switches: number;
        }
      >;
    };
  } | null;
  phase15_ablations: Record<string, unknown> | null;
  phase15_stats: {
    multiple_comparison_method?: string;
    uav_family_size_corrected?: number;
    indoor_paired_comparisons?: Record<
      string,
      {
        mean_diff_b_minus_a: number;
        ci95_low: number;
        ci95_high: number;
        wilcoxon_p_raw: number;
        wilcoxon_p_holm_bonferroni: number;
        paired_cohens_d: number;
      }
    >;
    uav_pairwise_holm_bonferroni?: Record<
      string,
      {
        mean_diff_a_minus_b: number | null;
        cohens_d: number | null;
        wilcoxon_p_raw: number;
        wilcoxon_p_holm_bonferroni: number;
      }
    >;
  } | null;
  phase20_generalization?: {
    stage_20a_snr_generalization?: {
      horizons?: Record<
        string,
        {
          unseen_layouts: Record<string, { mae_db: number; r2: number }>;
          "unseen_layouts_interference_-82dBm": Record<string, { mae_db: number; r2: number }>;
        }
      >;
    };
    stage_20b_conformal_calibration?: {
      horizons?: Record<
        string,
        {
          abs_rf_split_conformal: {
            unseen_layouts: { empirical_coverage: number; mean_width_db: number };
            unseen_layouts_interference: { empirical_coverage: number; mean_width_db: number };
          };
          delta_rf_causal_aci: {
            unseen_layouts: { empirical_coverage: number; mean_width_db: number };
            unseen_layouts_interference: { empirical_coverage: number; mean_width_db: number };
          };
        }
      >;
    };
    stage_20c_sensing_comm_tradeoff?: {
      summary_by_policy?: Record<
        string,
        {
          mean_snr_db: number;
          p10_snr_db: number;
          total_outage_steps: number;
          movement_f1: number;
          movement_fpr: number;
          mean_switches: number;
        }
      >;
    };
  } | null;
  phase21_dataset_manifest?: {
    manifest_version?: string;
    git_commit?: string;
    indoor_5ghz_csi?: { layout_split_disjoint?: boolean };
    uav_28ghz?: { frozen_files?: Array<{ path: string }> };
  } | null;
}
