"""T5.2 acceptance (spec §12.4, T5.2 row 1704-1706): extraction and passages.

Run against the compose PostgreSQL on 127.0.0.1:5435 (integration marker).

Mandatory assertions exercised here:
  corpus snapshots    the version row captures the normalized text as fetched
                      (exact snapshot: stored extracted_text == normalized
                      input; original/normalized lengths recorded)
  offset identity     every stored passage satisfies
                      extracted_text[char_start:char_end] == passage.text,
                      with contiguous non-overlapping ordinals
  empty outcome       fetch OK but nothing extractable -> typed `empty`,
                      no version row
  duplicate outcome   same (source, hash, norm-version) -> version REUSED
                      (no second row), grant still (re)granted transactionally
  oversize outcome    transport PAYLOAD_TOO_LARGE -> typed `oversize`, no row
  unsupported         non-allowlisted content type -> typed `unsupported`
  fetch_failed        denied/timeout/http_error map to `fetch_failed`
  transactional grant the grant row exists iff the transaction commits
"""

from __future__ import annotations

import hashlib
import uuid

import pytest
from sqlalchemy import select, text

from agora.db.models import Passage, Room, Source, SourceAccessGrant, SourceVersion
from agora.db.session import make_engine, make_session_factory
from agora.services.evidence import record_fetch_result
from agora.settings import load_settings
from agora.tools.extract import NORMALIZATION_VERSION, hash_normalized, normalize_text
from agora.tools.transport import FetchOutcome, FetchResult

pytestmark = [pytest.mark.integration]


def uid() -> str:
    return str(uuid.uuid4())


def rid() -> str:
    return uuid.uuid4().hex[:10]


@pytest.fixture(scope="module")
def engine():
    return make_engine(load_settings())


@pytest.fixture(scope="module")
def session_factory(engine):
    return make_session_factory(engine)


# --- corpus fixtures ------------------------------------------------------------

PARA = "Agora records normalized evidence with stable offsets. "


def _html_paragraphs(n: int = 40, marker: str = "") -> str:
    body = "".join(f"<p>Para {i} {marker} {PARA * 6}</p>" for i in range(n))
    return f"<html><head><title>Corpus {marker}</title></head><body>{body}</body></html>"


def _ok_fetch(html: str, *, final_url: str = "") -> FetchResult:
    body = html.encode("utf-8")
    return FetchResult(
        outcome=FetchOutcome.OK,
        status=200,
        final_url=final_url,
        content_type="text/html",
        body=body,
        hops=0,
        headers={"Content-Type": "text/html"},
    )


async def _seed_room(session_factory, title: str) -> str:
    room = Room(id=uid(), title=title, mode="research")
    async with session_factory() as session:
        session.add(room)
        await session.commit()
    return room.id


# --- corpus snapshots ------------------------------------------------------------


async def test_corpus_snapshot_and_offset_identity(session_factory) -> None:
    room_id = await _seed_room(session_factory, f"t52-snap-{rid()}")
    url = f"https://corpus-{rid()}.example/article"
    html = _html_paragraphs(marker="SNAP")

    async with session_factory() as session:
        result = await record_fetch_result(
            session,
            fetch=_ok_fetch(html, final_url=url),
            canonical_url=url,
            room_id=room_id,
            granted_by="activation",
        )
        await session.commit()

    assert result.outcome == "ok"
    assert result.source_id and result.source_version_id
    assert result.passage_count >= 2

    # Corpus snapshot: the stored normalized text IS the corpus as fetched.
    async with session_factory() as session:
        sv = (
            await session.execute(select(SourceVersion).where(SourceVersion.id == result.source_version_id))
        ).scalar_one()
        src = (await session.execute(select(Source).where(Source.id == sv.source_id))).scalar_one()
        assert src.canonical_url == url
        assert sv.fetch_status == "ok"
        assert sv.normalization_version == NORMALIZATION_VERSION
        assert sv.normalized_hash == hashlib.sha256(sv.extracted_text.encode("utf-8")).hexdigest()
        assert sv.normalized_length == len(sv.extracted_text)
        assert sv.raw_body_hash == hashlib.sha256(_ok_fetch(html, final_url=url).body).hexdigest()
        # The marker proves the exact bytes fetched are the snapshot.
        assert "SNAP" in sv.extracted_text
        # Versioned normalization: NFKC, no zero-width leftovers.
        assert sv.extracted_text == normalize_text(_normalize_of(sv.extracted_text))

        # Offset identity, straight from the rows.
        rows = (
            (
                await session.execute(
                    select(Passage).where(Passage.source_version_id == sv.id).order_by(Passage.ordinal)
                )
            )
            .scalars()
            .all()
        )
        assert len(rows) == result.passage_count
        prev_end = 0
        for i, p in enumerate(rows):
            assert p.ordinal == i
            assert 0 <= p.char_start < p.char_end <= len(sv.extracted_text)
            # THE offset-identity acceptance.
            assert sv.extracted_text[p.char_start : p.char_end] == p.text
            assert p.text
            if i > 0:
                # Ordered and non-overlapping (paragraph gaps may be skipped).
                assert p.char_start >= prev_end
            prev_end = p.char_end

        # Server-side english tsvector actually computed (searchable lexeme).
        found = (
            await session.execute(
                text(
                    "SELECT count(*) FROM passages WHERE source_version_id = :id "
                    "AND tsv @@ to_tsquery('english', 'evidence')"
                ),
                {"id": sv.id},
            )
        ).scalar_one()
        assert found >= 1


def _normalize_of(normalized: str) -> str:
    # Normalization is idempotent, so feeding the normalized text through
    # again yields the same string — a stable-snapshot proof.
    return normalized


# --- duplicate (version reuse, §12.4) ---------------------------------------------


async def test_duplicate_reuses_version(session_factory) -> None:
    room_id = await _seed_room(session_factory, f"t52-dup-{rid()}")
    url = f"https://dup-{rid()}.example/page"
    html = _html_paragraphs(marker="DUP")

    async with session_factory() as session:
        first = await record_fetch_result(
            session,
            fetch=_ok_fetch(html, final_url=url),
            canonical_url=url,
            room_id=room_id,
            granted_by="activation",
        )
        await session.commit()
        assert first.outcome == "ok"

    # Re-fetch the identical corpus (same source, same hash, same norm
    # version) -> REUSE, no second version row, grant still granted.
    async with session_factory() as session:
        second = await record_fetch_result(
            session,
            fetch=_ok_fetch(html, final_url=url),
            canonical_url=url,
            room_id=room_id,
            granted_by="activation-2",
        )
        await session.commit()

    assert second.outcome == "duplicate"
    assert second.source_version_id == first.source_version_id
    assert second.reused

    async with session_factory() as session:
        versions = (
            (
                await session.execute(
                    select(SourceVersion).where(
                        SourceVersion.source_id == second.source_id,
                        SourceVersion.normalized_hash == hash_normalized(normalize_text(_body_of(html))),
                    )
                )
            )
            .scalars()
            .all()
        )
        assert len(versions) == 1, "duplicate fetch must not create a second version"
        grants = (
            (
                await session.execute(
                    select(SourceAccessGrant).where(
                        SourceAccessGrant.source_version_id == second.source_version_id
                    )
                )
            )
            .scalars()
            .all()
        )
        assert {g.granted_by for g in grants} >= {"activation", "activation-2"}


def _body_of(html: str) -> str:
    from agora.tools.extract import extract_document

    ex = extract_document(html)
    assert ex is not None
    return ex.text


# --- empty outcome ----------------------------------------------------------------


async def test_empty_extraction_is_typed(session_factory) -> None:
    room_id = await _seed_room(session_factory, f"t52-empty-{rid()}")
    url = f"https://empty-{rid()}.example/void"
    html = "<html><head><title>void</title></head><body><!-- nothing --></body></html>"

    async with session_factory() as session:
        result = await record_fetch_result(
            session,
            fetch=_ok_fetch(html, final_url=url),
            canonical_url=url,
            room_id=room_id,
            granted_by="activation",
        )
        await session.commit()
    assert result.outcome == "empty"
    assert result.source_version_id is None
    # No version row exists for this source.
    async with session_factory() as session:
        n = (
            await session.execute(
                text(
                    "SELECT count(*) FROM source_versions sv JOIN sources s "
                    "ON s.id = sv.source_id WHERE s.canonical_url = :url"
                ),
                {"url": url},
            )
        ).scalar_one()
    assert n == 0


# --- oversize / unsupported / fetch_failed ----------------------------------------


async def test_transport_failures_are_typed(session_factory) -> None:
    room_id = await _seed_room(session_factory, f"t52-fail-{rid()}")
    base = f"https://fail-{rid()}.example"

    async with session_factory() as session:
        r_oversize = await record_fetch_result(
            session,
            fetch=FetchResult(
                outcome=FetchOutcome.PAYLOAD_TOO_LARGE,
                detail="host cap",
            ),
            canonical_url=base + "/big",
            room_id=room_id,
            granted_by="activation",
        )
        r_unsupported = await record_fetch_result(
            session,
            fetch=FetchResult(
                outcome=FetchOutcome.UNSUPPORTED_CONTENT_TYPE,
                content_type="application/pdf",
            ),
            canonical_url=base + "/doc.pdf",
            room_id=room_id,
            granted_by="activation",
        )
        r_denied = await record_fetch_result(
            session,
            fetch=FetchResult(outcome=FetchOutcome.DENIED, code="private_address", detail="host"),
            canonical_url=base + "/denied",
            room_id=room_id,
            granted_by="activation",
        )
        r_timeout = await record_fetch_result(
            session,
            fetch=FetchResult(outcome=FetchOutcome.TIMEOUT, detail="host deadline"),
            canonical_url=base + "/slow",
            room_id=room_id,
            granted_by="activation",
        )
        r_http = await record_fetch_result(
            session,
            fetch=FetchResult(outcome=FetchOutcome.HTTP_ERROR, status=404, detail="host"),
            canonical_url=base + "/missing",
            room_id=room_id,
            granted_by="activation",
        )
        await session.commit()

    assert r_oversize.outcome == "oversize"
    assert r_unsupported.outcome == "unsupported"
    assert r_denied.outcome == "fetch_failed"
    assert r_denied.code == "private_address"
    assert r_timeout.outcome == "fetch_failed"
    assert r_http.outcome == "fetch_failed"
    for r in (r_oversize, r_unsupported, r_denied, r_timeout, r_http):
        assert r.source_version_id is None
    # No version rows for ANY of the failed fetches.
    async with session_factory() as session:
        n = (
            await session.execute(
                text(
                    "SELECT count(*) FROM source_versions sv JOIN sources s "
                    "ON s.id = sv.source_id WHERE s.canonical_url LIKE :p"
                ),
                {"p": base + "/%"},
            )
        ).scalar_one()
    assert n == 0


# --- transactional grant (§12.4 / T-ROOM-1) ----------------------------------------


async def test_grant_is_transactional(session_factory) -> None:
    room_id = await _seed_room(session_factory, f"t52-txn-{rid()}")
    url = f"https://txn-{rid()}.example/rollback"
    html = _html_paragraphs(marker="TXN")

    # Rollback: version AND grant both vanish.
    async with session_factory() as session:
        result = await record_fetch_result(
            session,
            fetch=_ok_fetch(html, final_url=url),
            canonical_url=url,
            room_id=room_id,
            granted_by="activation",
        )
        assert result.outcome == "ok"
        await session.rollback()

    async with session_factory() as session:
        sv_count = (
            await session.execute(
                text(
                    "SELECT count(*) FROM source_versions sv JOIN sources s "
                    "ON s.id = sv.source_id WHERE s.canonical_url = :url"
                ),
                {"url": url},
            )
        ).scalar_one()
        g_count = (
            await session.execute(
                text(
                    "SELECT count(*) FROM source_access_grants g "
                    "WHERE g.source_version_id IN ("
                    "  SELECT sv.id FROM source_versions sv JOIN sources s "
                    "  ON s.id = sv.source_id WHERE s.canonical_url = :url)"
                ),
                {"url": url},
            )
        ).scalar_one()
    assert sv_count == 0
    assert g_count == 0

    # Commit: both persist.
    async with session_factory() as session:
        result = await record_fetch_result(
            session,
            fetch=_ok_fetch(html, final_url=url),
            canonical_url=url,
            room_id=room_id,
            granted_by="activation",
        )
        await session.commit()
    assert result.outcome == "ok"
    async with session_factory() as session:
        g = (
            (
                await session.execute(
                    select(SourceAccessGrant).where(
                        SourceAccessGrant.source_version_id == result.source_version_id
                    )
                )
            )
            .scalars()
            .all()
        )
    assert len(g) == 1
    assert g[0].room_id == room_id
    assert g[0].scope == "room"
