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
import { useEffect, useState } from "react";
import { api, type ForumCitation, type ForumPost, type ForumThread } from "../../api/client";
import { citationStatus, highlightHtml } from "../../lib/citations";
import { renderMarkdown } from "../../lib/markdown";
import { FORUM_INVALIDATING_EVENTS, KIND_LABELS, forumPostsKey, forumThreadsKey } from "./forum-model";

export interface ForumEventFeed {
  /** The room stream's latest events (RoomDetail passes its cache slice). */
  events: { event_type: string; id: string }[];
}

export function Forum({ roomId, feed }: { roomId: string; feed: ForumEventFeed }) {
  const qc = useQueryClient();
  const [selected, setSelected] = useState<string | null>(null);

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

  return (
    <section aria-label="forum" className="forum" data-testid="forum">
      <h2 data-testid="forum-threads">
        Threads <span className="muted">{threads.data?.threads.length ?? 0}</span>
      </h2>
      {threads.isLoading && <p className="muted">Loading threads…</p>}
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
          {posts.isLoading && <p className="muted">Loading posts…</p>}
          {posts.isError && <p role="alert">Posts unavailable.</p>}
          <ol className="forum-posts" data-testid="post-list">
            {posts.data?.posts.map((p) => (
              <ForumPostItem key={p.id} post={p} />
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

function ForumPostItem({ post }: { post: ForumPost }) {
  const draft = post.visibility === "private";
  // T5.6: highlight cited quotes in the rendered body (text nodes only, so the
  // sanitized HTML structure is preserved) and surface each citation's
  // verification status as a badge.
  const quotes = post.citations.map((c) => c.quote).filter((q) => q.trim().length > 0);
  const bodyHtml = highlightHtml(renderMarkdown(post.body), quotes);
  return (
    <li data-testid={`post-${post.id}`} data-kind={post.kind} data-visibility={post.visibility}>
      <header className="post-head">
        <span className="post-author" data-testid={`post-author-${post.id}`}>
          {post.author}
        </span>
        <span className="post-kind" data-testid={`post-kind-${post.id}`}>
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
          ↳ reply to <code>{post.reply_target.slice(0, 8)}</code>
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

/** One citation line: the quoted text (or passage ref) + verification badge. */
function CitationLine({ citation }: { citation: ForumCitation }) {
  const info = citationStatus(citation.verification_mode, citation.verification_version);
  return (
    <li data-testid={`citation-${citation.id}`} data-status={info.status}>
      {citation.quote ? <em>“{citation.quote}”</em> : <code>{citation.passage_id.slice(0, 8)}</code>}
      <span
        className={`citation-badge citation-badge--${info.status}`}
        data-testid={`citation-status-${citation.id}`}
        title={citation.verification_mode ?? "no verification recorded"}
      >
        {info.label}
        {info.version != null ? <span className="muted"> · v{info.version}</span> : null}
      </span>
    </li>
  );
}
