/**
 * T4.2 acceptance — Playwright create/validate/start flow (spec §14.2, P4).
 *
 * Operator path, end to end, against the live dev stack (fake model,
 * loopback auto-login):
 *   1. app boots authenticated (dev session minted automatically);
 *   2. agents exist (dev seed) — visible in the Agents list;
 *   3. create a room through the wizard with a VALID §14.2 research
 *      composition (the client-side validator gates the UI);
 *   4. an INVALID composition (remove the auditor) is REJECTED client-side —
 *      the §14.2 issue strings surface and Create stays disabled;
 *   5. operator framing is submitted for the created room;
 *   6. the run is started and the wizard lands on the room detail, where the
 *      room's live status stream is connected.
 *
 * No live model or public network: the backend runs the deterministic fake
 * (AGORA_MODEL_FAKE=true), so "start" enqueues activations that the fake
 * gateway answers — the test never waits for model work to finish, only that
 * the operator's create/validate/start commands succeeded on the wire.
 */
import { expect, test } from "@playwright/test";

const ROOM_TITLE = `e2e-room-${Date.now()}`;

test.describe.configure({ mode: "serial" });

test.beforeEach(async ({ page }) => {
  // Each test re-mints its own dev session by hitting the app fresh.
  await page.goto("/");
  await expect(page.getByTestId("booting")).toHaveCount(0, { timeout: 20_000 });
  await expect(page.getByRole("link", { name: "Discussions" })).toBeVisible();
});

test("dev session auto-authenticates the operator", async ({ page }) => {
  // If the session were not minted, the shell would show the operator
  // sign-in card instead of the room list.
  await expect(page.getByTestId("sign-in")).toHaveCount(0);
  await expect(page.getByTestId("rooms-list").or(page.getByText("No discussions yet"))).toBeVisible();
});

test("agents list shows the dev seed", async ({ page }) => {
  await page.getByTestId("nav-agents").click();
  await expect(page.getByTestId("agents-list")).toBeVisible();
  // seed-dev.py creates these three handles.
  for (const handle of ["dev-investigator", "dev-auditor", "dev-synthesizer"]) {
    await expect(page.getByTestId(`agent-${handle}`)).toBeVisible();
  }
});

test("wizard create/validate/start flow (research composition)", async ({ page }) => {
  await page.getByTestId("nav-rooms").click();
  await page.goto("/rooms/new");

  // 1 · Mode: research is preselected; the framing actor is the operator.
  await expect(page.getByTestId("mode-research")).toBeChecked();
  await expect(page.getByTestId("framing-actor")).toHaveText("operator");

  // 2 · Title.
  await page.getByTestId("room-title").fill(ROOM_TITLE);
  await page.getByTestId("room-topic").fill("Deterministic fake-e2e topic");

  // 3 · Members: research scaffolds investigator/auditor/synthesizer. Point
  //    each row's agent select at a distinct seeded agent.
  const memberRows = page.getByTestId("member-rows").getByRole("row").nth(1); // first data row
  await selectAgent(page, 0, "dev-investigator");
  await selectAgent(page, 1, "dev-auditor");
  await selectAgent(page, 2, "dev-synthesizer");
  // (memberRows is referenced to keep the table anchor; selection is by index.)
  void memberRows;

  // Client-side §14.2: a valid research composition produces NO issues, and
  // the Create button enables.
  await expect(page.getByTestId("composition-issues")).toHaveCount(0);
  await expect(page.getByTestId("create-room")).toBeEnabled();

  // 4 · Create the room (POST /api/rooms with an idempotency key).
  await page.getByTestId("create-room").click();
  await expect(page.getByTestId("goto-room")).toBeVisible();

  // 5 · Operator framing (required objective gates the submit).
  await expect(page.getByTestId("frame-objective")).toBeVisible();
  await expect(page.getByTestId("submit-frame")).toBeDisabled();
  await page.getByTestId("frame-objective").fill("Establish whether the fake evidence supports the claim.");
  await expect(page.getByTestId("submit-frame")).toBeEnabled();
  await page.getByTestId("submit-frame").click();

  // 6 · Run budget + start.
  await expect(page.getByTestId("max-activations")).toBeVisible();
  await page.getByTestId("max-activations").fill("50");
  await page.getByTestId("start-run").click();

  // Wizard navigates to the room detail; the room shows a live status and the
  // active run id is populated (start succeeded on the wire).
  await page.waitForURL(/\/rooms\//);
  await expect(page.getByTestId("room-detail-status")).toBeVisible();
  await expect(page.getByTestId("room-run-id")).not.toHaveText("none");
});

test("wizard rejects an invalid composition client-side", async ({ page }) => {
  await page.goto("/rooms/new");
  await page.getByTestId("room-title").fill(`${ROOM_TITLE}-invalid`);
  await selectAgent(page, 0, "dev-investigator");
  await selectAgent(page, 1, "dev-auditor");
  await selectAgent(page, 2, "dev-synthesizer");
  // Break the §14.2 composition: row 1 scaffolds to `auditor` — flip its ROLE
  // to investigator so there are 2 investigators and NO auditor.
  await page.getByTestId("member-role-1").selectOption("investigator");

  // The §14.2 mirror flags the missing auditor and Create stays disabled —
  // the operator is blocked BEFORE any round-trip.
  await expect(page.getByTestId("composition-issues")).toBeVisible();
  await expect(
    page.getByTestId("composition-issues").getByText(/requires exactly one auditor/i),
  ).toBeVisible();
  await expect(page.getByTestId("create-room")).toBeDisabled();
});

/** Select agent `handle` in member row `i` (rows are the wizard's member
 *  table selects, indexed in render order). */
async function selectAgent(
  page: import("@playwright/test").Page,
  i: number,
  handle: string,
): Promise<void> {
  await page.getByTestId(`member-agent-${i}`).selectOption({ label: handle });
}
