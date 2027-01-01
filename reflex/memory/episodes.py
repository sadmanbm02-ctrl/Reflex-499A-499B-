"""
Episode log: one row per request with the timing of every stage.

This is the data behind the "honest measurement" objective: success,
end-to-end latency with a match / plan / perceive / act / verify / network
breakdown, model calls, tokens and cost (proposal Section 6.3). The CLI's
``reflex history`` command and the benchmark harness both read it.
"""

from __future__ import annotations

import json
from typing import Any

from reflex.core.schemas import EpisodeResult
from reflex.memory.db import Database, dumps


class EpisodeLog:
    def __init__(self, db: Database):
        self.db = db

    def start(self, request: str, os_name: str) -> int:
        """Create the episode row first, so undo-journal entries can point at it."""
        cur = self.db.execute("INSERT INTO episodes (request, os) VALUES (?, ?)",
                              (request, os_name))
        return int(cur.lastrowid)

    def finish(self, episode_id: int, result: EpisodeResult) -> None:
        """Write the final numbers and every step of an episode."""
        self.db.execute(
            """UPDATE episodes SET rung_final=?, status=?, success=?, total_ms=?, stage_ms=?,
               model_calls=?, tokens_in=?, tokens_out=?, cost_usd=?, skill_used=?, message=?
               WHERE id=?""",
            (result.rung, result.status, int(result.success), result.total_ms,
             dumps(result.stage_ms), result.model_calls, result.tokens_in, result.tokens_out,
             result.cost_usd, result.skill_used, result.message, episode_id),
        )
        for rec in result.steps:
            self.db.execute(
                """INSERT INTO steps (episode_id, step_id, tool, args, rung, risk, stage_ms,
                   ok, verified, message) VALUES (?,?,?,?,?,?,?,?,?,?)""",
                (episode_id, rec.step_id, rec.tool, dumps(rec.args), rec.rung, rec.risk.value,
                 dumps(rec.stage_ms), int(rec.ok), int(rec.verified), rec.message),
            )

    def recent(self, limit: int = 10) -> list[dict[str, Any]]:
        rows = self.db.query("SELECT * FROM episodes ORDER BY id DESC LIMIT ?", (limit,))
        for r in rows:
            r["stage_ms"] = json.loads(r["stage_ms"]) if r["stage_ms"] else {}
        return rows

    def steps_of(self, episode_id: int) -> list[dict[str, Any]]:
        return self.db.query("SELECT * FROM steps WHERE episode_id=?", (episode_id,))

    def total_cost_usd(self) -> float:
        """Total hosted-model spend so far (used by the budget cap)."""
        row = self.db.query("SELECT COALESCE(SUM(cost_usd), 0) AS c FROM episodes")
        return float(row[0]["c"])

    def requests(self, limit: int = 500) -> list[dict[str, Any]]:
        """Successful requests in time order (input for Habit Radar)."""
        return self.db.query(
            "SELECT id, request, started_at FROM episodes WHERE success=1 "
            "AND id NOT IN (SELECT episode_id FROM rule_runs) "
            "ORDER BY id DESC LIMIT ?", (limit,))
