#!/usr/bin/env python3
"""
crash_store.py — SQLite-backed accumulating store for Inventor CER findings.

Shared between the two skills in the autodesk-inventor plugin:
  - inventor-cer-analyzer writes a row per analyzed bundle (`upsert_findings`).
  - inventor-crash-trends reads aggregates for the dashboard (`top_*`, `version_breakdown`).

Design notes
------------
- One denormalized fact table (`bundles`). At 50–500 rows this is dramatically
  simpler than a star schema and queries stay fast. If we ever outgrow it,
  the full `findings.json` is stored per row so we can re-derive normalized
  tables without re-ingesting.
- `bundle_id` is the natural primary key (CER bundle's own numeric id). Upsert
  semantics: re-analyzing the same bundle updates the row, doesn't duplicate.
- We carry `ingested_at_utc` separately from `crash_time_utc` — the former is
  useful for "how recently did we look at this", the latter for the actual
  timeline of crashes.
- All schema changes are idempotent (`CREATE IF NOT EXISTS`, `ALTER ... ADD COLUMN
  IF NOT EXISTS`-style guard) so older DBs survive a plugin upgrade.
"""

from __future__ import annotations

import json
import os
import sqlite3
from collections.abc import Iterable
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

SCHEMA_VERSION = 1

# --------------------------------------------------------------------------
# Schema
# --------------------------------------------------------------------------

_CREATE_SQL = """
CREATE TABLE IF NOT EXISTS bundles (
    bundle_id                TEXT PRIMARY KEY,
    input_path               TEXT,
    crash_time_utc           TEXT,
    ingested_at_utc          TEXT NOT NULL,
    product_name             TEXT,
    product_version_label    TEXT,
    product_build            TEXT,
    product_registry_version TEXT,
    locale                   TEXT,
    clr_version              TEXT,
    dotnet_runtime_installed TEXT,
    exception_code           TEXT,
    exception_type           TEXT,
    exception_message        TEXT,
    crash_address            TEXT,
    crash_module_native      TEXT,
    top_managed_frame        TEXT,
    managed_stack_depth      INTEGER,
    faulting_module_path     TEXT,
    faulting_module_name     TEXT,
    last_command             TEXT,
    last_request             TEXT,
    active_document          TEXT,
    session_length_s         INTEGER,
    session_start_count      INTEGER,
    session_clean_close_count INTEGER,
    crashes_counter          INTEGER,
    gdi_at_crash             INTEGER,
    user_at_crash            INTEGER,
    gdi_peak                 INTEGER,
    user_peak                INTEGER,
    gpu                      TEXT,
    system_model             TEXT,
    findings_json            TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_bundles_exception_type
    ON bundles(exception_type);
CREATE INDEX IF NOT EXISTS idx_bundles_faulting_module
    ON bundles(faulting_module_name);
CREATE INDEX IF NOT EXISTS idx_bundles_product_version
    ON bundles(product_version_label);
CREATE INDEX IF NOT EXISTS idx_bundles_crash_time
    ON bundles(crash_time_utc);

CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value TEXT
);
"""


# --------------------------------------------------------------------------
# Connection / schema management
# --------------------------------------------------------------------------

def open_store(db_path: str | os.PathLike) -> sqlite3.Connection:
    """Open (or create) the store at `db_path` and ensure the schema is current.

    Returns a sqlite3.Connection in autocommit-by-default mode. Callers can
    still use explicit transactions via `with conn:` for batched writes.
    """
    p = Path(db_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(p)
    conn.row_factory = sqlite3.Row
    conn.executescript(_CREATE_SQL)
    # Store/check schema version so future migrations can branch on it
    conn.execute(
        "INSERT INTO meta(key, value) VALUES('schema_version', ?) "
        "ON CONFLICT(key) DO NOTHING",
        (str(SCHEMA_VERSION),),
    )
    conn.commit()
    return conn


# --------------------------------------------------------------------------
# Upsert
# --------------------------------------------------------------------------

def _first_frame(stack: list[str] | None) -> Optional[str]:
    if not stack:
        return None
    return stack[0].strip() if isinstance(stack[0], str) else None


def _basename(path: str | None) -> Optional[str]:
    if not path:
        return None
    # Handle both Windows and POSIX separators since findings.json carries Windows paths
    for sep in ("\\", "/"):
        if sep in path:
            return path.rsplit(sep, 1)[-1]
    return path


def upsert_findings(conn: sqlite3.Connection, findings: dict[str, Any]) -> str:
    """Insert or replace a row from a `findings.json` dict.

    Returns the bundle_id.
    """
    bundle  = findings.get("bundle", {}) or {}
    product = findings.get("product", {}) or {}
    runtime = findings.get("runtime", {}) or {}
    crash   = findings.get("crash", {}) or {}
    handles = runtime.get("handles", {}) or {}
    hardware = runtime.get("hardware", {}) or {}

    bundle_id = bundle.get("id") or ""
    if not bundle_id:
        raise ValueError("findings.bundle.id is required for upsert")

    row = {
        "bundle_id":                bundle_id,
        "input_path":               bundle.get("input_path"),
        "crash_time_utc":           bundle.get("crash_time_utc"),
        "ingested_at_utc":          datetime.now(timezone.utc).isoformat(),
        "product_name":             product.get("name"),
        "product_version_label":    product.get("version_label"),
        "product_build":            product.get("build"),
        "product_registry_version": product.get("registry_version"),
        "locale":                   product.get("locale"),
        "clr_version":              runtime.get("clr_version"),
        "dotnet_runtime_installed": runtime.get("dotnet_runtime_installed"),
        "exception_code":           crash.get("exception_code"),
        "exception_type":           crash.get("exception_type"),
        "exception_message":        crash.get("exception_message"),
        "crash_address":            crash.get("crash_address"),
        "crash_module_native":      crash.get("crash_module_native"),
        "top_managed_frame":        _first_frame(crash.get("managed_stack")),
        "managed_stack_depth":      len(crash.get("managed_stack") or []),
        "faulting_module_path":     crash.get("faulting_module_path"),
        "faulting_module_name":     _basename(crash.get("faulting_module_path")),
        "last_command":             runtime.get("last_command"),
        "last_request":             runtime.get("last_request"),
        "active_document":          runtime.get("active_document"),
        "session_length_s":         runtime.get("session_length_s"),
        "session_start_count":      runtime.get("session_start_count"),
        "session_clean_close_count": runtime.get("session_clean_close_count"),
        "crashes_counter":          runtime.get("crashes_counter"),
        "gdi_at_crash":             handles.get("gdi_at_crash"),
        "user_at_crash":            handles.get("user_at_crash"),
        "gdi_peak":                 handles.get("gdi_peak"),
        "user_peak":                handles.get("user_peak"),
        "gpu":                      hardware.get("gpu"),
        "system_model":             hardware.get("system_model"),
        "findings_json":            json.dumps(findings, default=str),
    }

    cols = ", ".join(row.keys())
    placeholders = ", ".join(f":{k}" for k in row.keys())
    updates = ", ".join(f"{k}=excluded.{k}" for k in row.keys() if k != "bundle_id")
    sql = (
        f"INSERT INTO bundles ({cols}) VALUES ({placeholders}) "
        f"ON CONFLICT(bundle_id) DO UPDATE SET {updates}"
    )
    with conn:
        conn.execute(sql, row)
    return bundle_id


# --------------------------------------------------------------------------
# Read helpers (used by the dashboard skill)
# --------------------------------------------------------------------------

def total_bundles(conn: sqlite3.Connection) -> int:
    return conn.execute("SELECT COUNT(*) FROM bundles").fetchone()[0]


def top_exception_types(conn: sqlite3.Connection, limit: int = 10) -> list[dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT COALESCE(exception_type, '(unknown)') AS exception_type,
               COUNT(*) AS count
          FROM bundles
         GROUP BY exception_type
         ORDER BY count DESC, exception_type ASC
         LIMIT ?
        """,
        (limit,),
    ).fetchall()
    return [dict(r) for r in rows]


def top_faulting_modules(conn: sqlite3.Connection, limit: int = 10) -> list[dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT COALESCE(faulting_module_name, '(unknown)') AS faulting_module_name,
               COUNT(*) AS count,
               MAX(faulting_module_path) AS example_path
          FROM bundles
         GROUP BY faulting_module_name
         ORDER BY count DESC, faulting_module_name ASC
         LIMIT ?
        """,
        (limit,),
    ).fetchall()
    return [dict(r) for r in rows]


def version_breakdown(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT COALESCE(product_version_label, '(unknown)') AS version_label,
               COALESCE(product_build, '')                  AS build,
               COUNT(*) AS count
          FROM bundles
         GROUP BY version_label, build
         ORDER BY count DESC, version_label ASC
        """
    ).fetchall()
    return [dict(r) for r in rows]


def list_bundles(conn: sqlite3.Connection,
                 limit: int = 200,
                 offset: int = 0) -> list[dict[str, Any]]:
    """Lightweight projection for the dashboard's 'all bundles' table."""
    rows = conn.execute(
        """
        SELECT bundle_id, crash_time_utc, ingested_at_utc,
               product_version_label, exception_type,
               faulting_module_name, top_managed_frame,
               crashes_counter, gdi_at_crash, user_at_crash,
               active_document
          FROM bundles
         ORDER BY COALESCE(crash_time_utc, ingested_at_utc) DESC
         LIMIT ? OFFSET ?
        """,
        (limit, offset),
    ).fetchall()
    return [dict(r) for r in rows]


# --------------------------------------------------------------------------
# CLI (small, mostly for debugging)
# --------------------------------------------------------------------------

if __name__ == "__main__":
    import argparse, pprint
    ap = argparse.ArgumentParser(description="Inspect / interact with crashes.db")
    ap.add_argument("--db", required=True, type=Path)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("count")
    sub.add_parser("top-exceptions")
    sub.add_parser("top-modules")
    sub.add_parser("versions")
    sub.add_parser("list")
    ingest = sub.add_parser("ingest")
    ingest.add_argument("--findings", required=True, type=Path,
                        help="Path to a findings.json from analyze_bundle.py")
    args = ap.parse_args()

    conn = open_store(args.db)
    if args.cmd == "count":
        print(total_bundles(conn))
    elif args.cmd == "top-exceptions":
        pprint.pp(top_exception_types(conn))
    elif args.cmd == "top-modules":
        pprint.pp(top_faulting_modules(conn))
    elif args.cmd == "versions":
        pprint.pp(version_breakdown(conn))
    elif args.cmd == "list":
        pprint.pp(list_bundles(conn))
    elif args.cmd == "ingest":
        data = json.loads(args.findings.read_text())
        bid = upsert_findings(conn, data)
        print(f"upserted bundle_id={bid}")
