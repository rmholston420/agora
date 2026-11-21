/**
 * T5.6 citation helpers (spec §13 "Evidence and claim rules", T-CIT-1/2, T-VER-1).
 *
 * The forum already renders one line per post citation. T5.6 upgrades that
 * line into a status UI (quote verification mode → verified / normalized /
 * unverified) and highlights the cited quote inside the post body so an
 * operator can inspect WHERE a citation points at a glance.
 *
 * The verifier stores three wire modes (backend `agora.services.quote_verifier`):
 *   - `exact_match`       → the stored quote appears byte-for-byte (offsets valid)
 *   - `normalized_match`  → the quote matches after NFKC + whitespace collapse
 *   - `not_found`         → the quote could not be located in the passage
 * A `null` mode means no verification was performed (legacy / operator pasted).
 */

export type CitationStatus = "verified" | "normalized" | "unverified" | "unchecked";

export interface CitationStatusInfo {
  status: CitationStatus;
  /** Human label for the badge. */
  label: string;
  /** Wire mode the status was derived from (null when unchecked). */
  mode: string | null;
  /** Verification schema version, when present. */
  version: number | null;
}

const MODE_TO_STATUS: Record<string, CitationStatus> = {
  exact_match: "verified",
  normalized_match: "normalized",
  not_found: "unverified",
};

const LABELS: Record<CitationStatus, string> = {
  verified: "verified",
  normalized: "normalized match",
  unverified: "not found",
  unchecked: "unchecked",
};

export function citationStatus(
  mode: string | null,
  version: number | null = null,
): CitationStatusInfo {
  if (mode === null) {
    return { status: "unchecked", label: LABELS.unchecked, mode: null, version: null };
  }
  const status = MODE_TO_STATUS[mode] ?? "unverified";
  return { status, label: LABELS[status], mode, version };
}

interface Span {
  start: number;
  end: number;
}

/** Escape a quote for safe use inside a RegExp. */
function escapeRegExp(s: string): string {
  return s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

/**
 * Build a case-insensitive regex from a quote, tolerant of whitespace-run
 * differences (mirrors the verifier's NFKC + whitespace collapse). The quote
 * is split into tokens, each escaped, and re-joined with a whitespace class so
 * runs of spaces in the body still match. Trailing punctuation in the body
 * (e.g. "vessel.") does not block a match — the pattern only needs the quote's
 * characters.
 */
function quotePattern(quote: string): RegExp | null {
  const WHITESPACE_CLASS = String.fromCharCode(92) + "s+"; // regex: backslash-s-plus
  const toks = quote
    .normalize("NFKC")
    .split(/\s+/)
    .filter(Boolean)
    .map(escapeRegExp);
  if (toks.length === 0) return null;
  return new RegExp(toks.join(WHITESPACE_CLASS), "i");
}

/** Find the first match of a quote in a text node, or null. */
function findQuote(text: string, quote: string): Span | null {
  const re = quotePattern(quote);
  if (!re) return null;
  const m = re.exec(text);
  return m ? { start: m.index, end: m.index + m[0].length } : null;
}

/**
 * Highlight quoted text inside an already-sanitized HTML string (the output of
 * `renderMarkdown`). Operates on TEXT NODES only — markup is never touched —
 * and wraps each occurrence of a quote in `<mark class="citation-hl">`.
 *
 * Matching is case- and whitespace-insensitive (token identity), so quotes
 * differing from the body only by case/whitespace still highlight (mirrors the
 * verifier's `normalized_match` mode). Returns the input unchanged when no
 * quote applies.
 */
export function highlightHtml(html: string, quotes: string[]): string {
  const clean = quotes.filter((q) => q.trim().length > 0);
  if (clean.length === 0) return html;

  const doc = new DOMParser().parseFromString(html, "text/html");
  const walker = doc.createTreeWalker(doc.body, NodeFilter.SHOW_TEXT, {
    acceptNode(node) {
      const p = node.parentElement;
      if (!p) return NodeFilter.FILTER_REJECT;
      const tag = p.nodeName.toLowerCase();
      // Never break code/inline-code (quotes there are code, not prose) and
      // never descend into marks we create or script/style.
      if (tag === "script" || tag === "style" || tag === "mark" || tag === "code" || tag === "pre") {
        return NodeFilter.FILTER_REJECT;
      }
      return NodeFilter.FILTER_ACCEPT;
    },
  });

  const textNodes: Text[] = [];
  while (walker.nextNode()) textNodes.push(walker.currentNode as Text);
  let changed = false;

  for (const node of textNodes) {
    const text = node.nodeValue ?? "";
    if (!text.trim()) continue;
    const spans: Span[] = [];
    for (const quote of clean) {
      const span = findQuote(text, quote);
      if (span) spans.push(span);
    }
    if (spans.length === 0) continue;
    // Merge overlapping/adjacent spans (leftmost wins).
    spans.sort((a, b) => a.start - b.start || a.end - b.end);
    const merged: Span[] = [];
    for (const s of spans) {
      const last = merged[merged.length - 1];
      if (last && s.start < last.end) {
        last.end = Math.max(last.end, s.end);
      } else {
        merged.push({ ...s });
      }
    }
    const frag = doc.createDocumentFragment();
    let i = 0;
    for (const s of merged) {
      if (s.start > i) frag.append(doc.createTextNode(text.slice(i, s.start)));
      const mark = doc.createElement("mark");
      mark.className = "citation-hl";
      mark.textContent = text.slice(s.start, s.end);
      frag.append(mark);
      i = s.end;
    }
    if (i < text.length) frag.append(doc.createTextNode(text.slice(i)));
    node.replaceWith(frag);
    changed = true;
  }
  return changed ? doc.body.innerHTML : html;
}
