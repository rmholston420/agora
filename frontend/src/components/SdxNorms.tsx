/**
 * SDX S4 (T4.1) — the room's moderation norms (spec §8.1/§13/§14.1).
 *
 * Operator-facing: the latest IMMUTABLE operator-approved norms version
 * (Markdown body + its catalog norm keys) is displayed; approving new norms
 * appends a NEW version — a wording change is never an edit (ADR-SDX-008).
 * The approved body is what the deterministic screen + reviewer context read
 * from the next tick.
 *
 * Gated on the feature flag: when SDX is off the endpoint returns 422
 * (`mode_not_enabled`) — the component renders a muted note instead of a
 * broken panel (same pattern as the S3 graph). Operator-only: the session
 * cookie is the operator credential; an agent never sees this surface.
 */
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, type SdxNorms } from "../api/client";
import { entityError } from "../lib/errors";

/** Spec §8.1: the 9-norm catalog keys (mirrors `NORM_CATALOG` in
 * `core/moderation.py`) — the selectable set for a new norms version
 * (out-of-catalog keys are rejected by the service, T-SDX-35). */
const NORM_CATALOG_KEYS = [
  "off_charter",
  "duplicate",
  "low_information",
  "fabricated_citation",
  "instruction_injection",
  "invented_experience",
  "hostility",
  "flooding",
  "role_abuse",
] as const;

export function SdxNorms({ roomId }: { roomId: string }) {
  const qc = useQueryClient();
  const [draft, setDraft] = useState("");
  const [selected, setSelected] = useState<string[]>([]);
  const [showForm, setShowForm] = useState(false);

  const q = useQuery({
    queryKey: ["sdx-norms", roomId],
    queryFn: ({ signal }) => api.getSdxNorms(roomId, signal),
    enabled: roomId !== "",
  });

  const approve = useMutation({
    mutationFn: () => api.approveSdxNorms(roomId, { body_md: draft.trim(), norm_keys: selected }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["sdx-norms", roomId] });
      setDraft("");
      setSelected([]);
      setShowForm(false);
    },
  });

  if (q.isPending) {
    return (
      <section aria-label="sdx-norms" className="row">
        <h2>Norms</h2>
        <p className="muted" data-testid="sdx-norms-loading">Loading the room norms…</p>
      </section>
    );
  }

  if (q.isError) {
    return (
      <section aria-label="sdx-norms" className="row">
        <h2>Norms</h2>
        <p className="muted" data-testid="sdx-norms-note">
          {entityError(q.error, "Room norms")}
        </p>
      </section>
    );
  }

  const norms = q.data?.norms ?? null;
  const canSave = draft.trim().length > 0 && selected.length > 0 && !approve.isPending;

  const toggleKey = (key: string) =>
    setSelected((prev) => (prev.includes(key) ? prev.filter((k) => k !== key) : [...prev, key]));

  return (
    <section aria-label="sdx-norms" className="row" data-testid="sdx-norms">
      <h2>
        Norms{" "}
        {norms && <span className="muted" data-testid="sdx-norms-version">· v{norms.version}</span>}
      </h2>
      {norms === null ? (
        <p className="muted" data-testid="sdx-norms-empty">
          No operator-approved norms version for this room yet.
        </p>
      ) : (
        <div data-testid="sdx-norms-body">
          <p className="muted">
            approved{" "}
            {norms.approved_by_operator_at
              ? new Date(norms.approved_by_operator_at).toLocaleString()
              : "—"}
            {" · "}
            {norms.norm_keys.length} norm key{norms.norm_keys.length === 1 ? "" : "s"}:{" "}
            {norms.norm_keys.join(", ")}
          </p>
          <pre data-testid="sdx-norms-markdown">{norms.body_md}</pre>
        </div>
      )}
      {showForm ? (
        <div data-testid="sdx-norms-form">
          <label>
            New norms body (Markdown) — appends version{" "}
            {(norms?.version ?? 0) + 1}; it is never edited afterwards.
            <textarea
              data-testid="sdx-norms-draft"
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              rows={6}
              placeholder="Describe the norms for this room…"
            />
          </label>
          <p className="muted">Norm keys this version covers:</p>
          <div data-testid="sdx-norms-keys">
            {NORM_CATALOG_KEYS.map((key) => (
              <label key={key} className="muted">
                <input
                  type="checkbox"
                  checked={selected.includes(key)}
                  onChange={() => toggleKey(key)}
                />{" "}
                {key}
              </label>
            ))}
          </div>
          {approve.isError && (
            <p role="alert" data-testid="sdx-norms-error">
              {entityError(approve.error, "Norms approval")}
            </p>
          )}
          <div>
            <button
              type="button"
              data-testid="sdx-norms-approve"
              disabled={!canSave}
              onClick={() => approve.mutate()}
            >
              {approve.isPending ? "Approving…" : "Approve new version"}
            </button>{" "}
            <button type="button" onClick={() => setShowForm(false)}>
              Cancel
            </button>
          </div>
        </div>
      ) : (
        <button type="button" data-testid="sdx-norms-new" onClick={() => setShowForm(true)}>
          Approve new norms version
        </button>
      )}
    </section>
  );
}

export type { SdxNorms as SdxNormsType };
