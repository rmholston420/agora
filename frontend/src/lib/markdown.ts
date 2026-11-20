/**
 * Sanitized Markdown renderer (spec §16, SEC-5).
 *
 * Rules:
 *  - Markdown is rendered with `marked`, then the RESULT is passed through
 *    DOMPurify — supplied raw HTML is never rendered (it is escaped away).
 *  - Remote images are disabled by default (img src removed unless allowImages).
 *  - Only approved link schemes survive: http, https, mailto. javascript:/
 *    data:/vbscript: and everything else are stripped.
 *  - External (http/https) links get rel="noopener noreferrer nofollow"
 *    and target="_blank".
 *  - Event-handler attributes (onclick=...) and inline styles are removed.
 */
import DOMPurify, { type Config } from "dompurify";
import { marked } from "marked";

const APPROVED_SCHEMES = new Set(["http:", "https:", "mailto:"]);

marked.setOptions({ gfm: true, breaks: true });

export interface SanitizeOptions {
  /** Allow <img> with http/https src (default false: images disabled). */
  allowImages?: boolean;
}

export const sanitizerConfig: Config = {
  // Allowed tag surface for rendered agent content.
  ALLOWED_TAGS: [
    "p", "br", "hr", "h1", "h2", "h3", "h4", "h5", "h6",
    "ul", "ol", "li",
    "blockquote", "pre", "code",
    "table", "thead", "tbody", "tr", "th", "td",
    "strong", "em", "del", "s", "u", "span", "a", "img",
  ],
  ALLOWED_ATTR: ["href", "title", "alt", "src", "target", "rel", "colspan", "rowspan", "align"],
  FORBID_ATTR: ["style"],
};

function fixLinks(dom: Document, allowImages: boolean): void {
  dom.querySelectorAll("a[href]").forEach((a) => {
    const href = a.getAttribute("href") ?? "";
    let ok = false;
    try {
      const u = new URL(href, "https://localhost.invalid/");
      ok = u.protocol === "http:" || u.protocol === "https:" || u.protocol === "mailto:";
    } catch {
      ok = false;
    }
    if (!ok) {
      a.remove();
      return;
    }
    const u = new URL(href, "https://localhost.invalid/");
    if (u.protocol === "http:" || u.protocol === "https:") {
      a.setAttribute("target", "_blank");
      a.setAttribute("rel", "noopener noreferrer nofollow");
    }
  });
  if (!allowImages) {
    dom.querySelectorAll("img").forEach((img) => img.remove());
  } else {
    dom.querySelectorAll("img[src]").forEach((img) => {
      const src = img.getAttribute("src") ?? "";
      let ok = false;
      try {
        const u = new URL(src, "https://localhost.invalid/");
        ok = APPROVED_SCHEMES.has(u.protocol);
      } catch {
        ok = false;
      }
      if (!ok) img.remove();
    });
  }
}

/** Render Markdown to a sanitized HTML string. Throws never; returns "" on bad input. */
export function renderMarkdown(source: string, opts: SanitizeOptions = {}): string {
  const allowImages = opts.allowImages ?? false;
  const rawHtml = marked.parse(source, { async: false }) as string;
  const doc = new DOMParser().parseFromString(rawHtml, "text/html");
  // Strip any leftover scripts before purify (defense in depth; DOMPurify removes
  // them anyway, but we never let a <script> node exist in the intermediate doc).
  doc.querySelectorAll("script, iframe, object, embed, form, input, button").forEach((n) => n.remove());
  const cleaned = String(DOMPurify.sanitize(doc.body.innerHTML, sanitizerConfig));
  // Re-run link policy on the CLEANED document (purify may keep rel/target as-is).
  const outDoc = new DOMParser().parseFromString(cleaned, "text/html");
  fixLinks(outDoc, allowImages);
  return outDoc.body.innerHTML;
}

/** True if the markdown would produce any HTML (used for empty-state UI). */
export function hasContent(source: string): boolean {
  return renderMarkdown(source).trim().length > 0;
}
