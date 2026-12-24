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
 * P3 — one-line plain-language description of each mode, for the wizard.
 * Keeps the operator's mental model honest without explaining the protocol.
 */
export const MODE_DESCRIPTIONS: Record<string, string> = {
  research: "Participants gather evidence, check it against each other, and reach a synthesis.",
  debate: "Two sides argue from opposite positions; an independent voice judges the exchange.",
  independent: "Each participant works on their own; the room collects their independent takes.",
  open_forum: "An ongoing conversation with no fixed phases — posts, proposals and votes as they arise.",
};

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

/**
 * P2 — semantic tone for a post kind (the §17.2 fixed set). Returns a CSS
 * tone suffix; unknown kinds fall back to `default` so they stay visible.
 * The tone is a color/weight hint for the chip — the label text is unchanged
 * (KIND_LABELS in forum-model), so tests on the text still pass.
 */
const KIND_TONES: Record<string, string> = {
  finding: "finding",
  synthesis: "synthesis",
  question: "question",
  evidence_request: "evidence",
  objection: "objection",
  comment: "default",
  framing: "default",
  operator_note: "operator",
};

export function kindTone(kind: string): string {
  return KIND_TONES[kind] ?? "default";
}

/**
 * P2 — semantic tone for a member's free-form stance (String(64), no fixed
 * enum). Keyword-classified so "Supports X" / "agree" / "opposes" / "neutral"
 * each get a color; anything unrecognized (or null) reads as neutral.
 */
export function stanceTone(stance: string | null | undefined): string {
  if (!stance) return "neutral";
  const s = stance.toLowerCase();
  // Negative/against first, word-boundary only: "disagree" contains "agree"
  // and "unsupported" contains "support", so substring order inverted
  // meaning. Negated forms (un-/dis-/non-) read as against.
  if (/(disagree|oppose[sd]?|against|reject(?:s|ed)?|refut(?:e|es|ed)|deny|denies|denied|\bunsupport\w*|\bdisagree\w*|\bnon-?support\w*)/.test(s))
    return "against";
  if (/(agree[sd]?|support(?:s|ed)?|endorse[sd]?|affirm(?:s|ed)?|\bback(?:s|ed)?\b|\bfor\b)/.test(s)) return "for";
  if (/(neutr|abstain|wait|hold|uncommitted|undecided)/.test(s)) return "neutral";
  return "default";
}
