"""
SQLite storage (proposal Appendix A.3 "Data model").

One file (``~/.reflex/reflex.db``), no server. Tables:

    skills         learned and built-in skills (the R0 library)
    episodes       one row per user request, with timing, model calls and cost
    steps          one row per executed step, with per-stage timings
    undo_journal   the inverse of every change, so "undo that" can reverse a task
    forged_tools   tools written by Tool Forge (CSE499B)

The connection is shared between threads (the executor runs steps in
parallel and the compiler runs in the background), so every access goes
through ``Database.lock``.
"""

from __future__ import annotations

import json
import sqlite3
import threading
from pathlib import Path
from typing import Any

SCHEMA = """
CREATE TABLE IF NOT EXISTS skills (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    name            TEXT UNIQUE NOT NULL,
    triggers        TEXT NOT NULL,          -- JSON list of trigger templates
    embedding       BLOB,                   -- optional sentence-transformers vector
    slots           TEXT NOT NULL,          -- JSON {slot: type}
    steps           TEXT NOT NULL,          -- JSON list of templated steps
    preconditions   TEXT NOT NULL DEFAULT '[]',
    os_tags         TEXT NOT NULL,          -- JSON list, e.g. ["windows", "linux"]
    state           TEXT NOT NULL,          -- builtin / candidate / active / demoted
    runs            INTEGER NOT NULL DEFAULT 0,
    failures        INTEGER NOT NULL DEFAULT 0,
    consecutive_failures INTEGER NOT NULL DEFAULT 0,
    median_ms       REAL,
    durations       TEXT NOT NULL DEFAULT '[]',
    source_request  TEXT,
    created_at      TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS episodes (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    request     TEXT NOT NULL,
    os          TEXT NOT NULL,
    rung_final  TEXT,
    status      TEXT,
    success     INTEGER NOT NULL DEFAULT 0,
    total_ms    REAL,
    stage_ms    TEXT,                       -- JSON {plan, check, act, ...}: see StageTimer
    model_calls INTEGER NOT NULL DEFAULT 0,
    tokens_in   INTEGER NOT NULL DEFAULT 0,
    tokens_out  INTEGER NOT NULL DEFAULT 0,
    cost_usd    REAL NOT NULL DEFAULT 0,
    skill_used  TEXT,
    message     TEXT,
    started_at  TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS steps (
    episode_id  INTEGER NOT NULL,
    step_id     TEXT NOT NULL,
    tool        TEXT NOT NULL,
    args        TEXT NOT NULL,
    rung        TEXT NOT NULL,
    risk        TEXT NOT NULL,
    stage_ms    TEXT NOT NULL,
    ok          INTEGER NOT NULL,
    verified    INTEGER NOT NULL,
    message     TEXT
);

CREATE TABLE IF NOT EXISTS undo_journal (
    episode_id      INTEGER NOT NULL,
    seq             INTEGER NOT NULL,
    tool            TEXT NOT NULL,
    inverse_action  TEXT NOT NULL,           -- JSON passed to the tool's undo()
    applied_at      TEXT NOT NULL DEFAULT (datetime('now')),
    undone_at       TEXT
);

CREATE TABLE IF NOT EXISTS forged_tools (
    name             TEXT PRIMARY KEY,
    code             TEXT NOT NULL,
    risk             TEXT NOT NULL DEFAULT 'confirm',
    static_check     TEXT,
    dry_run_log      TEXT,
    approved_by_user INTEGER NOT NULL DEFAULT 0,
    verified_uses    INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS rules (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    text        TEXT NOT NULL,              -- the person's own words
    rule        TEXT NOT NULL,              -- JSON of reflex.rules.Rule
    state       TEXT NOT NULL DEFAULT 'on', -- on / paused / removed
    created_at  TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS rule_files (     -- what a rule has had, so that nothing runs twice
    rule_id     INTEGER NOT NULL,
    name        TEXT NOT NULL,
    size        INTEGER NOT NULL,
    mtime       INTEGER NOT NULL,
    at          REAL NOT NULL,              -- when it ran; 0: the file was there before
    PRIMARY KEY (rule_id, name)
);

CREATE TABLE IF NOT EXISTS rule_next (      -- rules by time or battery (reflex/moments.py)
    rule_id     INTEGER PRIMARY KEY,
    at          REAL NOT NULL               -- the next time; battery: 1 after it ran, else 0
);

CREATE TABLE IF NOT EXISTS rule_runs (      -- episodes that no person asked for
    episode_id  INTEGER PRIMARY KEY,
    rule_id     INTEGER NOT NULL
);
"""


class Database:
    """Thin wrapper around one SQLite connection."""

    def __init__(self, path: Path | str):
        self.path = Path(path)
        if str(path) != ":memory:":
            self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(path), check_same_thread=False)
        self.conn.row_factory = sqlite3.Row  # rows behave like dicts
        self.lock = threading.RLock()
        with self.lock:
            if str(path) != ":memory:":
                # Write-ahead logging: a commit appends to a log instead of
                # syncing the whole database file to disk. Each request makes
                # several small commits (episode, steps, undo journal), and in
                # the default mode every one of them waited for a disk sync.
                # Committed data still survives a crash of Reflex itself.
                self.conn.execute("PRAGMA journal_mode=WAL")
                self.conn.execute("PRAGMA synchronous=NORMAL")
            self.conn.executescript(SCHEMA)
            self.conn.commit()

    def execute(self, sql: str, params: tuple | list = ()) -> sqlite3.Cursor:
        """Run one statement and commit it."""
        with self.lock:
            cur = self.conn.execute(sql, params)
            self.conn.commit()
            return cur

    def query(self, sql: str, params: tuple | list = ()) -> list[dict[str, Any]]:
        """Run a SELECT and return a list of plain dicts."""
        with self.lock:
            return [dict(r) for r in self.conn.execute(sql, params).fetchall()]

    def close(self) -> None:
        with self.lock:
            self.conn.close()


def dumps(value: Any) -> str:
    """JSON-encode for storage (keeps non-ASCII text readable)."""
    return json.dumps(value, ensure_ascii=False, default=str)
