"""One test for each fault that the first comparison (branch 499B, December 2026) showed."""

from __future__ import annotations

import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

import reflex.tools  # noqa: F401
from reflex.core.planner import (
    Planner,
    PlanOutcome,
    answer_it,
    ends_with_save,
    is_question,
    name_the_copy,
    rename_the_copy,
    split_in_two,
    without_window_buttons,
)
from reflex.core.schemas import Plan, Step
from reflex.core.unclear import point_at, question, size_as_said
from reflex.core.validate import validate_plan
from reflex.learning.compiler import compile_run, learned_wrong
from reflex.llm.client import LLMResponse
from reflex.memory.skills import Skill, trigger_regex
from reflex.perception.page import page_left_alone, without_address
from reflex.safety.policy import Risk
from reflex.tools.data import SplitArgs
from reflex.tools.registry import REGISTRY


def _put(agent, *names):
    for name in names:
        (agent.ctx.home / name).parent.mkdir(parents=True, exist_ok=True)
        (agent.ctx.home / name).write_text("x", encoding="utf-8")


def _find(ctx, **args):
    tool = REGISTRY["files.find"]
    return tool.run(tool.args.model_validate(args), ctx)


def _plan(monkeypatch, agent, *steps):
    plan = Plan(plan_id="p", goal="g", steps=list(steps))
    monkeypatch.setattr(agent.planner, "plan", lambda request, state: SimpleNamespace(
        plan=plan.model_copy(deep=True), response=None, dropped=[], refused=False, error=""))


def test_find_looks_in_sub_folders_for_a_full_name_only(agent):
    _put(agent, "Documents/lab/ohm.txt", "Documents/.git/ohm.txt")
    found = _find(agent.ctx, root="~/Documents", pattern="ohm.txt")
    assert found.output["count"] == 1 and "lab/ohm.txt" in found.message.replace("\\", "/")
    assert _find(agent.ctx, root="~/Documents", pattern="*.txt").output["count"] == 0


def test_doing_nothing_is_not_success(agent, monkeypatch):
    _put(agent, "Documents/a.txt")
    _plan(monkeypatch, agent,
          Step(id="s1", tool="files.find", args={"root": "~/Documents", "pattern": "*.csv"}),
          Step(id="s2", tool="files.move", after=["s1"],
               args={"sources": "$s1.paths", "dest": "~/Desktop"}))
    result = agent.handle("Move the csv files in Documents to the Desktop")
    assert not result.success and "nothing to do" in result.message
    monkeypatch.setattr("reflex.core.router.everyday", lambda *_: None)  # the planned way
    result = agent.handle("Move the csv files in Documents to the Desktop")
    assert not result.success and "nothing matched" in result.message


@pytest.mark.parametrize("app, request_, blocked", [
    ("chrome", "Close the browser", False),
    ("calculator", "Close the browser", True),
    ("chrome", "Close the calculator", True)])
def test_the_browser_may_be_called_browser(agent, app, request_, blocked):
    decision = agent.shield.check_step("apps.close", {"name": app}, request_)
    assert (decision.tier is Risk.BLOCKED) == blocked


def test_a_guessed_name_is_asked_about(agent):
    _put(agent, "Documents/report-may.docx", "Documents/report-june.docx")
    trash = Step(id="s1", tool="files.trash", args={"paths": ["~/Documents/report"]})
    assert "report-may" in question("Delete the report", agent.ctx, Plan(
        plan_id="p", goal="g", steps=[trash]).steps)


def test_two_files_with_the_same_name_are_asked_about(agent):
    _put(agent, "Documents/a/plan.txt", "Documents/b/plan.txt")
    steps = [Step(id="s1", tool="files.find", args={"root": "~/Documents", "pattern": "plan.txt"}),
             Step(id="s2", tool="files.trash", args={"paths": "$s1.paths"}, after=["s1"])]
    asked = question("Delete plan.txt in Documents", agent.ctx, steps)
    assert asked and "plan.txt" in asked


def test_text_in_the_middle_of_a_request_is_one_slot(agent, monkeypatch):
    _plan(monkeypatch, agent,
          Step(id="s1", tool="clipboard.copy", args={"text": "See you at 5"}))
    assert agent.handle("Copy the text See you at 5 to the clipboard").success
    again = agent.handle("Copy the text bring the blue folder to the clipboard")
    assert again.rung == "R0" and again.success
    assert agent.ctx.adapter.clipboard_get() == "bring the blue folder"


READ = Step(id="s1", tool="files.read_text", args={"path": "~/a.txt"})
OPEN = Step(id="s1", tool="web.open_url", args={"url": "https://example.org"})


@pytest.mark.parametrize("request_, step, tools", [
    ("When is the exam in a.txt?", READ, ["files.read_text", "ai.ask"]),
    ("What does https://example.org say about prices?", OPEN, ["web.read", "ai.ask"]),
    ("Read a.txt", READ, ["files.read_text"]),
    ("Could you open https://example.org?", OPEN, ["web.open_url"])])
def test_a_question_gets_an_answer(request_, step, tools):
    assert [s.tool for s in answer_it(request_, [step.model_copy(deep=True)])] == tools
    assert is_question(request_) == (len(tools) == 2)


def test_the_copy_is_renamed_not_the_original():
    steps = rename_the_copy([
        Step(id="s1", tool="files.copy", args={"sources": ["~/a.txt"], "dest": "~/Desktop"}),
        Step(id="s2", tool="files.rename", args={"path": "~/a.txt", "new_name": "b.txt"})])
    assert (steps[1].args["path"], steps[1].after) == ("$s1.paths.0", ["s1"])


@pytest.mark.parametrize("request_, sources, dest, named", [
    ("Duplicate a.tex in Documents as a-old.tex", "~/Documents/a.tex", "~/Documents", True),
    ("Duplicate a.tex as 'my old a.tex'", ["~/a.tex"], "~/a.tex", True),
    ("Move a.tex to Pictures under the name b.tex", "$s1.paths", "~/Pictures/", True),
    ("Copy a.tex as b.tex", "~/a.tex", "~/b.tex", False),  # it has the name already
    ("Copy the folder notes as b.tex", "~/notes", "~/Documents", False),
    ("Copy a.tex and c.tex as b.tex", ["~/a.tex", "~/c.tex"], "~/Documents", False),
    ("Copy a.tex to Documents as soon as you can", "~/a.tex", "~/Documents", False)])
def test_a_copy_gets_the_name_the_plan_left_out(request_, sources, dest, named):
    find = Step(id="s1", tool="files.find", args={"root": "~", "pattern": "a.tex"})
    copy = Step(id="s2", tool="files.copy", args={"sources": sources, "dest": dest})
    name_the_copy(request_, [find, copy])
    name = {"'": "my old a.tex", "D": "a-old.tex", "M": "b.tex"}
    want = f"{dest.replace('/a.tex', '').rstrip('/')}/" + name["'" if "'" in request_
                                                              else request_[0]] if named else dest
    assert copy.args["dest"] == want


@pytest.mark.parametrize("name", ["files.copy", "files.move"])
@pytest.mark.parametrize("dest, target", [
    ("~/Backup", "Backup/a.txt"), ("~/New/b.txt", "New/b.txt")])
def test_a_folder_that_is_missing_is_made(agent, name, dest, target):
    _put(agent, "a.txt")
    tool = REGISTRY[name]
    result = tool.run(tool.args.model_validate({"sources": "~/a.txt", "dest": dest}), agent.ctx)
    assert result.ok and (agent.ctx.home / target).read_text(encoding="utf-8") == "x"


def test_a_page_to_search_is_not_only_read():
    read = [Step(id="s1", tool="web.read", args={"url": "https://example.org/shop"})]
    assert page_left_alone("Go to example.org/shop and look for headphones there", read)
    assert not page_left_alone("What does example.org/shop say?", read)


def test_the_address_is_not_part_of_what_to_do_on_the_page():
    assert without_address("On https://example.org/x click Next") == "On the website click Next"


def test_open_the_settings_is_planned_once_more():
    plans = [{"steps": [{"id": "s1", "tool": "settings.read", "args": {"setting": "other"},
                         "after": []}]},
             {"steps": [{"id": "s1", "tool": "apps.open", "args": {"name": "settings"},
                         "after": []}]}]
    calls = []

    def complete(system, user, schema=None, **_):
        calls.append(user)
        return LLMResponse(json.dumps(plans[len(calls) - 1]), "test", "m")

    planner = Planner(SimpleNamespace(provider="fake", complete=complete), "linux")
    outcome = planner.plan("Open the Bluetooth settings", {})
    assert [s.tool for s in outcome.plan.steps] == ["apps.open"] and len(calls) == 2


def test_apps_to_open_are_taken_from_the_request_and_no_model_is_asked():
    planner = Planner(SimpleNamespace(provider="fake"), "linux")
    outcome = planner.plan("Please start the terminal and the settings for me", {})
    assert outcome.response.calls == 0
    assert [(s.tool, s.args) for s in outcome.plan.steps] == [
        ("apps.open", {"name": "terminal"}), ("apps.open", {"name": "settings"})]


def test_a_delete_that_only_looks_is_planned_once_more_and_never_done():
    look = {"steps": [{"tool": "files.find", "args": {"root": "~/Documents", "pattern": "*a*"}}]}
    calls = []

    def complete(system, user, schema=None, **_):
        calls.append(user)
        return LLMResponse(json.dumps(look), "test", "m")

    planner = Planner(SimpleNamespace(provider="fake", complete=complete), "linux")
    assert "only looks" in planner.plan("Delete the letter", {}).error and len(calls) == 2
    assert planner.plan("Find the letter", {}).plan and len(calls) == 3


@pytest.mark.parametrize("request_, save", [
    ("Change the text of the open note to Buy milk and save it", True),
    ("Make line 1 bold, then save the document.", True),
    ("Save the file", True),
    ("Replace the text of the open note with Save the whales", False),
    ("Change the title to Notes and save it as notes.txt", False),
    ("Make the first line bold", False)])
def test_save_it_is_a_step_of_its_own(request_, save):
    assert ends_with_save(request_) == save


def _ground(request, actions, done=(), finished=True, button="Close"):
    window = {"window": "memo.txt - Editor", "handle": 7, "elements": [
        {"id": "e1", "role": "Document", "name": "text", "editable": True},
        {"id": "e2", "role": "Button", "name": button}]}
    prompts = []

    def complete(system, user, schema=None, **_):
        prompts.append(user)
        return SimpleNamespace(text=json.dumps({"actions": actions, "done": finished}), model="m",
                               ms=1.0, input_tokens=0, output_tokens=0, prompt_ms=0.0)

    planner = Planner(SimpleNamespace(provider="fake", complete=complete), "linux")
    return planner.ground(request, window, list(done)), prompts[0]


def test_the_save_comes_after_the_edit_and_close_is_not_offered():
    request, write = "Change the text to Buy milk and save it", {
        "do": "set_text", "element": "e1", "text": "Buy milk"}
    outcome, prompt = _ground(request, [write])
    assert [(s.tool, s.after) for s in outcome.steps] == [("ui.set_text", []), ("ui.save", ["s1"])]
    assert outcome.done and "'Close'" not in prompt and "save" not in prompt
    assert not _ground(request, [])[0].steps  # nothing was changed yet
    assert _ground(request, [], ["set_text 'text'"])[0].steps[0].tool == "ui.save"
    assert not _ground(request, [], ["set_text 'text'", "saved 'memo.txt'"])[0].steps
    with_button = _ground(request, [write], button="Save")  # then the model is to press it
    assert [s.tool for s in with_button[0].steps] == ["ui.set_text"] and "save" in with_button[1]
    assert "'Close'" in _ground("Close this window", [])[1]
    assert without_window_buttons("x", [{"name": "Close"}]) == [{"name": "Close"}]


class _Desk:
    """An editor that marks unsaved changes, with a dialog or another window in the way."""

    def __init__(self, title="*memo.txt - Editor", front=7, after="memo.txt - Editor"):
        self.title, self.front, self.after, self.pressed = title, front, after, []

    def window(self, request, handle):
        return 7, self.title

    def activate(self, handle):
        return True

    def foreground(self):
        return self.front


@pytest.mark.parametrize("desk, message, ok", [
    (_Desk(), "saved 'memo.txt - Editor'", True),
    (_Desk(title="memo.txt - Editor"), "nothing to check", True),
    (_Desk(front=9), "did not save", False),
    (_Desk(after="*memo.txt - Editor"), "", False)])
def test_saving_is_checked_in_the_title(agent, monkeypatch, desk, message, ok):
    def act(where, reply, size):
        desk.pressed.append(reply["key"])
        desk.title = desk.after

    monkeypatch.setattr("reflex.baselines.vision_react.act", act)
    monkeypatch.setattr(agent.ctx.adapter, "screen", lambda: desk, raising=False)
    agent.ctx.ui_snapshot = {"handle": 7, "window": "memo.txt - Editor", "elements": []}
    out = agent.executor.run(Plan(plan_id="p", rung="R2", steps=[
        Step(id="s1", tool="ui.save", args={"window": "memo.txt - Editor"})]), "save it", 1)
    assert out.ok == ok and message in (out.records[0].message + out.message)
    assert desk.pressed == ([] if desk.front == 9 else ["ctrl+s"])  # never into another window
    if ok:
        assert "cannot take back" in agent.handle("undo that").warnings[0]


GONE = [Step(id="s1", tool="files.trash", args={"paths": ["~/Documents/recipe"]})]
ELSEWHERE = [Step(id="s1", tool="files.find", args={"root": "~/Desktop", "pattern": "*recipe*"}),
             Step(id="s2", tool="files.trash", args={"paths": "$s1.paths"}, after=["s1"])]


@pytest.mark.parametrize("steps", [GONE, ELSEWHERE, []])
@pytest.mark.parametrize("files, status", [
    (["Documents/recipe.docx"], "done"), (["Pictures/old/recipe.png"], "done"),
    (["Documents/recipe-a.docx", "Downloads/recipe-b.docx"], "asked"),
    (["Documents/recipe.docx", "Downloads/recipe.docx"], "asked"), (["Documents/a.txt"], "no")])
def test_delete_the_recipe_finds_the_recipe(monkeypatch, agent, steps, files, status):
    _put(agent, "Documents/notes.txt", *files)
    plan = Plan(plan_id="p", steps=steps, needs=None if steps else "unsupported")
    monkeypatch.setattr(agent.planner, "plan", lambda request, state: PlanOutcome(plan, None))
    result = agent.handle("Delete the recipe")
    assert result.status == status or status == "no" and not result.success
    left = [name for name in files if (agent.ctx.home / name).exists()]
    assert left == ([] if status == "done" else files)
    assert (agent.ctx.home / "Documents/notes.txt").exists()


def test_rename_the_diary_without_its_folder(monkeypatch, agent):
    _put(agent, "Documents/diary.txt")
    plan = Plan(plan_id="p", steps=[
        Step(id="s1", tool="files.find", args={"root": "~/Desktop", "pattern": "diary*"}),
        Step(id="s2", tool="files.rename", args={"path": "$s1.paths.0", "new_name": "day.txt"},
             after=["s1"])])
    monkeypatch.setattr(agent.planner, "plan", lambda request, state: PlanOutcome(plan, None))
    assert agent.handle("Rename the diary to day.txt").success
    assert (agent.ctx.home / "Documents/day.txt").exists()


@pytest.mark.parametrize("request_", [
    "Remove the background from photo.png and make it smaller", "Delete the printer",
    "Delete the old recipe", "Delete the recipes", "Delete the recipe folder"])
def test_what_is_not_one_named_file_stays_with_the_planner(agent, request_):
    _put(agent, "Documents/recipe.docx", "Documents/photo.png")
    plan = Plan(plan_id="p", steps=[], needs="unsupported")
    assert point_at(request_, agent.ctx, plan) == (plan, None)


def test_trashing_what_is_not_there_is_no_success(agent):
    tool = REGISTRY["files.trash"]
    _put(agent, "Documents/a.txt")
    result = tool.run(tool.args.model_validate({"paths": ["~/Documents/b"]}), agent.ctx)
    assert not result.ok and "Not found" in result.message
    both = tool.args.model_validate({"paths": ["~/Documents/b", "~/Documents/a.txt"]})
    result = tool.run(both, agent.ctx)
    assert result.ok and "moved 1 item(s)" in result.message and "Not found" in result.message


@pytest.mark.parametrize("instruction, reused", [
    ("Calculate 47 multiplied by 12", False),  # the old sum must not answer a new one
    ("Work out the sum", True),
])
def test_a_learned_sum_does_not_answer_the_next_one(agent, instruction, reused):
    request = "work out 47 times 12"
    step = Step(id="s1", tool="ai.ask", args={"instruction": instruction, "text": "47 times 12"})
    record = SimpleNamespace(ok=True, verified=True)
    skill = compile_run(request, Plan(plan_id="p", steps=[step]), [record],
                        agent.skills)
    trigger = trigger_regex(skill.triggers[0], skill.slots)
    assert trigger.match(request)
    assert bool(trigger.match("work out 25 times 16")) is reused


def test_a_wrong_skill_from_an_older_version_is_learned_again(agent, monkeypatch):
    def copy(text):
        return Step(id="s1", tool="clipboard.copy", args={"text": text})

    agent.skills.save(Skill(name="old", triggers=["remember the sum {text}"], state="active",
                            slots={"text": "str"}, os_tags=["linux", "windows"],
                            steps=[copy("47 times 12 is 564").model_dump()]))
    _plan(monkeypatch, agent, copy("400"))
    result = agent.handle("remember the sum 25 times 16")
    agent.wait_background()
    assert result.rung == "R1" and result.success and "older version" in str(result.warnings)
    assert agent.skills.get("old").state == "demoted"
    assert agent.handle("remember the sum 25 times 16").rung == "R0"  # the new skill


def test_an_older_skill_that_names_its_own_split_is_not_replayed():
    split = Step(id="s1", tool="data.split", args={"path": "~/a.csv", "out": "~/split"})
    for path, wrong in [("~/split/train.csv", True), ("$s1.path/train.csv", False)]:
        train = Step(id="s2", tool="data.train", args={"path": path, "target": "y"})
        skill = Skill(name="s", triggers=["split and train"], slots={}, os_tags=["linux"],
                      steps=[split.model_dump(), train.model_dump()])
        assert learned_wrong(skill, skill.to_plan({})) is wrong


@pytest.mark.parametrize("made, saved", [
    (Step(id="s1", tool="data.split", args={"path": "~/a.csv", "out": "~/split"}), "~/split"),
    (Step(id="s1", tool="data.fetch", args={"name": "wine"}), "~/Downloads/wine.csv"),
    (Step(id="s1", tool="web.download", args={"url": "https://example.org/a/m.csv?x=1"}),
     "~/Downloads/m.csv"),
    (Step(id="s1", tool="files.zip", args={"sources": "~/a", "dest": "~/a.zip"}), "~/a.zip")])
def test_a_later_step_reads_the_new_file_not_an_old_one_with_that_name(made, saved):
    use = Step(id="s2", tool="files.copy", args={"sources": [saved, "~/b"], "dest": "~/Pictures"})
    plan = validate_plan(Plan(plan_id="p", steps=[made, use]), "windows")
    assert plan.steps[1].args == {"sources": ["$s1.path", "~/b"], "dest": "~/Pictures"}
    assert plan.steps[1].after == ["s1"]


def test_training_uses_the_split_just_made(agent, home):
    pytest.importorskip("sklearn")
    old = home / "Downloads" / "split"  # empty: training on it would fail
    old.mkdir(parents=True)
    plan = validate_plan(Plan(plan_id="p", steps=[
        Step(id="s1", tool="data.fetch", args={"name": "iris"}),
        Step(id="s2", tool="data.split", args={"path": "$s1.path", "out": "~/Downloads/split"}),
        Step(id="s3", tool="data.train", args={"path": "~/Downloads/split/train.csv",
                                               "target": "target", "model": "knn"})]), "windows")
    out = agent.executor.run(plan, "download the iris dataset, split it and train knn", 1)
    assert out.ok, out.message
    assert (home / "Downloads" / "split (1)" / "train.csv").is_file()


@pytest.mark.parametrize("given, shares", [
    ({}, (0.7, 0.15, 0.15)), ({"train": 0.8, "test": 0.2}, (0.8, 0, 0.2)),
    ({"train": 0.8, "val": 0.2}, (0.8, 0.2, 0)), ({"train": 0.8}, (0.8, 0.1, 0.1)),
    ({"test": 0.15}, (0.7, 0.15, 0.15)), ({"train": 0.6, "test": 0.4}, (0.6, 0, 0.4)),
    ({"train": 0.6667, "test": 0.3334}, (0.6667, 0, 0.3334)),
    ({"train": 0.8, "val": 0.1, "test": 0.1}, (0.8, 0.1, 0.1))])
def test_a_share_left_out_of_a_split_gets_what_remains(given, shares):
    args = SplitArgs.model_validate({"path": "iris.csv", **given})
    assert (args.train, args.val, args.test) == pytest.approx(shares)


@pytest.mark.parametrize("given", [
    {"train": 0.8, "test": 0.3}, {"train": 0.5, "val": 0.1, "test": 0.1}, {"train": 0, "test": 1},
    {"train": "a lot"}])
def test_shares_that_do_not_add_up_are_still_refused(given):
    with pytest.raises(ValidationError):
        SplitArgs.model_validate({"path": "iris.csv", **given})


def test_an_80_20_split_has_no_validation_part(agent, home):
    pytest.importorskip("sklearn")
    out = agent.executor.run(validate_plan(Plan(plan_id="p", steps=[
        Step(id="s1", tool="data.fetch", args={"name": "iris"}),
        Step(id="s2", tool="data.split", args={"path": "$s1.path", "train": 0.8, "test": 0.2}),
        Step(id="s3", tool="data.train", args={"path": "$s2.path", "target": "$s1.target",
                                               "model": "knn"})]), "windows"), "split iris", 1)
    assert out.ok, out.message
    assert out.outputs["s2"]["counts"] == {"train": 120, "test": 30}


@pytest.mark.parametrize("request_, shares", [
    ("split iris 80/20", {"train": 0.8, "val": 0, "test": 0.2}),
    ("split it 75:25 and train knn on it", {"train": 0.75, "val": 0, "test": 0.25}),
    ("split iris 80/10/10", None), ("split iris 80/20 into train and validation", None),
    ("split ~/dev/values.csv 80/20", {"train": 0.8, "val": 0, "test": 0.2}),
    ("split iris into test and train 20/80", {"train": 0.8, "val": 0, "test": 0.2}),
    ("split iris 80/20 and wine 70/30", None), ("split iris 80/20 with a dev set", None),
    ("split the file of 20/12/2026", None), ("split iris 80/30", None)])
def test_two_shares_in_a_request_mean_train_and_test(request_, shares):
    planned = {"train": 0.8, "val": 0.15, "test": 0.05}
    steps = split_in_two(request_, [Step(id="s1", tool="data.split",
                                         args={"path": "iris.csv", **planned})])
    assert steps[0].args == {"path": "iris.csv", **(shares or planned)}


def test_one_pair_of_shares_does_not_change_two_splits():
    plan = [Step(id=f"s{n}", tool="data.split", args={"path": f"{n}.csv", "train": 0.7,
                                                      "val": 0, "test": 0.3}) for n in (1, 2)]
    after = split_in_two("split 1.csv 80/20, and 2.csv", plan)
    assert [s.args["train"] for s in after] == [0.7, 0.7]


def _sized(agent):
    """Downloads with files of 1, 2 and 3 MB, the smallest one the newest."""
    folder = agent.ctx.home / "Downloads" / "sizes"
    folder.mkdir(parents=True)
    for n, name in enumerate(["b.zip", "a.iso", "c.pdf"], start=1):
        (folder / name).write_bytes(b"x" * n * 1024 * 1024)
        os.utime(folder / name, (1_800_000_000 - n, 1_800_000_000 - n))
    return folder


@pytest.mark.parametrize("args, names", [
    ({"bigger_than_mb": 1.5}, ["a.iso", "c.pdf"]), ({"smaller_than_mb": 2.5}, ["a.iso", "b.zip"]),
    ({"order": "largest", "limit": 1}, ["c.pdf"]),
    ({"order": "newest"}, ["b.zip", "a.iso", "c.pdf"]),
    ({"order": "oldest", "limit": 1}, ["c.pdf"]), ({"order": "smallest", "limit": 1}, ["b.zip"]),
    ({"bigger_than_mb": 9}, []), ({}, ["a.iso", "b.zip", "c.pdf"])])
def test_find_by_size_and_date(agent, args, names):
    tool = REGISTRY["files.find"]
    found = tool.run(tool.args(root=str(_sized(agent)), **args), agent.ctx)
    assert [Path(p).name for p in found.output["paths"]] == names
    by_size = "bigger_than_mb" in args or args.get("order") == "largest"
    assert ("c.pdf (3.0 MB)" in found.message) == (by_size and "c.pdf" in names)


def test_empty_files_are_still_found(agent):
    folder = _sized(agent)
    (folder / "empty.txt").touch()
    assert _find(agent.ctx, root=str(folder)).output["count"] == 4
    assert _find(agent.ctx, root=str(folder), smaller_than_mb=1.5).output["count"] == 2


def test_big_files_are_moved_without_asking_which(agent):
    _sized(agent)
    steps = [Step(id="s1", tool="files.find", args={"root": "~/Downloads/sizes",
                                                    "bigger_than_mb": 1.5}),
             Step(id="s2", tool="files.move", args={"sources": "$s1.paths", "dest": "~/Documents"})]
    say = "Move all files bigger than 1.5 MB from Downloads to Documents"
    assert question(say, agent.ctx, steps) is None
    steps[0].args.pop("bigger_than_mb")
    assert "bigger" in question(say, agent.ctx, steps)


@pytest.mark.parametrize("say, args, asks", [
    ("Delete the oldest file in Downloads", {"order": "oldest", "limit": 1}, False),
    ("Delete the oldest file in Downloads", {"order": "newest", "limit": 1}, True),
    ("Delete the oldest file in Downloads", {"order": "oldest", "limit": 2}, True),
    ("Delete the old files in Downloads", {"order": "oldest", "limit": 1}, True),
    ("Delete the 2 oldest files in Downloads", {"order": "oldest", "limit": 2}, False),
    ("Delete the two oldest files in Downloads", {"order": "oldest", "limit": 2}, False),
    ("Delete the 2 oldest files in Downloads", {"order": "oldest", "limit": 1}, True),
    ("Delete the oldest files in Downloads", {"order": "oldest", "limit": 1}, True),
    ("Delete the second oldest file in Downloads", {"order": "oldest", "limit": 1}, True),
    ("Delete all files except the newest in Downloads", {"order": "newest", "limit": 1}, True),
    ("Find the 2 oldest files in Downloads and delete them", {"order": "oldest", "limit": 1},
     True),
    ("Delete the biggest file in Downloads", {"order": "largest", "limit": 1}, False),
    ("Find the biggest video in Downloads and move it to Videos",
     {"pattern": "*.zip|*.iso|*.pdf", "order": "largest", "limit": 1}, False),
    ("Move files smaller than 1500 KB to Documents", {"smaller_than_mb": 1.5}, False),
    ("Move files smaller than 1500 KB to Documents", {"smaller_than_mb": 1500}, True),
    ("Move files smaller than 1.5 MB to Documents", {"bigger_than_mb": 1.5}, True),
    ("Move files smaller than 1.5 MB to Documents", {"smaller_than_mb": 1.5, "limit": 1}, True),
    ("Move files over 1.5 MB to Documents", {}, True),
    ("Move files over 1.5 MB to Documents", {"bigger_than_mb": 1.5}, False),
    ("Move files over 0.001 GB to Documents", {"bigger_than_mb": 1}, False),
    ("Move files over ten megabytes to Documents", {"bigger_than_mb": 1}, True),
    ("Move files over 100M to Documents", {}, True),
    ("Move files no more than 1.5 MB to Documents", {"bigger_than_mb": 1.5}, True),
    ("Move the oldest 2025 invoice to Documents", {"order": "oldest", "limit": 2025}, True),
    ("Move the biggest file and the 3 biggest videos to Documents",
     {"order": "largest", "limit": 1}, True),
    ("Move files over 1.2.3 MB to Documents", {"bigger_than_mb": 1.2}, True),
    ("Find the files over 1.5 MB and delete them", {"bigger_than_mb": 1}, True),
    ("Find the files over 1.5 MB and delete them", {"bigger_than_mb": 1.5}, False),
    ("Delete all files except those over 1.5 MB", {"bigger_than_mb": 1.5}, True),
    ("Move all files between 1 MB and 2 MB to Documents", {"bigger_than_mb": 1}, True),
    ("Move the old files over 1.5 MB to Documents", {"bigger_than_mb": 1.5}, True)])
def test_no_question_only_if_the_search_picks_just_what_was_said(agent, say, args, asks):
    _sized(agent)
    steps = [Step(id="s1", tool="files.find", args={"root": "~/Downloads/sizes", **args}),
             Step(id="s2", tool="files.move", args={"sources": "$s1.paths", "dest": "~/Documents"})
             if "ove " in say else
             Step(id="s2", tool="files.trash", args={"paths": "$s1.paths"})]
    assert bool(question(say, agent.ctx, steps)) is asks


@pytest.mark.parametrize("say, planned, args", [
    ("Find files bigger than 5 KB", {"bigger_than_mb": 5}, {"bigger_than_mb": 5 / 1024}),
    ("Find files bigger than 5 GB", {"smaller_than_mb": 5},
     {"bigger_than_mb": 5120, "smaller_than_mb": 0}),
    ("Find files smaller than 500 KB", {"smaller_than_mb": 0.5}, {"smaller_than_mb": 0.5}),
    ("Find files bigger than 5 MB", {"bigger_than_mb": "5 MB"}, {"bigger_than_mb": 5}),
    ("What is the smallest file in Downloads?", {"order": "smallest"},
     {"order": "smallest", "limit": 1}),
    ("What are the 3 smallest files?", {"order": "smallest", "limit": 1},
     {"order": "smallest", "limit": 3}),
    # not clear, or not about this search: the plan stays
    ("Find report.pdf and make it smaller than 5 MB", {"pattern": "report.pdf"},
     {"pattern": "report.pdf"}),
    ("Find files between 1 MB and 5 MB", {"bigger_than_mb": 1}, {"bigger_than_mb": 1}),
    ("Show the folder, newest first", {"order": "newest"}, {"order": "newest"}),
    ("Move files over 100M from Downloads", {"bigger_than_mb": 100}, {"bigger_than_mb": 100}),
    ("Find files no more than 5 MB", {"smaller_than_mb": 5}, {"smaller_than_mb": 5}),
    ("Find the oldest 2025 invoice", {"order": "oldest", "limit": 1},
     {"order": "oldest", "limit": 1}),
    ("Find the biggest file and the 3 biggest videos", {"order": "largest", "limit": 3},
     {"order": "largest", "limit": 3}),
    ("List my files with the newest at the top", {"order": "newest"}, {"order": "newest"}),
    ("List the newest files", {"order": "newest"}, {"order": "newest"})])
def test_the_size_in_the_request_wins(say, planned, args):
    steps = size_as_said(say, [Step(id="s1", tool="files.find", args=dict(planned))])
    assert steps[0].args == args


def test_two_searches_keep_their_own_sizes():
    plan = [Step(id="s1", tool="files.find", args={"bigger_than_mb": 10}),
            Step(id="s2", tool="files.find", args={"smaller_than_mb": 1})]
    size_as_said("Move files over 10 MB to Videos and files under 1 MB to Documents", plan)
    assert [s.args for s in plan] == [{"bigger_than_mb": 10}, {"smaller_than_mb": 1}]


@pytest.mark.parametrize("say, asks", [
    ("Find lecture01.pdf and move it to Documents", False), ("Find it and delete it", True),
    ("Please go and delete it", True), ("Delete it", True)])
def test_it_may_be_what_the_request_named_before(agent, say, asks):
    _put(agent, "Downloads/lecture01.pdf", "Downloads/b.txt")
    assert bool(question(say, agent.ctx)) is asks


def test_the_search_that_picks_must_be_the_one_that_is_used(agent):
    _sized(agent)
    steps = [Step(id="s1", tool="files.find", args={"root": "~/Downloads/sizes",
                                                    "order": "oldest", "limit": 1}),
             Step(id="s2", tool="files.find", args={"root": "~/Downloads/sizes"}),
             Step(id="s3", tool="files.trash", args={"paths": "$s2.paths"})]
    assert question("Delete the oldest file in Downloads", agent.ctx, steps)


@pytest.mark.parametrize("wanted, asks", [("$s1.paths.0", False), ("$s1.paths.1", True)])
def test_the_first_of_an_ordered_search_is_the_oldest(agent, wanted, asks):
    _sized(agent)
    steps = [Step(id="s1", tool="files.find", args={"root": "~/Downloads/sizes",
                                                    "order": "oldest"}),
             Step(id="s2", tool="files.trash", args={"paths": wanted})]
    assert bool(question("Delete the oldest file in Downloads", agent.ctx, steps)) is asks


def test_a_size_in_a_file_name_is_no_condition(agent):
    _put(agent, "Downloads/clip-10mb.mp4", "Downloads/b.txt")
    steps = [Step(id="s1", tool="files.trash", args={"paths": ["~/Downloads/clip-10mb.mp4"]})]
    assert question("Delete clip-10mb.mp4 from Downloads", agent.ctx, steps) is None


def test_a_cut_list_says_how_many_there_were(agent):
    tool = REGISTRY["files.find"]
    args = {"root": str(_sized(agent)), "order": "largest", "limit": 1}
    assert "1 of 3 file(s)" in tool.run(tool.args(**args), agent.ctx).message


LOOKED = [Step(id="s2", tool="files.find", args={"root": "~/Desktop", "pattern": "plan.txt"}),
          Step(id="s3", tool="files.move", args={"sources": "$s2.paths.0", "dest": "~/Desktop/New"},
               after=["s1", "s2"])]
NAMED = [Step(id="s2", tool="files.move", args={"sources": "~/Desktop/plan.txt",
                                                "dest": "~/Desktop/New"}, after=["s1"])]


@pytest.mark.parametrize("steps", [LOOKED, NAMED])
@pytest.mark.parametrize("say, files, status", [
    ("Make a folder New on the Desktop and move plan.txt into it", ["Downloads/plan.txt"], "done"),
    ("Make a folder New on the Desktop and move plan.txt into it",
     ["Downloads/plan.txt", "Documents/plan.txt"], "asked"),
    ("Make a folder New on the Desktop and move plan.txt into it",
     ["Desktop/plan.txt", "Documents/plan.txt"], "done"),
    ("Make a folder New on the Desktop and move plan.txt from the Desktop into it",
     ["Downloads/plan.txt"], "failed")])
def test_a_file_for_a_new_folder_is_looked_for_elsewhere(monkeypatch, agent, steps, say, files,
                                                         status):
    _put(agent, *files)
    plan = Plan(plan_id="p", steps=[
        Step(id="s1", tool="files.make_dir", args={"path": "~/Desktop/New"}),
        *(s.model_copy(deep=True) for s in steps)])
    monkeypatch.setattr(agent.planner, "plan", lambda request, state: PlanOutcome(plan, None))
    assert agent.handle(say).status == status
    home = agent.ctx.home
    assert (home / "Desktop/New/plan.txt").exists() == (status == "done")
    assert [f for f in files if not (home / f).exists()] == (files[:1] if status == "done" else [])
