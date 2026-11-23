"""P9.7 / ADR-0042 — consequential-action outbox dispatcher.

The ``consequential.dispatch`` outbox intents produced atomically by the
``_apply_consequential`` §7.1 seam (approval consumed + external effect
queued in one transaction) are drained here, on the worker. Each pass:
reclaim expired leases, claim ``consequential.dispatch`` rows, re-issue the
operator-registered external HTTP call, and record the result.

Trust domain (SEC-4 / SEC-8): the catalog ``base_url`` was validated at
registration, and is RE-VALIDATED here (defense in depth — a row added or
edited out of band cannot egress). Only loopback / ``trusted_local_hosts()``
are admitted; a non-trust host is a terminal dispatch failure (no retry, no
cloud, §10.6). The external call is a minimal raw-socket HTTP/1.1 request
(no httpx/requests, no proxy) — the operator's own local server over loopback
http; there is no TLS surface (the trust domain is loopback http).

Delivery semantics: the outbox is at-least-once (an expired lease is reclaimed
and the item re-dispatched). A RECEIVED HTTP response (any status) is a
delivered effect — recorded on the ``consequential_invocations`` row (SEC-10)
and the outbox row is acked terminal. A TRANSPORT failure (no response:
connect refused / timeout) is backed off and retried; after ``max_attempts``
the row is terminally ``failed``. The approval is single-use, so the external
effect is queued at most once per approval (the consumption CAS is the
at-most-once gate, §4); a delivery that exhausts retries is fully audited
(approval consumed, effect never landed) and the operator re-approves to retry.
"""

from __future__ import annotations

import asyncio
import json
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any
from urllib.parse import urlencode, urlsplit

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from agora.core.consequential import CONSEQUENTIAL_DISPATCH_KIND
from agora.db.models import (
    ConsequentialCatalogAction,
    ConsequentialInvocation,
    Outbox,
    OutboxState,
    SystemState,
)
from agora.services.mutations import SYSTEM_STATE_ID, MutationService
from agora.services.outbox import OutboxService
from agora.settings import AgoraSettings, endpoint_in_trust_domain


@dataclass
class ConsequentialDispatchReport:
    """One consequential dispatch pass summary — assertable in tests."""

    claimed: int = 0
    dispatched: int = 0
    failed: int = 0
    exhausted: list[str] = field(default_factory=list)


class ConsequentialDispatcher:
    """Bounded outbox -> trust-domain HTTP dispatcher (ADR-0042 §5)."""

    def __init__(
        self,
        settings: AgoraSettings,
        session_factory: Callable[[], AsyncSession],
        mutation_service: MutationService,
        *,
        owner: str | None = None,
        timeout_s: float = 15.0,
    ) -> None:
        self._settings = settings
        self._session_factory = session_factory
        self._mutation = mutation_service
        self._timeout_s = timeout_s
        self._outbox = OutboxService(
            session_factory,
            lease_ttl=timedelta(seconds=settings.AGORA_OUTBOX_LEASE_S),
            max_attempts=int(settings.AGORA_OUTBOX_MAX_ATTEMPTS),
        )
        self._owner = owner or "consequential-dispatcher"

    async def run_pass(self, *, limit: int | None = None) -> ConsequentialDispatchReport:
        """One bounded pass: reclaim, claim ``consequential.dispatch`` rows,
        re-issue each external call, ack (delivered) or back off (transport
        failure)."""
        report = ConsequentialDispatchReport()
        # §9.5: never dispatch over a global scheduling hold (mirrors the
        # activation dispatcher) — a consequential effect is external work and
        # must not run while the operator has paused the system.
        async with self._session_factory() as session:
            held_row = (
                await session.execute(select(SystemState).where(SystemState.id == SYSTEM_STATE_ID))
            ).scalar_one_or_none()
        if held_row is not None and held_row.scheduling_hold:
            return report
        limit = limit if limit is not None else int(self._settings.AGORA_DISPATCH_BATCH)
        await self._outbox.reclaim_expired(owner=self._owner)
        items = await self._outbox.claim_eligible(self._owner, limit=limit, kind=CONSEQUENTIAL_DISPATCH_KIND)
        report.claimed = len(items)
        for item in items:
            invocation_id = str(item.payload.get("invocation_id", ""))
            if not invocation_id:
                await self._outbox.fail(item.id, self._owner, error="malformed payload: no invocation_id")
                report.failed += 1
                continue
            try:
                delivered, status, detail = await self._dispatch_one(invocation_id)
            except Exception as exc:  # noqa: BLE001 - any error backs off
                await self._outbox.fail(item.id, self._owner, error=str(exc)[:10_000])
                report.failed += 1
                if await self._is_exhausted(item.id):
                    report.exhausted.append(invocation_id)
                continue
            if delivered:
                await self._outbox.ack(item.id, self._owner)
                report.dispatched += 1
                await self._emit_event(invocation_id, status, outcome="dispatched")
            else:
                # Transport failure: no response received — back off + retry.
                # A terminal trust-domain violation also arrives here with
                # detail; the outbox still backs it off to terminal failed,
                # which is the correct resting state (no effect, fully audited).
                await self._outbox.fail(item.id, self._owner, error=detail[:10_000])
                report.failed += 1
                if await self._is_exhausted(item.id):
                    report.exhausted.append(invocation_id)
        return report

    async def _is_exhausted(self, item_id: str) -> bool:
        """True iff the row is now terminally ``failed`` (attempts exhausted)."""
        async with self._session_factory() as session:
            row = (await session.execute(select(Outbox).where(Outbox.id == item_id))).scalar_one()
            return row.state is OutboxState.failed

    async def _dispatch_one(self, invocation_id: str) -> tuple[bool, int | None, str]:
        """Re-issue the external call for one invocation. Returns
        ``(delivered, status, error_detail)``: ``delivered`` is True iff an
        HTTP response was received (any status). ``error_detail`` is non-empty
        when not delivered (transport failure or a terminal trust violation)."""
        async with self._session_factory() as session:
            inv = (
                await session.execute(
                    select(ConsequentialInvocation).where(ConsequentialInvocation.id == invocation_id)
                )
            ).scalar_one_or_none()
            if inv is None:
                return False, None, f"invocation {invocation_id} not found"
            handle = inv.action_handle
            args = dict(inv.args or {})
            catalog = (
                await session.execute(
                    select(ConsequentialCatalogAction).where(ConsequentialCatalogAction.handle == handle)
                )
            ).scalar_one_or_none()
            if catalog is None:
                # The catalog row is gone (deleted out of band) — terminal: no
                # endpoint to call. Record on the invocation row.
                await self._record_status(invocation_id, None)
                return False, None, f"catalog action {handle!r} not found (terminal)"

            method = catalog.method
            base_url = catalog.base_url
            path = catalog.path

            # SEC-4 / SEC-8 defense in depth: re-validate the trust domain at
            # dispatch. A row edited out of band to a public host cannot egress.
            if not endpoint_in_trust_domain(self._settings, base_url):
                await self._record_status(invocation_id, None)
                return (
                    False,
                    None,
                    f"trust-domain violation at dispatch for host {handle!r} (terminal)",
                )

            parsed = urlsplit(base_url)
            if parsed.scheme != "http":
                # The trust domain is loopback http; there is no TLS surface.
                await self._record_status(invocation_id, None)
                return (
                    False,
                    None,
                    f"unsupported scheme {parsed.scheme!r} (trust domain is loopback http; terminal)",
                )
            host = parsed.hostname or ""
            port = parsed.port or 80

        # The HTTP call is OUTSIDE the DB transaction (do not hold a row lock
        # across a network round-trip).
        status, error = await _trust_http_call(host, port, method, path, args, self._timeout_s)
        if status is not None:
            # A response was received — the external effect was delivered.
            await self._record_status(invocation_id, status)
            return True, status, ""
        # No response — a transient transport failure (retried by the outbox).
        return False, None, error

    async def _record_status(self, invocation_id: str, status: int | None) -> None:
        """SEC-10: record the external HTTP status on the invocation row."""
        async with self._session_factory() as session:
            inv = (
                await session.execute(
                    select(ConsequentialInvocation)
                    .where(ConsequentialInvocation.id == invocation_id)
                    .with_for_update()
                )
            ).scalar_one_or_none()
            if inv is not None:
                inv.external_status = status
                await session.commit()

    async def _emit_event(self, invocation_id: str, status: int | None, *, outcome: str) -> None:
        """``consequential.dispatched`` room event (idempotent via the §7.2
        effect receipt, keyed by the invocation id)."""
        async with self._session_factory() as session:
            inv = (
                await session.execute(
                    select(ConsequentialInvocation).where(ConsequentialInvocation.id == invocation_id)
                )
            ).scalar_one_or_none()
        if inv is None or inv.room_id is None or inv.approval_id is None:
            return
        payload = {
            "action_handle": inv.action_handle,
            "args_fingerprint": inv.args_fingerprint,
            "approval_id": inv.approval_id,
            "outcome": outcome,
            "external_status": status,
        }
        await self._mutation.record_tool_event(
            room_id=inv.room_id,
            event_type="consequential.dispatched",
            effect_key=f"conseq:dispatched:{invocation_id}",
            payload=payload,
            agent_id=inv.agent_id,
        )


async def _trust_http_call(
    host: str, port: int, method: str, path: str, args: dict[str, Any], timeout_s: float
) -> tuple[int | None, str]:
    """Minimal raw-socket HTTP/1.1 GET/POST to a trust-domain loopback host.

    Returns ``(status, error)``: on a received response, ``(status, "")``; on a
    transport failure, ``(None, detail)``. No redirects, no proxy, no TLS.
    """
    if method == "GET":
        if args:
            sep = "&" if "?" in path else "?"
            target = f"{path}{sep}{urlencode(args, doseq=True)}"
        else:
            target = path
        body = b""
        has_body = False
    else:  # POST
        target = path
        body = json.dumps(args, separators=(",", ":"), ensure_ascii=True).encode("utf-8")
        has_body = True

    lines = [f"{method} {target} HTTP/1.1", f"Host: {host}"]
    if has_body:
        lines.append("Content-Type: application/json")
    lines.append(f"Content-Length: {len(body)}")
    lines.append("Connection: close")
    request = ("\r\n".join(lines) + "\r\n\r\n").encode("utf-8") + body

    deadline = time.monotonic() + timeout_s
    try:
        reader, writer = await asyncio.open_connection(host, port)
    except OSError as exc:
        return None, f"connect failed: {exc}"
    try:
        writer.write(request)
        await writer.drain()
        # Read the status line + headers (bounded by the total deadline).
        header_buf = bytearray()
        while b"\r\n\r\n" not in header_buf:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return None, "response read timed out"
            chunk = await asyncio.wait_for(reader.read(65536), timeout=remaining)
            if not chunk:
                break
            header_buf.extend(chunk)
            if len(header_buf) > (1 << 20):
                return None, "response headers too large"
        if b"\r\n\r\n" not in header_buf:
            return None, "incomplete HTTP response"
        head = bytes(header_buf).split(b"\r\n\r\n", 1)[0].decode("iso-8859-1", "replace")
        status = _parse_status(head)
        if status is None:
            return None, "malformed HTTP response"
        # Drain the body (bounded) so we can cleanly close on Connection: close.
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            try:
                chunk = await asyncio.wait_for(reader.read(65536), timeout=remaining)
            except TimeoutError:
                break
            if not chunk:
                break
        return status, ""
    except (TimeoutError, OSError) as exc:
        return None, f"read failed: {exc}"
    finally:
        try:
            writer.close()
            await writer.wait_closed()
        except (OSError, AttributeError):
            pass


def _parse_status(head: str) -> int | None:
    first = head.split("\r\n", 1)[0].strip()
    parts = first.split(" ", 2)
    if len(parts) < 2 or not parts[0].startswith("HTTP/"):
        return None
    try:
        return int(parts[1])
    except ValueError:
        return None
