import { execFile } from "node:child_process";
import { promisify } from "node:util";
import { writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const execFileAsync = promisify(execFile);
const here = dirname(fileURLToPath(import.meta.url));
const SNAPSHOT_PATH = join(here, ".e2e-pre-run-rooms.json");

/**
 * Global setup: snapshot the set of visible (non-archived) room IDs
 * BEFORE the run. The teardown then archives only rooms that APPEARED
 * during the run — no title heuristics, so human rooms can never be
 * caught by a pattern miss, and new fixture title patterns
 * (child investigation, eval11e-*, forum-<hex>, lib-w-*, …) are
 * handled automatically.
 *
 * Never fails the suite: on DB unreachable the snapshot is written
 * empty and the teardown degrades to the keep-list-only fallback.
 */
export default async function globalSetup(): Promise<void> {
  if (process.env.AGORA_E2E_ARCHIVE === "0") {
    writeFileSync(SNAPSHOT_PATH, JSON.stringify([]));
    return;
  }
  const pg = process.env.AGORA_E2E_PG ?? "podman exec agora-postgres psql -U agora -d agora -tA";
  const [cmd, ...args] = pg.split(/\s+/);
  try {
    const { stdout } = await execFileAsync(
      cmd,
      [...args, "-c", "SELECT id::text FROM agora.rooms WHERE archived_at IS NULL;"],
      { timeout: 30_000 },
    );
    const ids = stdout
      .trim()
      .split("\n")
      .map((line) => line.trim())
      .filter(Boolean);
    writeFileSync(SNAPSHOT_PATH, JSON.stringify(ids));
    console.log(`[e2e setup] pre-run visible rooms snapshotted: ${ids.length}`);
  } catch (err) {
    writeFileSync(SNAPSHOT_PATH, JSON.stringify([]));
    console.warn(
      `[e2e setup] could not snapshot rooms (teardown will use keep-list only): ${
        err instanceof Error ? err.message : String(err)
      }`,
    );
  }
}
