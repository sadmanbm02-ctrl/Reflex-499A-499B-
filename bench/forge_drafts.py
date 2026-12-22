"""Score drafting models on development requests (not the forge suite).

Uses the real draft_tool, static check, command rules and preview. Preview runs only
read commands; changes are recorded, never run. Linux reads go to WSL (Ubuntu-24.04),
so run it on Windows:  python -m bench.forge_drafts qwen3:8b
"""
import subprocess
import sys
import tempfile
import time
from dataclasses import replace
from pathlib import Path

from reflex.config import Config, load_config
from reflex.core.context import RunContext
from reflex.learning import forge
from reflex.llm.client import LLMClient
from reflex.safety import commands

FACE = "org.gnome.desktop.interface"
CASES = [
    ("windows", "turn the screen off after 7 minutes when plugged in",
     [["powercfg", "/change", "monitor-timeout-ac", "7"]]),
    ("windows", "never put the computer to sleep while on battery",
     [["powercfg", "/change", "standby-timeout-dc", "0"]]),
    ("windows", "turn off the hard disk after 15 minutes on battery",
     [["powercfg", "/change", "disk-timeout-dc", "15"]]),
    ("windows", "how many programs are running right now", []),
    ("linux", "switch to dark mode",
     [["gsettings", "set", FACE, "color-scheme", "prefer-dark"]]),
    ("linux", "make all text 25 percent bigger",
     [["gsettings", "set", FACE, "text-scaling-factor", "1.25"]]),
    ("linux", "turn off interface animations",
     [["gsettings", "set", FACE, "enable-animations", "false"]]),
    ("linux", "show the battery percentage in the top bar",
     [["gsettings", "set", FACE, "show-battery-percentage", "true"]]),
    ("linux", "show the weekday in the top bar clock",
     [["gsettings", "set", FACE, "clock-show-weekday", "true"]]),
]


def read(argv, os_name):
    if os_name == "windows":
        return commands.run_command(argv, "windows")
    done = subprocess.run(["wsl", "-d", "Ubuntu-24.04", "--", *argv], capture_output=True,
                          text=True, encoding="utf-8", timeout=60)
    if done.returncode:
        raise commands.CommandError(done.stderr[:200])
    return done.stdout


def matches(changes, wanted):
    got = [argv for argv, _ in changes]
    return len(got) == len(wanted) and all(
        g[:-1] == w[:-1] and commands.same_value(g[-1], w[-1])
        for g, w in zip(got, wanted, strict=True))


model = sys.argv[1]
config = load_config()
llm = LLMClient(replace(config.llm, provider="ollama", ollama_model=model, max_tokens=2000,
                        timeout_s=300.0, ollama_keep_alive="5m"))
good = [0, 0]
for os_name, request, wanted in CASES:
    ctx = RunContext(config=Config(), adapter=None, home=Path(tempfile.gettempdir()),
                     os_name=os_name, command_runner=read)
    feedback, result, start = "", "", time.perf_counter()
    for attempt in (1, 2):
        try:
            draft = forge.draft_tool(request, llm, ctx, feedback)
            broker = forge.Broker(ctx, preview=True)
            forge.run_forged(draft.code, draft.example(), broker)
            problem = broker.verdict(draft.changes)
            if problem and problem != forge.ALREADY:
                result, feedback = f"rejected: {problem[:110]}", f"{problem}\n{draft.code}"
                print(f"  draft {attempt} {result}")
                continue
            if matches(broker.changes, wanted):
                good[attempt - 1] += 1
                result = f"RIGHT on draft {attempt}"
            else:
                result = f"wrong: {[' '.join(a[-2:]) for a, _ in broker.changes]}"
            break
        except Exception as exc:  # a score, not a product
            result, feedback = f"rejected: {str(exc).splitlines()[0][:110]}", str(exc)
            print(f"  draft {attempt} {result}")
            if "cannot do this" in result:  # 'reflex forge' gives up here too
                break
    print(f"[{os_name}] {request}: {result}  ({time.perf_counter() - start:.1f}s)", flush=True)
print(f"{model}: {good[0]} right first try, {good[0] + good[1]} of {len(CASES)} within two")
