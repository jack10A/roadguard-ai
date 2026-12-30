"""SQLite persistence for orders, plan runs and the tamper-evident audit trail."""
from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path

DB_PATH = Path(__file__).resolve().parents[1] / "data" / "roadguard.db"
_lock = threading.Lock()

SCHEMA = """
CREATE TABLE IF NOT EXISTS orders (
  draft_id TEXT PRIMARY KEY,
  sap_order_number TEXT,
  segment_id TEXT NOT NULL,
  intervention TEXT NOT NULL,
  cost_egp REAL NOT NULL,
  crew_days REAL NOT NULL,
  team_id TEXT,
  team_name TEXT,
  status TEXT NOT NULL,
  created_at TEXT NOT NULL,
  approved_by TEXT,
  approved_at TEXT,
  rejected_reason TEXT,
  rationale TEXT,
  payload TEXT,
  idempotency_key TEXT UNIQUE
);
CREATE TABLE IF NOT EXISTS plan_runs (
  run_id TEXT PRIMARY KEY,
  created_at TEXT NOT NULL,
  budget REAL, crew_days REAL, method TEXT,
  n_orders INTEGER, est_benefit REAL, payload TEXT
);
CREATE TABLE IF NOT EXISTS audit (
  seq INTEGER PRIMARY KEY AUTOINCREMENT,
  ts TEXT NOT NULL,
  event TEXT NOT NULL,
  actor TEXT NOT NULL,
  subject TEXT NOT NULL,
  detail TEXT NOT NULL,
  prev_hash TEXT NOT NULL,
  hash TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS feedback (
  order_id TEXT PRIMARY KEY,
  closed_at TEXT NOT NULL,
  outcome TEXT NOT NULL,
  actual_cost_egp REAL,
  incidents_before INTEGER,
  incidents_after INTEGER
);
"""


def connect():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with _lock, connect() as conn:
        conn.executescript(SCHEMA)


def _now():
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def _canonical(detail):
    return json.dumps(detail, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def audit(event: str, actor: str, subject: str, detail: dict) -> dict:
    """Append an event to the hash-chained audit log."""
    with _lock, connect() as conn:
        row = conn.execute("SELECT hash FROM audit ORDER BY seq DESC LIMIT 1").fetchone()
        prev = row["hash"] if row else "GENESIS"
        ts = _now()
        payload = _canonical({"ts": ts, "event": event, "actor": actor,
                              "subject": subject, "detail": detail})
        digest = hashlib.sha256((prev + "|" + payload).encode()).hexdigest()
        conn.execute("INSERT INTO audit (ts, event, actor, subject, detail, prev_hash, hash)"
                     " VALUES (?,?,?,?,?,?,?)",
                     (ts, event, actor, subject, _canonical(detail), prev, digest))
        return {"ts": ts, "event": event, "actor": actor, "subject": subject,
                "detail": detail, "prev_hash": prev, "hash": digest}


def audit_rows(limit=200):
    with connect() as conn:
        rows = conn.execute("SELECT * FROM audit ORDER BY seq DESC LIMIT ?", (limit,)).fetchall()
    out = []
    for r in rows:
        out.append({"seq": r["seq"], "ts": r["ts"], "event": r["event"], "actor": r["actor"],
                    "subject": r["subject"], "detail": json.loads(r["detail"]),
                    "prev_hash": r["prev_hash"], "hash": r["hash"]})
    return out


def verify_chain() -> dict:
    with connect() as conn:
        rows = conn.execute("SELECT * FROM audit ORDER BY seq ASC").fetchall()
    prev = "GENESIS"
    bad = []
    for r in rows:
        payload = _canonical({"ts": r["ts"], "event": r["event"], "actor": r["actor"],
                              "subject": r["subject"], "detail": json.loads(r["detail"])})
        digest = hashlib.sha256((prev + "|" + payload).encode()).hexdigest()
        if r["prev_hash"] != prev or digest != r["hash"]:
            bad.append(r["seq"])
        prev = r["hash"]
    return {"events": len(rows), "intact": not bad, "broken_at": bad}


def insert_order(o: dict):
    with _lock, connect() as conn:
        conn.execute(
            "INSERT INTO orders (draft_id, segment_id, intervention, cost_egp, crew_days, team_id,"
            " team_name, status, created_at, rationale, payload, idempotency_key)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (o["draft_id"], o["segment_id"], o["intervention"], o["cost_egp"], o["crew_days"],
             o.get("team_id"), o.get("team_name"), o["status"], o["created_at"],
             o.get("rationale"), json.dumps(o.get("payload", {}), ensure_ascii=False),
             o.get("idempotency_key")))


def get_order(draft_id):
    with connect() as conn:
        r = conn.execute("SELECT * FROM orders WHERE draft_id = ?", (draft_id,)).fetchone()
    return dict(r) if r else None


def order_by_key(key):
    with connect() as conn:
        r = conn.execute("SELECT * FROM orders WHERE idempotency_key = ?", (key,)).fetchone()
    return dict(r) if r else None


def list_orders(status=None, limit=200):
    q = "SELECT * FROM orders"
    args = []
    if status:
        q += " WHERE status = ?"
        args.append(status)
    q += " ORDER BY created_at DESC LIMIT ?"
    args.append(limit)
    with connect() as conn:
        return [dict(r) for r in conn.execute(q, args).fetchall()]


def update_order(draft_id, **fields):
    keys = ", ".join(f"{k} = ?" for k in fields)
    with _lock, connect() as conn:
        conn.execute(f"UPDATE orders SET {keys} WHERE draft_id = ?",
                     list(fields.values()) + [draft_id])


def save_plan_run(run: dict):
    with _lock, connect() as conn:
        conn.execute("INSERT INTO plan_runs (run_id, created_at, budget, crew_days, method,"
                     " n_orders, est_benefit, payload) VALUES (?,?,?,?,?,?,?,?)",
                     (run["run_id"], run["created_at"], run["budget"], run["crew_days"],
                      run["method"], run["n_orders"], run["est_benefit"],
                      json.dumps(run.get("payload", {}), ensure_ascii=False)))


def close_feedback(order_id, outcome, actual_cost, before, after):
    with _lock, connect() as conn:
        conn.execute("INSERT OR REPLACE INTO feedback (order_id, closed_at, outcome,"
                     " actual_cost_egp, incidents_before, incidents_after) VALUES (?,?,?,?,?,?)",
                     (order_id, _now(), outcome, actual_cost, before, after))


def feedback_rows():
    with connect() as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM feedback").fetchall()]
