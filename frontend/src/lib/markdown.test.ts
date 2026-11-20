/**
 * SEC-5 sanitized-renderer fixtures (spec §16 / T0.4).
 * Inert XSS + unsafe-link matrix: nothing dangerous may survive renderMarkdown.
 */
import { describe, expect, it } from "vitest";
import { renderMarkdown } from "./markdown";

describe("SEC-5 sanitized markdown", () => {
  it("renders basic markdown", () => {
    const html = renderMarkdown("**bold** and `code`");
    expect(html).toContain("<strong>bold</strong>");
    expect(html).toContain("<code>code</code>");
  });

  it("removes supplied <script> (inert XSS fixture)", () => {
    const html = renderMarkdown("hi <script>alert(1)</script> there");
    expect(html).not.toContain("<script");
    expect(html).not.toContain("alert(1)");
  });

  it("strips javascript: links", () => {
    const html = renderMarkdown("[click](javascript:alert(1))");
    expect(html).not.toContain("javascript:");
    expect(html).not.toContain("<a ");
  });

  it("strips data: and vbscript: links", () => {
    expect(renderMarkdown("[a](data:text/html,<script>alert(1)</script>)")).not.toContain("data:");
    expect(renderMarkdown("[a](vbscript:alert(1))")).not.toContain("vbscript:");
  });

  it("keeps https links with noopener noreferrer nofollow + target=_blank", () => {
    const html = renderMarkdown("[site](https://example.com/x)");
    expect(html).toContain('href="https://example.com/x"');
    expect(html).toContain('target="_blank"');
    expect(html).toContain("noopener noreferrer nofollow");
  });

  it("keeps mailto links without target=_blank", () => {
    const html = renderMarkdown("[mail](mailto:a@b.c)");
    expect(html).toContain('href="mailto:a@b.c"');
    expect(html).not.toContain("target=");
  });

  it("disables remote images by default", () => {
    const html = renderMarkdown("![x](https://example.com/e.png)");
    expect(html).not.toContain("<img");
  });

  it("allows http(s) images only when opted in, and never other schemes", () => {
    const on = renderMarkdown("![x](https://example.com/e.png)", { allowImages: true });
    expect(on).toContain("<img");
    expect(on).toContain("https://example.com/e.png");
    const off = renderMarkdown("![x](data:image/png;base64,AAA)", { allowImages: true });
    expect(off).not.toContain("<img");
  });

  it("removes on* event handler attributes", () => {
    const html = renderMarkdown('<p onclick="alert(1)">hi</p>');
    expect(html).not.toContain("onclick");
  });

  it("removes inline styles", () => {
    const html = renderMarkdown('<p style="background:url(javascript:alert(1))">hi</p>');
    expect(html).not.toContain("style=");
  });

  it("never emits script/iframe/form tags from any input", () => {
    const evil = "<iframe src=x></iframe><form><input></form><object data=x></object>";
    const html = renderMarkdown(evil);
    expect(html).not.toContain("<iframe");
    expect(html).not.toContain("<form");
    expect(html).not.toContain("<input");
    expect(html).not.toContain("<object");
  });
});
