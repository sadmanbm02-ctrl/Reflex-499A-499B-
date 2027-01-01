"""
What the PC Doctor reads on Ubuntu (docs/PC_DOCTOR.md). Nothing here changes anything except
``set_proxy``.

The programs come straight from /proc: one pass over all of them takes a few milliseconds.
"""

from __future__ import annotations

import os
import re
import socket
from pathlib import Path
from typing import Any

from reflex.adapters.base import NotSupported
from reflex.adapters.linux import SINK
from reflex.adapters.shared import has, run_cmd

_PROXY = "org.gnome.system.proxy"
PROC = Path("/proc")


# -- internet ------------------------------------------------------------------------------------
def wifi() -> bool | None:
    """The Wi-Fi switch, or None without a Wi-Fi adapter."""
    hardware, switch = run_cmd(["nmcli", "-t", "-f", "WIFI-HW,WIFI", "radio"]).strip().split(":")
    return None if hardware == "missing" else hardware == switch == "enabled"


def way_out() -> bool:
    """Is there a route to the internet? A UDP socket only asks the system for it: nothing is
    sent."""
    for family, address in ((socket.AF_INET, "1.1.1.1"), (socket.AF_INET6, "2606:4700:4700::1111")):
        try:
            with socket.socket(family, socket.SOCK_DGRAM) as asked:
                asked.connect((address, 53))
            return True
        except OSError:
            continue
    return False


def proxy_settings() -> dict[str, Any]:
    """{"on", "server", "script"} of the desktop's network settings; off when it has none."""
    try:
        text = run_cmd(["gsettings", "list-recursively", _PROXY])
    except (NotSupported, RuntimeError):  # not installed, or a desktop without these settings
        text = ""
    told = {key: value.strip("'") for key, value in
            re.findall(rf"^{re.escape(_PROXY)}(\S* \S+) (.*)$", text, re.M)}
    servers = [f"{told[f'.{kind} host']}:{told[f'.{kind} port']}" for kind in ("http", "https")
               if told.get(f".{kind} host")]
    mode = told.get(" mode")
    return {"on": mode == "manual", "server": servers[0] if servers else "",
            "script": told.get(" autoconfig-url", "") if mode == "auto" else ""}


def set_proxy(on: bool) -> None:
    """Use the stored proxy server or not. The address itself is never touched."""
    run_cmd(["gsettings", "set", _PROXY, "mode", "manual" if on else "none"])


# -- sound ---------------------------------------------------------------------------------------
def speaker() -> str:
    """The name of the output that is used, "" when nothing is connected."""
    if not has("wpctl"):
        name = run_cmd(["pactl", "get-default-sink"]).strip()
        return "" if name in ("", "auto_null") else name
    told = dict(re.findall(r'([\w.]+) = "(.*)"', run_cmd(["wpctl", "inspect", SINK], check=False)))
    # without a real output the sound system makes up a silent one
    name = told.get("node.name", "auto_null")
    return "" if name == "auto_null" else told.get("node.description", name)


# -- what the programs use -----------------------------------------------------------------------
def snapshot() -> dict[int, tuple[str, int, int, int, int]]:
    """{pid: (name, processor time in 100 ns, own memory in bytes, user, parent)}"""
    tick, page, me = 10**7 // os.sysconf("SC_CLK_TCK"), os.sysconf("SC_PAGE_SIZE"), os.getuid()
    with open(PROC / "stat", encoding="ascii") as whole:
        idle = sum(int(part) for part in whole.readline().split()[4:6])
    found, files = {0: ("", idle * tick, 0, 0, 0)}, {}
    for pid in [int(name) for name in os.listdir(PROC) if name.isdigit()]:
        try:
            raw = (PROC / f"{pid}/stat").read_bytes()
            memory = (PROC / f"{pid}/statm").read_bytes().split()
            user = os.stat(PROC / f"{pid}").st_uid
            if user == me:
                files[pid] = os.readlink(PROC / f"{pid}/exe")
        except PermissionError:  # it hides its file: then it keeps its own name
            pass
        except OSError:  # it has just ended
            continue
        name, rest = raw[raw.index(b"(") + 1:raw.rindex(b")")], raw[raw.rindex(b")") + 2:].split()
        found[pid] = (_whole_name(pid, name.decode(errors="replace")),
                      (int(rest[11]) + int(rest[12])) * tick,
                      (int(memory[1]) - int(memory[2])) * page, user, int(rest[1]))
    # Firefox calls its helpers "Isolated Web Co": a helper counts for the program it belongs to
    for pid in files:
        first = pid
        while files.get(found[first][4]) == files[pid]:
            first = found[first][4]
        found[pid] = (found[first][0], *found[pid][1:])
    return found


def _whole_name(pid: int, name: str) -> str:
    """The system cuts names to 15 letters; the command line has the rest."""
    if len(name) < 15:
        return name
    try:
        started = (PROC / f"{pid}/cmdline").read_bytes().split(b"\0")[0].decode(errors="replace")
    except OSError:
        return name
    whole = os.path.basename(started)
    return whole if whole.startswith(name) else name


def of_the_system(pid: int, programs: dict) -> bool:
    """Everything except what this user started as an app. Desktops put each app into a group of
    its own below app.slice (https://systemd.io/DESKTOP_ENVIRONMENTS), their own parts elsewhere."""
    try:
        group = (PROC / f"{pid}/cgroup").read_text(encoding="utf-8").strip()
    except OSError:
        return True
    app = re.search(r"/app\.slice/(?:.*/)?(?:app-[^/]*|[^/]*\.scope)$", group)
    return programs[pid][3] != os.getuid() or not app
