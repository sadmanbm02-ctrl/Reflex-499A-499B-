"""Rules: "whenever a PDF lands in Downloads, move it to Documents/PDFs"."""

import os
import re
import time
from pathlib import Path

import pytest
import yaml

from reflex import rules
from reflex.core.schemas import Plan, Step
from reflex.core.validate import PlanError, validate_plan
from reflex.rules import Rule, order, to_undo, understand

ROOT = Path(__file__).resolve().parents[1]
PDF = "whenever a PDF lands in Downloads, move it to Documents/PDFs"


@pytest.fixture
def quick(monkeypatch):
    """A file counts as complete at once."""
    monkeypatch.setattr(rules, "QUIET", 0)


def lands(agent, name, text="hello", folder="Downloads"):
    path = agent.ctx.resolve(f"~/{folder}") / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def with_rule(make_agent, *texts, **more):
    agent = make_agent(confirm=lambda step, decision: True, **more)
    for name in ("Downloads", "Documents", "Pictures"):
        (agent.ctx.home / name).mkdir(parents=True, exist_ok=True)
    for text in texts:
        result = agent.handle(text)
        assert result.success, result.message
    return agent


def run_all(agent, most=20):
    """What the window and ``reflex watch`` do, until nothing is left."""
    results = []
    while found := agent.watcher.look():
        results.append(agent.watcher.run(*found))
        assert len(results) < most, "this never ends"
    return results


# ---------------------------------------------------------------- the sentence
@pytest.mark.parametrize("text, kind, folder, do", [
    (PDF, "PDF", "~/Downloads", "move it to ~/Documents/PDFs"),
    ("Whenever a new pdf lands in my Downloads folder move it to documents slash pdfs",
     "PDF", "~/Downloads", "move it to ~/Documents/pdfs"),
    ("when i download a pdf file move it to documents", "PDF", "~/Downloads",
     "move it to ~/Documents"),
    ("every time I take a screenshot, move it to Pictures/Shots and tell me", "image",
     "~/Pictures/Screenshots", "move it to ~/Pictures/Shots and tell you"),
    ("Please tell me when a new file arrives in Downloads.", "file", "~/Downloads", "tell you"),
    ("let me know whenever there's a new spreadsheet in the scans folder", "spreadsheet",
     "~/scans", "tell you"),
    ('whenever a word document is saved in Documents, copy it to "My Backup" and then tell me',
     "Word file", "~/Documents", "copy it to ~/My Backup and tell you"),
    ("as soon as a photo comes into downloads, put it in the Trips folder in Pictures", "photo",
     "~/Downloads", "move it to ~/Pictures/Trips"),
])
def test_a_sentence_becomes_a_rule(text, kind, folder, do):
    rule = understand(text)
    assert isinstance(rule, Rule), rule
    assert (rule.kind, rule.folder, rule.then()) == (kind, folder, do)


def test_a_word_in_the_name_can_choose_the_files():
    rule = understand("whenever a file with invoice in its name lands in Downloads, "
                      "move it to Documents")
    assert rule.fits("Invoice-77.pdf") and not rule.fits("holiday.pdf")
    assert rule.when() == 'whenever a new file with "invoice" in its name lands in ~/Downloads'


@pytest.mark.parametrize("text, why", [
    ("whenever a new file lands in Downloads, delete it", 'cannot do this: "delete it"'),
    ("when I download a zip file, unzip it", 'cannot do this: "unzip it"'),
    ("whenever a file arrives in Downloads, move it to Documents and then delete it",
     "and then delete it"),
    ("whenever a unicorn lands in Downloads, move it to Documents", '"unicorn"'),
    ("every time I log in, open Chrome", "I cannot make that rule"),
])
def test_what_a_rule_cannot_do_gets_a_reason(text, why):
    assert why in understand(text)


@pytest.mark.parametrize("text", [
    "every time I save a file it crashes", "every time I open chrome, my pc gets slow",
    "when I save a file it crashes", "what happens when a file lands in downloads",
    "tell me when the last file landed in downloads", "when are we back?",
    "move the PDFs in Downloads to Documents", "delete rules.txt", "rules of chess"])
def test_other_requests_are_left_alone(text):
    assert order(text) is None


def test_no_request_of_the_benchmark_is_about_a_rule():
    files = [yaml.safe_load(f.read_text(encoding="utf-8"))
             for f in (ROOT / "bench" / "tasks").glob("*/*.yaml")]
    tasks = [t for f in files for t in (f if isinstance(f, list) else [f])]
    asked = {t["request"] for t in tasks if isinstance(t.get("request"), str)}
    assert len(asked) > 100
    assert not [text for text in asked if order(text) or to_undo(text)]


# ---------------------------------------------------------------- setting one up
def test_a_rule_is_added_only_after_a_yes_to_exactly_what_it_does(make_agent):
    asked = []
    agent = make_agent(confirm=lambda step, decision: asked.append(decision.effect))
    (agent.ctx.home / "Downloads").mkdir(parents=True, exist_ok=True)
    result = agent.handle(PDF)
    assert result.status == "declined" and result.model_calls == 0
    assert asked == ["from now on, whenever a new PDF lands in ~/Downloads: move it to "
                     "~/Documents/PDFs, without asking each time"]
    assert agent.ctx.rules.all() == []


def test_a_model_cannot_set_up_or_change_a_rule():
    for tool, args in [("rules.add", {"text": PDF}), ("rules.change", {"state": "on"})]:
        with pytest.raises(PlanError):
            validate_plan(Plan(plan_id="p", steps=[Step(id="s1", tool=tool, args=args)]),
                          "windows")


@pytest.mark.parametrize("text, why", [
    ("whenever a PDF lands in the Nowhere folder, tell me", "no folder ~/Nowhere"),
    ("whenever a PDF lands in Downloads, copy it to Downloads", "already"),
    ("whenever a PDF lands in Downloads, move it to "
     + ("C:/Windows/Temp" if os.name == "nt" else "/etc"), "A rule cannot do that"),
    (PDF, "You have this rule already: it is rule 1."),
])
def test_rules_that_make_no_sense_are_refused_without_a_question(make_agent, text, why):
    agent = with_rule(make_agent, PDF)
    agent.executor.confirm = lambda step, decision: pytest.fail("asked")
    result = agent.handle(text)
    assert not result.success and why in result.message


def test_pause_resume_remove_list_and_undo(make_agent):
    agent = with_rule(make_agent, PDF, "whenever a photo lands in Downloads, tell me")
    store = agent.ctx.rules

    def states():
        return [(r.id, r.state) for r in store.all()]

    assert "Which rule?" in agent.handle("pause the rule").message
    assert agent.handle("pause rule one").success
    assert states() == [(1, "paused"), (2, "on")]
    assert agent.handle("resume rule 1").success and agent.handle("remove rule 2").success
    assert states() == [(1, "on")]
    agent.handle("undo")
    assert states() == [(1, "on"), (2, "on")]
    listed = agent.handle("what rules do I have?").steps[0].message
    assert "rule 1 is on: whenever a new PDF lands in ~/Downloads, move it to" in listed
    assert agent.handle("delete all rules").success and states() == []
    assert agent.handle("my rules").success
    assert agent.handle("pause rule 1").message.endswith("You have no rules.")


# ---------------------------------------------------------------- running them
def test_only_new_and_complete_files_are_handled_and_each_once(make_agent, monkeypatch):
    agent = make_agent(confirm=lambda step, decision: True)
    old = lands(agent, "old.pdf")
    assert agent.handle(PDF).success
    now = [100.0]
    monkeypatch.setattr(rules.time, "monotonic", lambda: now[0])
    assert agent.watcher.look() is None
    new = lands(agent, "new.pdf", "first half")
    lands(agent, "film.pdf.crdownload")
    lands(agent, "notes.txt")
    lands(agent, "empty.pdf", "")
    assert agent.watcher.look() is None  # seen for the first time
    now[0] += rules.QUIET * 0.9
    new.write_text("first half, second half", encoding="utf-8")  # still being written
    assert agent.watcher.look() is None
    now[0] += rules.QUIET * 0.9
    assert agent.watcher.look() is None
    now[0] += rules.QUIET * 0.2
    saved, files = agent.watcher.look()
    assert files == [new]
    result = agent.watcher.run(saved, files)
    assert result.success and result.rung == "R0" and result.model_calls == 0
    assert (agent.ctx.home / "Documents" / "PDFs" / "new.pdf").exists() and old.exists()
    now[0] += 5
    assert agent.watcher.look() is None


def test_a_file_that_a_program_is_still_writing_waits(make_agent, quick):
    agent = with_rule(make_agent, PDF)
    with open(agent.ctx.home / "Downloads" / "slow.pdf", "w", encoding="utf-8") as file:
        file.write("half")
        file.flush()
        assert agent.watcher.look() is None
    assert [r.message for r in run_all(agent)] == ["moved slow.pdf to ~/Documents/PDFs"]


def test_a_run_says_what_it_did():
    files = [Path("a.pdf"), Path("b.pdf")]
    both = rules.understand("whenever a PDF lands in Downloads, copy it to Documents and move it "
                            "to Pictures")
    assert both.did(files) == "copied a.pdf, b.pdf to ~/Documents and moved them to ~/Pictures"
    tell = rules.understand("whenever a PDF lands in Downloads, tell me")
    assert tell.did(files[:1]) == "new in ~/Downloads: a.pdf"


def test_two_programs_with_the_same_rules_handle_a_file_once(make_agent, quick):
    one = with_rule(make_agent, "whenever a PDF lands in Downloads, copy it to Documents")
    from reflex.app import build_reflex

    two = build_reflex(one.ctx.config, sandbox=one.ctx.home.parent)
    try:
        lands(one, "a.pdf")
        ready = [w._ready(w.rules.all("on")[0], one.ctx.home / "Downloads")
                 for w in (one.watcher, two.watcher)]
        assert ready[0] and ready[0] == ready[1]  # both saw it at the same time
        assert one.watcher.look() and two.watcher.look() is None
    finally:
        two.close()


def test_undo_means_the_persons_own_task_and_undo_rule_the_rules(make_agent, quick):
    agent = with_rule(make_agent, PDF)
    assert agent.handle("create a folder called Mine on the Desktop").success
    pdf = lands(agent, "a.pdf")
    run_all(agent)
    assert not pdf.exists()
    agent.handle("undo")
    assert not (agent.ctx.home / "Desktop" / "Mine").exists() and not pdf.exists()
    undone = agent.handle("undo rule 1")
    assert undone.status == "undone" and pdf.exists()
    assert run_all(agent) == []  # put back by undo is not new
    assert agent.handle("undo rule 1").message == "Nothing to undo."


def test_rules_do_not_set_each_other_off(make_agent, quick):
    agent = with_rule(make_agent, "whenever a PDF lands in Downloads, copy it to Documents",
                      "whenever a PDF lands in Documents, copy it to Downloads")
    lands(agent, "a.pdf")
    assert len(run_all(agent)) == 1


def test_two_actions_and_one_message_for_several_files(make_agent, quick):
    agent = with_rule(make_agent, "whenever a PDF lands in Downloads, move it to Documents and "
                                  "copy it to Pictures", "whenever a PDF lands in Downloads, "
                                  "tell me")
    for name in "abcd":
        lands(agent, f"{name}.pdf")
    told, moved = run_all(agent)  # the rule that takes the files away comes last
    assert told.steps[0].message.endswith("New in ~/Downloads: a.pdf, b.pdf, c.pdf and 1 more")
    assert moved.request == "rule 1: a.pdf, b.pdf, c.pdf and 1 more" and moved.success
    assert len(list((agent.ctx.home / "Pictures").glob("*.pdf"))) == 4
    assert len(list((agent.ctx.home / "Documents").glob("*.pdf"))) == 4


def test_far_too_many_files_pause_a_rule(make_agent, quick, monkeypatch):
    monkeypatch.setattr(rules, "MOST", 5)
    monkeypatch.setattr(rules, "AT_ONCE", 2)
    agent = with_rule(make_agent, PDF)
    for n in range(9):
        lands(agent, f"{n}.pdf")
    results = run_all(agent)
    assert [r.success for r in results] == [True, True, False]
    assert "I paused rule 1" in results[-1].message
    assert agent.ctx.rules.all()[0].state == "paused"


def test_nobody_is_asked_while_a_rule_runs(make_agent, quick):
    agent = with_rule(make_agent, PDF)
    lands(agent, "a.pdf")
    saved, files = agent.watcher.look()
    agent.executor.confirm = lambda step, decision: pytest.fail("asked")
    saved.rule.steps = lambda files: [Step(id="s1", tool="files.trash",
                                           args={"paths": [str(f) for f in files]})] * 1
    agent.ctx.config.confirm_bulk_threshold = 0
    result = agent.watcher.run(saved, files)
    assert result.status in ("declined", "blocked") and files[0].exists()


def test_rule_runs_are_no_habit(make_agent, quick):
    agent = with_rule(make_agent, PDF)
    for n in range(3):
        lands(agent, "same.pdf", str(n))
        os.utime(agent.ctx.resolve("~/Downloads/same.pdf"), (n + 1, n + 1))
        assert len(run_all(agent)) == 1
    assert not [r for r in agent.episodes.requests() if r["request"].startswith("rule 1")]


# ---------------------------------------------------------------- the command line
def test_the_commands(make_agent, quick, monkeypatch, capsys):
    from reflex.cli import main as cli
    from reflex.cli.display import Display

    agent = with_rule(make_agent)
    ui = Display(color=False)

    def run(*argv):
        args = cli.build_parser().parse_args(argv)
        args.json = getattr(args, "json", False)
        code = (cli._rules(ui, agent, args) if argv[0] == "rules"
                else cli._watch(ui, agent, args.json))
        return code, capsys.readouterr()

    assert "No rules yet" in run("rules")[1].out
    assert run("watch")[0] == cli.EXIT_FAILED
    agent.handle(PDF)
    code, said = run("rules")
    assert code == 0 and re.search(r"1 +on +0 +whenever a new PDF lands in ~/Downloads: move",
                                   said.out)
    assert run("rules", "pause", "1")[0] == 0
    assert '"state": "paused"' in run("rules", "--json")[1].out
    assert run("rules", "resume")[0] == 0  # the only one
    pdf = lands(agent, "a.pdf")

    def stop(seconds):
        raise KeyboardInterrupt

    monkeypatch.setattr(cli.time, "sleep", stop)
    code, said = run("watch")
    assert code == 0 and "rule 1: a.pdf" in said.out and not pdf.exists()
    assert time.strftime("%H:") in said.out
