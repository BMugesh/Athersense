import { describe, expect, it, vi, afterEach } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import { IndoorIntelligencePage } from "../pages/IndoorIntelligencePage";
import { ResearchValidationPage } from "../pages/ResearchValidationPage";

const mockCatalog = {
  provenance: "SIMULATED_INDOOR_WIFI_CSI",
  real_hardware: false,
  carrier_band: "5 GHz",
  layouts: [
    {
      layout_id: "SMART_OFFICE",
      width_m: 14,
      depth_m: 10,
      height_m: 3,
      wall_material: "glass",
      is_heldout_layout: false,
      split_label: "TRAINING / IN-DOMAIN",
      obstacles: [
        {
          obstacle_id: "DESK_A",
          x_min: 4,
          y_min: 3,
          x_max: 6,
          y_max: 4,
          material: "wood",
          penetration_loss_db: 4.5,
          reflection_coeff: 0.3,
          height_m: 1.2,
          is_dynamic: false,
        },
      ],
      access_points: [
        {
          ap_id: "AP_SW",
          position_m: [1.2, 1.2],
          tx_power_dbm: 21,
          carrier_freq_hz: 5.2e9,
          num_beams: 8,
          max_devices: 2,
          available: true,
          noise_floor_dbm: -92,
        },
      ],
      clients: [{ client_id: "DEV_WS1", position_m: [6.8, 8.2] }],
    },
  ],
  materials: {},
  scenarios: [
    {
      scenario_id: "SINGLE_PERSON_CROSSING",
      name: "Single-Person Crossing",
      description: "One person walking.",
    },
  ],
  horizons_s: [0.25, 0.5, 1.0],
  safety_config: {},
  benchmark_available: true,
};

const mockState = {
  session_id: "indoor_test",
  provenance: "SIMULATED_INDOOR_WIFI_CSI",
  real_hardware: false,
  layout_id: "SMART_OFFICE",
  is_heldout_layout: false,
  scenario_type: "SINGLE_PERSON_CROSSING",
  horizon_s: 0.5,
  seed: 2026,
  tick: 3,
  total_steps: 80,
  dt_s: 0.25,
  timestamp_s: 0.75,
  use_prediction: true,
  enable_safety_gate: true,
  include_reflections: true,
  packet_drop_prob: 0.03,
  simulate_switch_failure: false,
  layout: mockCatalog.layouts[0],
  ap_loads: { AP_SW: 1 },
  isolated_ground_truth_actors: [
    {
      actor_id: "HUMAN_01",
      position_m: [4.2, 5.0],
      velocity_mps: [1.0, 0.2],
      body_radius_m: 0.25,
      body_attenuation_db: 12,
    },
  ],
  sensor_detections: [],
  tracks: [
    {
      track_id: "ITRK_001",
      timestamp_s: 0.75,
      position_m: [4.1, 5.1],
      velocity_mps: [0.9, 0.2],
      position_std_m: 0.35,
      lifecycle_state: "CONFIRMED",
      missed_updates: 0,
      age_steps: 3,
    },
  ],
  csi_frames: [
    {
      frame_id: "f1",
      timestamp_s: 0.75,
      rx_timestamp_s: 0.75,
      ap_id: "AP_SW",
      client_id: "DEV_WS1",
      beam_idx: 5,
      subcarrier_freqs_ghz: [5.19, 5.2, 5.21],
      amplitudes: [52, 48, 55],
      phases_rad: [0.1, 0.4, 0.7],
      rssi_dbm: -45.2,
      snr_db: 46.8,
      rms_delay_spread_ns: 12.3,
      path_count: 5,
      is_missing: false,
      is_delayed: false,
      provenance: "SIMULATED_INDOOR_WIFI_CSI",
      real_hardware: false,
    },
  ],
  primary_csi_frame: null,
  disturbances: [],
  links: [
    {
      client_id: "DEV_WS1",
      client_position_m: [6.8, 8.2],
      prev_ap_id: "AP_SW",
      prev_beam_idx: 5,
      serving_ap_id: "AP_SW",
      serving_beam_idx: 5,
      serving_path_type: "DIRECT",
      steps_on_link: 4,
      cooldown_remaining: 0,
      current_snr_db: 46.8,
      post_action_snr_db: 46.8,
      serving_paths: [
        {
          path_type: "DIRECT",
          length_m: 8.9,
          delay_ns: 29.7,
          departure_angle_rad: 0.9,
          reflection_coeff: 1,
          reflection_point_m: null,
          segments: [[[1.2, 1.2], [6.8, 8.2]]],
          obstacle_loss_db: 0,
          human_loss_db: 0,
          los_clear: true,
        },
      ],
      proposed_path: {
        path_type: "DIRECT",
        length_m: 8.9,
        delay_ns: 29.7,
        departure_angle_rad: 0.9,
        reflection_coeff: 1,
        reflection_point_m: null,
        segments: [[[1.2, 1.2], [6.8, 8.2]]],
        obstacle_loss_db: 0,
        human_loss_db: 0,
        los_clear: true,
      },
      risk_forecast: {
        timestamp_s: 0.75,
        horizon_s: 0.5,
        client_id: "DEV_WS1",
        ap_id: "AP_SW",
        obstructed_prob: 0.62,
        predicted_snr_db: 39.4,
        expected_snr_drop_db: 7.4,
        outage_prob: 0.01,
        persistent_blockage: false,
        uncertainty_db: 1.9,
        confidence: 0.86,
        valid: true,
        model_name: "indoor_ekf_fresnel_risk_v1",
        invalid_reason: "",
      },
      candidates: [
        {
          ap_id: "AP_SW",
          beam_idx: 5,
          path_type: "DIRECT",
          expected_snr_db: 39.4,
          current_snr_db: 46.8,
          predicted_snr_db: 39.4,
          obstructed_prob: 0.62,
          outage_prob: 0.01,
          switching_cost_db: 0,
          load_penalty_db: 0,
          uncertainty_penalty_db: 0,
          utility_score: 39.4,
          physically_valid: true,
        },
      ],
      decision: {
        decision_id: "IDEC_00001",
        timestamp_s: 0.75,
        client_id: "DEV_WS1",
        proposed_ap_id: "AP_SW",
        proposed_beam_idx: 5,
        selected_ap_id: "AP_SW",
        selected_beam_idx: 5,
        selected_path_type: "DIRECT",
        action_type: "MAINTAIN",
        safety_approved: true,
        executed: false,
        execution_failed: false,
        rolled_back: false,
        switching_latency_ms: 0,
        rationale: ["Current link remains optimal."],
        rejections: [],
        llm_in_critical_loop: false,
        provenance: "SIMULATED_INDOOR_WIFI_CSI",
      },
      counterfactual: {
        decision_id: "IDEC_00001",
        timestamp_s: 0.75,
        client_id: "DEV_WS1",
        action_type: "MAINTAIN",
        pre_switch_snr_db: 46.8,
        actual_post_snr_db: 46.8,
        expected_no_switch_snr_db: 46.8,
        snr_gain_vs_stay_db: 0,
        outage_avoided: false,
        unnecessary_switch: false,
        outcome_label: "NO_BENEFIT",
        evidence: {},
      },
      disturbance: {
        timestamp_s: 0.75,
        ap_id: "AP_SW",
        client_id: "DEV_WS1",
        disturbance_detected: true,
        amplitude_var_score: 0.78,
        phase_var_score: 0.62,
        rssi_delta_db: 3.1,
        combined_score: 0.74,
        confidence: 0.69,
      },
    },
  ],
  coverage_grid: { cols: 2, rows: 2, values_snr_db: [[50, 48], [45, 42]] },
  history: [
    {
      tick: 2,
      timestamp_s: 0.5,
      primary_snr_db: 47.0,
      primary_rssi_dbm: -45.0,
      predicted_snr_db: 45.0,
      obstructed_prob: 0.2,
      disturbance_score: 0.3,
      disturbance_detected: false,
      human_loss_db: 0,
    },
    {
      tick: 3,
      timestamp_s: 0.75,
      primary_snr_db: 46.8,
      primary_rssi_dbm: -45.2,
      predicted_snr_db: 39.4,
      obstructed_prob: 0.62,
      disturbance_score: 0.74,
      disturbance_detected: true,
      human_loss_db: 0,
    },
  ],
  decision_log: [],
  metrics_summary: {
    mean_snr_db: 46.8,
    min_snr_db: 46.8,
    p10_snr_db: 46.8,
    switches_executed: 0,
    ap_switches: 0,
    beam_switches: 0,
    safety_rejections: 0,
    rollbacks: 0,
    outage_device_steps: 0,
    disturbance_steps: 1,
    confirmed_tracks: 1,
    coasting_tracks: 0,
    clutter_detections_this_tick: 0,
    valid_detections_this_tick: 1,
  },
};

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("Indoor Intelligence & Research Pages", () => {
  it("renders Indoor Room canvas, CSI waveforms, and Predict & Control SafetyGate details", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn((url: string) => {
        if (url.includes("/api/indoor/catalog")) {
          return Promise.resolve(new Response(JSON.stringify(mockCatalog), { headers: { "content-type": "application/json" } }));
        }
        return Promise.resolve(new Response(JSON.stringify(mockState), { headers: { "content-type": "application/json" } }));
      })
    );

    render(<IndoorIntelligencePage onNavigate={() => {}} />);

    expect(await screen.findByLabelText("2D indoor room visualization for SMART_OFFICE")).toBeInTheDocument();
    expect(screen.getByText(/Channel State Information \(CSI\) describes/)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("tab", { name: "Predict & Control" }));
    expect(screen.getByText("indoor_ekf_fresnel_risk_v1")).toBeInTheDocument();
    expect(screen.getByText("FALSE (DETERMINISTIC)")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("tab", { name: "Tracking & Stats" }));
    expect(screen.getByText("ITRK_001")).toBeInTheDocument();
  });

  it("renders separate UAV and Indoor research tabs with explicit caveats", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn((url: string) => {
        if (url.includes("/api/indoor/benchmark")) {
          return Promise.resolve(
            new Response(
              JSON.stringify({
                provenance: "SIMULATED_INDOOR_WIFI_CSI",
                real_hardware: false,
                runtime_seconds: 12,
                sensing_and_tracking: {
                  movement_detector: { tp: 10, fp: 1, tn: 10, fn: 2, accuracy: 0.87, precision: 0.9, recall: 0.83, f1: 0.86, fpr: 0.09, fnr: 0.16 },
                  ekf_tracking: { mean_position_rmse_m: 0.362, mean_position_mae_m: 0.31, mean_match_recall: 0.96, mean_false_confirmed_tracks: 4.75 },
                },
                forecasting: {
                  train_layouts: ["LIVING_ROOM"],
                  heldout_layouts: ["CONFERENCE_ROOM"],
                  split_sizes: { train: 100, unseen_trajectories: 50, unseen_layouts: 40 },
                  horizons: {},
                },
                control_summary_by_policy: {
                  STATIC: { episodes: 30, mean_snr_db: 46.14, p10_snr_db: 36.93, min_snr_db: 31.14, pdr: 0.9999, mean_throughput_mbps: 119.8, jains_fairness: 1, total_outage_device_steps: 0, mean_switches: 0 },
                },
                paired_statistical_comparisons: {},
                limitations: ["Simulation only."],
              }),
              { headers: { "content-type": "application/json" } }
            )
          );
        }
        return Promise.resolve(
          new Response(
            JSON.stringify({
              provenance: "SIMULATION_ONLY_SAVED_ARTIFACTS",
              real_hardware: false,
              phase8_6: null,
              phase9_3: null,
              phase9_3_3_hashes: null,
              phase9_4_stats: { episode_counts: { primary_n4: 1440, ablations: 535, fleet_scale_new: 600 }, primary_n4_rows: [], ablation_rows: [], fleet_scaling_rows: [] },
              phase9_4_runtime_readiness: null,
              phase9_4_demo_kpis: null,
              phase9_4_hashes: null,
              caveats: ["Simulation only caveat."],
            }),
            { headers: { "content-type": "application/json" } }
          )
        );
      })
    );

    render(<ResearchValidationPage />);

    expect(await screen.findByText("1440")).toBeInTheDocument();
    expect(screen.getByText(/outage prevention/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("tab", { name: /Indoor Research/ }));
    expect(await screen.findByText("0.362 m")).toBeInTheDocument();
    expect(screen.getByText("SNR gains ≠ outage prevention")).toBeInTheDocument();
  });
});
