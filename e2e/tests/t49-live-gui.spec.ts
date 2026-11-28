import { expect, test, type Page } from "@playwright/test";

/**
 * SOC-12 live E2E (spec §17 / §20.4): the operator GUI end-to-end against the
 * REAL dev stack — Vite :8401 (proxy) → FastAPI :8400 (LIVE,
 * AGORA_MODEL_FAKE=false) → dev Postgres :5435. Browser loopback auto-login
 * mints the session cookie exactly as an operator's browser would.
 *
 * Covers the SOC-12 wiring: the build version badge, the §17.1 routes
 * (/agents/:id, /settings/system, /settings/models, /rooms/:id/{evidence,
 * notebook}), the Models by-id capability-report lookup (getCapabilityReport),
 * the agent detail read+edit surface (getAgent/patchAgent), the system
 * settings surface, and the forum console's operator-action wiring against a
 * live open_forum room (honest error surfacing when no forum session is
 * active — the session is worker-created and thermal-gated).
 *
 * The model-dependent chain (proposal → ballot → votes → challenge → launch)
 * requires an ACTIVE forum session, which the demand-driven worker creates
 * only when thermal_hold is clear; t50-live-forum-chain covers that path.
 */

const LIVE_ROOM = "01a21cda-9294-7465-86b0-fbb37b296df8";

async function boot(page: Page) {
  await page.goto("/");
  await expect(page.getByTestId("booting")).toHaveCount(0, { timeout: 20_000 });
}

test("boot: nav renders, build version badge shows server build", async ({ page }) => {
  await boot(page);
  // §17.1 nav: the new Settings entry is present.
  await expect(page.getByTestId("nav-rooms")).toBeVisible();
  await expect(page.getByTestId("nav-agents")).toBeVisible();
  await expect(page.getByTestId("nav-models")).toBeVisible();
  await expect(page.getByTestId("nav-settings")).toBeVisible();
  // The version badge (api.version) renders the server build, not a placeholder.
  const badge = page.getByTestId("app-version");
  await expect(badge).toBeVisible({ timeout: 10_000 });
  await expect(badge).toContainText("agora 0.1.0");
});

test("Models: by-id capability-report lookup fetches a real report", async ({ page }) => {
  await boot(page);
  await page.getByTestId("nav-models").click();
  await expect(page.getByTestId("models-page")).toBeVisible();
  // A real report id, fetched through the app's own session (live DB).
  const info = await page.evaluate(async () => {
    const r = await fetch("/api/model-profiles");
    const profiles = (await r.json()) as { latest_capability_report?: { id?: string } | null }[];
    const id = profiles.map((p) => p.latest_capability_report?.id).find((x) => x != null);
    return { id: id ?? null };
  });
  expect(info.id, "a live capability report id must exist").not.toBeNull();

  await page.getByTestId("report-lookup-id").fill(info.id!);
  await page.getByTestId("report-lookup-go").click();
  // getCapabilityReport → the full fingerprinted report renders by id.
  // `capability-report` is shared by every profile's report card on this page,
  // so scope the assertion to the by-id wrapper the lookup rendered.
  const byId = page.getByTestId("report-by-id");
  await expect(byId).toBeVisible({ timeout: 15_000 });
  // The full fingerprinted report body renders by id.
  await expect(byId.getByTestId("capability-report")).toBeVisible();
  // The report's own UUID is shown in the wrapper header line (a sibling of the
  // report card, not inside it) — proves getCapabilityReport fetched THIS id.
  await expect(byId).toContainText(info.id!);
});

test("Models: by-id lookup of an unknown id surfaces the error state", async ({ page }) => {
  await boot(page);
  await page.getByTestId("nav-models").click();
  await page.getByTestId("report-lookup-id").fill("00000000-0000-4000-8000-000000000000");
  await page.getByTestId("report-lookup-go").click();
  await expect(page.getByTestId("report-by-id-error")).toBeVisible({ timeout: 15_000 });
});

test("Agents: list rows link to /agents/:id and the detail page renders", async ({ page }) => {
  await boot(page);
  await page.getByTestId("nav-agents").click();
  // The dev DB carries ~20k e2e-residue agents (5.9 MB JSON) — rendering the
  // full list legitimately exceeds the 10s default; allow 60s.
  await expect(page.getByTestId("agents-list")).toBeVisible({ timeout: 60_000 });
  // A real agent id via the app's own session.
  const info = await page.evaluate(async () => {
    const r = await fetch("/api/agents");
    const list = (await r.json()) as { id: string; handle: string }[];
    return { id: list[0]?.id ?? null, handle: list[0]?.handle ?? null };
  });
  expect(info.id, "a live agent must exist").not.toBeNull();
  // The list row links into the detail route.
  await page.getByTestId(`agent-link-${info.handle}`).click();
  await expect(page).toHaveURL(/\/agents\//, { timeout: 15_000 });
  await expect(page.getByTestId("agent-facts")).toBeVisible({ timeout: 30_000 });
  // The facts list renders the agent's UUID (the handle is in the h1 heading) —
  // proving the row link navigated to the right agent's detail.
  await expect(page.getByTestId("agent-facts")).toContainText(info.id!);
  await expect(page.getByRole("heading", { level: 1 })).toContainText(info.handle!);
});

test("Agents: /agents/:id edit (patchAgent) persists a display-name change", async ({ page }) => {
  await boot(page);
  const info = await page.evaluate(async () => {
    const r = await fetch("/api/agents");
    const list = (await r.json()) as { id: string; display_name: string }[];
    return { id: list[0]?.id ?? null, name: list[0]?.display_name ?? null };
  });
  expect(info.id, "a live agent must exist").not.toBeNull();

  await page.goto(`/agents/${info.id}`);
  await expect(page.getByTestId("agent-facts")).toBeVisible();
  // REPLACE the name (not append): the test always edits list[0], so
  // appending a suffix per run grows the name until it hits the length cap.
  const fresh = `live-e2e ${Date.now()}`;
  await page.getByTestId("agent-display-name").fill(fresh);
  await page.getByTestId("agent-save").click();
  await expect(page.getByTestId("agent-patch-ok")).toBeVisible({ timeout: 15_000 });
  // Server-acknowledged state, not optimistic: the refetched detail shows it.
  // display_name renders in the card heading (h1), not the facts list.
  await expect(page.getByTestId("agent-detail").getByRole("heading", { level: 1 })).toContainText(fresh, { timeout: 15_000 });
});

test("Settings: /settings/system shows build, GPU state, scheduling hold + controls", async ({ page }) => {
  await boot(page);
  await page.getByTestId("nav-settings").click();
  await expect(page).toHaveURL(/\/settings\/system/, { timeout: 15_000 });
  await expect(page.getByTestId("system-settings")).toBeVisible();
  await expect(page.getByTestId("system-version")).toContainText("agora 0.1.0");
  // GPU state (available or an honest unavailable state — either must render).
  const gpu = page.locator("[data-testid='system-gpu'], [data-testid='system-gpu-unavailable']");
  await expect(gpu.first()).toBeVisible({ timeout: 15_000 });
  // Scheduling surface + the two global commands.
  await expect(page.getByTestId("system-hold")).toBeVisible();
  await expect(page.getByTestId("system-kill")).toBeVisible();
  await expect(page.getByTestId("system-clear-hold")).toBeVisible();
});

test("§17.1: /settings/models is the Models surface", async ({ page }) => {
  await boot(page);
  await page.goto("/settings/models");
  await expect(page.getByTestId("models-page")).toBeVisible({ timeout: 15_000 });
  await expect(page.getByTestId("report-lookup")).toBeVisible();
});

test("RoomDetail: evidence/notebook deep-link aliases resolve to the consolidated page", async ({ page }) => {
  await boot(page);
  await page.goto(`/rooms/${LIVE_ROOM}/evidence`);
  await expect(page.getByTestId("room-detail-status")).toBeVisible({ timeout: 20_000 });
  await page.goto(`/rooms/${LIVE_ROOM}/notebook`);
  await expect(page.getByTestId("room-detail-status")).toBeVisible({ timeout: 20_000 });
});

test("Forum console: renders live forum status on the open_forum room", async ({ page }) => {
  await boot(page);
  await page.goto(`/rooms/${LIVE_ROOM}`);
  const console_ = page.getByTestId("forum-console");
  await expect(console_).toBeVisible({ timeout: 20_000 });
  // Live status (GET /forum) — the room's derived state, not a mock.
  await expect(page.getByTestId("console-status")).toBeVisible();
  const status = page.getByTestId("status-value");
  await expect(status).toBeVisible({ timeout: 15_000 });
  const text = (await status.textContent()) ?? "";
  expect(["active", "paused", "stopped", "archived"].some((s) => text === s), `status "${text}"`).toBe(true);
  // Proposals panel (list, currently empty) + the create-proposal affordance.
  await expect(page.getByTestId("proposals-panel")).toBeVisible();
  await expect(page.getByTestId("action-create-proposal")).toBeVisible();
});

test("Forum console: operator actions surface the server's state (no active session → honest error)", async ({ page }) => {
  await boot(page);
  await page.goto(`/rooms/${LIVE_ROOM}`);
  await expect(page.getByTestId("forum-console")).toBeVisible({ timeout: 20_000 });

  // Open the create-proposal form and fill it fully.
  await page.getByTestId("action-create-proposal").click();
  await expect(page.getByTestId("proposal-create-form")).toBeVisible();
  const members = await page.evaluate(async (roomId: string) => {
    const r = await fetch(`/api/rooms/${roomId}`);
    const room = (await r.json()) as { members: { agent_id: string }[] };
    return room.members.map((m) => m.agent_id);
  }, LIVE_ROOM);
  expect(members.length, "the live room has members").toBeGreaterThan(0);

  await page.getByTestId("create-title").fill("Live E2E GUI proposal");
  await page.getByTestId("create-question").fill("Does the live operator GUI end-to-end flow hold?");
  await page.getByTestId("create-motivation").fill("GUI live E2E coverage");
  await page.getByTestId("create-expected").fill("proposal created");
  await page.getByTestId("create-scope").fill("single proposal");
  await page.getByTestId("create-method").fill("gui");
  await page.getByTestId("create-outcome").fill("created proposal");

  await page.getByTestId("action-do-create-proposal").click();

  // Two honest outcomes, both proving the wiring reaches the server:
  //  (a) an active forum session exists → proposal created (state=draft); or
  //  (b) no session (worker thermal-gated) → the server's room_not_in_state
  //      error is surfaced, not swallowed.
  const created = page.getByTestId(/^proposal-/)
    .filter({ hasText: "draft" });
  const error = page.getByTestId("proposal-create-error");
  const which = await Promise.race([
    created.first().waitFor({ timeout: 20_000, state: "visible" }).then(() => "created" as const),
    error.waitFor({ timeout: 20_000, state: "visible" }).then(() => "error" as const),
  ]).catch(() => "none" as const);

  if (which === "created") {
    await expect(created.first()).toBeVisible();
    console.log("SOC-12 live: proposal created through the GUI (active session)");
  } else if (which === "error") {
    const t = (await error.textContent()) ?? "";
    expect(t, "the error must carry the server code").toMatch(/room_not_in_state|no active forum session/);
    console.log("SOC-12 live: no active forum session (thermal-gated) → honest server error surfaced");
  } else {
    // Neither outcome — something is wrong with the wiring.
    throw new Error("create-proposal produced neither a proposal nor a surfaced server error");
  }
});
