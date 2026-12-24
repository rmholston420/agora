/**
 * Forum (T4.3, spec §17.2): threads, replies, kinds, peer-hidden draft label,
 * citations. Server state lives in TanStack Query (`threads` + `posts` keys);
 * post-producing room events invalidate those queries so committed posts appear
 * WITHOUT reloading the page (§17.3 "Events … invalidate queries").
 *
 * Rendering rules (§17.3): sanitized Markdown only (lib/markdown), no supplied
 * raw HTML, inert code blocks, external links `noopener noreferrer nofollow`.
 */
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useMemo, useState } from "react";
import { api, type ForumCitation, type ForumPost, type ForumThread } from "../../api/client";
import { citationStatus, highlightHtml } from "../../lib/citations";
import { renderMarkdown } from "../../lib/markdown";
import { kindTone } from "../../lib/plain";
import { FORUM_INVALIDATING_EVENTS, KIND_LABELS, forumPostsKey, forumThreadsKey } from "./forum-model";

export interface ForumEventFeed {
  /** The room stream's latest events (RoomDetail passes its cache slice). */
  events: { event_type: string; id: string }[];
}

export function Forum({ roomId, feed }: { roomId: string; feed: ForumEventFeed }) {
  const qc = useQueryClient();
  const [selected, setSelected] = useState<string | null>(null);

  // P5 animated live updates: the FIRST paint of a thread is the silent
  // baseline; any post arriving after it (the stream's invalidation path)
  // keeps the slide-in class permanently — CSS `animation ... both` plays it
  // exactly once when the element mounts with the class, and re-renders with
  // the same class never restart it. Ids reset per thread so reopening is
  // silent (no replay of the whole list).
  const [baselinePostIds, setBaselinePostIds] = useState<Set<string> | null>(null);

  const threads = useQuery({
    queryKey: forumThreadsKey(roomId),
    queryFn: ({ signal }) => api.listThreads(roomId, signal),
  });

  // Live path (§17.3): any NEW post-producing event refetches threads + open
  // posts (REST is authoritative; the stream event is only the invalidation
  // signal, so replaying can never double-insert). Track the newest event id
  // seen so one event invalidates once.
  const newestInvalidating = feed.events.reduce<{ event_type: string; id: string } | null>((acc, e) =>
    FORUM_INVALIDATING_EVENTS.has(e.event_type) ? e : acc,
    null,
  );
  const newestId = newestInvalidating?.id ?? null;
  useEffect(() => {
    if (newestId === null) return;
    void qc.invalidateQueries({ queryKey: ["forum"] });
  }, [qc, newestId]);

  const thread: ForumThread | undefined = threads.data?.threads.find((t) => t.id === selected);
  const posts = useQuery({
    queryKey: forumPostsKey(selected ?? ""),
    queryFn: ({ signal }) => api.threadPosts(selected as string, { signal }),
    enabled: selected !== null,
  });

  // Reopen/switch thread → forget the old thread's baseline (fresh first paint).
  useEffect(() => {
    setBaselinePostIds(null);
  }, [selected]);

  const postIds = useMemo(() => posts.data?.posts.map((p) => p.id) ?? [], [posts.data]);
  // New posts = present now but absent from the thread's first-paint baseline
  // (initial load stays silent). Once set, the baseline never grows, so a
  // streamed post keeps its animation class across re-renders.
  const newPostIds = useMemo(
    () => new Set(baselinePostIds === null ? [] : postIds.filter((id) => !baselinePostIds.has(id))),
    [postIds, baselinePostIds],
  );
  useEffect(() => {
    // Freeze the baseline when the thread's data first arrives (possibly an
    // empty list). Until then it stays null so the initial load is silent.
    if (baselinePostIds === null && posts.data !== undefined) {
      setBaselinePostIds(new Set(postIds));
    }
  }, [postIds, baselinePostIds, posts.data]);

  return (
    <section aria-label="forum" className="forum" data-testid="forum">
      <h2 data-testid="forum-threads">
        Threads <span className="muted">{threads.data?.threads.length ?? 0}</span>
      </h2>
      {threads.isLoading && (
        <div className="skeleton" aria-hidden="true">
          <div className="skeleton-bar" style={{ width: "40%", marginBottom: 8 }} />
          <div className="skeleton-bar" style={{ width: "55%" }} />
        </div>
      )}
      {threads.isError && <p role="alert">Thread list unavailable.</p>}
      {threads.data && threads.data.threads.length === 0 && (
        <p className="muted" data-testid="forum-empty">
          No threads yet — posts appear here as the run commits them.
        </p>
      )}
      <ul data-testid="thread-list">
        {threads.data?.threads.map((t) => (
          <li key={t.id} data-testid={`thread-${t.id}`}>
            <button
              type="button"
              onClick={() => setSelected(selected === t.id ? null : t.id)}
              aria-expanded={selected === t.id}
            >
              <strong data-testid={`thread-title-${t.id}`}>{t.title}</strong>{" "}
              <span className="muted">
                · by {t.creator} · {t.post_count} post{t.post_count === 1 ? "" : "s"}
              </span>
            </button>
          </li>
        ))}
      </ul>

      {thread && (
        <div className="forum-threads" data-testid={`thread-panel-${thread.id}`}>
          <h3>
            {thread.title} <span className="muted">(by {thread.creator})</span>
          </h3>
          {posts.isLoading && (
            <div className="skeleton" aria-hidden="true" data-testid="posts-loading">
              <div className="skeleton-bar" style={{ width: "80%", marginBottom: 8 }} />
              <div className="skeleton-bar" style={{ width: "65%", marginBottom: 8 }} />
              <div className="skeleton-bar" style={{ width: "72%" }} />
            </div>
          )}
          {posts.isError && <p role="alert">Posts unavailable.</p>}
          <ol className="forum-posts" data-testid="post-list">
            {posts.data?.posts.map((p) => (
              <ForumPostItem key={p.id} post={p} animate={newPostIds.has(p.id)} />
            ))}
          </ol>
          {posts.data && posts.data.posts.length === 0 && (
            <p className="muted" data-testid="forum-empty-posts">
              No posts in this thread yet.
            </p>
          )}
        </div>
      )}
    </section>
  );
}

function ForumPostItem({ post, animate = false }: { post: ForumPost; animate?: boolean }) {
  const draft = post.visibility === "private";
  // T5.6: highlight cited quotes in the rendered body (text nodes only, so the
  // sanitized HTML structure is preserved) and surface each citation's
  // verification status as a badge.
  const quotes = post.citations.map((c) => c.quote).filter((q) => q.trim().length > 0);
  const bodyHtml = highlightHtml(renderMarkdown(post.body), quotes);
  return (
    <li
      id={post.id}
      data-testid={`post-${post.id}`}
      data-kind={post.kind}
      data-visibility={post.visibility}
      className={`bubble bubble-${kindTone(post.kind)}${animate ? " post-enter" : ""}`}
    >
      <header className="post-head">
        <span className="post-author" data-testid={`post-author-${post.id}`}>
          {post.author}
        </span>
        <span className={`post-kind post-kind-${kindTone(post.kind)}`} data-testid={`post-kind-${post.id}`}>
          {KIND_LABELS[post.kind] ?? post.kind}
        </span>
        {draft && (
          <span className="draft-label" data-testid={`post-draft-${post.id}`}>
            draft · hidden from peers
          </span>
        )}
        <time className="muted" dateTime={post.created_at}>
          {new Date(post.created_at).toLocaleTimeString()}
        </time>
      </header>
      {post.reply_target && (
        <p className="muted">
          ↳ reply to{" "}
          <a
            href={`#${post.reply_target}`}
            data-testid={`reply-link-${post.id}`}
            onClick={(e) => {
              const target = document.getElementById(post.reply_target as string);
              if (target) {
                e.preventDefault();
                target.scrollIntoView({ behavior: "smooth", block: "center" });
              }
            }}
          >
            <code>{post.reply_target.slice(0, 8)}</code>
          </a>
        </p>
      )}
      <div className="post-body" data-testid={`post-body-${post.id}`} dangerouslySetInnerHTML={{ __html: bodyHtml }} />
      {post.citations.length > 0 && (
        <ul className="post-citations" data-testid={`post-citations-${post.id}`}>
          {post.citations.map((c) => (
            <CitationLine key={c.id} citation={c} />
          ))}
        </ul>
      )}
    </li>
  );
}

/** One citation line: the quoted text (or passage ref) + verification badge.
 * P6 §1.2 check 4: clicking the line opens the citation's EXACT stored
 * passage (GET /api/passages/{id}) and shows its recorded verification mode. */
function CitationLine({ citation }: { citation: ForumCitation }) {
  const info = citationStatus(citation.verification_mode, citation.verification_version);
  const [open, setOpen] = useState(false);
  const passage = useQuery({
    queryKey: ["passage", citation.passage_id],
    queryFn: ({ signal }) => api.getPassage(citation.passage_id, signal),
    enabled: open,
    staleTime: 5 * 60 * 1000, // stored passages are immutable
  });
  return (
    <li data-testid={`citation-${citation.id}`} data-status={info.status}>
      <button
        type="button"
        className="citation-open"
        data-testid={`citation-open-${citation.id}`}
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
      >
        {citation.quote ? <em>“{citation.quote}”</em> : <code>{citation.passage_id.slice(0, 8)}</code>}
      </button>
      <span
        className={`citation-badge citation-badge--${info.status}`}
        data-testid={`citation-status-${citation.id}`}
        title={citation.verification_mode ?? "no verification recorded"}
      >
        {info.label}
        {info.version != null ? <span className="muted"> · v{info.version}</span> : null}
      </span>
      {open && (
        <div className="passage-panel" data-testid={`passage-panel-${citation.passage_id}`}>
          {passage.isLoading && <p className="muted">Loading passage…</p>}
          {passage.isError && <p role="alert">Passage unavailable (denied or missing).</p>}
          {passage.data && (
            <>
              <blockquote
                className="passage-text"
                data-testid={`passage-text-${citation.passage_id}`}
              >
                {passage.data.text}
              </blockquote>
              <p className="muted">
                passage {passage.data.ordinal + 1} · chars {passage.data.char_start}–
                {passage.data.char_end}
                {passage.data.provenance.title ? ` · ${passage.data.provenance.title}` : ""}
                {passage.data.provenance.url ? ` · ${passage.data.provenance.url}` : ""}
              </p>
              <p data-testid={`passage-mode-${citation.passage_id}`}>
                verification:{" "}
                <strong data-testid={`passage-verification-mode-${citation.passage_id}`}>
                  {passage.data.citations.find((c) => c.id === citation.id)?.verification_mode ??
                    info.mode ??
                    "not recorded"}
                </strong>
              </p>
            </>
          )}
        </div>
      )}
    </li>
  );
}
