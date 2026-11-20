/** Envelope + core payload types (mirrors backend `agora.core`; spec §16). */

export interface Envelope<T> {
  id: string; // UUIDv7
  type: string; // wire-visible event type — never renamed
  at: string; // ISO-8601
  data: T;
}

export type HealthStatus = {
  status: "ok" | "degraded";
  env: string;
  model_fake: boolean;
  search_provider: string;
  database: string;
};

export interface VersionInfo {
  name: string;
  version: string;
}
