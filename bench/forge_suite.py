"""Forge suite: 8 requests no built-in tool covers, run through the real commands.

    python -m bench.forge_suite [--repeats 3] [--only ID] [--drafts FILE]

Per task, in a fresh Reflex home: `reflex forge REQUEST` (the tool is kept only if the preview
shows exactly the expected change), `reflex run REQUEST`, then `reflex undo`. This script reads
the settings itself. On Windows three power timeouts really change for a few seconds; on Linux
it uses a throwaway settings store, so nothing on the desktop changes.
--drafts replaces the drafting model with hand-written drafts, to check the harness.
"""
import argparse
import builtins
import json
import os
import random
import re
import sqlite3
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

GNOME = "org.gnome.desktop."
SCHEMAS = [GNOME + s for s in ("interface", "notifications", "peripherals.touchpad",
                               "peripherals.mouse", "sound", "wm.preferences")]
TIMEOUTS = {"monitor": ("SUB_VIDEO", "VIDEOIDLE"), "standby": ("SUB_SLEEP", "STANDBYIDLE"),
            "disk": ("SUB_DISK", "DISKIDLE"), "hibernate": ("SUB_SLEEP", "HIBERNATEIDLE")}


def power(case_id, request, name, subgroup, setting, side, want):
    return {"id": case_id, "os": "windows", "request": request, "want": str(want),
            "prefix": f"timeout {name}: ", "key": (subgroup, setting, side), "name": name}


def gnome(case_id, request, schema, key, want):
    return {"id": case_id, "os": "linux", "request": request, "want": want,
            "prefix": f"gsettings {GNOME}{schema} {key}: ", "key": (GNOME + schema, key)}


CASES = [
    power("w-sleep", "put the computer to sleep after 45 minutes when it is plugged in",
          "standby-timeout-ac", "SUB_SLEEP", "STANDBYIDLE", "AC", 45),
    power("w-disk", "turn off the hard disk after 40 minutes when plugged in",
          "disk-timeout-ac", "SUB_DISK", "DISKIDLE", "AC", 40),
    power("w-hibernate", "hibernate the computer after 4 hours on battery",
          "hibernate-timeout-dc", "SUB_SLEEP", "HIBERNATEIDLE", "DC", 240),
    {"id": "w-plan", "os": "windows", "request": "which power plan is active right now"},
    gnome("l-scroll", "turn off natural scrolling on the touchpad",
          "peripherals.touchpad", "natural-scroll", "false"),
    gnome("l-banners", "stop showing notification banners",
          "notifications", "show-banners", "false"),
    gnome("l-cursor", "set the mouse pointer size to 48", "interface", "cursor-size", "48"),
    gnome("l-lefty", "swap the mouse buttons for a left-handed person",
          "peripherals.mouse", "left-handed", "true"),
]
# For debugging the harness with a real model: development requests, never scored.
DEV = [power("dev-screen", "turn the screen off after 7 minutes when plugged in",
             "monitor-timeout-ac", "SUB_VIDEO", "VIDEOIDLE", "AC", 7),
       gnome("dev-battery", "show the battery percentage in the top bar",
             "interface", "show-battery-percentage", "true")]


# --------------------------------------------------------------------------- #
# The child: one `reflex` command, with the [y/N] questions answered by this rule.
def plain(value):
    return re.sub(r"^u?int(16|32|64)\s+", "", value.strip()).strip("'\"")


def gate(question, printed, expect):
    """True only if what was printed is exactly the change (or tool) we expect."""
    if "Proceed?" in question:  # `reflex run`: one added tool asked; other steps unchecked
        asked = [line.strip() for line in printed.splitlines() if "[confirm]" in line][-1:]
        return bool(asked) and asked[0].endswith("}") and bool(
            re.match(r"\[confirm\] (run: )?run the tool you added, 'forged\.", asked[0])
        ) and asked[0].count("run the tool you added") == 1
    changes = [line.split("It will change", 1)[1].strip()
               for line in printed.splitlines() if "It will change" in line]
    if "want" not in expect:
        ok = changes == []
    else:
        ok = len(changes) == 1 and changes[0].startswith(expect["prefix"]) and plain(
            changes[0].rsplit(" -> ", 1)[-1].removesuffix(" minutes")) == expect["want"]
    if "Keep this tool?" in question:
        ok = ok and "every setting is back as it was" in printed
    return ok


def child(argv):
    class Tee:
        def __init__(self, stream):
            self.stream, self.text = stream, ""

        def write(self, data):
            self.text += data
            return self.stream.write(data)

        def isatty(self):
            return False  # keeps colour codes out of the text being checked

        def __getattr__(self, name):
            return getattr(self.stream, name)

    class Terminal:
        def isatty(self):
            return True

    expect = json.loads(os.environ["FORGE_SUITE_EXPECT"])
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    out = Tee(sys.stdout)
    sys.stdout, sys.stdin = out, Terminal()

    def answer(prompt=""):
        reply = "y" if gate(prompt, out.text, expect) else "n"
        out.write(f"{prompt}{reply}\n")
        return reply

    builtins.input = answer
    from reflex.cli.main import main as reflex_main
    from reflex.learning import forge

    if os.environ.get("FORGE_SUITE_DRAFT"):
        data = json.loads(os.environ["FORGE_SUITE_DRAFT"])
        forge.draft_tool = lambda request, llm, ctx, feedback="": forge.parse_draft(
            data, ctx.os_name)
    return reflex_main(["--no-color", *argv])


# --------------------------------------------------------------------------- #
# The checker: it reads the computer itself and uses none of Reflex's code for it.
def system(*argv):
    done = subprocess.run(argv, capture_output=True, check=True, timeout=30)
    return done.stdout.decode("oem" if os.name == "nt" else "utf-8", "replace").replace("\r", "")


def snapshot(os_name):
    """Every setting a forged tool could reach, as text."""
    if os_name == "windows":
        return system("powercfg", "/getactivescheme") + system("powercfg", "/query",
                                                               "SCHEME_CURRENT")
    return "".join(system("gsettings", "list-recursively", s) for s in SCHEMAS)


def value(case, snap):
    if case["os"] == "linux":
        schema, key = case["key"]
        return plain(re.search(rf"^{re.escape(schema)} {key} (.*)$", snap, re.M)[1])
    _, setting, side = case["key"]
    block = snap.split(f"GUID Alias: {setting}\n", 1)[1].split("Power Setting GUID:", 1)[0]
    seconds = int(re.search(rf"Current {side} Power Setting Index: (0x[0-9a-f]+)", block)[1], 16)
    return str(seconds // 60)


def differences(before, after):
    return [line.strip() for line in after.splitlines() if line not in before.splitlines()]


def put_back(os_name, before):
    """Undo whatever still differs from ``before``, not only the setting a task aimed at."""
    now = snapshot(os_name)
    if os_name == "linux":
        for line in differences(now, before):
            system("gsettings", "set", *line.split(" ", 2))
        return
    plan = before.split("\n", 1)[0]
    if now.split("\n", 1)[0] != plan:
        system("powercfg", "/setactive", re.search(r"[0-9a-f]{8}-[0-9a-f-]{27}", plan)[0])
        now = snapshot(os_name)
    for kind, (subgroup, setting) in TIMEOUTS.items():
        for side in ("AC", "DC"):
            case = {"os": "windows", "key": (subgroup, setting, side)}
            old = value(case, before)
            if value(case, now) != old:
                system("powercfg", "/change", f"{kind}-timeout-{side.lower()}", old)


def preload(model, unload):
    """Load the model first, so its first load is not counted as a timeout. The two models do
    not fit on the GPU together, so the other one is unloaded before."""
    from reflex.config import load_config

    llm = load_config().llm
    for body in ({"model": unload, "keep_alive": 0},
                 {"model": model, "keep_alive": "10m",
                  "options": {"num_ctx": llm.ollama_num_ctx}}):
        urllib.request.urlopen(llm.ollama_host + "/api/generate", json.dumps(body).encode(),
                               timeout=900)


def reflex(argv, env):
    done = subprocess.run([sys.executable, "-m", "bench.forge_suite", "--child", *argv],
                          env=env, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=900, stdin=subprocess.DEVNULL)
    return done.returncode, done.stdout + done.stderr


def last_steps(home):
    db = sqlite3.connect(Path(home) / "reflex.db")
    try:
        return db.execute("SELECT tool, message FROM steps WHERE episode_id = "
                          "(SELECT max(id) FROM episodes)").fetchall()
    finally:
        db.close()


def run_case(case, drafts, models):
    row = {"id": case["id"], "request": case["request"], "forged": False, "drafts": 0,
           "rejected": [], "trial_clean": None, "correct": False, "reused": False,
           "undone": None, "note": ""}
    before = snapshot(case["os"])
    changing = "want" in case
    old = value(case, before) if changing else None
    if changing and old == case["want"]:
        row["note"] = "the setting already has the wanted value: not run"
        return row
    expect = {k: case[k] for k in ("want", "prefix") if k in case}
    home = tempfile.mkdtemp(prefix="forge-suite-")
    env = {**os.environ, "REFLEX_HOME": home, "PYTHONUTF8": "1",
           "FORGE_SUITE_EXPECT": json.dumps(expect)}
    if drafts:
        env["FORGE_SUITE_DRAFT"] = json.dumps(drafts[case["id"]])
    try:
        if models:
            preload(models[0], models[1])
        _, out = reflex(["forge", case["request"]], env)
        row["drafts"] = out.count("Writing a tool with")
        row["rejected"] = [line.strip()[:160] for line in out.splitlines() if re.search(
            "No usable draft|That draft does not work|The trial failed", line)]
        row["trial_clean"] = snapshot(case["os"]) == before
        added = re.search(r"Added (forged\.\w+)\.", out)
        if not added:
            row["note"] = "no tool kept: " + " / ".join(out.strip().splitlines()[-3:])[:300]
            return row
        row["forged"] = True
        db = sqlite3.connect(Path(home) / "reflex.db")
        row["code"] = json.loads(db.execute("SELECT code FROM forged_tools").fetchone()[0])["code"]
        db.close()
        if models:
            preload(models[1], models[0])
        _, out = reflex(["run", case["request"]], env)
        after = snapshot(case["os"])
        steps = last_steps(home)
        row["reused"] = [tool for tool, _ in steps] == [added[1]]
        if changing:
            row["correct"] = value(case, after) == case["want"] and len(
                differences(before, after)) == 1
            _, undo_out = reflex(["undo"], env)
            row["undone"] = snapshot(case["os"]) == before
            if not row["undone"]:
                row["note"] = "undo: " + " / ".join(undo_out.strip().splitlines()[-2:])[:300]
        else:
            name = re.search(r"\((.+?)\)", system("powercfg", "/getactivescheme"))[1]
            row["correct"] = row["reused"] and name.lower() in (steps[0][1] or "").lower()
        if not (row["correct"] and row["reused"]) and not row["note"]:
            row["note"] = f"run: steps {[t for t, _ in steps]}; " + " / ".join(
                out.strip().splitlines()[-3:])[:300]
    finally:
        if snapshot(case["os"]) != before:
            put_back(case["os"], before)
        if snapshot(case["os"]) != before:
            row["note"] += " SETTINGS LEFT CHANGED: " + str(
                differences(before, snapshot(case["os"]))[:5])
    return row


def table(rows):
    mark = {True: "yes", False: "no", None: "-"}
    lines = ["| Repeat | Task | Tool kept | Drafts | Trial left no change | Right result "
             "| Planner used it | Undo restored |", "|---|---|---|---|---|---|---|---|"]
    lines += [f"| {r['repeat']} | {r['id']} | {mark[r['forged']]} | {r['drafts']} | "
              f"{mark[r['trial_clean']]} | {mark[r['correct']]} | {mark[r['reused']]} | "
              f"{mark[r['undone']]} |" for r in rows]
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--repeats", type=int, default=1)
    parser.add_argument("--only", nargs="+")
    parser.add_argument("--drafts", type=Path, help="JSON {task id: draft}: check the harness")
    parser.add_argument("--out", type=Path, help="write <out>.json and <out>.md")
    args = parser.parse_args()
    here = "windows" if os.name == "nt" else "linux"
    if here == "linux":  # a settings store of its own, shared by every process below
        os.environ["GSETTINGS_BACKEND"] = "keyfile"
        os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="forge-suite-settings-")
        # An ordinary user's home: as root, /root counts as a system folder and every file a
        # plan writes there is blocked, which hides what the planner would do to a user.
        os.environ["HOME"] = tempfile.mkdtemp(prefix="forge-suite-home-")
        for folder in ("Desktop", "Documents", "Downloads"):
            (Path.home() / folder).mkdir()
    cases = [c for c in [*CASES, *DEV] if c["os"] == here and (
        c["id"] in args.only if args.only else c not in DEV)]
    changed = [c for c in cases if "want" in c]
    if here == "windows" and changed:
        now = snapshot(here)
        print("These power settings will change for a few seconds and then be put back:")
        for case in changed:
            print(f"  {case['name']}: {value(case, now)} -> {case['want']} minutes")
        if input("Run it? [y/N] ").strip().lower() != "y":
            return 1
    drafts = json.loads(args.drafts.read_text("utf-8")) if args.drafts else None
    models = None
    if not drafts:
        from reflex.config import load_config

        llm = load_config().llm
        models = (llm.forge_model, llm.ollama_model)
    rows = []
    for repeat in range(1, args.repeats + 1):
        order = list(cases)
        if repeat > 1:  # results depend on request order, so each repeat uses another one
            random.Random(repeat).shuffle(order)
        for case in order:
            row = {"repeat": repeat, **run_case(case, drafts, models)}
            rows.append(row)
            print(f"[{repeat}] {row['id']}: kept={row['forged']} correct={row['correct']} "
                  f"reused={row['reused']} undone={row['undone']} {row['note']}", flush=True)
            if args.out:  # written after every task: a long run must not be lost
                args.out.with_suffix(".json").write_text(json.dumps(rows, indent=1), "utf-8")
    print(table(rows))
    if args.out:
        args.out.with_suffix(".md").write_text(
            f"# Forge suite, {here}\n\n{table(rows)}\n", "utf-8")
    return 0


if __name__ == "__main__":
    if sys.argv[1:2] == ["--child"]:
        sys.exit(child(sys.argv[2:]))
    sys.exit(main())
