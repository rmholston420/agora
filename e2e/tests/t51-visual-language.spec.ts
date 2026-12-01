/**
 * P4/P5 visual-language acceptance (ADR-0077 follow-up):
 *   1. expert-mode toggle — plain by default, persisted across reloads,
 *      and gates the raw surfaces (the SSE event stream + the room-frame
 *      JSON are expert-only; plain mode hides them);
 *   2. toast notifications — a successful action surfaces a transient
 *      confirmation ("Run started" after start, auto-dismissing).
 *
 * Fake model, loopback auto-login (same contract as t42).
 */
import { expect, test } from "@playwright/test";

const ROOM_TITLE = `e2e-p5-${Date.now()}`;

test.describe.configure({ mode: "serial" });

test.beforeEach(async ({ page }) => {
  await page.goto("/");
  await expect(page.getByTestId("booting")).toHaveCount(0, { timeout: 20_000 });
  await expect(page.getByRole("link", { name: "Discussions" })).toBeVisible();
});

async function selectAgent(page: import("@playwright/test").Page, i: number, handle: string): Promise<void> {
  await page.getByTestId(`member-agent-${i}`).selectOption({ label: handle });
}

test("expert mode defaults to plain, persists across reloads, and gates raw surfaces", async ({ page }) => {
  // Default: off.
  const toggle = page.getByTestId("expert-toggle");
  await expect(toggle).toHaveText("Expert: off");

  // The dev seed exists, so create a room and navigate to its detail page
  // (the room-frame / stream surfaces live there).
  await page.goto("/rooms/new");
  await page.getByTestId("room-title").fill(ROOM_TITLE);
  await page.getByTestId("room-topic").fill("P5 visual-language check");
  await selectAgent(page, 0, "dev-investigator");
  await selectAgent(page, 1, "dev-auditor");
  await selectAgent(page, 2, "dev-synthesizer");
  await page.getByTestId("create-room").click();
  await page.getByTestId("goto-room").click();
  await page.waitForURL(/\/rooms\//);
  await expect(page.getByTestId("room-detail-status")).toBeVisible();

  // Plain mode: raw expert surfaces are hidden.
  await expect(page.getByTestId("room-frame")).toHaveCount(0);
  await expect(page.getByTestId("stream-status")).toHaveCount(0);

  // Toggle on → raw surfaces appear; the persisted store survives a reload.
  await page.getByTestId("expert-toggle").click();
  await expect(page.getByTestId("expert-toggle")).toHaveText("Expert: on");
  await expect(page.getByTestId("stream-status")).toBeVisible();
  await page.reload();
  await expect(page.getByTestId("booting")).toHaveCount(0, { timeout: 20_000 });
  await expect(page.getByTestId("expert-toggle")).toHaveText("Expert: on");
  await expect(page.getByTestId("stream-status")).toBeVisible();

  // Toggle off again → raw surfaces hide (plain is the default state).
  await page.getByTestId("expert-toggle").click();
  await expect(page.getByTestId("stream-status")).toHaveCount(0);
});

test("starting a run surfaces a transient toast that auto-dismisses", async ({ page }) => {
  await page.goto("/rooms/new");
  await page.getByTestId("room-title").fill(`${ROOM_TITLE}-toast`);
  await page.getByTestId("room-topic").fill("Toast check");
  await selectAgent(page, 0, "dev-investigator");
  await selectAgent(page, 1, "dev-auditor");
  await selectAgent(page, 2, "dev-synthesizer");
  await page.getByTestId("create-room").click();
  await expect(page.getByTestId("goto-room")).toBeVisible();

  // Frame (required) then start.
  await page.getByTestId("frame-objective").fill("Check the toast behavior.");
  await page.getByTestId("submit-frame").click();
  await page.getByTestId("max-activations").fill("50");
  await page.getByTestId("start-run").click();

  // The success toast appears…
  const toast = page.getByTestId("toast-stack").getByText("Run started");
  await expect(toast).toBeVisible();
  await page.waitForURL(/\/rooms\//);
  // …and auto-dismisses within ~4.2s + margin.
  await expect(toast).toHaveCount(0, { timeout: 8_000 });
});
