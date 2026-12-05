import type { StatsResponse } from "../types/repository";
import { readError } from "./http";

export async function fetchStats(): Promise<StatsResponse> {
  const response = await fetch("/api/stats");
  if (!response.ok) {
    throw new Error(await readError(response));
  }
  return (await response.json()) as StatsResponse;
}
