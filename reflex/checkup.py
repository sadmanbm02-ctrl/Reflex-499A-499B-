"""
PC Doctor: from what was measured to one cause and one repair.

The table of docs/PC_DOCTOR.md as code, without any access to the computer: the adapters measure
(``Adapter.facts``), this file decides, and the router asks, repairs and looks again.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import Any

from reflex.probes import SIGN_IN

BUSY = 0.85  # of the whole processor
MOST_OF_IT = 0.5  # one program causes at least this part of a busy processor
LOW_MEMORY = 0.10
LOW_DISK, LOW_DISK_GB = 0.05, 10.0
QUIET = 5  # a volume below this is not heard
VOLUME = 40

Facts = dict[str, Any]


@dataclass(frozen=True)
class Finding:
    """One line of the table. ``id`` is "ok" when nothing is wrong, "" when no line applies."""

    id: str
    says: str  # what is wrong
    tool: str = ""  # the repair, or "" when a person has to do it
    args: tuple = ()
    offer: str = ""  # the question: "turn the Wi-Fi on"
    did: str = ""  # the report: "I turned the Wi-Fi on."
    undo: bool = True  # False: a closed program does not come back
    repairs: bool = True  # False: it only opens something for the person (the sign-in page)


def symptom(area: str, facts: Facts) -> bool | None:
    """Is the problem there? None: it cannot be measured (Reflex cannot hear)."""
    if area == "internet":
        return None if facts["page"] is None else facts["page"] != "ok"
    if area == "slow":
        return _busy(facts) or _memory_full(facts) or _disk_full(facts)
    return None


def _busy(facts: Facts) -> bool:
    return bool(facts["load"]) and min(facts["load"]) >= BUSY


def _memory_full(facts: Facts) -> bool:
    return facts["memory_free"] < LOW_MEMORY


def _disk_full(facts: Facts) -> bool:
    return facts["disk_free"] < LOW_DISK or facts["disk_free_gb"] < LOW_DISK_GB


def _internet(f: Facts) -> Iterator[Finding]:
    if f["page"] == "ok":
        yield Finding("ok", f"The internet works: a page loaded in {f['ms'] / 1000:.2f} s. "
                            "I did not measure the speed.")
        return
    if f["wifi"] is False and f["way_out"] is False:
        yield Finding("I1", "The Wi-Fi is off.", "settings.set_wifi", (("enabled", True),),
                      "turn the Wi-Fi on", "I turned the Wi-Fi on.")
    if f["wifi"] is not False and f["way_out"] is False:
        how = ("Plug in the network cable." if f["wifi"] is None else
               "Choose your network in the Wi-Fi menu next to the clock.")
        yield Finding("I2", f"This computer is not connected to a network. {how}")
    if f["proxy"] and f["proxy_answers"] is False and f["direct"] == "ok":
        yield Finding("I3", f"The internet settings send every program to the proxy {f['proxy']}, "
                            "which does not answer. Without it a page loads.",
                      "settings.set_proxy", (("enabled", False),), "turn the proxy off",
                      "I turned the proxy off.")
    if f["names"] is False and f["address"]:
        yield Finding("I4", "The connection is there, but names of websites are not found (DNS). "
                            "Restart the router; if that does not help, ask the provider.")
    if "changed" in (f["page"], f["direct"]):
        yield Finding("I5", "This network wants you to sign in first.", "web.open_url",
                      (("url", SIGN_IN),), "open its sign-in page",
                      "I opened the sign-in page. Sign in there, then try again.", repairs=False)
    if f["way_out"] and f["address"] is False and f["names"] is not None:
        yield Finding("I6", "This computer is connected, but nothing on the internet answers. "
                            "Restart the router; if that does not help, the provider has a fault.")
    hints = [f"it uses the proxy {f['proxy']}"] * bool(f["proxy"])
    hints += [f"a proxy script sets the way ({f['script']})"] * bool(f["script"])
    yield Finding("", "No page loads, and I did not find the cause."
                      + (f" What may matter: {', '.join(hints)}." if hints else
                         " A firewall, a VPN or a security program may block it."))


def _sound(f: Facts) -> Iterator[Finding]:
    if f["device"] == "":
        yield Finding("S1", "Windows sees no speaker or headphones. Plug them in or connect them, "
                            "then ask again.")
        return
    if f["muted"]:
        yield Finding("S2", "The sound is muted.", "settings.mute", (("muted", False),),
                      "unmute the sound", "I unmuted the sound.")
    if f["volume"] is not None and f["volume"] < QUIET:
        yield Finding("S3", f"The volume is at {f['volume']}%.", "settings.set_volume",
                      (("level", VOLUME),), f"set the volume to {VOLUME}%",
                      f"I set the volume to {VOLUME}%.")
    yield Finding("ok", f"The sound goes to {f['device']}, at {f['volume']}%. I cannot hear it: "
                        "if that is the wrong device, choose another one in the sound menu next "
                        "to the clock.")


def _slow(f: Facts) -> Iterator[Finding]:
    if f["power_mode"] == "saver" and f["plugged_in"]:
        yield Finding("P1", "The computer saves power although it is plugged in.",
                      "settings.set_power_mode", (("mode", "balanced"),),
                      "switch to balanced mode", "I switched to balanced mode.")
    if _busy(f) and f["busiest_part"] >= MOST_OF_IT:
        name, share = f["busiest"], round(min(f["load"]) * f["busiest_part"] * 100)
        yield _close("P2", f"{name} uses {share}% of the processor.", name, f["busiest_kept"])
    if _memory_full(f):
        name, most = f["biggest"], ", ".join(f"{n} {gb} GB" for n, gb in f["most_memory"])
        # closing it is only offered when that brings the memory back
        helps = name and f["memory_free"] + f["biggest_part"] >= LOW_MEMORY
        yield _close("P3", f"Only {f['memory_free']:.0%} of the memory is free. Most is used by "
                           f"{most}.", name, "" if helps else "closing one of them is not enough")
    if _disk_full(f):
        files = "; ".join(f["files"])
        yield Finding("P4", f"The disk is almost full: {f['disk_free_gb']:.0f} GB are free. "
                            + (f"The biggest files: {files}." if files else
                               "Delete or move files you do not need."))
    state = (f"processor at {max(f['load']):.0%}, " if f["load"] else "") + (
        f"{f['memory_free']:.0%} of the memory and {f['disk_free']:.0%} of the disk free")
    if _busy(f):
        yield Finding("", f"The processor is busy ({state}), but no single program causes it.")
    else:
        yield Finding("ok", f"Nothing slows this computer down right now: {state}.")


def _close(row: str, says: str, name: str, kept: str) -> Finding:
    if kept:
        return Finding(row, f"{says} I do not offer to close it: {kept}.")
    return Finding(row, says, "apps.close", (("name", name),),
                   f"close {name} (unsaved work in it is lost)", f"I closed {name}.", undo=False)


ROWS: dict[str, Callable[[Facts], Iterator[Finding]]] = {
    "internet": _internet, "sound": _sound, "slow": _slow}

# After a repair: did it do what it should? Only then it is kept.
ROW_CHECK: dict[str, Callable[[Facts], bool]] = {
    "I1": lambda f: f["wifi"] is True,
    "I3": lambda f: not f["proxy"] and f["page"] == "ok",
    "S2": lambda f: f["muted"] is False,
    "S3": lambda f: f["volume"] is not None and f["volume"] >= QUIET,
    "P1": lambda f: f["power_mode"] != "saver",
    "P2": lambda f: not _busy(f),
    "P3": lambda f: not _memory_full(f),
}


def find(area: str, facts: Facts, tried: frozenset[str] | set[str] = frozenset()) -> Finding:
    """The first line of the table that applies and was not tried yet."""
    return next(row for row in ROWS[area](facts) if row.id not in tried)
