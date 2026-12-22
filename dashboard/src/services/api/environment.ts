import { apiRequest } from "./client";
import type {
  MapGeometryResponse,
  MultiNetworkSnapshot,
  MultiScenarioPreset,
} from "../../types/aethersense";

export function getMapGeometry(): Promise<MapGeometryResponse> {
  return apiRequest<MapGeometryResponse>("/api/map/geometry");
}

export function getMultiNetworkScenarios(): Promise<{
  active_scenario_id: string;
  scenarios: MultiScenarioPreset[];
}> {
  return apiRequest("/api/network/multi/scenarios");
}

export function resetMultiNetworkScenario(payload: {
  scenario_id?: string;
  fleet_size?: number;
  seed?: number;
} = {}): Promise<MultiNetworkSnapshot> {
  return apiRequest<MultiNetworkSnapshot>("/api/network/multi/reset", {
    method: "POST",
    body: payload,
  });
}

export function addMultiNetworkObstacle(payload: {
  obstacle_id: string;
  center_m: [number, number, number];
  half_extents_m?: [number, number, number];
}): Promise<MultiNetworkSnapshot> {
  return apiRequest<MultiNetworkSnapshot>("/api/network/multi/obstacles", {
    method: "POST",
    body: payload,
  });
}

export function removeMultiNetworkObstacle(obstacle_id: string): Promise<MultiNetworkSnapshot> {
  return apiRequest<MultiNetworkSnapshot>(
    `/api/network/multi/obstacles/${encodeURIComponent(obstacle_id)}`,
    { method: "DELETE" }
  );
}
