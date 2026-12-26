"""EXP REQ 16 — materialize the 30-record tuning dataset (full records).

The frozen manifest (`docs/research/exp-req-16-manifest.json`) pins
identity only: instance_id / repo / base_commit / version. The live
runner needs full SWE-bench records (problem statement, test lists,
patches), fetched one instance at a time from the datasets-server
`filter` endpoint (config `default`, split `test`) — the same recipe
used for the `pallets__flask-5014` smoke.

Fail-closed: any missing, duplicate, or identity-mismatching record
(repo / base_commit) aborts without writing a dataset. The held-out
set is never touched: only manifest ``tuning`` ids are requested.
"""
from __future__ import annotations

import argparse
import json
import urllib.parse
import urllib.request
from collections.abc import Callable, Iterable
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
MANIFEST = _ROOT / "docs/research/exp-req-16-manifest.json"

_FILTER_URL = (
    "https://huggingface.co/api/datasets/princeton-nlp/SWE-bench/"
    "filter?config=default&split=test&offset=0&length=1&where="
)


class DatasetError(ValueError):
    """Raised when a fetched record set does not match the manifest."""


def fetch_record(instance_id: str, *, opener: Callable = urllib.request.urlopen) -> dict:
    """Fetch one full record via the datasets-server filter endpoint."""
    where = urllib.parse.quote(f'"instance_id" = \'{instance_id}\'')
    with opener(_FILTER_URL + where, timeout=60) as resp:
        payload = json.load(resp)
    rows = payload.get("rows") or []
    if len(rows) != 1:
        raise DatasetError(
            f"{instance_id}: expected exactly 1 row, got {len(rows)}")
    row = rows[0].get("row") or {}
    if row.get("instance_id") != instance_id:
        raise DatasetError(
            f"{instance_id}: row carries instance_id {row.get('instance_id')!r}")
    return row


def tuning_identities(manifest: dict) -> list[dict]:
    tuning = manifest.get("tuning")
    if not isinstance(tuning, list) or not tuning:
        raise DatasetError("manifest has no non-empty 'tuning' list")
    return tuning


def fetch_from_parquet(instance_ids: list[str], *, repo: str = "princeton-nlp/SWE-bench",
                       parquet: str = "data/test-00000-of-00001.parquet",
                       download: Callable | None = None,
                       read_table: Callable | None = None) -> dict[str, dict]:
    """Load requested records from the SWE-bench test parquet.

    This is the working path as of 2026-12-26: the datasets-server
    ``filter`` API 404s, while the parquet file downloads fine via the
    HF CDN. Requires ``huggingface_hub`` + ``pyarrow`` (scratch venv,
    not the system Python). Returns ``{instance_id: row}``.
    """
    if download is None:
        from huggingface_hub import hf_hub_download as download  # type: ignore[no-redef]
    if read_table is None:
        import pyarrow.parquet as _pq

        def read_table(path: str, **_kw):  # type: ignore[no-redef]
            return _pq.read_table(path)
    path = download(repo, parquet, repo_type="dataset")
    table = read_table(path)
    rows = {r["instance_id"]: r for r in table.to_pylist()}
    out = {}
    for iid in instance_ids:
        if iid not in rows:
            raise DatasetError(f"{iid}: not present in {repo} {parquet}")
        out[iid] = rows[iid]
    return out


def build_from_parquet(manifest: dict, **kwargs) -> list[dict]:
    """Build the verified dataset from the parquet (default path)."""
    identities = tuning_identities(manifest)
    fetched = fetch_from_parquet([i["instance_id"] for i in identities], **kwargs)
    records: list[dict] = []
    for ident in identities:
        rec = fetched[ident["instance_id"]]
        for field in ("repo", "base_commit"):
            if rec.get(field) != ident.get(field):
                raise DatasetError(
                    f"{ident['instance_id']}: {field} mismatch — "
                    f"manifest {ident.get(field)!r} vs fetched {rec.get(field)!r}")
        records.append(rec)
    return records


def build_dataset(manifest: dict, *, fetch: Callable[[str], dict] = fetch_record) -> list[dict]:
    """Fetch every tuning record and verify identity against the manifest."""
    identities = tuning_identities(manifest)
    ids = [i["instance_id"] for i in identities]
    if len(ids) != len(set(ids)):
        raise DatasetError("manifest tuning ids are not unique")
    records: list[dict] = []
    for ident in identities:
        rec = fetch(ident["instance_id"])
        for field in ("repo", "base_commit"):
            if rec.get(field) != ident.get(field):
                raise DatasetError(
                    f"{ident['instance_id']}: {field} mismatch — "
                    f"manifest {ident.get(field)!r} vs fetched {rec.get(field)!r}")
        records.append(rec)
    return records


def write_dataset(records: Iterable[dict], path: Path) -> None:
    with path.open("w", encoding="utf-8") as fh:
        for rec in records:
            fh.write(json.dumps(rec, sort_keys=True) + "\n")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--manifest", default=str(MANIFEST))
    ap.add_argument("--out", required=True, help="output JSONL path (e.g. /tmp/exp-req-16-tuning.jsonl)")
    ap.add_argument("--via", choices=["parquet", "filter"], default="parquet",
                    help="fetch path: parquet (default, working) or the datasets-server filter API (404s as of 2026-12-26)")
    args = ap.parse_args(argv)
    manifest = json.loads(Path(args.manifest).read_text(encoding="utf-8"))
    try:
        if args.via == "parquet":
            records = build_from_parquet(manifest)
        else:
            records = build_dataset(manifest)
    except DatasetError as exc:
        print(f"dataset build FAILED: {exc}", file=__import__("sys").stderr)
        return 2
    write_dataset(records, Path(args.out))
    print(f"wrote {len(records)} records -> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
