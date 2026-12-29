"""
Reflex Compiler v1 - turns a verified run into a skill that replays with zero
model calls (proposal Section 4.5, contribution C2).

It runs in the background after the user already has the result, so it never
adds to task latency. Four steps:

1. **Generalize.** Values in the plan that came from the request become named
   slots. Example: for "Make a folder called CSE499 on the Desktop and move
   every PDF from Downloads into it", ``CSE499`` becomes ``{folder}``,
   ``PDF`` becomes ``{ext}`` (used as ``*.{ext|lower}``) and the folder words
   become ``{location}`` / ``{location_2}``. A rule check confirms every slot
   appears in the original request: the generalized trigger must match the
   original request AND re-render exactly the original plan.
   (The proposal also allows a short model call to propose slot names; v1 does
   this with rules, so compiling costs nothing.)
2. **Record conditions.** Pre-conditions (folders the plan reads from must
   exist) are stored with the skill; post-conditions are each tool's verify().
3. **Index.** The trigger template is stored for R0 matching.
4. **Track.** ``SkillStore.record_run`` updates runs, failures and median time
   after every replay.

Only verified successes are compiled (design principle 3).
"""

from __future__ import annotations

import json
import re
from typing import Any

from reflex.core.schemas import Plan, StepRecord
from reflex.core.validate import INNER_RE, REF_RE, use_results
from reflex.memory.skills import (
    FILTERS,
    Skill,
    SkillStore,
    normalize_request,
    render,
    trigger_regex,
)
from reflex.tools.registry import REGISTRY

KNOWN_LOCATIONS = {"desktop", "downloads", "documents", "pictures", "music", "videos"}

# Words that never become slots (they describe the action, not the data).
STOPWORDS = {
    "a", "an", "the", "my", "to", "in", "on", "of", "and", "or", "for", "from", "into", "it",
    "all", "every", "files", "file", "folder", "folders", "me", "please", "with", "set", "turn",
    "make", "create", "move", "copy", "open", "close", "called", "named", "new", "show", "read",
    "what", "is", "using", "mode", "dark", "light", "volume", "brightness", "then", "this",
    "that", "there", "up", "off", "by", "type", "zip", "search", "web", "at", "be",
    "split", "train", "download",
}

# Arguments that hold paths, and which slot name fits them.
PATH_KEYS = {"path", "dest", "root", "sources", "paths", "folder", "archive"}

# Steps whose input must exist before a replay may start.
READ_PATH_ARGS = {"files.find": "root", "files.read_text": "path", "files.open": "path",
                  "files.organize_by_type": "folder", "files.rename": "path",
                  "data.info": "path", "data.split": "path", "data.train": "path",
                  "data.predict": "path"}

# A token is a word, number or file name ("CSE499", "30", "notes.txt").
TOKEN_RE = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9_\-.]*[A-Za-z0-9])?")


def _word_re(token: str) -> re.Pattern:
    """Match ``token`` as a whole word (case-insensitive)."""
    return re.compile(r"(?<![A-Za-z0-9])" + re.escape(token) + r"(?![A-Za-z0-9])", re.IGNORECASE)


def _filter_for(token: str, found: str) -> str | None:
    """How the request's spelling maps to the plan's spelling ("PDF" -> "pdf" = lower)."""
    if found == token:
        return ""
    for name, fn in (("lower", str.lower), ("upper", str.upper), ("cap", str.capitalize),
                     ("snake", FILTERS["snake"])):
        if found == fn(token):
            return "|" + name
    return None


class _Generalizer:
    """Replaces request values inside plan arguments with {slot} placeholders."""

    def __init__(self, request: str):
        self.request = request.rstrip(" .!?")
        self.tokens = []
        for tok in TOKEN_RE.findall(request):
            if tok.lower() not in STOPWORDS and tok not in self.tokens:
                if len(tok) > 1 or tok.isdigit():
                    self.tokens.append(tok)
        self.tokens.sort(key=len, reverse=True)  # longest first ("CSE499" before "499")
        self.slot_of: dict[str, str] = {}  # token -> slot name
        self.types: dict[str, str] = {}  # slot name -> "int" | "dotted" | "word"

    def _slot(self, token: str, key: str, tool: str, kind: str) -> str:
        if token in self.slot_of:
            return self.slot_of[token]
        if token.lower() in KNOWN_LOCATIONS:
            base = "location"
        elif key == "pattern":
            base = "ext"
        elif key in PATH_KEYS:
            base = "folder" if tool == "files.make_dir" else "name"
        else:
            base = key
        name, i = base, 2
        while name in self.types:
            name, i = f"{base}_{i}", i + 1
        self.slot_of[token] = name
        self.types[name] = kind
        return name

    def value(self, value: Any, key: str, tool: str) -> Any:
        if isinstance(value, bool):
            return value
        if isinstance(value, int):
            for tok in self.tokens:
                if tok.isdigit() and int(tok) == value:
                    return "{" + self._slot(tok, key, tool, "int") + "}"
            return value
        if isinstance(value, str):
            if REF_RE.match(value):  # references stay as they are
                return value
            # Free text said word for word ("... saying finish the report",
            # "copy the text See you at 5 to the clipboard") becomes ONE text slot, so a new
            # message with a different number of words still matches.
            phrase = value.strip()
            if (" " in phrase and f" {phrase} " in f"{self.request} "
                    and key not in PATH_KEYS):
                return "{" + self._slot(phrase, key, tool, "str") + "}"
            marks: dict[str, str] = {}

            def hold(found: re.Match) -> str:  # a reference is not made of request words
                mark = f"\x00{len(marks)}\x00"
                marks[mark] = found[0]
                return mark

            out = INNER_RE.sub(hold, value)
            for tok in self.tokens:
                if tok.isdigit():
                    continue  # numbers inside strings are too ambiguous to generalize
                rx = _word_re(tok)
                m = rx.search(out)
                if not m:  # "credit-g" can be "split_credit_g" in a file name
                    rx = _word_re(FILTERS["snake"](tok))
                    m = rx.search(out)
                if not m:
                    continue
                flt = _filter_for(tok, m.group(0))
                if flt is None:
                    continue
                mark = f"\x00{len(marks)}\x00"  # temporary marker so later tokens can't match it
                kind = "dotted" if "." in tok else "word"
                marks[mark] = "{" + self._slot(tok, key, tool, kind) + flt + "}"
                out = rx.sub(mark, out)
            for mark, text in marks.items():
                out = out.replace(mark, text)
            return out
        if isinstance(value, list):
            return [self.value(v, key, tool) for v in value]
        if isinstance(value, dict):
            return {k: self.value(v, k, tool) for k, v in value.items()}
        return value

    def trigger(self, request: str) -> str:
        out = request
        marks: dict[str, str] = {}
        for tok, slot in sorted(self.slot_of.items(), key=lambda kv: len(kv[0]), reverse=True):
            mark = f"\x00{len(marks)}\x00"
            marks[mark] = "{" + slot + "}"
            out = re.sub(r"(?<![A-Za-z0-9])" + re.escape(tok) + r"(?![A-Za-z0-9])", mark, out,
                         count=1)
        for mark, text in marks.items():
            out = out.replace(mark, text)
        return out


def compile_run(request: str, plan: Plan, records: list[StepRecord], store: SkillStore
                ) -> Skill | None:
    """Compile one verified R1 run into a candidate skill. Returns it, or None."""
    if plan.rung != "R1" or not plan.steps:
        return None
    if not records or not all(r.ok and r.verified for r in records):
        return None  # learn only from verified success
    request = normalize_request(request)
    original_steps = [s.model_dump() for s in plan.steps]

    # 1) Generalize
    gen = _Generalizer(request)
    steps = [{**s, "args": gen.value(s["args"], "", s["tool"])} for s in original_steps]
    trigger = gen.trigger(request)
    slots = dict(gen.types)

    # Rule check: the template must match the original request and give back the same plan.
    m = trigger_regex(trigger, slots).match(request)
    ok = bool(m) and set(m.groupdict()) == set(slots)
    if ok:
        values = {k: (int(v) if slots[k] == "int" else v) for k, v in m.groupdict().items()}
        ok = render(steps, values) == original_steps and not _fixed_numbers(steps, trigger)
    if not ok:
        # Fall back to an exact-replay skill without slots (still zero model calls).
        steps, trigger, slots = original_steps, request, {}

    # 2) Record pre-conditions: folders/files the plan reads must exist before a replay.
    created = {s["args"].get("path") for s in steps if s["tool"] == "files.make_dir"}
    preconditions = []
    for s in steps:
        key = READ_PATH_ARGS.get(s["tool"])
        value = s["args"].get(key) if key else None
        if isinstance(value, str) and not INNER_RE.search(value) and value not in created:
            preconditions.append({"type": "path_exists", "path": value})

    # 3) Index: reuse / replace an existing skill with the same trigger
    existing = store.find_by_trigger(trigger)
    if existing is not None and existing.state != "demoted":
        # Same task, but this run may show that a slot needs a wider shape
        # ("Close the calculator" learned a one-word {name}; "Close the text
        # editor" needs several words). Widen the slot and keep everything else.
        widened = _widen(existing.slots, slots) if existing.steps == steps else None
        if widened and widened != existing.slots:
            existing.slots = widened
            return store.save(existing)
        return None  # already known
    os_tags = sorted(set.intersection(*(set(REGISTRY[s["tool"]].os) for s in steps)))
    name = existing.name if existing else _unique_name(store, steps)
    skill = Skill(name=name, triggers=[trigger], slots=slots, steps=steps, os_tags=os_tags,
                  state="candidate", preconditions=preconditions, source_request=request)
    return store.save(skill)


# A number of its own: not part of a name ("mp4", "$s1.text") or of a longer number.
_NUMBER_RE = re.compile(r"(?<![A-Za-z0-9.])\d+(?![A-Za-z0-9])")


def _fixed_numbers(value: Any, trigger: str) -> bool:
    """Does a text argument keep a number the trigger does not ask for? "Calculate 47 multiplied
    by 12" beside "work out {text}" would give the old answer to every new sum."""
    if isinstance(value, dict):
        return any(_fixed_numbers(v, trigger) for v in value.values())
    if isinstance(value, list):
        return any(_fixed_numbers(v, trigger) for v in value)
    return (isinstance(value, str)
            and not set(_NUMBER_RE.findall(value)) <= set(_NUMBER_RE.findall(trigger)))


def learned_wrong(skill: Skill, plan: Plan) -> bool:
    """Was it learned before a repair, so that ``plan``, its replay, would give an old sum, read
    an old file, use the name of an old dataset or take the verb "split" for a value? A skill
    learned now is never like that."""
    linked = plan.model_copy(deep=True)
    use_results(linked.steps)
    if linked != plan or bool(skill.slots) and _fixed_numbers(skill.steps, skill.triggers[0]):
        return True
    first = trigger_regex(skill.triggers[0], skill.slots).match(skill.source_request or "")
    steps = json.dumps(skill.steps).lower()
    return any(word.lower() in STOPWORDS
               or (name := FILTERS["snake"](word)) != word.lower() and name in steps
               for word in map(str, (first.groupdict() if first else {}).values())
               if TOKEN_RE.fullmatch(word))


# Slot shapes from narrow to wide: a wider shape accepts every value of a narrower one.
_WIDTH = {"int": 0, "dotted": 1, "word": 2, "str": 3}


def _widen(old: dict[str, str], new: dict[str, str]) -> dict[str, str] | None:
    """Merge slot shapes, keeping the wider one per slot. None if the slots differ."""
    if set(old) != set(new):
        return None
    merged = {}
    for key in old:
        pair = {old[key], new[key]}
        if pair == {"int", "dotted"}:
            merged[key] = "word"  # neither contains the other; "word" covers both
        else:
            merged[key] = max(pair, key=lambda kind: _WIDTH.get(kind, 3))
    return merged


def _unique_name(store: SkillStore, steps: list[dict]) -> str:
    """e.g. "make_dir_find_move" from the tools used; add _2, _3 if taken."""
    verbs: list[str] = []
    for s in steps:
        verb = s["tool"].split(".", 1)[1]
        if verb not in verbs:
            verbs.append(verb)
    base = "_".join(verbs[:4])
    name, i = base, 2
    while store.get(name) is not None:
        name, i = f"{base}_{i}", i + 1
    return name
