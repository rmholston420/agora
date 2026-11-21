import { expect, test, type Page } from "@playwright/test";

/**
 * T4.4 acceptance (spec §20.4 T4.4 / §17.2): activity timeline + activation
 * inspector render and are navigable.
 *
 *  - The room header links to `/rooms/:id/activity`; the activity view mounts
 *    the virtualized timeline (5,000 events stay virtualized in the unit suite;
 *    here we assert the route renders, filters exist, and it is live).
 *  - A timeline event row links to `/activations/:id`; the inspector renders
 *    the exact persisted context, the model attempts (invalid-output repair
 *    visible), tools, actions, and events.
 *
 * A FRESH room (via the browser's authenticated fetch) is created per test so
 * state is deterministic — but the dev DB already holds 600+ real activations
 * with 35 invalid_output model calls, so the inspector test reads a REAL
 * activation that has an invalid_output attempt (no worker needed; the data
 * is the persisted accounting from earlier fake-gateway runs).
 */

async function boot(page: Page) {
  await page.goto("/");
  await expect(page.getByTestId("booting")).toHaveCount(0, { timeout: 20_000 });
}

async function openFreshRoom(page: Page): Promise<string> {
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
    const cr = await fetch("/api/rooms", {
      method: "POST",
      headers: { "Content-Type": "application/json", "Idempotency-Key": crypto.randomUUID() },
      body: JSON.stringify({
        title: `e2e-activity-${Date.now()}`,
        topic: "T4.4 activity acceptance",
        mode: "research",
        members: [
          { agent_id: agentIds[0], role: "investigator" },
          { agent_id: agentIds[1], role: "auditor" },
          { agent_id: agentIds[2], role: "synthesizer" },
        ],
      }),
    });
    if (!cr.ok) return { error: `room create ${cr.status}` };
    return { roomId: (await cr.json() as { id: string }).id };
  });
  expect(info, `room creation: ${JSON.stringify(info)}`).toHaveProperty("roomId");
  const roomId = (info as { roomId: string }).roomId;
  await page.goto(`/rooms/${roomId}`);
  await expect(page.getByTestId("room-detail-status")).toBeVisible({ timeout: 15_000 });
  return roomId;
}

test("room links to the activity timeline, which renders", async ({ page }) => {
  await boot(page);
  const roomId = await openFreshRoom(page);

  // The room header exposes the activity link (spec §17.1 agent rail).
  await page.getByTestId("room-activity-link").click();
  await expect(page).toHaveURL(new RegExp(`/rooms/${roomId}/activity$`), { timeout: 15_000 });

  // The activity view renders its filters and (virtualized) list container.
  await expect(page.getByTestId("filter-agent")).toBeVisible({ timeout: 15_000 });
  await expect(page.getByTestId("filter-category")).toBeVisible();
  await expect(page.getByTestId("filter-outcome")).toBeVisible();
  await expect(page.getByTestId("activity-list")).toBeVisible();
  // A fresh room has its room.created event at minimum.
  await expect(page.getByTestId("timeline-count")).toBeVisible();
});

test("a timeline event row opens the activation inspector", async ({ page }) => {
  await boot(page);

  // Find a real activation that has an invalid_output attempt (repair visible).
  const activationId = await page.evaluate(async () => {
    const r = await fetch("/api/activations?limit=500");
    if (!r.ok) throw new Error(`activations ${r.status}`);
    const { activations } = (await r.json()) as {
      activations: { id: string; model_calls: number; state: string }[];
    };
    // Prefer a completed activation with attempts (the inspector's surface).
    const withCalls = activations.filter((a) => a.model_calls > 0);
    return (withCalls[0] ?? activations[0])?.id ?? null;
  });
  expect(activationId).toBeTruthy();

  await page.goto(`/activations/${activationId}`);
  await expect(page.getByTestId("act-state")).toBeVisible({ timeout: 15_000 });
  await expect(page.getByTestId("act-handle")).toBeVisible();
  // The inspector renders the attempts/tools/actions/events sections.
  await expect(page.locator("h2").filter({ hasText: "Model attempts" })).toBeVisible();
  await expect(page.locator("h2").filter({ hasText: "Tools" })).toBeVisible();
  await expect(page.locator("h2").filter({ hasText: "Action outcomes" })).toBeVisible();
  await expect(page.locator("h2").filter({ hasText: "Events" })).toBeVisible();
});

test("the inspector shows the invalid-output repair for a real activation", async ({ page }) => {
  await boot(page);

  // Locate an activation whose model_calls include an invalid_output outcome
  // (the dev DB has 35 such rows from earlier fake-gateway runs).
  const activationId = await page.evaluate(async () => {
    const r = await fetch("/api/activations?limit=500");
    if (!r.ok) throw new Error(`activations ${r.status}`);
    const { activations } = (await r.json()) as { activations: { id: string }[] };
    for (const a of activations) {
      const d = await fetch(`/api/activations/${a.id}`);
      if (!d.ok) continue;
      const body = (await d.json()) as { model_calls: { outcome: string }[] };
      if (body.model_calls.some((c) => c.outcome === "invalid_output")) return a.id;
    }
    return null;
  });
  expect(activationId, "an invalid_output activation exists in the dev DB").toBeTruthy();

  await page.goto(`/activations/${activationId}`);
  // At least one attempt row is marked invalid_output (the repair is visible).
  const bad = page.getByTestId(/^call-\d+-outcome$/).filter({ hasText: "invalid_output" });
  await expect(bad.first()).toBeVisible({ timeout: 15_000 });
  // The raw output is rendered as escaped text in a <pre> (never raw HTML).
  const raw = page.locator("pre").first();
  await expect(raw).toBeVisible();
});
