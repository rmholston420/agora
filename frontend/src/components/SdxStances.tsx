/**
 * SDX S2 (T2.x) — stances toward a target (spec §13 / §6.3): the target's
 * current stances + full revision history. The operator console reads the full
 * sealed payload (the agent-facing read is the context builder, not this
 * surface). ``kind`` is one of proposal_version | thread | hypothesis_post.
 */
import { useQuery } from "@tanstack/react-query";
import { api } from "../api/client";

export function SdxStances({
  targetKind,
  targetId,
  roomId,
}: {
  targetKind: string;
  targetId: string;
  roomId?: string;
}) {
  const stances = useQuery({
    queryKey: ["social", "stances", targetKind, targetId, roomId ?? ""],
    queryFn: ({ signal }) => api.getSdxStances(targetKind, targetId, signal),
  });

  if (stances.isLoading) {
    return (
      <div className="sdx-stances" data-testid="sdx-stances" data-target={targetId}>
        <p className="muted">Loading stances…</p>
      </div>
    );
  }
  if (stances.error) {
    return (
      <div className="sdx-stances" data-testid="sdx-stances" data-target={targetId}>
        <p className="muted" data-testid="sdx-stances-note">
          {stances.error instanceof Error ? stances.error.message : "Failed to load stances."}
        </p>
      </div>
    );
  }
  const data = stances.data!;
  return (
    <div className="sdx-stances" data-testid="sdx-stances" data-target={targetId}>
      <h3 data-testid="sdx-stances-heading">
        Stances{" "}
        <span className="muted" data-testid="sdx-stances-count">
          {data.stances.length}
        </span>
      </h3>
      {data.stances.length === 0 ? (
        <p className="muted" data-testid="sdx-stances-empty">
          No stances recorded toward this {targetKind}.
        </p>
      ) : (
        <ul data-testid="sdx-stances-list">
          {data.stances.map((s) => (
            <li key={s.stance_id} data-testid={`sdx-stance-${s.stance_id}`} data-visibility={s.visibility}>
              <strong>{s.agent_id}</strong>{" "}
              <span className={`stance-chip stance-${s.position === "support" ? "support" : s.position === "oppose" ? "oppose" : "other"}`}>
                {s.position}
              </span>{" "}
              <span className="muted">conf {s.confidence.toFixed(2)}</span>
              {s.role_context && <span className="muted"> · {s.role_context}</span>}
              {s.visibility === "sealed" ? (
                <span className="muted" data-testid={`sdx-stance-${s.stance_id}-sealed`}>
                  · sealed (not yet revealed)
                </span>
              ) : (
                s.rationale && <span> · {s.rationale}</span>
              )}
              {s.evidence_refs.length > 0 && (
                <span className="muted"> · {s.evidence_refs.length} evidence</span>
              )}
              {s.revisions.length > 0 && (
                <details data-testid={`sdx-stance-${s.stance_id}-revisions`}>
                  <summary>
                    {s.revisions.length} revision{s.revisions.length > 1 ? "s" : ""}
                  </summary>
                  <ul>
                    {s.revisions.map((r) => (
                      <li key={r.revision_id} data-unjustified={r.unjustified_shift}>
                        {r.position} · conf {r.confidence.toFixed(2)}
                        {r.change_basis && <span className="muted"> · {r.change_basis}</span>}
                        {r.unjustified_shift && (
                          <span className="stance-chip stance-oppose" data-testid={`revision-shift-${r.revision_id}`}>
                            unjustified
                          </span>
                        )}
                      </li>
                    ))}
                  </ul>
                </details>
              )}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
