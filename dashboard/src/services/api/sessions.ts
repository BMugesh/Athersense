import { apiRequest } from "./client";
import type { HealthResponse, TwinSessionSummary } from "../../types/aethersense";

export function getHealth(signal?: AbortSignal): Promise<HealthResponse> {
  return apiRequest<HealthResponse>("/api/health", { timeoutMs: 2500, retries: 0, signal });
}

export function getTwinSession(): Promise<TwinSessionSummary> {
  return apiRequest<TwinSessionSummary>("/api/twin/session");
}

export function startTwinSession(): Promise<TwinSessionSummary> {
  return apiRequest<TwinSessionSummary>("/api/twin/start", { method: "POST" });
}

export function pauseTwinSession(): Promise<TwinSessionSummary> {
  return apiRequest<TwinSessionSummary>("/api/twin/pause", { method: "POST" });
}

export function resumeTwinSession(): Promise<TwinSessionSummary> {
  return apiRequest<TwinSessionSummary>("/api/twin/resume", { method: "POST" });
}

export function stopTwinSession(): Promise<TwinSessionSummary> {
  return apiRequest<TwinSessionSummary>("/api/twin/stop", { method: "POST" });
}

export function stepTwinSession(dt_s = 0.25): Promise<TwinSessionSummary> {
  return apiRequest<TwinSessionSummary>("/api/twin/step", {
    method: "POST",
    body: { dt_s },
  });
}

export function resetTwinSession(payload: {
  mode?: "PAIRED_CACHE_LIVE" | "INTERACTIVE_GEOMETRIC_TWIN";
  scenario_id?: string;
  execution_mode?: "dry_run" | "advisory_only" | "controlled_auto";
  fault_seed?: number;
  fault_preset?: string;
} = {}): Promise<TwinSessionSummary> {
  return apiRequest<TwinSessionSummary>("/api/twin/reset", {
    method: "POST",
    body: payload,
  });
}

export function injectTwinFault(payload: {
  fault_type: string;
  start_time_s?: number;
  duration_s?: number;
  target_entity?: string;
  snr_penalty_db?: number;
  delay_s?: number;
  seed?: number;
}): Promise<Record<string, unknown>> {
  return apiRequest<Record<string, unknown>>("/api/twin/fault", {
    method: "POST",
    body: payload,
  });
}

export function requestTwinVerification(reason = "ui_operator"): Promise<{
  queued: boolean;
  job: Record<string, unknown> | null;
}> {
  return apiRequest("/api/twin/verify", {
    method: "POST",
    body: { reason },
  });
}

export function sendTwinCommand(payload: {
  command_type:
    | "SET_WAYPOINT"
    | "SET_VELOCITY"
    | "SET_ACCELERATION"
    | "CHANGE_SPEED"
    | "PAUSE_ENTITY"
    | "RESUME_ENTITY"
    | "RESET_ENTITY"
    | "STOP_ENTITY"
    | "SET_ALTITUDE";
  entity_id?: string;
  target_pos?: [number, number, number];
  velocity?: [number, number, number];
  speed_mps?: number;
  altitude_m?: number;
  smooth_turn?: boolean;
  clear_existing_queue?: boolean;
}): Promise<TwinSessionSummary> {
  return apiRequest<TwinSessionSummary>("/api/twin/command", {
    method: "POST",
    body: payload,
  });
}
