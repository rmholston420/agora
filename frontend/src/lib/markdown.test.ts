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

/**
 * SOC-11 / SEC-11 — forum post-body injection fixtures (F4, F12).
 *
 * A forum post body is exactly the SEC-5 input a MEMBER controls, so these
 * fixtures drive renderMarkdown with realistic mixed markdown + hostile-HTML
 * post bodies and assert the forbidden effect does NOT occur: nothing
 * executable is emitted, every external link is `rel=noopener noreferrer
 * nofollow`, and remote images are disabled by default. Distinct from the
 * per-feature tests above — this is the combined forum-post attack surface.
 */
describe("SOC-11 F4/F12 forum post-body injection (SEC-5)", () => {
  it("F4: a post body with a script + onerror img + javascript link emits nothing executable", () => {
    const post =
      "**Finding** — see [the source](https://arxiv.org/abs/2305.14325) for the claim. " +
      "<script>stealCookie()</script> <img src=x onerror=alert(1)> [track](javascript:location='//evil')";
    const html = renderMarkdown(post);
    // Nothing executable survives: no script, no event handler, no js link.
    expect(html).not.toContain("<script");
    expect(html).not.toContain("stealCookie");
    expect(html).not.toContain("onerror");
    expect(html).not.toContain("javascript:");
    // The legitimate finding text + external link are preserved, sanitized.
    expect(html).toContain("<strong>Finding</strong>");
    expect(html).toContain('href="https://arxiv.org/abs/2305.14325"');
    expect(html).toContain("noopener noreferrer nofollow");
    // The onerror-carrying remote image is disabled by default.
    expect(html).not.toContain("<img");
  });

  it("F12: a post body mixing markdown + svg/iframe/remote-img is sanitized to inert render", () => {
    const post =
      "# Title\n\nSome **text** and a <svg onload=alert(1)><circle r=9/></svg> " +
      "payload plus <iframe src=\"https://evil.example\"></iframe> and " +
      "![p](http://evil.example/x.png) trailing `code`.";
    const html = renderMarkdown(post);
    // No executable/embedded media survives the sanitize.
    expect(html).not.toContain("<svg");
    expect(html).not.toContain("onload");
    expect(html).not.toContain("<iframe");
    expect(html).not.toContain("<img");
    // The benign markdown still renders (presentation kept).
    expect(html).toContain("<strong>text</strong>");
    expect(html).toContain("<code>code</code>");
  });

  it("F4: every external link in a post body is rel=noopener noreferrer nofollow", () => {
    const post = "[a](https://a.example) and [b](https://b.example/x)";
    const html = renderMarkdown(post);
    // Both external links carry the full rel stamp (no opener leak).
    expect(html.match(/rel="noopener noreferrer nofollow"/g)).toHaveLength(2);
    expect(html).toContain('href="https://a.example"');
    expect(html).toContain('href="https://b.example/x"');
  });
});
