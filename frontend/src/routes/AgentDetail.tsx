/**
 * Agent detail (§17.1 `/agents/:id`): read one agent (getAgent) and edit it
 * (patchAgent — §16.2: an instruction change creates a NEW immutable
 * version; the CAS `expected_version` guards concurrent edits).
 */
import { useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../api/client";
import { entityError } from "../lib/errors";
import { filteredCapped, OPTION_CAP } from "../lib/combobox";
import type { components } from "../api/generated/openapi";

type AgentOut = components["schemas"]["AgentOut"];

export function AgentDetail() {
  const { agentId = "" } = useParams();
  const qc = useQueryClient();
  const agent = useQuery({ queryKey: ["agent", agentId], queryFn: ({ signal }) => api.getAgent(agentId, signal) });
  const profiles = useQuery({ queryKey: ["model-profiles"], queryFn: ({ signal }) => api.listProfiles(signal) });

  const [displayName, setDisplayName] = useState<string | null>(null);
  const [instructions, setInstructions] = useState<string | null>(null);
  const [enabled, setEnabled] = useState<boolean | null>(null);
  const [profileVersionId, setProfileVersionId] = useState<string | null>(null);
  const [profileQuery, setProfileQuery] = useState("");
  const [versionConflict, setVersionConflict] = useState(false);

  // P1: the profile list is unbounded (each profile → 2 options). Render a
  // bounded default and let a search field narrow it; the currently-selected
  // version is always kept visible so the controlled <select> never loses its
  // value to the cap.
  const profileOptions = useMemo(() => {
    const all = (profiles.data ?? []).flatMap((p) =>
      [p.current_version_id ?? null, p.id]
        .map((id, i) =>
          id ? { key: `${p.id}-${i}`, id, label: `profile ${p.name} (${i === 0 ? "current" : p.id.slice(0, 8)})` } : null,
        )
        .filter((x): x is { key: string; id: string; label: string } => x !== null),
    );
    const capped = filteredCapped(all, profileQuery, (o) => o.label, OPTION_CAP);
    if (profileVersionId !== null && profileVersionId !== "" && !capped.some((o) => o.id === profileVersionId)) {
      const cur = all.find((o) => o.id === profileVersionId);
      if (cur) capped.push(cur);
    }
    return capped;
  }, [profiles.data, profileQuery, profileVersionId]);

  const patchMut = useMutation({
    mutationFn: () =>
      api.patchAgent(agentId, {
        display_name: displayName ?? undefined,
        instructions: instructions ?? undefined,
        enabled: enabled ?? undefined,
        profile_version_id: profileVersionId ?? undefined,
        // CAS only guards instruction edits (§16.2: the backend compares the
        // CURRENT INSTRUCTION VERSION NUMBER). Left null for other fields — a
        // non-null value there would spuriously conflict.
        expected_version: instructions !== null ? (agent.data?.current_instruction_version ?? null) : null,
      }),
    onSuccess: () => {
      setVersionConflict(false);
      void qc.invalidateQueries({ queryKey: ["agent", agentId] });
      void qc.invalidateQueries({ queryKey: ["agents"] });
      setDisplayName(null);
      setInstructions(null);
      setEnabled(null);
      setProfileVersionId(null);
    },
    onError: (err) => {
      // U20: a 409 means the instruction version moved under this edit
      // (CAS). The raw error is not actionable — surface the conflict and
      // refetch so the operator re-applies against the current version.
      if ((err as { status?: number } | null)?.status === 409) {
        setVersionConflict(true);
        void qc.invalidateQueries({ queryKey: ["agent", agentId] });
      }
    },
  });

  if (agent.isError) {
    return (
      <main className="card">
        <h1>Agent</h1>
        <p role="alert" data-testid="agent-detail-error">{entityError(agent.error, "Agent")}</p>
        <Link to="/agents" data-testid="back-to-agents">← agents</Link>
      </main>
    );
  }

  const a = agent.data as AgentOut | undefined;
  const dirty = displayName !== null || instructions !== null || enabled !== null || profileVersionId !== null;

  return (
    <main className="card" data-testid="agent-detail">
      <h1>
        {a?.handle ?? "…"} <span className="muted">· {a?.display_name}</span>
      </h1>
      {a && (
        <dl className="agent-facts" data-testid="agent-facts">
          <div>
            <dt>id</dt>
            <dd>
              <code>{a.id}</code>
            </dd>
          </div>
          <div>
            <dt>default role</dt>
            <dd>{a.default_role}</dd>
          </div>
          <div>
            <dt>enabled</dt>
            <dd data-testid="agent-enabled">{a.enabled ? "yes" : "no"}</dd>
          </div>
          <div>
            <dt>instruction version</dt>
            <dd>
              <code>{a.current_instruction_version ?? "none"}</code>
              {a.instruction_sha256 ? <span className="muted"> · sha {a.instruction_sha256.slice(0, 12)}</span> : null}
            </dd>
          </div>
          <div>
            <dt>profile version</dt>
            <dd>
              <code>{a.profile_version_id ?? "none"}</code>
            </dd>
          </div>
          <div>
            <dt>tool permissions</dt>
            <dd>
              <pre data-testid="agent-permissions" style={{ whiteSpace: "pre-wrap" }}>
                {JSON.stringify(a.tool_permissions, null, 2)}
              </pre>
            </dd>
          </div>
        </dl>
      )}

      <section aria-label="edit-agent">
        <h2>Edit</h2>
        <p className="muted">
          An instruction change creates a new immutable version (§16.2); a CAS conflict surfaces a version error
          rather than overwriting.
        </p>
        <label>
          Display name
          <input
            data-testid="agent-display-name"
            value={displayName ?? a?.display_name ?? ""}
            onChange={(e) => setDisplayName(e.target.value.trim() || null)}
          />
        </label>
        <label>
          Instructions
          {a?.current_instruction_version && (
            <span className="muted"> — editing replaces version {a.current_instruction_version}</span>
          )}
          <textarea
            data-testid="agent-instructions"
            rows={4}
            value={instructions ?? ""}
            placeholder={
              a?.current_instruction_version
                ? "(empty — leave blank to keep the current instruction; typing here REPLACES it and creates a new version)"
                : "(no instruction yet — optional)"
            }
            onChange={(e) => setInstructions(e.target.value)}
          />
        </label>
        <label>
          Enabled
          <select
            data-testid="agent-enabled-select"
            value={enabled === null ? (a?.enabled ? "yes" : "no") : enabled ? "yes" : "no"}
            onChange={(e) => setEnabled(e.target.value === "yes")}
          >
            <option value="yes">yes</option>
            <option value="no">no</option>
          </select>
        </label>
        <label>
          Profile version
          {profiles.data && (profiles.data as unknown[]).length > OPTION_CAP && (
            <span className="muted"> — type to narrow {profiles.data.length} profiles</span>
          )}
          <input
            data-testid="agent-profile-search"
            value={profileQuery}
            onChange={(e) => setProfileQuery(e.target.value)}
            placeholder="Filter profiles by name…"
            aria-label="Filter profiles"
            style={{ maxWidth: 280 }}
          />
          <select
            data-testid="agent-profile-select"
            value={profileVersionId ?? a?.profile_version_id ?? ""}
            onChange={(e) => setProfileVersionId(e.target.value || null)}
          >
            <option value="">(unchanged)</option>
            {profileOptions.map((o) => (
              <option key={o.key} value={o.id}>
                {o.label}
              </option>
            ))}
          </select>
        </label>
        <button
          type="button"
          data-testid="agent-save"
          disabled={!dirty || patchMut.isPending}
          onClick={() => patchMut.mutate()}
        >
          {patchMut.isPending ? "saving…" : "Save"}
        </button>
        {versionConflict && (
          <p role="alert" data-testid="agent-version-conflict">
            The instruction was changed by someone else since you started
            editing, so your edit was not saved. The latest version is loaded
            below — re-apply your changes and save again.
            <button
              type="button"
              data-testid="agent-reload-latest"
              onClick={() => {
                setVersionConflict(false);
                setDisplayName(null);
                setInstructions(null);
                setEnabled(null);
                setProfileVersionId(null);
              }}
            >
              Discard my edits and show the latest version
            </button>
          </p>
        )}
        {patchMut.isError && !versionConflict && (
          <p role="alert" data-testid="agent-patch-error">
            {(patchMut.error as Error).message}
          </p>
        )}
        {patchMut.isSuccess && <p className="muted" data-testid="agent-patch-ok">Saved.</p>}
      </section>

      <p>
        <Link to="/agents" data-testid="back-to-agents">
          ← agents
        </Link>
      </p>
    </main>
  );
}
