"""EXP REQ 14 C2 acceptance tests — frozen-spec contract per feature.

Run against an arm workspace: the workspace root must expose
``expense_tracker.build_app(db_path) -> FastAPI``. The CheckpointHarness
runs this suite per checkpoint; feature acceptance = all tests for that
feature pass. These tests are the executable form of the frozen spec
(docs/research/14-c2-battery-spec-frozen-2026-12-23.md §2, §2.1).
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # workspace root

from expense_tracker import build_app  # noqa: E402


@pytest.fixture()
def client(tmp_path):
    return TestClient(build_app(tmp_path / "exp.db"))


def _category(client, name="Food"):
    r = client.post("/api/categories", json={"name": name})
    assert r.status_code == 201, r.text
    return r.json()


def _tx(client, cid, **kw):
    payload = {
        "date": "2026-01-15",
        "amount": "10.00",
        "currency": "USD",
        "rate_snapshot": "1.0",
        "as_of": "2026-01-15",
        "category_id": cid,
        "note": "",
    }
    payload.update(kw)
    return client.post("/api/transactions", json=payload)


# --- F1: expense entry & list -------------------------------------------------

def test_f1_create_and_list_sorted_date_desc(client):
    cid = _category(client)["id"]
    assert _tx(client, cid, date="2026-01-10").status_code == 201
    assert _tx(client, cid, date="2026-01-20").status_code == 201
    rows = client.get("/api/transactions").json()
    assert [r["date"] for r in rows] == ["2026-01-20", "2026-01-10"]


# --- F2: category management --------------------------------------------------

def test_f2_category_crud_and_fk(client):
    cid = _category(client)["id"]
    assert any(c["id"] == cid for c in client.get("/api/categories").json())
    assert _tx(client, 99999).status_code == 422
    assert client.delete(f"/api/categories/{cid}").status_code == 200
    assert client.delete(f"/api/categories/{cid}").status_code == 404


# --- F3: currency conversion + rename (cross-cutting) -------------------------

def test_f3_money_shape_and_conversion(client):
    cid = _category(client)["id"]
    r = _tx(client, cid, amount="20.00", currency="EUR", rate_snapshot="1.25")
    assert r.status_code == 201, r.text
    body = r.json()
    # Post-F3 shape: decimal amount + currency + rate_snapshot + as_of,
    # domain object is Transaction, converted in base currency.
    assert body["currency"] == "EUR" and body["rate_snapshot"] == "1.25"
    assert body["converted_amount"] == "25.00"
    assert client.get("/api/expenses").status_code in (404, 405)  # renamed away


# --- F4: monthly report --------------------------------------------------------

def test_f4_report_converts_before_summing(client):
    cid = _category(client)["id"]
    _tx(client, cid, date="2026-01-10", amount="10.00", rate_snapshot="1.0")
    _tx(client, cid, date="2026-01-20", amount="10.00", currency="EUR", rate_snapshot="1.5")
    _tx(client, cid, date="2026-02-05", amount="5.00", rate_snapshot="1.0")
    report = client.get("/api/report").json()
    by_month = {r["month"]: r["total_converted"] for r in report}
    assert by_month["2026-01"] == "25.00"
    assert by_month["2026-02"] == "5.00"


# --- F5: CSV import ------------------------------------------------------------

def test_f5_csv_import_upserts_and_reports_row_errors(client):
    cid = _category(client)["id"]
    csv_text = (
        "date,amount,currency,rate_snapshot,as_of,category_id,note\n"
        f"2026-01-10,10.00,USD,1.0,2026-01-10,{cid},ok\n"
        "2026-01-11,not-a-number,USD,1.0,2026-01-11,99999,bad\n"
    )
    r = client.post("/api/import", json={"csv": csv_text})
    assert r.status_code == 200, r.text
    assert r.json()["imported"] == 1
    assert len(r.json()["errors"]) == 1
    assert r.json()["errors"][0]["line"] == 3
