"""Rules that start at a moment: "every weekday at 9 open Word", "when the battery is below 20%,
turn on battery saver", "when I plug in the charger, set balanced mode".

They live beside the rules for files (``reflex/rules.py``) and run in the same place. The sentence
is read by patterns. What a rule does is an everyday sentence (``reflex/everyday.py``) and maybe a
message, so a run needs no model. Nobody is asked while it runs: what would need a question is
refused when the rule is set up.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from reflex.core.schemas import Step

LATE = 3600  # seconds. A time missed by less (the PC slept, Reflex was closed) is made up for
SURE = 3  # percent the battery has to recover before it can be low again

_DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
_DAY = r"(?:mon|tues|wednes|thurs|fri|satur|sun)day"
_ALL = r"(?:every|each)"
_ON = (rf"(?P<days>{_ALL} ?day|daily|(?:(?:{_ALL}|on|at) )?(?:week|work|working )days?|"
       rf"(?:{_ALL}|on|at) (?:the )?weekends?|{_ALL} (?:morning|afternoon|evening|night)|"
       rf"(?:{_ALL} {_DAY}|(?:on )?{_DAY}s)(?:(?:,? and|,) (?:{_ALL} |on )?{_DAY}s?)*)")
_AT = (r"(?:at )?(?P<hour>\d{1,2})(?:[:.](?P<minute>[0-5]\d))?"
       r"(?: ?(?P<half>[ap])\.?m\.?| o'?clock)?")
_NAMED = {"noon": "12:00", "midday": "12:00", "midnight": "00:00"}
_CLOCK = rf"(?:{_AT}|at (?P<named>{'|'.join(_NAMED)}))"
_OFTEN = (rf"(?:{_ALL} (?:(?P<count>\d+|half an|half|two|three) )?(?P<unit>minute|hour)s?|hourly)")
_IF = r"(?:when(?:ever)?|if|as soon as|once|(?:every|each|any) ?time)"
_BATTERY = (rf"{_IF} (?:the |my )?(?:laptop(?:'s)? )?battery(?: level| charge)? "
            r"(?:(?:is|gets|goes|falls|drops|runs|reaches|hits|rises) )?(?:down |up )?(?:to )?"
            r"(?:(?P<low>low|(?:almost |nearly )?empty)|(?P<full>full(?:y charged)?|charged)|"
            r"(?P<side>below|under|less than|lower than|above|over|more than|higher than)? ?"
            r"(?P<percent>\d{1,3}) ?(?:%|percent)?(?: or (?:less|lower|below))?)")
_PC = r"(?:charger|power(?: cable)?|laptop|pc|computer|cable)"
_IN = (rf"{_IF} (?:i (?:plug in|connect) (?:the |my )?{_PC}|i plug (?:the |my )?{_PC} in|"
       rf"(?:the |my )?{_PC} (?:(?:is|gets) (?:plugged in|connected)|(?:is|starts) charging))")
_OUT = (rf"{_IF} (?:i (?:unplug|disconnect|take out|pull out) (?:the |my )?{_PC}|(?:the |my )?"
        rf"{_PC} (?:(?:is|gets) (?:unplugged|disconnected)|(?:is|runs|goes) on battery))")
_EVENTS = [rf"(?P<clock>{_CLOCK}),? {_ON}", rf"{_ON}(?:,? (?P<clock>{_CLOCK}))?",
           rf"(?P<often>{_OFTEN})", _BATTERY, rf"(?P<plugged>{_IN})", rf"(?P<unplugged>{_OUT})"]
_TELL = (r"(?:(?P<first>.+?),? (?:and then|and|then) )?(?:please )?"
         r"(?:tell|remind|notify|alert|warn) me(?:,? (?:to|that|about))? (?P<what>.+)")
_ALSO = (r"(?:activate|brighten|check|decrease|dim|disable|enable|go|hibernate|hide|increase|"
         r"launch|lower|maximi[sz]e|minimi[sz]e|quit|raise|reboot|restart|search|shut|sleep|switch|take|"
         r"unmute|visit)\b")
_MAYBE = re.compile(r"\b(?:every|each|daily|hourly|weekends|\w+days)\b|"
                    r"\b(?:when\w*|if|as soon as|once|time)\b.*(?:battery|charg|plug|connect)",
                    re.I)


@dataclass
class Moment:
    """When, and what to do then."""

    do: str  # an everyday sentence: "open Word and my downloads folder"
    tell: str = ""  # a message for the person
    at: str = ""  # "09:00"
    days: list[int] = field(default_factory=list)  # 0 is Monday
    minutes: int = 0  # every so many minutes
    power: str = ""  # "below", "above", "plugged", "unplugged"
    percent: int = 0

    def when(self) -> str:
        if self.minutes:
            return "every hour" if self.minutes == 60 else f"every {self.minutes} minutes"
        if self.power in ("below", "above"):
            return ("when the battery is full" if self.percent == 100 else
                    f"when the battery is {self.power} {self.percent}%")
        if self.power:
            return f"when the charger is {self.power}" + (" in" if self.power == "plugged" else "")
        days = {(0, 1, 2, 3, 4): "weekday", tuple(range(7)): "day"}.get(
            tuple(self.days)) or " and ".join(_DAYS[d] for d in self.days)
        return f"every {days} at {self.at}"

    def then(self) -> str:
        return " and ".join(filter(None, [self.do, self.tell and f'tell you "{self.tell}"']))

    def steps(self, ctx) -> list[Step]:
        """None, if it asks for something that is not an everyday thing."""
        from reflex.everyday import everyday
        from reflex.memory.builtin_skills import BUILTIN_SKILLS

        steps: list[Step] = []
        if self.do:
            found = everyday(self.do, ctx, {skill.name: skill for skill in BUILTIN_SKILLS})
            if found is None:
                return []
            steps = found.skill.to_plan(found.values).steps
        if self.tell:
            steps.append(Step(id="tell", tool="notify.send", after=[s.id for s in steps],
                              args={"message": self.tell}))
        return steps

    def after(self, now: datetime) -> datetime:
        """The next time."""
        if self.minutes:
            return now + timedelta(minutes=self.minutes)
        hour, minute = map(int, self.at.split(":"))
        then = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
        while then <= now or then.weekday() not in self.days:
            then += timedelta(days=1)
        return then

    def holds(self, battery: dict) -> bool | None:
        """Is it so now? None: neither clearly so nor clearly over, so nothing changes."""
        level, plugged = battery["percent"], bool(battery["plugged_in"])
        if self.power in ("plugged", "unplugged"):
            return plugged is (self.power == "plugged")
        if self.power == "below":  # a charger has done already what the rule warns about
            over = plugged or level >= self.percent + SURE
            return False if over else level < self.percent or None
        return (False if not plugged or level <= self.percent - SURE
                else level >= self.percent or None)


def understand(request: str) -> Moment | str | None:
    """The rule in a sentence, the reason why there is none, or None: it is about no moment."""
    if not _MAYBE.search(request):
        return None
    text = " ".join(request.replace("\u2019", "'").split()).rstrip(" .!?")
    text = re.sub(r"^(?:(?:please|from now on|(?:can|could) you|i want you to),? )+", "", text,
                  flags=re.I)
    # "remind me every hour to stretch" is "every hour remind me to stretch"
    for event in _EVENTS:
        for form in (rf"{event}(?:,? then|,)? (?P<do>.+)", rf"(?P<do>.+?),? {event}",
                     rf"(?P<verb>remind|tell) me {event} (?P<rest>(?:to|that) .+)"):
            if found := re.fullmatch(form, text, re.I):
                return _read({k: v for k, v in found.groupdict().items() if v})
    return None


def _read(said: dict[str, str]) -> Moment | str | None:
    from reflex.rules import _ORDERS

    do = said.get("do") or f"remind me {said['rest']}"
    if not re.match(rf"{_ORDERS}|{_ALSO}", do, re.I):
        return None  # "every day is a gift"
    if told := re.fullmatch(_TELL, do, re.I):
        what = told["what"].strip('"')
        rule = Moment(do=told["first"] or "", tell=what[0].upper() + what[1:])
    else:
        rule = Moment(do=do)
    if "plugged" in said or "unplugged" in said:
        rule.power = "plugged" if "plugged" in said else "unplugged"
    elif "low" in said or "full" in said or "percent" in said:
        above = said.get("side", "").lower() in ("above", "over", "more than", "higher than")
        rule.power = "above" if above or "full" in said else "below"
        rule.percent = 20 if "low" in said else 100 if "full" in said else int(said["percent"])
        if not 0 < rule.percent <= 100:
            return "The battery has between 1 and 100 percent."
    elif "often" in said:
        count = said.get("count", "1").lower()
        count = {"half": 0.5, "half an": 0.5, "two": 2, "three": 3}.get(count) or int(count)
        rule.minutes = int(count * (1 if said.get("unit", "hour").lower() == "minute" else 60))
        if not 5 <= rule.minutes <= 24 * 60:
            return "A rule can run every 5 minutes at most, and at least once a day."
    else:
        rule.days, days = _days(said["days"].lower()), said["days"].lower()
        if "clock" not in said:
            return f'Say the time too, for example: "{said["days"]} at 8:30, {do}".'
        if "named" in said:
            rule.at = _NAMED[said["named"].lower()]
            return rule
        hour, half = int(said["hour"]), said.get("half", "").lower()
        half = half or ("a" if "morning" in days else
                        "p" if re.search("afternoon|evening|night", days) and hour < 12 else "")
        if hour > (12 if said.get("half") else 23) or said.get("half") and not hour:
            return f'I do not know the time "{said["clock"]}".'
        if not half and 1 <= hour <= 6:  # five in the morning or in the afternoon?
            return f'Say "{hour} am" or "{hour} pm", so that I take the right one.'
        if half and hour <= 12:
            hour = hour % 12 + (12 if half == "p" else 0)
        rule.at = f"{hour:02}:{said.get('minute', '00')}"
    return rule


def _days(said: str) -> list[int]:
    if named := [n for n, day in enumerate(_DAYS) if day.lower() in said]:
        return named
    return ([5, 6] if "weekend" in said else
            [0, 1, 2, 3, 4] if re.search(r"week|work", said) else [*range(7)])


def cannot(rule: Moment, ctx) -> str:
    """Why this rule cannot be set up here, or ""."""
    from reflex.safety.policy import Risk, SafetyShield
    from reflex.tools.registry import REGISTRY

    if rule.power and not ctx.adapter.battery():
        return "This computer has no battery."
    if not (steps := rule.steps(ctx)):
        return (f'A rule cannot do this by itself: "{rule.do}". It can open an app, a folder or a '
                "website, change the sound, the brightness, dark mode or the power mode, and tell "
                "you something.")
    shield = SafetyShield(ctx)
    for step in steps:
        tool = REGISTRY[step.tool]
        if why := tool.cannot and tool.cannot(tool.args_model(**step.args), ctx):
            return why
        decision = shield.check_step(step.tool, step.args, rule.do)
        if decision.tier is not Risk.SAFE:  # when the rule runs there is nobody to ask
            return ("A rule runs without asking, and this is something I always ask about: "
                    f"{decision.reason}.")
    return ""


def due(rules: list, db, ctx, now: datetime):
    """The first rule whose moment has come. It is claimed in the database first, so that it runs
    once, also when the window and ``reflex watch`` are both open."""
    battery = None
    for saved in rules:
        rule, stamp = saved.rule, now.timestamp()
        row = db.query("SELECT at FROM rule_next WHERE rule_id=?", (saved.id,))
        if rule.power:
            battery = battery or ctx.adapter.battery()
            holds = rule.holds(battery) if battery else None
            # at: 1 after it ran, until the battery or the charger has changed back
            new = 1.0 if holds else 0.0
            first = new if rule.power in ("plugged", "unplugged") else 0.0
            ready = holds is not None and row and row[0]["at"] != new
        else:
            first = new = rule.after(now).timestamp()
            ready = bool(row) and stamp >= row[0]["at"]
        if not row:
            db.execute("INSERT OR IGNORE INTO rule_next VALUES (?,?)", (saved.id, first))
        elif ready and db.execute("UPDATE rule_next SET at=? WHERE rule_id=? AND at=?",
                                  (new, saved.id, row[0]["at"])).rowcount == 1:
            if new == 1.0 if rule.power else stamp - row[0]["at"] <= LATE:
                return saved
    return None
