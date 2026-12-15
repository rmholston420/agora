/**
 * ADR-SDX-002: declared model lineage (spec §21.5). Read-only. The console
 * MUST show the family as DECLARED, not verified (ADR-SDX-002) — there is no
 * verification path, so the badge says exactly that.
 */
import { useQuery } from "@tanstack/react-query";
import { api } from "../api/client";

export function ModelLineages() {
  const lineages = useQuery({
    queryKey: ["model-lineages"],
    queryFn: ({ signal }) => api.getModelLineages(signal),
    retry: false,
  });

  return (
    <section aria-label="model-lineages" className="row lineage-section" data-testid="lineages-section">
      <h2>
        Model lineage{" "}
        <span className="muted" data-testid="lineages-count">
          {lineages.data ? `${lineages.data.total} declared` : ""}
        </span>
      </h2>
      <p className="muted">
        Declared identity per profile version (family / weights / quant / runtime). DECLARED, not
        verified (ADR-SDX-002).
        {lineages.data && lineages.data.count < lineages.data.total && (
          <span data-testid="lineages-limited"> showing newest {lineages.data.count}</span>
        )}
      </p>
      {lineages.isLoading ? (
        <p className="muted">Loading lineage…</p>
      ) : lineages.isError ? (
        <p className="muted" data-testid="lineages-note">
          {lineages.error instanceof Error ? lineages.error.message : "Failed to load lineage."}
        </p>
      ) : lineages.data!.items.length === 0 ? (
        <p className="muted" data-testid="lineages-empty">
          No lineage declared yet.
        </p>
      ) : (
        <ul data-testid="lineages-list">
          {lineages.data!.items.map((l) => (
            <li key={l.profile_version_id} data-testid={`lineage-${l.profile_version_id}`} data-declared={l.declared}>
              <strong>{l.profile_name}</strong>{" "}
              <span className="muted">v{l.profile_version}</span> ·{" "}
              <span data-testid={`lineage-${l.profile_version_id}-family`}>{l.family}</span>{" "}
              <span className="muted">{l.quant} · {l.runtime}</span> ·{" "}
              <code>{l.weights_id}</code>{" "}
              {l.system_prompt_hash && <span className="muted">· sys {l.system_prompt_hash.slice(0, 8)}</span>}{" "}
              <span className="muted">· {l.sampling_class}</span>{" "}
              <span className="muted" data-testid={`lineage-${l.profile_version_id}-fingerprint`}>
                · fp {l.fingerprint}
              </span>{" "}
              <span className="stance-chip stance-other" data-testid={`lineage-${l.profile_version_id}-badge`}>
                DECLARED
              </span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
