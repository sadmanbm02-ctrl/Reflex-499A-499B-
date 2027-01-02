"""
Ask back when a request does not say which file or app it means (CSE499B).

"Delete the report" with three reports in the folder: a planner picks one, or all of them,
and a confirmation box is easy to click away. So before a step moves, renames or trashes a
file, or closes an app, the words of the request are compared with what is really there:

* the request speaks of one thing, and what it says fits another file just as well;
* it names nothing ("close it", "rename the file to final") and there is more than one;
* it picks by something no tool can filter by ("the old photos").

No model is involved, and plain requests ("all PDF files", a full file name) pass at once.

shortcut: English word lists, and a doubtful case is let through - trash still asks for a yes.
Upgrade when Reflex remembers the last request, so that "it" can mean something.
"""

from __future__ import annotations

import re
from difflib import get_close_matches
from pathlib import Path

from reflex.core.context import RunContext
from reflex.core.schemas import Plan, Step
from reflex.core.validate import READ_ONLY, PlanError, resolve_refs
from reflex.safety.scope import out_of_scope_reason
from reflex.tools.files import CATEGORIES, FindArgs, find, walk

# tool -> (its argument that says which files, the words that ask for it)
_CHANGES = {
    "files.trash": ("paths", r"delet\w+|remov\w+|eras\w+|trash|bin|throw|get rid|discard"),
    "files.move": ("sources", r"mov\w+|put|transfer|throw|send|drag|trash"),
    "files.rename": ("path", r"renam\w+|change|call"),
}
_CLOSE = r"close|quit|exit|shut(?! ?down)"
_VERBS = "|".join([_CLOSE, *(verbs for _, verbs in _CHANGES.values())])
_FOLDERS = "desktop|documents|downloads|pictures|music|videos"
_PLACE = rf"\b(?:in|on|from|inside)\s+(?:the |my )*({_FOLDERS})\b(?: folder)?"
# "all", a number, a plural ("reports", but not "this" or "class") or a word for a whole lot
_MANY = (r"\b(?:all|every\w*|each|both|any\w*|what\w*|these|those|them|clear|empty|clean|tidy|two|"
         r"three|four|five|\d+|music|audio|media|stuff|junk|data|contents?|homework|work|code|"
         r"(?!(?:has|was|canvas)\b)\w+[^\Wsiu]s)\b")
_BY_WHAT = (r"(?<![\w.])(old(?:er|est)?|newe(?:r|st)|recent|latest|big(?:ger|gest)?|large(?:r|st)?|"
            r"huge|small(?:er|est)?|tiny|unused|unneeded|unnecessary|useless|(?:un)?important|outdated)\b")
# one thing, and nothing else in the request
_THE_ONE = (r"^\W*(?:please )?(?:delete|remove|erase|trash|move|rename) (?:the|my|that) "
            r"(?!.*(?:,| and | then ))")
_SAYS_NOTHING = set(
    "a an the my your our this that it its one please of in on at from and or then now just also "
    "again away rid out off for me i file folder item thing name named called rename recycle bin "
    "trash app application program window".split())
_SAID_BEFORE = (r"^\W*(?:please |(?:can|could) you )*(?:find|search|look for|locate|download|copy|"
                r"create|make|open|start|launch) (?!it\b).*\b(?:and|then) "
                rf"(?:{_VERBS}) (?:it|them|that|this)\b")
_MUTE = (r"(?:please |(?:can|could) you )?((?:un-?)?mute) (?:(?:the|my|only|just) )*"
         r"([\w.'-]+(?: [\w.'-]+){0,2}?)(?: please)?[.!?]?")
_ALL_SOUND = (r"\b(?:sounds?|volume|audio|speakers?|headphones?|headset|music|pc|computer|laptop|"
              r"machine|system|device|it|this|that|all|every\w*|now|and|then|in|at|for|until|when|"
              r"after|windows|ubuntu|again)\b")
_TOO_FAR = (r"(?:please )?(?:set|put|turn|change|make|raise|increase|bring)?(?: up)? ?(?:the |my )?"
            r"(?:\w+ )?(volume|sound|brightness) (?:up )?(?:to |at )?(\d{3,6}) ?"
            r"(?:%|percent)?[.!?]?")
_ORDER = {"biggest": "largest", "largest": "largest", "smallest": "smallest", "oldest": "oldest",
          "newest": "newest", "latest": "newest", "recent": "newest"}
_NUMBERS = dict(zip("two three four five six seven eight nine ten".split(), range(2, 11),
                    strict=True))
_NUMBER = "|".join([r"\d{1,2}", *_NUMBERS])
_UNIT = r"(bytes?|[kmgt]i?b|(?:kilo|mega|giga|tera)bytes?|megs?|gigs?)\b(?!\.\w)"
# "10 MB", not "clip-10mb.mp4"; "over 100M" is seen, but not read
_SIZE = rf"(?<![\w.-])(?:(?:\d[\d,.]* ?)?{_UNIT}|(?:over|under|than) \d+[kmg]\b)"
_THAN_SIZE = (r"\b(?:(bigger|larger|greater|more|over|above|exceeding|at least)|smaller|less|under|"
              r"below|at most|up to)(?: in size)?(?: than)? "
              rf"(?:(\d[\d,]*(?:\.\d+)?) ?|\w+ ){_UNIT}")
_IN_MB = {"b": 1 / 1024**2, "k": 1 / 1024, "m": 1, "g": 1024, "t": 1024**2}
# "all but the newest", "the second biggest": the search options cannot say that
_EXCEPT = (r"\b(?:except|excluding|but|besides|other than|apart|keep\w*|leav\w+|no|not|\w+n't|"
           r"others?|rest|first|sort\w*|order\w*|second|third|next|\d+(?:nd|rd|th))\b")
KINDS = {
    "document": CATEGORIES["Documents"], "photo": CATEGORIES["Images"],
    "picture": CATEGORIES["Images"], "image": CATEGORIES["Images"], "pic": CATEGORIES["Images"],
    "video": CATEGORIES["Videos"], "movie": CATEGORIES["Videos"], "clip": CATEGORIES["Videos"],
    "song": CATEGORIES["Music"], "archive": CATEGORIES["Archives"],
    "installer": CATEGORIES["Programs"], "spreadsheet": [".xlsx", ".xls", ".ods", ".csv"],
    "presentation": [".pptx", ".ppt", ".odp"], "word": [".docx", ".doc"],
    "excel": [".xlsx", ".xls"], "powerpoint": [".pptx", ".ppt"], "text": [".txt", ".md"]}


def question(request: str, ctx: RunContext, steps: list[Step] | None = None) -> str | None:
    """What to ask the user before anything runs, or None if the request is clear enough.

    Without ``steps`` (before planning) only requests that name nothing are caught.
    """
    text = " ".join(request.lower().replace("\u2019", "'").split())
    if not text.isascii():  # the word lists are English
        return None
    if steps is None:  # "find lecture01.pdf and move it": the plan shows what "it" is
        return _cannot_be(text) or (
            None if re.search(_SAID_BEFORE, text) else _names_nothing(text, ctx))
    if all(s.tool in READ_ONLY for s in steps):  # it only searched: what would it have changed?
        steps = [*steps, *_left_to_do(text, steps)]
    for step in steps:
        if step.tool in _CHANGES and (asked := _which_files(text, ctx, step, steps)):
            return asked
    return None


def point_at(request: str, ctx: RunContext, plan: Plan) -> tuple[Plan, str | None]:
    """ "Delete the recipe": the planner looks in the wrong folder, makes up a path or gives up,
    so find the file here. One fits: the plan acts on it. More than one: the question to ask."""
    text = " ".join(request.lower().replace("\u2019", "'").split())
    looked, asked = _look_elsewhere(text, ctx, plan)
    if asked or looked is not plan or any(s.tool == "files.make_dir" for s in plan.steps):
        return looked, asked
    said = _object(text, "delete|remove|erase|trash|move|rename")
    if (plan.needs not in (None, "unsupported") or not re.match(_THE_ONE, text) or said is None
            or re.search(rf"{_MANY}|{_BY_WHAT}|\bfolder\b", re.sub(_PLACE, "", said))
            or any(s.tool != "files.find" and s.tool not in _CHANGES for s in plan.steps)):
        return plan, None
    change = next((s for s in plan.steps if s.tool in _CHANGES), None)
    if change is None:
        if re.search(r"^\W*(?:please )?(?:move|rename)", text):  # where to, or to what?
            return plan, None
        change = Step(id="s1", tool="files.trash", args={})
    arg = _CHANGES[change.tool][0]
    there = _targets(change, arg, plan.steps, ctx)
    if there and all(p.exists() for p in there):
        return plan, None
    words, place = _content(said), re.search(_PLACE, said)
    names = [place[1]] if place else _FOLDERS.split("|")
    folders = [ctx.resolve(f"~/{name.title()}") for name in names]
    for look in (_around, walk):  # sub-folders only if nothing is at the top
        found = sorted({p for folder in folders if folder.is_dir() for p in look(folder)
                        if words and _fits(words, p) == words
                        and not out_of_scope_reason(
                            "files.trash", {"paths": str(p)}, request, ctx)})
        if found:
            break
    if not found:
        return plan, None
    paths = [ctx.pretty(p) for p in found]
    if len(found) > 1:
        names = sorted({p.name for p in found})
        return plan, _which(names if len(names) == len(found) else paths, "file")
    step = change.model_copy(update={"id": "s1", "after": [], "args": {
        **change.args, arg: paths[0] if change.tool == "files.rename" else paths}})
    return plan.model_copy(update={"steps": [step], "needs": None, "reason": None}), None


def _look_elsewhere(text: str, ctx: RunContext, plan: Plan) -> tuple[Plan, str | None]:
    """ "Make a folder on the Desktop and move plan.txt into it": the planner looks for the file
    where the new folder goes, or in a folder of its own choice. If it is not there, and the
    request does not say that folder, find it in the usual ones."""
    new = plan.model_copy(deep=True)
    for step in new.steps:
        arg = {"files.find": "pattern", "files.copy": "sources", "files.move": "sources"}.get(
            step.tool)
        said = step.args.get(arg) if arg else None
        said = said[0] if isinstance(said, list) and len(said) == 1 else said
        if not isinstance(said, str) or re.search(r"[$*?|\[]", said):
            continue
        name = Path(said).name.lower()
        part = next((p for p in re.split(r"\b(?:and|then)\b", text) if name in p), None)
        folder = str(step.args.get("root", said)).replace("\\", "/").removeprefix("~/")
        if ("." not in name or part is None
                or re.search(rf"\b{re.escape(folder.split('/')[0].lower())}\b", part)):
            continue
        if (find(FindArgs(**step.args), ctx).output.get("paths") if arg == "pattern"
                else ctx.resolve(said).exists()):
            continue
        folders = [ctx.resolve(f"~/{f.title()}") for f in _FOLDERS.split("|")]
        found = sorted({p for f in folders if f.is_dir() for p in walk(f)
                        if p.name.lower() == name})
        if len(found) > 1 and all(s.tool in READ_ONLY for s in new.steps):
            step.args.update(root="~", recursive=True)  # it is only asked where they are
        elif len(found) > 1:
            return plan, _which([ctx.pretty(p) for p in found], "file")
        elif found and arg == "pattern":
            step.args["root"] = ctx.pretty(found[0].parent)
        elif found:
            step.args[arg] = ctx.pretty(found[0])
    return (plan if new == plan else new), None


def _left_to_do(text: str, steps: list[Step]) -> list[Step]:
    """The change a request starts with ("delete the letter"), on the files its plan searches for.
    It is only asked about, never run."""
    found = [s for s in steps if s.tool == "files.find"]
    for tool, (arg, verbs) in _CHANGES.items():
        if found and re.match(rf"\W*(?:please )?(?:{verbs})\b", text):
            return [Step(id="change", tool=tool, args={arg: f"${found[-1].id}.paths"})]
    return []


def _cannot_be(text: str) -> str | None:
    """ "Mute Chrome" would mute the whole computer, and there is no volume of 300%."""
    if (m := re.fullmatch(_MUTE, text)) and not re.search(_ALL_SOUND, m[2]):
        return (f'I can only {m[1]} the whole computer, not "{m[2]}" alone. '
                f'For everything, say "{m[1]} the sound".')
    if (m := re.fullmatch(_TOO_FAR, text)) and int(m[2]) > 100:
        return f"The {m[1]} goes from 0 to 100%. Which level do you want?"
    return None


def _names_nothing(text: str, ctx: RunContext) -> str | None:
    if (said := _object(text, _CLOSE)) is not None and not _content(said):
        return None if re.search(_MANY, said) else _which(_open_apps(ctx), "app")
    said = _object(text, r"delete|remove|erase|trash|rename|move")
    if (said is None or _content(said) or re.search(_MANY, re.sub(_PLACE, "", said))
            or re.search(r"\b(?:app|application|program|window)\b", said)):
        return None
    place = re.search(_PLACE, said)
    names = [place[1]] if place else _FOLDERS.split("|")
    folder = re.search(r"\bfolder\b", re.sub(_PLACE, "", said))
    there = [p for name in names for p in _around(ctx.resolve(f"~/{name.title()}"), bool(folder))]
    return _which([p.name for p in there], "folder" if folder else "file")


def _which_files(text: str, ctx: RunContext, step: Step, steps: list[Step]) -> str | None:
    arg, verbs = _CHANGES[step.tool]
    said = _object(text, verbs)
    if said is None:
        return None
    said = re.sub(_PLACE, "", said)
    if re.search(r"\b(?:it|them|these|those|others?|rest)\b", said):  # "find ... and delete them"
        by_words = re.sub(_PLACE, "", text)
    else:
        by_words = said
    by = re.search(_BY_WHAT, by_words) or re.search(f"({_THAN_SIZE}|{_SIZE})", text)
    if by and _search_picks(by_words, text, str(step.args.get(arg)), steps):
        return None
    if by:  # "the old files": a filter the planner chose itself must not hide the others
        steps = [s if s.tool != "files.find" else s.model_copy(update={"args": {
            k: v for k, v in s.args.items() if k in ("root", "pattern", "recursive")}})
            for s in steps]
    many = re.search(_MANY, said) or _bare_kind(said)
    if many and not by:
        return None
    targets = _targets(step, arg, steps, ctx)
    if many:
        odd = [p for p in targets if by[1] not in p.stem.lower()]
        return (f'Which ones do you mean by "{by[1]}"? There are {_listed(targets)}. '
                "Nothing was changed.") if odd and len(targets) > 1 else None
    words = _content(said)
    if not targets and words:  # the search finds nothing: maybe the name was a guess
        for find_step in steps:
            if (find_step.tool == "files.find" and "$" not in str(find_step.args)
                    and str(find_step.args.get("pattern", "*")).lower() not in text):
                targets.append(ctx.resolve(find_step.args["root"]) / "?")
    names = [t.name for t in targets]
    if same := [t for t in targets if names.count(t.name) > 1 and t.name.lower() in text]:
        return _which([ctx.pretty(t) for t in same], "file")
    for target in targets:
        there = target.exists()
        full = (target.stem if there else target.name).lower()
        # "delete the report" does not name a file that is called just "report"
        if (there or target.suffix) and re.search(rf"(?<![\w-]){re.escape(full)}(?![\w-])", text):
            continue  # the user said the whole name
        if not (there or any(s.tool not in READ_ONLY for s in steps[:steps.index(step)])):
            # a name the planner made up: whatever the words fit, in its folder or in the usual ones
            near = [p for p in _around(target.parent) if not words or _fits(words, p)]
            near = near or [p for name in _FOLDERS.split("|")
                            for p in _around(ctx.resolve(f"~/{name.title()}"))
                            if not words or _fits(words, p)]
            if asked := _which([p.name for p in near], "file"):
                return asked
        elif there:
            fits = _fits(words, target)
            peers = {*_around(target.parent, target.is_dir()), *targets} - {target}
            if rivals := [p for p in peers if p.exists() and _fits(words, p) >= fits]:
                return _which([target.name, *(p.name for p in rivals)],
                              "folder" if target.is_dir() else "file")
    return None


def size_as_said(request: str, steps: list[Step]) -> list[Step]:
    """ "Bigger than 5 KB" planned as 5 MB, "the smallest file" planned as all files by size: take
    the number from the request. Only for a search that already picks by size or order."""
    text = " ".join(request.lower().split())
    said = _picked(re.sub(_PLACE, "", text), text)
    searches = [s.args for s in steps if s.tool == "files.find"]
    if said is None or len(searches) != 1:
        return steps
    *bounds, (_, limit) = said
    args = searches[0]
    if any(mb for _, mb in bounds) and any(args.get(k) for k, _ in bounds):
        args.update({k: int(mb) if mb == int(mb) else mb for k, mb in bounds
                     if not _near(args.get(k, 0), mb)})
    if limit and args.get("order") == said[2][0]:
        args["limit"] = limit
    return steps


def _picked(said: str, text: str) -> tuple | None:
    """What a request picks by: both sizes in MB, then the order and how many ("the 2 oldest").
    None if the search options cannot say it, or it is not clear."""
    sizes = list(re.finditer(_THAN_SIZE, text))
    if len(sizes) != len(re.findall(_SIZE, text)) or re.search(_EXCEPT, text):
        return None
    bounds, order, limit = {}, None, 0
    for more, number, unit in (m.groups() for m in sizes):
        side = "bigger_than_mb" if more else "smaller_than_mb"
        if not number or side in bounds:  # "over ten megabytes"
            return None
        bounds[side] = float(number.replace(",", "")) * _IN_MB[unit[0]]
    for by in re.finditer(_BY_WHAT, said):
        if by[1] in _ORDER:
            if order:  # "the biggest file and the 3 biggest videos"
                return None
            number = re.search(
                rf"(?:\b({_NUMBER}) )?(?:most )?\b{by[1]}\b(?: ({_NUMBER})\b)?", said)
            number = number[1] or number[2]
            one = re.search(rf"\b(?:the|my) (?:most )?{by[1]} (?!(?:at|in|on|from|and)\b)"
                            r"(.*?)(?=\b(?:in|on|from|inside|to|and|then)\b|,|$)", said)
            if not number and (one is None or re.search(_MANY, one[1])):  # "the oldest files"
                return None
            order = _ORDER[by[1]]
            limit = int(_NUMBERS.get(number, number or 1))
        elif not (sizes and re.match("big|large|huge|small|tiny", by[1])):
            return None
    return *((k, bounds.get(k, 0)) for k in ("bigger_than_mb", "smaller_than_mb")), (order, limit)


def _near(mb: object, said: float) -> bool:
    # 5%: 1 MB is 1000 KB or 1024 KB
    return isinstance(mb, int | float) and abs(mb - said) <= 0.05 * said


def _search_picks(said: str, text: str, wanted: str, steps: list[Step]) -> bool:
    """Do the searches behind ``wanted`` pick by just what was said: "bigger than 10 MB" with that
    size and direction, "the 2 oldest files" with that order and number?"""
    searches = [s.args for s in steps if s.tool == "files.find" and f"${s.id}." in wanted]
    picked = _picked(said, text)
    if not searches or picked is None:
        return False
    *bounds, (order, limit) = picked
    one = re.search(r"\.paths\.(\d+)", wanted)
    return all((not order or a.get("order") == order)
               and limit == (a.get("limit", 0) if not one else 1 if one[1] == "0" else -1)
               and all(_near(a.get(k, 0), mb) for k, mb in bounds) for a in searches)


def _object(text: str, verbs: str) -> str | None:
    """What the request wants to delete, move, rename or close: the words behind the verb, without
    the new place or name. None if it has no such verb."""
    parts = re.findall(rf"\b(?:{verbs})\b(.*?)(?=\b(?:{_VERBS})\b|$)", text)
    if not parts:
        return None
    return " ".join(re.sub(r"\b(?:to|into|onto|as)\b.*", "", part) for part in parts)


def _content(said: str) -> set[str]:
    """The words that say which one is meant."""
    return set(re.findall(r"[^\W_]+", re.sub(_PLACE, "", said))) - _SAYS_NOTHING


def _bare_kind(said: str) -> bool:
    """ "move pdf to the desktop" means every PDF, "the pdf" means one."""
    first = said.split()[:1]
    return bool(first) and (first[0] in KINDS or any(
        f".{first[0]}" in kinds for kinds in CATEGORIES.values()))


def _fits(words: set[str], path: Path) -> set[str]:
    """The words that this file's name or kind has."""
    stem, kind = path.stem.lower(), path.suffix.lower()
    tokens = re.findall(r"[^\W_]+", stem)
    return {w for w in words if kind == f".{w}" or kind in KINDS.get(w, ())
            or w in tokens or (len(w) > 3 and (w in stem or get_close_matches(w, tokens, 1, 0.8)))}


def _targets(step: Step, arg: str, steps: list[Step], ctx: RunContext) -> list[Path]:
    """The files this step would change, as far as they are known before it runs."""
    outputs = {s.id: find(FindArgs(**s.args), ctx).output for s in steps
               if s.tool == "files.find" and "$" not in str(s.args)}
    try:
        paths = resolve_refs(step.args.get(arg, []), outputs)
    except PlanError:  # it comes from a step that has not run, or nothing was found
        return []
    return [ctx.resolve(p) for p in ([paths] if isinstance(paths, str) else paths)
            if isinstance(p, str)]


def _around(folder: Path, folders: bool = False) -> list[Path]:
    """The files (or sub-folders) a user sees in this folder."""
    if not folder.is_dir():
        return []
    return sorted(p for p in folder.iterdir() if p.is_dir() == folders
                  and not p.name.startswith(".") and p.name.lower() != "desktop.ini")


def _open_apps(ctx: RunContext) -> list[str]:
    try:
        return [w["app"] for w in ctx.adapter.windows()]
    except (RuntimeError, OSError):  # no window list here (Wayland)
        return []


def _which(names: list[str], what: str) -> str | None:
    names = sorted(set(names))
    if len(names) < 2:
        return None
    return f"Which {what} do you mean: {_listed(names, 'or')}? Nothing was changed."


def _listed(items: list, last: str = "and") -> str:
    names = [getattr(i, "name", i) for i in items]
    if len(names) > 5:
        names = [*names[:4], f"{len(names) - 4} more"]
    return f"{', '.join(names[:-1])} {last} {names[-1]}"
