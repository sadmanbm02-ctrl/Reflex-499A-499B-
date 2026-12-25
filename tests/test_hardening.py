"""Regressions for defects found in the code review of 16 December 2026 (after v0.2.1)."""

from __future__ import annotations

import os
import shutil
import time
import zipfile

import pytest

import reflex.tools  # noqa: F401
from reflex.adapters import linux, windows
from reflex.adapters.base import NotSupported
from reflex.tools import files
from reflex.tools.registry import REGISTRY

NASTY = "x’; Remove-Item important; ’"


def _run(ctx, name, **args):
    tool = REGISTRY[name]
    return tool.run(tool.args.model_validate(args), ctx)


def test_powershell_text_is_never_part_of_the_script(monkeypatch):
    calls = []
    monkeypatch.setattr(windows, "run_cmd",
                        lambda args, **kw: calls.append((args, kw.get("env"))) or "")
    monkeypatch.setattr(windows, "pyperclip_or_none", lambda: None)
    adapter = windows.WindowsAdapter()
    adapter.notify(NASTY, NASTY)
    adapter.clipboard_set(NASTY)
    assert len(calls) == 2
    for args, env in calls:
        assert not any("Remove-Item" in part for part in args)
        assert NASTY in env.values()


@pytest.mark.parametrize("name", ["calc&del x", "a|b", "x>y", "%COMSPEC%", " "])
def test_windows_refuses_app_names_cmd_would_execute(monkeypatch, name):
    started = []
    monkeypatch.setattr(windows.os, "startfile", started.append, raising=False)
    with pytest.raises(NotSupported):
        windows.WindowsAdapter().open_app(name)
    assert not started


def test_linux_does_not_launch_power_commands(monkeypatch):
    started = []
    monkeypatch.setattr(linux, "has", lambda program: program == "poweroff")
    monkeypatch.setattr(linux.subprocess, "Popen", lambda *a, **kw: started.append(a))
    with pytest.raises(NotSupported):
        linux.LinuxAdapter().open_app("poweroff")
    assert not started


@pytest.mark.parametrize("tool,args,key", [
    ("files.move", {"sources": ["~/Downloads/l1.pdf", "~/Downloads/l2.pdf"],
                    "dest": "~/Desktop"}, "sources"),
    ("files.trash", {"paths": ["~/Downloads/l1.pdf", "~/Downloads/l2.pdf"]}, "paths"),
    ("files.organize_by_type", {"folder": "~/Downloads"}, "folder"),
])
def test_a_failure_half_way_stays_undoable(agent, home, monkeypatch, tool, args, key):
    before = sorted(p.name for p in (home / "Downloads").iterdir())
    real_move, calls = shutil.move, []

    def second_call_fails(src, dst):
        calls.append(src)
        if len(calls) == 2:
            shutil.copy2(src, dst)  # what shutil does for a locked file: copy, then fail
            raise PermissionError("in use")
        return real_move(src, dst)

    monkeypatch.setattr(files.shutil, "move", second_call_fails)
    result = _run(agent.ctx, tool, **args)
    assert not result.ok and result.inverse, key
    monkeypatch.undo()
    REGISTRY[tool].undo(result.inverse, agent.ctx)
    assert sorted(p.name for p in (home / "Downloads").iterdir()) == before
    assert not list((home / "Desktop").glob("*.pdf"))


def test_unzip_never_overwrites(agent, home):
    out = home / "Desktop" / "out"
    out.mkdir()
    (out / "notes.txt").write_text("my work", encoding="utf-8")
    with zipfile.ZipFile(home / "Desktop" / "a.zip", "w") as zf:
        zf.writestr("new.txt", "new")
        zf.writestr("notes.txt", "from the zip")
    result = _run(agent.ctx, "files.unzip", archive="~/Desktop/a.zip", dest="~/Desktop/out")
    assert not result.ok
    assert (out / "notes.txt").read_text(encoding="utf-8") == "my work"
    assert not (out / "new.txt").exists()


def test_unzip_and_undo_with_folders(agent, home):
    with zipfile.ZipFile(home / "Desktop" / "a.zip", "w") as zf:
        zf.writestr("sub/inner.txt", "hello")
    result = _run(agent.ctx, "files.unzip", archive="~/Desktop/a.zip", dest="~/Desktop/out")
    assert result.ok and result.output["count"] == 1
    REGISTRY["files.unzip"].undo(result.inverse, agent.ctx)
    assert not (home / "Desktop" / "out").exists()


def test_undo_of_an_overwrite_restores_the_same_bytes(agent, home):
    target = home / "Desktop" / "data.bin"
    for data in (b"one\ntwo\n", bytes(range(256))):
        target.write_bytes(data)
        result = _run(agent.ctx, "files.write_text", path="~/Desktop/data.bin", text="new",
                      overwrite=True)
        REGISTRY["files.write_text"].undo(result.inverse, agent.ctx)
        assert target.read_bytes() == data


def test_undo_still_reads_old_journal_rows(agent, home):
    target = home / "Desktop" / "old.txt"
    target.write_text("new", encoding="utf-8")
    REGISTRY["files.write_text"].undo({"path": str(target), "previous": "old"}, agent.ctx)
    assert target.read_text(encoding="utf-8") == "old"


@pytest.mark.skipif(os.name == "nt", reason="needs a Linux shell")
@pytest.mark.parametrize("command", ["gio", "xdg-open"])
def test_linux_does_not_wait_for_the_app_that_opens_a_folder(tmp_path, monkeypatch, command):
    opener = tmp_path / command  # starts an app that keeps the output open, or finds none
    opener.write_text('#!/bin/sh\n[ "$1" = open ] && shift\n[ "$1" = unknown ] && exit 4\n'
                      "sleep 5 &\n")
    opener.chmod(0o755)
    monkeypatch.setattr(linux, "has", lambda name: name == command)
    monkeypatch.setenv("PATH", f"{tmp_path}:{os.environ['PATH']}")
    start = time.perf_counter()
    linux.LinuxAdapter().open_path("folder")
    assert time.perf_counter() - start < 2
    with pytest.raises(RuntimeError, match="No app"):
        linux.LinuxAdapter().open_url("unknown")


def test_linux_finds_an_app_by_its_name_in_the_menu(tmp_path, monkeypatch):
    from reflex.adapters import linux

    menu = tmp_path / "applications"
    menu.mkdir()
    for file, entry in {
        "org.gnome.Settings": "Name=Settings\nExec=gnome-control-center",
        "hidden": "Name=Writer\nNoDisplay=true\nExec=wrong",
        "libreoffice-writer": "Name=LibreOffice Writer\nExec=libreoffice --writer %U\n\n"
                              "[Desktop Action New]\nName=Settings\nExec=wrong",
        "firefox_firefox": "Name=Firefox\nExec=env HINT=/x /snap/bin/firefox %u",
    }.items():
        (menu / f"{file}.desktop").write_text(f"[Desktop Entry]\n{entry}\n")
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    monkeypatch.setenv("XDG_DATA_DIRS", str(tmp_path / "none"))
    monkeypatch.setattr(linux, "run_cmd", lambda *a, **k: "firefox_firefox.desktop\n")
    assert linux.menu_entry("Settings") == ("org.gnome.Settings", "gnome-control-center")
    assert linux.menu_entry("writer") == ("libreoffice-writer", "soffice.bin")
    assert linux.menu_entry("browser") == ("firefox_firefox", "firefox")
    assert linux.menu_entry("word") is None
