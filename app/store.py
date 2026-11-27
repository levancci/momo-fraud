"""SQLite event store. Schema from docs/04. One process, stdlib sqlite3, WAL mode.

Privacy: the sms_flags table has NO text column, ever.
"""
from __future__ import annotations

import sqlite3
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS calls (id TEXT PRIMARY KEY, ts TEXT, network TEXT, caller TEXT, callee TEXT,
  caller_sim_registered_at TEXT, prior_contact INTEGER, caller_calls_today INTEGER, source TEXT);
CREATE INDEX IF NOT EXISTS ix_calls_callee_ts ON calls(callee, ts);
CREATE INDEX IF NOT EXISTS ix_calls_caller_ts ON calls(caller, ts);

CREATE TABLE IF NOT EXISTS sms_flags (id TEXT PRIMARY KEY, ts TEXT, network TEXT, sender TEXT,
  sender_is_msisdn INTEGER, recipient TEXT, flags_json TEXT, source TEXT);
CREATE INDEX IF NOT EXISTS ix_sms_recipient_ts ON sms_flags(recipient, ts);
CREATE INDEX IF NOT EXISTS ix_sms_sender_ts ON sms_flags(sender, ts);

CREATE TABLE IF NOT EXISTS payments (id TEXT PRIMARY KEY, ts TEXT, network TEXT, payer TEXT, payee TEXT,
  amount REAL, payment_type TEXT, channel TEXT, status TEXT, source TEXT);
CREATE INDEX IF NOT EXISTS ix_pay_payer_ts ON payments(payer, ts);
CREATE INDEX IF NOT EXISTS ix_pay_payee_ts ON payments(payee, ts);

CREATE TABLE IF NOT EXISTS menu_events (id TEXT PRIMARY KEY, ts TEXT, msisdn TEXT, action TEXT, source TEXT);
CREATE INDEX IF NOT EXISTS ix_menu_msisdn_ts ON menu_events(msisdn, ts);

CREATE TABLE IF NOT EXISTS sims (msisdn TEXT PRIMARY KEY, registered_at TEXT, last_swap_at TEXT, network TEXT);

CREATE TABLE IF NOT EXISTS decisions (id TEXT PRIMARY KEY, ts TEXT, decision_point TEXT, event_id TEXT,
  action TEXT, score REAL, scam_type TEXT, reasons_json TEXT, rule_ids_json TEXT, latency_ms REAL,
  payer TEXT, payee TEXT);
CREATE INDEX IF NOT EXISTS ix_decisions_ts ON decisions(ts);

CREATE TABLE IF NOT EXISTS delays (id TEXT PRIMARY KEY, created_ts TEXT, delay_until TEXT, payer TEXT,
  payee TEXT, amount REAL, event_ref TEXT, scam_type TEXT, guardian_status TEXT, resolved_ts TEXT);
CREATE INDEX IF NOT EXISTS ix_delays_pair ON delays(payer, payee, created_ts);

CREATE TABLE IF NOT EXISTS guardians (user_msisdn TEXT PRIMARY KEY, guardian_msisdn TEXT, language TEXT,
  consent_ts TEXT, active INTEGER);

CREATE TABLE IF NOT EXISTS reports (id TEXT PRIMARY KEY, ts TEXT, msisdn TEXT, category TEXT, source TEXT,
  note TEXT);
CREATE INDEX IF NOT EXISTS ix_reports_msisdn ON reports(msisdn);

CREATE TABLE IF NOT EXISTS user_prefs (msisdn TEXT PRIMARY KEY, language TEXT);
"""

TABLES = ["calls", "sms_flags", "payments", "menu_events", "sims", "decisions", "delays",
          "guardians", "reports", "user_prefs"]


def connect(db_path: Path | str) -> sqlite3.Connection:
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    # check_same_thread=False: single uvicorn worker; we may touch the conn from to_thread helpers.
    conn = sqlite3.connect(str(db_path), check_same_thread=False, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.execute("PRAGMA busy_timeout=200")
    return conn


def init_db(db_path: Path | str) -> sqlite3.Connection:
    conn = connect(db_path)
    conn.executescript(SCHEMA)
    return conn


def db_ok(conn: sqlite3.Connection | None) -> bool:
    if conn is None:
        return False
    try:
        conn.execute("SELECT 1").fetchone()
        return True
    except sqlite3.Error:
        return False
