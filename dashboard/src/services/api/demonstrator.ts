import { apiRequest } from "./client";
import type { Phase94DemonstratorResponse } from "../../types/aethersense";

export function getPhase94Demonstrator(): Promise<Phase94DemonstratorResponse> {
  return apiRequest<Phase94DemonstratorResponse>("/api/phase9_4/demonstrator", {
    timeoutMs: 12000,
  });
}
