import { describe, expect, it, vi, beforeEach, afterEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { SimulationsPage } from "../pages/SimulationsPage";
import type {
  FullSnapshotResponse,
  MultiNetworkSnapshot,
  Phase94DemonstratorResponse,
} from "../types/aethersense";

function makeMockMulti(): MultiNetworkSnapshot {
  return {
    sequence_id: 5,
    simulation_time_s: 1.25,
    coord_frame: "munich_enu_m",
    environment_version: "munich-v1",
    scenario_id: "D3_DYNAMIC_OBSTRUCTION",
    dynamic_obstacles: [],
    user_obstacles: [],
    gnbs: [
      {
        gnb_id: "gNB_primary",
        position: [8.5, 21, 27],
        max_drones: 2,
        health: "ONLINE",
        available: true,
        is_primary: true,
      },
      {
        gnb_id: "gNB_backup",
        position: [-45, 105, 28],
        max_drones: 2,
        health: "ONLINE",
        available: true,
      },
    ],
    ground_truth_entities: [
      {
        entity_id: "UAV_01",
        position: [12, 74, 14],
        velocity: [2, 1, 0],
        speed_mps: 2.24,
        heading_rad: 0.46,
      },
    ],
    visibility_matrix: {
      UAV_01: {
        gNB_primary: { status: "NLOS", distance_m: 53, obstructing_building_id: "USER_OBS" },
        gNB_backup: { status: "LOS", distance_m: 65, obstructing_building_id: null },
      },
    },
    raw_sensor_observations: [{}],
    uav_onboard_observations: [{}],
    suppressed_observation_ids: [],
    fused_tracks: [],
    cooperative_fused_tracks: [
      {
        track_id: "FTRK_0001",
        lifecycle_state: "CONFIRMED",
        estimated_position_m: [12.1, 73.8, 14.0],
        estimated_velocity_mps: [2, 1, 0],
        position_std_m: 1.1,
        confidence: 0.96,
        associated_uav_label: "UAV_01",
        valid: true,
      },
    ],
    cooperative_track_counts: { confirmed: 1, coasting: 0 },
    cooperative_decision: {
      timestamp_s: 1.25,
      policy_mode: "phase9_3",
      actions: [
        {
          uav_id: "UAV_01",
          track_id: "FTRK_0001",
          lifecycle_state: "CONFIRMED",
          serving_gnb_id: "gNB_backup",
          serving_beam_idx: 4,
          proposed_action: "SWITCH_LINK",
          approved_action: "SWITCH_LINK",
          safety_approved: true,
          safety_rejections: [],
          estimated_snr_db: 24.1,
          predicted_snr_1s_db: 23.5,
          predicted_blockage_prob: 0.81,
          predicted_degradation_prob: 0.74,
          prediction_valid: true,
          prediction_confidence: 0.92,
          utility_score: 0.82,
          priority_weight: 1.0,
          action_applied: true,
          provenance: "sensor_derived",
        },
      ],
      gnb_loads: { gNB_primary: 0, gNB_backup: 1 },
      resource_conflicts_resolved: 1,
      separation_warnings: [],
      degraded_uavs: [],
      counterfactual_results: [
        {
          action_id: "UAV_01_1250",
          action_type: "SWITCH_LINK",
          issued_at_s: 1.0,
          verified_at_s: 1.25,
          expected_snr_db: 24.1,
          actual_snr_db: 24.1,
          counterfactual_snr_db: 5.2,
          pre_action_snr_db: 25.0,
          snr_change_db: -0.9,
          counterfactual_gain_db: 18.9,
          environmental_shift_db: -19.8,
          helped: true,
          outcome_label: "IMPROVED",
          failure_attribution: "CONTROLLER_SUCCESS",
          summary: "Switched to gNB_backup (+18.9 dB counterfactual gain).",
        },
      ],
      fusion_latency_ms: 1.1,
      allocation_latency_ms: 1.8,
      committed_to_simulation: true,
    },
    phase9_3_optimization: {
      solver_status: "OPTIMAL",
      objective_before: 0.92,
      objective_after: 1.48,
      jains_fairness: 1.0,
      reason_summary: "Offloaded UAV_01 from obstructed gNB_primary to gNB_backup.",
    },
    phase9_3_commit_status: "COMMITTED",
    resource_assignments: [],
    baseline_assignments: [],
    metrics: {
      drone_count: 1,
      active_gnb_count: 2,
      raw_obs_count: 1,
      fused_track_count: 1,
      suppressed_ghost_or_dup_count: 0,
      coordinated_mean_margin_db: 16.1,
      baseline_mean_margin_db: 4.2,
      coordinated_max_gnb_load: 1,
      baseline_max_gnb_load: 1,
      congestion_offload_count: 1,
      tick_latency_ms: 3.8,
    },
  };
}

beforeEach(() => {
  HTMLCanvasElement.prototype.setPointerCapture = vi.fn();
  HTMLCanvasElement.prototype.releasePointerCapture = vi.fn();
  HTMLCanvasElement.prototype.getContext = vi.fn(() => ({
    save: vi.fn(),
    restore: vi.fn(),
    scale: vi.fn(),
    fillRect: vi.fn(),
    strokeRect: vi.fn(),
    clearRect: vi.fn(),
    beginPath: vi.fn(),
    closePath: vi.fn(),
    moveTo: vi.fn(),
    lineTo: vi.fn(),
    arc: vi.fn(),
    fill: vi.fn(),
    stroke: vi.fn(),
    fillText: vi.fn(),
    translate: vi.fn(),
    rotate: vi.fn(),
    setLineDash: vi.fn(),
  })) as unknown as typeof HTMLCanvasElement.prototype.getContext;
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("SimulationsPage workspace interactions", () => {
  it("distinguishes local obstacle preview from backend commit and surfaces AI/optimization/counterfactual state", async () => {
    const mockMulti = makeMockMulti();
    const mockSnapshot = {
      sequence_id: 1,
      boot_epoch: "b1",
      coord_frame: "munich_enu_m",
      server_timestamp_s: 100,
      simulation: {
        running: false,
        mode: "predictive_control",
        is_live_simulation: false,
        data_source_label: "RECORDED",
        active_trajectory_id: "traj_07",
        scenario_id: "SCN",
        current_step_index: 0,
        total_steps: 10,
        timestamp_s: 0,
        playback_interval_s: 0.5,
        job_status: "READY",
      },
      drone: {},
      channel: {},
      history: [],
      prediction: {},
      controller: {},
      decisions: [],
      events: [],
      agents: {},
      sensing: {
        available: false,
        active_demo_id: "",
        available_demos: [],
        step_index: 0,
        num_frames: 0,
        tx_gnb: [8.5, 21, 27],
        backup_gnb: [-45, 105, 28],
        gt_targets: [],
        mono_detections: [],
        bi_detections: [],
        fused_tracks: [],
        advisory: null,
      },
      orchestration: {},
      twin: {
        session_id: "twin_primary",
        sequence_id: 0,
        lifecycle_state: "INITIALIZED",
        mode: "PAIRED_CACHE_LIVE",
      },
      multi_network: mockMulti,
    } as unknown as FullSnapshotResponse;

    const patchMulti = vi.fn();
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/api/network/multi/obstacles")) {
        return new Response(
          JSON.stringify({
            ...mockMulti,
            sequence_id: 6,
            user_obstacles: [
              { obstacle_id: "USER_OBS_1", center_m: [14, 66, 14], half_extents_m: [5, 3, 16] },
            ],
          }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }
      return new Response(JSON.stringify(mockMulti), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    });
    vi.stubGlobal("fetch", fetchMock);

    const demoData: Phase94DemonstratorResponse = {
      api_version: "phase9_4_v1",
      ground_truth_isolated_operationally: true,
      live_operational_state: {},
      isolated_evaluation_truth: {},
      demonstrator_kpis: null,
      demonstrator_timeline: {
        seed: 2026,
        timeline: [
          {
            tick: 1,
            timestamp_s: 0.25,
            act_number: 1,
            act_name: "Act 1 - Normal Network",
            environment: { dynamic_obstacles: {}, gnb_health: { gNB_primary: "ONLINE" }, sensor_dropout_uavs: [] },
            operational_estimated_state: {
              ground_truth_used_operationally: false,
              track_count: 4,
              confirmed_tracks: 0,
              gnb_loads: { gNB_primary: 2, gNB_backup: 0, gNB_east: 2 },
              objective_before: 0.5,
              objective_after: 1.4,
              actions: mockMulti.cooperative_decision.actions,
              counterfactual_results: [],
            },
            isolated_evaluation_truth: {
              provenance: "EVALUATION_TRUTH_ONLY",
              true_uav_snrs_db: { UAV_01: 28 },
              true_mean_snr_db: 28,
              true_min_snr_db: 27,
              tracking_pos_rmse_m: 1.8,
              jains_fairness: 0.99,
              capacity_violations: 0,
            },
          },
        ],
      },
      demo_gnbs: [{ gnb_id: "gNB_primary", position: [8.5, 21, 27], max_drones: 2 }],
      demo_uav_corridors: { UAV_01: { start: [10, 68, 14], end: [18, 74, 14] } },
      validation_study_summary: null,
    };

    render(
      <SimulationsPage
        backendAvailable={true}
        wsStatus="CONNECTED"
        telemetryStale={false}
        snapshot={mockSnapshot}
        mapGeometry={{ buildings: [], gnbs: [] }}
        scenarios={[
          {
            scenario_id: "D3_DYNAMIC_OBSTRUCTION",
            name: "Obstruction Scenario",
            category: "preset",
            description: "Moving 3D dynamic obstacle",
            default_fleet_size: 4,
            gnb_count: 3,
          },
        ]}
        activeMultiScenarioId="D3_DYNAMIC_OBSTRUCTION"
        trajectories={[]}
        demonstrator={demoData}
        lastError={null}
        onClearError={vi.fn()}
        onReportError={vi.fn()}
        onRefreshNow={vi.fn(async () => {})}
        onLoadDemonstrator={vi.fn(async () => {})}
        onPatchMulti={patchMulti}
        onPatchTwin={vi.fn()}
      />
    );

    // Verify AI Predict tab shows causal explanation from real inputs/outputs
    fireEvent.click(screen.getByRole("tab", { name: "AI Predict" }));
    expect(screen.getByText("Why Is This Link Expected to Degrade?")).toBeInTheDocument();
    expect(screen.getByText("Predicted blockage probability: 81.0%.")).toBeInTheDocument();

    // Verify Metrics & B/A tab shows measured counterfactual gain
    fireEvent.click(screen.getByRole("tab", { name: "Metrics & B/A" }));
    expect(screen.getByText("+18.90 dB")).toBeInTheDocument();

    // Test Place Obstacle -> click canvas -> Local Preview -> Commit to Backend
    fireEvent.click(screen.getByRole("button", { name: "Place Obstacle" }));
    const canvas = screen.getByLabelText("2D Network Simulation Viewport");
    fireEvent.pointerDown(canvas, { clientX: 200, clientY: 200, pointerId: 1 });
    fireEvent.pointerUp(canvas, { clientX: 200, clientY: 200, pointerId: 1 });

    expect(screen.getByText("LOCAL PREVIEW (UNCOMMITTED)")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Commit to Backend" }));
    await waitFor(() => expect(patchMulti).toHaveBeenCalled());

    // Switch to Guided Phase 9.4 7-Act Demo
    fireEvent.click(screen.getByRole("button", { name: "Phase 9.4 7-Act Demo" }));
    expect(screen.getByText("Phase 9.4 Guided 7-Act")).toBeInTheDocument();
    expect(screen.getAllByText(/GUIDED DEMONSTRATION · PHASE 9.4/).length).toBeGreaterThanOrEqual(1);
  });
});
