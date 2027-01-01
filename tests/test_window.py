"""The designed window: what the older one promises (test_gui.py), and what is new in it."""

from __future__ import annotations

import os
import sys
import threading
import time

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # no window on the screen, CI has none
pytest.importorskip("PySide6.QtWidgets", exc_type=ImportError)

import numpy as np  # noqa: E402
from PySide6.QtCore import QEvent, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from reflex import door, rules, voice  # noqa: E402
from reflex.config import read_config  # noqa: E402
from reflex.core.schemas import EpisodeResult, Step, StepRecord  # noqa: E402
from reflex.safety.policy import Decision  # noqa: E402
from reflex.strip import WELL, Trace, seconds  # noqa: E402
from reflex.window import GUARD_MS, Window  # noqa: E402

CTRL = Qt.KeyboardModifier.ControlModifier


@pytest.fixture
def window(agent, tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    errors = []  # Qt prints what goes wrong while it paints, and goes on
    monkeypatch.setattr(sys, "excepthook", lambda *exc: errors.append(exc[1]))
    win = Window(sandbox=True, voice_model=tmp_path / "voice")
    win.attach(agent)
    win.show()
    app.processEvents()
    yield win
    win.grab()
    win.close()
    pump(win, lambda: not win.busy)
    win.end()
    assert not win.thread.is_alive() and errors == []


def pump(win, until, seconds=20.0):
    end = time.monotonic() + seconds
    while not until():
        assert time.monotonic() < end, win.caption.text()
        QApplication.processEvents()
        time.sleep(0.005)


def wait(win, seconds):
    end = time.monotonic() + seconds
    pump(win, lambda: time.monotonic() > end)


def run(win, request):
    win.submit(request)
    pump(win, lambda: not win.busy)


def ask(win, effect="Trash x"):
    """A question from the worker thread, while a request runs. The answer arrives in the list."""
    answers = []
    step, decision = Step(id="s1", tool="files.trash", args={}), Decision("confirm", "", effect)
    win._set_busy(True)
    win.strip.begin("Throw x away")
    win.strip.stage("check", 1, time.perf_counter())
    threading.Thread(target=lambda: answers.append(win.confirm(step, decision)),
                     daemon=True).start()
    pump(win, lambda: win.asking)
    return answers


def test_request_runs_and_shows_the_result(window):
    window.entry.setText("Set the volume to 30%")
    QTest.keyClick(window.entry, Qt.Key.Key_Return)
    assert window.busy and window.entry.isReadOnly()
    pump(window, lambda: not window.busy)
    assert window.answer_text.text() == "Volume 50% -> 30%"
    assert window.caption.text().startswith("Done  \u00b7  R0 Reflex  \u00b7  no model")
    assert window.list.item(0).text() == "Set the volume to 30%"
    assert window.strip.trace.top == 0 and window.strip.trace.state == "done"


@pytest.mark.parametrize("press", ["approve", "request_stop", "escape", "close"])
def test_a_question_is_answered_in_the_window(window, press):
    answers = ask(window)
    assert window.question.text() == "Trash x"
    if press == "approve":
        window.answer(True)
    else:
        getattr(window, press)()
    pump(window, lambda: answers, 5)
    assert answers == [press == "approve"]
    window._on_idle()


def test_the_answer_names_what_was_made_and_what_a_repeat_saves(window):
    def record(tool, message, path="~/t.xlsx"):
        return StepRecord(step_id="s", tool=tool, args={}, rung="R1", ok=True, message=message,
                          output={"path": path})

    table = record("files.to_table", "created ~/t.xlsx: 8 paper(s), 1 to look at (a.jpg)")
    opened = record("files.open", "opened ~/t.xlsx")
    for steps, headline, saved in [
            ([table, opened], "Created ~/t.xlsx: 8 paper(s), 1 to look at (a.jpg)", "no planning"),
            ([record("files.find", "found 2", "~/x"), opened], "Opened ~/t.xlsx", "no model")]:
        res = EpisodeResult(request="x", rung="R1", success=True, status="done", message="done",
                            steps=steps)
        window._on_result(res)
        window._on_note(f"learned skill 'x': next time this request needs {res.saved}")
        assert window.answer_text.text() == headline
        assert window.caption.text().endswith(f"Learned. Next time this needs {saved}")


def test_a_double_click_does_not_approve_the_question_behind_it(window):
    answers = ask(window)
    QTest.mouseClick(window.yes, Qt.MouseButton.LeftButton)
    QTest.keyClick(window.entry, Qt.Key.Key_Return, CTRL)
    wait(window, 0.05)
    assert answers == [] and window.asking
    wait(window, GUARD_MS / 1000 + 0.1)
    QTest.mouseClick(window.yes, Qt.MouseButton.LeftButton)
    pump(window, lambda: answers, 5)
    assert answers == [True]
    window._on_idle()


def test_stop_before_planning_finishes_runs_nothing(window, monkeypatch):
    release, plan = threading.Event(), window.agent.planner.plan

    def slow(*args, **kwargs):
        release.wait(5)
        return plan(*args, **kwargs)

    monkeypatch.setattr(window.agent.planner, "plan", slow)
    window.submit("Create a folder called Later on the Desktop")
    window.request_stop()
    wait(window, 0.3)  # the planner is still busy while the window polls
    release.set()
    pump(window, lambda: not window.busy)
    assert window.strip.trace.state == "stopped"
    assert not (window.agent.ctx.home / "Desktop" / "Later").exists()


def test_undo_marks_the_line_and_an_empty_undo_leaves_it_alone(window):
    run(window, "Create a folder called Later on the Desktop")
    made = window.agent.ctx.home / "Desktop" / "Later"
    assert made.is_dir() and window.undo_button.isVisibleTo(window)
    window.undo_button.click()
    pump(window, lambda: not window.busy)
    assert not made.exists() and window.strip.trace.state == "undone"
    assert window.list.count() == 1  # undoing is not a request of its own
    run(window, "undo that")
    assert window.strip.trace.state == "undone" and window.list.count() == 1


# ---- the line --------------------------------------------------------------
def test_a_cause_that_was_found_is_no_error_and_the_repair_before_it_can_be_undone(
        window, monkeypatch):
    monkeypatch.setattr("reflex.core.treat.CONNECTS_S", 0.0)
    monkeypatch.setattr(window.agent.executor, "confirm", window.confirm)
    window.agent.ctx.adapter._update(wifi=False, names=False)
    window.submit("my internet isn't working")
    pump(window, lambda: window.asking)
    assert window.question.text() == "Turn the Wi-Fi on\nThe Wi-Fi is off."
    window.answer(True)
    pump(window, lambda: not window.busy)
    assert window.caption.text().startswith("Found") and "(DNS)" in window.answer_text.text()
    assert window.strip.trace.state in WELL and not window.undo_button.isHidden()


def test_the_line_comes_down_before_a_question_opens_it(window):
    ask(window)
    trace = window.strip.trace
    assert [stage[1:] for stage in trace.stages] == [(1, "check"), (0, "act")]
    assert trace.stages[-1][0] == trace.switches[-1][0]
    wait(window, 0.1)
    before = window.strip.now()
    wait(window, 0.1)
    assert window.strip.now() == before  # the person's time is not Reflex's time
    window.answer(False)
    window._on_idle()


def test_a_finished_request_is_drawn_from_the_log():
    row = {"request": "Mute the sound", "total_ms": 900.0, "success": 1, "status": "done",
           "rung_final": "R1", "stage_ms": {"match": 1.0, "perceive": 9.0, "plan": 700.0}}
    trace = Trace.from_log(row)
    assert trace.stages == [(1.0, 1, "perceive"), (10.0, 1, "plan"), (710.0, 0, "act")]
    assert trace.told() == ("looking 9 ms on rung R1, planning 700 ms on rung R1, acting 190 ms, "
                            "done after 0.90 s")
    assert [seconds(ms) for ms in (3.2, 99, 730, 12_300)] == ["3 ms", "99 ms", "0.73 s", "12 s"]


@pytest.mark.parametrize("dark", [False, True])
def test_every_state_can_be_painted(window, dark):
    window.recolor(dark)
    window.resize(window.minimumSize())
    run(window, "Set the volume to 30%")
    window.strip.first = Trace.from_log({
        "request": "x", "total_ms": 900.0, "success": 1, "rung_final": "R1", "status": "done",
        "stage_ms": {"plan": 700.0}})
    for state in ("done", "failed", "declined", "undone"):
        window.strip.trace.state = state
        window.grab()
    window.strip.listen()
    window.strip.levels.extend([0.1, 0.9, 0.4])
    window.grab()
    ask(window)
    window.grab()
    window.answer(True)
    window.grab()
    window._on_idle()


# ---- voice -----------------------------------------------------------------
@pytest.fixture
def speaking(window, tmp_path, monkeypatch):
    """A microphone that hears a loud tone, then silence when told to, and a stand-in ear."""
    (tmp_path / "voice").mkdir()
    (tmp_path / "voice" / "tokens.txt").write_text("", encoding="utf-8")
    loud = threading.Event()
    loud.set()

    class Microphone:
        def __init__(self, listener):
            self.on = True
            threading.Thread(target=self.go, args=(listener,), daemon=True).start()

        def go(self, listener):
            wave = np.sin(np.arange(320) * 0.3).astype(np.float32)
            while self.on:
                listener.feed(wave * (0.2 if loud.is_set() else 0.0005))
                time.sleep(0.002)

        def stop(self):
            self.on = False

    class Ear:
        def hear(self, samples):
            return "Set the volume to 30%."

    monkeypatch.setattr(voice, "Microphone", Microphone)
    monkeypatch.setattr(voice, "Ear", lambda folder: Ear())
    window.loud = loud
    return window


def test_hold_the_keys_speak_let_go(speaking):
    QTest.keyPress(speaking.entry, Qt.Key.Key_Space, CTRL)
    pump(speaking, lambda: len(speaking.strip.levels) > 20)
    wait(speaking, 0.3)
    assert speaking.caption.text() == "Listening. Let go when you are done"
    QTest.keyRelease(speaking.entry, Qt.Key.Key_Space, CTRL)
    pump(speaking, lambda: speaking.listener is None and not speaking.busy)
    assert speaking.list.item(0).text() == "Set the volume to 30%", speaking.caption.text()
    assert speaking.strip.trace.voice  # the voice stays on the line, before the zero
    assert speaking.agent.ctx.adapter.get_volume() == 30


def test_a_short_click_listens_until_the_person_stops_talking(speaking):
    speaking.talk.pressed.emit()
    speaking.talk.released.emit()
    assert speaking.listener.hands_free
    # two seconds are more than the pause that ends it; after three, a steady tone is the room
    pump(speaking, lambda: len(speaking.strip.levels) > 100)
    speaking.loud.clear()
    pump(speaking, lambda: speaking.listener is None and not speaking.busy)
    assert speaking.list.item(0).text() == "Set the volume to 30%", speaking.caption.text()


@pytest.mark.parametrize("how", ["escape", "another window"])
def test_a_recording_that_is_cancelled_runs_nothing(speaking, how, monkeypatch):
    speaking.press_talk()
    pump(speaking, lambda: len(speaking.strip.levels) > 20)
    if how == "escape":
        speaking.escape()
    else:
        monkeypatch.setattr(speaking, "isActiveWindow", lambda: False)
        speaking.changeEvent(QEvent(QEvent.Type.ActivationChange))
    pump(speaking, lambda: speaking.listener is None)
    assert not speaking.busy and speaking.strip.trace is None
    assert speaking.caption.text() == "Nothing was said"


def test_called_from_another_program_it_folds_and_goes_away_again(speaking, monkeypatch):
    monkeypatch.setattr(speaking, "isActiveWindow", lambda: False)
    speaking.resize(700, 600)  # the pretended screen of the tests is small
    size = speaking.size()
    speaking._put(("call", True))
    pump(speaking, lambda: len(speaking.strip.levels) > 20)
    small = speaking.windowFlags()
    assert small & Qt.WindowType.WindowDoesNotAcceptFocus  # the other program keeps the keyboard
    assert small & Qt.WindowType.WindowStaysOnTopHint and not speaking.list.isVisible()
    assert speaking.height() < 400
    wait(speaking, 0.3)
    speaking._put(("call", False))
    pump(speaking, lambda: speaking.listener is None and not speaking.busy)
    assert speaking.agent.ctx.adapter.get_volume() == 30
    for under_the_mouse, seconds_later in ((True, 20), (False, 6)):  # Undo must not run away
        monkeypatch.setattr(speaking, "underMouse", lambda under=under_the_mouse: under)
        assert not speaking.list.isVisible()
        for _ in range(seconds_later):
            speaking._rested()
    assert speaking.list.isVisible() and speaking.size() == size
    assert not speaking.windowFlags() & Qt.WindowType.WindowDoesNotAcceptFocus


def test_the_small_strip_stays_while_a_question_is_open(speaking):
    answers = ask(speaking)
    speaking.fold(True)
    for _ in range(20):
        speaking._rested()
    assert speaking.yes.isVisible() and not speaking.list.isVisible()
    wait(speaking, GUARD_MS / 1000 + 0.1)
    QTest.mouseClick(speaking.yes, Qt.MouseButton.LeftButton)
    pump(speaking, lambda: answers, 5)
    assert answers == [True]
    speaking._on_idle()


def test_a_voice_cannot_answer_a_question(speaking):
    answers = ask(speaking)
    speaking.press_talk()
    wait(speaking, 0.05)
    assert speaking.listener is None and answers == [] and speaking.asking
    speaking.answer(False)
    speaking._on_idle()


def test_without_the_model_it_asks_before_the_download(window, monkeypatch):
    monkeypatch.setattr(voice, "sound_library", lambda: None)
    window.press_talk()
    assert window.listener is None
    assert f"{voice.MODEL['mb']} MB from github.com/k2-fsa/sherpa-onnx" in window.question.text()
    window.escape()
    assert not window.panel.isVisible()


def test_talk_says_what_is_missing_before_it_offers_a_download(window, monkeypatch):
    def missing():
        raise voice.VoiceError("The microphone needs the PortAudio library")

    monkeypatch.setattr(voice, "sound_library", missing)
    window.press_talk()
    assert window.caption.text() == "The microphone needs the PortAudio library"


# ---------------------------------------------------------------- rules (rules.py)
@pytest.fixture
def ruled(window, home, monkeypatch):
    """A window with one rule. ``ruled("a.pdf")`` lets a file land."""
    monkeypatch.setattr(rules, "QUIET", 0)
    run(window, "whenever a PDF lands in Downloads, move it to Documents/PDFs")
    assert window.planner.text().startswith("1 rule on")

    def land(name):
        (home / "Downloads" / name).write_text("x", encoding="utf-8")
        return home / "Documents" / "PDFs" / name

    return land


@pytest.fixture
def slow(window, monkeypatch):
    """A rule that works until the test lets it go on, or until it is stopped."""
    go, started, real = threading.Event(), threading.Event(), window.agent.watcher.run

    def run_slowly(*found):
        started.set()
        while not go.wait(0.01) and not window.agent.killswitch.triggered:
            pass
        if go.is_set():
            return real(*found)
        return EpisodeResult(request="rule 1: a.pdf", status="stopped", message="stopped")

    monkeypatch.setattr(window.agent.watcher, "run", run_slowly)
    return go, started


def test_a_rule_runs_by_itself_and_the_button_takes_it_back(window, ruled, home):
    moved = ruled("a.pdf")
    pump(window, lambda: window.list.item(0).text() == "rule 1: a.pdf")
    assert moved.exists() and window.entry.text() == ""
    assert window.answer_text.text() == "Moved a.pdf to ~/Documents/PDFs"
    assert window.caption.text() == "Rule 1: a.pdf  ·  Done  ·  R0 Reflex  ·  no model"
    assert window.undo_button.isVisible() and not window.stop_button.isVisible()
    window._again(window.list.item(0))
    assert window.entry.text() == "Show my rules"
    window.undo_button.click()
    pump(window, lambda: not window.busy)
    assert (home / "Downloads" / "a.pdf").exists() and not moved.exists()
    assert window.strip.trace.request == "rule 1: a.pdf"
    assert window.strip.trace.state == "undone"


def test_undo_alone_means_the_persons_own_request_also_under_a_rule_run(window, ruled):
    run(window, "Create a folder called Later on my Desktop")
    moved = ruled("a.pdf")
    pump(window, lambda: window.list.item(0).text() == "rule 1: a.pdf")
    run(window, "undo")
    assert not (window.agent.ctx.home / "Desktop" / "Later").exists() and moved.exists()
    assert window.strip.trace.request == "undo"  # the line of the rule is not marked


def test_typing_and_sending_go_on_while_a_rule_works(window, ruled, slow):
    go, started = slow
    moved = ruled("a.pdf")
    pump(window, started.is_set)
    pump(window, lambda: window._rule)
    QTest.keyClicks(window.entry, "set the volume to 30%")
    QTest.keyClick(window.entry, Qt.Key.Key_Return)
    assert window.busy and window.strip.trace.request == "set the volume to 30%"
    go.set()
    pump(window, lambda: not window.busy)
    assert moved.exists()
    assert [window.list.item(i).text() for i in (0, 1)] == ["set the volume to 30%",
                                                           "rule 1: a.pdf"]
    assert window.strip.trace.request == "set the volume to 30%"
    assert "olume" in window.answer_text.text() and "ule 1" not in window.caption.text()


def test_half_a_sentence_in_the_field_stays(window, ruled):
    window.entry.setText("find files")
    ruled("a.pdf")
    pump(window, lambda: window.list.item(0).text() == "rule 1: a.pdf")
    assert window.entry.text() == "find files" and not window.entry.isReadOnly()


def test_a_rule_can_be_stopped(window, ruled, slow):
    moved = ruled("a.pdf")
    pump(window, slow[1].is_set)
    pump(window, lambda: window.stop_button.isVisible())
    window.escape()
    pump(window, lambda: window._rule is None)
    assert window.caption.text().startswith("Rule 1: a.pdf  ·  Stopped") and not moved.exists()
    assert not window.stop_button.isVisible()


def test_trouble_with_the_rules_is_told_once_and_requests_go_on(window, monkeypatch):
    notes, real = [], window._on_note
    monkeypatch.setattr(window, "_on_note", lambda text: (notes.append(text), real(text)))

    def broken():
        raise OSError("no disk")

    monkeypatch.setattr(window.agent.watcher, "look", broken)
    pump(window, lambda: notes)
    wait(window, 0.7)
    assert notes == ["The rules do not work: OSError: no disk"]
    run(window, "set the volume to 30%")
    assert window.caption.text().startswith("Done")


# ---- a request from a terminal (door.py; the way there is in test_door.py) --
@pytest.fixture
def terminal(window, tmp_path, monkeypatch):
    """``terminal("...")`` hands a request to the window and returns the list its exit code
    arrives in."""
    (tmp_path / ".reflex").mkdir()
    monkeypatch.chdir(tmp_path)
    for name in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(name, str(tmp_path))
    monkeypatch.setattr(door, "usable", lambda: True)
    monkeypatch.setattr(door, "FREE_S", 10)
    monkeypatch.setattr(door, "WAIT_MS", 10_000)
    opened = door.Door(window, read_config(None))
    assert opened.open.wait(10)

    def hand_over(request):
        codes = []
        threading.Thread(target=lambda: codes.append(door.hand_over([request])),
                         daemon=True).start()
        return codes

    yield hand_over
    opened.close()


def test_undo_takes_back_what_the_terminal_did(window, terminal, home):
    run(window, "Create a folder called Later on my Desktop")
    codes = terminal("Create a folder called Sooner on my Desktop")
    pump(window, lambda: codes and window.list.count() == 2)
    assert codes == [0] and (home / "Desktop" / "Sooner").is_dir()
    window.undo_button.click()
    pump(window, lambda: not window.busy)
    assert sorted(p.name for p in (home / "Desktop").iterdir() if p.is_dir()) == ["Later"]
    assert window.strip.trace.request.startswith("from a terminal: ")
    assert window.strip.trace.state == "undone"
    window._again(window.list.item(0))
    assert window.entry.text() == "Create a folder called Sooner on my Desktop"


def test_the_button_never_takes_back_something_newer(window, terminal, home):
    run(window, "Create a folder called Later on my Desktop")
    window._open_panel("Download it?", "Yes", "No", None, None)  # the line stays as it is
    codes = terminal("Create a folder called Sooner on my Desktop")
    pump(window, lambda: codes and window.list.count() == 2)
    assert window.undo_button.isVisible()
    window.undo_button.click()
    assert not window.busy and not window.undo_button.isVisible()
    assert "changed since" in window.caption.text()
    run(window, "undo")
    assert not (home / "Desktop" / "Sooner").exists() and (home / "Desktop" / "Later").exists()
    assert window.strip.trace.request == "undo"  # the line of the older request is not marked


def test_stop_ends_a_terminal_request_that_waits_for_an_answer(window, terminal, home,
                                                               monkeypatch):
    asked, typed = threading.Event(), threading.Event()
    monkeypatch.setattr(door, "_terminal", lambda: "t")
    monkeypatch.setattr("builtins.input", lambda: asked.set() or (typed.wait(20) and "y"))
    codes = terminal("move all pdf files in Downloads to the trash")
    pump(window, asked.is_set)
    pump(window, window.stop_button.isVisible)
    window.stop_button.click()
    pump(window, lambda: window._rule is None)
    run(window, "what time is it")  # nobody typed anything yet, and the window is free
    assert window.strip.trace.state == "done" and not codes
    typed.set()
    pump(window, lambda: codes)
    assert codes != [0] and len(list((home / "Downloads").glob("*.pdf"))) == 4
