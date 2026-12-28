"""The Windows side of the test machine, with fake windows: no test may reach a real one."""

import json
import sys
from threading import Thread
from time import sleep
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

if sys.platform != "win32":
    pytest.skip("Windows only", allow_module_level=True)

import _winapi  # noqa: E402

from bench import machine as m
from bench import machine_windows as mw
from bench import windows_account as account


@pytest.fixture
def pc(tmp_path, monkeypatch):
    windows, ended, shell, keys = [], set(), [], []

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
    monkeypatch.setattr(mw, "_session", mw.ctypes.windll.kernel32.WTSGetActiveConsoleSessionId)
    monkeypatch.setattr(mw, "_unlocked", lambda: True)
    monkeypatch.setattr(mw, "_caps_lock", lambda: "caps_lock" not in keys)  # on until it is pressed
    monkeypatch.setattr(mw, "act", lambda desk, action, size: keys.append(action["key"]))
    monkeypatch.setattr(mw, "_size", lambda: mw.SIZE)
    monkeypatch.setattr(m, "require_test_account", lambda: None)
    monkeypatch.setattr(m.Machine, "_end", end)
    monkeypatch.setenv("SystemDrive", str(tmp_path))
    home = tmp_path / "bench"
    home.mkdir()
    (home / m.MARKER).write_text(json.dumps({"keep": []}))
    machine = mw.WindowsMachine(MagicMock(), home)
    return SimpleNamespace(machine=machine, windows=windows, ended=ended, shell=shell, home=home,
                           keys=keys)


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
    path = f"{pc.home}\\Desktop\\timetable.pdf\0"
    entry.write_bytes(bytes(28) + path.encode("utf-16-le"))
    assert pc.machine._trash() == ["timetable.pdf"]
    pc.machine._forget()
    assert pc.shell == ["SHEmptyRecycleBinW", "SHAddToRecentDocs"]


def test_files_from_other_folders_stay_in_the_recycle_bin(pc):
    entry = pc.home.parent / "$Recycle.Bin/S-1-5-21/$IABC.sav"
    entry.parent.mkdir(parents=True)
    entry.write_bytes(bytes(28) + "C:\\Games\\one.sav\0".encode("utf-16-le"))
    with pytest.raises(RuntimeError, match="one.sav"):
        pc.machine._forget()
    assert pc.shell == []


def test_a_job_in_the_test_account(tmp_path, capfd):
    for name in ("jobs", "out"):
        (tmp_path / name).mkdir()
    loop = Thread(target=lambda: [account.do_jobs(tmp_path) or sleep(0.05) for _ in range(40)])
    loop.start()
    assert account.run(["-c", "print('hello'); raise SystemExit(3)"], tmp_path) == 3
    assert "hello" in capfd.readouterr().out
    loop.join()
    job = tmp_path / "jobs/9.json"  # one that never ends by itself, and is told to stop
    job.write_text(json.dumps(["-c", "import time; time.sleep(60)"]))
    job.with_suffix(".stop").touch()
    account.do_jobs(tmp_path)
    assert (tmp_path / "out/9.code").read_text() != "0"


def test_a_new_windows_account_is_accepted_and_keeps_its_hidden_links(pc, monkeypatch):
    (pc.home / "Music").mkdir()
    documents = pc.home / "Documents"
    documents.mkdir()
    (documents / "desktop.ini").touch()
    _winapi.CreateJunction(str(pc.home / "Music"), str(documents / "My Music"))
    monkeypatch.setattr(m.getpass, "getuser", lambda: "bench")
    m.init(pc.home)  # does not take them for files of a person
    assert (pc.home / ".cache").is_dir()
    (documents / "a.txt").touch()
    monkeypatch.setattr(pc.machine, "_open", lambda apps: None)
    monkeypatch.setattr(pc.machine, "shown_by", lambda app: "0")
    pc.machine.desk.foreground.return_value = None
    pc.machine.reset()
    assert [p.name for p in documents.iterdir()] == ["My Music"]
    assert pc.keys == ["caps_lock", "alt+1"]


def test_the_calculator_goes_back_to_its_standard_mode(pc, monkeypatch):
    done, answers = pc.keys, iter(["", "0"])  # "Graphing" shows no number
    monkeypatch.setattr(m.Machine, "_put_back_app_data", lambda self: None)
    monkeypatch.setattr(mw, "_until", m._until)
    monkeypatch.setattr(pc.machine, "_open", done.extend)
    monkeypatch.setattr(pc.machine, "shown_by", lambda app: next(answers))
    monkeypatch.setattr(pc.machine, "_close_apps", lambda: done.append("close"))
    pc.machine._put_back_app_data()
    assert done == ["calculator", "alt+1", "alt+1", "close"]


def test_the_loop_refuses_every_other_account():
    with pytest.raises(PermissionError):
        account.serve()


def test_nothing_is_forgotten_outside_the_test_account():
    with pytest.raises(PermissionError):
        mw._shell("IsUserAnAdmin")  # would do no harm if the check were missing


@pytest.mark.parametrize("name, value, why", [
    ("_session", -5, "another account"), ("_unlocked", False, "locked"),
    ("_size", (2560, 1600), "2560")])
def test_nothing_is_measured_on_a_desktop_that_nobody_sees(pc, monkeypatch, name, value, why):
    kept = pc.home / "Desktop" / "a.txt"
    kept.parent.mkdir()
    kept.touch()
    monkeypatch.setattr(mw, name, lambda: value)
    with pytest.raises(RuntimeError, match=why):
        pc.machine.reset()
    assert kept.exists()


def test_a_run_that_ended_behind_a_locked_screen_is_not_kept(tmp_path, monkeypatch):
    from bench import run

    (tmp_path / ".cache").mkdir()
    machine = MagicMock(home=tmp_path)
    machine.on_screen.side_effect = RuntimeError("the screen is locked")
    agent = MagicMock()
    agent.handle.return_value = SimpleNamespace(status="failed", total_ms=1.0)
    monkeypatch.setattr(run, "build_reflex", lambda *_, **__: agent)
    monkeypatch.setattr(run, "apply_setup", lambda *_: None)
    monkeypatch.setattr(run, "judge", lambda *_: (False, "nothing happened", 0.0))
    monkeypatch.setattr(run.time, "sleep", lambda _: None)
    task = {"id": "x-01", "category": "x", "request": "do it", "check": []}
    with pytest.raises(RuntimeError, match="locked"):
        run.run_task(task, "reflex", 0, SimpleNamespace(trash_dir=tmp_path), True, machine)


def test_only_the_evaluated_version_is_copied_for_the_account(tmp_path, monkeypatch):
    monkeypatch.setattr(account, "BASE", tmp_path / "bench")
    monkeypatch.setattr(account.subprocess, "run", lambda *a, **k: SimpleNamespace(returncode=1))
    with pytest.raises(SystemExit, match="evaluated version"):
        account.copy()
    assert not (tmp_path / "bench").exists()
