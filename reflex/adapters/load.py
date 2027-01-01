"""
Which program makes the computer slow (PC Doctor, docs/PC_DOCTOR.md): the part that is the same on
Windows and Ubuntu. ``system`` is win32_facts or linux_facts: it gives the list of programs
(``snapshot``) and says what belongs to the system (``of_the_system``).
"""

from __future__ import annotations

import os
import time
from collections import Counter
from pathlib import Path
from typing import Any

import psutil

from reflex.adapters.base import Adapter, NotSupported
from reflex.adapters.shared import disk_facts
from reflex.checkup import BUSY, LOW_MEMORY

# A second, longer look only when the first was busy: a program that is only starting is no fault.
LOOKS_S = (0.3, 0.6)


def used(first: dict, second: dict, seconds: float) -> tuple[float, Counter]:
    """(share of the whole processor in use, the share of each program)"""
    whole = seconds * 1e7 * (os.cpu_count() or 1)
    shares: Counter = Counter()
    for pid, (name, spent, *_) in second.items():
        if pid in first:
            shares[name if pid else ""] += (spent - first[pid][1]) / whole
    idle = shares.pop("", 1.0)
    return min(1.0, max(0.0, 1.0 - idle)), shares


def kept(name: str, programs: dict, system: Any) -> str:
    """Why Reflex does not offer to close this program, or "" when it may offer it."""
    same = {pid for pid, row in programs.items() if row[0] == name}
    me = psutil.Process()
    own = {me.pid, *(p.pid for p in me.parents()), *(p.pid for p in me.children(recursive=True))}
    if same & own or name.lower() in ("windowsterminal", "conhost", "openconsole"):
        return "Reflex runs in it or in a program with the same name"
    lines = {row[0].lower() for pid in same for row in (programs[pid],
                                                       programs.get(programs[pid][4], ("",)))}
    if any(line.startswith("ollama") for line in lines):
        return "it is the local model that Reflex plans with"
    if any(system.of_the_system(pid, programs) for pid in same):
        return "it is a part of the system or a service"
    return ""


def slow(adapter: Adapter, system: Any) -> dict[str, Any]:
    """Processor and memory (the whole, and the program that uses most), disk and power mode.
    The second look and the question what may be closed cost time: only when something is wrong."""
    shots, times, samples = [system.snapshot()], [time.perf_counter()], []
    for seconds in LOOKS_S:
        time.sleep(seconds)
        shots.append(system.snapshot())
        times.append(time.perf_counter())
        samples.append(used(shots[-2], shots[-1], times[-1] - times[-2]))
        if samples[-1][0] < BUSY:
            break
    shares = {name: min(part[name] / whole if whole else 0.0 for whole, part in samples)
              for name in samples[-1][1]}
    busiest = max(shares, key=shares.__getitem__, default="")
    memory: Counter = Counter()
    for name, _, size, *_ in shots[-1].values():
        memory[name] += size
    ram = psutil.virtual_memory()
    biggest = next((name for name, _ in memory.most_common(6)
                    if not kept(name, shots[-1], system)),
                   "") if ram.available / ram.total < LOW_MEMORY else ""
    battery = adapter.battery()
    try:
        mode = adapter.get_power_mode()
    except (NotSupported, RuntimeError):  # no power modes on this computer
        mode = ""
    return {"load": [round(whole, 3) for whole, _ in samples],
            "busiest": busiest, "busiest_part": round(shares.get(busiest, 0.0), 3),
            "busiest_kept": kept(busiest, shots[-1], system) if samples[-1][0] >= BUSY else "",
            "memory_free": round(ram.available / ram.total, 3),
            "biggest": biggest, "biggest_part": round(memory[biggest] / ram.total, 3),
            "most_memory": [[name, round(size / 2**30, 1)] for name, size in
                            memory.most_common(3)],
            **disk_facts(Path.home()), "power_mode": mode,
            "plugged_in": battery is None or battery["plugged_in"]}
