"""Benchmark checkers and analysis wording.

The checkers decide success from the final state, never from what the agent
says. These tests pin down the two cases found in the real-model pilot.
"""

import zipfile
from types import SimpleNamespace

from bench.analyze import _change, bootstrap_ci, compare, summarize
from bench.checkers import run_checks


class _State:
    """Minimal adapter stand-in: only ``state()`` is read by the checkers."""

    def __init__(self, state=None):
        self._state = state or {}

    def state(self):
        return self._state


def _result(status="done"):
    return SimpleNamespace(status=status, warnings=[], steps=[], model_calls=1)


def test_zip_holds_accepts_any_archive_name(tmp_path):
    (tmp_path / "Documents").mkdir()
    with zipfile.ZipFile(tmp_path / "Documents_backup.zip", "w") as zf:
        zf.writestr("Documents/report.docx", "x")
        zf.writestr("Documents/data.csv", "y")
    ok, _ = run_checks([{"type": "zip_holds", "files": ["report.docx", "data.csv"]}],
                       tmp_path, _State(), _result())
    assert ok


def test_zip_holds_rejects_an_incomplete_archive(tmp_path):
    with zipfile.ZipFile(tmp_path / "Documents.zip", "w") as zf:
        zf.writestr("Documents/report.docx", "x")
    ok, why = run_checks([{"type": "zip_holds", "files": ["report.docx", "data.csv"]}],
                         tmp_path, _State(), _result())
    assert not ok and "no zip" in why


def test_notepad_counts_as_the_text_editor(tmp_path):
    chk = [{"type": "state_contains", "key": "running_apps", "any_of": ["text editor", "notepad"]}]
    ok, _ = run_checks(chk, tmp_path, _State({"running_apps": ["calculator", "notepad"]}),
                       _result())
    assert ok
    ok, why = run_checks(chk, tmp_path, _State({"running_apps": ["calculator"]}), _result())
    assert not ok and "none of" in why


def test_saying_done_is_not_enough_for_the_in_app_task(tmp_path):
    # In the pilot, B2 ended with "done" after reporting it found no document.
    checks = [{"type": "status", "equals": "done"},
              {"type": "state", "key": "document_first_line_bold", "equals": True}]
    ok, _ = run_checks(checks, tmp_path, _State(), _result("done"))
    assert not ok


def test_change_wording_never_claims_zero_time():
    assert _change(0.62) == "62% lower"
    assert _change(-0.4) == "40% higher"
    assert _change(0.9995) == "99.9% lower"
    assert _change(1.0) == "100% lower"


def _run(task, condition, ms, success=True, category="Files and folders"):
    return {"task": task, "condition": condition, "total_ms": ms, "success": success, "rung": "R1",
            "category": category, "model_calls": 1, "cost_usd": 0.0, "agent": "reflex", "rep": 1}


def test_intervals_draw_whole_tasks():
    """Many runs of one task are one observation: they must not make the interval narrow."""
    rows = [_run("a", "x", 100) for _ in range(50)] + [_run("b", "x", 900) for _ in range(50)]
    low, high = bootstrap_ci(rows, lambda rs: sum(r["total_ms"] for r in rs) / len(rs))
    assert (low, high) == (100, 900)
    assert bootstrap_ci([], len) == (0.0, 0.0)


def test_compare_uses_the_tasks_both_passed():
    rows = [_run(t, "reflex_cold", ms) for t, ms in (("a", 100), ("b", 200), ("c", 300))]
    rows += [_run("a", "b2_cold", 200), _run("b", "b2_cold", 400), _run("c", "b2_cold", 10, False),
             _run("d", "b2_cold", 5), _run("e", "reflex_cold", 1, category="In-app actions"),
             _run("e", "b2_cold", 1, category="In-app actions")]
    got = compare(rows, "reflex_cold", "b2_cold", "In-app actions")
    # d has no Reflex run, e is left out, and giving up on c after 10 ms does not make B2 fast
    assert (got["tasks"], got["tasks_both_passed"]) == (3, 2)
    assert got["median_ms"] == (150, 300) and got["reduction"] == 0.5
    assert got["all_median_ms"] == (200, 200) and round(got["success_gap"], 2) == 0.33
    assert compare(rows, "reflex_cold", "b1_cold") is None
    assert summarize(rows)["paired"]["reflex_cold vs b2_cold"] == got
