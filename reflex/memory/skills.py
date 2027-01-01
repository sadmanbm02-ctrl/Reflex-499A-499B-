"""
Skill library - the memory behind rung R0 (proposal Sections 4.3 and 4.5).

A *skill* is an executable program, not a prompt:

    name:          move_files_by_type
    triggers:      ["make a folder called {folder} on the {location} and move every {ext} ..."]
    slots:         {"folder": "str", "location": "str", "ext": "str"}
    steps:         templated tool calls, e.g. files.find(root="~/{location_2}",
                   pattern="*.{ext|lower}")
    preconditions: e.g. the folder to search must exist
    state:         builtin / candidate / active / demoted

Matching a new request (rung R0, no model call):

1. **Template match** - every trigger is turned into a regular expression with
   one named group per slot. If the request matches, the slots are filled
   directly from the text. Confidence = 1.0.
2. **Similarity match** (built-ins, and learned skills without arguments) - otherwise
   the request is compared with every
   trigger (fuzzy string similarity, or sentence-transformers embeddings when
   ``matcher = "embeddings"``). A match above ``skill_match_threshold`` (0.82)
   is used only if the skill needs no slots; otherwise a slot would be
   missing, so we escalate to R1 (Table 4: "a slot is missing").

Lifecycle (Figure 4): verified run -> candidate -> active (after one more
verified success, or when the user pins it) -> demoted after
``demotion_failures`` (2) failed replays in a row. A demoted skill is skipped,
the task goes back to R1 and is recompiled.
"""

from __future__ import annotations

import difflib
import functools
import json
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from reflex.core.schemas import Plan, Step
from reflex.core.validate import READ_ONLY
from reflex.memory.db import Database, dumps

# --------------------------------------------------------------------------- #
# Templates: "{slot}" and "{slot|lower}" inside trigger phrases and step args
# --------------------------------------------------------------------------- #
# Optional filters keep the original spelling: {ext|lower} -> "pdf", {location|cap} -> "Desktop"
SLOT_RE = re.compile(r"\{([a-z][a-z0-9_]*)(?:\|(lower|upper|cap|snake))?\}")
FILTERS = {"lower": str.lower, "upper": str.upper, "cap": str.capitalize,
           "snake": lambda name: re.sub(r"[-.]", "_", name).lower()}  # credit-g -> credit_g


# Said to Reflex and not about the task: "hey reflex, could you please ...", "..., thanks". Only
# at the two ends, and "thanks" only after a comma: a note can end in "thank you".
_POLITE = re.compile(
    r"^(?:(?:(?:hey|hi|hello|ok|okay)[, ]+)?reflex\b[,.!:]* |(?:please|kindly|just)[, ]+|"
    r"(?:can|could|would|will) you,? )+(?=\S)|"
    r"(?:,? (?:please|pls)|, ?(?:thanks|thank you)(?: (?:so|very) much| a lot)?)+$", re.IGNORECASE)


@functools.lru_cache(maxsize=4096)
def normalize_request(text: str) -> str:
    """Collapse whitespace, drop polite words and trailing punctuation so matching is robust.
    Requests and triggers both go through here: what was learned politely also fits without."""
    text = re.sub(r"\s+", " ", text.strip()).rstrip(".!? ")
    return _POLITE.sub("", text).rstrip(".!?, ") or text


def render(value: Any, slots: dict[str, Any]) -> Any:
    """Fill ``{slot}`` placeholders inside strings, lists and dicts.

    A string that is exactly ``"{level}"`` becomes the raw slot value, so an
    integer slot stays an integer (``{"level": "{level}"}`` -> ``{"level": 30}``).
    """
    if isinstance(value, str):
        whole = SLOT_RE.fullmatch(value)
        if whole and not whole.group(2):
            return slots[whole.group(1)]

        def sub(m: re.Match) -> str:
            v = str(slots[m.group(1)])
            return FILTERS[m.group(2)](v) if m.group(2) else v

        return SLOT_RE.sub(sub, value)
    if isinstance(value, list):
        return [render(v, slots) for v in value]
    if isinstance(value, dict):
        return {k: render(v, slots) for k, v in value.items()}
    return value


# What text a slot may match, by slot type. Learned slots remember the *shape*
# of the value they came from ("known" is never read from the text: reflex/everyday.py
# fills it after a check), so a skill learned from "open github.com" cannot
# swallow "open calculator" ("dotted" needs a dot), and a one-word folder name
# cannot swallow a whole sentence ("word" has no spaces).
SLOT_SHAPES = {
    "int": r"\d+",
    "dotted": r"[^\s.]+(?:\.[^\s.]+)+",
    "word": r"\S+",
    "str": r".+?",
}


def _values(trigger: str, slot_types: dict[str, str], text: str) -> dict[str, str] | None:
    """The slot values if the text is worded like this trigger."""
    if "known" in slot_types.values():
        return None
    if "{" not in trigger:  # most of them: no pattern to compile at every start
        return {} if normalize_request(trigger).lower() == text.lower() else None
    m = trigger_regex(trigger, slot_types).match(text)
    return m.groupdict() if m else None


def trigger_regex(trigger: str, slot_types: dict[str, str]) -> re.Pattern:
    """Turn 'set the volume to {level}%' into ^set the volume to (?P<level>\\d+)%$"""
    # Compiled patterns are cached: R0 matching runs on every request and the
    # triggers rarely change.
    return _trigger_regex(trigger, tuple(sorted(slot_types.items())))


@functools.lru_cache(maxsize=4096)
def _trigger_regex(trigger: str, slot_items: tuple[tuple[str, str], ...]) -> re.Pattern:
    slot_types = dict(slot_items)
    pattern = ""
    pos = 0
    text = normalize_request(trigger)
    for m in SLOT_RE.finditer(text):
        pattern += re.escape(text[pos:m.start()])
        name = m.group(1)
        pattern += rf"(?P<{name}>{SLOT_SHAPES.get(slot_types.get(name, 'str'), '.+?')})"
        pos = m.end()
    pattern += re.escape(text[pos:])
    # Allow flexible whitespace between words.
    pattern = pattern.replace(r"\ ", r"\s+")
    return re.compile("^" + pattern + "$", re.IGNORECASE)


@functools.cache  # once: a failed import inside the matching loop would be slow
def _rapidfuzz():
    """Loaded only when a request is not worded exactly like a learned one (16 ms)."""
    try:
        from rapidfuzz import fuzz
    except ImportError:  # pragma: no cover
        return None
    return fuzz


def similarity(a: str, b: str) -> float:
    """Fuzzy similarity in [0, 1] (RapidFuzz token-sort ratio).

    RapidFuzz is a core dependency, so every machine scores requests the same
    way. It is written in C++ and is far faster than difflib, which matters
    because R0 compares the request with every stored trigger.
    """
    a, b = normalize_request(a).lower(), normalize_request(b).lower()
    if fuzz := _rapidfuzz():
        return fuzz.token_sort_ratio(a, b) / 100.0
    # Fallback only for an installation without RapidFuzz (should not happen).
    return difflib.SequenceMatcher(None, " ".join(sorted(a.split())),
                                   " ".join(sorted(b.split()))).ratio()


# words that do not change what a question is about
_SMALL = set("a an the my me is are do i it of on in show tell give now right currently".split())


def _same_words(a: str, b: str) -> bool:
    """The same words, give or take a typing mistake and small words? "What is using my fan" is as
    similar to "what is using my ram" as "what is usng my ram" is, and "what is the volume of a
    sphere" is not about the sound."""
    first, second = ([w for w in t.lower().split() if w not in _SMALL] for t in (a, b))
    return all(word in others or len(word) > 3
               and bool(difflib.get_close_matches(word, others, 1, 0.8))
               for words, others in ((first, second), (second, first)) for word in words)


class EmbeddingMatcher:
    """Optional semantic matcher using sentence-transformers (all-MiniLM-L6-v2).

    Loaded lazily and only when ``matcher = "embeddings"`` in reflex.toml,
    because the model download is large. Runs on the CPU in milliseconds.
    """

    _model = None

    @classmethod
    def available(cls) -> bool:
        try:
            import sentence_transformers  # noqa: F401  type: ignore

            return True
        except ImportError:
            return False

    @classmethod
    def score(cls, a: str, b: str) -> float:
        from sentence_transformers import SentenceTransformer, util  # type: ignore

        if cls._model is None:
            cls._model = SentenceTransformer("all-MiniLM-L6-v2")
        emb = cls._model.encode([a, b], convert_to_tensor=True)
        return float(util.cos_sim(emb[0], emb[1]))


# --------------------------------------------------------------------------- #
# Skill objects
# --------------------------------------------------------------------------- #
@dataclass
class Skill:
    name: str
    triggers: list[str]
    slots: dict[str, str]  # slot name -> "int" | "dotted" | "word" | "str"
    steps: list[dict[str, Any]]  # templated Step dicts
    os_tags: list[str]
    state: str = "candidate"
    preconditions: list[dict[str, Any]] = field(default_factory=list)
    id: int | None = None
    runs: int = 0
    failures: int = 0
    consecutive_failures: int = 0
    median_ms: float | None = None
    durations: list[float] = field(default_factory=list)
    source_request: str | None = None

    def to_plan(self, values: dict[str, Any]) -> Plan:
        """Instantiate the skill with concrete slot values -> a runnable R0 plan."""
        typed = {k: (int(v) if self.slots.get(k) == "int" else v) for k, v in values.items()}
        steps = [Step(**render(s, typed)) for s in self.steps]
        return Plan(plan_id=f"skill:{self.name}", steps=steps, rung="R0")

    @classmethod
    def from_row(cls, row: dict[str, Any]) -> Skill:
        return cls(
            id=row["id"], name=row["name"], triggers=json.loads(row["triggers"]),
            slots=json.loads(row["slots"]), steps=json.loads(row["steps"]),
            preconditions=json.loads(row["preconditions"]), os_tags=json.loads(row["os_tags"]),
            state=row["state"], runs=row["runs"], failures=row["failures"],
            consecutive_failures=row["consecutive_failures"], median_ms=row["median_ms"],
            durations=json.loads(row["durations"]), source_request=row["source_request"],
        )


@dataclass
class SkillMatch:
    skill: Skill
    values: dict[str, Any]
    score: float
    how: str  # "template" or "similarity"


# --------------------------------------------------------------------------- #
# The store
# --------------------------------------------------------------------------- #
class SkillStore:
    def __init__(self, db: Database, threshold: float = 0.82, matcher: str = "lexical"):
        self.db = db
        self.threshold = threshold
        self.matcher = matcher

    # ---- CRUD -------------------------------------------------------------
    def save(self, skill: Skill) -> Skill:
        """Insert a new skill, or replace the one with the same name."""
        values = (dumps(skill.triggers), dumps(skill.slots), dumps(skill.steps),
                  dumps(skill.preconditions), dumps(skill.os_tags), skill.state, skill.runs,
                  skill.failures, skill.consecutive_failures, skill.median_ms,
                  dumps(skill.durations), skill.source_request)
        existing = self.get(skill.name)
        if existing:
            self.db.execute(
                """UPDATE skills SET triggers=?, slots=?, steps=?, preconditions=?, os_tags=?,
                   state=?, runs=?, failures=?, consecutive_failures=?, median_ms=?,
                   durations=?, source_request=? WHERE name=?""", (*values, skill.name))
            skill.id = existing.id
        else:
            cur = self.db.execute(
                """INSERT INTO skills (triggers, slots, steps, preconditions, os_tags, state,
                   runs, failures, consecutive_failures, median_ms, durations, source_request,
                   name) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""", (*values, skill.name))
            skill.id = int(cur.lastrowid)
        return skill

    def get(self, name: str) -> Skill | None:
        rows = self.db.query("SELECT * FROM skills WHERE name=?", (name,))
        return Skill.from_row(rows[0]) if rows else None

    def all(self) -> list[Skill]:
        return [Skill.from_row(r) for r in self.db.query("SELECT * FROM skills ORDER BY id")]

    def find_by_trigger(self, trigger: str) -> Skill | None:
        """A learned skill that already has exactly this trigger template."""
        key = normalize_request(trigger).lower()
        for skill in self.all():
            if any(normalize_request(t).lower() == key for t in skill.triggers):
                return skill
        return None

    def delete(self, name: str) -> bool:
        return self.db.execute("DELETE FROM skills WHERE name=?", (name,)).rowcount > 0

    def rename(self, old: str, new: str) -> bool:
        """Name a skill, e.g. "lab mode". The new name also becomes a trigger."""
        skill = self.get(old)
        if skill is None or self.get(new):
            return False
        if not skill.slots and new not in skill.triggers:
            skill.triggers.append(new)  # "call this lab mode" -> typing "lab mode" runs it
        self.db.execute("UPDATE skills SET name=?, triggers=? WHERE name=?",
                        (new, dumps(skill.triggers), old))
        return True

    def pin(self, name: str) -> bool:
        """User pin: promote straight to active (Figure 4)."""
        return self.db.execute("UPDATE skills SET state='active', consecutive_failures=0 "
                               "WHERE name=?", (name,)).rowcount > 0

    # ---- matching (rung R0) ----------------------------------------------------
    def match(self, request: str, os_name: str, allow_candidates: bool = True,
              everyday: Callable[[], SkillMatch | None] = lambda: None
              ) -> tuple[SkillMatch | None, str]:
        """Find the best skill for a request. ``everyday`` is asked when no trigger fits word for
        word, before anything that is only similar.

        Returns ``(match, reason)``; ``reason`` explains a miss (shown with -v).
        """
        allowed = {"builtin", "active"} | ({"candidate"} if allow_candidates else set())
        skills = [s for s in self.all() if s.state in allowed and os_name in s.os_tags]
        text = normalize_request(request)

        # 1) exact template match - fills the slots from the text
        for skill in skills:
            for trig in skill.triggers:
                if (values := _values(trig, skill.slots, text)) is not None:
                    return SkillMatch(skill, values, 1.0, "template"), "template match"
        if found := everyday():
            return found, "everyday sentence"

        # 2) similarity match - only usable when the skill has no slots
        best: tuple[float, Skill | None] = (0.0, None)
        use_embeddings = self.matcher == "embeddings" and EmbeddingMatcher.available()
        for skill in skills:
            # A learned skill with fixed values ("split 80/10/10", one dataset) must not
            # answer a request that differs in them, however similar the sentence looks.
            if skill.state != "builtin" and any(step["args"] for step in skill.steps):
                continue
            reads = all(step["tool"] in READ_ONLY for step in skill.steps)
            for trig in skill.triggers:
                plain = SLOT_RE.sub("", trig)
                # "don't lock the screen" scores 0.83 against "lock the screen", so a skill that
                # changes something needs the same words, in any order
                if not reads and similarity(text, plain) < 1:
                    continue
                score = (EmbeddingMatcher.score(text, plain) if use_embeddings
                         else similarity(text, plain))
                if score > best[0] and (score < self.threshold or use_embeddings
                                        or _same_words(text, plain)):
                    best = (score, skill)
        score, skill = best
        if skill is None or score < self.threshold:
            return None, f"no skill above threshold (best {score:.2f})"
        if skill.slots:
            return None, f"'{skill.name}' is similar ({score:.2f}) but a slot is missing"
        return SkillMatch(skill, {}, score, "similarity"), f"similar to '{skill.name}'"

    # ---- tracking (Reflex Compiler step 4: "Track") -----------------------------
    def record_run(self, skill: Skill, success: bool, ms: float, demotion_failures: int) -> str:
        """Update run count, failures and median time; promote or demote.

        Returns the new state.
        """
        skill.runs += 1
        if success:
            skill.consecutive_failures = 0
            skill.durations = (skill.durations + [round(ms, 1)])[-50:]
            ordered, n = sorted(skill.durations), len(skill.durations)
            skill.median_ms = (ordered[n // 2] + ordered[(n - 1) // 2]) / 2
            if skill.state == "candidate":
                skill.state = "active"  # second verified success -> active
        else:
            skill.failures += 1
            skill.consecutive_failures += 1
            if skill.state != "builtin" and skill.consecutive_failures >= demotion_failures:
                skill.state = "demoted"  # back to R1 next time, then recompiled
        if skill.triggers:  # none: put together for one sentence (everyday.py), nothing to keep
            self.save(skill)
        return skill.state
