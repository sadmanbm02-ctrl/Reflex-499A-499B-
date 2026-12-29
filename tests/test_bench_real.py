"""The real test machine (bench/machine.py), with a fake desktop: what a reset may delete."""

import json
from types import SimpleNamespace

import pytest

from bench import machine as m
from bench.checkers import run_checks
from bench.run import judge


class _Adapter:
    def __init__(self):
        self.set, self.open = {}, []

    def screen(self):
        return SimpleNamespace(_windows=lambda: self.open)

    def open_app(self, name):
        process = next(p for p, app in m.APPS.items() if app == name)
        self.open.append({"process": process, "title": name.title(), "pid": 1})

    def clipboard_set(self, text):
        self.set["clipboard"] = text

    def clipboard_get(self):
        return ""

    def __getattr__(self, name):
        what, _, key = name.partition("_")
        if what == "set":
            return lambda value: self.set.update({key: value})
        return lambda: self.set.get(key)


@pytest.fixture
def desk(tmp_path, monkeypatch):
    home = tmp_path / "bench"
    for rel in ("Desktop/old/deep.txt", "Downloads/a.pdf", "made-by-an-agent.txt", "snap/x",
                ".reflex-app/code.py", ".local/share/Trash/files/a.pdf"):
        (home / rel).parent.mkdir(parents=True, exist_ok=True)
        (home / rel).write_text("x")
    (home / m.MARKER).write_text(json.dumps({"keep": ["snap"]}))
    monkeypatch.setattr(m, "require_test_account", lambda: None)
    monkeypatch.setattr(m, "_my_processes", set)
    monkeypatch.setattr(m.subprocess, "run", lambda *a, **k: None)
    adapter = _Adapter()
    monkeypatch.setattr(m.Machine, "_end", lambda self, pids: adapter.open.clear())
    monkeypatch.setattr(m.Machine, "_menu_is_open", lambda self: False)
    return SimpleNamespace(home=home, adapter=adapter, machine=m.Machine(adapter, home))


def test_nothing_works_outside_the_test_account(tmp_path, monkeypatch):
    monkeypatch.setattr(m.getpass, "getuser", lambda: "somebody")
    with pytest.raises(PermissionError):
        m.Machine(_Adapter(), tmp_path)
    with pytest.raises(PermissionError):
        m.init(tmp_path)


def test_an_account_with_files_cannot_become_the_test_account(tmp_path, monkeypatch):
    home = tmp_path / "bench"
    (home / "Documents").mkdir(parents=True)
    monkeypatch.setattr(m.getpass, "getuser", lambda: "bench")
    m.init(home)
    (home / m.MARKER).unlink()
    (home / "Documents" / "thesis.docx").write_text("mine")
    with pytest.raises(PermissionError, match="thesis"):
        m.init(home)
    assert not (home / m.MARKER).exists()


def test_reset_clears_the_folders_and_keeps_the_rest(desk):
    desk.machine.reset()
    left = {p.name for p in desk.home.iterdir()}
    assert left == {*m.FOLDERS, "snap", ".reflex-app", ".local", m.MARKER}
    assert not any(list((desk.home / f).iterdir()) for f in m.FOLDERS)
    assert (desk.home / "snap/x").exists() and (desk.home / ".reflex-app/code.py").exists()
    assert not (desk.home / ".local/share/Trash").exists()
    assert desk.adapter.set == {"volume": 50, "muted": False, "dark_mode": False, "clipboard": ""}


def test_a_menu_that_was_left_open_is_closed_before_the_next_run(desk, monkeypatch):
    still_open, keys = [True, True], []
    monkeypatch.setattr(m.Machine, "_menu_is_open", lambda self: still_open and still_open.pop())
    monkeypatch.setattr(m, "act", lambda desk, action, size: keys.append(action["key"]))
    desk.machine.reset()
    assert keys == ["esc", "esc"]
    monkeypatch.setattr(m, "_until", lambda true, seconds: true())
    monkeypatch.setattr(m.Machine, "_menu_is_open", lambda self: True)
    with pytest.raises(RuntimeError):
        desk.machine._close_menus()


def test_the_desktop_goes_on_and_only_its_extra_windows_are_closed(desk, monkeypatch):
    ended, closed = [], []
    monkeypatch.setattr(m, "_my_processes", lambda names=(): {10, 11} if names else {10, 11, 12})
    monkeypatch.setattr(m.Machine, "_end", lambda self, pids: ended.append(pids))
    monkeypatch.setattr(m.Machine, "_ask_to_close", lambda self, handle: closed.append(handle))
    desk.adapter.open += [
        {"process": "xfce4-panel", "title": "xfce4-panel", "pid": 10, "handle": 1},
        {"process": "xfce4-panel", "title": "Panel Preferences", "pid": 10, "handle": 2},
        {"process": "thunar", "title": "Desktop - Thunar", "pid": 11, "handle": 3},
        {"process": "chrome", "title": "New Tab", "pid": 12, "handle": 4}]
    assert desk.machine.state()["opened_paths"] == ["Desktop - Thunar"]
    for desk.machine.session in (None, {10}):
        desk.machine._close_apps()
    assert ended == [{12}, {12}] and closed == [2, 3, 4] * 2


def test_no_sound_at_all_counts_as_muted(desk):
    desk.machine._update(volume=0, muted=False)
    assert desk.machine.state()["muted"] is True
    desk.machine._update(volume=1)
    assert desk.machine.state()["muted"] is False


def test_every_run_starts_with_the_same_app_data(desk, monkeypatch):
    history = desk.home / ".config/google-chrome-for-testing/Default/History"
    history.parent.mkdir(parents=True)
    history.write_text("clean")
    desk.machine.reset()
    history.write_text("the run before")
    (desk.home / ".config/pavucontrol.ini").write_text("new")
    services = []
    monkeypatch.setattr(m, "_keepers", lambda verb: services.append((verb, history.read_text())))
    desk.machine.reset()
    assert history.read_text() == "clean"
    # They must not write the old data back, and an app must never wait for one that was ended.
    assert services[0] == ("stop", "the run before") and services[-1] == ("start", "clean")
    assert not (desk.home / ".config/pavucontrol.ini").exists()


def test_the_desktop_starts_without_any_app_data():
    script = (m.ROOT / "ubuntu_desktop.sh").read_text(encoding="utf-8")
    assert all(name in script for name in (*m.APP_DATA, m.CLEAN, *m.KEEPERS))


def test_reset_does_not_follow_a_link_out_of_the_account(desk, tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "precious.txt").write_text("x")
    try:
        (desk.home / "Music").symlink_to(outside, target_is_directory=True)
    except OSError:
        pytest.skip("links are not allowed here")
    with pytest.raises(PermissionError):
        desk.machine.reset()
    assert (outside / "precious.txt").exists()


def test_setup_opens_apps_and_refuses_what_the_machine_does_not_have(desk):
    desk.machine._update(running_apps=["calculator"], volume=70)
    assert desk.machine.state()["running_apps"] == ["calculator"]
    assert desk.machine.state()["volume"] == 70
    with pytest.raises(m.NotSupported):
        desk.machine._update(brightness=40)


def test_the_clock_runs_until_the_effect_is_there(tmp_path):
    asked = []

    def state():
        asked.append(1)
        return {"volume": 31 if len(asked) > 2 else 50, "opened_paths": ["Lab6"]}

    fake, done = SimpleNamespace(state=state), SimpleNamespace(status="done")
    check = [{"type": "state", "key": "volume", "equals": 30, "within": 2},
             {"type": "state_mentions", "key": "opened_paths", "text": "lab6"}]
    passed, _, ms = judge(check, tmp_path, fake, done, {}, patience=5)
    assert passed and len(asked) == 3 and ms >= 200
    check[0]["equals"] = 90
    assert judge(check, tmp_path, fake, done, {}, patience=0)[0] is False
    assert run_checks(check[1:], tmp_path, SimpleNamespace(state=lambda: {}), done)[0] is False


def test_a_page_counts_only_until_the_next_reset(desk):
    seen = []
    desk.machine = m.Machine(desk.adapter, desk.home, seen)
    seen.append("http://127.0.0.1:8123/library.html")
    assert desk.machine.state()["opened_urls"] == seen != []
    desk.machine.reset()
    assert desk.machine.state()["opened_urls"] == []


def test_a_fact_is_compared_with_what_the_harness_measured(tmp_path, monkeypatch):
    import bench.checkers as c

    monkeypatch.setattr(c, "_facts", lambda name, home: [943.2, "chromium"])
    fake = SimpleNamespace(state=lambda: {"clipboard": "Chromium"})

    def ok(text, where="answer"):
        said = SimpleNamespace(message=text, steps=[SimpleNamespace(message="")])
        return run_checks([{"type": "fact", "in": where, "is": "x"}], tmp_path, fake, said)[0]

    assert ok("About 950 GB are free") and ok("the browser, Chromium") and ok("", "clipboard")
    assert not ok("done") and not ok("400 GB") and not ok("")


def test_memory_in_use_may_be_told_in_any_unit(tmp_path):
    used = m.psutil.virtual_memory().used
    fake = SimpleNamespace(state=dict)

    def ok(text):
        said = SimpleNamespace(message=text, steps=[])
        return run_checks([{"type": "fact", "in": "answer", "is": "ram_used"}], tmp_path, fake,
                          said)[0]

    assert ok(f"{used / 1e9:.1f} GB") and ok(f"{used // 2**20} MiB") and ok(f"{used // 1000} kB")
    assert not ok(f"{3 * used // 2**20} MB")


def test_files_can_be_open_at_the_start_and_the_trash_is_listed(desk, monkeypatch):
    desk.machine.reset()
    monkeypatch.setattr(desk.adapter, "open_path", lambda path: desk.adapter.open.append(
        {"process": "gnome-text-editor", "title": f"{path.name} (~/Documents)", "pid": 1}),
        raising=False)
    desk.machine._update(opened_paths=["Documents/note.txt"])
    assert desk.machine.state()["running_apps"] == ["text editor"]
    assert desk.machine.state()["trash"] == []
    (desk.home / ".local/share/Trash/files").mkdir(parents=True)
    (desk.home / ".local/share/Trash/files/old.txt").write_text("x")
    assert desk.machine.state()["trash"] == ["old.txt"]


def test_an_app_that_is_not_open_shows_nothing(desk):
    assert desk.machine.shown_by("calculator") == ""


def test_a_task_can_start_with_a_zip_file(tmp_path):
    import zipfile

    from bench.setup import apply_setup

    apply_setup(tmp_path, None, {"zips": {"Downloads/photos.zip": ["beach.jpg", "hill.jpg"]}})
    with zipfile.ZipFile(tmp_path / "Downloads" / "photos.zip") as made:
        assert made.namelist() == ["beach.jpg", "hill.jpg"]
