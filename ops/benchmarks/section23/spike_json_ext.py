"""Attempt-13 PRE-SPIKE (read-only, zero GPU): complete-JSON schema-invalid
class — validate the extension design against the 72 real raws.

The committed _prefix_salvage_forum_batch works on the RAW STRING's actions
array (mid-string breaks). For complete-JSON schema-invalid raws the dict
ALREADY parses; the extension would operate on the PARSED dict: filter
batch.actions to the valid prefix, re-validate. This spike checks, for each of
the 72 raws (n=1196 act: calls since 2026-12-01):
  1. shape: is it {"actions":[...]}? (vs v2/v3 schema_version variance)
  2. which action index is the first schema-invalid one
  3. prefix size (actions before it) and its body caps
  4. re-validation: would {"actions": prefix, ...} pass model_validate?
  5. the skip-invalid alternative coverage (sanity vs §1.7's 71/72)
"""
import asyncio
import json
import sys

import asyncpg
from pydantic import TypeAdapter

sys.path.insert(0, "/home/rmholston/dev/agora/backend/src")
from agora.core.forum_actions import _forum_batch_model  # noqa: E402


def _dsn():
    raw = open("/tmp/worker_dburl.txt").read().strip()
    return raw.replace("+asyncpg", "").replace("@postgres:", "@172.25.0.3:")


def _content(raw):
    if not raw:
        return None
    try:
        env = json.loads(raw)
        ch = env.get("choices") or []
        return (ch[0].get("message") or {}).get("content") if ch else None
    except Exception:
        return raw


async def main():
    conn = await asyncpg.connect(_dsn())
    try:
        model = _forum_batch_model(True)
        ta_action = None  # resolved lazily from model fields
        actions_field = model.model_fields["actions"].annotation
        # the actions array is a list of a discriminated union TypeAdapter
        from typing import get_args
        import typing
        origin = typing.get_origin(actions_field)
        args = typing.get_args(actions_field)
        inner = args[0] if origin is not None else None
        ta_action = TypeAdapter(inner)

        rows = await conn.fetch(
            """select raw_response from model_calls
               where started_at >= '2026-12-01' and logical_key like 'act:%'
               order by started_at""")
        shape = {"actions_dict": 0, "other": 0}
        ext_recover = 0
        ext_first_invalid_idx = {}
        ext_body_len = []
        ext_overcap = 0
        skip_cover = 0
        n_class_c = 0
        from agora.core.social import POST_BODY_MAX
        for r in rows:
            c = _content(r["raw_response"])
            if c is None:
                continue
            try:
                parsed = json.loads(c)
            except Exception:
                continue  # class (b) decode-fail
            try:
                model.model_validate(parsed)
                continue  # class (a) valid
            except Exception:
                pass
            # class (c): complete-JSON schema-invalid
            n_class_c += 1
            if not isinstance(parsed, dict) or not isinstance(parsed.get("actions"), list):
                shape["other"] += 1
                continue
            shape["actions_dict"] += 1
            actions = parsed["actions"]
            prefix = []
            skip_ok = False
            for idx, a in enumerate(actions):
                try:
                    ta_action.validate_python(a)
                    prefix.append(a)
                    # skip-invalid: all later valid actions would be kept too
                except Exception:
                    if not ext_first_invalid_idx:
                        pass
                    ext_first_invalid_idx[idx] = ext_first_invalid_idx.get(idx, 0) + 1
                    skip_ok = False
                    # for stop-at-first: stop here
                    break
            else:
                skip_ok = True
            # stop-at-first-invalid prefix
            if prefix:
                rebuilt = dict(parsed)
                rebuilt["actions"] = prefix
                try:
                    model.model_validate(rebuilt)
                    ext_recover += 1
                    for a in prefix:
                        body = a.get("body") or ""
                        if len(body) > POST_BODY_MAX:
                            ext_overcap += 1
                        ext_body_len.append(len(body))
                except Exception:
                    pass  # prefix itself violates batch-level constraint
            # skip-invalid coverage (independent walk)
            valid_idx = 0
            for a in actions:
                try:
                    ta_action.validate_python(a)
                    valid_idx += 1
                except Exception:
                    pass
            if valid_idx > 0 and valid_idx > (len(prefix) if prefix else 0):
                skip_cover += 1
        print(f"class (c) complete-JSON schema-invalid: {n_class_c}")
        print(f"  shape: {shape}")
        print(f"  stop-at-first prefix extension recovers: {ext_recover}")
        if ext_body_len:
            print(f"  recovered bodies: n={len(ext_body_len)} max={max(ext_body_len)} "
                  f"(cap {POST_BODY_MAX}) over-cap actions={ext_overcap}")
        print(f"  first-invalid idx dist: {dict(sorted(ext_first_invalid_idx.items()))}")
        print(f"  skip-invalid strictly larger: {skip_cover}")
    finally:
        await conn.close()


asyncio.run(main())
