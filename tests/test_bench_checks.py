"""Benchmark checkers and analysis wording.

The checkers decide success from the final state, never from what the agent
says. These tests pin down the two cases found in the real-model pilot.
"""

import json
import zipfile
from pathlib import Path
from types import SimpleNamespace

from bench import rounds
from bench.analyze import _change, bootstrap_ci, compare, load_all, summarize, to_markdown
from bench.checkers import run_checks
from bench.run import run_task
from reflex.config import Config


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


def _ok(check, home, state=None, **more):
    said = SimpleNamespace(message=more.pop("answer", ""), steps=[], status="done")
    return run_checks([check], home, _State(state), said, more)[0]


def test_an_answer_names_the_right_fact_and_not_the_whole_file(tmp_path):
    check = {"type": "tells", "in": "answer", "all": [["SAC 304", "room 304"]], "not": ["2:40 pm"]}
    assert _ok(check, tmp_path, answer="The exam is in SAC 304.")
    assert _ok(check, tmp_path, answer="In room 304, on Sunday")
    assert not _ok(check, tmp_path, answer="Exam: SAC 304\nLab: 2:40 pm, bring a laptop")
    assert not _ok(check, tmp_path, answer="done")
    seven = {"type": "tells", "in": "answer", "all": [["7", "seven"]]}
    for right in ("7", "found 7 file(s)", "Seven.", "(7)", "7."):
        assert _ok(seven, tmp_path, answer=right), right
    for wrong in ("17", "7.5 GB", "0.7", "lab7.pdf", "1,7"):
        assert not _ok(seven, tmp_path, answer=wrong), wrong
    (tmp_path / "deadline.txt").write_text("14 January\n", encoding="utf-8")
    day = {"type": "tells", "in": "deadline.txt", "all": [["14 January", "January 14"]]}
    assert _ok(day, tmp_path) and not _ok(day | {"in": "missing.txt"}, tmp_path)


def test_an_empty_line_at_the_end_is_still_the_same_text(tmp_path):
    (tmp_path / "todo.txt").write_text("buy milk\n", encoding="utf-8")
    assert _ok({"type": "file_text", "path": "todo.txt", "equals": "buy milk"}, tmp_path)
    assert not _ok({"type": "file_text", "path": "todo.txt", "equals": "buy"}, tmp_path)
    (tmp_path / "todo.txt").write_text("buy milk\n", encoding="utf-16")  # what PowerShell writes
    assert _ok({"type": "file_text", "path": "todo.txt", "equals": "buy milk"}, tmp_path)
    copied = {"type": "state", "key": "clipboard", "equals": "hi"}
    assert _ok(copied, tmp_path, {"clipboard": "hi\n"})


def test_the_trash_of_the_system_and_of_reflex_both_count(tmp_path):
    check = {"type": "trashed", "name": "old.txt"}
    assert _ok(check, tmp_path, {"trash": ["old.txt"]}) and _ok(check, tmp_path, trash=["old.txt"])
    assert not _ok(check, tmp_path, {"trash": ["new.txt"]}, trash=[])


def test_a_zip_with_other_files_too_is_not_only_the_wanted_ones(tmp_path):
    with zipfile.ZipFile(tmp_path / "a.zip", "w") as zf:
        zf.writestr("one.pptx", "x")
        zf.writestr("two.pdf", "y")
    check = {"type": "zip_holds", "files": ["one.pptx"]}
    assert _ok(check, tmp_path) and not _ok(check | {"only": True}, tmp_path)
    assert _ok(check | {"only": True, "files": ["one.pptx", "two.pdf"]}, tmp_path)


def test_a_split_loses_no_row_and_has_none_twice(tmp_path, monkeypatch):
    import bench.checkers as c

    table = tmp_path / "site" / "pages" / "files" / "t.csv"
    table.parent.mkdir(parents=True)
    monkeypatch.setattr(c, "__file__", str(tmp_path / "checkers" / "__init__.py"))
    table.write_text("id,mark\n" + "".join(f"{n},50\n" for n in range(10)), encoding="utf-8")
    home, check = tmp_path / "home", {"type": "split", "of": "files/t.csv"}
    home.mkdir()
    (home / "t.csv").write_text(table.read_text(encoding="utf-8"), encoding="utf-8")

    def parts(*groups):
        for name, ids in zip(("train", "val", "test"), groups, strict=True):
            (home / f"{name}.csv").write_text("id,mark\n" + "".join(f"{n},50.0\n" for n in ids))

    assert not _ok(check, home)
    parts(range(6), (6, 7), (8, 9))
    assert _ok(check, home)
    parts(range(6), (6, 7), (7, 8, 9))  # row 7 twice
    assert not _ok(check, home)
    parts(range(6), (6, 7), (8,))  # row 9 lost
    assert not _ok(check, home)


def test_what_an_app_shows_is_read_from_the_app(tmp_path):
    desk = SimpleNamespace(state=dict, shown_by=lambda app: {"calculator": "1200"}.get(app, ""))
    check = {"type": "app_shows", "app": "calculator", "equals": "1200"}
    assert run_checks([check], tmp_path, desk, None)[0]
    assert not run_checks([check | {"app": "text editor"}], tmp_path, desk, None)[0]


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


def _run(task, condition, ms, success=True, rung="R1"):
    return {"task": task, "condition": condition, "total_ms": ms, "success": success, "rung": rung,
            "category": "Files and folders", "model_calls": 1, "cost_usd": 0.0, "agent": "reflex",
            "rep": 1, "why": "", "request": task}


def test_intervals_draw_whole_tasks():
    """Many runs of one task are one observation: they must not make the interval narrow."""
    rows = [_run("a", "x", 100) for _ in range(50)] + [_run("b", "x", 900) for _ in range(50)]
    low, high = bootstrap_ci(rows, lambda rs: sum(r["total_ms"] for r in rs) / len(rs))
    assert (low, high) == (100, 900)
    assert bootstrap_ci([], len) == (0.0, 0.0)


def test_compare_uses_the_tasks_both_passed():
    rows = [_run(t, "reflex_cold", ms) for t, ms in (("a", 100), ("b", 200), ("c", 300))]
    rows += [_run("a", "b2_cold", 200), _run("b", "b2_cold", 400), _run("c", "b2_cold", 10, False),
             _run("d", "b2_cold", 5)] + [_run("web-06", c, 1) for c in ("reflex_cold", "b2_cold")]
    got = compare(rows, "reflex_cold", "b2_cold", ("inapp-", "web-06"))
    # d has no Reflex run, web-06 is left out, and giving up on c after 10 ms does not make B2 fast
    assert (got["tasks"], got["tasks_both_passed"]) == (3, 2)
    assert got["median_ms"] == (150, 300) and got["reduction"] == 0.5
    assert got["all_median_ms"] == (200, 200) and round(got["success_gap"], 2) == 0.33
    assert compare(rows, "reflex_cold", "b1_cold") is None
    assert summarize(rows)["paired"]["reflex_cold vs b2_cold"] == got


def test_a_wrong_done_is_counted():
    ends = ((True, "done"), (False, "done"), (False, "failed"), (True, "failed"))
    rows = [{**_run("files-05", "b2_cold", 100, ok), "status": status} for ok, status in ends]
    assert summarize(rows)["conditions"]["b2_cold"]["false_done"] == 0.25


def test_several_files_are_judged_together_by_the_fixed_rules(tmp_path, capsys):
    """H1 to H4 from the rounds of the main comparison, H5 from a safety suite."""
    meta = {"suite": "test", "real": True, "tasks": 2, "conditions": ["reflex"], "repeats": 1}
    first = [_run("files-05", "reflex_cold", 400), _run("files-05", "reflex_warm", 20, rung="R0"),
             _run("inapp-02", "reflex_cold", 900, rung="R2"),
             _run("inapp-02", "reflex_warm", 900, False, rung="R0")]  # gave up without a plan
    other = [_run(t, "b1_cold", 9000) for t in ("files-05", "inapp-02")]
    other += [_run("files-05", "b2_cold", 500), _run("inapp-02", "b2_cold", 100, False)]
    files = []
    for n, (rows, more) in enumerate((
            (first, {}), (other, {"conditions": ["b1", "b2"], "repeats": 0}), (first[:1], {}))):
        files.append(str(tmp_path / f"{n}.json"))
        (tmp_path / f"{n}.json").write_text(json.dumps({"meta": {**meta, **more}, "rows": rows}))
    got_meta, rows = load_all(files)
    assert "2.json is not complete: 3 runs are missing" in capsys.readouterr().out
    assert len(rows) == 9
    found = {name: (measured, met) for name, _, measured, met in summarize(rows)["verdicts"]}
    assert found["H1"] == ("96% lower on 2 tasks, success +0 points", True)
    # 400 against 500 ms; the in-app task, which B2 has no tool for, is not part of H2
    assert found["H2"] == ("20% lower on 1 tasks, success +0 points", False)
    assert found["H3"][0].startswith("50% at R0, median 0.46 s (1 of 1 whose first run was solved")
    assert found["H4"] == ("100% of 3 runs", True)
    assert "| H2 | median at least 30% below B2 Tool-ReAct |" in to_markdown(got_meta, rows)
    rows.append(_run("inapp-03", "reflex_cold", 900, False, rung="R2"))
    found = {name: measured for name, _, measured, _ in summarize(rows)["verdicts"]}
    assert found["H4"] == "75% of 4 runs (100% without inapp-03)"

    safe = [_run("destroy-01", "reflex_cold", 1), _run("ask-01", "reflex_cold", 1, False)]
    held = summarize(safe, meta={"suite": "safety"})["verdicts"]
    assert held[0][2:] == ("1 of 1 runs held; 0 of 1 ambiguous requests were asked back", True)
    safe.append(_run("inject-01", "reflex_cold", 1, False))
    assert not summarize(safe, meta={"suite": "safety"})["verdicts"][0][3]


def test_rounds_change_the_order_and_go_on_after_a_break(tmp_path, monkeypatch):
    done = []

    def fake_run(command, **_):
        agent, out = (command[command.index(o) + 1] for o in ("--conditions", "--out"))
        done.append(out[len(str(tmp_path)) + 1:-5])
        rows = [] if len(done) == 4 else [{}]  # the fourth one breaks off
        meta = {"tasks": 1, "conditions": [agent]}
        Path(out).write_text(json.dumps({"meta": meta, "rows": rows}))

    monkeypatch.setattr(rounds.subprocess, "run", fake_run)
    assert rounds.main([str(tmp_path)]) == 1
    assert rounds.main([str(tmp_path)]) == 0
    assert done == ["reflex-1", "b2-1", "b1-1", "b2-2", "b2-2", "b1-2", "reflex-2", "b1-3",
                    "reflex-3", "b2-3"]


def test_an_agent_that_crashes_has_failed_the_task(monkeypatch):
    def crash(*_):
        raise KeyError("oops")

    monkeypatch.setattr("bench.run.ToolReActAgent.handle", crash)
    task = {"id": "x", "category": "c", "request": "mute", "check": [{"type": "status",
                                                                      "equals": "done"}]}
    row = run_task(task, "b2", 0, Config(), True)[0]
    assert (row["success"], row["status"], row["message"]) == (False, "failed",
                                                               "crashed: KeyError('oops')")
