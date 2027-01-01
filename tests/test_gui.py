"""CSE499B: the window runs the same agent; Stop and Close answer "no". Needs a display."""

from __future__ import annotations

import contextlib
import threading
import time

import pytest

tk = pytest.importorskip("tkinter")

from reflex import rules  # noqa: E402
from reflex.core.schemas import Step  # noqa: E402
from reflex.gui import Window  # noqa: E402
from reflex.safety.policy import Decision  # noqa: E402

KEPT = []  # Tk ends the whole process when its objects are thrown away in another thread


@pytest.fixture
def window(agent):
    try:
        root = tk.Tk()
    except tk.TclError as exc:
        pytest.skip(f"no display: {exc}")
    root.withdraw()
    win = Window(root, sandbox=True)
    win.attach(agent)
    KEPT.append(win)
    yield win
    with contextlib.suppress(tk.TclError):  # closed by the test
        root.destroy()
    win.end()
    assert not win.thread.is_alive()


def pump(win, until, seconds=20.0):
    end = time.monotonic() + seconds
    while not until():
        assert time.monotonic() < end, win.text.get("1.0", "end")
        win.root.update()
        time.sleep(0.01)


def test_request_runs_and_shows_the_result(window):
    window.entry.insert(0, "Set the volume to 30%")
    window.submit()
    assert window.busy
    pump(window, lambda: not window.busy)
    shown = window.text.get("1.0", "end")
    assert "reflex> Set the volume to 30%" in shown and "R0 REFLEX" in shown
    assert window.status.cget("text").startswith("done · R0 ·")


def test_a_rule_runs_by_itself(window, home, monkeypatch):
    monkeypatch.setattr(rules, "QUIET", 0)
    window.submit("whenever a PDF lands in Downloads, move it to Documents/PDFs")
    pump(window, lambda: not window.busy)
    (home / "Downloads" / "a.pdf").write_text("x", encoding="utf-8")
    pump(window, lambda: "moved a.pdf to ~/Documents/PDFs" in window.text.get("1.0", "end"))
    assert (home / "Documents" / "PDFs" / "a.pdf").exists() and not window.ruling


@pytest.mark.parametrize("press", ["approve", "request_stop", "close"])
def test_confirmation_is_answered_in_the_window(window, press):
    window._set_busy(True)
    answers = []
    step, decision = Step(id="s1", tool="files.trash", args={}), Decision("confirm", "", "Trash x")
    threading.Thread(target=lambda: answers.append(window.confirm(step, decision)),
                     daemon=True).start()
    pump(window, lambda: window.asking)
    assert window.confirm_text.cget("text") == "Trash x"
    if press == "approve":
        window.answer(True)
    else:
        getattr(window, press)()
    end = time.monotonic() + 5
    while not answers and time.monotonic() < end:
        time.sleep(0.01)
    assert answers == [press == "approve"]
    window._closing_ms = None  # the fixture destroys the window itself


def test_stop_before_planning_finishes_runs_nothing(window, monkeypatch):
    release, plan = threading.Event(), window.agent.planner.plan

    def slow(*args, **kwargs):
        release.wait(5)
        return plan(*args, **kwargs)

    monkeypatch.setattr(window.agent.planner, "plan", slow)
    results, show = [], window.display.result
    window.display.result = lambda res: (results.append(res), show(res))
    window.submit("Create a folder called Later on the Desktop")
    window.request_stop()
    later = time.monotonic() + 0.3  # the planner is still busy while the window polls
    pump(window, lambda: time.monotonic() > later)
    release.set()
    pump(window, lambda: not window.busy)
    assert results[0].status == "stopped"
    assert not (window.agent.ctx.home / "Desktop" / "Later").exists()
