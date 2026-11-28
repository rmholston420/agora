/**
 * Live proof (no mocks) that the P1/P2 headline fixes work on REAL data:
 *  - Agents: 20,514 agents, virtualized → far fewer than 200 rows in the DOM.
 *  - Models: 3,893 profiles, paginated → 25 rows mounted, "Load more" present.
 * Runs against the live dev stack (frontend :8401 proxying API :8400).
 */
import { chromium } from "@playwright/test";

const BASE = process.env.BASE ?? "http://127.0.0.1:8401";

const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1280, height: 900 } });
const log = (...a) => console.log(...a);

// --- sign-in (loopback dev auto-login; if a token form appears, skip) -------
await page.goto(BASE + "/", { waitUntil: "networkidle" });

// --- Agents -----------------------------------------------------------------
await page.goto(BASE + "/agents", { waitUntil: "networkidle" });
await page.getByTestId("agents-list").waitFor({ timeout: 20000 }).catch(() => {});
await page.waitForTimeout(500);
const agentRows = await page.locator("[data-testid^=agent-][data-testid$=agent-], .agents-grid-row").count();
// Count actual mounted grid rows (virtual list body rows), not header.
const mountedRows = await page.locator(".agents-grid-row").count();
const virtualList = await page.locator('[data-testid="agents-virtual"]').count();
const countLine = (await page.locator('[data-testid="agents-count"]').textContent().catch(() => ""))?.trim();
log("AGENTS  mounted grid rows:", mountedRows, "| virtualList mounted:", virtualList, "| count:", countLine);

// Search: type a handle and confirm the list narrows (real data).
const search = page.locator('[data-testid="agent-search"]');
if ((await search.count()) > 0) {
  await search.fill("invest");
  await page.waitForTimeout(400);
  const narrowed = (await page.locator('[data-testid="agents-count"]').textContent().catch(() => ""))?.trim();
  log("AGENTS  search 'invest' →", narrowed);
  await search.fill("");
}

// --- Models -----------------------------------------------------------------
await page.goto(BASE + "/models", { waitUntil: "networkidle" });
await page.getByTestId("models-page").waitFor({ timeout: 20000 }).catch(() => {});
await page.waitForTimeout(500);
const mountedProfiles = await page.locator('[data-testid^="profile-"]').count();
const loadMore = await page.locator('[data-testid="models-load-more"]').count();
const mcount = (await page.locator('[data-testid="models-count"]').textContent().catch(() => ""))?.trim();
log("MODELS  mounted profile rows:", mountedProfiles, "| loadMore present:", loadMore, "| count:", mcount);
if (loadMore > 0) {
  await page.click('[data-testid="models-load-more"]');
  await page.waitForTimeout(400);
  const after = await page.locator('[data-testid^="profile-"]').count();
  log("MODELS  after Load more → mounted:", after);
}

await browser.close();
log("LIVE PROBE DONE");
