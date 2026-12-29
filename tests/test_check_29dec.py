"""Regressions for defects found in the check of 29 December 2026 (after v1.0.0)."""

from __future__ import annotations

import zipfile

import pytest

from reflex.core.schemas import Plan, Step, StepRecord
from reflex.learning.compiler import compile_run, learned_wrong
from reflex.memory.skills import Skill
from reflex.tools.registry import REGISTRY


def _run(ctx, name, **args):
    tool = REGISTRY[name]
    return tool.run(tool.args.model_validate(args), ctx)


def _undo(ctx, name, result):
    REGISTRY[name].undo(result.inverse, ctx)


def _in_trash(ctx, text):
    return any(p.read_text(encoding="utf-8", errors="replace") == text
               for p in ctx.config.trash_dir.rglob("*") if p.is_file())


@pytest.mark.parametrize("name, args", [
    ("files.move", {"sources": "~/Desktop/a.txt", "dest": "~/Documents"}),
    ("files.trash", {"paths": "~/Desktop/a.txt"}),
    ("files.rename", {"path": "~/Desktop/a.txt", "new_name": "b.txt"}),
])
def test_undo_never_overwrites_a_newer_file(agent, home, name, args):
    file = home / "Desktop" / "a.txt"
    file.write_text("first", encoding="utf-8")
    result = _run(agent.ctx, name, **args)
    file.write_text("newer", encoding="utf-8")
    _undo(agent.ctx, name, result)
    assert file.read_text(encoding="utf-8") == "newer"
    assert (home / "Desktop" / "a (1).txt").read_text(encoding="utf-8") == "first"


def test_undo_keeps_what_the_user_changed_since(agent, home):
    file, copy = home / "Desktop" / "note.txt", home / "Documents" / "note.txt"
    written = _run(agent.ctx, "files.write_text", path="~/Desktop/note.txt", text="hello")
    copied = _run(agent.ctx, "files.copy", sources="~/Desktop/note.txt", dest="~/Documents")
    for path in (file, copy):
        path.write_text(f"my work in {path.parent.name}", encoding="utf-8")
    _undo(agent.ctx, "files.copy", copied)
    _undo(agent.ctx, "files.write_text", written)
    assert not file.exists() and not copy.exists()
    assert _in_trash(agent.ctx, "my work in Desktop")
    assert _in_trash(agent.ctx, "my work in Documents")


def test_moving_a_file_to_its_own_folder_leaves_it_alone(agent, home):
    (home / "Desktop" / "in.txt").write_text("x", encoding="utf-8")
    (home / "Documents" / "there.txt").write_text("y", encoding="utf-8")
    result = _run(agent.ctx, "files.move", dest="~/Documents",
                  sources=["~/Documents/there.txt", "~/Desktop/in.txt"])
    assert result.output["count"] == 1 and "1 already there" in result.message
    assert (home / "Documents" / "there.txt").exists()
    assert not (home / "Documents" / "there (1).txt").exists()
    assert len(result.output["paths"]) == 2  # a later step still gets both files


@pytest.mark.parametrize("sources", [["~/Desktop/no.txt"], ["~/Desktop/a.txt", "~/no.txt"], []])
def test_a_zip_without_its_files_is_not_done(agent, home, sources):
    (home / "Desktop" / "a.txt").write_text("a", encoding="utf-8")
    result = _run(agent.ctx, "files.zip", sources=sources, dest="~/Desktop/out.zip")
    assert not result.ok and not (home / "Desktop" / "out.zip").exists()


def test_a_folder_zipped_into_itself_does_not_hold_the_zip(agent, home):
    (home / "Desktop" / "f").mkdir()
    (home / "Desktop" / "f" / "a.txt").write_text("a", encoding="utf-8")
    result = _run(agent.ctx, "files.zip", sources="~/Desktop/f", dest="~/Desktop/f/f.zip")
    with zipfile.ZipFile(result.output["path"]) as zf:
        assert zf.namelist() == ["f/a.txt"]


def test_a_rename_can_change_only_the_case(agent, home):
    (home / "Desktop" / "readme.txt").write_text("x", encoding="utf-8")
    tool = REGISTRY["files.rename"]
    args = tool.args(path="~/Desktop/readme.txt", new_name="README.txt")
    result = tool.run(args, agent.ctx)
    names = [p.name for p in (home / "Desktop").iterdir()]
    assert result.ok and tool.verify(args, result, agent.ctx)
    assert "README.txt" in names and "readme.txt" not in names
    tool.undo(result.inverse, agent.ctx)
    assert "readme.txt" in [p.name for p in (home / "Desktop").iterdir()]


def test_a_learned_split_is_named_after_the_new_dataset(agent):
    request = "download the credit-g dataset and split it"
    steps = [Step(id="s1", tool="data.fetch", args={"name": "credit-g"}),
             Step(id="s2", tool="data.split",
                  args={"path": "$s1.path", "out": "~/Downloads/split_credit_g"})]
    done = [StepRecord(step_id=s.id, tool=s.tool, args=s.args, rung="R1", ok=True, verified=True)
            for s in steps]
    skill = compile_run(request, Plan(plan_id="p", rung="R1", steps=steps), done, agent.skills)
    assert skill.triggers == ["download the {name} dataset and split it"]
    slot = "name"
    plan = skill.to_plan({slot: "titanic"})
    assert plan.steps[1].args["out"] == "~/Downloads/split_titanic"
    assert not learned_wrong(skill, plan)

    old = Skill(**{**skill.__dict__, "steps": [{**skill.steps[0]}, steps[1].model_dump()]})
    assert learned_wrong(old, old.to_plan({slot: "titanic"}))  # learned by version 1.0.0
