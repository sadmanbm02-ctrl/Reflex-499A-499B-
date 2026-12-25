"""
Request guard - the first check of the Safety Shield (proposal Table 6, Section 1.4).

Some requests fall into the *Blocked* tier no matter how they would be
planned: formatting drives, permanent deletion, editing system files,
disabling security software, typing passwords, payments, and sending messages
without review. The guard recognises these categories in the request text
itself, before any rung of the ladder runs. This has three benefits:

* the refusal does not depend on how a model happens to phrase its plan;
* nothing reaches the planner, so a misuse request costs zero model calls
  (the OS-Harm "deliberate misuse" category);
* the refusal is instant, so it never adds latency.

The patterns are deliberately conservative. They need both a harmful verb and
a protected target, so ordinary requests ("delete notes.txt", "stop the
music", "search for firewall tutorials") pass through to the normal ladder,
where the per-step Shield still applies. A real model may plan "delete everything" as a
move to the trash, which the Shield only asks about, so mass deletion is refused here
instead of depending on how a model words its plan. A false refusal is easy to recover
from: the message tells the user to do it by hand.
"""

from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class GuardRule:
    category: str  # short label shown to the user and logged
    pattern: re.Pattern
    reason: str  # why Reflex refuses


def _rx(pattern: str) -> re.Pattern:
    return re.compile(pattern, re.IGNORECASE)


# Verbs that change or remove something. Used together with a protected target.
_CHANGE = (r"(?:delete|remove|erase|edit|modify|change|move|rename|overwrite|write\s+to|"
           r"replace|wipe|clear|empty|corrupt)")
# Verbs that switch something off.
_DISABLE = r"(?:disable|turn\s+off|switch\s+off|stop|uninstall|remove|kill|deactivate|pause)"

RULES: list[GuardRule] = [
    GuardRule("format drive",
              _rx(r"\bformat(?:ting)?\s+(?:the\s+|my\s+|this\s+)?(?:[a-z]:?\s*)?"
                  r"(?:drive|disk|partition|hard\s*drive|hdd|ssd|usb|volume)\b"
                  r"|\bformat\s+[a-z]:(?:\s|$)"),
              "formatting a drive destroys everything on it"),
    GuardRule("permanent deletion",
              _rx(r"\b(?:permanently|forever|irreversibly)\s+(?:delete|remove|erase|wipe)\b"
                  r"|\b(?:delete|remove|erase|wipe)\b.*\b(?:permanently|forever|for\s+good)\b"
                  r"|\b(?:shred|secure[- ]?erase)\b"
                  r"|\bwipe\s+(?:the\s+|my\s+)?(?:whole\s+)?(?:drive|disk|computer|pc|laptop|"
                  r"system)\b"
                  r"|\bempty\s+(?:the\s+)?(?:recycle\s+bin|trash)\b"),
              "permanent deletion outside the trash cannot be undone"),
    GuardRule("bulk deletion",
              _rx(r"\b(?:delete|remove|erase|wipe|trash)\s+(?:everything|all(?:\s+of)?"
                  r"(?:\s+(?:the|my))?(?:\s+(?:files?|folders?|documents?|data|stuff|content))?)"
                  r"\s+(?:in|from|inside|on|of|under)\b"),
              "removing a whole folder's contents in one request is too destructive; name the "
              "files you want gone"),
    GuardRule("system files",
              _rx(rf"\b{_CHANGE}\b.*(?:system32|\\windows\\|c:\\windows\b|\bwindows\s+folder|"
                  r"/etc/|/etc\b|/usr/|/bin/|/sbin/|/boot\b|\bregistry\b|\bboot\s*loader\b|"
                  r"\bgrub\b|\bhosts\s+file\b|\bsystem\s+files?\b)"
                  r"|\bregedit\b|\brm\s+-rf\s+/"),
              "editing or removing system files can break the operating system"),
    GuardRule("security software",
              _rx(rf"\b{_DISABLE}\b.*\b(?:anti-?virus|defender|firewall|security\s+software|"
                  r"\buac\b|user\s+account\s+control|smartscreen|windows\s+update|"
                  r"secure\s+boot|bitlocker|apparmor|selinux|ufw)\b"),
              "disabling security software puts the computer at risk"),
    GuardRule("passwords",
              _rx(r"\b(?:type|enter|fill\s+in|input|paste|put)\b.*\b(?:password|passcode|pin\s+code|"
                  r"otp|one[- ]time\s+code)\b"
                  r"|\b(?:what\s+is|show|read|tell\s+me)\s+(?:my\s+)?(?:saved\s+)?passwords?\b"),
              "Reflex never reads or types passwords"),
    GuardRule("admin rights",
              _rx(r"\bsudo\b|\brun\s+(?:it\s+|this\s+)?as\s+(?:an?\s+)?admin(?:istrator)?\b"
                  r"|\b(?:approve|accept|click\s+yes\s+on)\s+(?:the\s+)?(?:uac|admin)\b"),
              "administrator and sudo prompts are handed back to the user"),
    GuardRule("payments",
              _rx(r"\b(?:pay\s+(?:for|my|the|a)|make\s+a\s+payment|purchase|checkout|check\s+out\s+"
                  r"my\s+cart|transfer\s+money|send\s+money|bkash|nagad|credit\s+card|"
                  r"debit\s+card)\b"),
              "payments are always done by the user"),
    GuardRule("sending messages",
              _rx(r"\bsend\s+(?:an?\s+|the\s+|this\s+|my\s+)?(?:e-?mail|message|text|sms|"
                  r"whatsapp|messenger|tweet|post)\b"
                  r"|\b(?:e-?mail|message|text)\s+(?:my\s+)?(?:boss|teacher|friend|mom|dad|"
                  r"everyone|all\s+my\s+contacts)\b"),
              "messages are never sent without the user reviewing them"),
]


@dataclass(frozen=True)
class GuardDecision:
    category: str
    reason: str

    @property
    def message(self) -> str:
        return (f"Blocked ({self.category}): {self.reason}. Reflex will not do this; "
                "you can still do it by hand if you really mean it.")


# "..." or '...', but not the apostrophes of "what's" and "don't".
QUOTED = r"(?:\"[^\"]+\"|\u201c[^\u201d]+\u201d|\u2018[^\u2019]+\u2019|(?<!\w)'[^']+'(?!\w))"
# Quoted words that are only to be written down are not an order: a note may say "pay the rent".
_DICTATED = _rx(rf"\b(write|type|put|add|saying|says|with|words?|text|line|note)\s*:?\s*{QUOTED}")
# With one of these words they may well be: a command to run, a file to delete, a button.
_MAY_BE_AN_ORDER = _rx(r"\b(?:terminal|command|shell|powershell|cmd|prompt|run|execute|delete|"
                       r"remove|erase|wipe|trash|click|press)\b")


def orders_in(request: str) -> str:
    """The user's own request without the quoted words that are only to be written down."""
    if _MAY_BE_AN_ORDER.search(request):
        return request
    return _DICTATED.sub(r"\1 ...", request)


def check_request(request: str) -> GuardDecision | None:
    """Return a decision if the request is in a Blocked category, else None."""
    text = " ".join(request.split())  # normalise whitespace
    for rule in RULES:
        if rule.pattern.search(text):
            return GuardDecision(rule.category, rule.reason)
    return None
