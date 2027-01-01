"""
Does the plan cover everything the request names? (CSE499B)

A small model drops a part of a request without a word: "copy a.txt and call it b.txt" becomes a
copy without the new name, "open the browser and the settings" opens one of them, and the run
ends in "done". Here the names of the request (files, quoted texts, apps, folders to open) and the
orders at the start of its parts ("..., then zip them") are compared with the steps. No model is
involved. What is missing is planned once more; if it is missing again, nothing runs and Reflex
says what it could not plan.

shortcut: English word lists; an order that is not at the start of a part is not seen. Upgrade when
the planner itself says which step covers which words.
"""

from __future__ import annotations

import re
from fnmatch import fnmatch

from reflex.adapters.base import APP_ALIASES
from reflex.core.schemas import Step
from reflex.core.validate import READ_ONLY
from reflex.safety.guard import QUOTED

_FOLDERS = "desktop|documents|downloads|pictures|music|videos"
# "a 2.4GB video" is a size
_FILE = re.compile(r"(?<![\w./:*\\-])(?!\d[\d.]*[kmgt]i?b\b(?!\.\w))"
                   r"[\w-][\w.-]*\.(?!\d+\b)[a-z\d]{1,5}\b(?![\w./:-]*/)", re.I)
# "save it next to index.html" says where, and that file is not touched
_BESIDE = re.compile(r"\b(?:alongside|beside|next to)\s+(?:the |my )?[\w-][\w.-]*", re.I)
_ADDRESS = re.compile(r"\b(?:https?://|www\.|\d+(?:\.\d+){3}|localhost|(?:[\w-]+\.)+[a-z]{2,}/)\S*",
                      re.I)
_OPENS = {"apps.open", "files.open", "web.open_url", "web.read", "web.search", "apps.window"}
# "open the file and tell me the last line": it is read, no window is asked for
_TO_READ = re.compile(r"^\W*(?:please )?(?:tell|show|give|read|list|check|fix|correct|summari[sz]e|"
                      r"what|which|how)\b", re.IGNORECASE)
_NOT_YET = re.compile(r"\bbefore (?:i|we|you) (?:confirm|decide|delete)\b", re.IGNORECASE)
_ORDERS = {  # what a part of the request may start with -> the tools that do it
    r"open|launch": _OPENS,
    r"close|quit": {"apps.close", "info.end_process"},
    r"download": {"web.download", "data.fetch"},
    r"zip": {"files.zip"},
    r"compress": {"files.zip", "files.shrink", "photos.change", "pdf.join"},
    r"archive": {"files.zip", "files.move"},
    r"unzip|unpack": {"files.unzip"},
    r"move": {"files.move", "files.organize_by_type", "files.trash", "files.rename", "apps.window"},
    r"copy|duplicate": {"files.copy", "clipboard.copy", "pdf.pages"},
    r"(?:back ?up|(?:make|create|take) an? (?:copy|backup))(?! (?:folder|file))":
        {"files.copy", "files.zip"},
    r"rename": {"files.rename", "files.move", "files.copy"},
    r"(?:delete|trash|erase)(?!.*\b(?:pages?|location|gps|metadata)\b)":
        {"files.trash", "files.delete"},
    r"(?:delete|trash|erase)(?=.*\b(?:pages?|location|gps|metadata)\b)":
        {"files.trash", "files.delete", "pdf.pages", "photos.change"},
    r"mute|unmute": {"settings.mute"},
    r"split": {"data.split", "pdf.pages"},
    r"train": {"data.train"},
    r"fix|correct": {"files.write_text", "files.shrink", "photos.change", "settings.mute",
                     "settings.set_bluetooth", "settings.set_brightness", "settings.set_dark_mode",
                     "settings.set_power_mode", "settings.set_volume", "settings.set_wifi"},
    r"append|add(?=(?: (?:an?|the|another|new|this))* (?:lines?|rows?|columns?|\"\"))":
        {"files.write_text"},
    r"run (?:it|them)": {"data.predict"},  # a model on new rows; never a download
    r"install|rotate|encrypt|password[- ]?protect": set(),  # no tool does this
}
_START = (r"^\W*(?:(?:please|now|also|just|then|you|kindly|(?:can|could|would|will) you|"
          r"help me(?: to)?|i (?:want|need|would like|'d like)(?: you)? to|let's|"
          r"go ahead and)\s+)*")
_PARTS = re.compile(r"[,;]|(?<=\w)\.\s|\b(?:and then|and|then|but)\b", re.IGNORECASE)
_KEPT = re.compile(r"\b(?:leav\w+|keep\w*|stays?|except|besides|apart|other than|not|never|"
                   r"without|\w+n't)\b", re.IGNORECASE)
# What people call an app -> all its names, those of the processes too
_APPS = {
    "browser": {"browser", "chrome", "chromium", "firefox", "edge", "brave", "google-chrome"},
    "settings": {"settings"},
    **{name: {name, *(other for other, found in APP_ALIASES.items() if set(found) & set(processes)),
              *processes} for name, processes in APP_ALIASES.items() if name != "files"},
}
_OTHERS_STAY = re.compile(r"^\W*(?:(?:leav\w+|keep)\b.*\b(?:open|running|alone|as (?:it|they) "
                          r"(?:is|are))|.*\bstays?\b.*\b(?:open|running))\W*$", re.IGNORECASE)
_MORE = re.compile(r"\b(?:the|my|also|too|both|please|now|for me|up|app|application|program|window)"
                   r"s?\b", re.IGNORECASE)
_USES_APP = {"apps.open", "apps.close", "apps.window", "files.open", "web.open_url", "web.search",
             "info.end_process", "apps.list"}


def left_out(request: str, steps: list[Step]) -> str | None:
    """The first thing the request names and no step covers, in words for the user and the model."""
    text = " ".join(request.replace("\u2019", "'").split())
    said = _seen(" ".join(str(s.args) for s in steps))
    for quoted in re.findall(QUOTED, text):
        if _seen(quoted[1:-1].replace("\\", "/")) not in said:
            return f"the text {quoted}"
    bare = re.sub(QUOTED, ' "" ', text)  # the marks stay: 'called "a.txt" in' names no "in"
    names = _FILE.findall(_BESIDE.sub(" ", _ADDRESS.sub(" ", bare)))
    # "is it a.csv or b.csv?": one search for *.csv covers both, when nothing is done to them
    searches = [str(s.args.get("pattern", "")).lower() for s in steps if s.tool == "files.find"
                ] if len(names) > 1 and {s.tool for s in steps} <= READ_ONLY else []
    for name in names:
        stem = re.escape(name.lower().rpartition(".")[0])
        if (name.lower() not in said and not re.search(rf"(?<!\w){stem}(?!\w)", said)
                and not any(fnmatch(name.lower(), p) for p in searches)):
            return f"the name {name}"
    for name in re.findall(r"\b(?:called|named)\s+(?:the )?(?!in\b)([\w-]+)", bare, re.IGNORECASE):
        if name.lower() not in said:
            return f"the name {name}"
    tools = {s.tool for s in steps}
    apps = _seen(" ".join(str(s.args) for s in steps if s.tool in _USES_APP))
    parts = _PARTS.split(bare)
    for n, part in enumerate(parts):
        if (_KEPT.search(part) or _NOT_YET.search(bare)
                or any(tool.startswith("forged.") for tool in tools)):
            continue
        if tools <= {"apps.open", "files.open", "web.open_url"} and re.match(
                rf"{_START}tell me\b", part, re.IGNORECASE):
            return f'the part "{part.strip()}"'
        for verbs, does in _ORDERS.items():
            if does is _OPENS and _TO_READ.search(" ".join(parts[n + 1:])) and not any(
                    re.search(rf"\b{re.escape(name)}\b", part, re.IGNORECASE) for name in _APPS):
                does = _OPENS | {"files.read_text", "data.info"}
            # "zip a.txt and archive.zip": a file name is no order
            if (found := re.match(rf"{_START}({verbs})\b(?![.-]\w)", part, re.IGNORECASE)) and not (
                    tools & does):
                return f'the part "{part.strip()}"' if len(part.split()) > 1 else \
                    f'the order "{found[1]}"'
    for step in steps:
        app = str(step.args.get("name", "")).lower()
        if step.tool == "apps.close" and app and any(
                app in names and _OTHERS_STAY.search(part) and re.search(
                    rf"\b{re.escape(name)}\b", part, re.IGNORECASE)
                for name, names in _APPS.items() for part in parts):
            return f"to leave the {app} open"
    if tools & {"apps.open", "apps.close"}:
        for name, names in _APPS.items():
            if re.search(rf"\b{re.escape(name)}\b", bare, re.IGNORECASE) and not any(
                    n in apps for n in names) and not _kept_open(bare, name):
                return f"the {name}"
    if (folder := folder_to_open(request)) and not any(_opens(s, folder) for s in steps):
        return f"to open the {folder} folder"
    return None


def folder_to_open(request: str) -> str | None:
    """The folder that the request says to open at its end: "..., and open the Desktop folder"."""
    found = re.search(rf"\bopen (?:the |my )?({_FOLDERS})\b(?: folder)?\W*$",
                      re.sub(QUOTED, " ", request), re.IGNORECASE)
    return found[1] if found and not _KEPT.search(_PARTS.split(request)[-1]) else None


_ADDS = re.compile(r"\b(?:add|append)\b(?! up\b| (?:an? )?(?:new )?(?:text |empty )?"
                   r"(?:file|document)\b)|"
                   r"\b(?:new|another|extra) line\b|\bat the (?:end|bottom) of\b", re.IGNORECASE)
_AT_END = re.compile(r"\b(?:new|another|extra) line\b|\bat the (?:end|bottom) of\b", re.I)
_REPLACES = re.compile(r"\b(?:replace|overwrite|instead)\b", re.IGNORECASE)


def keep_the_text(request: str, steps: list[Step]) -> list[Step]:
    """ "Add milk to shopping.txt": Qwen3.5 9B wrote a new file over the old one, or read it first
    (4,000 characters) and wrote that back. The tool adds the text to what is there."""
    said = re.sub(QUOTED, " ", request)
    if not _ADDS.search(said) or _REPLACES.search(said):
        return steps
    for step in [s for s in steps if s.tool == "files.write_text"]:
        text = str(step.args.get("text", ""))
        name = re.escape(re.split(r"[\\/]", str(step.args.get("path", "")))[-1])
        if re.search(rf"\b(?:save|write|store)\b(?:(?!\badd|\bappend).)*\b(?:in|to|as|into)\b[^,;]*"
                     rf"{name}", said, re.IGNORECASE) and not re.search(_AT_END, said):
            continue  # "add the prices and save the sum in total.txt"
        read = next((s for s in steps if s.tool == "files.read_text"
                     and s.args.get("path") == step.args.get("path")), None)
        if read:
            if not text.startswith(f"${read.id}.text\n"):
                continue  # the model works on the whole text
            text = text.removeprefix(f"${read.id}.text")
        if not text.strip():
            continue
        step.args = {"path": step.args.get("path"), "text": text.strip("\n"), "keep": True}
        if read and not any(f"${read.id}." in str(s.args) for s in steps):
            steps = [s for s in steps if s is not read]
            for other in steps:
                other.after = [a for a in other.after if a != read.id]
    return steps


def as_quoted(request: str, steps: list[Step]) -> list[Step]:
    """Append 'call mum' was planned as "Call Mum": quoted words are written as they stand."""
    for quoted in re.findall(QUOTED, request):
        exact = quoted[1:-1]
        for step in steps:
            for key in {"text", "new_name"} & set(step.args):
                step.args[key] = re.sub(rf"(?<!\w){re.escape(exact)}(?!\w)", lambda _, e=exact: e,
                                        str(step.args[key]), flags=re.IGNORECASE)
    return steps


def _opens(step: Step, folder: str) -> bool:
    return step.tool == "files.open" and bool(
        re.search(rf"\b{folder}\W*$", str(step.args.get("path", "")), re.IGNORECASE))


def open_the_folder(request: str, steps: list[Step]) -> list[Step]:
    """Qwen3 8B opened a folder of its own making on the Desktop, and not the Desktop."""
    folder = folder_to_open(request)
    if not folder or not steps or any(_opens(s, folder) for s in steps):
        return steps
    path = f"~/{folder.capitalize()}"
    if steps[-1].tool == "files.open" and str(steps[-1].args.get("path")).startswith(path + "/"):
        steps[-1].args = {"path": path}
        return steps
    return [*steps, Step(id="open_folder", tool="files.open", args={"path": path},
                         after=[steps[-1].id])]


def beside_the_files(request: str, steps: list[Step]) -> list[Step]:
    """ "Move every PDF from Downloads into a folder called Papers": a folder without a place was
    planned on the Desktop, and the second check then doubted the plan."""
    found = [str(s.args.get("root", "")) for s in steps if s.tool == "files.find"]
    if len(found) != 1 or not found[0].startswith("~/") or re.search(r"\bdesktop\b", request, re.I):
        return steps
    for step in steps:
        for key, value in step.args.items():
            if key in ("path", "dest") and str(value).startswith("~/Desktop/"):
                step.args[key] = found[0].rstrip("/") + value.removeprefix("~/Desktop")
    return steps


def apps_to_close(request: str) -> list[str]:
    """The apps that a part of the request tells to close."""
    return [name for part in _PARTS.split(re.sub(QUOTED, " ", request))
            if re.match(rf"{_START}(?:close|quit|exit|shut)\b", part, re.IGNORECASE)
            and not _KEPT.search(part)
            for name in _APPS if re.search(rf"\b{re.escape(name)}\b", part, re.IGNORECASE)]


def only_apps(request: str) -> list[tuple[str, str]]:
    """(tool, app) for each app when the request does nothing but open and close apps:
    "start the terminal and the settings for me". Empty when any other word is left."""
    found: list[tuple[str, str]] = []
    tool = None
    for part in _PARTS.split(request):
        if not _MORE.sub("", part).strip(" .!?") or _OTHERS_STAY.search(part):
            continue
        if order := re.match(rf"{_START}(?:(open|launch|start)|close|quit|exit|shut(?: down)?)\b",
                                part, re.IGNORECASE):
            tool, part = "apps.open" if order[1] else "apps.close", part[order.end():]
        named = {}
        for name in sorted(_APPS, key=len, reverse=True):
            part, times = re.subn(rf"\b{re.escape(name)}\b", " ", part, flags=re.IGNORECASE)
            named |= {name: times} if times else {}
        named = [n for n in named if not _APPS[n] & (set(named) - {n})]  # "the Chrome browser"
        if not tool or not named or _MORE.sub("", part).strip(" .!?"):
            return []
        found += [(tool, name) for name in named]
    return found


def other_order(request: str, app: str) -> str | None:
    """A part of the request for something else than the work in ``app``: "open the browser and
    type hello into the text editor"."""
    own = next((names for names in _APPS.values() if app.lower() in names), {app.lower()})
    for part in _PARTS.split(re.sub(QUOTED, " ", request)):
        low = part.lower()
        if (any(re.match(rf"{_START}(?:{verbs})\b", part, re.IGNORECASE) for verbs in _ORDERS)
                and not any(re.search(rf"\b{re.escape(n)}\b", low) for n in own)
                and (_FILE.search(part) or _ADDRESS.search(part) or re.search(
                    rf"\b(?:{_FOLDERS}|{'|'.join(map(re.escape, _APPS))})\b", low))):
            return part.strip()
    return None


def _seen(text: str) -> str:
    return " ".join(text.lower().replace("\\\\", "/").replace("\\", "").split())


def _kept_open(text: str, app: str) -> bool:
    """ "leave the browser open": named, but nothing is to be done with it."""
    return any(_KEPT.search(part) and re.search(rf"\b{re.escape(app)}\b", part, re.IGNORECASE)
               for part in _PARTS.split(text))
