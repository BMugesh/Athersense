import { apiRequest } from "./client";
import type {
  ChannelHistoryPoint,
  ChannelMeasurementResponse,
  ControllerStatusResponse,
  PredictionResponse,
} from "../../types/aethersense";

export function getLatestPrediction(): Promise<PredictionResponse> {
  return apiRequest<PredictionResponse>("/api/predictions/latest");
}

export function getChannelCurrent(): Promise<ChannelMeasurementResponse> {
  return apiRequest<ChannelMeasurementResponse>("/api/channel/current");
}

export function getChannelHistory(): Promise<{
  trajectory_id: string;
  history: ChannelHistoryPoint[];
}> {
  return apiRequest("/api/channel/history");
}

export function getControllerStatus(): Promise<ControllerStatusResponse> {
  return apiRequest<ControllerStatusResponse>("/api/controller/status");
}

export function getControllerDecisions(): Promise<{
  decisions: Array<Record<string, unknown>>;
}> {
  return apiRequest("/api/controller/decisions");
}

export function getNetworkEvents(): Promise<{
  events: Array<{
    timestamp_s: number;
    severity: string;
    event_type: string;
    message: string;
  }>;
}> {
  return apiRequest("/api/network/events");
}

export function getAgentReport(): Promise<Record<string, unknown>> {
  return apiRequest("/api/agents/report");
}
