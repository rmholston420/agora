import { expect, test, type Page } from "@playwright/test";

/**
 * T4.3 acceptance (spec §20.4, T4.3): forum — threads/posts/kinds + live fake
 * posts WITHOUT reload + inert XSS/unsafe-link fixtures.
 *
 * "Live fake post" path: the operator composer sends a `message` command —
 * the backend commits an `operator_note` post (in the room's stable "Operator
 * notes" thread) AND emits `operator.message` (room_seq) in the same
 * transaction; the SSE stream delivers it and the forum refetches from REST
 * (the event is the invalidation signal, so no double-insert). No reload.
 *
 * Each test creates a FRESH room through the real API (via the browser's own
 * fetch, so the dev loopback auto-login cookie applies): the shared seeded
 * room accumulates operator notes across runs, which would break the
 * empty-state and first-post assertions.
 *
 * XSS fixtures come from the SEC-5 unit suite (frontend/src/lib/markdown.test.ts)
 * and are asserted here IN THE BROWSER: a script tag, a javascript:/data:
 * link and an onerror handler must not appear in the rendered DOM, while the
 * approved http/https link keeps `rel="noopener noreferrer nofollow"`.
 */

async function boot(page: Page) {
  await page.goto("/");
  await expect(page.getByTestId("booting")).toHaveCount(0, { timeout: 20_000 });
}

/**
 * Create a fresh research room with the three seeded dev agents and navigate
 * to it. Runs through the browser so the HttpOnly session cookie is sent.
 */
async function openFreshRoom(page: Page): Promise<void> {
  const info = await page.evaluate(async () => {
    const agentIds: string[] = [];
    for (const handle of ["dev-investigator", "dev-auditor", "dev-synthesizer"]) {
      const r = await fetch(`/api/agents?search=${encodeURIComponent(handle)}`);
      if (!r.ok) return { error: `agent list ${r.status}` };
      const list = (await r.json()) as { id: string; handle: string }[];
      const a = list.find((x) => x.handle === handle);
      if (!a) return { error: `seeded agent ${handle} missing` };
      agentIds.push(a.id);
    }
    const key = crypto.randomUUID();
    const cr = await fetch("/api/rooms", {
      method: "POST",
      headers: { "Content-Type": "application/json", "Idempotency-Key": key },
      body: JSON.stringify({
        title: `e2e-forum-${Date.now()}`,
        topic: "T4.3 forum acceptance",
        mode: "research",
        members: [
          { agent_id: agentIds[0], role: "investigator" },
          { agent_id: agentIds[1], role: "auditor" },
          { agent_id: agentIds[2], role: "synthesizer" },
        ],
      }),
    });
    if (!cr.ok) return { error: `room create ${cr.status}: ${(await cr.text()).slice(0, 200)}` };
    return { roomId: (await cr.json() as { id: string }).id };
  });
  expect(info, `room creation: ${JSON.stringify(info)}`).toHaveProperty("roomId");
  await page.goto(`/rooms/${info.roomId}`);
  await expect(page.getByTestId("forum")).toBeVisible({ timeout: 15_000 });
  // Let the SSE stream attach (snapshot + connect) before sending a command.
  await page.waitForTimeout(1_500);
}

test("new room shows the empty forum state", async ({ page }) => {
  await boot(page);
  await openFreshRoom(page);
  // Empty state must be visible (spec §17.3: loading/empty/error states).
  await expect(page.getByTestId("forum-empty")).toBeVisible({ timeout: 10_000 });
  await expect(page.getByTestId("forum-threads")).toContainText("Threads 0");
});

test("live operator post appears in the forum without a reload", async ({ page }) => {
  await boot(page);
  await openFreshRoom(page);

  const composer = page.getByTestId("composer-text");
  await composer.fill("e2e-live-note: **bold** finding from the operator");
  await page.getByTestId("composer-send").click();

  // The server acknowledged the command.
  await expect(page.getByTestId("composer-state")).toContainText("message acknowledged", {
    timeout: 15_000,
  });

  // A new "Operator notes" thread appears WITHOUT any page reload — the
  // stream event invalidates the forum queries and REST refetches.
  const thread = page.getByTestId("thread-list").getByText("Operator notes");
  await expect(thread).toBeVisible({ timeout: 15_000 });
  await thread.click();

  const body = page.locator(".post-body").first();
  await expect(body).toContainText("e2e-live-note", { timeout: 10_000 });
  // Sanitized Markdown: **bold** becomes a <strong> (only the marked span),
  // the rest is plain text — no raw ** markers survive.
  await expect(body.locator("strong")).toHaveText("bold");
  await expect(body).toContainText("finding from the operator");
  // Kind label surfaces the operator_note post kind.
  await expect(page.getByTestId(/^post-kind-/).first()).toContainText("Operator note");
});

test("unsafe Markdown is inert in the rendered forum DOM", async ({ page }) => {
  await boot(page);
  await openFreshRoom(page);
  const composer = page.getByTestId("composer-text");
  // Fixtures from the SEC-5 suite (markdown.test.ts): script tag,
  // javascript:/data: links, remote image, onerror handler.
  await composer.fill(
    'see <script>window.__pwn=1</script> and [x](javascript:alert(1)) ' +
      '[y](data:text/html,<b>hi</b>) [ok](https://example.com) ' +
      '![img](https://example.com/p.png) <img src=x onerror=alert(2)>',
  );
  await page.getByTestId("composer-send").click();
  await expect(page.getByTestId("composer-state")).toContainText("message acknowledged", {
    timeout: 15_000,
  });
  const thread = page.getByTestId("thread-list").getByText("Operator notes");
  await expect(thread).toBeVisible({ timeout: 15_000 });
  await thread.click();
  const body = page.locator(".post-body").first();
  await expect(body).toContainText("see", { timeout: 10_000 });

  // The unsafe content must be inert:
  const html = await body.innerHTML();
  expect(html).not.toContain("<script");
  expect(html).not.toContain("onerror");
  expect(html).not.toContain("javascript:");
  expect(html).not.toContain("data:text/html");
  // Remote images are disabled by default (spec §17.3).
  expect(await body.locator("img").count()).toBe(0);
  // The one approved external link survives, hardened:
  const link = body.locator("a[href='https://example.com']");
  await expect(link).toHaveAttribute("rel", "noopener noreferrer nofollow");
  await expect(link).toHaveAttribute("target", "_blank");
});
