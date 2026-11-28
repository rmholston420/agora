/**
 * Agents (T4.2): list + create. Agent creation requires a model profile
 * version — the form lists existing profiles and defaults to the first.
 */
import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../api/client";
import { ROLES, type ProtocolRole } from "../lib/composition";
import type { components } from "../api/generated/openapi";

type AgentOut = components["schemas"]["AgentOut"];
type ProfileOut = components["schemas"]["ModelProfileOut"];

export function Agents() {
  const qc = useQueryClient();
  const agents = useQuery({ queryKey: ["agents"], queryFn: ({ signal }) => api.listAgents(signal) });
  const profiles = useQuery({
    queryKey: ["model-profiles"],
    queryFn: ({ signal }) => api.listProfiles(signal),
  });

  const [handle, setHandle] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [role, setRole] = useState<ProtocolRole>("investigator");
  const [instructions, setInstructions] = useState("");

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
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["agents"] });
      setHandle("");
      setDisplayName("");
      setInstructions("");
    },
  });

  const handleOk = /^[a-z0-9][a-z0-9\-_]{1,63}$/.test(handle.trim());
  const valid = handleOk && displayName.trim().length > 0 && profileId !== null;

  return (
    <main className="card">
      <h1>Agents</h1>
      {agents.isError ? (
        <p role="alert">Failed to load agents.</p>
      ) : agents.data && agents.data.length > 0 ? (
        <table className="list" data-testid="agents-list">
          <thead>
            <tr>
              <th>Handle</th>
              <th>Display name</th>
              <th>Default role</th>
              <th>Enabled</th>
            </tr>
          </thead>
          <tbody>
            {(agents.data as AgentOut[]).map((a) => (
              <tr key={a.id}>
                <td data-testid={`agent-${a.handle}`}>
                  <Link to={`/agents/${a.id}`} data-testid={`agent-link-${a.handle}`}>
                    {a.handle}
                  </Link>
                </td>
                <td>{a.display_name}</td>
                <td>{a.default_role}</td>
                <td>{a.enabled ? "yes" : "no"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : (
        <p className="muted">{agents.data ? "No agents yet." : "loading…"}</p>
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
