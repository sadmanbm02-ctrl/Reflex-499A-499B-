"""
Habit Radar (stretch goal, Section 4.7).

"Reads the episode log for command sequences the user repeats ... and
suggests turning them into a named skill or a scheduled routine. It uses
simple frequent-sequence counting, with no model training, and never
schedules anything without explicit approval."

v1 counts repeated single requests and repeated pairs of consecutive
requests. ``reflex habits`` prints the suggestions; nothing is automated.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

from reflex.memory.skills import normalize_request


@dataclass
class Habit:
    requests: tuple[str, ...]
    count: int


def find_habits(episodes: list[dict], min_count: int = 3) -> list[Habit]:
    """``episodes`` are rows from EpisodeLog.requests() (newest first)."""
    seq = [normalize_request(e["request"]).lower() for e in reversed(episodes)
           if not e["request"].lower().startswith("undo")]
    singles = Counter((r,) for r in seq)
    pairs = Counter(zip(seq, seq[1:], strict=False))
    habits = [Habit(k, v) for k, v in pairs.items() if v >= min_count and k[0] != k[1]]
    habits += [Habit(k, v) for k, v in singles.items() if v >= min_count]
    return sorted(habits, key=lambda h: (-len(h.requests), -h.count))
