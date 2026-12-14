"""
Schema-constrained decoding: the grammar Reflex builds from its own tool catalogue.
"""

from __future__ import annotations

import json

import pytest

import reflex.tools  # noqa: F401  (registers the tools)
from reflex.core.planner import first_json_object, parse_plan
from reflex.core.validate import validate_plan
from reflex.llm.grammar import plan_schema, react_schema
from reflex.tools.registry import catalogue


def _step_shapes(os_name):
    return plan_schema(os_name)["anyOf"][0]["properties"]["steps"]["items"]["anyOf"]


@pytest.mark.parametrize("os_name", ["windows", "linux"])
def test_one_step_shape_per_tool_and_only_for_this_os(os_name):
    shapes = _step_shapes(os_name)
    assert sorted(s["properties"]["tool"]["const"] for s in shapes) == \
        sorted(t.name for t in catalogue(os_name))


def test_a_tool_can_only_take_its_own_arguments():
    shapes = {s["properties"]["tool"]["const"]: s for s in _step_shapes("windows")}
    move = shapes["files.move"]["properties"]["args"]
    assert move["additionalProperties"] is False
    assert set(move["properties"]) == {"sources", "dest"}
    assert move["required"] == ["sources", "dest"]  # a required argument cannot be left out
    shape = shapes["files.move"]
    assert shape["required"] == ["id", "tool", "args", "after"]  # an explicit [] = no wait


def test_references_to_earlier_steps_are_allowed_for_non_text_arguments():
    shapes = {s["properties"]["tool"]["const"]: s for s in _step_shapes("windows")}
    vol = shapes["settings.set_volume"]["properties"]["args"]["properties"]["level"]
    assert {"type": "string"} in vol["anyOf"]  # "$s1.level" is allowed where a number goes


def test_schema_is_valid_json_and_stable():
    text = json.dumps(plan_schema("windows"))
    plan, cannot = json.loads(text)["anyOf"]
    assert plan["required"] == ["steps"]  # a plan: steps, nothing else
    assert cannot["required"] == ["steps", "needs", "reason"]  # or: no steps and a reason
    assert plan_schema("windows") is plan_schema("windows")  # built once


def test_react_schema_has_step_done_and_needs():
    kinds = [set(v["properties"]) for v in react_schema("linux")["anyOf"]]
    assert {"step"} in kinds and {"done", "message"} in kinds and {"needs", "reason"} in kinds


def test_a_plan_the_grammar_allows_passes_validation():
    # What constrained decoding can emit is what validate_plan accepts.
    reply = ('{"steps": [{"id": "s1", "tool": "settings.set_volume", "args": {"level": 30}, '
             '"after": []}], "needs": null, "reason": null}')
    plan = parse_plan(reply)
    validate_plan(plan, "windows")
    assert plan.steps[0].tool == "settings.set_volume"


def test_a_plan_without_ids_is_still_read_as_numbered_steps():
    from reflex.core.validate import waves

    plan = parse_plan('{"steps":[{"tool":"settings.set_volume","args":{"level":20}},'
                      '{"tool":"settings.set_dark_mode","args":{"enabled":true}}]}')
    assert [s.id for s in plan.steps] == ["s1", "s2"] and plan.needs is None
    assert len(waves(validate_plan(plan, "windows"))) == 1  # one wave: both run together


def test_a_reference_alone_makes_a_step_wait():
    plan = parse_plan('{"steps":[{"tool":"files.find","args":{"root":"~/Downloads",'
                      '"pattern":"*.pdf"}},{"tool":"files.move","args":{"sources":"$s1.paths",'
                      '"dest":"~/Desktop"}}]}')
    assert validate_plan(plan, "windows").steps[1].after == ["s1"]


def test_first_json_object_survives_think_text():
    assert first_json_object('<think>x</think> {"steps": []}') == {"steps": []}


def test_every_example_in_the_planner_prompt_is_a_valid_plan():
    from importlib import resources

    text = resources.files("reflex.llm").joinpath("prompts/planner.md").read_text("utf-8")
    examples = [ln for ln in text.splitlines() if ln.startswith('{"steps"') and "<tool" not in ln]
    assert len(examples) >= 3
    for line in examples:
        plan = parse_plan(line)
        if not plan.needs:
            validate_plan(plan, "windows")


def test_plan_validity_request_set_uses_real_tools():
    from bench.plan_validity import EXTRA, requests
    from reflex.tools.registry import REGISTRY

    for _, tools in EXTRA:
        assert tools <= set(REGISTRY)
    assert len(requests()) >= 40
