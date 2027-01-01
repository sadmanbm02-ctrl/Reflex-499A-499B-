"""
``reflex shell`` - the interactive command bar, in the terminal.

Type a request and press Enter. Press Enter on an empty line to say it instead.
Lines starting with ":" are shell commands:

    :help      this help
    :undo      reverse the last task (same as typing "undo that")
    :history   recent requests
    :skills    learned skills
    :tools     tool catalogue
    :quit      leave (also Ctrl+D)

Ctrl+C while a task runs = kill switch (stops after the current step).
"""

from __future__ import annotations

from types import SimpleNamespace

from reflex.cli.display import Display

HELP = __doc__.split("Type a request", 1)[1].split("Ctrl+C", 1)[0]


def run_shell(ui: Display, agent, voice_model=None) -> int:
    from reflex.cli.main import _history, _skills, _tools

    speech = None
    where = "sandbox" if agent.ctx.sandbox else agent.ctx.os_name
    ui.print(ui.c("Reflex shell", "bold") + ui.c(f"  ({where} · planner: {agent.llm.describe()})",
                                                 "dim"))
    ui.print(ui.c("Type a request in plain English, or press Enter to say it. "
                  ":help for commands, :quit to leave.", "dim"))
    if agent.llm.note:
        ui.print(ui.c(agent.llm.note, "yellow"))
    while True:
        try:
            line = input(ui.c("reflex> ", "bold", "cyan")).strip()
        except (EOFError, KeyboardInterrupt):
            ui.print()
            return 0
        if not line and voice_model:
            line, speech = _say(ui, agent, voice_model, speech)
        if not line:
            continue
        if line in (":q", ":quit", ":exit", "exit", "quit"):
            return 0
        if line == ":help":
            ui.print("Type a request" + HELP)
        elif line == ":undo":
            _run_quiet(ui, agent, "undo that")
        elif line == ":history":
            _history(ui, agent, 15)
        elif line == ":skills":
            _skills(ui, agent, SimpleNamespace(skills_cmd="list", json=False))
        elif line == ":tools":
            _tools(ui, SimpleNamespace(area=None, json=False))
        elif line.startswith(":"):
            ui.print(f"Unknown command {line}. Type :help")
        else:
            _run_quiet(ui, agent, line)


def _say(ui, agent, voice_model, speech):
    """Listen for one request. The recogniser is loaded the first time and then kept."""
    from reflex import voice
    from reflex.cli.listen import Voice, listen_once, ready

    try:
        if speech is None:
            if not ready(ui, voice_model):
                return "", None
            speech = Voice(voice_model)
        names = voice.names_here(agent.ctx, [s.name for s in agent.skills.all()])
        return listen_once(ui, speech, *names), speech
    except voice.VoiceError as exc:
        ui.print(ui.c(f"  {exc}", "red"))
        return "", None


def _run_quiet(ui, agent, request: str) -> None:
    """Run a request; the shell echoes the request itself, so only print the result."""
    from reflex.cli.main import handle_with_killswitch

    try:
        ui.result(handle_with_killswitch(agent, request))
    except Exception as exc:  # keep the shell alive on unexpected errors
        ui.print(ui.c(f"  error: {exc}", "red"))
