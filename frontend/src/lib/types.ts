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

/** §18.1 run closure (T4.6) — the persisted, deterministic gap report.
 * `report` carries the six §18.1 sections; keys round-trip sorted from JSONB. */
export interface RunSynthesis {
  run_id: string;
  room_id: string;
  phase: string;
  stop_reason: string | null;
  partial: boolean;
  report: Record<string, string[]>;
  created_at: string;
}
