"""
Rules: "whenever a PDF lands in Downloads, move it to Documents/PDFs".

One thing can start a rule, a new file in a folder, and the list of what it may do is closed:
move it, copy it, add it to a table, tell you, or two of these. The sentence is read by patterns,
not by a model, so the question before a rule is added says exactly what will happen each time.
Only a rule about receipts or a table waits for a model: that one reads. Rules work
while the window or ``reflex watch`` is open;
nothing stays behind in the background.
"""

from __future__ import annotations

import json
import os
import re
import sys
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

from reflex.core.schemas import EpisodeResult, Plan, Step
from reflex.core.unclear import KINDS
from reflex.llm.offline import LOCATIONS, location
from reflex.tools.files import CATEGORIES

LOOK_EVERY = 0.25  # seconds between two looks at the folders
QUIET = 0.5  # a file is complete when it stayed the same this long and nobody writes to it
AT_ONCE = 20  # files in one run, so that a typed request never waits long
READ_AT_ONCE = 4  # the same for papers, which take about two seconds each
AGAIN = 600  # seconds until a file is tried again that could not be read, at most TRIES times
TRIES = 3
MOST, MINUTES = 100, 10  # more files than this in that time: something is wrong, pause

ONLY = ('A rule starts when a new file lands in a folder, and it can move the file, copy it, '
        'add it to a table or tell you. For example: "whenever a PDF lands in Downloads, move it '
        'to Documents/PDFs".')
# what programs write while a file is not complete, and files that are nobody's documents
_UNFINISHED = (".crdownload", ".part", ".partial", ".tmp", ".download", ".opdownload")
_NOT_YOURS = {"desktop.ini", "thumbs.db"}

# ---------------------------------------------------------------------- #
# The sentence
# ---------------------------------------------------------------------- #
_WHEN = r"(?:when(?:ever)?|every ?time|each time|any ?time|as soon as)"
_KNOWN = "|".join(sorted((*LOCATIONS, "screenshots"), key=len, reverse=True))
_PLACE = (r"(?:(?:the |my )?(?:"
          rf"(?:{_KNOWN})(?: folder)?(?![\w\\/]| slash )"
          rf"|[\w&-]+(?: [\w&-]+)?? folder(?: (?:in|inside|of|on) (?:the |my )?(?:{_KNOWN})\b"
          r"(?: folder)?)?"
          r"|(?:~|[A-Za-z]:|[\w.&-]+)?(?:[\\/]| slash )[^\s,]+(?: slash [^\s,]+)*)"
          r'|"[^"]+")')
_NEW = r"(?:(?:an?|any|another|the|some|one|each|every) )?(?:(?:brand )?new )?"
_WHAT = r"(?P<kind>[\w.]+(?: [\w.]+){0,2}?(?: files?| documents?)?)"
_NAMED = (r"(?: (?:with|that has|containing) (?:the word )?(?P<name>\"[^\"]+\"|[\w-]+) in "
          r"(?:its|the) (?:file ?)?name)?")
_LANDS = (r"(?:lands?|arrives?|appears?|(?:shows?|turns?) up|comes?(?: in)?|goes|drops?"
          r"|(?:is|are|gets?) (?:downloaded|saved|added|put|placed|copied|moved|created|dropped)"
          r"|is|are)")
_IN = r"(?:in|into|to|inside|on)"
_EVENTS = (
    rf"{_NEW}{_WHAT}{_NAMED} {_LANDS}(?: {_IN})? (?P<folder>{_PLACE})",
    rf"there(?: is|'s| are) {_NEW}{_WHAT}{_NAMED} {_IN} (?P<folder>{_PLACE})",
    rf"i (?:download|save|get|receive) {_NEW}{_WHAT}{_NAMED}(?: {_IN} (?P<folder>{_PLACE}))?",
    rf"i (?:add|put|drop|place|copy|scan) {_NEW}{_WHAT}{_NAMED} {_IN} (?P<folder>{_PLACE})",
    rf"i (?:take|make) {_NEW}(?P<shot>screen ?shots?)",
    rf"{_NEW}(?P<shot>screen ?shots?) (?:is|are|gets?) (?:taken|made|saved)",
)
_IT = (r"(?:it|them|that|this|those|(?:the|that|this|those|each|every) (?:new )?"
       r"[\w.]+(?: files?)?)")
_PAPER = r"(?:receipt|invoice|bill|scan|paper|file|pdf|photo|picture|image|document)s?"
_ONE = (rf"(?:it|them|that|this|those|(?:the|that|this|those|each|every) (?:new )?{_PAPER}"
        r"(?: files?)?|an? (?:new )?(?:row|line|entry)(?: for (?:it|them|that))?)")
_ADD = r"(?:add|append|put|enter|log|record|write|save|list|collect)(?: down)?"
_TABLE = (r"(?:(?:the|my|an?|one) )?(?:"
          r"(?:(?:excel |csv )?(?:file|table|sheet|spread ?sheet|list) (?:called |named )?)?"
          r'(?P<file>"[^"]+\.(?:xlsx|csv)"|(?:[^\s"]+ slash )*(?:[\w&-]+ ){0,2}[^\s"]+\.'
          r"(?:xlsx|csv))|(?:(?P<named>(?!excel\b|csv\b|new\b)[\w&-]+) )?"
          r"(?:excel(?: file| table| sheet| list)?|table|spread ?sheet|sheet|list|csv file))"
          rf"(?: (?:in|inside|on) (?P<in>{_PLACE}))?")
# what a table holds of each paper if neither the sentence nor the table says it
_USUAL = {"receipt": ["shop", "date", "total"], "invoice": ["company", "date", "total"],
          "bill": ["company", "date", "total"]}
_ACTIONS = (
    ("add", rf"(?:{_ADD}(?: {_ONE}| the (?P<some>.+?))|(?:{_ADD}|copy|type|extract) (?:its|their) "
            rf"(?P<columns>.+?))(?: down)? {_IN} {_TABLE}"),
    ("copy", rf"(?:copy|back ?up) {_IT}(?: over)? {_IN} (?P<to>.+)"),
    ("copy", rf"(?:put|save|keep|make) (?:a|one) (?:copy|backup)(?: of {_IT})? {_IN} (?P<to>.+)"),
    ("move", rf"(?:move|put|send|sort|file|drop|place) {_IT}(?: over| away)? {_IN} (?P<to>.+)"),
    ("tell", r"(?:tell|notify|alert|inform|ping) me(?: about (?:it|them|that))?"
             r"|let me know(?: about (?:it|them|that))?"
             r"|(?:show|send|give) me a (?:message|notification|note)"),
)
# "every time I save a file it crashes" is a complaint, "..., delete it" is an order
_ORDERS = (r"(?:please |always |automatically )?(?:add|append|back ?up|close|compress|convert|copy|"
           r"collect|create|delete|download|e?mail|enter|extract|file|let|list|lock|log|make|"
           r"move|mute|notify|open|play|print|put|read|record|remind|remove|rename|resize|run|"
           r"save|scan|send|set|share|show|sort|"
           r"start|summari[sz]e|tell|trash|translate|turn|unzip|upload|write|zip)\b")
_MAYBE = re.compile(r"\b(?:when|every ?time|each time|any ?time|as soon as|rules?\b)", re.I)


@dataclass
class Rule:
    """What a sentence says: which new files, in which folder, and what to do with them."""

    kind: str  # the word for it: "PDF", "photo", "file"
    suffixes: list[str]  # none: every file
    folder: str
    do: list[list[str]]  # [["move", "~/Documents/PDFs"], ["tell", ""]]
    name: str = ""  # a word the file's name must hold
    columns: list[str] = field(default_factory=list)  # what the table gets to know of each paper

    @property
    def reads(self) -> bool:
        """ "a receipt": a model has to look at each picture and PDF."""
        return self.kind.split()[0] in _USUAL

    @property
    def slow(self) -> bool:
        return self.reads or "add" in dict(self.do)

    def when(self) -> str:
        named = f' with "{self.name}" in its name' if self.name else ""
        return f"whenever a new {self.kind}{named} lands in {self.folder}"

    def then(self) -> str:
        what_of = f"its {_listed(self.columns)}" if self.columns else "it"
        return " and ".join({"tell": "tell you", "add": f"add {what_of} to {to}"}.get(
            what, f"{what} it to {to}") for what, to in self.do)

    def did(self, files: list[Path]) -> str:
        """The same after a run, for the person who did not watch."""
        past = {"move": "moved", "copy": "copied", "add": "added"}
        done = [f"{past[what]} {{}} to {to}" for what, to in self._in_order()] or [
            f"new in {self.folder}: {{}}"]
        it = [names(files), "them" if len(files) > 1 else "it"]
        return " and ".join(text.replace("{}", it[i > 0], 1) for i, text in enumerate(done))

    def fits(self, name: str) -> bool:
        low = name.lower()
        return (not low.startswith((".", "~$")) and not low.endswith(_UNFINISHED)
                and low not in _NOT_YOURS and self.name.lower() in low
                and (not self.suffixes or os.path.splitext(low)[1] in self.suffixes))

    def _in_order(self) -> list[list[str]]:
        """The table comes last: its links lead to where the files are then."""
        return sorted((one for one in self.do if one[0] != "tell"), key=lambda d: d[0] == "add")

    def steps(self, files: list[Path]) -> list[Step]:
        """One step for each file and action, so that undo takes the files back together."""
        steps: list[Step] = []
        places = []
        for path in files:
            at, before = str(path), []
            for what, to in self._in_order():
                if what == "add":
                    continue
                step = Step(id=f"s{len(steps) + 1}", tool=f"files.{what}", after=before,
                            args={"sources": [at], "dest": to})
                if what == "move":  # what follows finds the file in its new place
                    at = f"${step.id}.paths.0"
                before = [step.id]
                steps.append(step)
            places.append(at)
        if table := dict(self.do).get("add"):
            steps.append(Step(id=f"s{len(steps) + 1}", tool="files.to_table",
                              after=[s.id for s in steps],
                              args={"papers": places, "columns": self.columns, "dest": table,
                                    "add": True}))
        if ["tell", ""] in self.do:
            steps.append(Step(id=f"s{len(steps) + 1}", tool="notify.send",
                              after=[s.id for s in steps],
                              args={"message": f"New in {self.folder}: {names(files)}"}))
        return steps


def _listed(words: list[str]) -> str:
    return " and ".join([", ".join(words[:-1]), words[-1]] if len(words) > 1 else words)


def names(files: list[Path], most: int = 3) -> str:
    more = f" and {len(files) - most} more" if len(files) > most else ""
    return ", ".join(p.name for p in files[:most]) + more


def order(request: str) -> Step | str | None:
    """The step for a request about rules, the reason why it cannot be done, or None."""
    if not _MAYBE.search(request):  # nearly every request: no pattern below is even compiled
        return None
    rule = about(request) or understand(request)
    return Step(id="s1", tool="rules.add", args={"text": request}) if isinstance(
        rule, Rule) else rule


def understand(request: str) -> Rule | str | None:
    """The rule a sentence describes, the reason why there is none, or None: not a rule."""
    text = " ".join(request.replace("\u2019", "'").replace("\u201c", '"').replace("\u201d", '"')
                    .split())
    text = re.sub(r"^(?:(?:please|from now on|(?:can|could) you|i want you to),? )+", "", text,
                  flags=re.I).rstrip(" .!?")
    text = re.sub(r" dot (?=(?:xlsx|csv)\b)", ".", text, flags=re.I)  # as it is spoken
    text = re.sub(r"\b(?:photo|picture|scan|image)s? of (?:an? |the |my )?"
                  r"(?=(?:receipt|invoice|bill)s?\b)", "", text, flags=re.I)
    for event in _EVENTS:
        if found := re.fullmatch(rf"{_WHEN} {event}(?:,? then|,)? (?P<do>.+)", text, re.I):
            break
        if found := re.fullmatch(rf"(?P<do>.+?),? {_WHEN} {event}", text, re.I):
            break
    if found is None or not re.match(_ORDERS, found["do"], re.I):
        other = re.match(rf"(?:whenever|every ?time|each time) .+?(?:, |,? then ){_ORDERS}", text,
                         re.I)
        return f"I cannot make that rule. {ONLY}" if other else None

    said = found.groupdict()
    if "shot" in said:  # the folder both systems save screenshots in
        said |= {"kind": "image", "folder": "screenshots"}
    if (kind := _files(said["kind"])) is None:
        return (f'I do not know what kind of file "{said["kind"]}" is. Say for example "a PDF", '
                '"a photo", "a zip file" or just "a file".')
    do = _actions(found["do"])
    if not do:
        return f'A rule cannot do this: "{found["do"]}". {ONLY}'
    columns = [column for one in do for column in one[2:]]
    do = [one[:2] for one in do]
    if "add" in dict(do):
        from reflex.papers import KINDS as PAPERS

        if not (read := [s for s in kind[1] or sorted(PAPERS) if s in PAPERS]):
            return f'I can add photos and PDFs to a table, but not a "{said["kind"]}".'
        kind = ("PDF" if read == [".pdf"] else kind[0] if kind[1] else "photo or PDF"), read
        what = kind[0].split()
        do = [[one, to or f"~/Documents/{'papers' if len(what) > 1 else what[0] + 's'}.xlsx"]
              if one == "add" else [one, to] for one, to in do]
    return Rule(*kind, folder=_path(said.get("folder") or "downloads"), do=do,
                name=(said.get("name") or "").strip('"'), columns=columns)


def planned(text: str, ctx) -> Rule | str | None:
    """Like ``understand``, and the rule knows what its table gets: the columns of the table that
    is there, or those of the sentence, or the usual ones."""
    rule = understand(text)
    if not isinstance(rule, Rule) or not (to := dict(rule.do).get("add")):
        return rule
    if ctx.resolve(to).exists():
        from reflex.papers import table_columns

        try:
            own = table_columns(ctx.resolve(to))
        except ValueError as exc:
            return f"I cannot add to {to}: {exc}."
        if rule.columns and set(rule.columns) != set(own):
            return (f"{to} has these columns: {_listed(own)}. Leave the columns out of your "
                    "sentence, or name another table.")
        rule.columns = own
    rule.columns = rule.columns or _USUAL.get(rule.kind.split()[0], [])
    if 1 <= len(rule.columns) <= 12:
        return rule
    return (f"What should I read from each {rule.kind}? Name 1 to 12 things, for example: add its "
            f"company, date and total to {to}.")


_SMALL = ("or", "and", "a", "an")


def _files(said: str) -> tuple[str, list[str]] | None:
    """'PDF files' -> ("PDF", [".pdf"]); 'photos' -> the picture types; 'file' -> every file."""
    words = said.lower().split()
    plain = len(words) > 1 and words[-1] in ("file", "files")
    if len(words) > 1 and words[-1] in ("file", "files", "document", "documents", "archive"):
        words.pop()
    money = list(dict.fromkeys(w.removesuffix("s") for w in words if w not in _SMALL))
    if money and set(money) <= set(_USUAL):
        from reflex.papers import KINDS as PAPERS

        return " or ".join(money), sorted(PAPERS)
    if len(words) != 1:
        return None
    word = words[0].lstrip(".")
    if word.removesuffix("s") in ("scan", "paper"):
        from reflex.papers import KINDS as PAPERS

        return word.removesuffix("s"), sorted(PAPERS)
    if word in ("file", "files", "download", "downloads"):
        return "file", []
    known = {s[1:] for kinds in CATEGORIES.values() for s in kinds}
    for one in (word, word.removesuffix("s")):
        if one in KINDS:
            return (f"{one.capitalize()} file" if one in ("word", "excel", "powerpoint")
                    else f"{one} file" if one == "text" else one), list(KINDS[one])
        if one in known or plain and re.fullmatch(r"[a-z0-9]{1,5}", one):
            return f"{one.upper()}", [f".{one}"]
    return None


def _actions(said: str) -> list[list[str]]:
    """'move it to Documents and tell me' -> [["move", "~/Documents"], ["tell", ""]], or []. The
    columns of a table follow after its path; no path: the usual one."""
    said = re.sub(r"^(?:please|always|automatically) | (?:please|automatically)$", "", said,
                  flags=re.I)
    for what, pattern in _ACTIONS:
        if what == "add":
            if not (found := re.fullmatch(pattern, said, re.I)):
                continue
            return [["add", _table(found), *_columns(found["some"] or found["columns"] or "")]]
        elif (found := re.fullmatch(pattern, said, re.I)) and (what == "tell" or _is_place(
                found["to"])):
            return [[what, "" if what == "tell" else _path(found["to"])]]
    for cut in re.finditer(r",? (?:and (?:then |also )?|then )", said, re.I):
        first, second = _actions(said[:cut.start()]), _actions(said[cut.end():])
        if len(first) == len(second) == 1 and first != second and not (
                first[0][0] == second[0][0] == "add"):
            return first + second
    return []


def _table(found: re.Match) -> str:
    """'my taxes table in Documents' -> '~/Documents/taxes.xlsx'; '' if it has no name."""
    name = (found["file"] or (f"{found['named']}.xlsx" if found["named"] else "")).strip('"')
    if re.search(r"[\\/]| slash ", name):
        return _path(name)
    return f"{_path(found['in'] or 'documents')}/{name or 'papers.xlsx'}" if (
        name or found["in"]) else ""


def _columns(said: str) -> list[str]:
    """'shop, the date and total of the receipt' -> ["shop", "date", "total"]"""
    said = re.sub(rf" (?:of|from|on) {_ONE}$", "", said, flags=re.I)
    parts = (re.sub(r"^(?:the|its|their) ", "", p.strip().lower())
             for p in re.split(r",? and |, ?| & ", said))
    return list(dict.fromkeys(p for p in parts if p))


def _is_place(said: str) -> bool:
    """A folder, or a plain name for one; not the rest of a longer order."""
    return not re.search(r"\.(?:xlsx|csv)\W*$", said, re.I) and bool(
                re.fullmatch(_PLACE, said, re.I)
                or re.fullmatch(r"(?:(?:the|my) )?[\w&-]+(?: [\w&-]+)?(?: folder)?", said, re.I)
                and not re.search(r"\b(?:and|then)\b", said, re.I))


def _path(said: str) -> str:
    """'the PDFs folder in Documents' and 'documents slash PDFs' -> '~/Documents/PDFs'"""
    if said.startswith('"') and not re.search(r"[\\/]", said):  # "My Backup" is the whole name
        return "~/" + said.strip('"')
    said = re.sub(r" slash ", "/", said.strip().strip('"').replace("\\", "/"), flags=re.I)
    said = re.sub(r"(?<=/)(.+) folder$", r"\1", said, flags=re.I)
    if inside := re.fullmatch(rf"(?:the |my )?(.+?) folder (?:in|inside|of|on) (?:the |my )?"
                              rf"({_KNOWN})(?: folder)?", said, re.I):
        return f"{_path(inside[2])}/{inside[1]}"
    if re.fullmatch(r"(?:the |my )?screenshots(?: folder)?", said, re.I):
        return "~/Pictures/Screenshots"
    first, slash, rest = said.partition("/")
    return location(first) + slash + rest if first.lower() in LOCATIONS else location(said)


# ---------------------------------------------------------------------- #
# The words for rules that exist
# ---------------------------------------------------------------------- #
_COUNT = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"]
_NUMBER = rf"(?P<number>\d+|{'|'.join(_COUNT)})"
_STATES = {"paused": r"pause|stop|disable|(?:turn|switch) off",
           "on": r"resume|continue|enable|start|restart|(?:turn|switch) on",
           "removed": r"remove|delete|forget|cancel"}


def about(request: str) -> Step | None:
    """ "pause rule 1", "my rules": the step for a request about rules that exist."""
    text = " ".join(request.lower().split()).removeprefix("please ").rstrip(" .!?")
    if re.fullmatch(r"(?:(?:show|list|what are|see)(?: me)?(?: all)? )?(?:(?:my|the|all|your) )*"
                    r"rules|what rules (?:do i have|are there|are on)", text):
        return Step(id="s1", tool="rules.list")
    for state, verbs in _STATES.items():
        if found := re.fullmatch(rf"(?:{verbs}) (?:(?:the|my) )?(?:rule(?: {_NUMBER})?|"
                                 rf"(?P<all>all (?:(?:the|my) )?rules))", text):
            number = 0 if found["all"] else which(found["number"])
            return Step(id="s1", tool="rules.change", args={"state": state, "number": number})
    return None


def to_undo(request: str) -> int | None:
    """ "undo rule 1" -> 1"""
    found = re.fullmatch(rf"undo (?:the last run of )?rule {_NUMBER}",
                         " ".join(request.lower().split()).rstrip(" .!?"))
    return which(found["number"]) if found else None


def which(number: str | None) -> int:
    """'two' -> 2; -1 if none was said, which is clear as long as there is one rule."""
    return -1 if not number else _COUNT.index(number) if number in _COUNT else int(number)


# ---------------------------------------------------------------------- #
# The rules of this person
# ---------------------------------------------------------------------- #
@dataclass
class Saved:
    id: int
    text: str
    rule: Rule
    state: str


class Rules:
    """Kept in the database that all ways of using Reflex share."""

    def __init__(self, db):
        self.db = db

    def all(self, *states: str) -> list[Saved]:
        return [Saved(r["id"], r["text"], Rule(**json.loads(r["rule"])), r["state"])
                for r in self.db.query("SELECT * FROM rules ORDER BY id")
                if r["state"] in (states or ("on", "paused"))]

    def add(self, text: str, rule: Rule, folder: Path) -> int:
        number = self.db.execute("INSERT INTO rules (text, rule) VALUES (?,?)",
                                 (text, json.dumps(asdict(rule)))).lastrowid
        for name, size, mtime in _inside(folder, rule):  # a rule is for what comes from now on
            self.seen(number, name, size, mtime)
        return number

    def change(self, number: int, state: str) -> None:
        self.db.execute("UPDATE rules SET state=? WHERE id=?", (state, number))

    def seen(self, number: int, name: str, size: int, mtime: int, at: float = 0) -> bool:
        """Note a file. False if this rule, also one in another window, has had it already."""
        return self.db.execute(
            "INSERT INTO rule_files VALUES (?,?,?,?,?) ON CONFLICT (rule_id, name) DO UPDATE SET "
            "size=excluded.size, mtime=excluded.mtime, at=excluded.at "
            "WHERE size != excluded.size OR mtime != excluded.mtime",
            (number, name, size, mtime, at)).rowcount == 1

    def known(self, number: int) -> dict[str, tuple[int, int]]:
        return {r["name"]: (r["size"], r["mtime"]) for r in self.db.query(
            "SELECT name, size, mtime FROM rule_files WHERE rule_id=?", (number,))}

    def handled(self, number: int, since: float = 0) -> int:
        return self.db.query("SELECT COUNT(*) AS n FROM rule_files WHERE rule_id=? AND at>?",
                             (number, since))[0]["n"]


def _inside(folder: Path, rule: Rule) -> list[tuple[str, int, int]]:
    """(name, size, time) of the files of a folder that a rule is for; no links, no folders."""
    found = []
    try:
        with os.scandir(folder) as entries:
            for entry in entries:
                if rule.fits(entry.name) and entry.is_file(follow_symlinks=False):
                    try:  # not entry.stat(): Windows keeps old numbers there while it is written
                        info = os.stat(entry.path, follow_symlinks=False)
                    except OSError:
                        continue
                    found.append((entry.name, info.st_size, info.st_mtime_ns))
    except OSError:  # the folder is gone: an unplugged stick, a new name
        pass
    return found


def _free(path: Path) -> bool:
    """No program is still writing the file: Windows refuses to rename one that is in use, and
    Linux to lease one that is open for writing."""
    try:
        if os.name == "nt":
            os.rename(path, path)
    except OSError as exc:
        if getattr(exc, "winerror", 0) in (32, 33):
            return False
    try:
        with open(path, "rb") as file:
            if sys.platform == "linux":
                import fcntl
                import signal

                try:  # a program that opens it meanwhile would else end Reflex with a SIGIO
                    fcntl.fcntl(file, fcntl.F_SETSIG, signal.SIGURG)
                    fcntl.fcntl(file, fcntl.F_SETLEASE, fcntl.F_RDLCK)  # until the file closes
                except BlockingIOError:
                    return False
                except OSError:  # a disk without leases, or the file of another user
                    pass
            return True
    except OSError:
        return False


# ---------------------------------------------------------------------- #
# Looking at the folders
# ---------------------------------------------------------------------- #
@dataclass
class _Look:
    """What the last look at a rule's folder saw."""

    changed: int = -1
    waiting: dict[str, tuple[int, int, float]] = field(default_factory=dict)


def title(saved: Saved, files: list[Path]) -> str:
    """What a run of a rule is called in the history and in the windows."""
    return f"rule {saved.id}: {names(files) or 'paused'}"


class Watcher:
    """Finds new files that are complete and runs the rule for them. One per window or
    ``reflex watch``; the database makes sure that no file is handled twice."""

    def __init__(self, router):
        from reflex.core.executor import Executor  # local import: the router imports this file

        self.router = router
        self.rules: Rules = router.ctx.rules
        # Nobody is asked while a rule runs: what would need a question does not happen.
        self.executor = Executor(router.ctx, router.shield, router.journal, router.killswitch,
                                 confirm=lambda step, decision: False)
        self._looks: dict[int, _Look] = {}

    def look(self) -> tuple[Saved, list[Path]] | None:
        """A rule and the new files that are ready for it. They are marked as handled."""
        # a rule that takes the file away comes after those that only copy it or tell about it
        for saved in sorted(self.rules.all("on"), key=lambda s: "move" in dict(s.rule.do)):
            folder = self.router.ctx.resolve(saved.rule.folder)
            ready = self._ready(saved, folder)[:AT_ONCE]
            if ready and len(ready) + self.rules.handled(
                    saved.id, time.time() - MINUTES * 60) > MOST:
                return saved, []
            if mine := [folder / name for name, size, mtime in ready
                        if self.rules.seen(saved.id, name, size, mtime, time.time())]:
                return saved, mine
        return None

    def _ready(self, saved: Saved, folder: Path) -> list[tuple[str, int, int]]:
        look = self._looks.setdefault(saved.id, _Look())
        try:
            changed = folder.stat().st_mtime_ns
        except OSError:
            return []
        if (changed == look.changed and not look.waiting
                and time.time() - changed / 1e9 > 2):  # two changes can share one time
            return []
        look.changed, now, before = changed, time.monotonic(), look.waiting
        known, look.waiting, ready = self.rules.known(saved.id), {}, []
        for name, size, mtime in _inside(folder, saved.rule):
            if known.get(name) == (size, mtime):
                continue
            first = before.get(name)
            if first is None or first[:2] != (size, mtime):
                first = (size, mtime, now)
            look.waiting[name] = first
            if size and now - first[2] >= QUIET and _free(folder / name):
                ready.append((name, size, mtime))
        return ready

    def run(self, saved: Saved, files: list[Path]) -> EpisodeResult:
        """Run a rule on these files; without files, pause it because too many came."""
        return self.router.handle(title(saved, files),
                                  run=lambda *args: self._run(saved, files, *args))

    def _run(self, saved: Saved, files: list[Path], request: str, episode_id: int,
             timer) -> EpisodeResult:
        self.rules.db.execute("INSERT INTO rule_runs VALUES (?,?)", (episode_id, saved.id))
        if not files:
            self.rules.change(saved.id, "paused")
            return EpisodeResult(
                request=request, rung="R0", status="stopped",
                message=f"More than {MOST} files came within {MINUTES} minutes, so I paused rule "
                        f'{saved.id}. If that is right, say "resume rule {saved.id}".')
        plan = Plan(plan_id=f"rule_{saved.id}", rung="R0", steps=saved.rule.steps(files))
        out = self.router._execute(plan, request, episode_id, timer, self.executor)
        # What a rule puts into a folder starts no other rule: two of them could go on forever.
        made = {Path(p) for r in out.records for p in r.output.get("paths", [])}
        for other in self.rules.all():
            folder = self.router.ctx.resolve(other.rule.folder)
            for path in made:
                if path.parent == folder and path.exists():
                    info = path.stat()
                    self.rules.seen(other.id, path.name, info.st_size, info.st_mtime_ns)
        return self.router._result(request, "R0", out, plan, note=saved.rule.did(files))
