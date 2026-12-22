import { apiRequest } from "./client";
import type { SensingStatusResponse } from "../../types/aethersense";

export function getSensingStatus(): Promise<SensingStatusResponse> {
  return apiRequest<SensingStatusResponse>("/api/sensing/status");
}

export function selectSensingDemo(
  demo_id: string,
  step_index?: number
): Promise<SensingStatusResponse> {
  return apiRequest<SensingStatusResponse>("/api/sensing/demo", {
    method: "POST",
    body: { demo_id, step_index },
  });
}

export function getOrchestrationState(): Promise<Record<string, unknown>> {
  return apiRequest("/api/orchestration/state");
}

export function getOrchestrationDecisions(limit = 50): Promise<{
  available: boolean;
  active_scenario_id: string;
  execution_mode?: string;
  decisions: Array<Record<string, unknown>>;
}> {
  return apiRequest(`/api/orchestration/decisions?limit=${encodeURIComponent(limit)}`);
}

export function setOrchestrationMode(payload: {
  execution_mode?: "dry_run" | "advisory_only" | "controlled_auto";
  scenario_id?: string;
}): Promise<Record<string, unknown>> {
  return apiRequest("/api/orchestration/mode", {
    method: "POST",
    body: payload,
  });
}

export function getOrchestrationBenchmark(): Promise<Record<string, unknown>> {
  return apiRequest("/api/orchestration/benchmark");
}
