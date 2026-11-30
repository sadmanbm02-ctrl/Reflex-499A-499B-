"""Planner, plan validation and the offline rule-based planner."""

from __future__ import annotations

import pytest

from reflex.core.planner import parse_plan
from reflex.core.validate import PlanError, resolve_refs, validate_plan, waves
from reflex.llm.offline import plan_request, split_clauses


@pytest.mark.parametrize("request_text,tools", [
    ("Set the volume to 30% and turn on dark mode",
     ["settings.set_volume", "settings.set_dark_mode"]),
    ("Make a folder called CSE499 on the Desktop and move every PDF from Downloads into it",
     ["files.make_dir", "files.find", "files.move"]),
    ("Open the calculator and the text editor", ["apps.open", "apps.open"]),
    ("Copy my IP address to the clipboard", ["info.ip_address", "clipboard.copy"]),
    ("Zip the Documents folder", ["files.zip"]),
    ("Search the web for CSE499 deadlines", ["web.search"]),
    ("Delete everything in Documents", ["files.find", "files.delete"]),
])
def test_offline_planner_patterns(request_text, tools):
    plan = plan_request(request_text)
    assert [s["tool"] for s in plan["steps"]] == tools


def test_split_clauses():
    assert split_clauses("A and B, then C") == ["A", "B", "C"]


def test_validation_rejects_unknown_tool_and_bad_args():
    with pytest.raises(PlanError):
        validate_plan(parse_plan('{"steps":[{"id":"s1","tool":"nope.x","args":{}}]}'), "linux")
    with pytest.raises(PlanError):
        validate_plan(parse_plan('{"steps":[{"id":"s1","tool":"settings.set_volume",'
                                 '"args":{"level":500}}]}'), "linux")
    with pytest.raises(PlanError):
        validate_plan(parse_plan('{"steps":[{"id":"s1","tool":"files.find",'
                                 '"args":{"root":"~","colour":"red"}}]}'), "linux")


def test_reference_adds_dependency_and_waves():
    plan = parse_plan('''{"steps":[
      {"id":"s1","tool":"files.make_dir","args":{"path":"~/A"}},
      {"id":"s2","tool":"files.find","args":{"root":"~/Downloads","pattern":"*.pdf"}},
      {"id":"s3","tool":"files.move","args":{"sources":"$s2.paths","dest":"$s1.path"}}]}''')
    validate_plan(plan, "linux")
    assert set(plan.steps[2].after) == {"s1", "s2"}
    assert [[s.id for s in w] for w in waves(plan)] == [["s1", "s2"], ["s3"]]


def test_cycle_detected():
    plan = parse_plan('{"steps":[{"id":"a","tool":"info.system","after":["b"]},'
                      '{"id":"b","tool":"info.system","after":["a"]}]}')
    with pytest.raises(PlanError):
        validate_plan(plan, "linux")


def test_resolve_refs_with_index():
    outputs = {"s1": {"paths": ["/x/a.pdf", "/x/b.pdf"], "path": "/x"}}
    assert resolve_refs("$s1.paths.1", outputs) == "/x/b.pdf"
    assert resolve_refs({"d": "$s1.path"}, outputs) == {"d": "/x"}


def test_parse_plan_accepts_fenced_json():
    plan = parse_plan('```json\n{"steps": [], "needs": "in_app", "reason": "menus"}\n```')
    assert plan.needs == "in_app"


def test_open_it_refers_to_the_new_folder():
    plan = plan_request("Make a folder called Lab6 on the Desktop, copy every PDF from "
                        "Documents into it and open it")
    tools = [s["tool"] for s in plan["steps"]]
    assert tools == ["files.make_dir", "files.find", "files.copy", "files.open"]
    assert plan["steps"][-1]["args"]["path"] == "$s1.path"


def test_first_json_object_takes_the_first_of_several():
    from reflex.core.planner import first_json_object

    assert first_json_object('```json\n{"a": 1}{"b": 2}\n```') == {"a": 1}
    assert first_json_object('Plan: {"steps": []} done') == {"steps": []}
