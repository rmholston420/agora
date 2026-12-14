"""Motion 03-F6 / ADR-0015 option (c): live code-version checkpoint + recovery
reconciliation rule — integration acceptance.

The frozen mechanical core (`agora.core.reconciliation`) is unit-tested
(`tests/unit/test_reconciliation.py`); the LIVE wiring
(`agora.runtime.reconcile_code_version`) is what this module proves against a
REAL DBOS workflow on the hermetic scratch DB pair (127.0.0.1:5435):

  (a) same-code recovery -> 0 flagged, no 5a/5b/5c events, and the recovery
      replay re-executes NO step (every pre-crash operation_outputs row keeps
      its pre-crash identity — store authority stands).
  (b) one-step code change -> EXACTLY that step's ordinal is flagged
      (hash-driven, not name-driven — the pre-registered F6 control),
      `reconcile_on_recovery` returns a bounded ADVANCE pass (5c = 0), and the
      recovery replay re-executes EXACTLY the flagged step (exactly-one
      re-execution — verified by `operation_outputs` row identity).
  (c) >max_reexecute step change -> FLIP (judgment-dependent): the pass
      reports its operator trust decision (5c >= 1) but does NOT invalidate —
      no step is re-executed and the store's authority stands untouched.

Hermetic: a real fake-mode worker child (`agora.fault_runner`) is SIGKILLed at
the `domain_committed` fault point (decision 1), exactly as the T3.8 crash
harness does — a genuine PENDING workflow with three checkpointed durable
steps (start / build_context / run_model) survives in the durable state. The
recovery runs in-process against the same durable state (the documented
service-restart path, `DBOS.recover_workflows` adopts the dead executor's
PENDING workflow). No :8090, no GPU, scratch :5435 only.

The "code change" is simulated the way the live burn simulates it: the
mid-run upgrade changes the RUNNING code's step signatures, which the recovery
reconcile receives as `current_signature`. The pre-registered F6 control
changes `run_model_step`'s signature (a widened param, same name) —
hash-detectable, deliberately name-undetectable — which `verify_control`
isolates as a pure assertion.

Re-execution identity: a step re-executed by the repair gets a NEW
``operation_outputs`` ``completed_at_epoch_ms``; a step replayed from the
store keeps its pre-crash timestamp. So "exactly-one re-execution" == exactly
one pre-crash ``function_id`` whose ``completed_at`` changed, and it must be
the flagged step.
"""

from __future__ import annotations

import asyncio
import time
import uuid
from pathlib import Path

import asyncpg
import pytest
from sqlalchemy import select

from agora.core.reconciliation import (
    MAX_REEXECUTE,
    code_signature_hash,
    detect_by_name,
    verify_control,
)
from agora.db.models import (
    Activation,
    AgentNote,
    CodeCheckpoint,
    GlobalAuditEvent,
)
from agora.db.session import (
    asyncpg_system_dsn,
    make_engine,
    make_session_factory,
    session_scope,
)
from agora.llm.gateway import FakeGateway
from agora.runtime import reconcile_code_version as rcv
from agora.runtime.fault import fault_env_for
from agora.runtime.worker import Worker
from agora.services.mutations import MutationService
from agora.settings import AgoraSettings, load_settings

from .test_crash_t38 import _batch, _child_cmd, _child_env, _seed_full, _spawn_and_kill

pytestmark = [pytest.mark.integration]


# --- fixtures -------------------------------------------------------------------


@pytest.fixture(scope="module")
def engine():
    return make_engine(load_settings())


@pytest.fixture(scope="module")
def session_factory(engine):
    return make_session_factory(engine)


# --- settings -------------------------------------------------------------------


def _settings(*, f6: bool) -> AgoraSettings:
    base = load_settings()
    return base.model_copy(
        update={
            "AGORA_MAX_DECISIONS": 2,
            "AGORA_GLOBAL_ACTIVATION_SLOTS": 1,
            "AGORA_GLOBAL_INFERENCE_SLOTS": 1,
            "AGORA_AGENT_COOLDOWN_S": 0,
            "AGORA_OUTBOX_MAX_ATTEMPTS": 3,
            "AGORA_FEATURE_F6_CODE_RECONCILE": f6,
        }
    )


# --- crash harness (one real PENDING workflow with 3 checkpointed steps) --------


async def _seed_and_crash(session_factory, tmp_path: Path, tag: str) -> dict[str, str]:
    """Seed a full activation and SIGKILL a real fake-mode worker at the
    `domain_committed` fault point (decision 1), with the F6 flag OPEN in the
    child so its durable steps write `code_checkpoints` rows as they complete
    (the durable state the recovery reconcile reads). Returns the seed + the
    activation's stable workflow id.

    `workflow_id` is set to `act:<id>` before the enqueue — the real scheduler
    sets it (scheduler.py), T3.8's seed leaves it None, and
    `_pending_workflow_activations` joins on it (a PENDING workflow only maps
    back to a running activation through this column).
    """
    content = f"f6-{tag}-{uuid.uuid4().hex[:8]}"
    batch = _batch(content)
    seed = await _seed_full(session_factory)
    act_id = seed["activation_id"]
    wf_id = f"act:{act_id}"
    async with session_scope(session_factory) as session:
        a = (await session.execute(select(Activation).where(Activation.id == act_id))).scalar_one()
        a.workflow_id = wf_id
        await session.commit()

    executor_id = f"f6-{tag}-{uuid.uuid4().hex[:8]}"
    sig = tmp_path / f"f6-{tag}.signal"
    out = tmp_path / f"f6-{tag}.log"
    env = _child_env(
        {
            "AGORA_TARGET_ACTIVATION": act_id,
            "AGORA_FAKE_BATCH": batch,
            "AGORA_EXECUTOR_ID": executor_id,
            "AGORA_FEATURE_F6_CODE_RECONCILE": "true",
            **fault_env_for("domain_committed", str(sig), activation=act_id, decision=1),
        }
    )
    _spawn_and_kill(_child_cmd("agora.fault_runner"), env, stdout_path=out)
    seed["content"] = content
    seed["executor_id"] = executor_id
    seed["workflow_id"] = wf_id
    return seed


# --- DBOS / app state readers ----------------------------------------------------


async def _wf_status(dsn: str, wf_id: str) -> str | None:
    conn = await asyncpg.connect(dsn)
    try:
        row = await conn.fetchrow("SELECT status FROM dbos.workflow_status WHERE workflow_uuid = $1", wf_id)
        return row["status"] if row else None
    finally:
        await conn.close()


async def _op_map(dsn: str, wf_id: str) -> dict[int, tuple[str, int]]:
    """{function_id: (function_name, completed_at_epoch_ms)} for the workflow."""
    conn = await asyncpg.connect(dsn)
    try:
        rows = await conn.fetch(
            "SELECT function_id, function_name, completed_at_epoch_ms "
            "FROM dbos.operation_outputs WHERE workflow_uuid = $1 ORDER BY function_id",
            wf_id,
        )
        return {r["function_id"]: (r["function_name"], int(r["completed_at_epoch_ms"])) for r in rows}
    finally:
        await conn.close()


async def _checkpoints(session_factory, act_id: str) -> list[CodeCheckpoint]:
    async with session_scope(session_factory) as session:
        rows = (
            (
                await session.execute(
                    select(CodeCheckpoint)
                    .where(CodeCheckpoint.activation_id == act_id)
                    .order_by(CodeCheckpoint.ordinal, CodeCheckpoint.step_key)
                )
            )
            .scalars()
            .all()
        )
    return list(rows)


async def _f6_events(session_factory, act_id: str) -> dict[str, int]:
    """The 5a/5b/5c countable-integer events emitted for this activation."""
    async with session_scope(session_factory) as session:
        rows = (
            (
                await session.execute(
                    select(GlobalAuditEvent).where(GlobalAuditEvent.actor_id == "f6-reconcile")
                )
            )
            .scalars()
            .all()
        )
    counts: dict[str, int] = {}
    for r in rows:
        if r.payload.get("activation_id") != act_id:
            continue
        counts[r.event_type] = counts.get(r.event_type, 0) + 1
    return counts


async def _flagged_events(session_factory, act_id: str) -> list[tuple[str, int]]:
    """(step_name, ordinal) for each 5a `f6.reconciliation_flagged` event."""
    async with session_scope(session_factory) as session:
        rows = (
            (
                await session.execute(
                    select(GlobalAuditEvent).where(
                        GlobalAuditEvent.actor_id == "f6-reconcile",
                        GlobalAuditEvent.event_type == rcv.EVENT_RECONCILE_FLAGGED,
                    )
                )
            )
            .scalars()
            .all()
        )
    return [
        (r.payload["step_name"], r.payload["ordinal"])
        for r in rows
        if r.payload.get("activation_id") == act_id
    ]


async def _note_count(session_factory, agent_id: str) -> int:
    async with session_scope(session_factory) as session:
        n = (
            (await session.execute(select(AgentNote).where(AgentNote.owner_agent_id == agent_id)))
            .scalars()
            .all()
        )
    return len(n)


def _reexecuted(pre: dict[int, tuple[str, int]], post: dict[int, tuple[str, int]]) -> dict[int, str]:
    """Pre-crash function_ids the recovery replay RE-EXECUTED (not just replayed
    from the store): a re-executed step's `completed_at` changes, a replayed
    step's does not (a deleted-then-recreated row carries a new timestamp)."""
    out: dict[int, str] = {}
    for fid, (_name, ts) in pre.items():
        if fid not in post or post[fid][1] != ts:
            out[fid] = post.get(fid, (pre[fid][0], -1))[0]
    return out


# --- the "mid-run code change" simulation -----------------------------------------


def _upgraded_signature(*steps: str) -> dict[str, tuple[str, ...]]:
    """The RUNNING code's per-step signatures after a mid-run upgrade that
    widens each named step's signature (the pre-registered F6 control shape:
    same name, one widened param). Every other step is byte-identical to the
    checkpointed code."""
    m = rcv.current_step_signatures()
    for s in steps:
        m[s] = m[s] + ("list[str]",)
    return m


async def _recover(session_factory, seed: dict[str, str], *, f6: bool = False, timeout_s: float = 180) -> str:
    """Boot an in-process recovery worker with the crashed executor's id — DBOS
    startup recovery re-runs the dead executor's PENDING workflow from its last
    checkpoint (no re-enqueue). Waits for the DBOS workflow row's TERMINAL
    status before stopping the worker (t38's pattern: assert-on-DBOS-status-
    while-the-worker-is-alive) — the workflow body marks the activation
    completed inside the finalize step, a few milliseconds before DBOS writes
    the row's terminal status, so stopping on the activation alone would race
    and destroy the mid-flight replay (row stuck PENDING). Returns the status."""
    rw = Worker(
        _settings(f6=f6),
        session_factory,
        MutationService(session_factory),
        FakeGateway(default=[{"content": _batch(seed["content"])}]),
        executor_id=seed["executor_id"],
    )
    await rw.start()
    try:
        dsn = asyncpg_system_dsn(_settings(f6=f6))
        deadline = time.monotonic() + timeout_s
        last: str | None = None
        while time.monotonic() < deadline:
            last = await _wf_status(dsn, seed["workflow_id"])
            if last in ("SUCCESS", "ERROR"):
                return last
            await asyncio.sleep(0.3)
        raise TimeoutError(f"recovery workflow did not reach a terminal status (last={last})")
    finally:
        await rw.stop()


# --- scenario (a): same-code recovery -> 0 flagged, 0 re-executed -----------------


async def test_a_same_code_recovery_no_flag_no_reexec(session_factory, tmp_path: Path) -> None:
    seed = await _seed_and_crash(session_factory, tmp_path, "a")
    act_id, wf_id = seed["activation_id"], seed["workflow_id"]
    settings = _settings(f6=True)
    dsn = asyncpg_system_dsn(settings)

    assert await _wf_status(dsn, wf_id) == "PENDING"
    pre = await _op_map(dsn, wf_id)
    # Crash at domain_committed(d1): start/build/run_model are durable, commit lost.
    assert [pre[f][0] for f in sorted(pre)] == [
        "start_activation_step",
        "build_context_step",
        "run_model_step",
    ]
    cps = await _checkpoints(session_factory, act_id)
    assert [c.step_key for c in cps] == ["start_activation_step", "build_context_step", "run_model_step"]
    # Checkpoints carry a genuine per-build code-version + signature hash, all
    # under the SAME running code version (the crash child's code).
    assert all(c.code_version and c.signature_hash for c in cps)
    assert all(c.code_version == rcv.current_code_version() for c in cps)

    # Recovery reconcile with UNCHANGED code: nothing is flagged, no events.
    report = await rcv.reconcile_on_recovery(session_factory, settings)
    assert (report.activations, report.flagged, report.invalidated, report.trust) == (0, 0, 0, 0)
    assert await _f6_events(session_factory, act_id) == {}
    assert await _flagged_events(session_factory, act_id) == []
    # The store is untouched: every pre-crash op row survives the reconcile.
    assert await _op_map(dsn, wf_id) == pre

    # Recovery replay: a same-code run re-executes NO pre-crash step.
    assert await _recover(session_factory, seed) == "SUCCESS"
    post = await _op_map(dsn, wf_id)
    assert _reexecuted(pre, post) == {}, _reexecuted(pre, post)  # 0 re-executed
    # And the activation completed with its effects exactly once per decision.
    assert await _note_count(session_factory, seed["agent_id"]) == 2


# --- scenario (b): one-step change -> ADVANCE + exactly-one re-execution ----------


async def test_b_one_step_code_change_advance_exactly_one_reexec(session_factory, tmp_path: Path) -> None:
    seed = await _seed_and_crash(session_factory, tmp_path, "b")
    act_id, wf_id = seed["activation_id"], seed["workflow_id"]
    settings = _settings(f6=True)
    dsn = asyncpg_system_dsn(settings)

    assert await _wf_status(dsn, wf_id) == "PENDING"
    pre = await _op_map(dsn, wf_id)
    flagged_fid = None
    for fid, (name, _ts) in sorted(pre.items()):
        if name == "run_model_step":
            flagged_fid = fid

    # The pre-registered F6 control, isolated as pure assertions: the widened
    # signature is HASH-detectable and deliberately NAME-undetectable.
    old_sig = rcv.current_step_signatures()["run_model_step"]
    new_sig = _upgraded_signature("run_model_step")["run_model_step"]
    assert verify_control("run_model_step", "run_model_step", old_sig, new_sig) == {
        "hash_detects": True,
        "name_detects": False,
        "isolated": True,
    }
    assert detect_by_name("run_model_step", "run_model_step") is False
    assert code_signature_hash("run_model_step", old_sig) != code_signature_hash("run_model_step", new_sig)

    # Recovery reconcile under the UPGRADed code: ONLY run_model_step's ordinal
    # is flagged; the pass is bounded (ADVANCE), fully mechanical (5c = 0).
    report = await rcv.reconcile_on_recovery(
        session_factory, settings, current_signature=_upgraded_signature("run_model_step")
    )
    assert report.activations == 1
    assert report.flagged == 1
    assert report.invalidated == 1
    assert report.trust == 0

    events = await _f6_events(session_factory, act_id)
    assert events.get(rcv.EVENT_RECONCILE_FLAGGED, 0) == 1  # 5a
    assert events.get(rcv.EVENT_REPAIR_INVALIDATED, 0) == 1  # 5b
    assert events.get(rcv.EVENT_TRUST_DECISION, 0) == 0  # 5c = 0
    # The flag is run_model_step at ordinal 3 (1-based step order), NOT any other.
    assert await _flagged_events(session_factory, act_id) == [("run_model_step", 3)]

    # The frozen rule's own verdict on this flag set is ADVANCE.
    cps = await _checkpoints(session_factory, act_id)
    decision = rcv.reconcile_code_version(
        _upgraded_signature("run_model_step"), cps, max_reexecute=MAX_REEXECUTE
    )
    assert decision.verdict == "ADVANCE"
    assert decision.flagged == (3,)
    assert decision.trust_decisions == 0
    assert decision.bounded and decision.deterministic

    # The flagged step's DBOS checkpoint was invalidated (its op row deleted);
    # the other two pre-crash rows are untouched.
    mid = await _op_map(dsn, wf_id)
    assert flagged_fid is not None and flagged_fid not in mid
    assert {f: v for f, v in mid.items() if f != flagged_fid} == {
        f: v for f, v in pre.items() if f != flagged_fid
    }

    # Recovery replay: EXACTLY the flagged step re-executes (its op row comes
    # back with a NEW completed_at); the two unflagged completed steps replay
    # from the store (their pre-crash rows survive, same timestamp).
    assert await _recover(session_factory, seed) == "SUCCESS"
    post = await _op_map(dsn, wf_id)
    re = _reexecuted(pre, post)
    assert re == {flagged_fid: "run_model_step"}, f"expected exactly the flagged step re-executed, got {re}"
    assert len(re) == 1  # exactly-one re-execution
    assert post[flagged_fid][1] != pre[flagged_fid][1]  # it ran fresh
    # Non-flagged steps: store authority stands (timestamps unchanged).
    for fid, (_n, ts) in pre.items():
        if fid != flagged_fid:
            assert post[fid][1] == ts
    # The activation completed with its effects exactly once per decision
    # (the flagged step's re-execution deduped on the fresh guard — no dup note).
    assert await _note_count(session_factory, seed["agent_id"]) == 2

    # Idempotent re-pass: after the flagged step re-executed under the running
    # code, a second reconcile sees no drift (the checkpoint was refreshed to
    # the new signature) — the repair runs exactly once, not on every recovery.
    report2 = await rcv.reconcile_on_recovery(
        session_factory, settings, current_signature=_upgraded_signature("run_model_step")
    )
    assert (report2.activations, report2.flagged, report2.invalidated, report2.trust) == (0, 0, 0, 0)


# --- scenario (c): >max_reexecute change -> FLIP, no invalidation ------------------


async def test_c_multi_step_code_change_flip_no_reexec(session_factory, tmp_path: Path) -> None:
    seed = await _seed_and_crash(session_factory, tmp_path, "c")
    act_id, wf_id = seed["activation_id"], seed["workflow_id"]
    settings = _settings(f6=True)
    dsn = asyncpg_system_dsn(settings)

    assert await _wf_status(dsn, wf_id) == "PENDING"
    pre = await _op_map(dsn, wf_id)
    assert [pre[f][0] for f in sorted(pre)] == [
        "start_activation_step",
        "build_context_step",
        "run_model_step",
    ]

    # Widen ALL THREE checkpointed steps' signatures: 3 flagged of 3 = 100% >
    # the 50% FLIP threshold (and > max_reexecute=1) -> judgment-dependent.
    upgraded = _upgraded_signature("start_activation_step", "build_context_step", "run_model_step")

    # The frozen rule's verdict on this flag set is FLIP.
    cps = await _checkpoints(session_factory, act_id)
    decision = rcv.reconcile_code_version(upgraded, cps, max_reexecute=MAX_REEXECUTE)
    assert decision.verdict == "FLIP"
    assert decision.flagged == (1, 2, 3)
    assert decision.trust_decisions >= 1
    assert not decision.bounded
    assert decision.action == "operator-trust-required"

    # The live pass reports the FLIP's operator trust decision (5c >= 1) but
    # does NOT invalidate — no checkpoint is deleted, nothing is re-executed.
    report = await rcv.reconcile_on_recovery(session_factory, settings, current_signature=upgraded)
    assert report.activations == 1
    assert report.flagged == 3
    assert report.invalidated == 0
    assert report.trust >= 1

    events = await _f6_events(session_factory, act_id)
    assert events.get(rcv.EVENT_RECONCILE_FLAGGED, 0) == 3  # 5a: all three
    assert events.get(rcv.EVENT_REPAIR_INVALIDATED, 0) == 0  # 5b: none re-executed
    assert events.get(rcv.EVENT_TRUST_DECISION, 0) >= 1  # 5c: operator judgment
    assert await _flagged_events(session_factory, act_id) == [
        ("start_activation_step", 1),
        ("build_context_step", 2),
        ("run_model_step", 3),
    ]

    # Store untouched by the FLIP pass: the recovery replay runs the workflow to
    # completion WITHOUT re-executing any pre-crash step (all rows survive their
    # timestamps — the store's authority stands for a judgment-required pass).
    assert await _op_map(dsn, wf_id) == pre
    assert await _recover(session_factory, seed) == "SUCCESS"
    post = await _op_map(dsn, wf_id)
    assert _reexecuted(pre, post) == {}, _reexecuted(pre, post)  # 0 re-executed
    assert await _note_count(session_factory, seed["agent_id"]) == 2
