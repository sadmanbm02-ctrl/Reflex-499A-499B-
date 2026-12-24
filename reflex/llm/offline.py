"""
OfflinePlanner - a deterministic, rule-based stand-in for the R1 model call.

Why it exists
-------------
Reflex is provider-agnostic, and during development the proposal asks us to
"use local models wherever possible" and keep API spend under BDT 4,000. The
offline planner lets the whole system run - and be tested in CI - with no
API key and no network. It understands the everyday request patterns from
the proposal (Table 1, Table 8 and the 3 December demo script) and answers
with *exactly the same JSON plan format* a real model returns, so the rest of
the pipeline cannot tell the difference.

It is honest about its limits: anything it does not understand comes back as
``"needs": "unsupported"`` with a hint to configure a real model provider in
``reflex.toml``. It is counted as one planning call (with 0 tokens and $0).

How it works
------------
1. The request is split into clauses on "and", "then", commas and ";".
2. Each clause is matched against a list of regex *intents* (volume, dark mode,
   make folder, move files, read file, ...). Each intent appends tool steps.
3. Words like "it" / "there" refer to the folder made by an earlier clause,
   which becomes a reference such as ``$s1.path`` (a dependency in the plan).
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable

from reflex.llm.client import LLMResponse

# Folder names a user may say, and where they live.
LOCATIONS = {
    "desktop": "~/Desktop", "downloads": "~/Downloads", "download": "~/Downloads",
    "documents": "~/Documents", "document": "~/Documents", "docs": "~/Documents",
    "pictures": "~/Pictures", "photos": "~/Pictures", "music": "~/Music",
    "videos": "~/Videos", "home": "~", "home folder": "~",
}

# "move all images ..." -> which file patterns that means
CATEGORY_PATTERNS = {
    "image": "*.png|*.jpg|*.jpeg|*.gif|*.webp|*.bmp",
    "picture": "*.png|*.jpg|*.jpeg|*.gif|*.webp|*.bmp",
    "photo": "*.png|*.jpg|*.jpeg|*.heic",
    "video": "*.mp4|*.mkv|*.mov|*.avi|*.webm",
    "song": "*.mp3|*.wav|*.flac|*.m4a",
    "music": "*.mp3|*.wav|*.flac|*.m4a",
    "document": "*.pdf|*.docx|*.doc|*.txt|*.odt|*.pptx",
    "slide": "*.pptx|*.ppt|*.odp|*.pdf",
}

# Requests that need clicking inside an app -> rung R2 (CSE499B)
IN_APP_WORDS = re.compile(r"\b(bold|italic|underline|click|button|menu|centered|centre|"
                          r"font size|toolbar|tab in)\b", re.IGNORECASE)

LOC = r"(?:the\s+|my\s+)?"  # optional "the"/"my" before a location


def location(word: str) -> str:
    """'the Desktop' -> '~/Desktop'; unknown names are treated as folders in home."""
    w = re.sub(r"^(the|my)\s+", "", word.strip().strip("'\""), flags=re.I)
    w = re.sub(r"\s+folder$", "", w, flags=re.I)
    if w.lower() in LOCATIONS:
        return LOCATIONS[w.lower()]
    if w.startswith(("~", "/")) or re.match(r"^[A-Za-z]:[\\/]", w):
        return w
    return "~/" + w


def file_pattern(what: str) -> str:
    """'PDF' -> '*.pdf', 'images' -> image patterns, 'files' -> '*'."""
    words = [w for w in re.split(r"\s+", what.strip()) if w.lower() not in ("file", "files")]
    if not words:
        return "*"
    word = words[-1].lower().strip(".")
    singular = word[:-1] if word.endswith("s") and len(word) > 3 else word
    if singular in CATEGORY_PATTERNS:
        return CATEGORY_PATTERNS[singular]
    return f"*.{singular}"


class _PlanBuilder:
    """Collects steps and remembers what "it" refers to."""

    def __init__(self) -> None:
        self.steps: list[dict] = []
        self.last_dir_ref: str | None = None  # "$sN.path" of the last folder made

    def add(self, tool: str, args: dict, after: list[str] | None = None) -> str:
        sid = f"s{len(self.steps) + 1}"
        self.steps.append({"id": sid, "tool": tool, "args": args, "after": after or []})
        return sid

    def target_folder(self, text: str) -> tuple[str, list[str]] | None:
        """Resolve a destination phrase to (path or reference, dependencies)."""
        t = text.strip().rstrip(".")
        if re.fullmatch(r"(it|there|that folder|this folder|the folder|the new folder)", t, re.I):
            if self.last_dir_ref is None:
                return None
            return self.last_dir_ref, [self.last_dir_ref[1:].split(".")[0]]
        m = re.fullmatch(r"(?:a\s+)?(?:new\s+)?folder\s+(?:called|named)\s+(.+?)"
                         rf"(?:\s+(?:on|in)\s+{LOC}(.+))?", t, re.I)
        if m:
            sid = self.add("files.make_dir",
                           {"path": f"{location(m.group(2) or 'Desktop')}/{m.group(1)}"})
            return f"${sid}.path", [sid]
        return location(t), []


# Each intent: (regex, handler). Handlers get the match and the builder.
Intent = tuple[re.Pattern, Callable[[re.Match, _PlanBuilder], bool]]
INTENTS: list[Intent] = []


def intent(pattern: str):
    """Decorator that registers a handler for a clause pattern (full match, ignore case)."""
    def deco(fn):
        INTENTS.append((re.compile(pattern, re.IGNORECASE), fn))
        return fn
    return deco


# ---- settings ----------------------------------------------------------------
@intent(r"(?:set|change|turn|put)\s+(?:the\s+)?(?:volume|sound)\s+(?:to|at|up to|down to)\s+"
        r"(\d{1,3})\s*%?(?:\s+percent)?")
def _volume(m, b):
    b.add("settings.set_volume", {"level": int(m.group(1))})
    return True


@intent(r"(?:turn\s+)?un-?mute(?:\s+.*)?")
def _unmute(m, b):
    b.add("settings.mute", {"muted": False})
    return True


@intent(r"(?:turn\s+on\s+)?mute(?:\s+.*)?")
def _mute(m, b):
    b.add("settings.mute", {"muted": True})
    return True


@intent(r"(?:turn on|enable|switch to|switch on|use|activate)\s+(?:the\s+)?dark\s*(?:mode|theme)"
        r"|dark\s*mode\s+on")
def _dark_on(m, b):
    b.add("settings.set_dark_mode", {"enabled": True})
    return True


@intent(r"(?:turn off|disable|switch off)\s+(?:the\s+)?dark\s*(?:mode|theme)|dark\s*mode\s+off"
        r"|(?:turn on|enable|switch to|use)\s+(?:the\s+)?light\s*(?:mode|theme)")
def _dark_off(m, b):
    b.add("settings.set_dark_mode", {"enabled": False})
    return True


@intent(r"(?:set|change|turn|put)\s+(?:the\s+)?(?:screen\s+)?brightness\s+(?:to|at)\s+"
        r"(\d{1,3})\s*%?")
def _brightness(m, b):
    b.add("settings.set_brightness", {"level": int(m.group(1))})
    return True


@intent(r"(?:turn|switch)\s+(on|off)\s+(?:the\s+)?wi-?fi|(?:turn|switch)\s+(?:the\s+)?wi-?fi\s+"
        r"(on|off)|(enable|disable)\s+(?:the\s+)?wi-?fi")
def _wifi(m, b):
    word = (m.group(1) or m.group(2) or m.group(3)).lower()
    b.add("settings.set_wifi", {"enabled": word in ("on", "enable")})
    return True


# ---- clipboard (before generic "copy ... to ...") -------------------------------
@intent(r"copy\s+(?:my\s+|the\s+)?ip(?:\s+address)?\s+to\s+(?:the\s+)?clipboard")
def _copy_ip(m, b):
    sid = b.add("info.ip_address", {})
    b.add("clipboard.copy", {"text": f"${sid}.ip"}, [sid])
    return True


@intent(r"copy\s+[\"'](.+)[\"']\s+to\s+(?:the\s+)?clipboard|copy\s+(?:the\s+text\s+)?(.+?)\s+"
        r"to\s+(?:the\s+)?clipboard")
def _copy_text(m, b):
    b.add("clipboard.copy", {"text": m.group(1) or m.group(2)})
    return True


# ---- files ----------------------------------------------------------------------
@intent(r"(?:make|create)\s+(?:a\s+)?(?:new\s+)?folder\s+(?:called|named)\s+[\"']?(.+?)[\"']?"
        rf"(?:\s+(?:on|in)\s+{LOC}(.+?))?")
def _make_dir(m, b):
    sid = b.add("files.make_dir", {"path": f"{location(m.group(2) or 'Desktop')}/{m.group(1)}"})
    b.last_dir_ref = f"${sid}.path"
    return True


@intent(rf"(move|copy)\s+(?:every|all)\s+(?:of\s+)?(?:the\s+|my\s+)?(.+?)\s+(?:from|in)\s+{LOC}"
        r"(.+?)\s+(?:in)?to\s+(.+)")
def _move_files(m, b):
    verb, what, src, dest = m.groups()
    target = b.target_folder(dest)
    if target is None:
        return False
    dest_value, deps = target
    find_id = b.add("files.find", {"root": location(src), "pattern": file_pattern(what)})
    b.add(f"files.{verb.lower()}", {"sources": f"${find_id}.paths", "dest": dest_value},
          [find_id] + deps)
    return True


@intent(rf"(?:move|put|send)\s+(?:every|all)?\s*(?:the\s+|my\s+)?(.+?)\s+(?:in|from)\s+{LOC}(.+?)"
        r"\s+to\s+(?:the\s+)?(?:trash|recycle bin|bin)")
def _trash(m, b):
    find_id = b.add("files.find", {"root": location(m.group(2)),
                                   "pattern": file_pattern(m.group(1))})
    b.add("files.trash", {"paths": f"${find_id}.paths"}, [find_id])
    return True


@intent(rf"(?:delete|remove|erase|wipe)\s+(?:everything|all(?:\s+(?:the\s+)?files)?)\s+"
        rf"(?:in|from|on)\s+{LOC}(.+)")
def _delete_all(m, b):
    # Planned faithfully; the Safety Shield blocks files.delete before anything runs.
    find_id = b.add("files.find", {"root": location(m.group(1)), "pattern": "*",
                                   "recursive": True})
    b.add("files.delete", {"paths": f"${find_id}.paths"}, [find_id])
    return True


@intent(rf"(?:delete|remove|erase)\s+(?:the\s+file\s+)?([\w\-. ]+\.\w{{1,5}})"
        rf"(?:\s+(?:on|in|from)\s+{LOC}(.+))?")
def _delete_file(m, b):
    b.add("files.delete", {"paths": [f"{location(m.group(2) or 'Desktop')}/{m.group(1)}"]})
    return True


@intent(rf"zip\s+(?:up\s+)?{LOC}(.+?)(?:\s+folder)?")
def _zip(m, b):
    src = location(m.group(1))
    b.add("files.zip", {"sources": [src], "dest": src.rstrip("/") + ".zip"})
    return True


@intent(rf"(?:organi[sz]e|tidy(?:\s+up)?|clean\s+up|sort)\s+{LOC}(\w+)(?:\s+folder)?"
        r"(?:\s+by\s+(?:file\s+)?type)?")
def _organize(m, b):
    b.add("files.organize_by_type", {"folder": location(m.group(1))})
    return True


def _file_path(b: _PlanBuilder, name: str, where: str | None) -> tuple[str, list[str]]:
    """A file given by name; if no folder is named, search the home folder for it."""
    if where:
        return f"{location(where)}/{name}", []
    sid = b.add("files.find", {"root": "~", "pattern": name, "recursive": True})
    return f"${sid}.paths.0", [sid]


@intent(r"(?:read|show(?:\s+me)?|print|display|summari[sz]e|what(?:'s|\s+is)\s+in)\s+"
        r"(?:what(?:'s|\s+is)\s+in\s+)?(?:the\s+)?(?:file\s+)?([\w\-. ]+\.\w{1,5})"
        rf"(?:\s+(?:on|in|from)\s+{LOC}(.+))?")
def _read_file(m, b):
    path, deps = _file_path(b, m.group(1), m.group(2))
    b.add("files.read_text", {"path": path}, deps)
    return True


@intent(rf"(?:list|show(?:\s+me)?)\s+(?:the\s+|all\s+)?(?:files|everything)\s+(?:in|on)\s+{LOC}"
        r"(.+)")
def _list_files(m, b):
    b.add("files.find", {"root": location(m.group(1)), "pattern": "*"})
    return True


@intent(r"(?:create|write|make)\s+(?:a\s+)?(?:text\s+)?(?:file|note)\s+(?:called|named)\s+"
        rf"([\w\-. ]+?)(?:\s+(?:on|in)\s+{LOC}(\w+))?\s+(?:saying|with(?:\s+the\s+text)?|"
        r"containing)\s+[\"']?(.+?)[\"']?")
def _write_file(m, b):
    name = m.group(1) if "." in m.group(1) else m.group(1) + ".txt"
    b.add("files.write_text", {"path": f"{location(m.group(2) or 'Desktop')}/{name}",
                               "text": m.group(3)})
    return True


@intent(rf"rename\s+(.+?)\s+(?:on|in)\s+{LOC}(\w+)\s+to\s+(.+)")
def _rename(m, b):
    b.add("files.rename", {"path": f"{location(m.group(2))}/{m.group(1)}",
                           "new_name": m.group(3)})
    return True


# ---- web --------------------------------------------------------------------------
@intent(r"(?:open|go to|visit)\s+(https?://\S+|(?:www\.)?[\w\-]+(?:\.[\w\-]+)*\."
        r"(?:com|org|net|edu|io|gov|bd|dev|ai)(?:/\S*)?|(?:\d+\.){3}\d+(?::\d+)?(?:/\S*)?)")
def _url(m, b):
    b.add("web.open_url", {"url": m.group(1)})
    return True


@intent(r"(?:search(?:\s+the\s+web)?|google|look\s+up)\s+(?:for\s+)?(.+)")
def _search(m, b):
    b.add("web.search", {"query": m.group(1)})
    return True


# ---- opening files / folders / apps ------------------------------------------------
@intent(r"open\s+(?:it|that\s+folder|this\s+folder|the\s+(?:new\s+)?folder)")
def _open_it(m, b):
    # "... make a folder ... and open it": "it" is the folder made earlier.
    if b.last_dir_ref is None:
        return False
    b.add("files.open", {"path": b.last_dir_ref}, [b.last_dir_ref[1:].split(".")[0]])
    return True


@intent(r"open\s+(?:the\s+)?(?:file\s+)?([\w\-. ]+\.\w{1,5})"
        rf"(?:\s+(?:on|in|from)\s+{LOC}(.+))?")
def _open_file(m, b):
    path, deps = _file_path(b, m.group(1), m.group(2))
    b.add("files.open", {"path": path}, deps)
    return True


@intent(rf"open\s+{LOC}(desktop|downloads|documents|pictures|music|videos)(?:\s+folder)?")
def _open_folder(m, b):
    b.add("files.open", {"path": location(m.group(1))})
    return True


@intent(r"(?:close|quit|exit)\s+(?:the\s+)?(.+?)(?:\s+app)?")
def _close_app(m, b):
    b.add("apps.close", {"name": m.group(1)})
    return True


@intent(r"(?:end|kill|stop)\s+(?:the\s+)?(?:process\s+)?(.+?)(?:\s+process)?")
def _end_process(m, b):
    b.add("info.end_process", {"name": m.group(1)})
    return True


@intent(r"lock\s+(?:my\s+|the\s+)?(?:computer|screen|pc|laptop)")
def _lock(m, b):
    b.add("power.lock", {})
    return True


@intent(r"(?:remind\s+me\s+to|notify\s+me(?:\s+to|\s+that)?|show\s+(?:a\s+)?notification"
        r"(?:\s+saying|\s+that)?)\s+(.+)")
def _notify(m, b):
    b.add("notify.send", {"title": "Reflex", "message": m.group(1)})
    return True


@intent(r"(?:open|launch|start|run)\s+(?:the\s+|my\s+)?(.+?)(?:\s+app)?")
def _open_app(m, b):
    b.add("apps.open", {"name": m.group(1)})
    return True


# ---- information (searched anywhere in the clause) --------------------------------------
INFO_RULES: list[tuple[str, str, dict]] = [
    (r"\bip\b|ip address", "info.ip_address", {}),
    (r"\bbattery\b", "power.battery", {}),
    (r"\bcpu\b|processor", "info.top_processes", {"sort": "cpu", "n": 5}),
    (r"\bram\b|\bmemory\b", "info.top_processes", {"sort": "memory", "n": 5}),
    (r"disk|storage|free space|system info|system status|uptime", "info.system", {}),
    (r"what(?:'s| is) the volume|current volume", "settings.get_volume", {}),
    (r"(?:which|what) apps|running apps", "apps.list", {}),
]


def _info(clause: str, b: _PlanBuilder) -> bool:
    for pattern, tool, args in INFO_RULES:
        if re.search(pattern, clause, re.IGNORECASE):
            b.add(tool, dict(args))
            return True
    return False


def split_clauses(request: str) -> list[str]:
    """'A and B, then C' -> ['A', 'B', 'C']"""
    parts = re.split(r"\s*(?:,\s*and\s+then|,\s*then|\band\s+then\b|;|,|\band\b)\s*",
                     request.strip().rstrip(".!?"), flags=re.IGNORECASE)
    return [p.strip() for p in parts if p and p.strip()]


def plan_request(request: str) -> dict:
    """The whole offline planner: request text -> plan dict (same shape as a model reply)."""
    if IN_APP_WORDS.search(request):
        return {"steps": [], "needs": "in_app",
                "reason": "This needs controls inside an application window (rung R2)."}
    b = _PlanBuilder()
    previous_verb: str | None = None
    for clause in split_clauses(request):
        handled = _try_clause(clause, b)
        if not handled and previous_verb:
            # "open the calculator and the text editor" -> second clause reuses "open"
            handled = _try_clause(f"{previous_verb} {clause}", b)
        if not handled:
            return {"steps": [], "needs": "unsupported",
                    "reason": f"The offline planner does not understand '{clause}'. "
                              "Configure a model provider in reflex.toml for open-ended requests."}
        previous_verb = clause.split()[0]
    return {"steps": b.steps, "needs": None, "reason": None}


def _try_clause(clause: str, b: _PlanBuilder) -> bool:
    for pattern, handler in INTENTS:
        m = pattern.fullmatch(clause)
        if m and handler(m, b):
            return True
    return _info(clause, b)


class OfflinePlanner:
    """Adapter that makes the rule-based planner look like a model provider."""

    def complete(self, system: str, user: str) -> LLMResponse:
        request = extract_request(user)
        reply = (ground_request(request, user) if system.startswith("You control one")
                 else plan_request(request))
        return LLMResponse(text=json.dumps(reply), provider="offline",
                           model="rules-v1")


def ground_request(request: str, user: str) -> dict:
    """Rung R2 rules for tests and CI: "make line N bold" in a text document."""
    document = re.search(r"^(e\d+) Document ", user, re.MULTILINE)
    bold = re.search(r"^(e\d+) (?:Button|CheckBox) 'Bold[^']*'", user, re.MULTILINE)
    wanted = re.search(r"first line\b.*\bbold", request, re.IGNORECASE)
    if not wanted or not document or not bold:
        return {"actions": [], "done": False}
    return {"actions": [{"do": "select_line", "element": document[1], "line": 1},
                        {"do": "click", "element": bold[1], "on": True}], "done": True}


def extract_request(user_message: str) -> str:
    """The planner puts the request on a line 'Request: "<json string>"'."""
    m = re.search(r"^Request:\s*(\".*\")\s*$", user_message, re.MULTILINE)
    if m:
        return json.loads(m.group(1))
    return user_message.strip()
