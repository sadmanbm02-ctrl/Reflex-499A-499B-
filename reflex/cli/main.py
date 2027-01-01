"""
The ``reflex`` command: everything Reflex can do, from a terminal or a script.

    reflex "Set the volume to 30% and turn on dark mode"       one request
    reflex run - < requests.txt                                one request per line, from a pipe
    reflex listen                                              say one request (offline)
    reflex shell                                               interactive prompt
    reflex gui                                                 the window
    reflex undo                                                reverse the last task
    reflex history                                             past requests + timings
    reflex skills [list|show|name|pin|forget]                   the learned skill library
    reflex tools                                               the tool catalogue
    reflex habits                                              repeated-request suggestions
    reflex demo                                                the 3-December demo script
    reflex live-check                                          the demo on the real computer
    reflex bench                                               run the benchmark (from the repo)
    reflex models                                              the local models Ollama has
    reflex doctor                                              check this machine
    reflex config                                              show the active settings

Global options go *before* the command, e.g. ``reflex --sandbox run "..."``.
``--sandbox`` uses a simulated machine (private home folder, simulated
settings), which is the safe way to try things out.

For scripts, every command that shows something takes ``--json``: stdout then holds
only JSON, and questions and progress go to stderr. Exit codes: 0 done, 1 failed,
2 refused (blocked, declined, or a question is open).
"""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import sys
import threading
import time
from pathlib import Path

from reflex import __version__
from reflex.cli.display import Display
from reflex.config import load_config

EXIT_OK, EXIT_FAILED, EXIT_REFUSED = 0, 1, 2


# --------------------------------------------------------------------------- #
# Argument parsing
# --------------------------------------------------------------------------- #
def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="reflex",
        description="Reflex - a self-learning, low-latency desktop autopilot (CLI).",
        epilog='A request in quotes needs no command: reflex --sandbox "Make a folder called '
               'CSE499 on the Desktop and move every PDF from Downloads into it"',
    )
    p.add_argument("--version", action="version", version=f"reflex {__version__}")
    p.add_argument("--sandbox", nargs="?", const="__default__", metavar="DIR",
                   help="use a simulated machine in DIR (default ~/.reflex/sandbox)")
    p.add_argument("--config", metavar="FILE", help="path to reflex.toml")
    p.add_argument("--data-dir", metavar="DIR", help="where the database lives (default ~/.reflex)")
    p.add_argument("--provider",
                   choices=["auto", "ollama", "offline", "openai_compat", "anthropic"],
                   help="override the model provider from reflex.toml")
    p.add_argument("--no-color", action="store_true", help="plain output without colours")
    p.add_argument("-v", "--verbose", action="store_true", help="show more detail")
    sub = p.add_subparsers(dest="command", metavar="COMMAND")
    data = argparse.ArgumentParser(add_help=False)
    data.add_argument("--json", action="store_true", help="print the result as JSON",
                      default=argparse.SUPPRESS)  # or `skills --json list` would forget it

    run = sub.add_parser("run", parents=[data], help="carry out one request")
    run.add_argument("request", nargs="+",
                     help='the request in plain English, or "-" to read one per line from a pipe')
    run.add_argument("-y", "--yes", action="store_true",
                     help="approve Confirm-tier steps automatically (Blocked is still refused)")

    shell = sub.add_parser("shell", help="interactive prompt (type requests, :help for commands)")
    shell.add_argument("-y", "--yes", action="store_true", help="auto-approve Confirm-tier steps")

    listen = sub.add_parser("listen", parents=[data],
                            help="say one request, stop talking, and it runs (offline)")
    listen.add_argument("-y", "--yes", action="store_true", help="auto-approve Confirm-tier steps")
    listen.add_argument("--text", action="store_true",
                        help="only print what was heard, run nothing (for pipes)")
    listen.add_argument("--wav", metavar="FILE", help="take the sound from a 16 kHz mono WAV")
    listen.add_argument("--setup", action="store_true", help="download the speech model")
    listen.add_argument("--check", action="store_true",
                        help="read 20 sentences aloud and see how well you are heard")

    window = sub.add_parser("gui", help="open the window (same agent, one long-lived process)")
    window.add_argument("--classic", action="store_true",
                   help="the plain Tkinter window, also used when PySide6 is not installed")
    sub.add_parser("undo", parents=[data], help="reverse the last task")

    rules = sub.add_parser("rules", parents=[data], help="what happens with new files: show, "
                                                         "pause, resume or remove a rule")
    rules.add_argument("change", nargs="?", choices=["pause", "resume", "remove"])
    rules.add_argument("number", nargs="?", help="the number of the rule, or 'all'")
    sub.add_parser("watch", parents=[data],
                   help="run your rules on new files until Ctrl+C (the open window does it too)")

    hist = sub.add_parser("history", parents=[data],
                          help="recent requests with rung, timing and model calls")
    hist.add_argument("-n", type=int, default=15, help="how many (default 15)")

    sk = sub.add_parser("skills", parents=[data], help="manage the skill library")
    sk_sub = sk.add_subparsers(dest="skills_cmd", metavar="ACTION")
    sk_sub.add_parser("list", parents=[data], help="list skills (default)")
    show = sk_sub.add_parser("show", parents=[data], help="show one skill in full")
    show.add_argument("name")
    name = sk_sub.add_parser("name", help='give a skill a name, e.g. "lab mode"')
    name.add_argument("old")
    name.add_argument("new")
    pin = sk_sub.add_parser("pin", help="trust a skill now (make it active)")
    pin.add_argument("name")
    forget = sk_sub.add_parser("forget", help="delete a learned skill")
    forget.add_argument("name")

    tools = sub.add_parser("tools", parents=[data], help="list the tool catalogue")
    tools.add_argument("--area", help="only one area, e.g. files")

    sub.add_parser("habits", parents=[data], help="suggest routines from requests you repeat")

    forge = sub.add_parser("forge", help="have the local model write a new tool, try it, keep it")
    forge.add_argument("request", nargs="*", help="what the tool should do")
    forge.add_argument("--list", action="store_true", help="tools you have added")
    forge.add_argument("--forget", metavar="NAME", help="remove an added tool")

    demo = sub.add_parser("demo", help="run the CSE499A demo script in a sandbox")
    demo.add_argument("--dir", help="sandbox folder for the demo (default: a fresh temp folder)")
    demo.add_argument("--keep", action="store_true", help="keep the sandbox folder afterwards")

    live = sub.add_parser("live-check",
                          help="the demo on the real computer: settings changed and restored, "
                               "files in a test folder")
    live.add_argument("-y", "--yes", action="store_true",
                      help="do not ask before changing the volume and dark mode")
    live.add_argument("--no-settings", action="store_true",
                      help="leave volume and dark mode alone; check only the file part")
    live.add_argument("--report", metavar="FILE.md", help="also write the results as markdown")

    bench = sub.add_parser("bench", help="run the benchmark harness (needs the repository)")
    bench.add_argument("--suite", default="dev", help="task suite folder under bench/tasks")
    bench.add_argument("--repeats", type=int, default=1,
                       help="extra runs per task (4 gives the five-run learning curve)")
    bench.add_argument("--call-ms", type=float, default=0.0,
                       help="simulated wait per offline model call, in ms")
    bench.add_argument("--conditions", default=None, help="reflex, b2 or both (comma-separated)")

    sub.add_parser("doctor", parents=[data], help="check what works on this machine")
    sub.add_parser("config", parents=[data], help="show the active configuration")
    sub.add_parser("models", parents=[data],
                   help="list the local models the model server has (Ollama)")
    return p


def _command_names(parser: argparse.ArgumentParser) -> set[str]:
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            return set(action.choices)
    return set()


def _arranged(parser: argparse.ArgumentParser, argv: list[str]) -> list[str]:
    """Two things argparse cannot do itself.

    ``reflex "Mute the sound"`` is short for ``reflex run "Mute the sound"``. Only a quoted
    request is: ``reflex histroy`` stays a mistake, it must not go to the model as a request.

    ``--sandbox`` takes an optional folder, so argparse would read what follows it, a command
    or a request, as that folder (found while rehearsing the demo, 2 Dec 2026). A folder that
    shares a command's name can still be given as ``--sandbox ./run``.
    """
    commands = _command_names(parser)

    def starts(token: str) -> bool:
        return token in commands or (" " in token.strip() and not token.startswith("-"))

    args, i, first = list(argv), 0, None
    while i < len(args):
        token, rest = args[i], args[i + 1:]
        if token == "--sandbox" and rest:
            if (rest[0].startswith("-") or rest[0] in commands
                    or (starts(rest[0]) and not any(map(starts, rest[1:])))):
                args[i] = "--sandbox=__default__"
            else:
                i += 1  # a folder
        elif token in ("--config", "--data-dir", "--provider"):
            i += 1  # its value
        elif token in ("-y", "--yes", "--json"):  # options of `run`, typed before the request
            first = i if first is None else first
        elif token in commands:
            break
        elif starts(token):
            args.insert(i if first is None else first, "run")
            break
        elif not token.startswith("-"):
            from difflib import get_close_matches

            near = get_close_matches(token, commands, 1)
            words = " ".join(w for w in args[i:] if not w.startswith("-")).strip("'")
            parser.error(f"there is no command '{token}'"
                         + (f", did you mean '{near[0]}'?" if near else ".")
                         + f' To run it as a request: reflex run "{words}"')
        i += 1
    return args


# --------------------------------------------------------------------------- #
# Entry point
# --------------------------------------------------------------------------- #
def main(argv: list[str] | None = None) -> int:
    # Make sure symbols such as ✓ never crash an old Windows console.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(errors="replace")
            except (ValueError, OSError):
                pass
    parser = build_parser()
    args = parser.parse_args(_arranged(parser, list(sys.argv[1:] if argv is None else argv)))
    args.json = getattr(args, "json", False)
    code = _dispatch(parser, args)
    if argv is None and args.command not in ("gui", "bench"):
        _leave(code)
    return code


def _leave(code: int) -> None:
    """End the program now. Python would first take its libraries apart, which costs 45 ms.

    Everything is closed and saved at this point. A thread that must not be cut off (one
    that is not a daemon) still gets the normal way out.
    """
    if any(not t.daemon for t in threading.enumerate() if t is not threading.main_thread()):
        return
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.flush()
        except (AttributeError, OSError, ValueError):  # no console, or the reader went away
            pass
    os._exit(code)


def _dispatch(parser: argparse.ArgumentParser, args) -> int:
    color = False if args.no_color else None
    ui = Display(color=color, verbose=args.verbose)
    # questions and progress: not on stdout when that has to be JSON
    notes = Display(color=color, verbose=args.verbose, stream=sys.stderr) if args.json else ui

    if args.command is None:
        parser.print_help()
        return EXIT_OK
    if args.command == "demo":
        from reflex.cli.demo import run_demo

        return run_demo(ui, args)
    if args.command == "live-check":
        from reflex.cli.livecheck import run_live_check

        return run_live_check(ui, args)
    if args.command == "bench":
        return _bench(ui, args)

    config = load_config(args.config, args.data_dir)
    if args.provider:
        config.llm.provider = args.provider
    sandbox = None
    if args.sandbox:
        sandbox = (config.data_dir / "sandbox") if args.sandbox == "__default__" else Path(
            args.sandbox)

    if args.command == "config":
        return _show_config(config, sandbox)
    if args.command == "tools":
        return _tools(ui, args)
    if args.command == "models":
        return _models(ui, config, args.json)
    if args.command == "gui":
        if not args.classic:
            try:
                from reflex.window import run_window
            except ImportError:  # pip install -e ".[gui]" adds it
                pass
            else:
                from reflex.voice import model_folder

                plain = not (args.sandbox or args.config or args.data_dir or args.provider)
                return run_window(config, sandbox, model_folder(config.data_dir), door=plain)
        try:
            from reflex.gui import run_gui
        except ImportError as exc:  # Ubuntu ships Tkinter separately
            ui.print(f"The window needs Tkinter ({exc}). Ubuntu: sudo apt install python3-tk")
            return EXIT_FAILED
        return run_gui(config, sandbox)

    from reflex.app import build_reflex
    from reflex.voice import model_folder

    voice_model = model_folder(config.data_dir)  # before a sandbox moves the data folder

    def build():
        agent = build_reflex(
            config, sandbox=sandbox, confirm=make_confirm(notes, getattr(args, "yes", False)),
            on_event=(lambda m: notes.print("  " + notes.c(m, "dim"))) if args.verbose else None)
        if args.command in ("run", "shell", "listen", "undo", "forge", "watch"):
            # a little later: loading it would hold up a learned request, which is over by then
            hotkey = threading.Timer(0.3, agent.killswitch.install_hotkey,
                                     [config.killswitch_hotkey])
            hotkey.daemon = True
            hotkey.start()
        if args.command in ("shell", "listen"):
            # the model loads while the request is typed or spoken; `run` has no such pause
            threading.Thread(target=agent.planner.warm_up, daemon=True).start()
        return agent

    if args.command == "listen":
        from reflex.cli.listen import run_listen

        return run_listen(notes, args, voice_model, build)

    agent = build()
    try:
        if args.command == "run":
            if args.request == ["-"]:
                return _run_lines(ui, agent, args.json)
            return _run(ui, agent, " ".join(args.request), args.json)
        if args.command == "shell":
            from reflex.cli.shell import run_shell

            return run_shell(ui, agent, voice_model)
        if args.command == "undo":
            return _run(ui, agent, "undo that", args.json)
        if args.command == "rules":
            return _rules(ui, agent, args)
        if args.command == "watch":
            return _watch(ui, agent, args.json)
        if args.command == "history":
            return _history(ui, agent, args.n, args.json)
        if args.command == "skills":
            return _skills(ui, agent, args)
        if args.command == "habits":
            return _habits(ui, agent, args.json)
        if args.command == "forge":
            from reflex.cli.forge import run_forge

            return run_forge(ui, agent, args)
        if args.command == "doctor":
            return _doctor(ui, agent, voice_model, args.json)
    finally:
        agent.close()
    return EXIT_OK


# --------------------------------------------------------------------------- #
# Confirmation prompt (Confirm tier)
# --------------------------------------------------------------------------- #
def _typed(ui: Display, text: str) -> str | None:
    """What the person types here. None: this is no terminal."""
    if not sys.stdin or not sys.stdin.isatty():
        return None
    try:  # not input(prompt): that prints on stdout when stdout is a file or a pipe
        print(text, end="", file=ui.stream, flush=True)
        return input()
    except EOFError:
        return ""


def make_confirm(ui: Display, auto_yes: bool, ask=None):
    """Build the callback the executor uses for Confirm-tier steps. ``ask`` shows a question and
    returns the answer, None if nobody is there (default: this terminal)."""

    from reflex.core.validate import POWERS_OFF

    ask = ask or (lambda text: _typed(ui, text))

    def confirm(step, decision) -> bool:
        ui.print("  " + ui.c(f"[confirm] {decision.effect}", "yellow", "bold"))
        if decision.reason:
            ui.print("  " + ui.c(f"          reason: {decision.reason}", "yellow"))
        # the model may be wrong, or a web page may have steered it
        person = decision.person or step.tool in ("screen.click", "plan.check", "page.click",
                                                  *POWERS_OFF)
        if auto_yes and not person:
            ui.print("  " + ui.c("          approved (--yes)", "dim"))
            return True
        answer = ask("          Proceed? [y/N] ")
        if answer is None:
            hint = "" if person else "; use --yes"
            ui.print("  " + ui.c(f"          not approved (no terminal to ask{hint})", "dim"))
            return False
        return answer.strip().lower() in ("y", "yes")

    return confirm


# --------------------------------------------------------------------------- #
# Commands
# --------------------------------------------------------------------------- #
def handle_with_killswitch(agent, request: str, found: tuple | None = None):
    """Run a request (or a rule on the files it ``found``) in a worker thread so Ctrl+C can
    trigger the kill switch.

    The executor checks the kill switch between steps, so pressing Ctrl+C
    stops the task cleanly and the undo journal stays consistent.
    """
    box: dict = {}

    def work():
        try:
            box["result"] = agent.watcher.run(*found) if found else agent.handle(request)
        except BaseException as exc:  # pass errors back to the main thread
            box["error"] = exc

    worker = threading.Thread(target=work, daemon=True)
    worker.start()
    while worker.is_alive():
        try:
            worker.join(timeout=0.2)
        except KeyboardInterrupt:
            agent.killswitch.trigger()
            print("\n  kill switch: stopping after the current step...", file=sys.stderr,
                  flush=True)
    if "error" in box:
        raise box["error"]
    agent.wait_background()  # let the Reflex Compiler finish so we can report it
    return box["result"]


def _json(data, indent: int | None = 2, stream=None) -> int:
    """Only ASCII, other letters escaped: no pipe or code page on the way can damage that."""
    print(json.dumps(data, indent=indent, default=str), file=stream, flush=True)
    return EXIT_OK


def _run(ui: Display, agent, request: str, as_json: bool, indent: int | None = 2,
         work=handle_with_killswitch, out=None, err=None) -> int:
    """``work``, ``out`` and ``err`` are for a request that came through the door (door.py)."""
    if not as_json:
        ui.print(ui.c("reflex> ", "bold", "cyan") + request)
    result = work(agent, request)
    if as_json:
        _json(result.model_dump(mode="json", exclude={"plan"}), indent, out)
    else:
        ui.result(result)
    if result.model_calls and agent.llm.note:  # a learned request does not ask for the model
        print(f"reflex: {agent.llm.note}", file=err or sys.stderr)
    if result.success:
        return EXIT_OK
    return EXIT_REFUSED if result.status in ("blocked", "declined", "asked") else EXIT_FAILED


def _run_lines(ui: Display, agent, as_json: bool) -> int:
    """``reflex run -``: one request per line, in order, up to the first that does not succeed."""
    if not sys.stdin or sys.stdin.isatty():
        print("reflex: nothing is piped in; to type several requests use `reflex shell`",
              file=sys.stderr)
        return EXIT_FAILED
    sys.stdin.reconfigure(encoding="utf-8-sig", errors="replace")
    for number, line in enumerate(sys.stdin, 1):
        if line.strip():
            code = _run(ui, agent, line.strip(), as_json, indent=None)
            if code != EXIT_OK:
                print(f"reflex: stopped at line {number}", file=sys.stderr)
                return code
    return EXIT_OK


def _rules(ui: Display, agent, args) -> int:
    if args.change:
        which = f"all {args.command}" if args.number == "all" else f"rule {args.number or ''}"
        return _run(ui, agent, f"{args.change} {which}".strip(), args.json)
    rows = [(saved, agent.ctx.rules.handled(saved.id)) for saved in agent.ctx.rules.all()]
    if args.json:
        return _json([{"number": r.id, "state": r.state, "files": files, "text": r.text,
                       "when": r.rule.when(), "then": r.rule.then()} for r, files in rows])
    if not rows:
        ui.print('No rules yet. Make one: reflex "whenever a PDF lands in Downloads, move it to '
                 'Documents/PDFs"')
        return EXIT_OK
    ui.table(["#", "state", "files", "rule"], [
        [str(r.id), ui.c(r.state, "green" if r.state == "on" else "yellow"), str(files),
         f"{r.rule.when()}: {r.rule.then()}"] for r, files in rows])
    return EXIT_OK


def _watch(ui: Display, agent, as_json: bool) -> int:
    """Run the rules in this terminal until Ctrl+C."""
    from reflex.rules import LOOK_EVERY

    if not (count := len(agent.ctx.rules.all("on"))):
        print("reflex: no rule is on; see `reflex rules`", file=sys.stderr)
        return EXIT_FAILED
    if not as_json:
        ui.print(f"{count} rule(s) on. They work while this runs; Ctrl+C ends it.")
    agent.stay_ready = False  # nobody types here: keep the model that reads papers loaded
    told = ""
    with contextlib.suppress(KeyboardInterrupt):
        while not agent.killswitch.triggered:
            found = agent.watcher.look()
            if (waits := agent.watcher.waits) != told:
                told = waits
                if waits:
                    print(time.strftime("%H:%M:%S  ") + waits, flush=True,
                          file=sys.stderr if as_json else sys.stdout)
            if not found:
                time.sleep(LOOK_EVERY)
                continue
            result = handle_with_killswitch(agent, "", found)
            if as_json:
                _json(result.model_dump(mode="json", exclude={"plan"}), None)
            else:
                ui.print(ui.c(time.strftime("%H:%M:%S  "), "dim") + result.request)
                ui.result(result)
    return EXIT_OK


def _history(ui: Display, agent, n: int, as_json: bool = False) -> int:
    rows = agent.episodes.recent(n)
    if as_json:
        return _json(rows[::-1])
    if not rows:
        ui.print("No requests yet.")
        return EXIT_OK
    table = []
    for r in reversed(rows):
        mark = ui.c(ui.ok_mark, "green") if r["success"] else ui.c(ui.fail_mark, "red")
        table.append([str(r["id"]), mark, r["rung_final"] or "-", f"{(r['total_ms'] or 0):.0f}",
                      str(r["model_calls"]), (r["request"] or "")[:60]])
    ui.table(["#", "ok", "rung", "ms", "calls", "request"], table)
    return EXIT_OK


def _skills(ui: Display, agent, args) -> int:
    store = agent.skills
    action = args.skills_cmd or "list"
    if action == "list" and args.json:
        return _json([{"name": s.name, "state": s.state, "runs": s.runs,
                       "median_ms": s.median_ms, "triggers": s.triggers} for s in store.all()])
    if action == "list":
        rows = []
        for s in store.all():
            color = {"builtin": "grey", "candidate": "yellow", "active": "green",
                     "demoted": "red"}[s.state]
            rows.append([s.name, ui.c(s.state, color), str(s.runs),
                         f"{s.median_ms:.0f}" if s.median_ms else "-",
                         "".join(s.triggers[:1])[:60]])
        ui.table(["name", "state", "runs", "median ms", "trigger"], rows)
        return EXIT_OK
    if action == "show":
        skill = store.get(args.name)
        if skill is None:
            ui.print(f"No skill called '{args.name}'.")
            return EXIT_FAILED
        return _json({k: v for k, v in skill.__dict__.items() if k != "id"})
    if action == "name":
        ok = store.rename(args.old, args.new)
        ui.print(f"Renamed '{args.old}' to '{args.new}'." if ok else "Rename failed.")
        return EXIT_OK if ok else EXIT_FAILED
    if action == "pin":
        ok = store.pin(args.name)
        ui.print(f"'{args.name}' is now active." if ok else f"No skill called '{args.name}'.")
        return EXIT_OK if ok else EXIT_FAILED
    if action == "forget":
        ok = store.delete(args.name)
        ui.print(f"Forgot '{args.name}'." if ok else f"No skill called '{args.name}'.")
        return EXIT_OK if ok else EXIT_FAILED
    return EXIT_FAILED


def _tools(ui: Display, args) -> int:
    import reflex.tools  # noqa: F401
    from reflex.tools.registry import REGISTRY

    tools = sorted((t for t in REGISTRY.values()
                    if not t.hidden and args.area in (None, t.area)), key=lambda t: t.name)
    if args.json:
        return _json([{"name": t.name, "area": t.area, "risk": t.risk.value, "undo": bool(t.undo),
                       "description": t.description} for t in tools])
    rows = []
    for t in tools:
        risk_color = {"safe": "grey", "confirm": "yellow", "blocked": "red"}[t.risk.value]
        rows.append([t.name, ui.c(t.risk.value, risk_color), "yes" if t.undo else "-",
                     t.description[:58]])
    ui.table(["tool", "risk", "undo", "description"], rows)
    ui.print(f"\n  {len(rows)} tools")
    return EXIT_OK


def _habits(ui: Display, agent, as_json: bool) -> int:
    from reflex.learning.habits import find_habits

    habits = find_habits(agent.episodes.requests())
    if as_json:
        return _json([{"count": h.count, "requests": h.requests} for h in habits])
    if not habits:
        ui.print("No repeated routines found yet (a request must repeat 3+ times).")
        return EXIT_OK
    for h in habits[:10]:
        ui.print(f"  {h.count}x  " + "  ->  ".join(h.requests))
    ui.print("\n  Tip: name a learned skill with `reflex skills name <skill> \"lab mode\"`.")
    return EXIT_OK


def _models(ui: Display, config, as_json: bool) -> int:
    """Ask the local model server which models it has downloaded."""
    from reflex.llm.client import LLMClient, LLMError

    client = LLMClient(config.llm)
    if client.provider not in ("ollama", "openai_compat"):
        print(client.note or "`reflex models` needs a local model server: use "
              "--provider ollama (install Ollama from https://ollama.com).", file=sys.stderr)
        return EXIT_FAILED
    try:
        models = client.list_models()
    except LLMError as exc:
        print(f"reflex: {exc}", file=sys.stderr)
        return EXIT_FAILED
    current = config.llm.ollama_model if client.provider == "ollama" \
        else client.compat_settings()[1]
    if as_json:
        return _json({"provider": client.provider, "configured": current, "models": models})
    ui.heading(f"Models on this computer ({client.provider})")
    for name in models:
        mark = ui.c(" <- configured", "green") if name == current else ""
        ui.print(f"  {name}{mark}")
    if current not in models:
        ui.print(ui.c(f"\n  The configured model '{current}' is not in this list. Download it "
                      f"with `ollama pull {current}`, or set ollama_model in reflex.toml to one "
                      "of the names above.", "yellow"))
    return EXIT_OK


def config_provider_is_local(agent) -> bool:
    return agent.llm.provider == "ollama" or agent.llm.config.provider in ("ollama", "auto")


OPTIONAL = {
    "PySide6": 'the window, `reflex gui` (pip install -e ".[gui]")',
    "tkinter": "the plain window, `reflex gui --classic` (Ubuntu: sudo apt install python3-tk)",
    "sherpa_onnx": 'speech to text on this computer (pip install -e ".[voice]")',
    "sounddevice": "the microphone (Ubuntu also needs: sudo apt install libportaudio2)",
    "pynput": "global hotkeys: stop, and hold to talk",
    "pycaw": "Windows volume",
    "comtypes": "clicking inside apps on Windows",
    "gi": "clicking inside apps on Ubuntu (python3-gi, gir1.2-atspi-2.0)",
    "anthropic": "hosted Claude (optional, comparison only)",
    "keyring": "API keys in the OS keyring (hosted providers only)",
    "sentence_transformers": "embedding matcher"}


def _doctor(ui: Display, agent, voice_model: Path, as_json: bool) -> int:
    import platform

    from reflex.voice import MODEL

    ctx, packages = agent.ctx, {}
    local = agent.llm.ollama_status() if config_provider_is_local(agent) else None
    speech = (voice_model / "tokens.txt").exists()
    caps = sorted(ctx.adapter.capabilities())
    for module in OPTIONAL:
        try:
            __import__(module)
            packages[module] = True
        except Exception:  # not installed, or a library it needs is missing
            packages[module] = False
    if as_json:
        return _json({
            "reflex": __version__, "python": platform.python_version(), "os": ctx.os_name,
            "adapter": ctx.adapter.name, "sandbox": ctx.sandbox, "home": ctx.home,
            "folders": ctx.folders, "database": ctx.config.db_path,
            "planner": agent.llm.describe(), "note": agent.llm.note or None,
            "local_model": local and {"ok": local[0], "detail": local[1]},
            "speech_model": speech, "can": caps, "packages": packages})

    def mark(ok: bool, no: str = "x") -> str:
        return ui.c(ui.ok_mark, "green") if ok else ui.c(no, "red" if no == "x" else "grey")

    ui.heading("Reflex doctor")
    ui.print(f"  Reflex       {__version__}")
    ui.print(f"  Python       {platform.python_version()}")
    ui.print(f"  OS           {platform.system()} {platform.release()} -> '{ctx.os_name}'")
    simulated = "  (simulated machine)" if ctx.sandbox else ""
    ui.print(f"  Adapter      {ctx.adapter.name}{simulated}")
    ui.print(f"  Home (~)     {ctx.home}")
    for name, path in ctx.folders.items():
        ui.print(f"  ~/{name:<11}{path}  (moved by the OS, e.g. OneDrive backup)")
    ui.print(f"  Database     {ctx.config.db_path}")
    ui.print(f"  Planner      {agent.llm.describe()}")
    if agent.llm.note:
        ui.print(ui.c(f"               {agent.llm.note}", "yellow"))
    if local:
        ui.print(f"  Local model  {mark(local[0])} {local[1]}")
    ui.print(f"  Speech       {mark(speech, '-')} " + (
        "ready" if speech else f"model not downloaded: `reflex listen --setup` ({MODEL['mb']} MB)"))
    ui.print(f"  Can do       {', '.join(caps) if caps else '-'}")
    ui.heading("Optional packages")
    for module, why in OPTIONAL.items():
        ui.print(f"  {mark(packages[module], '-')} {module:<22} {why}")
    return EXIT_OK


def _show_config(config, sandbox) -> int:
    from dataclasses import asdict

    return _json({**asdict(config), "sandbox": str(sandbox) if sandbox else None})


def _bench(ui: Display, args) -> int:
    """Run bench/run.py when Reflex is used from a clone of the repository."""
    repo = Path(__file__).resolve().parents[2]
    if not (repo / "bench" / "run.py").exists():
        ui.print("The benchmark lives in the repository: clone it and run `python -m bench.run`.")
        return EXIT_FAILED
    sys.path.insert(0, str(repo))
    from bench.run import main as bench_main  # type: ignore

    argv = ["--suite", args.suite, "--repeats", str(args.repeats), "--call-ms", str(args.call_ms)]
    if args.conditions:
        argv += ["--conditions", args.conditions]
    if args.provider:
        argv += ["--provider", args.provider]
    if args.config:
        argv += ["--config", args.config]
    return bench_main(argv + (["--no-color"] if args.no_color else []))


if __name__ == "__main__":
    raise SystemExit(main())
