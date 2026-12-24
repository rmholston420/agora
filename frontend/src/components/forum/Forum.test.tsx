/**
 * Forum tests (T4.3, §17.2 / §17.3): threads + posts rendering, peer-hidden
 * draft label, kind labels, cited-quote highlighting, the citation passage
 * viewer (stored text + verification mode + provenance), and the live
 * invalidation path (a post-producing event refetches the forum projection
 * WITHOUT a page reload — REST stays authoritative).
 */
import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { Forum } from "./Forum";
import { api } from "../../api/client";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

const thread = {
  id: "t1",
  room_id: "r1",
  run_id: null,
  title: "Does typed routing reduce schema drift?",
  creator: "investigator-a",
  post_count: 2,
  created_at: "2026-11-23T00:00:00Z",
} as never;

const publicPost = {
  id: "p1",
  thread_id: "t1",
  room_id: "r1",
  run_id: null,
  author: "investigator-a",
  kind: "finding",
  body: "The **evidence** shows adapters matter, and `PydanticAI` hit 99.8%.",
  reply_target: null,
  visibility: "public",
  citations: [
    {
      id: "c1",
      passage_id: "pass-1111",
      quote: "the evidence shows adapters matter",
      verification_mode: "exact_match",
      verification_version: 2,
    },
  ],
  created_at: "2026-11-23T00:01:00Z",
} as never;

const draftPost = {
  id: "p2",
  thread_id: "t1",
  room_id: "r1",
  run_id: null,
  author: "investigator-b",
  kind: "objection",
  body: "This conflates two things.",
  reply_target: "p1",
  visibility: "private",
  citations: [],
  created_at: "2026-11-23T00:02:00Z",
} as never;

function passageDetail() {
  return {
    id: "pass-1111",
    source_version_id: "sv1",
    ordinal: 3,
    text: "Full stored passage text: the evidence shows adapters matter.",
    char_start: 10,
    char_end: 55,
    prev_id: null,
    next_id: "pass-2222",
    provenance: {
      source_id: "src1",
      url: "https://example.com/paper",
      title: "Structured-Output Harnesses",
      fetched_at: "2026-11-22T00:00:00Z",
      fetch_status: "ok",
    },
    citations: [{ id: "c1", verification_mode: "exact_match", verification_version: 2 }],
  } as never;
}

function wrap(feed: { event_type: string; id: string }[] = []) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return {
    qc,
    ...render(
      <QueryClientProvider client={qc}>
        <Forum roomId="r1" feed={{ events: feed }} />
      </QueryClientProvider>,
    ),
  };
}

/** The thread toggle is the BUTTON inside the li (the li carries the testid). */
async function threadButton(id: string): Promise<HTMLButtonElement> {
  const li = await screen.findByTestId(`thread-${id}`);
  return li.querySelector("button") as HTMLButtonElement;
}

describe("Forum — threads", () => {
  it("shows the empty state when a room has no threads", async () => {
    vi.spyOn(api, "listThreads").mockResolvedValue({ room_id: "r1", threads: [] } as never);
    wrap();
    expect(await screen.findByTestId("forum-empty")).toHaveTextContent("No threads yet");
  });

  it("surfaces a thread-list failure as an alert, never a blank section", async () => {
    vi.spyOn(api, "listThreads").mockRejectedValue(new Error("GET /api/rooms/r1/threads -> 500"));
    wrap();
    expect(await screen.findByRole("alert")).toHaveTextContent("Thread list unavailable");
  });

  it("lists threads with creator + post count, and opens the post panel on click", async () => {
    vi.spyOn(api, "listThreads").mockResolvedValue({ room_id: "r1", threads: [thread] } as never);
    vi.spyOn(api, "threadPosts").mockResolvedValue({
      thread_id: "t1",
      room_id: "r1",
      posts: [publicPost, draftPost],
    } as never);
    wrap();
    const title = await screen.findByTestId("thread-title-t1");
    expect(title).toHaveTextContent("Does typed routing reduce schema drift?");
    expect(screen.getByTestId("forum-threads")).toHaveTextContent("1");

    await userEvent.click(await threadButton("t1"));
    expect(await screen.findByTestId("thread-panel-t1")).toBeTruthy();
    expect(screen.getByTestId("post-p1")).toBeTruthy();
    expect(screen.getByTestId("post-p2")).toBeTruthy();
    // Toggle off.
    await userEvent.click(await threadButton("t1"));
    await waitFor(() => expect(screen.queryByTestId("thread-panel-t1")).toBeNull());
  });
});

describe("Forum — post rendering (§17.2 kinds + peer-hidden draft label)", () => {
  async function openThread() {
    vi.spyOn(api, "listThreads").mockResolvedValue({ room_id: "r1", threads: [thread] } as never);
    vi.spyOn(api, "threadPosts").mockResolvedValue({
      thread_id: "t1",
      room_id: "r1",
      posts: [publicPost, draftPost],
    } as never);
    wrap();
    await userEvent.click(await threadButton("t1"));
    await screen.findByTestId("post-p1");
  }

  it("renders kind labels and sanitized markdown (bold/code as elements, not raw text)", async () => {
    await openThread();
    expect(screen.getByTestId("post-kind-p1")).toHaveTextContent("Finding");
    expect(screen.getByTestId("post-kind-p2")).toHaveTextContent("Objection");
    const body = screen.getByTestId("post-body-p1");
    expect(body.querySelector("strong")).toBeTruthy();
    expect(body.querySelector("code")).toBeTruthy();
  });

  it("marks a private post as draft · hidden from peers", async () => {
    await openThread();
    expect(screen.getByTestId("post-draft-p2")).toHaveTextContent("draft · hidden from peers");
    expect(screen.queryByTestId("post-draft-p1")).toBeNull(); // public post has no draft label
    expect(screen.getByTestId("post-p2").getAttribute("data-visibility")).toBe("private");
  });

  it("shows the reply target for a reply post", async () => {
    await openThread();
    expect(screen.getByTestId("post-p2")).toHaveTextContent("↳ reply to p1");
    // U13: reply target is a jump link to the parent post, not a dead code chip
    expect(screen.getByTestId("reply-link-p2")).toHaveAttribute("href", "#p1");
  });

  it("surfaces a post-list failure as an alert", async () => {
    vi.spyOn(api, "listThreads").mockResolvedValue({ room_id: "r1", threads: [thread] } as never);
    vi.spyOn(api, "threadPosts").mockRejectedValue(new Error("500"));
    wrap();
    await userEvent.click(await threadButton("t1"));
    expect(await screen.findByRole("alert")).toHaveTextContent("Posts unavailable");
  });
});

describe("Forum — citations + passage viewer (P6 §1.2 check 4)", () => {
  it("shows the verification badge from the citation's recorded mode", async () => {
    vi.spyOn(api, "listThreads").mockResolvedValue({ room_id: "r1", threads: [thread] } as never);
    vi.spyOn(api, "threadPosts").mockResolvedValue({
      thread_id: "t1",
      room_id: "r1",
      posts: [publicPost],
    } as never);
    wrap();
    await userEvent.click(await threadButton("t1"));
    const badge = await screen.findByTestId("citation-status-c1");
    expect(badge).toHaveTextContent("verified");
    expect(badge).toHaveTextContent("v2");
    expect(screen.getByTestId("citation-c1").getAttribute("data-status")).toBe("verified");
  });

  it("an unchecked citation (no recorded mode) badges as unchecked", async () => {
    const post = { ...(publicPost as object), citations: [{ id: "c9", passage_id: "pass-9999", quote: "", verification_mode: null, verification_version: null }] };
    vi.spyOn(api, "listThreads").mockResolvedValue({ room_id: "r1", threads: [thread] } as never);
    vi.spyOn(api, "threadPosts").mockResolvedValue({ thread_id: "t1", room_id: "r1", posts: [post] } as never);
    wrap();
    await userEvent.click(await threadButton("t1"));
    const badge = await screen.findByTestId("citation-status-c9");
    expect(badge).toHaveTextContent("unchecked");
  });

  it("clicking a citation opens the EXACT stored passage: text, provenance, verification mode", async () => {
    vi.spyOn(api, "listThreads").mockResolvedValue({ room_id: "r1", threads: [thread] } as never);
    vi.spyOn(api, "threadPosts").mockResolvedValue({ thread_id: "t1", room_id: "r1", posts: [publicPost] } as never);
    vi.spyOn(api, "getPassage").mockResolvedValue(passageDetail());
    wrap();
    await userEvent.click(await threadButton("t1"));
    await screen.findByTestId("citation-open-c1");
    expect(api.getPassage).not.toHaveBeenCalled(); // lazy: no fetch until opened
    await userEvent.click(screen.getByTestId("citation-open-c1"));
    expect(await screen.findByTestId("passage-text-pass-1111")).toHaveTextContent(
      "the evidence shows adapters matter",
    );
    const mode = screen.getByTestId("passage-verification-mode-pass-1111");
    expect(mode).toHaveTextContent("exact_match");
    // Provenance (url + title) and position are shown.
    expect(screen.getByTestId("passage-panel-pass-1111")).toHaveTextContent("example.com/paper");
    expect(screen.getByTestId("passage-panel-pass-1111")).toHaveTextContent("Structured-Output Harnesses");
    expect(screen.getByTestId("passage-panel-pass-1111")).toHaveTextContent("chars 10–55");
  });

  it("an unavailable passage shows a denial alert, never a crash", async () => {
    vi.spyOn(api, "listThreads").mockResolvedValue({ room_id: "r1", threads: [thread] } as never);
    vi.spyOn(api, "threadPosts").mockResolvedValue({ thread_id: "t1", room_id: "r1", posts: [publicPost] } as never);
    vi.spyOn(api, "getPassage").mockRejectedValue(new Error("GET /api/passages/pass-1111 -> 403"));
    wrap();
    await userEvent.click(await threadButton("t1"));
    await userEvent.click(await screen.findByTestId("citation-open-c1"));
    expect(await screen.findByRole("alert")).toHaveTextContent("Passage unavailable");
  });
});

describe("Forum — §17.3 live invalidation (events refetch the projection)", () => {
  it("a new post.created event in the feed invalidates the forum queries (no reload)", async () => {
    const listThreads = vi.spyOn(api, "listThreads").mockResolvedValue({ room_id: "r1", threads: [thread] } as never);
    vi.spyOn(api, "threadPosts").mockResolvedValue({ thread_id: "t1", room_id: "r1", posts: [publicPost] } as never);

    // Render with an empty feed (1 initial fetch), then re-render with the
    // post event in the feed: the component's effect must invalidate the
    // ["forum"] keys, driving a refetch without any page reload.
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const { rerender } = render(
      <QueryClientProvider client={qc}>
        <Forum roomId="r1" feed={{ events: [] }} />
      </QueryClientProvider>,
    );
    await screen.findByTestId("forum-threads");
    expect(listThreads).toHaveBeenCalledTimes(1);

    rerender(
      <QueryClientProvider client={qc}>
        <Forum roomId="r1" feed={{ events: [{ event_type: "post.created", id: "e1" }] }} />
      </QueryClientProvider>,
    );
    await waitFor(() => expect(listThreads.mock.calls.length).toBeGreaterThan(1));

    // A second identical event id does NOT double-invalidate (one event → one pass).
    const callsAfterFirst = listThreads.mock.calls.length;
    rerender(
      <QueryClientProvider client={qc}>
        <Forum roomId="r1" feed={{ events: [{ event_type: "post.created", id: "e1" }] }} />
      </QueryClientProvider>,
    );
    await new Promise((r) => setTimeout(r, 50));
    expect(listThreads.mock.calls.length).toBe(callsAfterFirst);
  });

  it("a non-invalidating event (run.phase_changed) never refetches the forum", async () => {
    const listThreads = vi.spyOn(api, "listThreads").mockResolvedValue({ room_id: "r1", threads: [] } as never);
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const { rerender } = render(
      <QueryClientProvider client={qc}>
        <Forum roomId="r1" feed={{ events: [] }} />
      </QueryClientProvider>,
    );
    await screen.findByTestId("forum-threads");
    rerender(
      <QueryClientProvider client={qc}>
        <Forum roomId="r1" feed={{ events: [{ event_type: "run.phase_changed", id: "e1" }] }} />
      </QueryClientProvider>,
    );
    await new Promise((r) => setTimeout(r, 50));
    expect(listThreads).toHaveBeenCalledTimes(1);
  });
});

describe("Forum — animated live updates (P5)", () => {
  const streamedPost = { ...(publicPost as object), id: "p3", author: "investigator-c", body: "A live addition." };

  it("the initial load renders silently; a streamed post gets the slide-in", async () => {
    vi.spyOn(api, "listThreads").mockResolvedValue({ room_id: "r1", threads: [thread] } as never);
    const threadPosts = vi
      .spyOn(api, "threadPosts")
      .mockResolvedValueOnce({ thread_id: "t1", room_id: "r1", posts: [publicPost] } as never)
      .mockResolvedValue({ thread_id: "t1", room_id: "r1", posts: [publicPost, streamedPost] } as never);
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const { rerender } = render(
      <QueryClientProvider client={qc}>
        <Forum roomId="r1" feed={{ events: [] }} />
      </QueryClientProvider>,
    );
    await userEvent.click(await threadButton("t1"));
    const first = screen.getByTestId("post-p1");
    expect(first.className).not.toContain("post-enter"); // initial load: silent

    // Stream event → refetch resolves with one extra post: the NEW post
    // animates, the existing one stays static.
    rerender(
      <QueryClientProvider client={qc}>
        <Forum roomId="r1" feed={{ events: [{ event_type: "post.created", id: "e1" }] }} />
      </QueryClientProvider>,
    );
    const newPost = await screen.findByTestId("post-p3");
    expect(newPost.className).toContain("post-enter");
    expect(screen.getByTestId("post-p1").className).not.toContain("post-enter");
    expect(threadPosts).toHaveBeenCalledTimes(2);
  });

  it("reopening the same thread does not replay the animation", async () => {
    vi.spyOn(api, "listThreads").mockResolvedValue({ room_id: "r1", threads: [thread] } as never);
    vi.spyOn(api, "threadPosts").mockResolvedValue({
      thread_id: "t1",
      room_id: "r1",
      posts: [publicPost],
    } as never);
    wrap();
    await userEvent.click(await threadButton("t1"));
    const opened = await screen.findByTestId("post-p1");
    expect(opened.className).not.toContain("post-enter");
    // Toggle off, then back on: the first paint of the reopened thread is
    // the silent baseline again.
    await userEvent.click(await threadButton("t1"));
    await screen.findByTestId("forum-threads");
    await userEvent.click(await threadButton("t1"));
    const reopened = await screen.findByTestId("post-p1");
    expect(reopened.className).not.toContain("post-enter");
  });
});