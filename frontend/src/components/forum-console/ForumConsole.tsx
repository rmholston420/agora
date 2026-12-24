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
  type ProposalContent,
  type ResearchAuthorizationOut,
  type ResearchLaunchOut,
  type ResearchPublicationOut,
} from "../../api/client";
import {
  AUTHZ_STATE_LABELS,
  BALLOT_CHOICE_LABELS,
  DISCUSSION_STATES,
  LAUNCH_STATUS_LABELS,
  PROPOSAL_STATE_LABELS,
  PUBLICATION_STATE_LABELS,
  RESEARCH_ROLES,
  SOCIAL_INVALIDATING_EVENTS,
  socialAuthorizationKey,
  socialBallotKey,
  socialLaunchesKey,
  socialProposalKey,
  socialProposalsKey,
  socialPublicationsKey,
  socialRootKey,
  socialScopeReportKey,
} from "./forum-console-model";
import { SdxStances } from "../SdxStances";
import { SdxSealStatus } from "../SdxSealStatus";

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
      <CreateProposalForm roomId={roomId} members={members} onChanged={refresh} />
    </div>
  );
}

/** §10.1 create_proposal: the operator names the acting member + author content. */
function CreateProposalForm({
  roomId,
  members,
  onChanged,
}: {
  roomId: string;
  members: ForumMember[];
  onChanged: () => void;
}) {
  const [open, setOpen] = useState(false);
  const [agentId, setAgentId] = useState(members[0]?.agent_id ?? "");
  const [title, setTitle] = useState("");
  const [question, setQuestion] = useState("");
  const [motivation, setMotivation] = useState("");
  const [expectedValue, setExpectedValue] = useState("");
  const [scope, setScope] = useState("");
  const [method, setMethod] = useState("");
  const [outcome, setOutcome] = useState("");
  const [mode, setMode] = useState<"research" | "debate">("research");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const valid =
    agentId.length > 0 &&
    title.trim().length > 0 &&
    question.trim().length >= 20 &&
    [motivation, expectedValue, scope, method, outcome].every((v) => v.trim().length > 0);

  return (
    <div className="proposal-create" data-testid="proposal-create">
      <button type="button" className="muted" data-testid="action-create-proposal" onClick={() => setOpen(!open)}>
        {open ? "hide new proposal" : "new proposal"}
      </button>
      {open && (
        <div className="proposal-create-form" data-testid="proposal-create-form">
          <MemberSelect members={members} value={agentId} onChange={setAgentId} />
          <input data-testid="create-title" aria-label="Proposal title" placeholder="title" value={title} onChange={(e) => setTitle(e.target.value)} />
          <textarea
            data-testid="create-question" aria-label="Proposal question"
            placeholder="the question to resolve (min 20 chars)"
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
          />
          <input data-testid="create-motivation" aria-label="Proposal motivation" placeholder="motivation" value={motivation} onChange={(e) => setMotivation(e.target.value)} />
          <input data-testid="create-expected" aria-label="Proposal expected value" placeholder="expected value" value={expectedValue} onChange={(e) => setExpectedValue(e.target.value)} />
          <input data-testid="create-scope" aria-label="Proposal scope" placeholder="scope" value={scope} onChange={(e) => setScope(e.target.value)} />
          <input data-testid="create-method" aria-label="Proposal suggested method" placeholder="suggested method" value={method} onChange={(e) => setMethod(e.target.value)} />
          <input data-testid="create-outcome" aria-label="Proposal requested outcome" placeholder="requested outcome" value={outcome} onChange={(e) => setOutcome(e.target.value)} />
          <label>
            <span className="muted">requested mode</span>{" "}
            <select value={mode} onChange={(e) => setMode(e.target.value as "research" | "debate")}>
              <option value="research">research</option>
              <option value="debate">debate</option>
            </select>
          </label>
          {error && <p role="alert" data-testid="proposal-create-error">{error}</p>}
          <button
            type="button"
            data-testid="action-do-create-proposal"
            disabled={!valid || submitting}
            onClick={async () => {
              // U22: re-entry guard against duplicate proposals on double-click.
              if (submitting) return;
              setSubmitting(true);
              setError(null);
              try {
                await api.createProposal(roomId, {
                  agent_id: agentId,
                  content: {
                    title: title.trim(),
                    question: question.trim(),
                    motivation: motivation.trim(),
                    expected_value: expectedValue.trim(),
                    scope: scope.trim(),
                    suggested_method: method.trim(),
                    requested_outcome: outcome.trim(),
                    requested_mode: mode,
                  },
                });
                setTitle("");
                setQuestion("");
                setMotivation("");
                setExpectedValue("");
                setScope("");
                setMethod("");
                setOutcome("");
                setOpen(false);
                onChanged();
              } catch (e) {
                setError(errMsg(e));
              } finally {
                setSubmitting(false);
              }
            }}
          >
            create proposal
          </button>
        </div>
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
        <MemberSelect members={members} value={agentId} onChange={setAgentId} />
        {state === "draft" && (
          <ReviseProposalForm
            roomId={roomId}
            proposalId={proposalId}
            proposal={proposal}
            agentId={agentId}
            onChanged={onChanged}
          />
        )}
        {DISCUSSION_STATES.has(state) && proposal.active_ballot_id == null && (
          <button type="button" data-testid="action-open-ballot" onClick={run(() => api.openBallot(roomId, proposalId, {}))}>
            open ballot
          </button>
        )}
        {(state === "draft" || state === "discussion") && (
          <>
            <input
              data-testid="rationale-input" aria-label="Withdraw rationale"
              placeholder="withdraw rationale (min 10 chars)"
              value={rationale}
              onChange={(e) => setRationale(e.target.value)}
            />
            <button type="button" data-testid="action-withdraw" disabled={rationale.trim().length < 10} onClick={run(() => api.withdrawProposal(roomId, proposalId, { agent_id: agentId || proposal.author_id, rationale: rationale.trim() }))}>
              withdraw
            </button>
          </>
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
      {/* SDX S2: stances toward this proposal version (target_kind=proposal_version). */}
      {proposal.current_version_id && (
        <SdxStances targetKind="proposal_version" targetId={proposal.current_version_id} roomId={roomId} />
      )}
      <button type="button" className="muted" data-testid="proposal-close" onClick={onClose}>
        close
      </button>
    </div>
  );
}

/** §10.1 revise_proposal: edit a DRAFT's content (owner; CAS on expected_version). */
function ReviseProposalForm({
  roomId,
  proposalId,
  proposal,
  agentId,
  onChanged,
}: {
  roomId: string;
  proposalId: string;
  proposal: ProposalDetail;
  agentId: string;
  onChanged: () => void;
}) {
  const content = proposal.content as Partial<Record<keyof ProposalContent, unknown>>;
  const [rationale, setRationale] = useState("");
  const [title, setTitle] = useState(String(content.title ?? ""));
  const [question, setQuestion] = useState(String(content.question ?? ""));
  const [motivation, setMotivation] = useState(String(content.motivation ?? ""));
  const [expectedValue, setExpectedValue] = useState(String(content.expected_value ?? ""));
  const [scope, setScope] = useState(String(content.scope ?? ""));
  const [method, setMethod] = useState(String(content.suggested_method ?? ""));
  const [outcome, setOutcome] = useState(String(content.requested_outcome ?? ""));
  const [mode, setMode] = useState<"research" | "debate">(
    content.requested_mode === "debate" ? "debate" : "research",
  );
  const [open, setOpen] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const run = (fn: () => Promise<unknown>) =>
    async () => {
      setError(null);
      try {
        await fn();
        onChanged();
      } catch (e) {
        setError(errMsg(e));
      }
    };

  return (
    <div className="proposal-draft-actions" data-testid="proposal-draft-actions">
      <button type="button" data-testid="action-submit" onClick={run(() => api.submitProposal(roomId, proposalId, { agent_id: agentId || proposal.author_id }))}>
        submit
      </button>
      <button
        type="button"
        className="muted"
        data-testid="action-revise-toggle"
        onClick={() => setOpen(!open)}
      >
        {open ? "hide revise" : "revise draft"}
      </button>
      {open && (
        <div className="proposal-revise" data-testid="proposal-revise">
          <input data-testid="revise-title" aria-label="Revision title" placeholder="title" value={title} onChange={(e) => setTitle(e.target.value)} />
          <textarea data-testid="revise-question" aria-label="Revision question" placeholder="question (min 20 chars)" value={question} onChange={(e) => setQuestion(e.target.value)} />
          <input data-testid="revise-motivation" aria-label="Revision motivation" placeholder="motivation" value={motivation} onChange={(e) => setMotivation(e.target.value)} />
          <input data-testid="revise-expected" aria-label="Revision expected value" placeholder="expected value" value={expectedValue} onChange={(e) => setExpectedValue(e.target.value)} />
          <input data-testid="revise-scope" aria-label="Revision scope" placeholder="scope" value={scope} onChange={(e) => setScope(e.target.value)} />
          <input data-testid="revise-method" aria-label="Revision suggested method" placeholder="suggested method" value={method} onChange={(e) => setMethod(e.target.value)} />
          <input data-testid="revise-outcome" aria-label="Revision requested outcome" placeholder="requested outcome" value={outcome} onChange={(e) => setOutcome(e.target.value)} />
          <label>
            <span className="muted">requested mode</span>{" "}
            <select value={mode} onChange={(e) => setMode(e.target.value as "research" | "debate")}>
              <option value="research">research</option>
              <option value="debate">debate</option>
            </select>
          </label>
          <input
            data-testid="revise-rationale" aria-label="Revision rationale"
            placeholder="revision rationale (min 10 chars)"
            value={rationale}
            onChange={(e) => setRationale(e.target.value)}
          />
          {error && <p role="alert" data-testid="revise-error">{error}</p>}
          <button
            type="button"
            data-testid="action-revise"
            disabled={rationale.trim().length < 10 || question.trim().length < 20}
            onClick={run(() =>
              api.reviseProposal(roomId, proposalId, {
                agent_id: agentId || proposal.author_id,
                rationale: rationale.trim(),
                expected_version: proposal.current_version,
                title: title.trim(),
                question: question.trim(),
                motivation: motivation.trim(),
                expected_value: expectedValue.trim(),
                scope: scope.trim(),
                suggested_method: method.trim(),
                requested_outcome: outcome.trim(),
                requested_mode: mode,
              }),
            )}
          >
            save revision (v{proposal.current_version} → v{proposal.current_version + 1})
          </button>
        </div>
      )}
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
  const [cancelRationale, setCancelRationale] = useState("");
  const [withdrawRationale, setWithdrawRationale] = useState("");

  // §7.3 CAS is PER-VOTER: expected_vote_revision is the agent's own current
  // vote revision (0 = no vote yet). Derive it from the authoritative voter
  // list — a shared counter breaks the second distinct voter (their expected
  // revision is 0, not the previous voter's).
  const revisionFor = (agent: string) => ballot?.votes.find((v) => v.agent_id === agent)?.revision ?? 0;

  const run = (fn: () => Promise<unknown>) => async () => {
    try {
      setError(null);
      await fn();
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
      {ballot && <SdxSealStatus roomId={roomId} ballotId={ballotId} />}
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
            data-testid="vote-rationale" aria-label="Vote rationale"
            placeholder="vote rationale (min 10 chars)"
            value={rationale}
            onChange={(e) => setRationale(e.target.value)}
          />
          <button
            type="button"
            data-testid="action-cast-vote"
            disabled={rationale.trim().length < 10}
            onClick={run(() => api.castBallot(roomId, ballotId, { agent_id: agentId, choice, rationale: rationale.trim(), expected_vote_revision: revisionFor(agentId) }))}
          >
            cast vote
          </button>
          <button type="button" data-testid="action-close-ballot" onClick={run(() => api.closeBallot(roomId, ballotId))}>
            close
          </button>
          <input
            data-testid="cancel-ballot-rationale" aria-label="Rationale"
            placeholder="cancel ballot rationale (min 1 char)"
            value={cancelRationale}
            onChange={(e) => setCancelRationale(e.target.value)}
          />
          <button
            type="button"
            data-testid="action-cancel-ballot"
            disabled={cancelRationale.trim().length < 1}
            onClick={run(() => api.cancelBallot(roomId, ballotId, { rationale: cancelRationale.trim() }))}
          >
            cancel ballot
          </button>
        </div>
      )}
      {ballot?.state === "open" && ballot.votes.length > 0 && (
        <div className="ballot-votes" data-testid="ballot-votes">
          {ballot.votes.map((v) => (
            <div key={v.agent_id} className="ballot-vote" data-testid={`ballot-vote-${v.agent_id}`} data-choice={v.choice}>
              <span>{v.agent_id.slice(0, 8)}</span> · {BALLOT_CHOICE_LABELS[v.choice] ?? v.choice} (rev {v.revision}){" "}
              <button
                type="button"
                data-testid={`action-withdraw-vote-${v.agent_id}`}
                disabled={withdrawRationale.trim().length < 10}
                onClick={run(() => api.withdrawBallotVote(roomId, ballotId, v.agent_id, { rationale: withdrawRationale.trim(), expected_vote_revision: v.revision }))}
              >
                withdraw
              </button>
            </div>
          ))}
          <input
            data-testid="withdraw-vote-rationale" aria-label="Rationale"
            placeholder="withdraw vote rationale (min 10 chars)"
            value={withdrawRationale}
            onChange={(e) => setWithdrawRationale(e.target.value)}
          />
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
  // The challenge is created FROM a RECOMMENDED proposal (§11.1) — the operator
  // picks it from the room's proposals; the card's id goes in the request.
  const proposals = useQuery({
    queryKey: socialProposalsKey(roomId),
    queryFn: ({ signal }) => api.listProposals(roomId, { signal }),
  });
  const recommended = (proposals.data ?? []).filter((p) => p.state === "recommended");
  const [selectedProposal, setSelectedProposal] = useState<string>("");
  const [selectedLaunch, setSelectedLaunch] = useState<string | null>(null);
  // The pending research authorization, once confirm resolves the exact draft.
  const [selectedAuthorization, setSelectedAuthorization] = useState<string | null>(null);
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
  const rolesComplete =
    launchMembers.length >= 3 && launchMembers.every((m) => (roleByHandle[m.agent_id] ?? "").length > 0);

  return (
    <div className="console-research" data-testid="research-panel">
      <h3>
        Research <span className="muted">{launches.data?.length ?? 0} launches</span>
      </h3>

      {error && <p role="alert" data-testid="research-error">{error}</p>}

      {/* 10c: challenge → confirm → authorization → launch (the mode gate 422s
          when SOC-G4 is off; the proposal picker is the §11.1 precondition). */}
      <div className="research-challenge" data-testid="research-challenge">
        <p className="muted">
          Launch a research child (needs a Recommended proposal + 3 members:{" "}
          {RESEARCH_ROLES.join(", ")}).
        </p>
        <label>
          <span className="muted">recommended proposal</span>{" "}
          <select
            data-testid="challenge-proposal"
            value={selectedProposal}
            onChange={(e) => setSelectedProposal(e.target.value)}
          >
            <option value="">—</option>
            {recommended.map((p) => (
              <option key={p.proposal_id} value={p.proposal_id}>
                {p.proposal_id.slice(0, 8)} (v{p.current_version})
              </option>
            ))}
          </select>
        </label>
        {recommended.length === 0 && (
          <p className="muted" data-testid="challenge-no-recommended">
            No recommended proposals yet — ballot one into Recommended state first.
          </p>
        )}
        <input
          data-testid="challenge-brief" aria-label="Challenge brief"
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
          disabled={selectedProposal.length === 0 || brief.trim().length < 1 || !rolesComplete}
          onClick={async () => {
            setError(null);
            try {
              const created = await api.createResearchChallenge(roomId, {
                proposal_id: selectedProposal,
                spec: {
                  members: launchMembers.map((m) => ({ agent_handle: m.handle ?? m.agent_id, role: roleByHandle[m.agent_id] })),
                  child_mode: "research",
                  brief: brief.trim(),
                },
              });
              await refresh();
              // Confirm the exact draft — the authorization id drives launch/revoke.
              const auth = await api.confirmResearchChallenge(roomId, created.challenge_id);
              setSelectedAuthorization(auth.authorization_id);
              await refresh();
            } catch (e) {
              setError(errMsg(e));
            }
          }}
        >
          create + confirm challenge
        </button>
      </div>

      {selectedAuthorization && (
        <AuthorizationCard
          roomId={roomId}
          authorizationId={selectedAuthorization}
          onChanged={refresh}
          onConsumed={() => setSelectedAuthorization(null)}
        />
      )}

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
      {selectedLaunch && (
        <LaunchDetailCard roomId={roomId} launchId={selectedLaunch} onChanged={refresh} />
      )}
      {selectedLaunch && <PublicationsPanel roomId={roomId} launchId={selectedLaunch} onChanged={refresh} />}
    </div>
  );
}

/** The pending/exact research authorization: its state + launch / revoke. */
function AuthorizationCard({
  roomId,
  authorizationId,
  onChanged,
  onConsumed,
}: {
  roomId: string;
  authorizationId: string;
  onChanged: () => void;
  onConsumed: () => void;
}) {
  const auth = useQuery({
    queryKey: socialAuthorizationKey(roomId, authorizationId),
    queryFn: ({ signal }) => api.getResearchAuthorization(roomId, authorizationId, signal),
  });
  const [error, setError] = useState<string | null>(null);
  const run = (fn: () => Promise<unknown>) =>
    async () => {
      setError(null);
      try {
        await fn();
        onChanged();
      } catch (e) {
        setError(errMsg(e));
      }
    };
  const a = auth.data as ResearchAuthorizationOut | undefined;
  const pending = a?.state === "pending";
  return (
    <div className="research-authorization" data-testid="authorization-card" data-state={a?.state ?? "loading"}>
      <h4>
        Authorization <code>{short(authorizationId)}</code>{" "}
        <span className="muted">{a ? (AUTHZ_STATE_LABELS[a.state] ?? a.state) : "…"}</span>
      </h4>
      {a?.launch_payload && (
        <p className="muted" data-testid="authorization-payload">
          {a.proposal_version ? `proposal v${a.proposal_version} · ` : ""}
          sha <code>{a.payload_sha256.slice(0, 12)}</code>
          {a.expires_at ? ` · expires ${a.expires_at}` : ""}
        </p>
      )}
      {error && <p role="alert" data-testid="authorization-error">{error}</p>}
      {pending && (
        <div className="authorization-actions" data-testid="authorization-actions">
          <button
            type="button"
            data-testid="action-launch-research"
            onClick={async () => {
              await run(() => api.launchResearch(roomId, authorizationId))();
              onConsumed();
            }}
          >
            launch research
          </button>
          <button type="button" data-testid="action-revoke-authorization" onClick={run(() => api.revokeResearchAuthorization(roomId, authorizationId))}>
            revoke
          </button>
        </div>
      )}
    </div>
  );
}

/** A launch's detail row (child run / errors) — wires getResearchLaunch. */
function LaunchDetailCard({
  roomId,
  launchId,
  onChanged,
}: {
  roomId: string;
  launchId: string;
  onChanged: () => void;
}) {
  const launch = useQuery({
    queryKey: [...socialLaunchesKey(roomId), "detail", launchId],
    queryFn: ({ signal }) => api.getResearchLaunch(roomId, launchId, signal),
  });
  void onChanged;
  const l = launch.data as ResearchLaunchOut | undefined;
  if (!l) return <p className="muted">Loading launch…</p>;
  return (
    <div className="launch-detail" data-testid={`launch-detail-${launchId}`} data-status={l.status}>
      <p>
        child room <code>{short(l.child_room_id)}</code> · child run <code>{short(l.child_run_id)}</code> · sha{" "}
        <code>{l.payload_sha256.slice(0, 12)}</code>
      </p>
      {Object.keys(l.errors ?? {}).length > 0 && (
        <p role="alert" data-testid="launch-errors">
          {Object.entries(l.errors)
            .map(([k, v]) => `${k}: ${String(v)}`)
            .join("; ")}
        </p>
      )}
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
        <PublicationLine
          key={p.id}
          roomId={roomId}
          p={p}
          onPublish={run(() => api.publishResearchResult(roomId, p.id))}
        />
      ))}
      {pubs.data && pubs.data.length === 0 && <p className="muted">No publications for this launch.</p>}
      <div className="publication-approve" data-testid="publication-approve">
        <input
          data-testid="artifact-id" aria-label="Child artifact id to publish"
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

function PublicationLine({
  roomId,
  p,
  onPublish,
}: {
  roomId: string;
  p: ResearchPublicationOut;
  onPublish: () => Promise<void>;
}) {
  const m = p.manifest as { body?: string; provenance?: { child_run_id?: string } };
  const [expanded, setExpanded] = useState(false);
  const detail = useQuery({
    queryKey: [...socialPublicationsKey(roomId, ""), "detail", p.id],
    queryFn: ({ signal }) => api.getPublication(roomId, p.id, signal),
    enabled: expanded,
  });
  const full = detail.data as ResearchPublicationOut | undefined;
  const fullManifest = (full?.manifest ?? p.manifest) as { body?: string; provenance?: { child_run_id?: string } };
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
      {m?.body && m.body.length > 280 && (
        <button type="button" data-testid="publication-expand" onClick={() => setExpanded(true)}>
          {expanded ? "hide full body" : "show full body"}
        </button>
      )}
      {expanded && fullManifest?.body && (
        <pre className="muted publication-full" data-testid="publication-full-body" style={{ whiteSpace: "pre-wrap" }}>
          {fullManifest.body}
        </pre>
      )}
      {expanded && detail.isError && <p role="alert">Failed to load full publication.</p>}
      {p.state === "pending" && (
        <button type="button" data-testid="action-publish" onClick={onPublish}>
          publish result
        </button>
      )}
    </div>
  );
}
