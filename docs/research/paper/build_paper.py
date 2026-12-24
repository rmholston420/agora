"""Rebuild main.html from main.md (dark-mode + print CSS, no external assets).

Usage: python3 build_paper.py  (run from docs/research/paper/)
"""

from pathlib import Path

import markdown

CSS = """\
:root { --bg:#ffffff; --fg:#1a1a1a; --accent:#1d4ed8; --muted:#6b7280; --line:#e5e7eb; --code:#f6f8fa; }
@media (prefers-color-scheme: dark) {
  :root { --bg:#0f1115; --fg:#e5e7eb; --accent:#60a5fa; --muted:#9ca3af; --line:#26282e; --code:#161a22; }
}
* { box-sizing: border-box; }
body { background:var(--bg); color:var(--fg); font-family:-apple-system,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;
  line-height:1.6; max-width:46rem; margin:0 auto; padding:2.5rem 1.5rem 4rem; }
h1,h2,h3,h4 { line-height:1.25; font-weight:650; margin-top:2rem; margin-bottom:.8rem; }
h1 { font-size:1.7rem; margin-top:0; border-bottom:2px solid var(--accent); padding-bottom:.5rem; }
h2 { font-size:1.35rem; border-bottom:1px solid var(--line); padding-bottom:.3rem; }
h3 { font-size:1.12rem; }
code { background:var(--code); padding:.12em .35em; border-radius:4px; font-size:.9em;
  font-family:'SF Mono',Menlo,Consolas,monospace; }
pre { background:var(--code); padding:1rem; border-radius:8px; overflow-x:auto; }
pre code { background:none; padding:0; }
table { border-collapse:collapse; width:100%; margin:1.2rem 0; font-size:.92rem; display:block; overflow-x:auto; }
th,td { border:1px solid var(--line); padding:.45rem .6rem; text-align:left; vertical-align:top; }
th { background:var(--code); }
blockquote { border-left:3px solid var(--accent); margin:1rem 0; padding:.3rem 1rem; color:var(--muted); }
a { color:var(--accent); text-decoration:none; }
a:hover { text-decoration:underline; }
hr { border:none; border-top:1px solid var(--line); margin:2.5rem 0; }
strong { font-weight:650; }
@media print { body { max-width:none; padding:0; } a { color:inherit; text-decoration:none; } pre,table { page-break-inside:avoid; } }
"""

def main() -> None:
    here = Path(__file__).resolve().parent
    md = (here / "main.md").read_text(encoding="utf-8")
    body = markdown.markdown(
        md, extensions=["extra", "tables", "toc", "sane_lists", "fenced_code"]
    )
    html = (
        "<!doctype html><html><head><meta charset=utf-8>"
        "<meta name=viewport content='width=device-width,initial-scale=1'>"
        "<title>Evidence-Governed Multi-Agent Debate: A 41-Motion Field Study of the Agora Platform</title>"
        f"<style>\n{CSS}</style></head><body>{body}</body></html>\n"
    )
    (here / "main.html").write_text(html, encoding="utf-8")
    print(f"wrote main.html ({len(html)} bytes, {body.count('<h2')} h2, {body.count('<table')} tables)")


if __name__ == "__main__":
    main()
