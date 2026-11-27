/**
 * Forum console (SOC-10 10e, spec §17.2): the operator surface for an
 * `open_forum` room — forum status + the non-additive scope report (10a),
 * proposals + ballot tallies (10b), and the research launch lifecycle +
 * publications (10c/10d).
 *
 * Follows the `Forum` pattern: server state lives in TanStack Query, the room
 * stream's social events are the live-invalidation signal (REST stays
 * authoritative — a replayed event can never double-insert). Rendering is
 * sanitized/plain-text only (no raw HTML); ids are short-cropped for display.
 */
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import {
  api,
  type BallotTally,
  type ForumRoomSummary,
  type ProposalDetail,
  type ResearchPublicationOut,
} from "../../api/client";
import {
  BALLOT_CHOICE_LABELS,
  DISCUSSION_STATES,
  LAUNCH_STATUS_LABELS,
  PROPOSAL_STATE_LABELS,
  PUBLICATION_STATE_LABELS,
  RESEARCH_ROLES,
  SOCIAL_INVALIDATING_EVENTS,
  socialBallotKey,
  socialLaunchesKey,
  socialProposalKey,
  socialProposalsKey,
  socialPublicationsKey,
  socialRootKey,
  socialScopeReportKey,
} from "./forum-console-model";

export interface ForumConsoleFeed {
  /** The room stream's latest events (RoomDetail passes its cache slice). */
  events: { event_type: string; id: string }[];
}

export interface ForumMember {
  agent_id: string;
  handle: string | null;
}

const short = (id: string | null | undefined, n = 8): string => (id ? id.slice(0, n) : "—");

/** Seed the research composition (first 3 members → inv/aud/syn) once. */
function seedRoles(members: ForumMember[]): Record<string, string> {
  const m: Record<string, string> = {};
  members.slice(0, RESEARCH_ROLES.length).forEach((member, i) => {
    m[member.agent_id] = RESEARCH_ROLES[i];
  });
  return m;
}

/** Invalidate every console projection on a new social event (idempotent). */
function useSocialInvalidation(roomId: string, feed: ForumConsoleFeed) {
  const qc = useQueryClient();
  // Keep the LAST matching event (Forum house pattern): each new append changes
  // newestId → the effect fires once per new event. REST stays authoritative —
  // the event is only the invalidation signal, so replay can't double-insert.
  const newestInvalidating = feed.events.reduce<{ event_type: string; id: string } | null>(
    (acc, e) => (SOCIAL_INVALIDATING_EVENTS.has(e.event_type) ? e : acc),
    null,
  );
  const newestId = newestInvalidating?.id ?? null;
  useEffect(() => {
    if (newestId === null) return;
    void qc.invalidateQueries({ queryKey: socialRootKey(roomId) });
  }, [qc, roomId, newestId]);
}

export function ForumConsole({
  roomId,
  feed,
  members,
}: {
  roomId: string;
  feed: ForumConsoleFeed;
  members: ForumMember[];
}) {
  useSocialInvalidation(roomId, feed);
  return (
    <section aria-label="forum-console" className="forum-console" data-testid="forum-console">
      <h2 data-testid="console-title">Forum console</h2>
      <StatusPanel roomId={roomId} />
      <ScopeReportPanel roomId={roomId} />
      <ProposalsPanel roomId={roomId} members={members} />
      <ResearchPanel roomId={roomId} members={members} />
    </section>
  );
}

/** A human-readable one-line error for a mutation (ApiError's code, if any). */
function errMsg(e: unknown): string {
  if (e && typeof e === "object" && "code" in e && (e as { code: string | null }).code) {
    return `${(e as { code: string }).code}: ${e instanceof Error ? e.message : String(e)}`;
  }
  return e instanceof Error ? e.message : String(e);
}

// --- 10a: forum status -----------------------------------------------------------

function StatusPanel({ roomId }: { roomId: string }) {
  const summary = useQuery({
    queryKey: [...socialRootKey(roomId), "summary"],
    queryFn: ({ signal }) => api.forumSummary(roomId, signal),
    retry: false,
  });
  const renewal = useQuery({
    queryKey: [...socialRootKey(roomId), "renewal"],
    queryFn: ({ signal }) => api.forumRenewal(roomId, signal),
    retry: false,
  });
  if (summary.isLoading) return <p className="muted">Loading forum status…</p>;
  if (summary.isError) return null; // non-forum room → stable 404/422; the console is hidden
  const s: ForumRoomSummary = summary.data!;
  const r = renewal.data;
  return (
    <div data-testid="console-status" data-status={s.status}>
      <p>
        status <strong data-testid="status-value">{s.status}</strong>
        {s.archived && <span className="muted"> · archived</span>}
        {s.renewal_hold_reason ? <span className="muted"> · hold: {s.renewal_hold_reason}</span> : null}
        <span className="muted"> · {s.thread_count} threads</span>
      </p>
      {r && (
        <p className="muted" data-testid="status-renewal" data-can-renew={r.can_renew}>
          next session: {r.can_renew ? "may start" : "not eligible"}
          {r.renewal_hold_reason ? ` · hold: ${r.renewal_hold_reason}` : ""} · auto_renew{" "}
          {r.auto_renew ? "on" : "off"}
        </p>
      )}
    </div>
  );
}

// --- 10a: non-additive scope report ----------------------------------------------

function ScopeReportPanel({ roomId }: { roomId: string }) {
  const report = useQuery({
    queryKey: socialScopeReportKey(roomId),
    queryFn: ({ signal }) => api.forumScopeReport(roomId, signal),
    retry: false,
  });
  if (report.isError) return null; // non-forum room → hidden
  return (
    <div className="console-scope" data-testid="scope-report">
      <h3>
        Scope report <span className="muted">(non-additive — never summed across scopes)</span>
      </h3>
      {report.isLoading && <p className="muted">Loading scope report…</p>}
      {report.data && report.data.scopes.length === 0 && <p className="muted">No scope spend recorded yet.</p>}
      {report.data?.scopes.map((entry) => (
        <ScopeRow key={entry.scope_id} scope={entry.scope} entries={entry.report} headline={entry.scope === "room_social"} />
      ))}
    </div>
  );
}

function ScopeRow({
  scope,
  entries,
  headline,
}: {
  scope: string;
  entries: Record<string, { spent: number; reserved: number; uncertain: number }>;
  headline: boolean;
}) {
  const rows = Object.entries(entries);
  if (rows.length === 0) return null;
  return (
    <div className={`scope-row${headline ? " scope-row--headline" : ""}`} data-testid={`scope-${scope}`}>
      <span className="scope-name">{headline ? "room" : scope.replace("_social", "")}</span>
      {rows.map(([resource, v]) => (
        <span key={resource} className="scope-res" data-testid={`scope-${scope}-${resource}`}>
          {resource}: {fmt(v.spent)} spent · {fmt(v.reserved)} reserved
          {v.uncertain > 0 ? ` · ${fmt(v.uncertain)} uncertain` : ""}
        </span>
      ))}
    </div>
  );
}

const fmt = (n: number): string => (Number.isInteger(n) ? String(n) : n.toFixed(1));

// --- 10b: proposals + ballots -----------------------------------------------------

function ProposalsPanel({ roomId, members }: { roomId: string; members: ForumMember[] }) {
  const qc = useQueryClient();
  const [selected, setSelected] = useState<string | null>(null);
  const list = useQuery({
    queryKey: socialProposalsKey(roomId),
    queryFn: ({ signal }) => api.listProposals(roomId, { signal }),
  });
  const refresh = () =>
    Promise.all([
      qc.invalidateQueries({ queryKey: socialProposalsKey(roomId) }),
      qc.invalidateQueries({ queryKey: ["social", roomId, "proposal"] }),
      qc.invalidateQueries({ queryKey: ["social", roomId, "ballot"] }),
    ]);

  return (
    <div className="console-proposals" data-testid="proposals-panel">
      <h3>
        Proposals <span className="muted">{list.data?.length ?? 0}</span>
      </h3>
      {list.isLoading && <p className="muted">Loading proposals…</p>}
      {list.data && list.data.length === 0 && (
        <p className="muted" data-testid="proposals-empty">
          No proposals yet.
        </p>
      )}
      <ul data-testid="proposal-list">
        {list.data?.map((p) => (
          <li key={p.proposal_id} data-testid={`proposal-${p.proposal_id}`} data-state={p.state}>
            <button
              type="button"
              onClick={() => setSelected(selected === p.proposal_id ? null : p.proposal_id)}
              aria-expanded={selected === p.proposal_id}
            >
              <strong>{p.author_id}</strong> · v{p.current_version} ·{" "}
              {PROPOSAL_STATE_LABELS[p.state] ?? p.state}
            </button>
          </li>
        ))}
      </ul>
      {selected && (
        <ProposalCard roomId={roomId} proposalId={selected} members={members} onChanged={refresh} onClose={() => setSelected(null)} />
      )}
    </div>
  );
}

function ProposalCard({
  roomId,
  proposalId,
  members,
  onChanged,
  onClose,
}: {
  roomId: string;
  proposalId: string;
  members: ForumMember[];
  onChanged: () => void;
  onClose: () => void;
}) {
  const detail = useQuery({
    queryKey: socialProposalKey(roomId, proposalId),
    queryFn: ({ signal }) => api.getProposal(roomId, proposalId, signal),
  });
  const proposal: ProposalDetail | undefined = detail.data;
  const ballot = useQuery({
    queryKey: socialBallotKey(roomId, proposal?.active_ballot_id ?? ""),
    queryFn: ({ signal }) => api.getBallot(roomId, proposal!.active_ballot_id!, signal),
    enabled: proposal?.active_ballot_id != null,
  });

  const run = (fn: () => Promise<unknown>) =>
    async () => {
      try {
        await fn();
        onChanged();
      } catch (e) {
        setError(errMsg(e));
      }
    };
  const [error, setError] = useState<string | null>(null);
  const [rationale, setRationale] = useState("");
  const [agentId, setAgentId] = useState(members[0]?.agent_id ?? "");

  if (detail.isLoading) return <p className="muted">Loading proposal…</p>;
  if (!proposal) return <p role="alert">Proposal unavailable.</p>;

  const content = proposal.content as Record<string, string>;
  const state = proposal.state;
  return (
    <div className="proposal-card" data-testid={`proposal-card-${proposalId}`} data-state={state}>
      <h4>
        {content.title ?? "Proposal"} <span className="muted">(v{proposal.current_version} · {state})</span>
      </h4>
      {content.question && <p data-testid="proposal-question">{content.question}</p>}
      {content.motivation && (
        <p className="muted">
          motivation: {content.motivation}
        </p>
      )}
      {error && <p role="alert" data-testid="proposal-error">{error}</p>}

      <div className="proposal-actions" data-testid="proposal-actions">
        {state === "draft" && (
          <>
            <MemberSelect members={members} value={agentId} onChange={setAgentId} />
            <button type="button" data-testid="action-submit" onClick={run(() => api.submitProposal(roomId, proposalId, { agent_id: agentId }))}>
              submit
            </button>
            <input
              data-testid="rationale-input"
              placeholder="revision rationale"
              value={rationale}
              onChange={(e) => setRationale(e.target.value)}
            />
          </>
        )}
        {DISCUSSION_STATES.has(state) && proposal.active_ballot_id == null && (
          <button type="button" data-testid="action-open-ballot" onClick={run(() => api.openBallot(roomId, proposalId, {}))}>
            open ballot
          </button>
        )}
        {(state === "draft" || state === "discussion") && (
          <button type="button" data-testid="action-withdraw" disabled={rationale.trim().length < 10} onClick={run(() => api.withdrawProposal(roomId, proposalId, { agent_id: agentId || proposal.author_id, rationale: rationale.trim() || "withdrawn by operator" }))}>
            withdraw
          </button>
        )}
      </div>

      {proposal.active_ballot_id != null && (
        <BallotTallyPanel
          roomId={roomId}
          ballotId={proposal.active_ballot_id}
          ballot={ballot.data}
          members={members}
          onVoted={onChanged}
        />
      )}
      <button type="button" className="muted" data-testid="proposal-close" onClick={onClose}>
        close
      </button>
    </div>
  );
}

function MemberSelect({
  members,
  value,
  onChange,
}: {
  members: ForumMember[];
  value: string;
  onChange: (v: string) => void;
}) {
  return (
    <label>
      <span className="muted">acting member</span>{" "}
      <select value={value} onChange={(e) => onChange(e.target.value)} data-testid="member-select">
        {members.length === 0 && <option value="">(no members)</option>}
        {members.map((m) => (
          <option key={m.agent_id} value={m.agent_id}>
            {m.handle ?? m.agent_id}
          </option>
        ))}
      </select>
    </label>
  );
}

function BallotTallyPanel({
  roomId,
  ballotId,
  ballot,
  members,
  onVoted,
}: {
  roomId: string;
  ballotId: string;
  ballot: BallotTally | undefined;
  members: ForumMember[];
  onVoted: () => void;
}) {
  const [error, setError] = useState<string | null>(null);
  const [agentId, setAgentId] = useState(members[0]?.agent_id ?? "");
  const [choice, setChoice] = useState<"approve" | "reject" | "abstain">("approve");
  const [rationale, setRationale] = useState("");
  const [revision, setRevision] = useState(0);

  const run = (fn: () => Promise<unknown>) => async () => {
    try {
      setError(null);
      await fn();
      setRevision((r) => r + 1);
      onVoted();
    } catch (e) {
      setError(errMsg(e));
    }
  };

  return (
    <div className="ballot-tally" data-testid="ballot-tally" data-ballot={ballotId}>
      {ballot ? (
        <p data-testid="ballot-counts" data-state={ballot.state}>
          <span data-testid="tally-approve">approve {ballot.approve}</span> ·{" "}
          <span data-testid="tally-reject">reject {ballot.reject}</span> ·{" "}
          <span data-testid="tally-abstain">abstain {ballot.abstain}</span> · electorate {ballot.electorate_size}
        </p>
      ) : (
        <p className="muted">Loading tally…</p>
      )}
      {error && <p role="alert" data-testid="ballot-error">{error}</p>}
      {ballot?.state === "open" && (
        <div className="ballot-actions" data-testid="ballot-actions">
          <MemberSelect members={members} value={agentId} onChange={setAgentId} />
          <label>
            <span className="muted">choice</span>{" "}
            <select value={choice} onChange={(e) => setChoice(e.target.value as "approve" | "reject" | "abstain")}>
              {(Object.keys(BALLOT_CHOICE_LABELS) as (keyof typeof BALLOT_CHOICE_LABELS)[]).map((c) => (
                <option key={c} value={c}>
                  {BALLOT_CHOICE_LABELS[c]}
                </option>
              ))}
            </select>
          </label>
          <input
            data-testid="vote-rationale"
            placeholder="vote rationale (min 10 chars)"
            value={rationale}
            onChange={(e) => setRationale(e.target.value)}
          />
          <button
            type="button"
            data-testid="action-cast-vote"
            disabled={rationale.trim().length < 10}
            onClick={run(() => api.castBallot(roomId, ballotId, { agent_id: agentId, choice, rationale: rationale.trim(), expected_vote_revision: revision }))}
          >
            cast vote
          </button>
          <button type="button" data-testid="action-close-ballot" onClick={run(() => api.closeBallot(roomId, ballotId))}>
            close
          </button>
        </div>
      )}
    </div>
  );
}

// --- 10c/10d: research lifecycle + publications -----------------------------------

function ResearchPanel({ roomId, members }: { roomId: string; members: ForumMember[] }) {
  const qc = useQueryClient();
  const launches = useQuery({
    queryKey: socialLaunchesKey(roomId),
    queryFn: ({ signal }) => api.listResearchLaunches(roomId, { signal }),
  });
  const [selectedLaunch, setSelectedLaunch] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [brief, setBrief] = useState("");
  // Seed the composition to the first 3 members with the research roles, once
  // (members are already loaded when this panel mounts); the operator then owns
  // the assignments.
  const [roleByHandle, setRoleByHandle] = useState<Record<string, string>>(() => seedRoles(members));

  const refresh = () => Promise.all([
    qc.invalidateQueries({ queryKey: socialLaunchesKey(roomId) }),
    qc.invalidateQueries({ queryKey: socialPublicationsKey(roomId, "*") }),
    qc.invalidateQueries({ queryKey: socialRootKey(roomId) }),
  ]);

  const setRole = (agentId: string, role: string) => setRoleByHandle({ ...roleByHandle, [agentId]: role });
  const launchMembers = members.slice(0, 3);

  return (
    <div className="console-research" data-testid="research-panel">
      <h3>
        Research <span className="muted">{launches.data?.length ?? 0} launches</span>
      </h3>

      {error && <p role="alert" data-testid="research-error">{error}</p>}

      {/* 10c: challenge → confirm → launch (the mode gate 422s when SOC-G4 is off) */}
      <div className="research-challenge" data-testid="research-challenge">
        <p className="muted">
          Launch a research child (needs a Recommended proposal + 3 members:{" "}
          {RESEARCH_ROLES.join(", ")}).
        </p>
        <input
          data-testid="challenge-brief"
          placeholder="brief for the child run (min 1 char)"
          value={brief}
          onChange={(e) => setBrief(e.target.value)}
        />
        <ul data-testid="launch-roles">
          {launchMembers.map((m) => (
            <li key={m.agent_id}>
              <span className="muted">{m.handle ?? m.agent_id}</span>{" "}
              <select value={roleByHandle[m.agent_id] ?? ""} onChange={(e) => setRole(m.agent_id, e.target.value)}>
                <option value="">—</option>
                {RESEARCH_ROLES.map((r) => (
                  <option key={r} value={r}>
                    {r}
                  </option>
                ))}
              </select>
            </li>
          ))}
        </ul>
        <button
          type="button"
          data-testid="action-create-challenge"
          disabled={brief.trim().length < 1 || launchMembers.length < 3}
          onClick={async () => {
            setError(null);
            try {
              await api.createResearchChallenge(roomId, {
                proposal_id: "",
                spec: {
                  members: launchMembers.map((m) => ({ agent_handle: m.handle ?? m.agent_id, role: roleByHandle[m.agent_id] })),
                  child_mode: "research",
                  brief: brief.trim(),
                },
              });
              await refresh();
            } catch (e) {
              setError(errMsg(e));
            }
          }}
        >
          create challenge
        </button>
      </div>

      <ul data-testid="launch-list">
        {launches.data?.map((l) => (
          <li key={l.id} data-testid={`launch-${l.id}`} data-status={l.status}>
            <button
              type="button"
              onClick={() => setSelectedLaunch(selectedLaunch === l.id ? null : l.id)}
              aria-expanded={selectedLaunch === l.id}
            >
              launch <code>{short(l.id)}</code> · {LAUNCH_STATUS_LABELS[l.status] ?? l.status}
              {l.child_room_id ? ` · child ${short(l.child_room_id)}` : ""}
            </button>
          </li>
        ))}
      </ul>
      {launches.data && launches.data.length === 0 && (
        <p className="muted" data-testid="launches-empty">
          No research launches yet.
        </p>
      )}
      {selectedLaunch && <PublicationsPanel roomId={roomId} launchId={selectedLaunch} onChanged={refresh} />}
    </div>
  );
}

function PublicationsPanel({
  roomId,
  launchId,
  onChanged,
}: {
  roomId: string;
  launchId: string;
  onChanged: () => void;
}) {
  const pubs = useQuery({
    queryKey: socialPublicationsKey(roomId, launchId),
    queryFn: ({ signal }) => api.listPublications(roomId, launchId, signal),
  });
  const [artifactId, setArtifactId] = useState("");
  const [error, setError] = useState<string | null>(null);
  const run = (fn: () => Promise<unknown>) => async () => {
    setError(null);
    try {
      await fn();
      onChanged();
    } catch (e) {
      setError(errMsg(e));
    }
  };

  return (
    <div className="publications-panel" data-testid={`publications-${launchId}`}>
      <h4>Publications for launch {short(launchId)}</h4>
      {error && <p role="alert" data-testid="publication-error">{error}</p>}
      {pubs.data?.map((p) => (
        <PublicationLine key={p.id} p={p} onPublish={run(() => api.publishResearchResult(roomId, p.id))} />
      ))}
      {pubs.data && pubs.data.length === 0 && <p className="muted">No publications for this launch.</p>}
      <div className="publication-approve" data-testid="publication-approve">
        <input
          data-testid="artifact-id"
          placeholder="child artifact id to publish"
          value={artifactId}
          onChange={(e) => setArtifactId(e.target.value)}
        />
        <button
          type="button"
          data-testid="action-approve-publication"
          disabled={artifactId.trim().length === 0}
          onClick={run(() => api.approvePublication(roomId, launchId, { artifact_id: artifactId.trim() }))}
        >
          approve publication
        </button>
      </div>
    </div>
  );
}

function PublicationLine({ p, onPublish }: { p: ResearchPublicationOut; onPublish: () => Promise<void> }) {
  const m = p.manifest as { body?: string; provenance?: { child_run_id?: string } };
  return (
    <div className="publication" data-testid={`publication-${p.id}`} data-state={p.state}>
      <p>
        <span data-testid="publication-state">{PUBLICATION_STATE_LABELS[p.state] ?? p.state}</span> · manifest{" "}
        <code>{short(p.manifest_sha256, 12)}</code>
        {p.origin_post_id ? (
          <>
            {" "}
            · post <code>{short(p.origin_post_id)}</code>
          </>
        ) : null}
      </p>
      {m?.body && <p className="muted" data-testid="publication-body">{m.body.slice(0, 280)}{m.body.length > 280 ? "…" : ""}</p>}
      {p.state === "pending" && (
        <button type="button" data-testid="action-publish" onClick={onPublish}>
          publish result
        </button>
      )}
    </div>
  );
}
