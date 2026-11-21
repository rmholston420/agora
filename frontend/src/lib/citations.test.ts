import { describe, expect, it } from "vitest";
import { citationStatus, highlightHtml } from "./citations";

describe("citationStatus", () => {
  it("maps each wire verification mode to its status", () => {
    expect(citationStatus("exact_match").status).toBe("verified");
    expect(citationStatus("exact_match", 1).version).toBe(1);
    expect(citationStatus("normalized_match").status).toBe("normalized");
    expect(citationStatus("not_found").status).toBe("unverified");
  });

  it("treats a null mode as unchecked and an unknown mode as unverified", () => {
    expect(citationStatus(null).status).toBe("unchecked");
    expect(citationStatus(null).mode).toBeNull();
    expect(citationStatus("some_future_mode").status).toBe("unverified");
  });

  it("provides human labels", () => {
    expect(citationStatus("exact_match").label).toBe("verified");
    expect(citationStatus("normalized_match").label).toBe("normalized match");
    expect(citationStatus("not_found").label).toBe("not found");
  });
});

describe("highlightHtml", () => {
  const html = "<p>The design uses a double-walled containment vessel.</p>";

  it("wraps exact occurrences in a mark", () => {
    const out = highlightHtml(html, ["double-walled"]);
    expect(out).toContain('<mark class="citation-hl">double-walled</mark>');
    // Surrounding text is preserved and the original <p> structure intact.
    expect(out).toMatch(/^<p>/);
    expect(out).toContain("containment vessel.");
  });

  it("is case- and internal-whitespace-insensitive", () => {
    const out = highlightHtml(html, ["Double-Walled"]);
    expect(out).toContain('<mark class="citation-hl">double-walled</mark>');
    // Multi-word quote with a collapsed whitespace run matches across spaces.
    const out2 = highlightHtml("<p>It is a double-walled containment vessel</p>", ["containment   vessel"]);
    expect(out2).toContain('<mark class="citation-hl">containment vessel</mark>');
  });

  it("returns the input unchanged when nothing matches", () => {
    expect(highlightHtml(html, ["quantum"])).toBe(html);
  });

  it("is a no-op for blank or empty quote lists", () => {
    expect(highlightHtml(html, [])).toBe(html);
    expect(highlightHtml(html, ["   "])).toBe(html);
  });

  it("highlights multiple distinct quotes", () => {
    const out = highlightHtml(html, ["design", "vessel"]);
    expect(out).toContain('<mark class="citation-hl">design</mark>');
    expect(out).toContain('<mark class="citation-hl">vessel</mark>');
  });

  it("does not break markup around a match", () => {
    const bold = "<p>It is <strong>double-walled</strong> by design.</p>";
    const out = highlightHtml(bold, ["double-walled"]);
    expect(out).toContain("<strong>");
    expect(out).toContain('<mark class="citation-hl">double-walled</mark>');
    // The mark sits inside the <strong>, markup still balanced.
    expect(out).toMatch(/<strong>[^<]*<mark/);
  });

  it("never highlights inside code spans", () => {
    const code = "<p>Call <code>double-walled()</code> here.</p>";
    expect(highlightHtml(code, ["double-walled"])).toBe(code);
  });

  it("escapes regex metacharacters in quotes", () => {
    const text = "<p>price is 1.5 (per unit) today</p>";
    const out = highlightHtml(text, ["1.5 (per unit)"]);
    expect(out).toContain('<mark class="citation-hl">1.5 (per unit)</mark>');
  });
});
