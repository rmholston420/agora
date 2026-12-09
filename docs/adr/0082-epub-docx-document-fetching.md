# ADR-0082: EPUB + DOCX document fetching (the P9.3 PDF's sibling)

**Status:** ACCEPTED (operator-directed, 2026-12-09: "Agora needs to be able to fetch PDF's and other types of documents")
**Date:** 2026-12-09
**Extends spec §12.3 (fetch transport policy — item 13 is lifted, not rewritten,
for a second content class), §12.4 (evidence extraction). Sibling of
ADR-0038 (P9.3 PDF extraction); shares its SEC-4 operator-gate posture and its
"no sandbox escape surface" dependency rationale.**

## Context

ADR-0038 (P9.3) built the PDF path: an operator-gated `AGORA_FETCH_ALLOW_PDF`
that admits `application/pdf`, extracts the text layer with `pypdf`, and feeds
the text into the EXISTING §12.4 pipeline so a PDF is indexed exactly like HTML
(`fetch_type = "pdf"`). That capability was **built but gated off in
production** — `deploy/.env.deploy` never set it, so a live worker still
rejected PDFs. This was confirmed in the field on 2026-12-08 (the C-1
un-snippetable-source debate): the evidence-auditor seat ran a LIVE `fetch_url`
on a PDF and the platform rejected it with *"binary or unsupported types (e.g.
a .pdf link) are rejected."* The PDF extractor existed; the gate simply stayed
closed.

This ADR does two things in one change:

1. **Enables the already-built PDF path** in the packaged deployment
   (flip `AGORA_FETCH_ALLOW_PDF=true` durably). Zero new code — closes C-1's
   exact finding.
2. **Adds EPUB + DOCX** extraction as the PDF's direct sibling: an
   operator-gated `AGORA_FETCH_ALLOW_DOCUMENTS` that admits the EPUB/DOCX
   content types, extracts their text with the **Python standard library only**
   (`zipfile` + `xml.etree.ElementTree` + the existing trafilatura HTML path for
   EPUB content docs), and feeds the text into the SAME §12.4 pipeline
   (`fetch_type = "epub"` / `"docx"`).

The load-bearing difference from PDF, learned from a real-server recon
(2026-12-08): **servers are unreliable about declaring EPUB/DOCX content
types** — they routinely send `application/octet-stream` or `application/zip`
instead of the canonical `application/epub+zip` /
`application/vnd.openxmlformats-officedocument.wordprocessingml.document`.
PDF, by contrast, is declared `application/pdf` reliably. So for EPUB/DOCX the
declared content-type **cannot** be the dispatch authority.

## Dispatch authority: magic bytes, not the declared type

The content-type admission gate (transport, §12.3(12)/(13)) admits a body only
when its *declared* type is allowed. For EPUB/DOCX that gate is widened under
the operator flag to admit, in addition to the two canonical doc types, the two
**binary catch-alls** (`application/octet-stream`, `application/zip`) — the
types the misdeclared servers actually send. But admitting a catch-all type is
NOT the same as treating the body as a document. Once the transport retains a
body under any of the four document-relevant types, the evidence seam
(`record_fetch_result`) classifies the RETAINED (already byte-capped) body by
its **magic bytes** (`doc_extract.classify_document`):

* `%PDF-` → `"pdf"` (the P9.3 path, unchanged)
* `PK\x03\x04` + an uncompressed `mimetype` == `application/epub+zip` → `"epub"`
* `PK\x03\x04` + a `word/document.xml` member → `"docx"`
* anything else → `None` → a **typed `unsupported` refusal** (a `Source` row is
  written, but NO version row — the §12.3(13) "not silently indexed as text"
  guarantee survives intact for the unrecognized-binary case).

This is strictly safer than dispatching on the declared type: a server that
lies about the content type (a ZIP declared as octet-stream, or — worse — a
non-document declared as a doc type) is caught at the body. The declared type
only decides whether the body is *retained for inspection*; the body decides
what it *is*.

## Threat model

1. **Extraction CPU/memory bomb (§12.3(14), §12.3(10)).** EPUB and DOCX are
   both ZIP containers; a crafted ZIP can declare a tiny compressed size that
   decompresses to gigabytes (a classic zip bomb) or hold thousands of
   chapters. Bounds, independently applied:
   * **per-entry decompression cap** — a single ZIP entry (an EPUB content doc
     or the DOCX `document.xml`) whose *declared* uncompressed size exceeds
     4 MiB is **skipped, never decompressed** (checked against `ZipInfo`
     metadata before any `read()`). A real chapter is far under 4 MiB.
   * **chapter budget** — `AGORA_FETCH_EPUB_MAX_CHAPTERS` (default 200) caps
     how many spine items are ever read; work is linear in chapters. DOCX
     reads a single part, so it needs no budget.
   * **total-text cap** — extraction stops accumulating once ~400 000
     normalized characters are reached (bounds a document with many small
     chapters whose per-entry size is individually under the cap).
   * **body cap** — the inherited §12.3(10) transport byte cap bounds the
     whole input before any extraction.
2. **Malformed / truncated documents.** Every parse failure is mapped to a
   typed `DocFailure(kind="parse_error", detail=<machine code>)` — never a
   crash, never a silent text index. The visible outcome is `doc_error`
   (a `Source` row, no version row), mirroring P9.3's `pdf_error`.
3. **Unrecognized binary (§12.3(13) preserved).** The catch-all admission
   admits *bytes for inspection*, not *trust*. A body that is not PDF/EPUB/
   DOCX by magic bytes is a typed `unsupported` refusal.
4. **No new sandbox-escape surface (the ADR-0038 rationale, applied).** A
   worker runs behind the §12.3 SSRF gate + byte caps in a constrained
   image. `pypdf` was acceptable for PDF because it is pure-Python with no
   native code. EPUB (Open Container Format = ZIP + XHTML) and DOCX (OOXML =
   ZIP + XML) are plain ZIP+XML, so the STDLIB (`zipfile` +
   `ElementTree`) + the existing trafilatura HTML extractor cover them with
   **zero new native dependencies** — no new compiled library to escape the
   sandbox, no new build surface in the image. (No `ebooklib`, `python-docx`,
   `mammoth`, `pdfminer`, or `pandoc`.)
5. **SSRF, redirect revalidation, DNS-rebinding, decompression-bomb, and
   URL-credential gates are UNCHANGED** — they run in the transport, before
   any extraction, and are content-type-agnostic. This ADR touches only the
   content-type admission set and the post-transport extraction dispatch.

## Permission analysis

* **Default is closed.** `AGORA_FETCH_ALLOW_DOCUMENTS` defaults to `false`;
  with it off the admission set is byte-identical to the §12.3(13) baseline
  (no doc types, no catch-alls) and a misdeclared EPUB is the typed
  `unsupported` refusal. The existing pins
  (`test_unsupported_content_type_pdf`, the PDF baseline pin) stay green
  unmodified.
* **PDF and documents are INDEPENDENT gates.** `AGORA_FETCH_ALLOW_PDF` and
  `AGORA_FETCH_ALLOW_DOCUMENTS` are separate operator decisions. Enabling
  documents does NOT enable PDF (a body declared `application/pdf` is still
  refused unless its own gate is open) — pinned by
  `test_pdf_still_refused_without_its_own_gate`.
* **Production posture: both on (a standing capability, not a per-round
  lever).** Unlike the forum salvage levers (per-round single-lever boundary),
  document fetching is a durable platform capability the operator opted into
  by name. So `deploy/compose.app.yaml` sets it inline with a `true` default
  (`${AGORA_FETCH_ALLOW_...:-true}`) — a plain recreate keeps the gate OPEN —
  and the operator opts OUT by setting the var to `false`. `deploy/.env.deploy`
  carries the same `true` values as the durable `env_file` fallback. (The
  FLAG-DRIVEN LEVER pitfall is respected: the flag is present in BOTH the
  inline `environment:` and the `env_file` in the same commit, so neither
  resolution path can silently re-close the gate. Precedence was verified
  empirically against the live worker, where the env_file `true` values for the
  salvage levers take effect over the inline `:-false`.)

## Migration plan

None. `SourceVersion.fetch_type` is `String(32)` (not a Postgres enum), so the
new values `"epub"` / `"docx"` need **no migration** — one whole risk class
eliminated. No schema change, no backfill, no data migration.

## Changes

* **`tools/doc_extract.py`** (NEW, ~340 lines, pure stdlib) —
  `classify_document(body) -> "pdf"|"epub"|"docx"|None` (magic-byte dispatch
  authority); `extract_epub_text(body, *, max_chapters) -> Extraction|DocFailure`
  (spine-ordered, manifest-resolved, namespace-agnostic, per-entry + total-text
  bounded); `extract_docx_text(body) -> Extraction|DocFailure` (paragraph/
  `w:t`-run extraction, `w:tab`/`w:br` mapped); typed `DocFailure(kind, detail)`.
  Returns the SAME `Extraction(text, title)` shape the HTML/PDF paths produce.
* **`tools/transport.py`** — new constants `EPUB_CONTENT_TYPE`,
  `DOCX_CONTENT_TYPE`, `BINARY_CATCHALL_CONTENT_TYPES` (octet-stream + zip);
  `web_extract_content_types(allow_pdf, allow_documents)` — the doc types +
  catch-alls are admitted only when `allow_documents=True`; default is
  byte-identical to before.
* **`services/evidence.py`** — `record_fetch_result(..., doc_max_chapters=200)`;
  the PDF-only `is_pdf` branch is replaced by a document-aware dispatch keyed on
  the body's magic-byte class (canonical doc type OR catch-all → classify →
  per-class extractor → `fetch_type` = pdf|epub|docx; unrecognized binary →
  typed `unsupported`; extractor failure → typed `doc_error`).
* **`services/tool_exec.py`** (`ToolDeps.doc_max_chapters`),
  **`services/evidence_injection.py`** (thread `doc_max_chapters`),
  **`runtime/tools.py` + `runtime/worker.py`** (the two
  `web_extract_content_types` construction sites pass
  `allow_documents=settings.AGORA_FETCH_ALLOW_DOCUMENTS`) — all updated in the
  same commit (ADR-0040 "can't drift" rule).
* **`settings.py`** — `AGORA_FETCH_ALLOW_DOCUMENTS` (default `False`) +
  `AGORA_FETCH_EPUB_MAX_CHAPTERS` (default 200, `ge=1`).
* **`tools/dev_fixture.py`** — `/dev-evidence.epub` + `/dev-evidence.docx`
  routes (deterministic bytes — fixed ZIP `date_time`, OCF `mimetype`
  STORED — so the served payload is stable across runs).
* **`core/tools.py`** — the stale failure feedback ("e.g. a .pdf or binary")
  updated to reflect the operator-gated document capability.
* **`deploy/.env.deploy` + `deploy/compose.app.yaml`** — the two gates on in
  production (durable + recreate-proof, see Permission analysis).

## Acceptance (tests)

* **Unit** (`tests/unit/test_doc_extract_0082.py`, 28 tests) —
  `classify_document` (pdf/epub/docx/None, bad-zip, plain-zip, junk, empty);
  EPUB success (reading order + title), `max_chapters` bound, every typed
  failure kind, the per-entry zip-bomb skip, `max_chapters=0` raises; DOCX
  success (paragraphs + title) + every failure kind; the transport admission
  gate (baseline unchanged, documents admit doc types + catch-alls but NOT
  pdf, flags combine); and the live transport against a **misdeclared** EPUB
  fixture (octet-stream) — refused at baseline, admitted + body retained +
  classifies as epub under the gate.
* **Integration** (`tests/integration/test_document_extraction_0082.py`, 8
  tests) — the full `record_fetch_result` seam against the scratch PostgreSQL:
  (a) baseline pin unchanged; (b) misdeclared EPUB indexed through the SAME §12.4
  pipeline as HTML with `fetch_type="epub"` + full offset-identity +
  binary-body `original_length`; (c) DOCX → `fetch_type="docx"`; (d)
  `doc_max_chapters=1` indexes chapter 1 only; (e) unrecognized binary → typed
  `unsupported` (source row, no version); (f) marker-valid-but-spine-less EPUB
  → typed `doc_error`; live dev-fixture EPUB/DOCX admitted byte-for-byte under
  the gate, refused under the default set.
* **Regression** — the P9.3 PDF suite (`test_pdf_extraction_p93.py`, 6 tests)
  and the full unit suite (2207 tests) stay green: the PDF path is unchanged,
  the baseline admission pin is intact, and no load-bearing module regressed.

**Live field validation (pending operator GO, ≥1h-GPU rule):** a surgical
packaged-worker deploy + a live in-room `fetch_url` on a real PDF and a real
EPUB/DOCX URL, asserting `fetch_type` = pdf|epub|docx and non-empty
`extracted_text`, would confirm the C-1 finding is closed end-to-end.
