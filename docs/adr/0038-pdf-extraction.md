# ADR-0038: PDF extraction (P9.3)

**Status:** ACCEPTED (operator blanket pre-approval for P9, 2026-11-22)
**Date:** 2026-11-22
**Extends spec §25 ("PDF extraction" deferred-extension boundary), §12.3
(fetch transport policy — item 13 is lifted, not rewritten), §12.4 (evidence
extraction). Lifts the §25 boundary — approved P9 tasks may extend it
(§1.4 non-goals: "PDF extraction" is a listed non-goal "until" an approved
P9 task extends it).**

## Context

§12.3(13) is a *baseline* invariant: "PDF returns
`unsupported_content_type`; it is not silently indexed as text." The hardened
transport (`tools/transport.py`) enforces it by content-type admission:
`ALLOWED_CONTENT_TYPES = {text/html, application/xhtml+xml, text/plain}`, and
a PDF body is never even retained (`res.body == b""` on the typed outcome —
pinned by `tests/unit/test_transport_fetch.py::test_unsupported_content_type_pdf`).

P9.3 extends the boundary with an *operator-gated* PDF path: when the
operator sets `AGORA_FETCH_ALLOW_PDF=true`, `fetch_url` (and the operator's
`inject-evidence`) accept `application/pdf`, extract the text layer with
`pypdf` (pure-Python, no native deps, v7.1.1), and feed the extracted text
into the EXISTING §12.4 pipeline (versioned NFKC normalization → hash →
dedup → segmentation → transactional visibility grant). A PDF that is
indexed is indexed through the exact same code as an HTML document, so
every downstream guarantee — offset identity, dedup triple, grant
transactionality, passage authorization — is inherited, not re-implemented.

Default behavior is unchanged: the flag defaults to `false`, and with it off
a PDF fetch returns the identical `unsupported_content_type` outcome of
§12.3(13). The existing pins (transport unit test, evidence integration pin)
stay green unmodified.

## Threat model

1. **Extraction CPU bomb (§12.3(14) "bound extraction CPU/time").** A
   5 MiB body (the existing decoded cap, §12.3(10)) can hold thousands of
   pages with pathological content streams. Bound: `AGORA_FETCH_PDF_MAX_PAGES`
   (default 200) caps the pages `extract_text()` is ever asked to parse —
   work is linear in pages parsed, and the body cap bounds the input. A
   document with more pages is indexed for its first N pages (honest
   partial: `normalized_length` reflects what was actually extracted; the
   body cap, not this, is the memory bound).
2. **Malformed / encrypted / empty PDFs.** `pypdf` raises
   (`PdfReadError` family, `EmptyFileError`, `FileNotDecryptedError`) on
   junk bytes, zero-length bodies, and encrypted files. All are caught at
   the extraction boundary and mapped to TYPED outcomes —
   `pdf_error` (code `pdf_parse_error` / `pdf_encrypted`) or `empty` —
   never a crash, never a silent text index. Detail strings carry machine
   codes only (no page content, no library tracebacks), consistent with the
   transport's §12.3(16) redaction discipline.
3. **Image-only (scanned) PDFs.** No text layer → extraction returns no
   text → the honest `empty` outcome (same as an HTML page with no
   extractable content). OCR is out of scope (no vision budget in the
   :8090-only LLM envelope; a future extension).
4. **No new network surface.** PDFs arrive through the SAME hardened fetch
   (DNS pinning, SSRF class denials, redirect revalidation, caps). Only the
   content-type admission set changes, and only when the operator opted in.
5. **No permission change.** `fetch_url` authorization, the room grant,
   passage visibility, and the dedup identity are untouched. The only new
   state is `SourceVersion.fetch_type = "pdf"` (previously always `"http"`),
   which makes the content class VISIBLE in the source read (§16.2) instead
   of letting a PDF masquerade as an HTML fetch — this is the
   "not silently indexed" guarantee carried forward into the extended mode.

## Permission analysis

- **Operator** (the only actor who can flip `AGORA_FETCH_ALLOW_PDF`): gains
  the ability to admit a new content type into the fetch policy. This is
  the same class of decision as `AGORA_FETCH_DENY_NETWORKS` — a
  transport-policy knob, validated by the SEC-4 safety gate like its
  siblings. The model can never set it (settings are process-wide, not
  per-call; §12.3(12) "policy comes from composition (settings), never the
  model" — the per-use `content_types` argument follows the same rule).
- **Agents**: no new tool, no new argument on `fetch_url` (args stay
  `{url}`), no new action type. An agent that is allowed `fetch_url` today
  can, once the operator opts in, fetch a PDF URL it could already fetch
  and be denied on. No authorization surface widens.
- **Search provider fetcher** (`tools/search.py`, the §12.2 fixed SearXNG
  pin): explicitly NOT changed — it admits `application/json` only and never
  a model-supplied URL, so PDFs cannot enter through that route.

## Migration plan

- **No schema migration.** `SourceVersion.fetch_type` is `String(32)`
  (nullable); the new value `"pdf"` needs no DDL. `normalized_hash` /
  `normalization_version` identity is content-derived and unchanged.
- **Dependency:** `pypdf==7.x` (newest stable, pure Python — no native
  wheels, no sandbox escape surface; installed via `uv add pypdf`).
- **Rollback:** unset the flag (or deploy the prior commit). Indexed PDF
  versions remain valid library rows (they are ordinary source versions);
  new PDF fetches revert to `unsupported_content_type`.

## Changes

1. `settings.py`: `AGORA_FETCH_ALLOW_PDF: bool = False`,
   `AGORA_FETCH_PDF_MAX_PAGES: int = 200` (fetch section, SEC-4 siblings).
2. `tools/transport.py`: `web_extract_content_types(*, allow_pdf)` helper —
   the web-extraction admission set (text types, + PDF when opted in). The
   default `ALLOWED_CONTENT_TYPES` constant and the search-route set are
   unchanged.
3. `tools/pdf_extract.py` (NEW, pure): `extract_pdf_text(body, *,
   max_pages) -> PdfExtraction` — `Extraction` on success (reuses
   `tools/extract.py::Extraction`, so the §12.4 pipeline is shared
   verbatim), typed `PdfFailure` (`parse_error` / `encrypted`) otherwise.
   Best-effort title from PDF metadata. All `pypdf` exceptions contained.
4. `services/evidence.py`: `record_fetch_result` branches on
   `fetch.content_type == "application/pdf"` → PDF path; `fetch_type="pdf"`
   on the version row; `pdf_error` outcome for unparseable bodies;
   `empty` for no-text-layer.
5. `services/tool_exec.py`: `_fetch_url` maps `ev.outcome == "pdf_error"`
   → `code="pdf_error"`. **Latent-bug fix (recorded here per spec-ambiguity
   rule):** the same mapping checked `ev.outcome == "oversized"` while
   `evidence.py` returns `"oversize"` — a tool-level oversize therefore
   surfaced as `unsupported_content_type`. Now `"oversize"` end to end.
6. `tools/dev_fixture.py`: deterministic `/dev-evidence.pdf` route (hand-
   written minimal PDF, fixed text → identical bytes every build) so
   fake-mode `inject-evidence` can drive the PDF path end to end (§16.6
   "fixtures cover normal documents").
7. Construction sites `runtime/tools.py` + `runtime/worker.py`: pass
   `content_types=web_extract_content_types(allow_pdf=settings.AGORA_FETCH_ALLOW_PDF)`
   to the web-extraction fetchers (the search-route fetcher keeps its
   json-only set).

## Threat: why NOT `pypdf` streaming / other libs

`pypdf` is pure Python (no C extension → no arbitrary-code surface beyond
Python), actively maintained, and its exceptions are inspectable.
`pdfminer.six` would work but pulls a second parser for one use;
`pypdfium2` is native (rendering-focused) and heavier. `pypdf` is the
lowest-surface choice.

## Acceptance (tests)

- **Unit (`tests/unit/test_pdf_extract_p93.py`, 9 tests)** — real PDF
  bytes built in-test (no network): valid PDF → extracted text + `Extraction`
  shape; multi-page PDF extracts all pages in order; `max_pages=1` bounds
  the work (page 1 only); default is the operator default (200); invalid
  `max_pages` rejected; zero-length body → typed `parse_error` failure;
  malformed bytes → typed failure; truncated PDF → typed failure (never
  raises on document content).
- **Unit transport (`test_transport_fetch.py`)** — `web_extract_content_types`
  returns the §12.3(13) baseline unchanged when the flag is off and
  baseline ∪ `application/pdf` when it is on; a live fixture-server PDF
  fetch with the PDF-admitting set → `ok`, body retained,
  `content_type == "application/pdf"`; the EXISTING default-set pin
  (`test_unsupported_content_type_pdf`) is unmodified and still green.
- **Integration (`tests/integration/test_pdf_extraction_p93.py`, 7 tests,
  compose PG :5435)** — ADR-0038 acceptance (a)–(f): (a) default off —
  baseline set excludes PDF, PDF fetch result → typed `unsupported`, no
  version row; (b) flag on — admitted PDF body extracted + indexed through
  the §12.4 pipeline (corpus snapshot, T5.2 offset identity, contiguous
  passages, `fetch_type == "pdf"`, grant committed); (b′) re-fetch →
  `duplicate` (dedup triple, no second row); (c) text-less PDF (valid
  structure, empty content stream) → typed `empty`, no version row; (d)
  corrupt body → typed `pdf_error` (code `parse_error`), source row but no
  version row; (e) `max_pages=1` on a 3-page PDF indexes page 1 only;
  (f) size caps already pinned by the transport suite. Plus a live
  `HardenedFetcher` (no mocks) round-trip: the dev-fixture
  `/dev-evidence.pdf` route admitted byte-for-byte when the flag is on,
  the same body a typed refusal when it is off.
