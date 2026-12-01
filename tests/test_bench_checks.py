"""Benchmark checkers and analysis wording.

The checkers decide success from the final state, never from what the agent
says. These tests pin down the two cases found in the real-model pilot.
"""

import zipfile
from types import SimpleNamespace

from bench.analyze import _change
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
