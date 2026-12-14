"""
Standard folders that the OS keeps somewhere other than ``home/<name>``.

Found on a team laptop on 1 December 2026: with OneDrive backup turned on
(the default on many Windows 11 machines) the Desktop is
``C:/Users/<user>/OneDrive/Desktop``, so "a folder on the Desktop" went to a
``C:/Users/<user>/Desktop`` folder the user never sees. ``RunContext.folders``
maps the names used in plans (``~/Desktop``) to the real locations.
"""

from __future__ import annotations

import platform
from pathlib import Path

import pytest

from reflex.adapters.linux import parse_user_dirs
from reflex.app import build_reflex, moved_folders
from reflex.config import Config
from reflex.core.context import RunContext
from reflex.perception.state import collect_state
from reflex.safety.scope import out_of_scope_reason

REQUEST = "Make a folder called CSE499 on the Desktop and move every PDF from Downloads into it"


@pytest.fixture
def onedrive_agent(tmp_path):
    """Real adapter on a temporary home whose Desktop lives in OneDrive/Desktop."""
    config = Config()
    config.data_dir = tmp_path / "data"
    config.compile_in_background = False
    agent = build_reflex(config, home=tmp_path / "home", confirm=lambda step, decision: True)
    home = agent.ctx.home
    desktop = home / "OneDrive" / "Desktop"
    desktop.mkdir(parents=True)
    (home / "Downloads").mkdir()
    for name in ("a.pdf", "b.pdf", "c.pdf", "notes.txt"):
        (home / "Downloads" / name).write_text("hello", encoding="utf-8")
    agent.ctx.folders = {"Desktop": desktop}
    yield agent
    agent.close()


def test_resolve_uses_the_moved_folder(onedrive_agent):
    ctx = onedrive_agent.ctx
    desktop = ctx.home / "OneDrive" / "Desktop"
    assert ctx.resolve("~/Desktop") == desktop
    assert ctx.resolve("~/Desktop/CSE499") == desktop / "CSE499"
    assert ctx.resolve("~\\desktop\\x.txt") == desktop / "x.txt"  # any case, either slash
    assert ctx.resolve("Desktop/x.txt") == desktop / "x.txt"  # relative paths too
    assert ctx.resolve("~/Downloads/a.pdf") == ctx.home / "Downloads" / "a.pdf"  # not moved
    assert ctx.resolve("~/OneDrive/Desktop") == desktop  # the long way still works
    assert ctx.resolve("~") == ctx.home


def test_pretty_and_home_parts_show_the_users_name(onedrive_agent):
    ctx = onedrive_agent.ctx
    desktop = ctx.home / "OneDrive" / "Desktop"
    assert ctx.pretty(desktop / "CSE499") == "~/Desktop/CSE499"
    assert ctx.pretty(desktop) == "~/Desktop"
    assert ctx.home_parts(desktop / "CSE499") == ("Desktop", "CSE499")
    assert ctx.home_parts(ctx.home / "Downloads") == ("Downloads",)


def test_moved_folder_outside_home_still_counts_as_home(tmp_path):
    home, elsewhere = tmp_path / "home", tmp_path / "D-drive" / "Documents"
    home.mkdir()
    elsewhere.mkdir(parents=True)
    ctx = RunContext(config=Config(), adapter=None, home=home,  # type: ignore[arg-type]
                     folders={"Documents": elsewhere})
    assert ctx.is_inside_home(elsewhere / "report.docx")
    assert not ctx.is_inside_home(tmp_path / "Windows" / "System32")


def test_scope_check_sees_desktop_in_a_onedrive_path(onedrive_agent):
    ctx = onedrive_agent.ctx
    args = {"sources": ["~/Downloads/a.pdf"], "dest": "~/Desktop/CSE499"}
    assert out_of_scope_reason("files.move", args, REQUEST, ctx) is None
    trash = {"paths": ["~/Desktop/CSE499"]}
    assert out_of_scope_reason("files.trash", trash, "Trash the Lab5 folder", ctx)


def test_planner_state_lists_the_moved_folder(onedrive_agent):
    state = collect_state(onedrive_agent.ctx)
    assert "Desktop" in state["folders_in_home"]


def test_demo_request_lands_on_the_real_desktop_and_undoes(onedrive_agent):
    ctx = onedrive_agent.ctx
    desktop = ctx.home / "OneDrive" / "Desktop"
    result = onedrive_agent.handle(REQUEST)
    assert result.success, result.message
    assert sorted(p.name for p in (desktop / "CSE499").glob("*.pdf")) == ["a.pdf", "b.pdf",
                                                                           "c.pdf"]
    assert not (ctx.home / "Desktop").exists()  # nothing went to the hidden folder
    onedrive_agent.handle("Undo that")
    assert sorted(p.name for p in (ctx.home / "Downloads").glob("*.pdf")) == ["a.pdf", "b.pdf",
                                                                             "c.pdf"]
    assert not (desktop / "CSE499").exists()


def test_test_home_never_uses_the_users_folders(tmp_path):
    config = Config()
    config.data_dir = tmp_path / "data"
    agent = build_reflex(config, home=tmp_path / "home")
    try:
        assert agent.ctx.folders == {}
    finally:
        agent.close()


def test_moved_folders_keeps_only_real_moves(tmp_path):
    class FakeAdapter:
        def __init__(self, found):
            self.found = found

        def user_folders(self):
            if isinstance(self.found, Exception):
                raise self.found
            return self.found

    home = tmp_path
    found = {"Desktop": home / "OneDrive" / "Desktop", "Downloads": home / "Downloads"}
    assert moved_folders(FakeAdapter(found), home) == {"Desktop": home / "OneDrive" / "Desktop"}
    assert moved_folders(FakeAdapter(OSError("no shell")), home) == {}


def test_live_check_file_part_passes_on_the_real_adapter(tmp_path, capsys):
    """``reflex live-check --no-settings`` never touches settings or the user's files."""
    from reflex.cli.main import main

    report = tmp_path / "live.md"
    assert main(["--no-color", "live-check", "--no-settings", "--report", str(report)]) == 0
    text = report.read_text(encoding="utf-8")
    assert "FAIL" not in text and "checks passed" in text


def test_live_check_copies_this_computers_layout(tmp_path):
    from reflex.cli.livecheck import _test_layout

    real_home = tmp_path / "real"
    moved = {"Desktop": real_home / "OneDrive" / "Desktop", "Documents": tmp_path / "D" / "Docs"}
    folders = _test_layout(tmp_path / "work" / "home", real_home, moved)
    assert folders["Desktop"] == tmp_path / "work" / "home" / "OneDrive" / "Desktop"
    assert folders["Documents"] == tmp_path / "work" / "elsewhere" / "Documents"
    assert "Downloads" not in folders and (tmp_path / "work" / "home" / "Downloads").is_dir()


def test_parse_xdg_user_dirs(tmp_path):
    text = """
# This file is written by xdg-user-dirs-update
XDG_DESKTOP_DIR="$HOME/Schreibtisch"
XDG_DOWNLOAD_DIR="$HOME/Downloads"
XDG_DOCUMENTS_DIR="/data/docs"
XDG_MUSIC_DIR="$HOME"
XDG_TEMPLATES_DIR="$HOME/Templates"
"""
    found = parse_user_dirs(text, tmp_path)
    assert found == {"Desktop": tmp_path / "Schreibtisch", "Downloads": tmp_path / "Downloads",
                     "Documents": Path("/data/docs")}


@pytest.mark.skipif(platform.system() != "Windows", reason="pycaw is Windows-only")
def test_volume_endpoint_works_with_old_and_new_pycaw(monkeypatch):
    """pycaw 2025+ returns a wrapper with ``EndpointVolume``; older ones need Activate().

    Found during the live demo check on 1 December 2026: the old code failed
    with "'AudioDevice' object has no attribute 'Activate'". CI machines have
    no sound card, so the real call cannot run there; fakes stand in.
    """
    pycaw = pytest.importorskip("pycaw.pycaw")
    from reflex.adapters.windows import WindowsAdapter

    marker = object()

    class NewDevice:
        EndpointVolume = marker

    class OldInterface:
        def QueryInterface(self, iid):
            return marker

    class OldDevice:
        def Activate(self, iid, ctx, params):
            return OldInterface()

    for device in (NewDevice(), OldDevice()):
        monkeypatch.setattr(pycaw.AudioUtilities, "GetSpeakers", staticmethod(lambda d=device: d))
        assert WindowsAdapter()._endpoint() is marker


@pytest.mark.skipif(platform.system() != "Windows", reason="Core Audio is Windows-only")
def test_volume_works_from_a_worker_thread():
    """Steps run on worker threads, which must initialise COM themselves.

    Found by ``reflex live-check`` on 1 December 2026: "CoInitialize has not
    been called" when the first audio call happened on another thread. Only
    reads the volume. CI machines have no sound card, so any error other than
    the COM one is accepted there.
    """
    pytest.importorskip("pycaw.pycaw")
    import threading

    from reflex.adapters.windows import WindowsAdapter

    WindowsAdapter()._endpoint  # noqa: B018  (main thread imports comtypes first)
    errors: list[BaseException] = []

    def read_volume():
        try:
            WindowsAdapter().get_volume()
        except BaseException as exc:  # noqa: BLE001
            errors.append(exc)

    for _ in range(2):
        worker = threading.Thread(target=read_volume)
        worker.start()
        worker.join()
    assert not any("CoInitialize" in str(exc) for exc in errors), errors


@pytest.mark.skipif(platform.system() != "Windows", reason="Windows shell known folders")
def test_windows_known_folders_are_found():
    from reflex.adapters.windows import WindowsAdapter

    found = WindowsAdapter().user_folders()
    assert "Desktop" in found and found["Desktop"].is_dir()
    assert all(path.is_absolute() for path in found.values())


def test_windows_wifi_without_admin_rights_is_explained(monkeypatch):
    from reflex.adapters import NotSupported, windows

    def refuse(args, **kwargs):
        raise RuntimeError("The requested operation requires elevation (Run as administrator).")

    monkeypatch.setattr(windows, "run_cmd", refuse)
    with pytest.raises(NotSupported, match="administrator"):
        windows.WindowsAdapter().set_wifi(True)
