/**
 * Claim ledger (spec §17.2, §16.2). The room's claim ledger: one row per
 * claim with current version, status, and objection/support counts; expanding
 * a row loads the full detail (versions, evidence with verification,
 * objections, assessment history). Operator principal sees all drafts at any
 * time (§13).
 */
import { useState } from "react";
import { useInfiniteQuery, useQuery } from "@tanstack/react-query";
import { api } from "../api/client";
import type { ClaimLedgerItem } from "../api/client";

export function ClaimLedger({ roomId }: { roomId: string }) {
  // U12: append pages instead of replacing them — "Load more" must keep the
  // first page reachable and expanded rows (per-row state) intact.
  const pages = useInfiniteQuery({
    queryKey: ["claims", roomId],
    queryFn: ({ pageParam, signal }) =>
      api.listClaims(roomId, { cursor: pageParam ?? undefined, limit: 50, signal }),
    initialPageParam: null as string | null,
    getNextPageParam: (last) => (last.has_more ? last.next_cursor ?? undefined : undefined),
  });
  const items = pages.data?.pages.flatMap((p) => p.items) ?? [];
  const hasMore = pages.hasNextPage;

  return (
    <section aria-label="claim-ledger" className="ledger">
      <h2>
        Claims{" "}
        {items.length > 0 && (
          <span className="muted" data-testid="claim-count">
            ({items.length})
          </span>
        )}
      </h2>
      {pages.isLoading && <p className="muted">Loading claim ledger…</p>}
      {pages.isError && <p role="alert">Claim ledger unavailable.</p>}
      {items.length === 0 && !pages.isLoading && (
        <p className="muted" data-testid="claim-empty">
          No claims yet.
        </p>
      )}
      <ol className="ledger-list" data-testid="claim-list">
        {items.map((c) => (
          <ClaimRow key={c.id} claim={c} />
        ))}
      </ol>
      {hasMore && (
        <button
          type="button"
          data-testid="claim-more"
          disabled={pages.isFetchingNextPage}
          onClick={() => void pages.fetchNextPage()}
        >
          {pages.isFetchingNextPage ? "Loading…" : "Load more"}
        </button>
      )}
    </section>
  );
}

function ClaimRow({ claim }: { claim: ClaimLedgerItem }) {
  const [open, setOpen] = useState(false);
  const detail = useQuery({
    queryKey: ["claim", claim.id],
    queryFn: ({ signal }) => api.getClaim(claim.id, signal),
    enabled: open,
    staleTime: 10_000,
  });

  return (
    <li data-testid={`claim-${claim.id}`} data-status={claim.status ?? "unknown"} data-withdrawn={claim.withdrawn}>
      <button
        type="button"
        className="citation-open"
        data-testid={`claim-open-${claim.id}`}
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
      >
        <span className="citation-badge citation-badge--unchecked">v{claim.current_version}</span>{" "}
        <span className={`citation-badge citation-badge--${statusKind(claim.status)}`} data-testid={`claim-status-${claim.id}`}>
          {claim.status ?? "unknown"}
        </span>{" "}
        {claim.withdrawn && <span className="citation-badge citation-badge--unverified">withdrawn</span>}{" "}
        {claim.statement ? claim.statement.slice(0, 160) : <code>{claim.id.slice(0, 8)}</code>}
      </button>
      {open && (
        <div className="passage-panel" data-testid={`claim-detail-${claim.id}`}>
          {detail.isLoading && <p className="muted">Loading claim…</p>}
          {detail.isError && <p role="alert">Claim detail unavailable.</p>}
          {detail.data && <ClaimBody claimId={claim.id} d={detail.data} />}
        </div>
      )}
    </li>
  );
}

function ClaimBody({ claimId, d }: { claimId: string; d: import("../api/client").ClaimDetail }) {
  return (
    <>
      <p className="muted" data-testid={`claim-counts-${claimId}`}>
        {d.objections.length} objection(s) · {d.evidence.length} evidence link(s) · {d.assessments.length} assessment
        (s) · {d.versions.length} version(s)
      </p>
      {d.versions.length > 0 && (
        <details>
          <summary>Versions</summary>
          <ol className="ledger-list">
            {d.versions.map((v) => (
              <li key={v.id} data-version={v.version}>
                <span className="citation-badge citation-badge--unchecked">v{v.version}</span>{" "}
                <span className={`citation-badge citation-badge--${statusKind(v.status)}`}>{v.status ?? "unknown"}</span>
                {v.confidence && <span className="muted"> · {v.confidence}</span>}
                <div>{v.statement}</div>
                {v.rationale && <p className="muted">{v.rationale}</p>}
              </li>
            ))}
          </ol>
        </details>
      )}
      {d.objections.length > 0 && (
        <details>
          <summary>Objections</summary>
          <ol className="ledger-list">
            {d.objections.map((o) => (
              <li key={o.id} data-disposition={o.disposition ?? "pending"}>
                <span className="citation-badge citation-badge--unverified">{o.typed_issue ?? "issue"}</span>{" "}
                <span className={`citation-badge citation-badge--${statusKind(o.disposition)}`}>{o.disposition ?? "pending"}</span>
                <div>{o.rationale}</div>
                {o.requested_resolution && (
                  <p className="muted">
                    resolution: {o.requested_resolution}
                  </p>
                )}
              </li>
            ))}
          </ol>
        </details>
      )}
      {d.evidence.length > 0 && (
        <details>
          <summary>Evidence</summary>
          <ol className="ledger-list">
            {d.evidence.map((e) => (
              <EvidenceRow key={e.id} evidence={e} />
            ))}
          </ol>
        </details>
      )}
      {d.assessments.length > 0 && (
        <details>
          <summary>Assessments</summary>
          <ol className="ledger-list">
            {d.assessments.map((a) => (
              <li key={a.id} data-verdict={a.verdict ?? "n/a"}>
                <span className="muted">
                  v{a.target_version ?? "?"} · {a.reviewer ?? "?"} ·{" "}
                </span>
                <span className={`citation-badge citation-badge--${statusKind(a.verdict)}`}>{a.verdict ?? "n/a"}</span>
                {a.rationale && <div>{a.rationale}</div>}
              </li>
            ))}
          </ol>
        </details>
      )}
    </>
  );
}

/** U13: evidence rows drill down to the stored passage — the exact text,
 * its source version, and the verification mode recorded for the link. */
function EvidenceRow({ evidence: e }: { evidence: import("../api/client").ClaimEvidenceOut }) {
  const [open, setOpen] = useState(false);
  const passage = useQuery({
    queryKey: ["passage", e.passage_id],
    queryFn: ({ signal }) => api.getPassage(e.passage_id, signal),
    enabled: open,
    staleTime: 10_000,
  });
  return (
    <li data-verification={e.verification ?? "unchecked"}>
      <span className={`citation-badge citation-badge--${e.verification ?? "unchecked"}`}>
        {e.verification ?? "unchecked"}
      </span>{" "}
      <span className="muted">
        {e.relation ?? "cites"} · passage {e.passage_id.slice(0, 8)}
      </span>
      {e.quote && <em> “{e.quote}”</em>}{" "}
      <button
        type="button"
        data-testid={`evidence-passage-${e.id}`}
        aria-expanded={open}
        onClick={() => setOpen((v) => !v)}
      >
        {open ? "Hide passage" : "Show passage"}
      </button>
      {open && (
        <div data-testid={`passage-${e.id}`}>
          {passage.isLoading && <p className="muted">Loading passage…</p>}
          {passage.isError && <p role="alert">Passage unavailable.</p>}
          {passage.data && (
            <>
              <blockquote>{passage.data.text}</blockquote>
              <p className="muted">
                source version {passage.data.source_version_id} · ordinal {passage.data.ordinal} · chars{" "}
                {passage.data.char_start}–{passage.data.char_end}
              </p>
            </>
          )}
        </div>
      )}
    </li>
  );
}

/** Map a status string onto a badge kind (green/blue/red/gray).
 *
 * Exact token membership only — substring matching inverted meaning:
 * "unsupported" contains "support" and "unverified" contains "verified",
 * so the old regexes painted negative states green. Unknown strings stay
 * unchecked (gray), never a positive tone.
 */
const STATUS_VERIFIED = new Set(["supported", "verified", "upheld", "accepted", "confirmed", "sustained"]);
const STATUS_UNVERIFIED = new Set([
  "unsupported",
  "not_verified",
  "unverified",
  "withdrawn",
  "rejected",
  "refuted",
  "reversed",
  "dead",
]);
const STATUS_NORMALIZED = new Set([
  "proposed",
  "contested",
  "open",
  "normalized",
  "revised",
  "challenged",
  "pending",
  "stale",
]);
export function statusKind(s: string | null): string {
  if (!s) return "unchecked";
  const v = s.toLowerCase().trim();
  if (STATUS_VERIFIED.has(v)) return "verified";
  if (STATUS_UNVERIFIED.has(v)) return "unverified";
  if (STATUS_NORMALIZED.has(v)) return "normalized";
  // Tolerate multi-word/compound forms by token, still exact per token.
  const tokens = v.split(/[^a-z0-9_]+/).filter(Boolean);
  if (tokens.some((t) => STATUS_UNVERIFIED.has(t))) return "unverified";
  if (tokens.includes("not") && tokens.some((t) => STATUS_VERIFIED.has(t))) return "unverified";
  if (tokens.some((t) => STATUS_VERIFIED.has(t))) return "verified";
  if (tokens.some((t) => STATUS_NORMALIZED.has(t))) return "normalized";
  return "unchecked";
}
