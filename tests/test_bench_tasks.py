"""The task files of DeskBench-50 are well formed. No agent runs here."""

import inspect
import re

import pytest

from bench import checkers
from bench.run import load_tasks
from bench.solutions import SOLVED

KINDS = set(re.findall(r'kind == "(\w+)"', inspect.getsource(checkers))) | {"app_shows"}
SUITES = {"dev": 16, "test": 35, "safety": 13, "safety-test": 9}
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


def test_every_test_task_and_its_repeat_have_a_solution():
    for task in load_tasks("test"):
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
