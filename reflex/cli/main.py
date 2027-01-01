"""
The ``reflex`` command - Reflex's interface (replaces the PySide6 GUI).

Teacher's feedback for CSE499A: "command line instead of GUI". Everything the
command bar and activity panel did is available here:

    reflex run "Set the volume to 30% and turn on dark mode"   one request
    reflex listen                                              say one request (offline)
    reflex shell                                               interactive prompt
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
"""

from __future__ import annotations

import argparse
import json
import sys
import threading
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
        epilog='Example: reflex --sandbox run "Make a folder called CSE499 on the Desktop '
               'and move every PDF from Downloads into it"',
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

    run = sub.add_parser("run", help="carry out one request")
    run.add_argument("request", nargs="+", help="the request in plain English")
    run.add_argument("-y", "--yes", action="store_true",
                     help="approve Confirm-tier steps automatically (Blocked is still refused)")
    run.add_argument("--json", action="store_true", help="print the result as JSON")

    shell = sub.add_parser("shell", help="interactive prompt (type requests, :help for commands)")
    shell.add_argument("-y", "--yes", action="store_true", help="auto-approve Confirm-tier steps")

    listen = sub.add_parser("listen", help="say one request, stop talking, and it runs (offline)")
    listen.add_argument("-y", "--yes", action="store_true", help="auto-approve Confirm-tier steps")
    listen.add_argument("--json", action="store_true", help="print the result as JSON")
    listen.add_argument("--text", action="store_true",
                        help="only print what was heard, run nothing (for pipes)")
    listen.add_argument("--wav", metavar="FILE", help="take the sound from a 16 kHz mono WAV")
    listen.add_argument("--setup", action="store_true", help="download the speech model")
    listen.add_argument("--check", action="store_true",
                        help="read 20 sentences aloud and see how well you are heard")

    window = sub.add_parser("gui", help="open the window (same agent, one long-lived process)")
    window.add_argument("--classic", action="store_true",
                   help="the plain Tkinter window, also used when PySide6 is not installed")
    sub.add_parser("undo", help="reverse the last task")

    hist = sub.add_parser("history", help="recent requests with rung, timing and model calls")
    hist.add_argument("-n", type=int, default=15, help="how many (default 15)")

    sk = sub.add_parser("skills", help="manage the skill library")
    sk_sub = sk.add_subparsers(dest="skills_cmd", metavar="ACTION")
    sk_sub.add_parser("list", help="list skills (default)")
    show = sk_sub.add_parser("show", help="show one skill in full")
    show.add_argument("name")
    name = sk_sub.add_parser("name", help='give a skill a name, e.g. "lab mode"')
    name.add_argument("old")
    name.add_argument("new")
    pin = sk_sub.add_parser("pin", help="trust a skill now (make it active)")
    pin.add_argument("name")
    forget = sk_sub.add_parser("forget", help="delete a learned skill")
    forget.add_argument("name")

    tools = sub.add_parser("tools", help="list the tool catalogue")
    tools.add_argument("--area", help="only one area, e.g. files")

    sub.add_parser("habits", help="suggest routines from requests you repeat")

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

    sub.add_parser("doctor", help="check what works on this machine")
    sub.add_parser("config", help="show the active configuration")
    sub.add_parser("models", help="list the local models the model server has (Ollama)")
    return p


def _command_names(parser: argparse.ArgumentParser) -> set[str]:
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            return set(action.choices)
    return set()


def _sandbox_before_command(argv: list[str], commands: set[str]) -> list[str]:
    """``--sandbox run "..."`` means the default sandbox, not a sandbox folder named "run".

    ``--sandbox`` takes an optional folder, so argparse would otherwise read the
    command name as that folder (found while rehearsing the demo, 2 Dec 2026).
    A folder that happens to share a command's name can still be given as
    ``--sandbox ./run`` or ``--sandbox=run``.
    """
    fixed = list(argv)
    for i, token in enumerate(fixed[:-1]):
        if token == "--sandbox" and fixed[i + 1] in commands:
            fixed[i] = "--sandbox=__default__"
    return fixed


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
    args = parser.parse_args(_sandbox_before_command(
        list(sys.argv[1:] if argv is None else argv), _command_names(parser)))
    ui = Display(color=False if args.no_color else None, verbose=args.verbose)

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
        return _show_config(ui, config, sandbox)
    if args.command == "tools":
        return _tools(ui, args)
    if args.command == "models":
        return _models(ui, config)
    if args.command == "gui":
        if not args.classic:
            try:
                from reflex.window import run_window
            except ImportError:  # pip install "reflex-desktop[gui]" adds it
                pass
            else:
                from reflex.voice import model_folder

                return run_window(config, sandbox, model_folder(config.data_dir))
        try:
            from reflex.gui import run_gui
        except ImportError as exc:  # Ubuntu ships Tkinter separately
            ui.print(f"The window needs Tkinter ({exc}). Ubuntu: sudo apt install python3-tk")
            return EXIT_FAILED
        return run_gui(config, sandbox)

    from reflex.app import build_reflex
    from reflex.voice import model_folder

    voice_model = model_folder(config.data_dir)  # before a sandbox moves the data folder

    def build(ui: Display):
        agent = build_reflex(
            config, sandbox=sandbox,
            confirm=make_confirm(Display(stream=sys.stderr) if getattr(args, "json", False)
                                 else ui, getattr(args, "yes", False)),
            on_event=(lambda m: ui.print("  " + ui.c(m, "dim"))) if args.verbose else None)
        agent.killswitch.install_hotkey(config.killswitch_hotkey)
        if args.command in ("run", "shell", "listen"):
            _start_local_model(ui, agent)
        return agent

    if args.command == "listen":
        from reflex.cli.listen import run_listen

        return run_listen(ui, args, voice_model, build)

    agent = build(ui)
    try:
        if args.command == "run":
            return _run(ui, agent, " ".join(args.request), args.json)
        if args.command == "shell":
            from reflex.cli.shell import run_shell

            return run_shell(ui, agent, voice_model)
        if args.command == "undo":
            return _run(ui, agent, "undo that", False)
        if args.command == "history":
            return _history(ui, agent, args.n)
        if args.command == "skills":
            return _skills(ui, agent, args)
        if args.command == "habits":
            return _habits(ui, agent)
        if args.command == "forge":
            from reflex.cli.forge import run_forge

            return run_forge(ui, agent, args)
        if args.command == "doctor":
            return _doctor(ui, agent)
    finally:
        agent.close()
    return EXIT_OK


# --------------------------------------------------------------------------- #
# Confirmation prompt (Confirm tier)
# --------------------------------------------------------------------------- #
def make_confirm(ui: Display, auto_yes: bool):
    """Build the callback the executor uses for Confirm-tier steps."""

    from reflex.core.validate import POWERS_OFF

    def confirm(step, decision) -> bool:
        ui.print("  " + ui.c(f"[confirm] {decision.effect}", "yellow", "bold"))
        if decision.reason:
            ui.print("  " + ui.c(f"          reason: {decision.reason}", "yellow"))
        # the model may be wrong, or a web page may have steered it
        person = step.tool in ("screen.click", "plan.check", "page.click", *POWERS_OFF)
        if auto_yes and not person:
            ui.print("  " + ui.c("          approved (--yes)", "dim"))
            return True
        if not sys.stdin or not sys.stdin.isatty():
            hint = "" if person else "; use --yes"
            ui.print("  " + ui.c(f"          not approved (no terminal to ask{hint})", "dim"))
            return False
        try:
            answer = input("          Proceed? [y/N] ").strip().lower()
        except EOFError:
            return False
        return answer in ("y", "yes")

    return confirm


# --------------------------------------------------------------------------- #
# Commands
# --------------------------------------------------------------------------- #
def handle_with_killswitch(agent, request: str):
    """Run a request in a worker thread so Ctrl+C can trigger the kill switch.

    The executor checks the kill switch between steps, so pressing Ctrl+C
    stops the task cleanly and the undo journal stays consistent.
    """
    box: dict = {}

    def work():
        try:
            box["result"] = agent.handle(request)
        except BaseException as exc:  # pass errors back to the main thread
            box["error"] = exc

    worker = threading.Thread(target=work, daemon=True)
    worker.start()
    while worker.is_alive():
        try:
            worker.join(timeout=0.2)
        except KeyboardInterrupt:
            agent.killswitch.trigger()
            print("\n  kill switch: stopping after the current step...", flush=True)
    if "error" in box:
        raise box["error"]
    agent.wait_background()  # let the Reflex Compiler finish so we can report it
    return box["result"]


def _run(ui: Display, agent, request: str, as_json: bool) -> int:
    if not as_json:
        ui.print(ui.c("reflex> ", "bold", "cyan") + request)
    result = handle_with_killswitch(agent, request)
    if as_json:
        print(result.model_dump_json(indent=2, exclude={"plan"}))
    else:
        ui.result(result)
    if result.success:
        return EXIT_OK
    return EXIT_REFUSED if result.status in ("blocked", "declined", "asked") else EXIT_FAILED


def _history(ui: Display, agent, n: int) -> int:
    rows = agent.episodes.recent(n)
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
    if action == "list":
        rows = []
        for s in store.all():
            color = {"builtin": "grey", "candidate": "yellow", "active": "green",
                     "demoted": "red"}[s.state]
            rows.append([s.name, ui.c(s.state, color), str(s.runs),
                         f"{s.median_ms:.0f}" if s.median_ms else "-", s.triggers[0][:60]])
        ui.table(["name", "state", "runs", "median ms", "trigger"], rows)
        return EXIT_OK
    if action == "show":
        skill = store.get(args.name)
        if skill is None:
            ui.print(f"No skill called '{args.name}'.")
            return EXIT_FAILED
        ui.print(json.dumps({k: v for k, v in skill.__dict__.items() if k != "id"}, indent=2))
        return EXIT_OK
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
    from reflex.tools.registry import catalogue

    rows = []
    for t in catalogue():
        if args.area and t.area != args.area:
            continue
        risk_color = {"safe": "grey", "confirm": "yellow", "blocked": "red"}[t.risk.value]
        rows.append([t.name, ui.c(t.risk.value, risk_color), "yes" if t.undo else "-",
                     t.description[:58]])
    ui.table(["tool", "risk", "undo", "description"], rows)
    ui.print(f"\n  {len(rows)} tools")
    return EXIT_OK


def _habits(ui: Display, agent) -> int:
    from reflex.learning.habits import find_habits

    habits = find_habits(agent.episodes.requests())
    if not habits:
        ui.print("No repeated routines found yet (a request must repeat 3+ times).")
        return EXIT_OK
    for h in habits[:10]:
        ui.print(f"  {h.count}x  " + "  ->  ".join(h.requests))
    ui.print("\n  Tip: name a learned skill with `reflex skills name <skill> \"lab mode\"`.")
    return EXIT_OK


def _start_local_model(ui: Display, agent) -> None:
    """Load the local model in the background, so it is ready by the time R1 needs it."""
    if agent.llm.note:  # stderr, so `run --json` output stays clean
        print(f"reflex: {agent.llm.note}", file=sys.stderr)
    if agent.llm.provider == "ollama":
        threading.Thread(target=agent.planner.warm_up, daemon=True).start()


def _models(ui: Display, config) -> int:
    """Ask the local model server which models it has downloaded."""
    from reflex.llm.client import LLMClient, LLMError

    client = LLMClient(config.llm)
    if client.provider not in ("ollama", "openai_compat"):
        ui.print(client.note or "`reflex models` needs a local model server: use "
                 "--provider ollama (install Ollama from https://ollama.com).")
        return EXIT_FAILED
    try:
        models = client.list_models()
    except LLMError as exc:
        ui.print(ui.c(str(exc), "red"))
        return EXIT_FAILED
    current = config.llm.ollama_model if client.provider == "ollama" \
        else client.compat_settings()[1]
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


def _doctor(ui: Display, agent) -> int:
    import platform

    ctx = agent.ctx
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
    if config_provider_is_local(agent):
        ok, why = agent.llm.ollama_status()
        mark = ui.c(ui.ok_mark, "green") if ok else ui.c("x", "red")
        ui.print(f"  Local model  {mark} {why}")
    caps = sorted(ctx.adapter.capabilities())
    ui.print(f"  Can do       {', '.join(caps) if caps else '-'}")
    optional = {"tkinter": "the plain window, `reflex gui --classic` (Ubuntu: sudo apt "
                "install python3-tk)",
                "anthropic": "hosted Claude (optional, comparison only)",
                "sentence_transformers": "embedding matcher", "pynput": "global kill-switch "
                "hotkey", "pycaw": "Windows volume", "comtypes": "clicking inside apps on Windows",
                "gi": "clicking inside apps on Ubuntu (python3-gi, gir1.2-atspi-2.0)",
                "keyring": "API keys in the OS keyring (hosted providers only)",
                "PySide6": "the designed window, `reflex gui` (pip install reflex-desktop[gui])",
                "sherpa_onnx": "speech to text on this computer (pip install "
                "reflex-desktop[voice])", "sounddevice": "the microphone"}
    ui.heading("Optional packages")
    for module, why in optional.items():
        try:
            __import__(module)
            ui.print(f"  {ui.c(ui.ok_mark, 'green')} {module:<22} {why}")
        except Exception:
            ui.print(f"  {ui.c('-', 'grey')} {module:<22} {why}")
    return EXIT_OK


def _show_config(ui: Display, config, sandbox) -> int:
    from dataclasses import asdict

    data = asdict(config)
    data["sandbox"] = str(sandbox) if sandbox else None
    ui.print(json.dumps(data, indent=2, default=str))
    return EXIT_OK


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
