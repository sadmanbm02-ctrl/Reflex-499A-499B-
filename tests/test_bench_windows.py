"""The Windows side of the test machine, with fake windows: no test may reach a real one."""

import json
import sys
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

if sys.platform != "win32":
    pytest.skip("Windows only", allow_module_level=True)

from bench import machine as m
from bench import machine_windows as mw


@pytest.fixture
def pc(tmp_path, monkeypatch):
    windows, ended, shell = [], set(), []

    def end(self, pids):
        ended.update(pids)
        windows[:] = [w for w in windows if w["pid"] not in pids]

    def close(asked):
        windows[:] = [w for w in windows if w.get("asks")]

    monkeypatch.setattr(mw, "win32_windows",
                        SimpleNamespace(listing=lambda: list(windows), close=close))
    monkeypatch.setattr(mw, "_shell", lambda *call: shell.append(call[0]))
    monkeypatch.setattr(mw, "_my_processes", lambda names: {99})
    monkeypatch.setattr(mw, "_until", lambda true, seconds: true())
    monkeypatch.setattr(m, "require_test_account", lambda: None)
    monkeypatch.setattr(m.Machine, "_end", end)
    monkeypatch.setenv("SystemDrive", str(tmp_path))
    home = tmp_path / "bench"
    home.mkdir()
    (home / m.MARKER).write_text(json.dumps({"keep": []}))
    machine = mw.WindowsMachine(Mock(), home)
    return SimpleNamespace(machine=machine, windows=windows, ended=ended, shell=shell, home=home)


def _window(process, title, pid, **more):
    return {"handle": pid, "pid": pid, "process": process, "title": title, **more}


def test_store_apps_are_told_apart_by_their_title(pc):
    pc.windows += [_window("applicationframehost", "Calculator", 1),
                   _window("applicationframehost", "Settings", 1), _window("edge", "Books", 2),
                   _window("explorer", "Desktop - File Explorer", 3)]
    state = pc.machine.state()
    assert state["running_apps"] == ["browser", "calculator", "file explorer", "settings"]
    assert state["opened_paths"] == ["Desktop - File Explorer"]


def test_the_program_that_is_also_the_desktop_is_never_ended(pc):
    pc.windows += [_window("explorer", "Desktop - File Explorer", 3, asks=True),
                   _window("notepad", "note.txt - Notepad", 4, asks=True),
                   _window("edge", "Books", 5)]
    pc.machine._close_apps()
    assert pc.ended == {4, 99}


def test_an_open_start_menu_is_noticed(pc, monkeypatch):
    pc.machine.desk.foreground.return_value = None
    assert pc.machine._menu_is_open() is False
    this = mw.psutil.Process().name().lower()  # the window in front belongs to some program
    monkeypatch.setattr(mw.ctypes, "byref", lambda pid: setattr(pid, "value", mw.os.getpid()))
    assert pc.machine._menu_is_open() is False
    monkeypatch.setattr(mw, "MENUS", {this})
    assert pc.machine._menu_is_open() is True


def test_the_recycle_bin_is_read_and_emptied(pc):
    entry = pc.home.parent / "$Recycle.Bin/S-1-5-21/$IABC.pdf"
    entry.parent.mkdir(parents=True)
    path = "C:\\Users\\bench\\Desktop\\timetable.pdf\0"
    entry.write_bytes(bytes(28) + path.encode("utf-16-le"))
    assert pc.machine._trash() == ["timetable.pdf"]
    pc.machine._forget()
    assert pc.shell == ["SHEmptyRecycleBinW", "SHAddToRecentDocs"]


def test_nothing_is_forgotten_outside_the_test_account():
    with pytest.raises(PermissionError):
        mw._shell("IsUserAnAdmin")  # would do no harm if the check were missing
