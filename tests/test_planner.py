"""Planner, plan validation and the offline rule-based planner."""

from __future__ import annotations

import pytest

from reflex.core.planner import drop_unasked, parse_plan
from reflex.core.schemas import Plan, Step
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


def test_the_label_column_is_not_taken_for_the_file():
    plan = validate_plan(Plan(plan_id="p", steps=[
        Step(id="s1", tool="data.fetch", args={"name": "iris"}),
        Step(id="s2", tool="data.split", args={"path": "$s1.target"}),
        Step(id="s3", tool="data.train", args={"path": "$s1.path", "target": "$s1.target"}),
    ]), "linux")
    assert plan.steps[1].args == {"path": "$s1.path"} and plan.steps[1].after == ["s1"]
    assert plan.steps[2].args["target"] == "$s1.target"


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


def test_a_reference_inside_text_waits_for_its_step_and_is_filled_in():
    plan = parse_plan('''{"steps":[
      {"id":"s1","tool":"power.battery","args":{}},
      {"id":"s2","tool":"clipboard.copy","args":{"text":"Battery $s1.percent%, costs $5.00"}},
      {"id":"s3","tool":"clipboard.copy","args":{"text":"$5.00 and $HOME.bak"}}]}''')
    validate_plan(plan, "linux")
    assert plan.steps[1].after == ["s1"] and plan.steps[2].after == []
    outputs = {"s1": {"percent": 80}}
    assert resolve_refs(plan.steps[1].args, outputs) == {"text": "Battery 80%, costs $5.00"}
    assert resolve_refs("$5.00", outputs) == "$5.00"


@pytest.mark.parametrize("text,filled", [
    ("Plan: $s1.summary.", "Plan: Balanced."),
    ("$s1.summary.", "Balanced."),
    ("$s1.summary.txt", None),  # whole argument: unchanged, no such output
    ("copy of $s1.summary.txt", "copy of Balanced.txt"),
    ("files: $s1.paths", "files: /a, /b"),
    ("first $s1.paths.0 of $s1.results.0.url", "first /a of http://x"),
    ("said: $s1.quoted", "said: $s1.summary"),  # inserted text is not expanded again
])
def test_resolve_refs_inside_text(text, filled):
    outputs = {"s1": {"summary": "Balanced", "paths": ["/a", "/b"], "quoted": "$s1.summary",
                      "results": [{"url": "http://x"}]}}
    if filled is None:
        with pytest.raises(PlanError):
            resolve_refs(text, outputs)
    else:
        assert resolve_refs(text, outputs) == filled
    assert resolve_refs("$s1.paths", outputs) == ["/a", "/b"]  # whole argument keeps the list


def test_a_missing_output_inside_text_is_an_error():
    with pytest.raises(PlanError):
        resolve_refs("got $s1.nothing", {"s1": {"summary": "x"}})


def test_no_reference_inside_a_web_address():
    outputs = {"s1": {"text": "secret", "url": "https://example.org/a"}}
    assert resolve_refs({"url": "$s1.url"}, outputs) == {"url": "https://example.org/a"}
    with pytest.raises(PlanError):
        resolve_refs({"url": "https://example.org/?q=$s1.text"}, outputs)
    with pytest.raises(PlanError):  # and before anything runs
        validate_plan(parse_plan('{"steps":[{"id":"s1","tool":"clipboard.paste","args":{}},'
                                 '{"id":"s2","tool":"web.read",'
                                 '"args":{"url":"https://example.org/?q=$s1.text"}}]}'), "linux")


@pytest.mark.parametrize("request_text,plan,left", [
    ("How much battery do I have left?", ["power.battery", "notify.send"], ["power.battery"]),
    ("Organize the Desktop by type", ["files.organize_by_type", "notify.send"],
     ["files.organize_by_type"]),
    ("Zip it and let me know", ["files.zip", "notify.send"], ["files.zip", "notify.send"]),
    ("Download https://x.org/a.pdf", ["web.download", "files.open"], ["web.download"]),
    ("Download https://x.org/a.pdf and open it", ["web.download", "files.open"],
     ["web.download", "files.open"]),
    ("Left handed mouse", ["info.system", "files.write_text", "notify.send"], ["info.system"]),
    ("Note the battery", ["power.battery", "files.write_text"],
     ["power.battery", "files.write_text"]),
    ("Zip it, give me a heads-up", ["files.zip", "notify.send"], ["files.zip", "notify.send"]),
    ("Rename a and pull it up", ["files.rename", "files.open"], ["files.rename", "files.open"]),
    ("Do the thing", ["notify.send"], ["notify.send"]),  # never leaves an empty plan
    ("Do the thing", ["notify.send", "files.open"], ["notify.send"]),
])
def test_unasked_add_on_steps_are_dropped(request_text, plan, left):
    steps = [Step(id=f"s{n}", tool=tool) for n, tool in enumerate(plan, 1)]
    kept, dropped = drop_unasked(request_text, steps)
    assert [s.tool for s in kept] == left
    assert sorted(s.id for s in kept + dropped) == [s.id for s in steps]


def test_a_step_another_step_waits_for_is_not_dropped():
    steps = [Step(id="s1", tool="files.write_text"), Step(id="s2", tool="files.zip", after=["s1"])]
    assert drop_unasked("Zip it", steps) == (steps, [])
