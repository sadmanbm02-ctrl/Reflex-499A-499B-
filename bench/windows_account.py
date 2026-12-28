"""
The Windows test account. No program can work on the desktop of another account, so a small loop
runs there and does the jobs that the owner of the PC puts into a folder.

    python -m bench.windows_account copy                   the owner: once, and after every change
    C:/Users/Public/reflex-bench/start.cmd                 in the test account, after signing in
    python -m bench.windows_account run -m bench.machine   the owner: one call of Python there

The account is made by hand: Settings > Accounts > Other users, a local standard user "bench". It
can write only into ``out``, so the agents under test can change neither Reflex nor the jobs.
"""

from __future__ import annotations

import ctypes
import json
import os
import socket
import struct
import subprocess
import sys
import sysconfig
import time
from pathlib import Path

import psutil

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))  # allow running from a clone without installing

from bench.machine import init  # noqa: E402
from reflex.baselines.vision_react import (  # noqa: E402
    ACCOUNT,
    MARKER,
    require_test_account,
)

BASE = Path(os.environ.get("PUBLIC", ROOT), "reflex-bench")
EVALUATED = "eval-499b"
START = r"""@echo off
set PLAYWRIGHT_BROWSERS_PATH=%~dp0browsers
set PYTHONPATH=%~dp0app
set PYTHONUTF8=1
cd /d "%~dp0app"
del "%~dp0out\loop.txt" 2> nul
echo Reflex is starting, please wait...
"%~dp0python\python.exe" -c "import bench.windows_account" || (pause & exit /b)
start "" "%~dp0python\pythonw.exe" -m bench.windows_account serve
:wait
timeout /t 1 > nul
if not exist "%~dp0out\loop.txt" goto wait
type "%~dp0out\loop.txt"
timeout /t 10 > nul
"""


def copy() -> None:
    """The account cannot look into the folders of the owner: Python, the browser and Reflex."""
    # both systems are measured with the same version, not with a repaired one
    if subprocess.run(["git", "-C", ROOT, "diff", "--quiet", EVALUATED, "--", "reflex",
                       "bench/tasks", "bench/site/pages"]).returncode:
        raise SystemExit(f"This folder does not hold the evaluated version ({EVALUATED}). "
                         "Start the copy in the folder of the branch 499B-windows.")
    BASE.mkdir(exist_ok=True)
    owner = f"{os.environ['USERDOMAIN']}\\{os.environ['USERNAME']}"
    _call("icacls", BASE, "/inheritance:r", "/grant:r", f"{owner}:(OI)(CI)F",
          "*S-1-5-18:(OI)(CI)F", f"{ACCOUNT}:(OI)(CI)RX")
    for name in ("jobs", "out"):
        (BASE / name).mkdir(exist_ok=True)
    _call("icacls", BASE / "out", "/grant", f"{ACCOUNT}:(OI)(CI)M")
    (BASE / "start.cmd").write_text(START, encoding="ascii")
    _mirror(sys.base_prefix, "python", "/XD", "site-packages")
    _mirror(sysconfig.get_paths()["purelib"], "python/Lib/site-packages")
    _mirror(Path(os.environ["LOCALAPPDATA"], "ms-playwright"), "browsers")
    for name in ("bench", "reflex"):
        _mirror(ROOT / name, f"app/{name}")


def _mirror(source, target: str, *options: str) -> None:
    _call("robocopy", source, BASE / target, "/MIR", "/MT", "/R:1", "/W:1", "/NFL", "/NDL",
          "/NJH", "/NJS", "/NP", *options, good=range(8))  # 1 to 7: something was copied


def _call(*command, good=(0,)) -> None:
    done = subprocess.run([str(c) for c in command], capture_output=True, text=True)
    if done.returncode not in good:
        raise SystemExit(f"{command[0]} failed: {done.stdout[-400:]}{done.stderr[-400:]}")


def run(args: list[str], base: Path = BASE) -> int:
    """For the owner: give a job, show what it prints, return its exit code. An empty file
    ``jobs/<name>.stop`` ends it."""
    name = str(time.time_ns())
    new = base / "jobs" / f"{name}.new"
    new.write_text(json.dumps(args), encoding="utf-8")
    new.rename(new.with_suffix(".json"))
    print("job", name, flush=True)
    text, code, shown = base / "out" / f"{name}.txt", base / "out" / f"{name}.code", 0
    while True:
        over = code.read_text() if code.exists() else ""
        if text.exists():
            printed = text.read_bytes()
            sys.stdout.write(printed[shown:].decode("utf-8", "replace"))
            sys.stdout.flush()
            shown = len(printed)
        if over:
            return int(over)
        time.sleep(0.2)


def do_jobs(base: Path) -> None:
    """All jobs that have no exit code yet, the oldest first."""
    for job in sorted((base / "jobs").glob("*.json")):
        code = base / "out" / f"{job.stem}.code"
        if code.exists():
            continue
        with (base / "out" / f"{job.stem}.txt").open("wb") as text:
            process = subprocess.Popen(  # without a window: the agents under test would see it
                [Path(sys.executable).with_name("python.exe"), "-u",
                 *json.loads(job.read_text(encoding="utf-8"))], stdin=subprocess.DEVNULL,
                stdout=text, stderr=subprocess.STDOUT, creationflags=0x08000000)
            while process.poll() is None:
                if job.with_suffix(".stop").exists():
                    for child in psutil.Process(process.pid).children(recursive=True):
                        child.kill()
                    process.kill()
                time.sleep(0.2)
        code.write_text(str(process.returncode))


def serve() -> None:
    """In the test account, until it is signed out."""
    try:
        if not (Path.home() / MARKER).exists():
            init(Path.home())  # refuses every other account, and one that has files
        require_test_account()
        only = socket.create_server(("127.0.0.1", 8124))  # a second loop would do each job twice
    except OSError as exc:  # PermissionError is one too
        if BASE.exists():
            (BASE / "out" / "loop.txt").write_text(f"This did not work: {exc}")
        raise
    # The size of the Ubuntu desktop, so that all agents get the same pictures. Windows goes back
    # to the size of each user when somebody else signs in.
    mode = bytearray(220)  # DEVMODEW: its size, which fields count, width and height
    struct.pack_into("<HxxI", mode, 68, len(mode), 0x180000)
    struct.pack_into("<II", mode, 172, 1280, 800)
    ctypes.windll.user32.ChangeDisplaySettingsW((ctypes.c_char * len(mode)).from_buffer(mode), 0)
    # As from a terminal in front, where a person starts Reflex: new windows come to the front.
    ctypes.windll.user32.SystemParametersInfoW(0x2001, 0, None, 0)
    (BASE / "out" / "loop.txt").write_text("It works. Please leave the PC alone now, with the "
                                           "charger in. This window closes by itself.")
    with only:
        while True:
            do_jobs(BASE)
            time.sleep(0.5)


if __name__ == "__main__":
    what, *rest = sys.argv[1:] or [""]
    if what == "run":
        raise SystemExit(run(rest))
    if what not in ("copy", "serve"):
        raise SystemExit(__doc__)
    {"copy": copy, "serve": serve}[what]()
