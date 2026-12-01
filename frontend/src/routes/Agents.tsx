/**
 * Agents (T4.2): list + create. Agent creation requires a model profile
 * version — the form lists existing profiles and defaults to the first.
 */
import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../api/client";
import { VirtualList } from "../components/VirtualList";
import { ROLES, type ProtocolRole } from "../lib/composition";
import { computeWindow, windowRowCount } from "../lib/virtual";
import { useToastStore } from "../stores/toasts";
import type { components } from "../api/generated/openapi";

type ProfileOut = components["schemas"]["ModelProfileOut"];

/** Virtual list geometry (spec §17.3): fixed-height rows, viewport + overscan. */
const ROW = 32;
const HEIGHT = 480;

export function Agents() {
  const qc = useQueryClient();
  const pushToast = useToastStore((s) => s.push);
  const agents = useQuery({ queryKey: ["agents"], queryFn: ({ signal }) => api.listAgents(signal) });
  const profiles = useQuery({
    queryKey: ["model-profiles"],
    queryFn: ({ signal }) => api.listProfiles(signal),
  });

  const [handle, setHandle] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [role, setRole] = useState<ProtocolRole>("investigator");
  const [instructions, setInstructions] = useState("");
  const [query, setQuery] = useState("");

  // Client-side filter: the backend returns the full list (already cached), so
  // "find one agent" never pays for mounting all 20k rows — VirtualList caps
  // the default case and the search caps the "known handle" case.
  const filtered = useMemo(() => {
    const all = agents.data ?? [];
    const q = query.trim().toLowerCase();
    if (!q) return all;
    return all.filter((a) =>
      `${a.handle} ${a.display_name}`.toLowerCase().includes(q),
    );
  }, [agents.data, query]);

  const profileId = useMemo(() => {
    const list = profiles.data ?? [];
    return list[0]?.current_version_id ?? list[0]?.id ?? null;
  }, [profiles.data]);

  const createMut = useMutation({
    mutationFn: () =>
      api.createAgent({
        handle: handle.trim(),
        display_name: displayName.trim(),
        default_role: role,
        instructions: instructions.trim() || null,
        profile_version_id: profileId,
      }),
    onSuccess: (created) => {
      pushToast(`${created.handle} added`);
      qc.invalidateQueries({ queryKey: ["agents"] });
      setHandle("");
      setDisplayName("");
      setInstructions("");
    },
    onError: (e: Error) => pushToast(e.message, "error"),
  });

  const handleOk = /^[a-z0-9][a-z0-9\-_]{1,63}$/.test(handle.trim());
  const valid = handleOk && displayName.trim().length > 0 && profileId !== null;

  return (
    <main className="card">
      <header className="page-head">
        <div>
          <h1>Participants</h1>
          <p className="page-desc">
            The models that take part in your discussions — who's available, and what each can do.
          </p>
        </div>
      </header>
      {agents.isError ? (
        <p role="alert">Failed to load participants.</p>
      ) : agents.data && agents.data.length > 0 ? (
        <div data-testid="agents-list">
          <div className="row agents-toolbar">
            <input
              data-testid="agent-search"
              placeholder="Filter by handle or name…"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              aria-label="Filter agents"
            />
            <span className="muted" data-testid="agents-count">
              {filtered.length} of {agents.data.length} ·{" "}
              {windowRowCount(computeWindow({ total: filtered.length, scrollTop: 0, viewportHeight: HEIGHT, rowHeight: ROW }))}{" "}
              mounted
            </span>
          </div>
          <div className="agents-grid agents-grid-head">
            <span>Handle</span>
            <span>Display name</span>
            <span>Default role</span>
            <span>Enabled</span>
          </div>
          {filtered.length > 0 ? (
            <VirtualList
              items={filtered}
              rowHeight={ROW}
              height={HEIGHT}
              testId="agents-virtual"
              keyFor={(a) => a.id}
              renderRow={(a) => (
                <div className="agents-grid agents-grid-row">
                  <span data-testid={`agent-${a.handle}`}>
                    <Link to={`/agents/${a.id}`} data-testid={`agent-link-${a.handle}`}>
                      {a.handle}
                    </Link>
                  </span>
                  <span>{a.display_name}</span>
                  <span>{a.default_role}</span>
                  <span>{a.enabled ? "yes" : "no"}</span>
                </div>
              )}
            />
          ) : (
            <p className="muted">No agents match “{query}”.</p>
          )}
        </div>
      ) : agents.data ? (
        <p className="muted">No agents yet.</p>
      ) : (
        <div className="skeleton" aria-hidden="true">
          <div className="skeleton-bar" style={{ width: "100%", marginBottom: 8 }} />
          <div className="skeleton-bar" style={{ width: "95%", marginBottom: 8 }} />
          <div className="skeleton-bar" style={{ width: "90%", marginBottom: 8 }} />
          <div className="skeleton-bar" style={{ width: "85%" }} />
        </div>
      )}

      <section aria-label="create-agent">
        <h2>New agent</h2>
        <label>
          Handle
          <input
            data-testid="agent-handle"
            value={handle}
            onChange={(e) => setHandle(e.target.value)}
            placeholder="e.g. investigator-1"
          />
        </label>
        <label>
          Display name
          <input
            data-testid="agent-display-name"
            value={displayName}
            onChange={(e) => setDisplayName(e.target.value)}
          />
        </label>
        <label>
          Default role
          <select data-testid="agent-role" value={role} onChange={(e) => setRole(e.target.value as ProtocolRole)}>
            {ROLES.filter((r) => r !== "operator").map((r) => (
              <option key={r} value={r}>
                {r}
              </option>
            ))}
          </select>
        </label>
        <label>
          Instructions
          <textarea
            data-testid="agent-instructions"
            value={instructions}
            onChange={(e) => setInstructions(e.target.value)}
            rows={2}
          />
        </label>
        {profiles.data && (profiles.data as ProfileOut[]).length === 0 && (
          <p role="alert" className="muted">
            No model profiles — create one via the API first (POST /api/model-profiles).
          </p>
        )}
        <button
          className="btn btn-primary"
          data-testid="create-agent"
          disabled={!valid || createMut.isPending}
          onClick={() => createMut.mutate()}
        >
          {createMut.isPending ? "creating…" : "Create agent"}
        </button>
        {createMut.isError && (
          <p role="alert" data-testid="agent-error">
            {(createMut.error as Error).message}
          </p>
        )}
      </section>
    </main>
  );
}
