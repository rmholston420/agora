"""SOC 8.4 — research publication service (SOC 1.0 §12, ADR-0061 §15 row).

Publishes a COMMITTED child research/debate synthesis artifact back into the
origin forum as a server-authored ``research_result`` post (SOC 12) — a
purpose-specific PROJECTION (provenance, supported/contested findings, material
objections, evidence gaps, resource uncertainty), never the raw child artifact,
never a model call. Two operator effects, both replay-safe through
:class:`agora.services.mutations.MutationService` with stable §7.2 effect keys:

1. **Approve** (:meth:`ResearchPublicationService.approve_publication`):
   the operator approves publication of a specific child artifact. The server
   revalidates the SOURCE at approval time (launch launched, artifact belongs to
   the child run, the frozen publication policy permits publication), then writes
   ONE immutable ``research_publications`` record — a manifest (the projection)
   + its SHA-256 — in state ``pending``, and commits
   ``research.publication_approved`` on the ORIGIN room (the room the result is
   published back into).

2. **Publish** (:meth:`ResearchPublicationService.publish_result`): the server
   authors the deterministic ``research_result`` post from the FROZEN manifest
   (the same projection the operator approved — re-deriving it from the live
   artifact would let a post-approval artifact change slip past the approval),
   binds it as ``origin_post_id``, flips the publication to ``published``, and
   commits ``research.result_published`` on the origin room.

The manifest is built ONCE at approval and frozen; the post body is a pure
function of the manifest (``manifest["body"]``), so approve→publish is
deterministic and idempotent. ``research_result`` is a SERVER post kind
(``core.social.SERVER_POST_KINDS``) — an agent action can never create it — and
is added to the live ``post_kind`` enum by migration ``soc8d``.

House convention (SOC-7): the fail-closed mode gate RAISES (circuit breaker,
before any DB lookup); every other pre-transaction denial is RETURNED —
apply-closure denials are normalized to returns by :meth:`_run_effect`.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from agora.core import social as soc
from agora.core.errors import DomainError, ErrorCode, not_found
from agora.core.ids import new_id
from agora.db.models import (
    Claim,
    Objection,
    Post,
    PostKind,
    ResearchAuthorization,
    ResearchLaunch,
    ResearchPublication,
    Run,
    SynthesisArtifact,
    Visibility,
)
from agora.services.mutations import MutationRequest, MutationResult, MutationService
from agora.settings import AgoraSettings

#: §12: stable machine codes for a publication denial (``error_code`` surface).
LAUNCH_NOT_FOUND = "launch_not_found"
LAUNCH_NOT_LAUNCHED = "launch_not_launched"
ARTIFACT_NOT_FOUND = "artifact_not_found"
ARTIFACT_WRONG_RUN = "artifact_wrong_run"
POLICY_FORBIDS = "publication_policy_forbids"
PUBLICATION_NOT_FOUND = "publication_not_found"
PUBLICATION_TERMINAL = "publication_terminal"

#: The operator actor identity for publication effects.
OPERATOR_ACTOR = "operator"

#: The publication-manifest contract version (drift across upgrades).
MANIFEST_SCHEMA_VERSION = 1

#: A publication can only be approved from a committed child synthesis.
_ARTIFACT_STATES = ("complete", "partial")
#: A launch is publishable only once its child was created (status launched).
_LAUNCH_LAUNCHED = "launched"


@dataclass
class PublicationResult:
    """Outcome of an approve (the pending publication record)."""

    publication_id: str
    launch_id: str
    manifest_sha256: str
    replayed: bool = False


@dataclass
class PublishResult:
    """Outcome of a publish (the server-authored research_result post)."""

    publication_id: str
    post_id: str
    replayed: bool = False


def _validation(message: str, code: str | None = None) -> DomainError:
    details = {"error_code": code} if code else None
    return DomainError(ErrorCode.validation_error, message, details=details)


def _failure(code: str, message: str) -> DomainError:
    """A §12 publication denial raised inside the apply closure (the caller's
    ``_run_effect`` normalizes it to the uniform returned surface)."""
    return DomainError(ErrorCode.validation_error, message, details={"error_code": code})


def _mode_not_enabled() -> DomainError:
    return DomainError(
        ErrorCode.mode_not_enabled,
        "the research publication bridge is Deferred until SOC-G4 (enable AGORA_SOC_HYBRID_ENABLED)",
    )


# --- deterministic projection (never the raw artifact, never a model call) -------


def _finding_projection(finding: dict[str, Any]) -> dict[str, Any]:
    """A finding's published projection (statement + provenance refs only)."""
    return {
        "statement": str(finding.get("statement") or ""),
        "claim_refs": list(finding.get("claim_refs") or []),
        "evidence_link_ids": list(finding.get("evidence_link_ids") or []),
        "objection_ids": list(finding.get("objection_ids") or []),
    }


def _finding_objection_ids(payload: dict[str, Any]) -> list[str]:
    """The objection ids the synthesis engaged (union across findings, deduped,
    stable order) — the set the publication's material objections resolve to."""
    seen: list[str] = []
    for finding in list(payload.get("supported_findings") or []) + list(
        payload.get("contested_or_unresolved") or []
    ):
        for oid in finding.get("objection_ids") or []:
            if oid not in seen:
                seen.append(oid)
    return seen


def _render_body(m: dict[str, Any]) -> str:
    """Render the research_result projection as forum markdown (deterministic)."""
    prov = m["provenance"]
    lines = [f"# Research result: {m['question']}", ""]
    lines.append(
        f"Published from child run {prov['child_run_id'][:8]} · artifact "
        f"{prov['artifact_id'][:8]} · origin snapshot seq {prov['snapshot_seq']}."
    )
    lines.append("")

    def _section(title: str, items: list[dict[str, Any]]) -> None:
        if not items:
            return
        lines.append(f"## {title}")
        for item in items:
            refs = item["claim_refs"]
            tail = f" (claims: {len(refs)})" if refs else ""
            lines.append(f"- {item['statement']}{tail}")
        lines.append("")

    _section("Supported findings", m["supported_findings"])
    _section("Contested / unresolved", m["contested_or_unresolved"])

    if m["material_objections"]:
        lines.append("## Material objections")
        for o in m["material_objections"]:
            rationale = f": {o['rationale']}" if o.get("rationale") else ""
            lines.append(f"- {o['typed_issue']} ({o['disposition']}){rationale}")
        lines.append("")

    for title, key in (("Evidence gaps", "evidence_gaps"), ("Open questions", "open_questions")):
        if m[key]:
            lines.append(f"## {title}")
            for item in m[key]:
                lines.append(f"- {item}")
            lines.append("")

    if m["resource_uncertainty"]:
        lines.append("## Resource uncertainty")
        for dim in sorted(m["resource_uncertainty"]):
            lines.append(f"- {dim}: {m['resource_uncertainty'][dim]}")
        lines.append("")

    lines.append(
        f"*Provenance: child room {prov['child_room_id'][:8]} · "
        f"run {prov['child_run_id'][:8]} · artifact {prov['artifact_id'][:8]}.*"
    )
    return "\n".join(lines)


class ResearchPublicationService:
    """SOC 12 research publication (approve manifest → author result post)."""

    def __init__(self, session_factory: Any, settings: AgoraSettings) -> None:
        self._session_factory = session_factory
        self._settings = settings
        self._mutation = MutationService(session_factory)

    def mode_enabled(self) -> bool:
        return soc.hybrid_mode_enabled(soc_hybrid_enabled=self._settings.AGORA_SOC_HYBRID_ENABLED)

    async def _run_effect(self, req: MutationRequest) -> MutationResult | DomainError:
        """``execute()`` PROPAGATES apply-closure DomainErrors (rollback +
        re-raise); this normalizes them to the uniform RETURNED surface."""
        try:
            return await self._mutation.execute(req)
        except DomainError as exc:
            return exc

    # --- 8.4 approve (the immutable manifest) ----------------------------------

    async def approve_publication(
        self,
        *,
        launch_id: str,
        artifact_id: str,
        operator_actor: str = OPERATOR_ACTOR,
    ) -> PublicationResult | DomainError:
        """§12: approve publication of a child artifact — revalidate the source,
        freeze ONE manifest + SHA-256 (state ``pending``), emit
        ``research.publication_approved`` on the origin room."""
        if not self.mode_enabled():
            raise _mode_not_enabled()
        pre = await self._pre_read_launch(launch_id)
        if isinstance(pre, DomainError):
            return pre
        origin_room_id = pre["origin_room_id"]
        holder: dict[str, Any] = {}

        async def apply(session: AsyncSession) -> None:
            # 1. the launch is durable + launched (authoritative under lock).
            launch = (
                await session.execute(
                    select(ResearchLaunch).where(ResearchLaunch.id == launch_id).with_for_update()
                )
            ).scalar_one_or_none()
            if launch is None:
                raise not_found("research_launch")
            if launch.status != _LAUNCH_LAUNCHED:
                raise _failure(LAUNCH_NOT_LAUNCHED, f"launch {launch_id} is not launched")
            child_run_id = launch.child_run_id
            if child_run_id is None:
                raise _failure(LAUNCH_NOT_LAUNCHED, "launch has no child run")
            # 2. the artifact exists and belongs to the child run (source
            #    visibility: only the child's own committed synthesis).
            artifact = (
                await session.execute(
                    select(SynthesisArtifact).where(SynthesisArtifact.id == artifact_id).with_for_update()
                )
            ).scalar_one_or_none()
            if artifact is None:
                raise not_found("synthesis_artifact")
            if artifact.run_id != child_run_id:
                raise _failure(ARTIFACT_WRONG_RUN, "artifact does not belong to the child run")
            if artifact.state not in _ARTIFACT_STATES:
                raise _failure(ARTIFACT_NOT_FOUND, "artifact is not a committed synthesis")
            # 3. the frozen publication policy (the source classification) must
            #    permit publication; `none` is a hard denial.
            run = (await session.execute(select(Run).where(Run.id == child_run_id))).scalar_one_or_none()
            if run is None:
                raise not_found("run")
            policy = (run.config_snapshot or {}).get("publication_policy")
            if policy == "none":
                raise _failure(POLICY_FORBIDS, "the launch's publication policy is `none`")
            # 4. one immutable record per (launch, artifact): the partial unique
            #    is the authority; a readable denial is the surface.
            existing = (
                await session.execute(
                    select(ResearchPublication.id).where(
                        ResearchPublication.launch_id == launch_id,
                        ResearchPublication.artifact_id == artifact_id,
                    )
                )
            ).first()
            if existing is not None:
                raise _failure(PUBLICATION_TERMINAL, "this artifact is already approved")
            # 5. build the DETERMINISTIC projection + freeze manifest + SHA-256.
            manifest = await self._build_manifest(session, launch=launch, artifact=artifact, run=run)
            sha = soc.canonical_payload_sha256(manifest)
            publication_id = new_id()
            session.add(
                ResearchPublication(
                    id=publication_id,
                    launch_id=launch_id,
                    artifact_id=artifact_id,
                    manifest=manifest,
                    manifest_sha256=sha,
                    state="pending",
                )
            )
            await session.flush()
            holder["publication_id"] = publication_id
            holder["manifest_sha256"] = sha

        result = await self._run_effect(
            MutationRequest(
                room_id=origin_room_id,
                effect_key=f"cmd:operator:research.publication_approve:{launch_id}:{artifact_id}",
                input={"approve": {"launch_id": launch_id, "artifact_id": artifact_id}},
                actor_type="operator",
                actor_id=operator_actor,
                event_type="research.publication_approved",
                payload=holder,
                apply=apply,
            )
        )
        if isinstance(result, DomainError):
            return result
        stored = result.result or {}
        return PublicationResult(
            publication_id=stored["publication_id"],
            launch_id=launch_id,
            manifest_sha256=stored["manifest_sha256"],
            replayed=result.replayed,
        )

    # --- 8.4 publish (author the research_result post) -------------------------

    async def publish_result(
        self,
        *,
        publication_id: str,
        operator_actor: str = OPERATOR_ACTOR,
    ) -> PublishResult | DomainError:
        """§12: author the deterministic ``research_result`` post from the FROZEN
        manifest, bind it, flip the publication to ``published``, emit
        ``research.result_published`` on the origin room."""
        if not self.mode_enabled():
            raise _mode_not_enabled()
        pre = await self._pre_read_publication(publication_id)
        if isinstance(pre, DomainError):
            return pre
        origin_room_id = pre["origin_room_id"]
        holder: dict[str, Any] = {}

        async def apply(session: AsyncSession) -> None:
            pub = (
                await session.execute(
                    select(ResearchPublication)
                    .where(ResearchPublication.id == publication_id)
                    .with_for_update()
                )
            ).scalar_one_or_none()
            if pub is None:
                raise not_found("research_publication")
            if pub.state == "published":
                # Readable surface (the §7.2 replay already short-circuits a
                # same-key re-publish; this guards a non-replay path).
                raise _failure(PUBLICATION_TERMINAL, "publication is already published")
            launch = (
                await session.execute(select(ResearchLaunch).where(ResearchLaunch.id == pub.launch_id))
            ).scalar_one_or_none()
            if launch is None:
                raise not_found("research_launch")
            # Author the post from the FROZEN manifest (never the live artifact):
            # the body is a pure function of the approved projection.
            body = str(pub.manifest.get("body") or "")
            post_id = new_id()
            session.add(
                Post(
                    id=post_id,
                    room_id=origin_room_id,
                    run_id=None,
                    author=OPERATOR_ACTOR,
                    kind=PostKind.research_result,
                    body=body,
                    visibility=Visibility.room,
                    originating_effect=f"research_publication:{publication_id}",
                )
            )
            await session.flush()
            pub.origin_post_id = post_id
            pub.state = "published"
            await session.flush()
            holder["publication_id"] = publication_id
            holder["post_id"] = post_id

        result = await self._run_effect(
            MutationRequest(
                room_id=origin_room_id,
                effect_key=f"cmd:operator:research.result_publish:{publication_id}",
                input={"publish": publication_id},
                actor_type="operator",
                actor_id=operator_actor,
                event_type="research.result_published",
                payload=holder,
                apply=apply,
            )
        )
        if isinstance(result, DomainError):
            return result
        stored = result.result or {}
        return PublishResult(
            publication_id=stored["publication_id"],
            post_id=stored["post_id"],
            replayed=result.replayed,
        )

    # --- reads -------------------------------------------------------------

    async def get_publication(self, *, publication_id: str) -> dict[str, Any] | None:
        async with self._session_factory() as session:
            row = (
                await session.execute(
                    select(ResearchPublication).where(ResearchPublication.id == publication_id)
                )
            ).scalar_one_or_none()
        return _publication_dict(row) if row is not None else None

    async def publications_for_launch(self, *, launch_id: str) -> list[dict[str, Any]]:
        async with self._session_factory() as session:
            rows = (
                (
                    await session.execute(
                        select(ResearchPublication).where(ResearchPublication.launch_id == launch_id)
                    )
                )
                .scalars()
                .all()
            )
        return [_publication_dict(r) for r in rows]

    # --- helpers -----------------------------------------------------------

    async def _pre_read_launch(self, launch_id: str) -> dict[str, Any] | DomainError:
        async with self._session_factory() as session:
            row = (
                await session.execute(select(ResearchLaunch).where(ResearchLaunch.id == launch_id))
            ).scalar_one_or_none()
        if row is None:
            return not_found("research_launch")
        return {"origin_room_id": row.origin_room_id}

    async def _pre_read_publication(self, publication_id: str) -> dict[str, Any] | DomainError:
        async with self._session_factory() as session:
            pub = (
                await session.execute(
                    select(ResearchPublication).where(ResearchPublication.id == publication_id)
                )
            ).scalar_one_or_none()
            if pub is None:
                return not_found("research_publication")
            launch = (
                await session.execute(select(ResearchLaunch).where(ResearchLaunch.id == pub.launch_id))
            ).scalar_one_or_none()
        if launch is None:
            return not_found("research_launch")
        return {"origin_room_id": launch.origin_room_id}

    async def _origin_snapshot_seq(self, session: AsyncSession, launch: ResearchLaunch) -> int:
        """The frozen origin-snapshot provenance for a launch's publication.

        The child run's config snapshot is built from the EXACT launch payload,
        but the origin snapshot seq lives on the immutable authorization row the
        launch consumed (``launch_payload.origin_snapshot_seq``) — the artifact
        payload never carries it. Falls back to 0 if the authorization is
        absent (defensive; a launched launch always has one)."""
        row = (
            await session.execute(
                select(ResearchAuthorization).where(ResearchAuthorization.id == launch.authorization_id)
            )
        ).scalar_one_or_none()
        if row is None:
            return 0
        return int((row.launch_payload or {}).get("origin_snapshot_seq") or 0)

    async def _build_manifest(
        self,
        session: AsyncSession,
        *,
        launch: ResearchLaunch,
        artifact: SynthesisArtifact,
        run: Run,
    ) -> dict[str, Any]:
        """Assemble the DETERMINISTIC publication projection from committed rows
        only (no model call, never the raw artifact)."""
        payload = artifact.payload or {}
        child_run_id = artifact.run_id
        claim_ids = select(Claim.id).where(Claim.run_id == child_run_id)
        engaged = _finding_objection_ids(payload)
        material_objections: list[dict[str, Any]] = []
        if engaged:
            rows = (
                (
                    await session.execute(
                        select(Objection)
                        .where(
                            Objection.target_claim_id.in_(claim_ids),
                            Objection.id.in_(engaged),
                        )
                        .order_by(Objection.id)
                    )
                )
                .scalars()
                .all()
            )
            material_objections = [
                {
                    "objection_id": o.id,
                    "typed_issue": o.typed_issue,
                    "disposition": o.disposition.value,
                    "rationale": o.rationale,
                }
                for o in rows
            ]
        manifest: dict[str, Any] = {
            "schema_version": MANIFEST_SCHEMA_VERSION,
            "launch_id": launch.id,
            "question": str(payload.get("question") or ""),
            "supported_findings": [_finding_projection(f) for f in payload.get("supported_findings") or []],
            "contested_or_unresolved": [
                _finding_projection(f) for f in payload.get("contested_or_unresolved") or []
            ],
            "material_objections": material_objections,
            "evidence_gaps": list(payload.get("evidence_gaps") or []),
            "open_questions": list(payload.get("open_questions") or []),
            "resource_uncertainty": dict(run.uncertain or {}),
            "provenance": {
                "child_room_id": launch.child_room_id or "",
                "child_run_id": child_run_id,
                "artifact_id": artifact.id,
                "artifact_state": artifact.state,
                "referenced_seq": int(artifact.referenced_seq),
                # The origin snapshot is the frozen launch provenance (the
                # artifact payload never carries it) — the authorization row
                # is the immutable exact payload the launch consumed.
                "snapshot_seq": await self._origin_snapshot_seq(session, launch),
            },
        }
        manifest["body"] = _render_body(manifest)
        return manifest


def _publication_dict(row: ResearchPublication) -> dict[str, Any]:
    return {
        "id": row.id,
        "launch_id": row.launch_id,
        "artifact_id": row.artifact_id,
        "manifest": row.manifest or {},
        "manifest_sha256": row.manifest_sha256,
        "origin_post_id": row.origin_post_id,
        "state": row.state,
    }
