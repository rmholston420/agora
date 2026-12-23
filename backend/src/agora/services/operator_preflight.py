"""Native operator preflight: the transport checks that used to live only in
``ops/research/preflight.py`` (ADR-0041 §21.5, Motion 21B lessons).

Two READ-ONLY checks, mirrored from the script's DB-only gates:

1. ``endpoint_equality`` — the seat PVID's ``model_profile_versions.endpoint``
   MUST equal the worker's ``AGORA_MODEL_BASE_URL``. Per-call transport is
   PVID-scoped, not worker-scoped (workflow._resolve_gateway "Default" branch
   only when the two are equal). A mismatch opens a fresh per-call
   direct-to-endpoint gateway per seat that bypasses the shared boot gateway
   / research proxy -> green fire, model_calls land, 0 completions reach the
   proxy.

2. ``endpoint_capability_demonstrated`` — the worker's §21.5 boot tripwire
   opens only if SOME profile version whose endpoint == the worker's
   ``AGORA_MODEL_BASE_URL`` has a USABLE capability report. No report ->
   every activation stops at capability_blocked before any HTTP call ->
   0 model calls.

The ADR-0085 failsafe-capacity gate is deliberately NOT here: it burns the
failsafe lane with live completions, so it stays an offline probe
(``ops/research/preflight.py --failsafe``), never a read-only endpoint.

Decision logic is pure (``evaluate_preflight``) so it is unit-testable
without a database; ``run_transport_preflight`` only reads rows.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from agora.db.models import CapabilityReport, ModelProfileVersion


def norm_url(url: str) -> str:
    """Normalize a base URL for comparison: drop trailing slashes."""
    return url.rstrip("/") if url else url


def evaluate_preflight(
    *,
    pvid: str,
    worker_url: str,
    pvid_endpoint: str | None,
    usable_report_count: int,
) -> dict[str, Any]:
    """Pure decision over the two transport checks.

    ``pvid_endpoint`` is None when the PVID has no row. Returns a JSON-ready
    report; ``ok`` is True only when BOTH checks pass (fail-closed).
    """
    worker = norm_url(worker_url)
    if pvid_endpoint is None:
        eq = {
            "name": "endpoint_equality",
            "ok": False,
            "pvid_endpoint": "",
            "worker_endpoint": worker,
            "detail": f"seat PVID {pvid} not found in model_profile_versions",
        }
    else:
        pvid_ep = norm_url(pvid_endpoint)
        ok = pvid_ep == worker
        eq = {
            "name": "endpoint_equality",
            "ok": ok,
            "pvid_endpoint": pvid_ep,
            "worker_endpoint": worker,
            "detail": (
                f"seat PVID endpoint {pvid_ep} == worker {worker} (shared boot gateway)"
                if ok
                else (
                    f"seat PVID endpoint {pvid_ep} != worker {worker} — per-seat "
                    "direct gateways would bypass the boot gateway/proxy"
                )
            ),
        }

    cap_ok = usable_report_count > 0
    cap = {
        "name": "endpoint_capability_demonstrated",
        "ok": cap_ok,
        "usable_reports": usable_report_count,
        "worker_endpoint": worker,
        "detail": (
            f"{usable_report_count} usable capability report(s) for {worker} (tripwire opens)"
            if cap_ok
            else (
                f"0 usable capability report(s) for {worker} — §21.5 tripwire stays "
                "closed; earn one (POST /api/model-profiles/<id>/capability-test) then re-check"
            )
        ),
    }

    return {
        "ok": bool(eq["ok"] and cap_ok),
        "pvid": pvid,
        "worker_url": worker,
        "checks": [eq, cap],
    }


async def run_transport_preflight(session: AsyncSession, *, pvid: str, worker_url: str) -> dict[str, Any]:
    """Read-only DB queries backing ``GET /api/operator/preflight``."""
    version = (
        await session.execute(select(ModelProfileVersion).where(ModelProfileVersion.id == pvid))
    ).scalar_one_or_none()
    pvid_endpoint = version.endpoint if version is not None else None

    # Mirror preflight.py: count USABLE reports on versions whose endpoint
    # (trailing-slash-normalized) equals the worker's base URL.
    usable_report_count = (
        await session.execute(
            select(func.count())
            .select_from(CapabilityReport)
            .join(ModelProfileVersion, ModelProfileVersion.id == CapabilityReport.profile_version_id)
            .where(
                CapabilityReport.usable.is_(True),
                func.rtrim(ModelProfileVersion.endpoint, "/") == norm_url(worker_url),
            )
        )
    ).scalar_one()

    return evaluate_preflight(
        pvid=pvid,
        worker_url=worker_url,
        pvid_endpoint=pvid_endpoint,
        usable_report_count=int(usable_report_count),
    )
