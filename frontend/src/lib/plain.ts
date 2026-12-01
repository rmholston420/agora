/**
 * Plain-language vocabulary for the non-technical view (GUI redesign P1).
 *
 * The domain uses operator vocabulary — rooms, agents, runs, activations,
 * claims. A non-technical user doesn't know that architecture, so every
 * surface label gets a translation here in ONE place: components call
 * `plainTerm(rawTerm)` for the user-facing text, and the raw value stays in
 * data attributes / testids / the expert view. Unknown values pass through
 * unchanged, so nothing can render as "undefined".
 */

/** room status → what the user should think is happening right now. */
export function plainStatus(status: string): string {
  switch (status) {
    case "running":
      return "Discussing";
    case "paused":
      return "Paused";
    case "stepping":
      return "Working";
    case "completed":
      return "Finished";
    case "failed":
      return "Had trouble";
    case "idle":
      return "Ready";
    default:
      return status;
  }
}

/** room mode → the kind of discussion this is. */
export function plainMode(mode: string): string {
  switch (mode) {
    case "debate":
      return "Debate";
    case "research":
      return "Research";
    case "independent":
      return "Independent";
    case "open_forum":
      return "Open forum";
    default:
      return mode;
  }
}

/**
 * Generic term translation. Kept narrow on purpose — the P1 rename pass
 * (nav, lists, detail header, wizard) uses exactly these; P2/P3 add more as
 * they land rather than pre-emptively renaming every string in the app.
 */
const TERMS: Record<string, string> = {
  Rooms: "Discussions",
  "New room": "New discussion",
  room: "discussion",
  rooms: "discussions",
  Agents: "Participants",
  agent: "participant",
  agents: "participants",
};

export function plainTerm(term: string): string {
  return TERMS[term] ?? term;
}

/** Relative, human "when" — "just now", "3 minutes ago", "yesterday". */
export function relativeTime(iso: string | null | undefined): string {
  if (!iso) return "";
  const t = new Date(iso).getTime();
  if (Number.isNaN(t)) return "";
  const diffMs = Date.now() - t;
  const min = Math.floor(diffMs / 60_000);
  if (min < 1) return "just now";
  if (min < 60) return `${min} minute${min === 1 ? "" : "s"} ago`;
  const hr = Math.floor(min / 60);
  if (hr < 24) return `${hr} hour${hr === 1 ? "" : "s"} ago`;
  const day = Math.floor(hr / 24);
  if (day === 1) return "yesterday";
  if (day < 7) return `${day} days ago`;
  return new Date(iso).toLocaleDateString();
}

/**
 * One-line plain-language state for a discussion card: status + activity.
 * `activity` is the relative string from `relativeTime(last_activity_at)`.
 */
export function roomBlurb(status: string, activity: string, archived: boolean): string {
  if (archived) return "Archived — no longer active";
  const base = plainStatus(status);
  if (activity) return `${base} · last active ${activity}`;
  if (status === "idle") return "Ready — no activity yet";
  return base;
}
