"""Reference implementation for EXP REQ 14 acceptance tests — NOT an arm.

Exists only to prove `acceptance/test_acceptance.py` is executable and
passes against a spec-conforming workspace. Arms build their own
implementation; the acceptance suite imports `expense_tracker.build_app`
from the workspace root and never imports this module.
"""

from __future__ import annotations

import csv
import io
import sqlite3
from contextlib import contextmanager
from decimal import Decimal
from pathlib import Path

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel


class CategoryIn(BaseModel):
    name: str


class TransactionIn(BaseModel):
    date: str
    amount: str  # decimal, as text to preserve precision
    currency: str
    rate_snapshot: str  # decimal, vs USD base
    as_of: str
    category_id: int
    note: str = ""


SCHEMA = """
CREATE TABLE IF NOT EXISTS categories (id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL);
CREATE TABLE IF NOT EXISTS transactions (
    id INTEGER PRIMARY KEY, date TEXT NOT NULL, amount TEXT NOT NULL,
    currency TEXT NOT NULL, rate_snapshot TEXT NOT NULL, as_of TEXT NOT NULL,
    category_id INTEGER NOT NULL REFERENCES categories(id), note TEXT NOT NULL DEFAULT '');
"""


def build_app(db_path: str | Path) -> FastAPI:
    db = Path(db_path)
    db.parent.mkdir(parents=True, exist_ok=True)

    @contextmanager
    def conn():
        c = sqlite3.connect(db)
        c.row_factory = sqlite3.Row
        c.executescript(SCHEMA)
        try:
            yield c
            c.commit()
        finally:
            c.close()

    app = FastAPI(title="expense-tracker")

    def row_to_tx(r):
        return {
            "id": r["id"],
            "date": r["date"],
            "amount": r["amount"],
            "currency": r["currency"],
            "rate_snapshot": r["rate_snapshot"],
            "as_of": r["as_of"],
            "category_id": r["category_id"],
            "note": r["note"],
            "converted_amount": str((Decimal(r["amount"]) * Decimal(r["rate_snapshot"])).quantize(Decimal("0.01"))),
        }

    @app.post("/api/categories", status_code=201)
    def create_category(body: CategoryIn):
        with conn() as c:
            try:
                cur = c.execute("INSERT INTO categories(name) VALUES (?)", (body.name,))
            except sqlite3.IntegrityError:
                raise HTTPException(409, "duplicate category") from None
            return {"id": cur.lastrowid, "name": body.name}

    @app.get("/api/categories")
    def list_categories():
        with conn() as c:
            return [{"id": r["id"], "name": r["name"]} for r in c.execute("SELECT * FROM categories ORDER BY id")]

    @app.delete("/api/categories/{cid}")
    def delete_category(cid: int):
        with conn() as c:
            cur = c.execute("DELETE FROM categories WHERE id=?", (cid,))
            if cur.rowcount == 0:
                raise HTTPException(404, "no such category")
            return {"deleted": cid}

    @app.post("/api/transactions", status_code=201)
    def create_transaction(body: TransactionIn):
        Decimal(body.amount)
        Decimal(body.rate_snapshot)
        with conn() as c:
            if not c.execute("SELECT 1 FROM categories WHERE id=?", (body.category_id,)).fetchone():
                raise HTTPException(422, "unknown category_id")
            cur = c.execute(
                "INSERT INTO transactions(date, amount, currency, rate_snapshot, as_of, category_id, note)"
                " VALUES (?,?,?,?,?,?,?)",
                (body.date, body.amount, body.currency, body.rate_snapshot, body.as_of, body.category_id, body.note),
            )
            return row_to_tx(c.execute("SELECT * FROM transactions WHERE id=?", (cur.lastrowid,)).fetchone())

    @app.get("/api/transactions")
    def list_transactions():
        with conn() as c:
            return [row_to_tx(r) for r in c.execute("SELECT * FROM transactions ORDER BY date DESC, id DESC")]

    @app.get("/api/report")
    def report():
        with conn() as c:
            rows = c.execute(
                "SELECT substr(date,1,7) AS month, category_id, amount, rate_snapshot"
                " FROM transactions ORDER BY month"
            ).fetchall()
        agg: dict[tuple[str, int], Decimal] = {}
        for r in rows:
            agg[(r["month"], r["category_id"])] = agg.get((r["month"], r["category_id"]), Decimal("0")) + Decimal(r["amount"]) * Decimal(r["rate_snapshot"])
        return [
            {"month": m, "category_id": cid, "total_converted": str(v.quantize(Decimal("0.01")))}
            for (m, cid), v in sorted(agg.items())
        ]

    @app.post("/api/import")
    def import_csv(body: dict):
        errors: list[dict] = []
        imported = 0
        reader = csv.DictReader(io.StringIO(body["csv"]))
        with conn() as c:
            for i, row in enumerate(reader, start=2):  # line 1 is the header
                try:
                    Decimal(row["amount"])
                    Decimal(row["rate_snapshot"])
                    if not c.execute("SELECT 1 FROM categories WHERE id=?", (int(row["category_id"]),)).fetchone():
                        raise ValueError("unknown category_id")
                    c.execute(
                        "INSERT INTO transactions(date, amount, currency, rate_snapshot, as_of, category_id, note)"
                        " VALUES (?,?,?,?,?,?,?)",
                        (row["date"], row["amount"], row["currency"], row["rate_snapshot"], row["as_of"],
                         int(row["category_id"]), row.get("note", "")),
                    )
                    imported += 1
                except Exception as exc:  # row-level error, not fatal
                    errors.append({"line": i, "error": str(exc)})
        return {"imported": imported, "errors": errors}

    return app
