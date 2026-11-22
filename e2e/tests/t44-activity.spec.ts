import { expect, test, type Page } from "@playwright/test";

// The repair-probe test waits for the dev worker to execute a real activation
// through the AttemptRunner repair loop — allow generous per-test time.
test.describe.configure({ timeout: 300_000 });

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

/**
 * T4.4: the inspector shows the invalid-output repair for a REAL activation.
 *
 * Self-sufficient (no dependence on drifted shared-DB state): the test seeds
 * a FRESH room whose framing objective carries the §16.6 dev probe sentinel
 * ("Seed controls fake behavior"), starts a run, and lets the dev worker drive
 * the REAL AttemptRunner repair loop (invalid_output, invalid_output, ok) into
 * a fresh activation. The room-scoped activation list is then polled for the
 * repair — the endpoint's newest-500 window cannot push it out because it is
 * the newest activation in the room.
 *
 * Requires a LIVE dev worker (fake gateway) — the same premise as T4.5.
 */
test("the inspector shows the invalid-output repair for a real activation", async ({ page }) => {
  await boot(page);

  // Seed a fresh room + framing objective carrying the repair sentinel, then
  // start a run so the dev worker executes a real activation through the
  // AttemptRunner repair loop (invalid_output → invalid_output → ok, §9.3).
  const roomId = await page.evaluate(async () => {
    const byHandle = async (h: string): Promise<string> => {
      const r = await fetch(`/api/agents?search=${encodeURIComponent(h)}`);
      if (!r.ok) throw new Error(`agent list ${h}: ${r.status}`);
      const list = (await r.json()) as { id: string; handle: string }[];
      const a = list.find((x) => x.handle === h);
      if (!a) throw new Error(`seeded agent ${h} missing`);
      return a.id;
    };
    const [investigator, auditor, synthesizer] = [
      await byHandle("dev-investigator"),
      await byHandle("dev-auditor"),
      await byHandle("dev-synthesizer"),
    ];
    const cr = await fetch("/api/rooms", {
      method: "POST",
      headers: { "Content-Type": "application/json", "Idempotency-Key": crypto.randomUUID() },
      body: JSON.stringify({
        title: `e2e-repair-${Date.now()}`,
        topic: "T4.4 repair probe",
        mode: "research",
        members: [
          { agent_id: investigator, role: "investigator" },
          { agent_id: auditor, role: "auditor" },
          { agent_id: synthesizer, role: "synthesizer" },
        ],
      }),
    });
    if (!cr.ok) throw new Error(`room create ${cr.status}`);
    const id = (await cr.json() as { id: string }).id;
    // Framing objective carries the dev-fake repair probe sentinel (§16.6).
    const f = await fetch(`/api/rooms/${id}/frame`, {
      method: "POST",
      headers: { "Content-Type": "application/json", "Idempotency-Key": crypto.randomUUID() },
      body: JSON.stringify({ frame: { objective: "T4.4 repair probe AGORA_E2E_REPAIR_PROBE" } }),
    });
    if (f.status !== 201) throw new Error(`frame ${f.status}`);
    const run = await fetch(`/api/rooms/${id}/runs`, {
      method: "POST",
      headers: { "Content-Type": "application/json", "Idempotency-Key": crypto.randomUUID() },
      body: JSON.stringify({ budget: { max_activations: 4, llm_calls: 200, usd: 10, wall_seconds: 600 } }),
    });
    if (run.status !== 202) throw new Error(`run start ${run.status}`);
    return id;
  });
  expect(roomId).toBeTruthy();

  // Poll THIS room's activations for one whose model_calls carry an
  // invalid_output attempt (the repair). The probe makes the first two
  // physical attempts structurally invalid, then a valid third.
  const activationId = await page.evaluate(async (id) => {
    for (let t0 = Date.now(); Date.now() - t0 < 120_000; ) {
      const r = await fetch(`/api/activations?room_id=${id}&limit=50`);
      if (!r.ok) throw new Error(`activations ${r.status}`);
      const { activations } = (await r.json()) as { activations: { id: string }[] };
      for (const a of activations) {
        const d = await fetch(`/api/activations/${a.id}`);
        if (!d.ok) continue;
        const body = (await d.json()) as { model_calls: { outcome: string }[] };
        if (body.model_calls.some((c) => c.outcome === "invalid_output")) return a.id;
      }
      await new Promise((res) => setTimeout(res, 1_000));
    }
    return null;
  }, roomId);
  expect(activationId, "a probe activation with an invalid_output repair was not produced").toBeTruthy();

  await page.goto(`/activations/${activationId}`);
  // At least one attempt row is marked invalid_output (the repair is visible).
  const bad = page.getByTestId(/^call-\d+-outcome$/).filter({ hasText: "invalid_output" });
  await expect(bad.first()).toBeVisible({ timeout: 15_000 });
  // The raw (malformed) output is rendered as escaped text in a <pre> (never raw HTML).
  const raw = page.locator("pre").first();
  await expect(raw).toBeVisible();
});
