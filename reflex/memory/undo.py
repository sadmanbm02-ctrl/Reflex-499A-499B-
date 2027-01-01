"""
Undo journal (proposal Section 4.8).

"Before any change, the executor records its inverse: the original path of a
moved file, the previous value of a setting, the trash location of a deleted
item. 'Undo' reverts the last task as one unit."

Each journal row stores the tool name and the ``inverse`` dict that the
tool returned. Undoing an episode calls ``tool.undo(inverse, ctx)`` for each
row, newest first, and stamps ``undone_at`` so a task is never undone twice.
"""

from __future__ import annotations

import json

from reflex.memory.db import Database, dumps


class UndoJournal:
    def __init__(self, db: Database):
        self.db = db

    def record(self, episode_id: int, seq: int, tool: str, inverse: dict) -> None:
        """Write the inverse of one change. Called right after the change is made."""
        self.db.execute(
            "INSERT INTO undo_journal (episode_id, seq, tool, inverse_action) VALUES (?,?,?,?)",
            (episode_id, seq, tool, dumps(inverse)),
        )

    def last_undoable_episode(self, rule: int | None = None) -> int | None:
        """The most recent episode that still has changes which were not undone: one that the
        person asked for ("undo" never means what a rule did meanwhile), or one of a rule."""
        of_rule = "SELECT episode_id FROM rule_runs" + (" WHERE rule_id=?" if rule else "")
        rows = self.db.query(
            "SELECT episode_id FROM undo_journal WHERE undone_at IS NULL AND episode_id "
            f"{'IN' if rule else 'NOT IN'} ({of_rule}) ORDER BY episode_id DESC LIMIT 1",
            (rule,) if rule else ())
        return rows[0]["episode_id"] if rows else None

    def entries(self, episode_id: int) -> list[dict]:
        rows = self.db.query(
            "SELECT rowid, * FROM undo_journal WHERE episode_id=? AND undone_at IS NULL "
            "ORDER BY rowid DESC", (episode_id,))  # seq restarts in every R2 round
        for r in rows:
            r["inverse_action"] = json.loads(r["inverse_action"])
        return rows

    def undo_episode(self, episode_id: int, ctx, registry, last: int | None = None) -> list[str]:
        """Reverse the changes of one episode, newest first (``last``: only that many of them).
        Returns log lines."""
        log: list[str] = []
        for entry in self.entries(episode_id)[:last]:
            tool = registry.get(entry["tool"])  # a tool the user added may be gone
            if tool is None or tool.undo is None:
                log.append(f"{entry['tool']}: cannot be undone")
                continue
            try:
                tool.undo(entry["inverse_action"], ctx)
                log.append(f"reversed {entry['tool']}")
            except Exception as exc:  # keep going: undo as much as possible
                log.append(f"{entry['tool']}: undo failed ({exc})")
                continue
            self.db.execute("UPDATE undo_journal SET undone_at=datetime('now') WHERE rowid=?",
                            (entry["rowid"],))
        return log
