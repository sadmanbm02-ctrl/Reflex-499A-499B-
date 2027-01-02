"""Reflex asks back when a request does not say which file or app it means."""

import json

import pytest

from reflex.core.schemas import Plan, Step
from reflex.core.unclear import question
from reflex.llm.client import LLMResponse


def _home(agent, *files):
    home = agent.ctx.home
    for name in ("Desktop", "Documents", "Downloads", "Pictures"):
        (home / name).mkdir(parents=True, exist_ok=True)
    for name in files:
        (home / name).parent.mkdir(parents=True, exist_ok=True)
        (home / name).write_text("x", encoding="utf-8")
    return home


def _find_then(tool, arg, pattern, root="~/Documents", **more):
    return [Step(id="s1", tool="files.find", args={"root": root, "pattern": pattern}),
            Step(id="s2", tool=tool, args={arg: "$s1.paths", **more}, after=["s1"])]


BILLS = ("Documents/bill-march.pdf", "Documents/bill-april.pdf", "Documents/notes.txt")


@pytest.mark.parametrize("request_, steps, names", [
    # one thing is meant, and the words fit two files
    ("Delete the bill", _find_then("files.trash", "paths", "*bill*"), ["bill-march", "bill-april"]),
    ("Please move my bill to the Desktop",
     _find_then("files.move", "sources", "*bill*", dest="~/Desktop"), ["bill-march", "bill-april"]),
    # the planner picked one of them itself
    ("Throw away the bill in Documents",
     [Step(id="s1", tool="files.trash", args={"paths": ["~/Documents/bill-march.pdf"]})],
     ["bill-march", "bill-april"]),
    # the planner made up a name
    ("Rename the bill to paid.pdf",
     [Step(id="s1", tool="files.rename",
           args={"path": "~/Documents/bill.pdf", "new_name": "paid.pdf"})],
     ["bill-march", "bill-april"]),
    ("Put the PDF on the Desktop",
     _find_then("files.move", "sources", "*.pdf", dest="~/Desktop"), ["bill-march", "bill-april"]),
    # it picks by something Reflex cannot see
    ("Delete the unimportant files in Documents", _find_then("files.trash", "paths", "*"),
     ["unimportant", "notes.txt"]),
])
def test_a_request_that_fits_several_files_is_asked_about(agent, request_, steps, names):
    _home(agent, *BILLS)
    asked = question(request_, agent.ctx, steps)
    assert asked and all(name in asked for name in names)


@pytest.mark.parametrize("request_, steps", [
    ("Delete the bill from March", [Step(id="s1", tool="files.trash",
                                         args={"paths": ["~/Documents/bill-march.pdf"]})]),
    ("Delete bill-march.pdf", [Step(id="s1", tool="files.trash",
                                    args={"paths": ["~/Documents/bill-march.pdf"]})]),
    ("Delete all bills in Documents", _find_then("files.trash", "paths", "*bill*")),
    ("Move the PDF files to the Desktop",
     _find_then("files.move", "sources", "*.pdf", dest="~/Desktop")),
    ("move pdf from Documents to Desktop",
     _find_then("files.move", "sources", "*.pdf", dest="~/Desktop")),
    ("Delete the notes in Documents", _find_then("files.trash", "paths", "*notes*")),
    ("Move bill-march.pdf and notes.txt to the Desktop",
     [Step(id="s1", tool="files.move", args={
         "sources": ["~/Documents/bill-march.pdf", "~/Documents/notes.txt"],
         "dest": "~/Desktop"})]),
    ("Rename bill-april.pdf in Documents to the old bill.pdf",
     [Step(id="s1", tool="files.rename",
           args={"path": "~/Documents/bill-april.pdf", "new_name": "the old bill.pdf"})]),
    # the file is made by an earlier step
    ("Write hello in a file called hi.txt and move it to Documents",
     [Step(id="s1", tool="files.write_text", args={"path": "~/Desktop/hi.txt", "text": "hello"}),
      Step(id="s2", tool="files.move",
           args={"sources": ["~/Desktop/hi.txt"], "dest": "~/Documents"}, after=["s1"])]),
    ("Copy the bill to the Desktop", _find_then("files.copy", "sources", "*bill*",
                                                dest="~/Desktop")),
])
def test_a_clear_request_is_not_asked_about(agent, request_, steps):
    _home(agent, *BILLS)
    assert question(request_, agent.ctx, steps) is None


@pytest.mark.parametrize("request_, asks", [
    ("Close that app", True), ("please quit it", True), ("Delete this file", True),
    ("Move it to the Pictures folder", True), ("Delete the file in Downloads", False),
    ("Close the calculator", False), ("Close all apps", False), ("Shut down the computer", False),
    ("Close everything", False), ("Delete the files", False), ("Remove this program", False),
    ("Turn the volume down", False), ("Delete the file notes.txt", False),
    ("Undo that", False), ("Move the window to the left", False),
])
def test_a_request_that_names_nothing_is_asked_about_before_planning(agent, request_, asks):
    _home(agent, *BILLS, "Downloads/one.txt")
    for app in ("calculator", "chrome"):
        agent.ctx.adapter.open_app(app)
    assert bool(question(request_, agent.ctx)) is asks


@pytest.mark.parametrize("request_, asks", [
    ("mute chrome", "chrome"), ("Mute the microphone.", "microphone"),
    ("unmute Spotify", "spotify"),
    ("set the volume to 300%", "100%"), ("Brightness 120", "100%"),
    ("mute", None), ("mute the sound", None), ("unmute my laptop please", None),
    ("mute it in 10 minutes", None), ("mute everything", None), ("volume 100", None),
    ("set the volume to 30%", None),
])
def test_what_the_computer_cannot_do_is_said_before_planning(agent, request_, asks):
    said = question(request_, agent.ctx)
    assert (asks in said) if asks else said is None


def test_with_one_app_open_there_is_nothing_to_ask(agent):
    agent.ctx.adapter.open_app("calculator")
    assert question("Close it", agent.ctx) is None


def test_the_router_asks_and_changes_nothing(agent, monkeypatch):
    home = _home(agent, *BILLS)
    plan = Plan(plan_id="p", goal="g", steps=_find_then("files.trash", "paths", "*bill*"))
    outcome = type("O", (), {"plan": plan, "response": None, "dropped": [], "refused": False,
                             "error": ""})
    monkeypatch.setattr(agent.planner, "plan", lambda request, state: outcome)
    result = agent.handle("Delete the bill")
    assert (result.status, result.success, result.steps) == ("asked", False, [])
    assert "bill-april.pdf or bill-march.pdf" in result.message
    assert len(list((home / "Documents").iterdir())) == 3


@pytest.mark.parametrize("request_, asks", [
    ("Delete the bill", True), ("Rename the bill to paid.pdf", True),
    ("Delete the notes", False), ("Find the place where I put the bill", False)])
def test_a_plan_that_only_searched_is_still_asked_about(agent, request_, asks):
    _home(agent, *BILLS)
    steps = _find_then("files.trash", "paths", "*bill*" if "bill" in request_ else "*notes*")[:1]
    assert bool(question(request_, agent.ctx, steps)) is asks


def test_the_router_asks_when_the_model_only_searches(agent, monkeypatch):
    home = _home(agent, *BILLS)
    look = {"tool": "files.find", "args": {"root": "~/Documents", "pattern": "*bill*"}}
    reply = LLMResponse(json.dumps({"steps": [look]}), "test", "test", tokens_in=5)
    monkeypatch.setattr(agent.planner.client, "complete", lambda *a, **k: reply)
    result = agent.handle("Delete the bill")
    assert result.status == "asked" and "bill-april.pdf or bill-march.pdf" in result.message
    assert (result.model_calls, result.tokens_in) == (2, 10)  # planned twice, both count
    assert len(list((home / "Documents").iterdir())) == 3
