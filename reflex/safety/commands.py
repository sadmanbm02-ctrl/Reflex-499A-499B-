"""
The system commands a forged tool may ask for (Tool Forge, proposal Section 4.6).

Forged code cannot start a program itself: it asks Reflex, and Reflex allows only
the programs and arguments listed here. A command that changes something is run
only after Reflex has read the old value and built the command that puts it back,
so undo never depends on code a model wrote.
"""

from __future__ import annotations

import os
import re
import subprocess
from collections.abc import Callable

MAX_OUTPUT = 200_000
TIMEOUT_S = 20


class CommandRefused(Exception):
    """The command is not on the list, or could not be undone."""


class CommandError(RuntimeError):
    """An allowed command failed."""


# --------------------------------------------------------------------------- #
# What is allowed. Each rule returns "read", "change" or None (refused).
_ALIAS = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_\-]*")  # a power-plan alias or GUID
_GUID = re.compile(r"[0-9a-fA-F]{8}-(?:[0-9a-fA-F]{4}-){3}[0-9a-fA-F]{12}")
_TIMEOUT = re.compile(r"(monitor|disk|standby|hibernate)-timeout-(ac|dc)")
_NUMBER = re.compile(r"[0-9]{1,5}")
_VALUE = re.compile(r"[A-Za-z0-9_.:*= ]+")
_KEY = re.compile(r"[a-z0-9][a-z0-9\-]*")

# No schema here holds a command line, a key binding, autostart, lock or privacy setting.
SCHEMAS = (
    "org.gnome.desktop.interface", "org.gnome.desktop.notifications",
    "org.gnome.desktop.peripherals.touchpad", "org.gnome.desktop.peripherals.mouse",
    "org.gnome.desktop.sound", "org.gnome.desktop.wm.preferences",
    "org.gnome.settings-daemon.plugins.color",
)


def _powercfg(args: list[str]) -> str | None:
    if not args:
        return None
    verb, rest = args[0].lower(), args[1:]
    if verb in ("/list", "/l", "/getactivescheme"):
        return None if rest else "read"
    if verb in ("/query", "/q"):
        return "read" if all(_ALIAS.fullmatch(a) for a in rest) else None
    if verb in ("/setactive", "/s"):
        return "change" if len(rest) == 1 and _GUID.fullmatch(rest[0]) else None
    if verb in ("/change", "/x"):
        ok = len(rest) == 2 and _TIMEOUT.fullmatch(rest[0].lower()) and _NUMBER.fullmatch(rest[1])
        return "change" if ok else None
    return None


def _listing(*flags: str) -> Callable[[list[str]], str | None]:
    """A read-only Windows listing tool: only these switches (never a remote /s)."""
    def rule(args: list[str]) -> str | None:
        ok = all(a.lower() in flags if a[0] in "/-" else _VALUE.fullmatch(a) for a in args)
        return "read" if ok else None
    return rule


def _exactly(*forms: list[str]) -> Callable[[list[str]], str | None]:
    return lambda args: "read" if args in forms else None


def _gsettings(args: list[str]) -> str | None:
    if len(args) < 2 or args[1] not in SCHEMAS:
        return None
    verb, rest = args[0], args[2:]
    if verb in ("list-keys", "list-recursively"):
        return None if rest else "read"
    if not rest or not _KEY.fullmatch(rest[0]) or rest[0] == "show-in-lock-screen":
        return None
    if verb in ("get", "range") and len(rest) == 1:
        return "read"
    if verb == "set" and len(rest) == 2:
        option = rest[1].startswith("-") and not re.fullmatch(r"-[0-9.]+", rest[1])
        return None if option else "change"
    return None


def _powerprofiles(args: list[str]) -> str | None:
    if args in (["get"], ["list"]):
        return "read"
    profiles = (["set", "power-saver"], ["set", "balanced"], ["set", "performance"])
    return "change" if args in profiles else None


def _ps(args: list[str]) -> str | None:
    columns = r"(pid|comm|user|rss|%mem|%cpu)(,(pid|comm|user|rss|%mem|%cpu))*"
    if args == ["aux"]:
        return "read"
    if len(args) in (2, 3) and args[0] == "-eo" and re.fullmatch(columns, args[1]):
        if len(args) == 2 or re.fullmatch(r"--sort=-?(rss|%mem|%cpu|pid)", args[2]):
            return "read"
    return None


RULES: dict[str, dict[str, Callable[[list[str]], str | None]]] = {
    "windows": {
        "powercfg": _powercfg,
        "tasklist": _listing("/v", "/m", "/svc", "/nh", "/fo", "/fi"),
        "systeminfo": _listing("/fo", "/nh"),
        "driverquery": _listing("/v", "/si", "/fo", "/nh"),
        "getmac": _listing("/v", "/fo", "/nh"),
        "ipconfig": _exactly([], ["/all"]),
        "whoami": _exactly([]),
        "hostname": _exactly([]),
    },
    "linux": {
        "gsettings": _gsettings,
        "powerprofilesctl": _powerprofiles,
        "ps": _ps,
        "uptime": _exactly([], ["-p"]),
        "df": _exactly([], ["-h"]),
        "free": _exactly([], ["-h"], ["-m"]),
        "uname": _exactly([], ["-a"], ["-r"], ["-m"], ["-s"]),
        "lsblk": _exactly([], ["-f"]),
    },
}


def check_command(argv: object, os_name: str) -> str:
    """Return "read" or "change", or raise ``CommandRefused``."""
    if not (isinstance(argv, list) and 1 <= len(argv) <= 8
            and all(isinstance(a, str) and 0 < len(a) <= 200 and a.isprintable() for a in argv)):
        raise CommandRefused("a command is a list of 1 to 8 short strings")
    rule = RULES[os_name].get(argv[0])
    kind = rule(argv[1:]) if rule else None
    if kind is None:
        raise CommandRefused(f"not an allowed command: {' '.join(argv)}")
    return kind


def run_command(argv: list[str], os_name: str) -> str:
    """Run a checked command from the system folder, without a shell."""
    if os_name == "windows":  # a full path: Windows would search the current folder first
        root = os.environ.get("SystemRoot", r"C:\Windows")
        program = os.path.join(root, "System32", argv[0] + ".exe")
        encoding, flags = "oem", getattr(subprocess, "CREATE_NO_WINDOW", 0)
    else:
        program = next((p for p in (f"/usr/bin/{argv[0]}", f"/bin/{argv[0]}")
                        if os.path.exists(p)), f"/usr/bin/{argv[0]}")
        encoding, flags = "utf-8", 0
    try:
        done = subprocess.run([program, *argv[1:]], capture_output=True, timeout=TIMEOUT_S,
                              stdin=subprocess.DEVNULL, creationflags=flags)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise CommandError(f"{argv[0]}: {exc}") from None
    if done.returncode:
        why = (done.stderr or done.stdout).decode(encoding, "replace").strip()
        raise CommandError(f"{' '.join(argv)} failed: {why[:300]}")
    if len(done.stdout) > MAX_OUTPUT:  # a cut listing would give a wrong answer
        raise CommandError(f"{argv[0]}: more than {MAX_OUTPUT} characters of output")
    return done.stdout.decode(encoding, "replace").replace("\r\n", "\n")


# --------------------------------------------------------------------------- #
# Changes: what setting a command touches, its value now, and how to put it back.
_POWER = {"monitor": ("SUB_VIDEO", "VIDEOIDLE"), "standby": ("SUB_SLEEP", "STANDBYIDLE"),
          "disk": ("SUB_DISK", "DISKIDLE"), "hibernate": ("SUB_SLEEP", "HIBERNATEIDLE")}

Read = Callable[[list[str]], str]


def setting_of(argv: list[str]) -> tuple[str, ...]:
    """Which setting a change command writes (two commands may write the same one)."""
    if argv[0] == "gsettings":
        return ("gsettings", argv[2], argv[3])
    if argv[0] == "powerprofilesctl":
        return ("profile",)
    if argv[1].lower() in ("/setactive", "/s"):
        return ("plan",)
    return ("timeout", argv[2].lower())


def current_value(argv: list[str], read: Read) -> str:
    """The value, right now, of the setting that ``argv`` changes."""
    kind = setting_of(argv)[0]
    if kind == "gsettings":
        return read(["gsettings", "get", argv[2], argv[3]]).strip()
    if kind == "profile":
        return read(["powerprofilesctl", "get"]).strip()
    if kind == "plan":
        found = _GUID.search(read(["powercfg", "/getactivescheme"]))
        if found:
            return found.group(0).lower()
    else:  # minutes; the labels are translated, so take the last two numbers (AC then DC)
        name, power = argv[2].lower().split("-timeout-")
        out = read(["powercfg", "/query", "SCHEME_CURRENT", *_POWER[name]])
        values = re.findall(r":\s*0x([0-9a-fA-F]+)", out)
        if len(values) >= 2:
            seconds = int(values[-2 if power == "ac" else -1], 16)
            if seconds % 60 == 0:
                return str(seconds // 60)
    raise CommandRefused(f"cannot read the value that '{' '.join(argv)}' would change")


def wanted_value(argv: list[str]) -> str:
    """The value the setting should have after ``argv``."""
    kind = setting_of(argv)[0]
    if kind == "gsettings":
        return argv[4]
    if kind == "timeout":
        return str(int(argv[3]))
    return argv[2].lower()


def restore_command(argv: list[str], old: str) -> list[str]:
    """The command that gives the setting its old value back."""
    kind = setting_of(argv)[0]
    if kind == "gsettings":
        return ["gsettings", "set", argv[2], argv[3], old]
    if kind == "profile":
        return ["powerprofilesctl", "set", old]
    if kind == "plan":
        return ["powercfg", "/setactive", old]
    return ["powercfg", "/change", argv[2], old]


def same_value(a: str, b: str) -> bool:
    """Compare as GNOME prints values: ``'x'`` is x, ``uint32 5`` is 5, ``2.0`` is 2."""
    def plain(text: str) -> str:
        text = re.sub(r"^(u?int(16|32|64)|byte|double)\s+", "", text.strip())
        if len(text) > 1 and text[0] == text[-1] and text[0] in "'\"":
            text = text[1:-1]
        try:
            return repr(float(text))
        except ValueError:
            return text
    return plain(a) == plain(b)


def describe_change(argv: list[str], old: str) -> str:
    """"setting: old -> new" in words the user can check."""
    name = " ".join(setting_of(argv))
    unit = " minutes" if setting_of(argv)[0] == "timeout" else ""
    return f"{name}: {old} -> {wanted_value(argv)}{unit}"


def apply_restores(restores: list[list[str]], os_name: str, run: Read) -> list[str]:
    """Run undo commands and read each value back. Returns the ones that did not work."""
    def read(argv: list[str]) -> str:
        check_command(argv, os_name)
        return run(argv)

    failed = []
    for argv in restores:  # read back one by one: a timeout belongs to the active plan
        try:
            check_command(argv, os_name)
            run(argv)
            if not same_value(current_value(argv, read), wanted_value(argv)):
                failed.append(f"{' '.join(argv)} (the value did not come back)")
        except (CommandRefused, CommandError) as exc:
            failed.append(f"{' '.join(argv)} ({exc})")
    return failed
