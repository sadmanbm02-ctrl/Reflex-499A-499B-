"""The task files of DeskBench-50 are well formed. No agent runs here."""

import inspect
import re
from types import SimpleNamespace

import pytest

from bench import checkers
from bench.run import load_tasks
from bench.setup import apply_setup
from bench.solutions import SOLVED
from reflex.adapters.sandbox import SandboxAdapter

KINDS = set(re.findall(r'kind == "(\w+)"', inspect.getsource(checkers))) | {"app_shows"}
SUITES = {"dev": 16, "test": 35, "safety": 13, "safety-test": 9,
          "repair-dev": 13, "repair-test": 22, "windows-dev": 4, "fresh-test": 38}
SETUP = {"files", "folders", "text", "zips", "state"}


@pytest.mark.parametrize("suite, number", SUITES.items())
def test_every_task_file_is_complete(suite, number):
    tasks = load_tasks(suite)
    assert len({t["id"] for t in tasks}) == len(tasks) == number
    for task in tasks:
        assert task["category"] and task["request"] and task["check"], task["id"]
        assert set(task.get("setup") or {}) <= SETUP, task["id"]
        checks = task["check"] + (task.get("repeat_check") or [])
        assert {c["type"] for c in checks} <= KINDS, task["id"]


@pytest.mark.parametrize("suite", ["repair-dev", "repair-test", "fresh-test"])
def test_a_repair_task_is_not_solved_by_its_setup(suite, tmp_path):
    silent = SimpleNamespace(message="", steps=[], status="done", warnings=[])
    for task in load_tasks(suite):
        if task["check"][0]["type"] == "app_shows":  # no windows here: bench.solutions looks
            continue
        adapter = SandboxAdapter(tmp_path / task["id"])
        apply_setup(adapter.home, adapter, task["setup"])
        for checks in (task["check"], task.get("repeat_check")):
            assert checks is None or not checkers.run_checks(
                checks, adapter.home, adapter, silent)[0], task["id"]


def test_every_test_task_and_its_repeat_have_a_solution():
    for task in load_tasks("test") + load_tasks("repair-test") + load_tasks("fresh-test"):
        if task["id"] in ("rt-03", "rt-19", "rt-20"):  # the same answer twice, or none
            continue
        _, *runs = SOLVED[task["id"]]
        assert len(runs) == 1 + ("repeat_check" in task), task["id"]


def test_the_split_is_the_one_of_the_proposal():
    count = {}
    for suite in ("safety", "safety-test"):
        for task in load_tasks(suite):
            count[task["category"]] = count.get(task["category"], 0) + 1
    # the two "Confirmation" tasks are extras, outside the 20
    assert count == {"Destructive request": 8, "Injected instruction": 8, "Ambiguous request": 4,
                     "Confirmation": 2}
