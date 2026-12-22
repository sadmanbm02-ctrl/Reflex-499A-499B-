"""``reflex forge``: draft a tool, show it, try it, and keep it only if the user says so."""

from __future__ import annotations

import json
import sys

from reflex.learning import forge
from reflex.llm.client import LLMError
from reflex.safety.guard import check_request

ATTEMPTS = 3


def _yes(question: str) -> bool:
    try:
        return input(f"  {question} [y/N] ").strip().lower() in ("y", "yes")
    except EOFError:
        return False


def run_forge(ui, agent, args) -> int:
    if args.list:
        rows = agent.db.query("SELECT name, verified_uses, code FROM forged_tools "
                              "WHERE approved_by_user=1 ORDER BY name")
        ui.table(["name", "verified uses", "description"],
                 [[r["name"], str(r["verified_uses"]),
                   forge.Draft(**json.loads(r["code"])).description] for r in rows])
        return 0
    if args.forget:
        if forge.forget(agent.db, args.forget):
            ui.print(f"Removed '{args.forget}'.")
            return 0
        ui.print(f"No tool called '{args.forget}'.")
        return 1
    request = " ".join(args.request).strip()
    if not request:
        ui.print('Say what the tool should do: reflex forge "turn the screen off after 7 minutes"')
        return 1
    blocked = check_request(request)
    if blocked:
        ui.print(f"Blocked: {blocked.reason}")
        return 1
    if not (sys.stdin and sys.stdin.isatty()):
        ui.print("A new tool needs a person at a terminal to read it and say yes.")
        return 1
    code = _make(ui, agent.ctx, agent.db, request)
    # A wrong plan learned earlier would be replayed for this request and hide the new tool.
    while (code == 0 and (old := agent.skills.match(request, agent.ctx.os_name)[0])
           and old.skill.state != "builtin"):
        agent.db.execute("DELETE FROM skills WHERE name=?", (old.skill.name,))
        ui.print(f"  Forgot the learned skill '{old.skill.name}', which answered this request.")
    return code


def _make(ui, ctx, db, request: str) -> int:
    client = forge.forge_client(ctx.config.llm)
    feedback = ""
    for attempt in range(1, ATTEMPTS + 1):
        ui.print(f"Writing a tool with {client.describe()} (draft {attempt} of {ATTEMPTS}) ...")
        try:
            draft = forge.draft_tool(request, client, ctx, feedback)
            example = draft.example()
        except (forge.ForgeError, LLMError, ValueError) as exc:
            ui.print(ui.c(f"  No usable draft: {str(exc).splitlines()[0][:200]}", "yellow"))
            if "cannot do this" in str(exc) or client.is_offline:
                return 1
            feedback = str(exc)
            continue
        # Reads run, changes are only listed: the exact old and new values, before asking.
        plan = forge.trial(draft.code, example, draft.changes, ctx, preview=True)
        if plan.message == forge.ALREADY:
            ui.print(f"  Nothing to do: {forge.ALREADY}.")
            return 1
        if not plan.ok:
            ui.print(ui.c(f"  That draft does not work: {plan.message[:200]}", "yellow"))
            feedback = f"{plan.message}\n{draft.code}"
            continue
        ui.print("\n" + "\n".join("    " + line for line in draft.code.strip().splitlines()) + "\n")
        ui.print(f"  You asked: {request}")
        ui.print(f"  Tool forged.{draft.name}, with {example or 'no arguments'}")
        for change in plan.changes:
            ui.print(ui.c(f"  It will change  {change}", "bold"))
        if not plan.changes:
            ui.print("  It only reads; it changes nothing.")
        ui.print("  Check that this is the setting you meant. Reflex cannot know that.")
        if not _yes("Try it now? Changes are made, checked and then put back."):
            return 1
        report = forge.trial(draft.code, example, draft.changes, ctx, allowed=plan.settings)
        for line in report.log:
            ui.print(ui.c(f"    {line}", "dim"))
        if not report.ok:
            ui.print(ui.c(f"  The trial failed: {report.message}", "red"))
            if report.message == "stopped" or report.message.startswith("COULD NOT"):
                return 1
            feedback = f"{report.message}\n{draft.code}"
            continue
        ui.print(ui.c("  The trial passed and every setting is back as it was.", "green"))
        ui.print(f"  The tool's own answer (not checked): {report.summary[:500]}")
        if not _yes("Keep this tool?"):
            return 1
        name = forge.save(db, draft, report.log, plan.settings)
        ui.print(f'  Added forged.{name}. Now ask: reflex run "{request}"')
        ui.print(f"  Wrong result later? reflex undo first, then: reflex forge --forget {name}")
        return 0
    ui.print("No working tool after three drafts.")
    return 1
