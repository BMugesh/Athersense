import { apiRequest } from "./client";
import type { FullSnapshotResponse, MultiNetworkSnapshot } from "../../types/aethersense";

export function getSnapshot(): Promise<FullSnapshotResponse> {
  return apiRequest<FullSnapshotResponse>("/api/snapshot");
}

export function getMultiNetworkState(): Promise<MultiNetworkSnapshot> {
  return apiRequest<MultiNetworkSnapshot>("/api/network/multi");
}

export function stepMultiNetwork(
  dt_s = 0.25,
  include_clutter_ghost = false
): Promise<MultiNetworkSnapshot> {
  return apiRequest<MultiNetworkSnapshot>("/api/network/multi/step", {
    method: "POST",
    body: { dt_s, include_clutter_ghost },
  });
}

export function commandMultiNetworkDrone(payload: {
  command_type:
    | "SET_WAYPOINT"
    | "SET_VELOCITY"
    | "CHANGE_SPEED"
    | "PAUSE_ENTITY"
    | "RESUME_ENTITY"
    | "RESET_ENTITY"
    | "STOP_ENTITY"
    | "SET_ALTITUDE";
  entity_id: string;
  target_pos?: [number, number, number];
  velocity?: [number, number, number];
  speed_mps?: number;
  altitude_m?: number;
  smooth_turn?: boolean;
}): Promise<{ command: Record<string, unknown>; state: MultiNetworkSnapshot }> {
  return apiRequest("/api/network/multi/command", {
    method: "POST",
    body: payload,
  });
}

export function setMultiNetworkGnbHealth(
  gnb_id: string,
  health: "ONLINE" | "DEGRADED" | "OUTAGE"
): Promise<MultiNetworkSnapshot> {
  return apiRequest<MultiNetworkSnapshot>("/api/network/multi/gnb_health", {
    method: "POST",
    body: { gnb_id, health },
  });
}

export function spawnMultiNetworkDrone(payload: {
  entity_id: string;
  start_pos: [number, number, number];
  waypoint_pos?: [number, number, number];
  duration_s?: number;
  priority?: "EMERGENCY" | "HIGH" | "NOMINAL";
}): Promise<MultiNetworkSnapshot> {
  return apiRequest<MultiNetworkSnapshot>("/api/network/multi/spawn", {
    method: "POST",
    body: payload,
  });
}

export function despawnMultiNetworkDrone(entity_id: string): Promise<MultiNetworkSnapshot> {
  return apiRequest<MultiNetworkSnapshot>("/api/network/multi/despawn", {
    method: "POST",
    body: { entity_id },
  });
}

export function getExperimentsSummary(): Promise<{
  dataset_quality: Record<string, unknown>;
  ml_evaluation: Record<string, unknown>;
  controller_evaluation: Record<string, unknown>;
  model_metadata: Record<string, unknown>;
}> {
  return apiRequest("/api/experiments/summary");
}
