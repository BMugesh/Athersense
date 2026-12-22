import { describe, expect, it, vi, beforeEach, afterEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { TelemetrySocketClient } from "../services/websocket/telemetrySocket";
import { SimulationsPage } from "../pages/SimulationsPage";
import { IntelligenceInspector } from "../components/inspectors/IntelligenceInspector";
import type { FullSnapshotResponse, MultiNetworkSnapshot } from "../types/aethersense";

class MockWebSocket {
  static instances: MockWebSocket[] = [];
  onopen: (() => void) | null = null;
  onmessage: ((ev: { data: string }) => void) | null = null;
  onerror: (() => void) | null = null;
  onclose: (() => void) | null = null;
  closed = false;

  constructor(public url: string) {
    MockWebSocket.instances.push(this);
  }

  close() {
    this.closed = true;
    this.onclose?.();
  }
}

beforeEach(() => {
  MockWebSocket.instances = [];
  vi.stubGlobal("WebSocket", MockWebSocket as unknown as typeof WebSocket);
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

describe("Stage D Negative & Failure-Mode Handling", () => {
  it("handles WebSocket interruption, duplicate sequence protection, and boot epoch reset", () => {
    vi.useFakeTimers();
    const statuses: string[] = [];
    const receivedSeqs: number[] = [];
    const errors: string[] = [];

    const client = new TelemetrySocketClient({
      onSnapshot: (s) => receivedSeqs.push(s.sequence_id),
      onStatusChange: (st) => statuses.push(st),
      onError: (err) => errors.push(err),
    });

    client.connect();
    expect(statuses).toEqual(["CONNECTING"]);
    const ws1 = MockWebSocket.instances[0];
    ws1.onopen?.();
    expect(statuses).toContain("CONNECTED");

    // Normal frame, duplicate frame, and new boot_epoch frame
    ws1.onmessage?.({ data: JSON.stringify({ sequence_id: 5, boot_epoch: "e1" }) });
    ws1.onmessage?.({ data: JSON.stringify({ sequence_id: 5, boot_epoch: "e1" }) }); // duplicate ignored
    ws1.onmessage?.({ data: JSON.stringify({ sequence_id: 4, boot_epoch: "e1" }) }); // stale ignored
    ws1.onmessage?.({ data: JSON.stringify({ sequence_id: 1, boot_epoch: "e2" }) }); // epoch reset accepted
    ws1.onmessage?.({ data: "not-valid-json{" });

    expect(receivedSeqs).toEqual([5, 1]);
    expect(errors.some((e) => e.includes("malformed"))).toBe(true);

    // Interrupt connection -> triggers RECONNECTING and schedules reconnect
    ws1.onclose?.();
    expect(statuses[statuses.length - 1]).toBe("RECONNECTING");
    vi.advanceTimersByTime(900);
    expect(MockWebSocket.instances.length).toBe(2);

    client.disconnect();
    expect(statuses[statuses.length - 1]).toBe("DISCONNECTED");
    vi.useRealTimers();
  });

  it("displays stale telemetry warning, disconnected state, and API error alert without faking success", async () => {
    const reportErr = vi.fn();
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        new Response(JSON.stringify({ detail: "Invalid lifecycle transition from STOPPED to RUNNING." }), {
          status: 409,
          headers: { "Content-Type": "application/json" },
        })
      )
    );

    render(
      <SimulationsPage
        backendAvailable={false}
        wsStatus="RECONNECTING"
        telemetryStale={true}
        snapshot={null}
        mapGeometry={null}
        scenarios={[]}
        activeMultiScenarioId="DEFAULT_MUNICH_3UAV"
        trajectories={[]}
        demonstrator={null}
        lastError="Invalid lifecycle transition from STOPPED to RUNNING."
        onClearError={vi.fn()}
        onReportError={reportErr}
        onRefreshNow={vi.fn(async () => {})}
        onLoadDemonstrator={vi.fn(async () => {})}
        onPatchMulti={vi.fn()}
        onPatchTwin={vi.fn()}
      />
    );

    expect(screen.getByText("SESSION: RECONNECTING")).toBeInTheDocument();
    expect(screen.getByRole("alert")).toHaveTextContent(
      "Invalid lifecycle transition from STOPPED to RUNNING."
    );
    expect(screen.getByText(/Backend is disconnected/i)).toBeInTheDocument();

    // Switching to Live Twin Session and attempting action while disconnected keeps buttons disabled
    fireEvent.click(screen.getByRole("button", { name: "Live Twin Session" }));
    expect(screen.getByRole("button", { name: "Start" })).toBeDisabled();
  });

  it("surfaces invalid predictions and rejected safety decisions explicitly in Inspector and Timeline", async () => {
    const badMulti: MultiNetworkSnapshot = {
      sequence_id: 9,
      simulation_time_s: 2.25,
      coord_frame: "munich_enu_m",
      environment_version: "v1",
      gnbs: [
        { gnb_id: "gNB_primary", position: [8.5, 21, 27], max_drones: 2, health: "ONLINE", available: true },
      ],
      ground_truth_entities: [],
      visibility_matrix: {
        UAV_01: { gNB_primary: { status: "NLOS", distance_m: 50, obstructing_building_id: "Alter_Hof" } },
      },
      raw_sensor_observations: [],
      uav_onboard_observations: [],
      suppressed_observation_ids: [],
      fused_tracks: [],
      cooperative_fused_tracks: [
        {
          track_id: "FTRK_0001",
          lifecycle_state: "COASTING",
          estimated_position_m: [10, 70, 14],
          position_std_m: 4.5,
          confidence: 0.42,
          associated_uav_label: "UAV_01",
          valid: true,
        },
      ],
      cooperative_track_counts: { confirmed: 0, coasting: 1 },
      cooperative_decision: {
        timestamp_s: 2.25,
        policy_mode: "phase9_3",
        actions: [
          {
            uav_id: "UAV_01",
            track_id: "FTRK_0001",
            lifecycle_state: "COASTING",
            serving_gnb_id: "gNB_primary",
            serving_beam_idx: 0,
            proposed_action: "SWITCH_LINK",
            approved_action: "MAINTAIN",
            safety_approved: false,
            safety_rejections: ["confidence_below_threshold"],
            estimated_snr_db: 4.2,
            predicted_snr_1s_db: null,
            predicted_blockage_prob: null,
            predicted_degradation_prob: null,
            prediction_valid: false,
            prediction_confidence: 0.2,
            utility_score: 0.1,
            priority_weight: 1.0,
            action_applied: false,
            provenance: "sensor_derived",
          },
        ],
        gnb_loads: { gNB_primary: 1 },
        resource_conflicts_resolved: 0,
        separation_warnings: [],
        degraded_uavs: ["UAV_01"],
        counterfactual_results: [],
        fusion_latency_ms: 1.0,
        allocation_latency_ms: 1.0,
        committed_to_simulation: false,
      },
      phase9_3_commit_status: "NO_OP",
      resource_assignments: [],
      baseline_assignments: [],
      metrics: {
        drone_count: 1,
        active_gnb_count: 1,
        raw_obs_count: 0,
        fused_track_count: 1,
        suppressed_ghost_or_dup_count: 0,
        coordinated_mean_margin_db: 0,
        baseline_mean_margin_db: 0,
        coordinated_max_gnb_load: 1,
        baseline_max_gnb_load: 1,
        congestion_offload_count: 0,
        tick_latency_ms: 2.0,
      },
    };

    const snap = { multi_network: badMulti } as unknown as FullSnapshotResponse;

    render(
      <IntelligenceInspector
        mode="LIVE_MULTI"
        selectedObject={{ kind: "uav", id: "UAV_01" }}
        snapshot={snap}
        multiSnap={badMulti}
        demoFrame={null}
        demonstrator={null}
        telemetryHistory={[]}
        showEvaluationTruth={false}
      />
    );

    expect(screen.getByText("REJECTED")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("tab", { name: "AI Predict" }));
    expect(screen.getByText(/INVALID/)).toBeInTheDocument();
    expect(
      screen.getByText("Prediction unavailable or invalid — fallback/hold safety rules apply.")
    ).toBeInTheDocument();

    fireEvent.click(screen.getByRole("tab", { name: "Optimize" }));
    expect(screen.getByText("SWITCH_LINK")).toBeInTheDocument();
    expect(screen.getByText("MAINTAIN")).toBeInTheDocument();
    expect(screen.getAllByText("REJECTED").length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText("HELD").length).toBeGreaterThanOrEqual(2);
    expect(screen.getByText(/confidence_below_threshold/)).toBeInTheDocument();

    // Verify API 400 error surfaces cleanly on bad obstacle/step action in SimulationsPage
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        new Response(JSON.stringify({ detail: "Obstacle half_extents_m must be > 0.1 m." }), {
          status: 400,
          headers: { "Content-Type": "application/json" },
        })
      )
    );
    const onErr = vi.fn();
    render(
      <SimulationsPage
        backendAvailable={true}
        wsStatus="CONNECTED"
        telemetryStale={true}
        snapshot={snap}
        mapGeometry={{ buildings: [], gnbs: [] }}
        scenarios={[]}
        activeMultiScenarioId="DEFAULT_MUNICH_3UAV"
        trajectories={[]}
        demonstrator={null}
        lastError={null}
        onClearError={vi.fn()}
        onReportError={onErr}
        onRefreshNow={vi.fn(async () => {})}
        onLoadDemonstrator={vi.fn(async () => {})}
        onPatchMulti={vi.fn()}
        onPatchTwin={vi.fn()}
      />
    );
    expect(screen.getByText("TELEMETRY STALE")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Step +0.25s" }));
    await waitFor(() =>
      expect(onErr).toHaveBeenCalledWith(expect.stringContaining("Obstacle half_extents_m"))
    );
  });
});
