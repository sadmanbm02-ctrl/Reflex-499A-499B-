"""
Planner - rung R1 of the Reflex Ladder (Section 4.3).

"One planning call over native OS tools." The planner sends the request, a
short structured state summary and the tool catalogue to the model *once*,
and gets back the whole plan as a small dependency graph (LLMCompiler-style
plan-once batching). The model is called again only if a step fails, and then
only once, with the error attached (Reflexion-style repair).
"""

from __future__ import annotations

import datetime
import functools
import json
import re
import uuid
from dataclasses import dataclass, field
from pathlib import Path, PurePath
from typing import Any

from pydantic import ValidationError

from reflex.core.left_out import (
    apps_to_close,
    as_quoted,
    beside_the_files,
    keep_the_text,
    only_apps,
    open_the_folder,
)
from reflex.core.schemas import Plan, Step
from reflex.core.unclear import size_as_said
from reflex.core.validate import (
    MAKES_COPIES,
    POWERS_OFF,
    READ_ONLY,
    PlanError,
    validate_plan,
)
from reflex.llm.client import LLMClient, LLMError, LLMResponse
from reflex.llm.grammar import MAX_STEPS, plan_schema, ui_schema
from reflex.perception.pick import without_keypad
from reflex.safety.guard import QUOTED
from reflex.safety.scope import quote_untrusted
from reflex.tools.notify import TimerArgs, clock_times
from reflex.tools.registry import REGISTRY, catalogue, special_tools

_SAME = {"type": "object", "properties": {"same": {"type": "boolean"}},
         "required": ["same"], "additionalProperties": False}

# Steps the local model tacks on that change something, and the words that could ask for one.
# The prompt already forbids them. A word too many only keeps an extra step.
_ASKS_FOR = {
    "notify.send": (r"notif\w*|alert\w*|remind\w*|tell|let me know|ping|message\w*|pop[- ]?up"
                    r"|heads[- ]?up"),
    "files.write_text": (r"writ\w*|save\w*|files?|notes?|log\w*|put|creat\w*|record\w*|export\w*"
                         r"|[\w-]+\.[a-z]\w{0,4}"),
    "clipboard.copy": r"clipboard|copy|copie[ds]|paste\w*",
    "apps.window": (r"front|focus|switch|window\w*|minimi[sz]e\w*|maximi[sz]e\w*|restore|hide|show"
                    r"|bring|put|move|snap|left|right|half|side|full ?screen|bigger|smaller"),
    "files.open": (r"open\w*|show|view|display|read|look|see|launch|play\w*|watch|start"
                   r"|(?:pull|bring) (?:\w+ )?up"),
}

# A reminder is the only thing Reflex can do later. The local model plans the rest as "now",
# sometimes with a timer beside it, and picks a power tool for "Restart Chrome".
_REMINDS = rf"\b(?:{_ASKS_FOR['notify.send']}|timer|alarm|wake|nudge|buzz|countdown)\b"
_REMINDER = r"\b(?:remind\w*|timer|alarm|wake|nudge|ping|buzz|countdown)\b"
_HOUR = r"one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve"
_NUMBER = (rf"(?:\d+(?:\.\d+)?|an?|half an?|{_HOUR}|fifteen|twenty|thirty|forty|fifty|sixty|ninety"
           r"|a few|a couple of)(?:[ -]five)?(?: and a half)?")
_SOME = (rf"(?:a |about |another |the next )?{_NUMBER}[ -]?"
         r"(?:sec(?:ond)?|min(?:ute)?|hour|hr|day|week|month|year)s?")
_CLOCK = r"(?:\d{1,2}:\d\d|\d{1,2} ?[ap]\.?m|noon|midnight|\d{1,2} o'?clock)"
_AT = (rf"\b(?:at|around) (?:about |exactly )?(?:\d|(?:{_HOUR}|half past|(?:a )?quarter)\b)")
_WEEKDAY = r"(?:mon|tues|wednes|thurs|fri|satur|sun)days?"
_MONTH = (r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?"
          r"|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)")
_DATE = (rf"(?:on the \d{{1,2}}(?:st|nd|rd|th)|\d{{1,2}}(?:st|nd|rd|th)?(?: of)? {_MONTH}"
         rf"|{_MONTH} \d{{1,2}}(?:st|nd|rd|th)?)")
_LATER = (rf"\b(?:(?:in|after|for) (?:{_SOME}|a (?:bit|while|moment))|{_SOME} from now"
          rf"|(?:at|by|until|till|from) {_CLOCK}|{_WEEKDAY}|{_DATE}|next (?:week|month)"
          r"|(?:at|in the|this) (?:night|sunset|sunrise|morning|afternoon|evening)"
          r"|tonight|tomorrow|later|nightly|daily|weekly|hourly|(?:once|twice) an? \w+"
          r"|(?:every|each) (?:\d+|other|minute|hour|day|night|morning|evening|week\w*|month"
          r"|\w+day))\b")
# "when it is done" needs a step of the plan whose end Reflex sees
_WAITS = (r"\b(?:when(?:ever)?|once(?= (?!more|again)\w)|after(?! effects| that| this)|until|till"
          r"|wait(?:ing)?|as soon as(?! possible| you can))\b")
# a text said without quotes: "type see you on Friday into the text editor"
_SAID = (r"\b(type|write|enter|insert|put|add)\b.+?\b((?:in|into|to) "
         r"(?:(?:the|my|an?|new|open|empty) )*(?:text editor|editor|notepad|word|writer)\b)")
_TAKES_TIME = r"files\.(?!open)|data\.|web\.download"
_IN_ANY_ADDRESS = {"http", "https", "www", "com", "org", "net", "html", "htm", "index"}
_NEVER = r"\b(?:never|not|don'?t|cancel|awake|unless|if(?! possible| you can))\b"
_DONT = (r"^\W*(?:(?:please|no|hey|ok(?:ay)?)\W+)*(?:don'?t|do not|never)\b"
         r"(?! (?:forget|mind|worry))")
_PARTS = r"\b(?:and(?! a half| \d+ (?:sec|min))|but|then)\b|[,;]|(?<!\.m)\.\s"
# nothing but a time before the reminder word: what follows is its message
_ONLY_REMINDS = (rf"^(?:\W|(?:please|can|could|you|set|start|make|create|give|me|an?|the|and)\b"
                 rf"|{_LATER}|{_AT}\S*|{_SOME}\b)*(?:{_REMINDER}|$)")
_ENDS = (r"(?=\s*(?:$|[.,;!?]|(?:now|please|and|then|after\w*|again|for me|once|when|so|if|before"
         r"|because|immediately|right|completely|off|down|to sleep|go|sleep|in(?:to)? sleep"
         r"|for the (?:night|day)|as soon as)\b))")
_WHOLE_PC = (r"\b(?:shut|power|turn|switch|restart|reboot|suspend|put|send|make|let)\s+"
             r"(?:(?:down|off)\s+)?(?:(?:my|the|this|whole|entire)\s+)*(?:\w+\s+)?"
             r"(?:pc|computer|laptop|notebook|machine|system|windows(?: 1[01])?"
             rf"|ubuntu(?: [\d.]+)?){_ENDS}"
             rf"|\b(?:shut ?down|restart|reboot|power (?:off|down)){_ENDS}"
             r"|^(?:please )?(?:go to )?sleep\b")
_POWER_WORD = {"power.sleep": r"sleep|suspend|hibernate|standby",
               "power.restart": r"re-?start\w*|re-?boot\w*", "power.shut_down": r"shut\w*|off|down"}
_DAY = (rf"\b(?:{_WEEKDAY}|every|each|daily|nightly|weekly|next (?:week|month)|day after tomorrow"
        rf"|tomorrow|in {_NUMBER} (?:days|weeks?|months?|years?)|{_DATE})\b")
_REPEATS = rf"\b(?:every|each) {_SOME}"
# the day of the reminder itself, not one in its message ("that the exam is tomorrow")
_ITS_DAY = (rf"^\W*(?:on |the )?{_DAY}|{_REMINDER}(?: me| up)*(?: for| on)?(?: the)? {_DAY}"
            rf"|{_REPEATS}|{_DAY}(?: \w+)?(?: at| by| for)? {_CLOCK}|{_CLOCK}[.,]?(?: on)? {_DAY}")

# A plain question is planned as one step of a tool that only reads, so it cannot change anything
# or go on without end (for "Is Chrome running?" Qwen3 listed the apps twelve times). A command
# caught here would be answered instead of done, so anything doubtful is not a plain question.
_QUESTION = (r"^\W*(?:is|are|am|does|did|(?:do|have) (?:i|we)|how(?! about)|what(?! about| if)"
             r"|which|who|where|when(?='s| is| was| did| does| do| are)|why(?! not| don'?t))\b")
_NOT_PLAIN = rf"{_PARTS}|\?\s*\w|\byou\b|\b(?:possible|way) to\b|\w\.[a-z]\w{{1,3}}\b|[/\\~]"
_ONE_READ = ('\n\nThis is a question: plan one step, the tool that tells exactly this, or '
             '"needs":"unsupported" if there is none.')


_ALSO = "\n\nAlso in the tool catalogue (JSON):\n"


_NO_READ = ("\n\nThis asks for something to be done, not for the value of a setting: "
            "do not use settings.read.")


_CHANGES = r"^\W*(?:please )?(?:delete|remove|erase|trash|move|rename|copy)\b"
_ONLY_LOOKS = ("\n\nThis asks for something to be changed: plan the step that changes it too, not "
               "only the search.")
# With only "first set_text the search field", it looked for the words among the controls.
_PAGE_RULE = (
    "7. If the page has a field for searching (not one for an email, a name or a message) and the "
    "request is\n   to find, search for, look for or look up something, any words at all, set_text "
    "those words into it,\n   then click its button. Example: for \"look for tables\" set_text "
    "\"tables\". Rule 3 does not apply then.\n   Never type an address: the page is already "
    "open.\n")


def _only_looks(request: str, plan: Plan) -> bool:
    return (plan.needs is None and bool(plan.steps) and all(s.tool in READ_ONLY for s in plan.steps)
            and re.search(_CHANGES, request, re.IGNORECASE) is not None)


def _reads_no_setting(plan: Plan) -> bool:
    return any(s.tool == "settings.read" and s.args.get("setting") == "other"
               for s in plan.steps)


@dataclass
class PlanOutcome:
    plan: Plan | None
    response: LLMResponse | None
    error: str | None = None
    dropped: list[Step] = field(default_factory=list)  # add-on steps the request did not ask for
    refused: bool = False  # by cannot_do, not by the model
    looked: Plan | None = None  # a plan that only searches, for a request to change something


@dataclass
class GroundOutcome:
    steps: list[Step]
    done: bool
    response: LLMResponse | None
    error: str | None = None


def _words(request: str) -> str:
    """The request without addresses: a file name in an address asks for nothing."""
    return re.sub(r"\w+://\S+", " ", request.lower()).replace("\u2019", "'")


def only_asks(request: str) -> bool:
    """Is this a plain question: no command in it, and no file or address?"""
    text = request.lower().replace("\u2019", "'")
    return bool(re.search(_QUESTION, text)) and not re.search(_NOT_PLAIN, text)


def drop_unasked(request: str, steps: list[Step]) -> tuple[list[Step], list[Step]]:
    """(kept, dropped): an add-on step goes if the request has no word for it and no other
    step waits for it (validate_plan lists references in ``after``). Never empties a plan.
    """
    words = _words(request)
    kept, dropped = list(steps), []
    for step in reversed(steps):
        pattern = _ASKS_FOR.get(step.tool)
        if (pattern and len(kept) > 1 and not any(step.id in other.after for other in kept)
                and not re.search(rf"\b(?:{pattern})\b", words)):
            kept.remove(step)
            dropped.insert(0, step)
    return kept, dropped


def drop_reminded(request: str, steps: list[Step]) -> tuple[list[Step], list[Step]]:
    """(kept, dropped): "remind me in 10 minutes to turn off the Wi-Fi" asks for a message only.
    Qwen3 also turned it off, at once."""
    if (not any(s.tool == "notify.timer" for s in steps)
            or not all(re.search(_ONLY_REMINDS, p) for p in re.split(_PARTS, _words(request)))):
        return steps, []
    kept = [s for s in steps if s.tool == "notify.timer" or s.tool in READ_ONLY]
    for s in kept:
        s.after = [i for i in s.after if any(i == other.id for other in kept)]
    return kept, [s for s in steps if s not in kept]


def is_question(request: str) -> bool:
    """Does it want an answer? Unlike ``only_asks`` it may name a file or a page."""
    text = request.lower().replace("\u2019", "'").strip()
    return not re.search(r"^\W*(?:please|(?:can|could|would|will) you)\b", text) and (
        text.endswith("?") or bool(re.search(_QUESTION, text)))


def _does(step: Step) -> str:
    """What the second check reads. "Write text to a file (new file ...)" is not adding a line."""
    return "Add a line at the end of a file." if step.args.get("keep") else (
        REGISTRY[step.tool].description)


def once_each(steps: list[Step]) -> list[Step]:
    """Qwen3 8B planned the same two searches six times. A plan that only reads loses nothing
    when every step stays once."""
    if not all(s.tool in READ_ONLY for s in steps):
        return steps
    first: dict[str, Step] = {}
    for step in steps:
        first.setdefault(json.dumps([step.tool, step.args], sort_keys=True, default=str), step)
    kept = {s.id for s in first.values()}
    for step in first.values():
        step.after = [a for a in step.after if a in kept]
    return list(first.values())


def open_the_settings(request: str, steps: list[Step]) -> list[Step]:
    """ "I need the browser and the settings": the app is meant where the model reads a setting."""
    reads = [s for s in steps if s.tool == "settings.read"]
    if not reads or is_question(request) or not re.search(
            r"(?<!\bin )(?<!\bfrom )\b(?:the|my) settings\b(?! (?:of|for|on|in)\b)", request,
            re.IGNORECASE):
        return steps
    reads[0].tool, reads[0].args = "apps.open", {"name": "settings"}
    return [s for s in steps if s not in reads[1:]]


def answer_it(request: str, steps: list[Step]) -> list[Step]:
    """A question about a file or a page: let the model answer from the text, because showing
    the start of the text, or only opening the page, is no answer."""
    if len(steps) != 1 or not is_question(request) or steps[0].tool not in (
            "files.read_text", "web.read", "web.open_url"):
        return steps
    read = steps[0]
    if read.tool == "web.open_url":
        read = Step(id=read.id, tool="web.read", args={"url": read.args["url"]}, after=[])
    return [read, Step(id=f"{read.id}a", tool="ai.ask", after=[read.id],
                       args={"instruction": request, "text": f"${read.id}.text"})]


def rename_the_copy(steps: list[Step]) -> list[Step]:
    """ "Copy a.txt as b.txt" planned as a copy and a rename of a.txt: the copy gets the name."""
    for n, step in enumerate(steps):
        if step.tool != "files.rename":
            continue
        for copy in (s for s in steps[:n] if s.tool == "files.copy"):
            source = copy.args.get("sources")
            source = source[0] if isinstance(source, list) and len(source) == 1 else source
            origin = next((s.args.get("pattern") for s in steps if s.tool == "files.find"
                           and str(source).startswith(f"${s.id}.")), source)
            path = step.args.get("path")
            if path == source or isinstance(origin, str) and isinstance(path, str) and \
                    PurePath(path).name == PurePath(origin).name:
                step.args["path"] = f"${copy.id}.paths.0"
                step.after = sorted({*step.after, copy.id})
    return steps


_NEW_NAME = re.compile(r"""\b(?:as|called|named|the\ name|(?:call|name)\ (?:it|that|the\ copy))\s+
                           (?:"([^"/\\]+\.\w{1,5})"|'([^'/\\]+\.\w{1,5})'|([\w-][\w.-]*\.\w{1,5})\b)""",
                       re.IGNORECASE | re.VERBOSE)


def name_the_copy(request: str, steps: list[Step]) -> list[Step]:
    """ "Copy a.txt as b.txt" planned without b.txt anywhere: the file would keep its old name."""
    names = ["".join(found) for found in _NEW_NAME.findall(request)]
    work = [s for s in steps if s.tool in ("files.copy", "files.move")]
    if len(names) != 1 or len(work) != 1 or any(names[0].lower() in str(s.args).lower()
                                                for s in steps):
        return steps
    args = work[0].args
    source = args.get("sources")
    source = source[0] if isinstance(source, list) and len(source) == 1 else source
    origin = PurePath(str(next((s.args.get("pattern") for s in steps if s.tool == "files.find"
                                and str(source).startswith(f"${s.id}.")), source))).name
    folder = str(args.get("dest") or "").rstrip("/")
    if PurePath(folder).name == origin:
        folder = folder.rpartition("/")[0]
    # one file with a known name, and a place that is a folder
    if isinstance(source, str) and PurePath(origin).suffix and folder and not re.search(
            r"[*?|$]", origin) and (folder.startswith("$") or not PurePath(folder).suffix):
        args["dest"] = f"{folder}/{names[0]}"
    return steps


def take_only(request: str, steps: list[Step]) -> list[Step]:
    """ "Copy only the password from router.txt": the model takes it out of the text first."""
    found = re.search(r"\b(?:only|just) (?:the|its|my) .*", request, re.IGNORECASE)
    if not found or any(s.tool == "ai.ask" for s in steps):
        return steps
    new = []
    for step in steps:
        text = re.fullmatch(r"\$(s\d+)\.text", str(step.args.get("text", "")))
        if text and step.tool in ("clipboard.copy", "files.write_text"):
            ask = Step(id=f"{step.id}a", tool="ai.ask", after=[text[1]], args={
                "text": step.args["text"], "instruction": "Reply with one value and nothing else, "
                f"as it stands in the text. The user asked for: {found[0]}"})
            step.args["text"] = f"${ask.id}.answer"
            step.after = sorted({*step.after, ask.id})
            new.append(ask)
        new.append(step)
    return new


def close_what_is_named(request: str, steps: list[Step]) -> list[Step]:
    """ "Close the terminal but leave the rest open", planned as closing what an earlier step
    lists, which is everything: the apps to close are taken from the request."""
    listed = [s for s in steps if s.tool == "apps.close" and (
        not isinstance(s.args.get("name"), str) or "$" in s.args["name"])]
    named = apps_to_close(request)
    if not listed or not named:
        return steps
    at = steps.index(listed[0])
    new = [listed[0].model_copy(update={"id": listed[0].id + "abcdefgh"[n] * bool(n), "after": [],
                                        "args": {"name": app}}) for n, app in enumerate(named[:8])]
    gone = {s.id for s in listed[1:]}
    for step in steps:
        step.after = [i for i in step.after if i not in gone]
    return [*steps[:at], *new, *(s for s in steps[at:] if s not in listed)]


def split_in_two(request: str, steps: list[Step]) -> list[Step]:
    """ "Split it 80/20" means train and test; the small model may give val the 20."""
    pairs = re.findall(r"(?<![\d/:.])(\d\d)\s?[/:]\s?(\d\d)(?!\d|\s?[/:]\s?\d)", request)
    splits = [s for s in steps if s.tool == "data.split"]
    validation = re.search(r"\bval\b|\bvalid|\bdev set", request, re.I)
    if len(pairs) == len(splits) == 1 and not validation:
        test, train = sorted(map(int, pairs[0]))  # train is the larger share in either order
        if train + test == 100:
            splits[0].args.update(train=train / 100, val=0, test=test / 100)
    return steps


def cannot_do(request: str, steps: list[Step]) -> str | None:
    """Why steps do something now that was asked for later, or to the PC instead of an app.

    Asked for a new plan and before a skill is replayed.
    shortcut: English word lists; a wrong refusal costs a rephrase, and power steps are still
    asked about. Upgrade when Reflex can schedule actions.
    """
    words = _words(request)
    tools = {s.tool for s in steps}
    timer = "notify.timer" in tools
    work = ({s.tool for s in drop_unasked(request, drop_after_power(steps)[0])[0]}
            - READ_ONLY - {"notify.send", "notify.timer"})
    if work and re.search(_DONT, words):
        return "Reflex can do things, but it cannot stop something from happening."
    # each part of the sentence has its own time: "mute, and tell me when it is done". A text to
    # type tells no time: "type 'see you on Friday'"
    told = re.sub(_SAID, r"\1 \2", re.sub(QUOTED, " ", request), flags=re.IGNORECASE)
    parts = re.split(_PARTS, _words(told))
    waits = not any(re.match(_TAKES_TIME, t) for t in work) and any(
        re.search(_WAITS, part) and not re.search(_REMINDS, part) for part in parts)
    now = any(t.startswith(("settings.", "power.", "apps.", "screen.")) for t in work)
    levels = tools & {"settings.set_volume", "settings.set_brightness"}  # "set it at 50"
    later = _LATER if levels else rf"(?:{_LATER}|{_AT})"
    power = tools & set(POWERS_OFF)
    if power and (waits or re.search(rf"{later}|{_NEVER}", words)
                  or not re.search(_WHOLE_PC, words)
                  or not all(re.search(rf"\b(?:{_POWER_WORD[t]})\b", words) for t in power)):
        return ("Reflex can only put the whole computer to sleep, restart it or shut it down now, "
                "and this does not clearly ask for that.")
    late = [part for part in parts if re.search(later, part)]
    timed = rf"^\W*{later}.*{_REMINDER}|{_REMINDER}.*{later}"
    if (now and (waits or late and not (timer and all(re.search(timed, part) for part in late)))
            or timer and len(tools) > 1 and not re.search(_REMINDS, words)):
        return ("Reflex can remind you later, but cannot do this at a later time or for a while. "
                "If you meant a setting, try: reflex forge \"your request\".")
    if _wrong_time(words, steps):
        return ("Reflex can remind you once, within 24 hours, at a time you give, like "
                "\"in 20 minutes\" or \"at 7 pm\".")
    return None


def made_up_address(request: str, steps: list[Step]) -> str | None:
    """Why a page is not read: nothing of its address stands in the request. For "The text editor
    needs 'No changes' in it" Qwen3.5 read a page of its own choice and called that done."""
    said = re.sub(r"\W+", "", request.lower())
    for step in steps:
        url = str(step.args.get("url", ""))
        if step.tool in ("web.read", "web.download") and "$" not in url:
            words = set(re.findall(r"[a-z0-9]{3,}", url.lower())) - _IN_ANY_ADDRESS
            if words and not any(word in said for word in words):
                return "You did not say which web page. Give its address, like example.com."
    return None


def _wrong_time(request: str, steps: list[Step]) -> bool:
    """A timer at another time than the request names, or on a day it cannot reach."""
    words = request.lower()
    now = datetime.datetime.now()
    asked, wait = clock_times(words), re.search(rf"\b{_SOME}\b", words)
    # "at 6:30" may mean the evening
    if not re.search(r"\d ?[ap]\.?m\b|\b(?:noon|midnight)\b", words):
        asked |= {((hour + 12) % 24, minute) for hour, minute in asked if hour <= 12}
    for step in steps:
        if step.tool == "notify.timer":
            try:
                args = TimerArgs(**step.args)
            except ValidationError:
                return True
            planned, own = clock_times(args.when), words
            if asked or wait or re.search(_AT, words):
                own = " ".join(m[0] for m in re.finditer(_ITS_DAY if planned else _REPEATS, words))
            other = set(re.findall(_DAY, words)) - set(re.findall(_DAY, args.message.lower()))
            days = other | set(re.findall(_DAY, own))
            if planned and max(planned) <= (now.hour, now.minute):
                days.discard("tomorrow")  # the next 7 am is tomorrow's
            if days or planned and (not planned <= asked if asked else wait):
                return True
            if not planned and re.search(rf"\b{_CLOCK}\b", words) and not wait:
                return True
    return False


def drop_after_power(steps: list[Step]) -> tuple[list[Step], list[Step]]:
    """(kept, dropped): nothing can run once the PC is off. Qwen3 adds "close every app" there."""
    off = {s.id for s in steps if s.tool in POWERS_OFF}
    waits = set(off)
    while more := {s.id for s in steps if s.id not in waits and waits & set(s.after)}:
        waits |= more
    return ([s for s in steps if s.id in off or s.id not in waits],
            [s for s in steps if s.id in waits - off])


def _control_line(element: dict) -> str:
    extra = f" [{'on' if element['on'] else 'off'}]" if "on" in element else ""
    if element.get("editable") is False:
        extra += " (read only)"
    if element.get("value"):
        extra += f" = {element['value']!r}"
    elif element.get("editable"):
        extra += " (text field, empty)"
    return f"{element['id']} {element['role']} {element['name'][:60]!r}{extra}"


def _asked_for(request: str, name: str) -> bool:
    """Is this toggle named in the request? "unbold" and "underlining" count."""
    word = name.split(" (")[0].strip().lower()
    if len(word) > 4:
        word = word.removesuffix("e")
    return len(word) > 2 and word in request.lower()


# "save as" and "save it to ..." are not this: they need a name or a place
_SAVE = (r"\bsave(?: (?:it|this|that|them|(?:the|my) (?:open )?(?:file|document|doc|note|memo|"
         r"draft|text|changes|work|sheet|spreadsheet)))?(?: now)?(?: please)?\W*$")
_SAVE_TOO = re.compile(rf",? *(?:\b(?:and|then)|,) (?:then )?{_SAVE}", re.IGNORECASE)
_WINDOW_BUTTON = r"(?:close|minimi[sz]e|maximi[sz]e|restore)(?: (?:tab|window|document|file|all))?"
_ABOUT_THE_WINDOW = r"\b(?:clos|quit|exit|dismiss|minimi[sz]|maximi[sz]|restor|hid|full.?screen)"


def without_save(request: str) -> str:
    return _SAVE_TOO.sub("", request)


def only_saves(request: str) -> bool:
    return re.match(rf"\W*(?:please )?{_SAVE}", request, re.IGNORECASE) is not None


def ends_with_save(request: str) -> bool:
    """Only at the end and after "and" or "then": "write Save the file to line 1" does not count."""
    return only_saves(request) or _SAVE_TOO.search(request) is not None


def without_window_buttons(request: str, elements: list[dict]) -> list[dict]:
    """Close is no way to save: the model pressed it for "save it"."""
    if re.search(_ABOUT_THE_WINDOW, request, re.IGNORECASE):
        return elements
    return [e for e in elements
            if not re.fullmatch(_WINDOW_BUTTON, e["name"].strip(), re.IGNORECASE)] or elements


def _ui_steps(actions: list[dict], snapshot: dict, request: str) -> list[Step]:
    """Model actions -> ``ui.*`` steps that run strictly one after another."""
    found = {e["id"]: e for e in snapshot["elements"]}
    site = snapshot.get("site")  # a web page: its own tools, and no lines to select
    kinds = ("click", "set_text") if site else ("click", "set_text", "select_line")
    steps = []
    # with a text to write, a toggle that was not named ("Clear formatting") is one click too many
    if any(a["do"] == "set_text" for a in actions):
        actions = [a for a in actions if a["do"] != "click" or "on" not in found.get(
            a["element"], {}) or _asked_for(request, found[a["element"]]["name"])]
    for n, action in enumerate(actions[:6], start=1):
        do, element = action["do"], action["element"]
        if do not in kinds or element not in found:
            raise ValueError(f"unknown action or control: {do} {element}")
        safe = found[element].get("safe", False)
        if "on" in found[element]:  # a toggle you did not name is asked about first
            safe = safe and _asked_for(request, found[element]["name"])
        args = {"element": element, "control": found[element]["name"], "safe": safe}
        args.update({k: action[k] for k in ("text", "line") if k in action})
        if do == "click" and "on" in found[element]:
            args["on"] = action["on"]  # a toggle without a wanted state is not run
        if site:
            args["site"] = site
        steps.append(Step(id=f"s{n}", tool=f"{'page' if site else 'ui'}.{do}", args=args,
                          after=[f"s{n - 1}"] if n > 1 else []))
    return steps


# importlib.resources would load 24 ms of zip and email modules for four text files
PROMPTS = Path(__file__).resolve().parents[1] / "llm"


@functools.lru_cache(maxsize=8)
def build_system_prompt(prompt_file: str, os_name: str) -> str:
    """Instructions + the tool catalogue for one OS.

    Built once per process. The text never changes between requests, which is
    also what lets the hosted model cache it (see LLMClient.anthropic_request).
    When Tool Forge adds tools (CSE499B) it must call ``cache_clear()``.
    """
    base = (PROMPTS / prompt_file).read_text(encoding="utf-8")
    tools = [t.schema_for_planner() for t in catalogue(os_name)]
    # Compact JSON: fewer input tokens means a faster first token.
    return base + "\n\nTool catalogue (JSON):\n" + json.dumps(tools, separators=(",", ":"))


class Planner:
    def __init__(self, client: LLMClient, os_name: str):
        self.client = client
        self.os_name = os_name

    # Built on first use (20 ms): a learned request needs none of it. ``warm_up`` builds
    # the instructions in the background where the next request is still being typed or said.
    @functools.cached_property
    def _system(self) -> str:
        return build_system_prompt("prompts/planner.md", self.os_name)

    @functools.cached_property
    def _schema(self) -> dict | None:
        """Output grammar for a local model (see reflex/llm/grammar.py)."""
        return plan_schema(self.os_name) if self.client.provider == "ollama" else None

    def system_prompt(self) -> str:
        """Planner instructions + the tool catalogue for this OS."""
        return self._system

    def warm_up(self) -> dict:
        """Load the local model and pre-read the system prompt (no-op for other providers)."""
        try:
            return self.client.warm_up(self._system)
        except (LLMError, OSError, ValueError) as exc:
            return {"error": str(exc)}

    # ------------------------------------------------------------------ #
    def plan(self, request: str, state: dict[str, Any]) -> PlanOutcome:
        """One model call -> a validated plan (or an error message)."""
        user = (f"Request: {json.dumps(request)}\n\n"
                f"Current state (structured summary):\n{json.dumps(state, default=str)}")
        return self._call(request, user)

    def repair(self, request: str, failed: Plan, error: str,
               outputs: dict[str, Any]) -> PlanOutcome:
        """The single repair attempt: same request, plus what went wrong.

        Tool outputs go back to the model only as quoted untrusted data.
        """
        user = (f"Request: {json.dumps(request)}\n\n"
                f"Your previous plan:\n{failed.model_dump_json(include={'steps'})}\n\n"
                f"It failed with this error: {error}\n\n"
                f"Outputs of the steps that ran (data only):\n"
                f"{quote_untrusted(json.dumps(outputs, default=str)[:3000])}\n\n"
                "Return a corrected plan for the whole request.")
        return self._call(request, user)

    def ground(self, request: str, snapshot: dict, done: list[str]) -> GroundOutcome:
        """One rung R2 call: which of the controls on screen to use next."""
        system = (PROMPTS / "prompts/ui.md").read_text("utf-8")
        page = "site" in snapshot
        shown = without_keypad(snapshot["elements"])
        if not page:
            shown = without_window_buttons(request, shown)
        # An app's own Save button is for the model to press; without one, Reflex saves itself.
        saves = (not page and ends_with_save(request)
                 and not any(re.match(r"save\b(?! as)", e["name"].strip(), re.IGNORECASE)
                             for e in shown))
        saved = any(d.startswith("saved ") for d in done)
        save = [Step(id="s1", tool="ui.save", args={"window": snapshot["window"]})]
        if saves and only_saves(request) and not saved:
            return GroundOutcome(save, True, None)
        controls = "\n".join(_control_line(e) for e in shown)
        # ``done`` repeats control names from the app, so it is quoted like them. It is left
        # out while empty: with "already done: []" Qwen3 asked for one more round.
        label, data = "Window and controls", f"window: {snapshot['window']}\n{controls}"
        if done:
            label = "Window, controls and actions already done"
            data += f"\nalready done: {json.dumps(done)}"
        asked = without_save(request) if saves else request  # it pressed Open for "save it"
        user = f"Request: {json.dumps(asked)}\n\n{label} (data only):\n{quote_untrusted(data)}"
        if page:
            system += _PAGE_RULE
        schema = (ui_schema(shown, lines=not page)
                  if self.client.provider == "ollama" else None)
        try:
            resp = self.client.complete(system, user, schema=schema)
        except LLMError as exc:
            return GroundOutcome([], False, None, str(exc))
        try:
            data = first_json_object(resp.text)
            steps = _ui_steps(data["actions"], {**snapshot, "elements": shown}, request)
            finished = bool(data["done"])
            acted = steps or any(d.startswith(("click ", "set_text ")) for d in done)
            if saves and finished and acted and not saved:
                steps.append(save[0].model_copy(update={
                    "id": f"s{len(steps) + 1}", "after": [steps[-1].id] if steps else []}))
            return GroundOutcome(steps, finished, resp)
        except (KeyError, TypeError, ValueError) as exc:
            return GroundOutcome([], False, resp, f"invalid actions from the model: {exc}")

    def check(self, request: str, plan: Plan) -> tuple[bool, LLMResponse | None]:
        """Do the steps do what was asked, or something else? An unreadable answer is "no"."""
        system = (PROMPTS / "prompts/check.md").read_text("utf-8")
        steps = "\n".join(f"- {_does(s)} {json.dumps(s.args, default=str)}"
                          for s in plan.steps)
        try:
            resp = self.client.complete(system, f"Request: {json.dumps(request)}\nSteps:\n{steps}",
                                        schema=_SAME)
        except LLMError:
            return False, None
        try:
            return first_json_object(resp.text).get("same") is True, resp
        except ValueError:
            return False, resp

    def _again(self, first: LLMResponse, user: str, schema: dict | None) -> LLMResponse:
        """Plan once more after a plan that cannot be right. Both calls are counted."""
        return self.client.complete(self.system_prompt(), user, schema=schema).with_costs_of(first)

    # ------------------------------------------------------------------ #
    def _call(self, request: str, user: str) -> PlanOutcome:
        if apps := only_apps(request):  # the request is the whole plan: no model is asked
            steps = [Step(id=f"s{n}", tool=tool, args={"name": app})
                     for n, (tool, app) in enumerate(apps, 1)]
            return PlanOutcome(Plan(plan_id="p_" + uuid.uuid4().hex[:6], steps=steps, rung="R1"),
                               LLMResponse("", self.client.provider, "", calls=0))
        schema = self._schema
        special = special_tools(request, self.os_name)
        if is_question(request):  # "how many pages does book.pdf have?" wants no new file
            special = tuple(name for name in special if name not in MAKES_COPIES)
        if special:  # said here and not in the instructions, which the model has already read
            user += _ALSO + json.dumps([REGISTRY[name].schema_for_planner() for name in special],
                                       separators=(",", ":"))
        if schema:
            asks = only_asks(request)
            schema = plan_schema(self.os_name, asks, special)
            user += _ONE_READ if asks else ""
        try:
            resp = self.client.complete(self.system_prompt(), user, schema=schema)
        except LLMError as exc:
            return PlanOutcome(None, None, str(exc))
        dropped: list[Step] = []
        reason = None
        try:
            plan = parse_plan(resp.text)
            plan.steps = open_the_settings(request, plan.steps)
            if not is_question(request) and _reads_no_setting(plan):  # "open the settings"
                resp = self._again(resp, user + _NO_READ, schema)
                plan = parse_plan(resp.text)
            elif _only_looks(request, plan):  # "delete the letter": it was found, and "done"
                resp = self._again(resp, user + _ONLY_LOOKS, schema)
                plan = parse_plan(resp.text)
            if _reads_no_setting(plan):
                plan.steps, plan.needs = [], "unsupported"
                plan.reason = "No tool reads that setting."
            plan.steps, dropped = drop_reminded(request, plan.steps)
            if plan.needs is None and (reason := made_up_address(request, plan.steps)
                                       or cannot_do(request, plan.steps)):
                plan.steps, plan.needs, plan.reason = [], "unsupported", reason
            if plan.needs is None:
                plan.steps, too_late = drop_after_power(plan.steps)
                dropped += too_late
                if self._schema and len(plan.steps) >= MAX_STEPS:
                    plan.steps = once_each(plan.steps)
                if self._schema and len(plan.steps) >= MAX_STEPS:
                    raise PlanError(f"{MAX_STEPS} steps and no end, so it may be wrong or cut "
                                    "off. Ask for fewer things at once")
                for repair in (close_what_is_named, open_the_folder, beside_the_files,
                               keep_the_text, as_quoted):
                    plan.steps = repair(request, plan.steps)
                split_in_two(request, plan.steps)
                size_as_said(request, plan.steps)
                validate_plan(plan, self.os_name)
        except (PlanError, ValueError) as exc:
            return PlanOutcome(None, resp, f"invalid plan from the model: {exc}")
        if _only_looks(request, plan):
            return PlanOutcome(None, resp, "the plan only looks, and changes nothing", looked=plan)
        # only the small local model adds steps; a plan with "needs" has no steps to run
        if plan.needs is None and self.client.provider == "ollama":
            plan.steps = answer_it(request, take_only(request, name_the_copy(
                request, rename_the_copy(plan.steps))))
            plan.steps, unasked = drop_unasked(request, plan.steps)
            dropped += unasked
        return PlanOutcome(plan, resp, dropped=dropped, refused=reason is not None)


def first_json_object(text: str) -> dict:
    """The first JSON object in a model reply.

    Tolerates ```json fences, text around the object, and a model that sends
    more than one object (only the first one counts).
    """
    start = text.find("{")
    if start < 0:
        raise ValueError("no JSON object in the reply")
    data, _ = json.JSONDecoder().raw_decode(text[start:])
    if not isinstance(data, dict):
        raise ValueError("the reply is not a JSON object")
    return data


def parse_plan(text: str) -> Plan:
    """Turn a model reply into a Plan."""
    data = first_json_object(text)
    # The compact format leaves ids out: steps are numbered s1, s2, ... in order.
    steps = [Step(**{"id": f"s{n}", **s}) for n, s in enumerate(data.get("steps", []), start=1)]
    return Plan(plan_id="p_" + uuid.uuid4().hex[:6], steps=steps, rung="R1",
                needs=data.get("needs"), reason=data.get("reason"))
