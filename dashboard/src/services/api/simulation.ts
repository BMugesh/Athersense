import { apiRequest } from "./client";
import type { SimulationStatusResponse, TrajectorySummary } from "../../types/aethersense";

export function getSimulationStatus(): Promise<SimulationStatusResponse> {
  return apiRequest<SimulationStatusResponse>("/api/simulation/status");
}

export function startSimulation(payload: {
  mode: "replay" | "new_simulation" | "prediction_only" | "predictive_control" | "reactive_control";
  trajectory_id?: string;
  playback_interval_s?: number;
  auto_advance?: boolean;
  custom_waypoints?: number[][];
  dt_s?: number;
}): Promise<SimulationStatusResponse> {
  return apiRequest<SimulationStatusResponse>("/api/simulation/start", {
    method: "POST",
    body: payload,
  });
}

export function stopSimulation(): Promise<SimulationStatusResponse> {
  return apiRequest<SimulationStatusResponse>("/api/simulation/stop", {
    method: "POST",
  });
}

export function seekSimulation(step_index: number): Promise<Record<string, unknown>> {
  return apiRequest<Record<string, unknown>>("/api/simulation/seek", {
    method: "POST",
    body: { step_index },
  });
}

export function getTrajectories(): Promise<{
  active_trajectory_id: string;
  trajectories: TrajectorySummary[];
}> {
  return apiRequest("/api/trajectories");
}
