import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from exp_req_07.live_probe import live_passages, probe  # noqa: E402


def test_live_passages_maps_rows_and_drops_empty():
    rows = [{"text": "hello world", "source_version_id": "sv-1"},
            {"text": "", "source_version_id": "sv-2"}]
    ps = live_passages(rows)
    assert len(ps) == 1 and ps[0].pid == "sv-1" and ps[0].abstract == "hello world"


def test_probe_offline_fixture_reports_no_recall():
    rows = [{"text": f"debate reasoning passage number {i} about consensus",
             "source_version_id": f"sv-{i}"} for i in range(6)]
    rep = probe(k=2, rows=rows)
    assert rep["n_passages"] == 6
    assert "recall" in rep["note"].lower()
    assert all("topk_jaccard" in t for t in rep["tasks"])
