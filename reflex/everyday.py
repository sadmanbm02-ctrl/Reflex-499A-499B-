"""
Everyday sentences that need no AI model.

People ask for the same thing in many ways: "turn the sound off", "sound off", "switch off the
speakers". Each row below holds the ways to ask for one built-in skill (memory/builtin_skills.py).
The whole sentence has to fit: "mute chrome" and "turn off the wifi in 10 minutes" mean something
else and go on to the planner, like every sentence that is not here. An app is opened only if
there is one with exactly this name.

Several of them in one sentence ("mute the sound and open Word and Excel") are done one after the
other as one request, if every part fits; else the planner gets the whole sentence.

Only ways to say things are here. What is run, asked, checked and undone is the same as for any
other skill.
"""

from __future__ import annotations

import re
from typing import Any

from reflex.memory.skills import Skill, SkillMatch, SkillStore, normalize_request
from reflex.workshop import _EXT, MAKE, OPEN_IT, ROWS

_THE = r"(?:(?:the|my|your|this) )?"
_PC = rf"{_THE}(?:pc|computer|laptop|machine|system|device)"
_OWN = r"(?:(?:pc|computer|laptop|system|speaker) )?"
_SOUND = (rf"{_THE}{_OWN}(?:sound|volume|audio|speakers?)"
          rf"(?: (?:on|of|from) (?:{_PC}|{_THE}speakers?))?")
_SCREEN = rf"{_THE}{_OWN}(?:screen|display|monitor)"
_LIGHT = (rf"{_THE}{_OWN}(?:(?:screen|display|monitor) )?brightness"
          rf"(?: (?:on|of) (?:{_SCREEN}|{_PC}))?")
_WIFI = rf"{_THE}wi-?\s?fi(?: on {_PC})?"
_BLUETOOTH = rf"{_THE}bluetooth(?: on {_PC})?"
_DARK, _BRIGHT = rf"{_THE}dark (?:mode|theme)", rf"{_THE}light (?:mode|theme)"
_SAVER = (rf"{_THE}(?:(?:battery|power|energy)[ -]?sav(?:er|ing)(?: mode)?|low power mode)")
_USE = r"(?:(?:use|go to|go|switch to|change to|set) )?"
_LEVEL = r"(?P<level>100|\d{1,2}) ?(?:%|percent|per cent)?"
_BY = r"(?: (?:by )?(?P<by>\d{1,2}) ?(?:%|percent|per cent)?)?"
_BIT = r"(?: (?:a (?:little|bit|little bit|tad|lot)|slightly|some|more|even more))?"
_NOW = r"(?: (?:right )?now)?"
_LEFT = r"(?: (?:left|available|free|remaining))?"
_EATS = r"(?:using|eating|taking|hogging)(?: up)?(?: all| most| so much| a lot)?(?: of)?"
_APPS = r"(?:apps?|programs?|applications?|process(?:es)?)"
_FOLDER = "downloads|documents|desktop|pictures|music|videos"
# the words notify.timer takes, and the two that people say instead of a number
_IN = (r"(?P<time>\d{1,3}(?:\.5)? ?(?:seconds?|minutes?|hours?|secs?|mins?|hrs?)|half an hour|"
       r"an hour)")
_AT = r"(?P<time>\d{1,2}(?::[0-5]\d)? ?[ap]\.?m\.?|\d{1,2}:[0-5]\d|noon|midnight)"
_WHAT = r"(?P<what>.+)"
# a second task, or a day: work for the planner
_MORE = re.compile(r"\b(?:and|then|after|before|when|until|every|each|daily|tomorrow|tonight|"
                   r"(?:mon|tues|wednes|thurs|fri|satur|sun)days?)\b|[,;]", re.IGNORECASE)


def _switch(what: str, on: bool) -> str:
    word, verbs = ("on", "enable|activate") if on else ("off", "disable|deactivate")
    return (rf"(?:turn|switch|put|shut) (?:back )?{word} {what}|{what} {word}|(?:{verbs}) {what}|"
            rf"(?:turn|switch|put|shut) {what} (?:back )?{word}(?: again)?")


def _level(words: str, what: str, name: str, level: str, more: str, less: str) -> tuple:
    """The rows for the volume, or for the brightness."""
    full = r"(?:the )?(?:max|maximum|full|highest|loudest)(?: (?:level|volume|setting))?"
    half = "half"
    to = rf"(?:(?:set|put|turn|bring|make|change|adjust) )?{what} (?:up |down )?(?:to |at |on )?"
    return (
        (words, level, {}, rf"(?:(?:set|put|make|turn|keep) )?{what} (?:to |at |on )?{_LEVEL}"),
        (words, level, {}, rf"(?:change|adjust|turn|bring|raise|lower|increase|decrease|reduce)"
                           rf"(?: up| down)? {what} (?:up |down )?to {_LEVEL}"),
        (words, level, {"level": "100"}, rf"{to}{full}|{full} {what}"),
        (words, level, {"level": "50"}, rf"{to}{half}|{half} {what}"),
        (words, f"{name}_up", {"by": "10"},
         rf"(?:(?:turn|put|bring) {what} up|(?:turn|put|bring) up {what}|{what} up|"
         rf"(?:increase|raise|boost) {what}|{more}){_BIT}{_BY}"),
        (words, f"{name}_down", {"by": "10"},
         rf"(?:(?:turn|put|bring) {what} down|(?:turn|put|bring) down {what}|{what} down|"
         rf"(?:decrease|lower|reduce) {what}|{less}){_BIT}{_BY}"),
    )


# (words of which one must be in the sentence, built-in skill, slot values, ways to say it)
_ROWS: tuple[tuple[str, str, dict[str, str], str], ...] = (
    ("mute silence sound volume audio speaker speakers", "mute", {},
     rf"(?:mute|silence)(?: (?:{_SOUND}|{_PC}|everything|it))?|{_switch(_SOUND, False)}"),
    ("mute unmute sound volume audio speaker speakers", "unmute", {},
     rf"un-?mute(?: (?:{_SOUND}|{_PC}|everything|it))?|{_switch(_SOUND, True)}"),
    ("sound volume audio loud", "get_volume", {},
     rf"(?:what(?:'?s| is)|show(?: me)?|tell me) {_SOUND}(?: level| set to| at)?{_NOW}|"
     rf"how loud is (?:it|{_PC}|{_SOUND}){_NOW}|volume level"),
    *_level("sound volume audio speaker speakers louder quieter softer turn", _SOUND, "volume",
            "set_volume",
            rf"(?:make (?:it|{_SOUND}|{_PC}) )?(?:a (?:little |bit |little bit ))?louder|"
            r"turn it up",
            rf"(?:make (?:it|{_SOUND}|{_PC}) )?(?:a (?:little |bit |little bit ))?(?:quieter|"
            r"softer)|turn it down"),
    *_level("brightness brighter darker dimmer dim", _LIGHT, "brightness",
            "brightness_level",
            rf"(?:make (?:{_SCREEN} )?)?(?:a (?:little |bit |little bit ))?brighter|brighten "
            rf"(?:up )?{_SCREEN}",
            rf"(?:make {_SCREEN} )?(?:a (?:little |bit |little bit ))?(?:darker|dimmer)|dim "
            rf"{_SCREEN}"),
    ("brightness bright", "read_setting", {"setting": "brightness"},
     rf"(?:what(?:'?s| is)|show(?: me)?|tell me) {_LIGHT}(?: level| set to| at)?{_NOW}|"
     rf"how bright is {_SCREEN}{_NOW}"),
    ("dark light", "dark_mode_on", {},
     rf"{_switch(_DARK, True)}|{_USE}{_DARK}|go dark|{_switch(_BRIGHT, False)}|"
     rf"(?:set|change|switch) {_PC} to {_DARK}"),
    ("dark light", "dark_mode_off", {},
     rf"{_switch(_DARK, False)}|{_USE}{_BRIGHT}|{_switch(_BRIGHT, True)}|"
     rf"(?:set|change|switch) {_PC} to {_BRIGHT}"),
    ("dark", "read_setting", {"setting": "dark_mode"}, rf"is {_DARK} (?:on|off|enabled){_NOW}"),
    ("wifi wi", "wifi_on", {}, _switch(_WIFI, True)),
    ("wifi wi", "wifi_off", {}, _switch(_WIFI, False)),
    ("wifi wi", "read_setting", {"setting": "wifi"},
     rf"is {_WIFI} (?:(?:turned|switched) )?(?:on|off|enabled|disabled){_NOW}"),
    ("bluetooth", "bluetooth_on", {}, _switch(_BLUETOOTH, True)),
    ("bluetooth", "bluetooth_off", {}, _switch(_BLUETOOTH, False)),
    ("bluetooth", "read_setting", {"setting": "bluetooth"},
     rf"is {_BLUETOOTH} (?:(?:turned|switched) )?(?:on|off|enabled|disabled){_NOW}"),
    ("saver saving power", "set_mode", {"mode": "saver"},
     rf"{_switch(_SAVER, True)}|{_USE}{_SAVER}"),
    ("saver saving power balanced", "set_mode", {"mode": "balanced"},
     rf"{_switch(_SAVER, False)}|{_USE}{_THE}balanced(?: power)? mode"),
    ("performance", "set_mode", {"mode": "performance"},
     rf"{_USE}{_THE}(?:(?:best|high|maximum|full) performance(?: mode)?|performance mode)"),
    ("mode", "read_setting", {"setting": "power_mode"},
     rf"(?:what|which)(?:'?s| is)? {_THE}power mode(?: is (?:on|it|this))?{_NOW}"),
    ("battery charging charged", "battery", {},
     rf"(?:(?:check|show(?: me)?|what(?:'?s| is)) )?{_THE}{_OWN}battery(?: (?:level|status|"
     rf"percentage|life|charge))?{_LEFT}(?: at)?{_NOW}|"
     rf"how much (?:battery|charge)(?: life)?(?: (?:is|do i have|have i got|is there))?{_LEFT}|"
     rf"how (?:full|charged) is {_THE}{_OWN}battery|"
     rf"is (?:{_PC}|{_THE}{_OWN}battery|it) (?:charging|charged|plugged in){_NOW}"),
    ("lock", "lock_screen", {}, rf"lock(?: up)?(?: (?:{_SCREEN}|{_PC}|it))?{_NOW}"),
    ("sleep suspend", "sleep_now", {},
     rf"(?:go to )?sleep|(?:sleep|suspend) {_PC}|(?:put|send) {_PC} (?:to sleep|in sleep mode)"),
    ("shut shutdown power turn switch", "shut_down_now", {},
     rf"(?:shut ?down|power off)(?: {_PC})?{_NOW}|(?:turn|switch) off {_PC}{_NOW}|"
     rf"(?:shut|power|turn|switch) {_PC} (?:down|off){_NOW}"),
    ("restart reboot", "restart_now", {}, rf"(?:restart|reboot)(?: {_PC})?{_NOW}"),
    ("screenshot screen screengrab", "screenshot", {},
     rf"(?:(?:take|make|grab|get|capture|save)(?: me)? )?(?:a |another )?screen ?(?:shot|grab)"
     rf"(?: of (?:{_SCREEN}|{_PC}|this))?{_NOW}|screenshot (?:this|{_SCREEN})|"
     rf"(?:capture|save) {_SCREEN}|take a (?:picture|photo|image) of {_SCREEN}|print ?screen"),
    ("time date day today", "clock", {},
     rf"(?:what(?:'?s| is)|(?:tell|show|give) me) (?:the (?:current |exact )?(?:time|date)|"
     rf"today'?s date|the date today){_NOW}|what time (?:is it|it is){_NOW}|"
     rf"what (?:day|date)(?: of the week)? is (?:it|today)(?: today)?|time|date|today'?s date"),
    ("ram memory", "ram_usage", {},
     rf"what(?:'?s| is) {_EATS} {_THE}(?:ram|memory)|(?:which|what) {_APPS} (?:is|are) {_EATS} "
     rf"(?:the most )?{_THE}(?:ram|memory)|(?:which|what) {_APPS} uses? (?:the )?most (?:ram|"
     rf"memory)|(?:(?:show|check)(?: me)? )?{_THE}(?:ram|memory) usage"),
    ("cpu processor", "cpu_usage", {},
     rf"what(?:'?s| is) {_EATS} {_THE}(?:cpu|processor)|(?:which|what) {_APPS} (?:is|are) {_EATS} "
     rf"(?:the most )?{_THE}(?:cpu|processor)|(?:which|what) {_APPS} uses? (?:the )?most cpu|"
     rf"(?:(?:show|check)(?: me)? )?{_THE}(?:cpu|processor) usage"),
    ("space storage full", "system_status", {},
     rf"how much (?:(?:disk|free|storage|drive) )?(?:space|storage)(?: (?:do i have|is|is there|"
     rf"have i got))?{_LEFT}(?: on (?:{_PC}|{_THE}(?:disk|drive)))?|"
     rf"(?:(?:show|check)(?: me)? )?{_THE}(?:disk|storage|free) space|"
     rf"how full is {_THE}(?:disk|drive|hard drive|storage|ssd)"),
    ("ip", "ip_address", {},
     rf"(?:(?:what(?:'?s| is)|(?:show|tell|give)(?: me)?) )?{_THE}(?:local )?ip(?: address)?"),
    ("running open", "running_apps", {},
     rf"(?:what|which) {_APPS}(?: (?:is|are))? (?:running|open){_NOW}|what(?:'?s| is) (?:running|"
     rf"open)(?: on {_PC})?{_NOW}|(?:list|show)(?: me)? (?:all )?{_THE}(?:running|open) {_APPS}"),
    ("windows", "open_windows", {},
     rf"(?:what|which) windows(?: are)? open{_NOW}|(?:list|show)(?: me)? (?:all )?{_THE}"
     rf"(?:open )?windows"),
    ("desktop everything windows", "show_desktop", {},
     r"(?:show|go to)(?: me)? the desktop|minimi[sz]e (?:everything|all(?: (?:the |my )?"
     r"(?:open )?windows)?)"),
    ("clipboard", "read_clipboard", {},
     r"what(?:'?s| is) (?:on|in) (?:the|my) clipboard|(?:show|read)(?: me)? (?:the|my) clipboard"),
    (_FOLDER.replace("|", " "), "show_folder", {},
     rf"(?:open|show)(?: me)? {_THE}(?P<folder>{_FOLDER}) folder|"
     r"(?:open|show me) my (?P<folder2>downloads|documents|pictures|music|videos)|"
     r"open (?P<folder3>downloads|documents)"),
    ("timer alarm reminder countdown", "remind", {"what": "Time is up"},
     rf"(?:(?:set|start|create|make|give me)(?: me)? )?(?:a |an |the )?(?:timer|alarm|reminder|"
     rf"countdown) (?:for |in |of )?{_IN}"),
    ("timer alarm reminder countdown", "remind", {"what": "Time is up"},
     rf"(?:(?:set|start|create|make|give me)(?: me)? )?(?:a |an |the )?(?:timer|alarm|reminder) "
     rf"(?:for |at )?{_AT}"),
    ("timer", "remind", {"what": "Time is up"},
     rf"(?:(?:set|start|create|make)(?: me)? )?(?:a )?{_IN.replace(' ?', '[ -]?', 1)} timer"),
    ("wake", "remind", {"what": "Wake up"}, rf"wake me(?: up)? in {_IN}"),
    ("wake", "remind", {"what": "Wake up"}, rf"wake me(?: up)? at {_AT}"),
    ("remind", "remind", {}, rf"remind me in {_IN} (?:to|about|that) {_WHAT}"),
    ("remind", "remind", {}, rf"remind me at {_AT} (?:to|about|that) {_WHAT}"),
    ("remind", "remind", {}, rf"remind me (?:to|about|that) {_WHAT} in {_IN}"),
    ("remind", "remind", {}, rf"remind me (?:to|about|that) {_WHAT} at {_AT}"),
    ("search google look", "search_web", {},
     rf"search (?:the )?(?:web|internet|net|google) for {_WHAT}"),
    ("search look", "search_web", {},
     rf"(?:search(?: for)?|look up) {_WHAT} (?:online|on (?:the )?(?:web|internet|net|google))"),
    *ROWS,  # PDFs and photos
)

# not "my": "open my journal" is a file of the user, also if there is an app called Journal
_NAME = r"(?:the )?(?P<app>\w[\w .+&'-]{0,40}?)(?: (?:app|application|program))?"
_ADDRESS = (r"(?P<site>https?://\S+|www\.\S+|(?:[\w-]+\.)+(?:com|org|net|edu|gov|io|dev|ai|co|info|bd|"
            r"uk|in|us|eu|de|ca|au)(?:/\S*)?)")
_IN_BROWSER = r"(?: in (?:the |my )?(?:web )?browser)?"
# an app with the same name comes first
_SITES = {"youtube": "youtube.com", "google": "google.com", "gmail": "mail.google.com",
          "google drive": "drive.google.com", "google docs": "docs.google.com",
          "google maps": "maps.google.com", "google translate": "translate.google.com",
          "google scholar": "scholar.google.com", "facebook": "facebook.com",
          "instagram": "instagram.com", "whatsapp": "web.whatsapp.com", "linkedin": "linkedin.com",
          "twitter": "x.com", "reddit": "reddit.com", "wikipedia": "wikipedia.org",
          "github": "github.com", "stack overflow": "stackoverflow.com", "kaggle": "kaggle.com",
          "hugging face": "huggingface.co", "chatgpt": "chatgpt.com", "netflix": "netflix.com",
          "amazon": "amazon.com"}
_APP_ROWS = (  # built-in skill, slot values, ways to say it
    ("start_app", {}, rf"(?:open|start|launch|run)(?: up)? {_NAME}"),
    ("quit_app", {}, rf"(?:close|quit|exit) {_NAME}"),
    ("arrange_app", {"how": "minimize"}, rf"minimi[sz]e {_NAME}"),
    ("arrange_app", {"how": "maximize"}, rf"maximi[sz]e {_NAME}"),
    ("arrange_app", {"how": "focus"}, rf"(?:switch|go|change) to {_NAME}"),
    ("arrange_app", {"how": "focus"}, rf"bring {_NAME} to (?:the )?front"),
)


_TELL_ME = re.compile(r"^(?:show|tell)(?: me)? (?=(?:what|which|how)\b)", re.IGNORECASE)


def _fits(pattern: str, text: str) -> re.Match | None:
    return re.fullmatch(pattern, text, re.IGNORECASE)


def _said(text: str, ctx) -> tuple[str, dict[str, Any]] | None:
    """(built-in skill, slot values) for an everyday sentence."""
    text = _TELL_ME.sub("", text)
    words = set(re.findall(r"[a-z]+", text.lower()))
    for need, name, values, pattern in _ROWS:
        if words.isdisjoint(need.split()) or not (m := _fits(pattern, text)):
            continue
        said = {k.rstrip("23"): v for k, v in m.groupdict().items() if v}
        if _MORE.search(said.get("what", "")):
            return None
        if "time" in said:
            said["time"] = {"half an hour": "30 minutes", "an hour": "1 hour"}.get(
                said["time"].lower(), said["time"].replace("-", " "))
        return name, values | said
    if m := _fits(rf"(?:open|go to|visit|show me) {_ADDRESS}{_IN_BROWSER}", text):
        return "go_to_site", {"site": m["site"]}
    for name, values, pattern in _APP_ROWS:
        if (m := _fits(pattern, text)) and ctx.adapter.has_app(m["app"]):
            return name, values | {"app": m["app"]}
    if m := _fits(rf"(?:open|go to|visit) (?P<name>[a-z ]+?)(?: website)?{_IN_BROWSER}", text):
        if site := _SITES.get(m["name"].lower()):
            return "go_to_site", {"site": site}
    if re.match(r"(?:move|copy|put)\b.* (?:from|in|on|inside) ", text, re.IGNORECASE):
        from reflex.rules import files_to

        return files_to(text, ctx)
    return None


_JOIN = re.compile(r",? (?:and then|and also|and|then) |, ", re.IGNORECASE)
# the verb that "Excel" leaves out in "open Word and Excel"
_VERB = re.compile(r"(?:open|start|launch|run|close|quit|exit|minimi[sz]e|maximi[sz]e|mute|visit|"
                   r"go to|show(?: me)?|(?:turn|switch) (?:on|off|up|down))\b ", re.IGNORECASE)
_MOST = 8  # parts in one sentence
_MOVES = {"move_files", "copy_files"}
# Neighbours that have nothing in common run at the same time, all others one after the other:
# things that open, and settings of different things.
_OPENS = {"start_app", "go_to_site", "show_folder"}
_SETS = {"set_volume": "sound", "volume_up": "sound", "volume_down": "sound", "mute": "sound",
         "unmute": "sound", "dark_mode_on": "colours", "dark_mode_off": "colours",
         "wifi_on": "wifi", "wifi_off": "wifi", "bluetooth_on": "bt", "bluetooth_off": "bt"}


def parts(text: str, ctx) -> list[tuple[str, dict[str, Any]]]:
    """(built-in skill, slot values) for each part of an everyday sentence; none if one part is
    something else."""
    if one := _said(text, ctx):
        return [one]
    cuts = [0, *(c for m in _JOIN.finditer(text) for c in m.span()), len(text)]
    spans, found, verb = list(zip(cuts[::2], cuts[1::2], strict=True)), [], ""
    if len(spans) > _MOST:
        return []
    while spans:
        # the "and" in "merge a.pdf and b.pdf and open Downloads": the longest part that fits
        most = len(spans) if re.search(_EXT, text[spans[0][0]:], re.I) else 1
        for n in range(most, 0, -1):
            piece = text[spans[0][0]:spans[n - 1][1]]
            if one := _said(piece, ctx) or (_said(verb + piece, ctx) if verb else None):
                break
        if one is None and found and found[-1][0] in MAKE | _MOVES and OPEN_IT.fullmatch(piece):
            one = "open_made", {}
        spans = spans[n:]
        # "remind me at 5 to mute the sound and lock the screen": both may be meant for 5 o'clock
        if one is None or spans and one[1].get("what", "\n") in piece:
            return []
        verb = said[0] if (said := _VERB.match(piece)) else verb
        found.append(one)
    return found


def _with(name: str, others: set[str]) -> bool:
    return others | {name} <= _OPENS or (others | {name} <= _SETS.keys()
                                         and _SETS[name] not in {_SETS[o] for o in others})


def _together(asked: list[tuple[str, dict[str, Any]]], skills: SkillStore) -> Skill:
    """One skill for all parts: one run, one undo."""
    steps: list[dict[str, Any]] = []
    before: list[str] = []
    group: list[str] = []
    names: set[str] = set()
    for n, (name, values) in enumerate(asked):
        if not _with(name, names):
            before, group, names = group, [], set()
        names.add(name)
        for step in skills.get(name).to_plan(values).steps:
            for key, value in step.args.items():  # "$s1.paths" is now "$p1s1.paths"
                if str(value).startswith("$s"):
                    step.args[key] = f"$p{n + 1}{value[1:]}"
            steps.append(step.model_dump() | {"id": f"p{n + 1}{step.id}",
                                              "after": [f"p{n + 1}{a}" for a in step.after]
                                              or before})
            if name == "open_made":
                last, of = asked[n - 1]
                steps[-1]["args"] = {"path": of["dest"] if last in _MOVES
                                     else f"${before[-1]}.path"}
            group.append(steps[-1]["id"])
    return Skill(name=" + ".join(name for name, _ in asked), triggers=[], slots={}, steps=steps,
                 os_tags=[], state="builtin")


def apps_to_open(request: str, ctx) -> set[str]:
    """The apps an everyday sentence names: "please open Photos", "open Word and Excel"."""
    return {values["app"].lower() for name, values in parts(
        normalize_request(request).replace("\u2019", "'"), ctx) if name == "start_app"}


def everyday(request: str, ctx, skills: SkillStore) -> SkillMatch | None:
    """The built-in skill an everyday sentence asks for, with its slots filled."""
    found = parts(normalize_request(request).replace("\u2019", "'"), ctx)
    own = [skills.get(name) for name, _ in found]
    # the user may have named a skill of their own like this
    if not own or any(s is None or s.state != "builtin" or ctx.os_name not in s.os_tags
                      for s in own):
        return None
    return SkillMatch(own[0], found[0][1], 1.0, "everyday") if len(own) == 1 else SkillMatch(
        _together(found, skills), {}, 1.0, "everyday")
