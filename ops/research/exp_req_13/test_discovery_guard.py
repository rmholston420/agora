import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from exp_req_13.discovery_guard import audit_discovery  # noqa: E402


def _r(tool, path=None, success=True):
    return {"tool": tool, "arguments": {"path": path} if path else {}, "success": success}


def test_index_first_passes():
    assert audit_discovery([_r("read_file", "/ws/INDEX.md"),
                            _r("search_files"), _r("read_file", "/ws/x.py")])["verdict"] == "pass"


def test_search_before_index_fails():
    assert audit_discovery([_r("search_files"), _r("read_file", "/ws/INDEX.md")])["verdict"] == "search_before_index"


def test_first_discovery_other_file_fails():
    assert audit_discovery([_r("read_file", "/ws/x.py"), _r("read_file", "/ws/INDEX.md")])["verdict"] == "first_discovery_not_index"


def test_no_index_read_fails():
    assert audit_discovery([_r("read_file", "/ws/x.py")])["verdict"] == "no_index_read"


def test_failed_index_read_does_not_count():
    assert audit_discovery([_r("read_file", "/ws/INDEX.md", success=False),
                            _r("search_files")])["verdict"] == "search_before_index"


def test_non_discovery_calls_ignored():
    assert audit_discovery([_r("terminal"), _r("read_file", "INDEX.md")])["verdict"] == "pass"
