import type { HealthResponse } from "../types/health";

export async function fetchHealth(): Promise<HealthResponse> {
  let response: Response;
  try {
    response = await fetch("/api/health");
  } catch {
    throw new Error("The API is not running. Start the backend on port 8010.");
  }

  let payload: unknown;
  try {
    payload = await response.json();
  } catch {
    throw new Error(`The API returned an unreadable response (${response.status}).`);
  }

  if (!isHealthResponse(payload)) {
    throw new Error(`The API returned an unexpected payload (${response.status}).`);
  }

  return payload;
}

function isHealthResponse(value: unknown): value is HealthResponse {
  if (typeof value !== "object" || value === null) {
    return false;
  }
  const record = value as Record<string, unknown>;
  return (
    (record.status === "ok" || record.status === "degraded") &&
    typeof record.service === "string" &&
    Array.isArray(record.checks) &&
    typeof record.database === "object" &&
    record.database !== null
  );
}
