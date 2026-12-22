import { apiRequest } from "./client";
import type {
  IndoorBenchmarkReport,
  IndoorCatalogResponse,
  IndoorStateResponse,
  Phase12To19Response,
  StoredExperimentRecord,
  UavResearchArtifactsResponse,
} from "../../types/indoor";

export function getIndoorCatalog(): Promise<IndoorCatalogResponse> {
  return apiRequest<IndoorCatalogResponse>("/api/indoor/catalog");
}

export function getIndoorState(): Promise<IndoorStateResponse> {
  return apiRequest<IndoorStateResponse>("/api/indoor/state");
}

export function startIndoorSimulation(): Promise<IndoorStateResponse> {
  return apiRequest<IndoorStateResponse>("/api/indoor/start", { method: "POST" });
}

export function pauseIndoorSimulation(): Promise<IndoorStateResponse> {
  return apiRequest<IndoorStateResponse>("/api/indoor/pause", { method: "POST" });
}

export function resumeIndoorSimulation(): Promise<IndoorStateResponse> {
  return apiRequest<IndoorStateResponse>("/api/indoor/resume", { method: "POST" });
}

export function stopIndoorSimulation(): Promise<IndoorStateResponse> {
  return apiRequest<IndoorStateResponse>("/api/indoor/stop", { method: "POST" });
}

export function resetIndoorSimulation(payload: {
  layout_id?: string;
  scenario_type?: string;
  horizon_s?: number;
  seed?: number;
  total_steps?: number;
  dt_s?: number;
  use_prediction?: boolean;
  enable_safety_gate?: boolean;
  include_reflections?: boolean;
  packet_drop_prob?: number;
  simulate_switch_failure?: boolean;
  interference_dbm?: number | null;
}): Promise<IndoorStateResponse> {
  return apiRequest<IndoorStateResponse>("/api/indoor/reset", {
    method: "POST",
    body: payload,
  });
}

export function stepIndoorSimulation(steps = 1): Promise<IndoorStateResponse> {
  return apiRequest<IndoorStateResponse>("/api/indoor/step", {
    method: "POST",
    body: { steps },
  });
}

export function updateIndoorConfig(payload: {
  horizon_s?: number;
  use_prediction?: boolean;
  enable_safety_gate?: boolean;
  include_reflections?: boolean;
  packet_drop_prob?: number;
  simulate_switch_failure?: boolean;
  interference_dbm?: number | null;
  clear_interference?: boolean;
}): Promise<IndoorStateResponse> {
  return apiRequest<IndoorStateResponse>("/api/indoor/config", {
    method: "POST",
    body: payload,
  });
}

export function getIndoorBenchmark(): Promise<IndoorBenchmarkReport> {
  return apiRequest<IndoorBenchmarkReport>("/api/indoor/benchmark");
}

export function getUavResearchArtifacts(): Promise<UavResearchArtifactsResponse> {
  return apiRequest<UavResearchArtifactsResponse>("/api/research/uav-artifacts");
}

export function getPhase12To19Artifacts(): Promise<Phase12To19Response> {
  return apiRequest<Phase12To19Response>("/api/research/phase12-19");
}

export function listStoredExperiments(domain?: string): Promise<{ count: number; experiments: StoredExperimentRecord[] }> {
  const qs = domain ? `?domain=${encodeURIComponent(domain)}` : "";
  return apiRequest<{ count: number; experiments: StoredExperimentRecord[] }>(`/api/research/experiments${qs}`);
}
