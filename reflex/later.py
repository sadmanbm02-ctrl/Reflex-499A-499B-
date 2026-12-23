"""
Something to do after a wait that outlives the command: a timer, or switching the PC off.

``start`` runs this file as its own hidden process, so it goes on when Reflex exits:

    python -m reflex.later <due, seconds since 1970> remind|shut_down|restart [text]

shortcut: a waiting timer is lost if the PC restarts, use the system scheduler if that matters.
"""

from __future__ import annotations

import subprocess
import sys
import time

import psutil

MISSED = 60  # a shutdown this late (the PC slept through it) is no longer wanted


def start(due: float, action: str, text: str = "") -> dict:
    """Start the wait. The result is what ``running`` and ``cancel`` need."""
    # its own hidden console: closing the terminal must not end it
    how = ({"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32"
           else {"start_new_session": True})
    proc = subprocess.Popen([sys.executable, "-m", "reflex.later", str(due), action, text],
                            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL, **how)
    return {"pid": proc.pid, "started": psutil.Process(proc.pid).create_time()}


def _process(entry: dict) -> psutil.Process | None:
    try:
        proc = psutil.Process(entry["pid"])
        same = abs(proc.create_time() - entry["started"]) < 1  # not a reused process number
        return proc if same and proc.status() != psutil.STATUS_ZOMBIE else None
    except psutil.NoSuchProcess:
        return None


def running(entry: dict) -> bool:
    return _process(entry) is not None


def cancel(entry: dict) -> None:
    proc = _process(entry)
    if proc is None:
        raise RuntimeError("it is too late to stop it")
    # the Python of a virtual environment on Windows is two processes
    for part in [*proc.children(recursive=True), proc]:
        try:
            part.kill()
        except psutil.NoSuchProcess:
            pass
    psutil.wait_procs([proc], timeout=3)


def main(argv: list[str]) -> None:
    from reflex.adapters import get_adapter

    due, action, text = float(argv[0]), argv[1], argv[2]
    while (left := due - time.time()) > 0:  # the clock, so time asleep counts
        time.sleep(min(left, 20))
    if action == "remind":
        get_adapter().remind(text)
    elif time.time() - due < MISSED:
        get_adapter().power_off(restart=action == "restart")


if __name__ == "__main__":
    main(sys.argv[1:])
