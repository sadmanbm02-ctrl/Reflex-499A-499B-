"""
The main comparison of DeskBench-50: all agents on the test tasks, in three rounds.

    source bench/ubuntu_desktop.sh && python -m bench.rounds OUT       # 420 runs, about 3 hours
    python -m bench.rounds OUT --agents reflex,b2 --model qwen3:8b     # with the default model

In each round Reflex does every task twice, the first time without any learned skill and then with
what it learned; B2 and B1 do every task once. The agents take turns in being first, so a machine
that gets slower over the hours does not help one of them. Each agent of a round has its own file,
``OUT/<agent>-<round>.json``. A complete file is not measured again, so after a break the same
command goes on. All together: ``python -m bench.analyze OUT/*.json``.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent))  # allow running from a clone without installing

from bench.analyze import load, missing  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run all agents on the test tasks, in rounds.")
    parser.add_argument("out", type=Path, help="folder for the results")
    parser.add_argument("--suite", default="test")
    parser.add_argument("--agents", default="reflex,b2,b1")
    parser.add_argument("--model", default="qwen3.5:9b")
    parser.add_argument("--rounds", type=int, default=3)
    args = parser.parse_args(argv)
    agents = args.agents.split(",")
    for n in range(args.rounds):
        first = n % len(agents)
        for agent in agents[first:] + agents[:first]:
            out = args.out / f"{agent}-{n + 1}.json"
            if out.exists() and not missing(*load(out)):
                continue
            # A process of its own: nothing that one agent leaves in memory reaches the next.
            subprocess.run([sys.executable, "-u", "-m", "bench.run", "--real", "--no-color",
                            "--suite", args.suite, "--provider", "ollama", "--model", args.model,
                            "--conditions", agent,
                            "--repeats", "0" if agent in ("b1", "b2") else "1",
                            "--out", str(out)], cwd=ROOT.parent, check=False)
            if not out.exists() or missing(*load(out)):
                print(f"{out} is not complete. Look at the messages above, then start this again.")
                return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
