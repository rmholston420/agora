"""Unit tests for the pure preflight decision logic (ADR-0041 §21.5)."""

from __future__ import annotations

from agora.services.operator_preflight import evaluate_preflight, norm_url

WORKER = "http://host.docker.internal:8090/v1"


def test_norm_url_strips_trailing_slashes() -> None:
    assert norm_url("http://x/v1/") == "http://x/v1"
    assert norm_url("http://x/v1///") == "http://x/v1"
    assert norm_url("http://x/v1") == "http://x/v1"
    assert norm_url("") == ""


def test_both_checks_pass() -> None:
    report = evaluate_preflight(
        pvid="p1", worker_url=WORKER, pvid_endpoint=WORKER + "/", usable_report_count=6
    )
    assert report["ok"] is True
    assert [c["ok"] for c in report["checks"]] == [True, True]
    assert report["checks"][0]["pvid_endpoint"] == WORKER
    assert report["checks"][1]["usable_reports"] == 6


def test_endpoint_mismatch_fails_closed() -> None:
    report = evaluate_preflight(
        pvid="p1", worker_url=WORKER, pvid_endpoint="http://127.0.0.1:8090/v1", usable_report_count=3
    )
    assert report["ok"] is False
    assert report["checks"][0]["ok"] is False
    assert report["checks"][1]["ok"] is True
    assert "bypass" in report["checks"][0]["detail"]


def test_missing_pvid_fails_closed() -> None:
    report = evaluate_preflight(pvid="nope", worker_url=WORKER, pvid_endpoint=None, usable_report_count=3)
    assert report["ok"] is False
    assert report["checks"][0]["ok"] is False
    assert "not found" in report["checks"][0]["detail"]


def test_zero_usable_reports_keeps_tripwire_closed() -> None:
    report = evaluate_preflight(pvid="p1", worker_url=WORKER, pvid_endpoint=WORKER, usable_report_count=0)
    assert report["ok"] is False
    assert report["checks"][1]["ok"] is False
    assert "capability-test" in report["checks"][1]["detail"]
