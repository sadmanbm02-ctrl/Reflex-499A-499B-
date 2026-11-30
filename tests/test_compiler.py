"""Reflex Compiler: slot generalization and skill templates."""

from __future__ import annotations

from reflex.memory.skills import render, trigger_regex


def test_generalizes_folder_ext_and_locations(agent, home):
    res = agent.handle("Make a folder called CSE499 on the Desktop and move every PDF from "
                       "Downloads into it")
    skill = agent.skills.get(res.skill_compiled)
    trigger = skill.triggers[0]
    assert "{folder}" in trigger and "{ext}" in trigger
    assert skill.steps[1]["args"]["pattern"] == "*.{ext|lower}"
    assert {"type": "path_exists", "path": "~/{location_2}"} in skill.preconditions


def test_int_slot_from_number(agent):
    res = agent.handle("Set the volume to 30% and turn on dark mode")
    skill = agent.skills.get(res.skill_compiled)
    assert skill.slots == {"level": "int"}
    assert skill.steps[0]["args"]["level"] == "{level}"


def test_render_filters_and_types():
    assert render("*.{ext|lower}", {"ext": "PDF"}) == "*.pdf"
    assert render("~/{loc|cap}", {"loc": "desktop"}) == "~/Desktop"
    assert render("{level}", {"level": 30}) == 30


def test_trigger_regex_shapes():
    rx = trigger_regex("open {url}", {"url": "dotted"})
    assert rx.match("Open github.com") and not rx.match("Open calculator")
    rx = trigger_regex("set the volume to {level}%", {"level": "int"})
    assert rx.match("set the volume to 45%").group("level") == "45"


def test_failed_run_is_not_compiled(agent):
    res = agent.handle("Move all PDF files from Nowhere to the Desktop")
    assert not res.success and res.skill_compiled is None


def test_forge_static_check():
    from reflex.learning.forge import static_check

    bad = "import socket\ndef run():\n    eval('1')\n    open('/etc/passwd', 'w')\n"
    report = static_check(bad)
    assert not report.ok and len(report.problems) >= 3
    good = ("def run(args, ctx):\n    return 1\n\ndef verify(args, r, ctx):\n    return True\n\n"
            "def undo(inv, ctx):\n    pass\n")
    assert static_check(good).ok
