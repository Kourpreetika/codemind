export type HealthStatus = "ok" | "degraded";

export interface HealthCheck {
  name: string;
  ok: boolean;
  detail: string;
}

export interface DatabaseHealth {
  connected: boolean;
  postgres_version: string | null;
  pgvector: boolean;
  pgvector_version: string | null;
  embedding_dimensions: number | null;
  embedding_dimensions_match: boolean;
  tables: Record<string, boolean>;
}

export interface HealthResponse {
  status: HealthStatus;
  service: string;
  version: string;
  phase: number;
  checks: HealthCheck[];
  database: DatabaseHealth;
}
