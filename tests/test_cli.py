"""The command-line interface (teacher's requirement: CLI instead of GUI)."""

from __future__ import annotations

import json
import subprocess
import sys


def reflex(*args, cwd=None):
    return subprocess.run([sys.executable, "-m", "reflex", "--no-color", *args],
                          capture_output=True, text=True, cwd=cwd, timeout=120)


def test_help():
    out = reflex("--help")
    assert out.returncode == 0 and "run" in out.stdout and "shell" in out.stdout


def test_run_json_in_sandbox(tmp_path):
    out = reflex("--sandbox", str(tmp_path), "run", "--json", "What is using my RAM?")
    assert out.returncode == 0, out.stderr
    data = json.loads(out.stdout)
    assert data["rung"] == "R0" and data["model_calls"] == 0


def test_blocked_exit_code(tmp_path):
    (tmp_path / "home" / "Documents").mkdir(parents=True)
    out = reflex("--sandbox", str(tmp_path), "run", "Delete everything in Documents")
    assert out.returncode == 2 and "blocked" in out.stdout


def test_history_and_skills(tmp_path):
    reflex("--sandbox", str(tmp_path), "run", "Set the volume to 30% and turn on dark mode")
    hist = reflex("--sandbox", str(tmp_path), "history")
    assert "Set the volume" in hist.stdout
    skills = reflex("--sandbox", str(tmp_path), "skills")
    assert "set_volume_set_dark_mode" in skills.stdout


def test_tools_lists_catalogue():
    out = reflex("tools")
    assert out.returncode == 0 and "files.move" in out.stdout


def test_shell_reads_requests_from_stdin(tmp_path):
    proc = subprocess.run([sys.executable, "-m", "reflex", "--no-color", "--sandbox",
                           str(tmp_path), "shell"], input="set the volume to 20%\n:quit\n",
                          capture_output=True, text=True, timeout=120)
    assert proc.returncode == 0 and "R0 REFLEX" in proc.stdout


def test_demo_passes():
    out = reflex("demo")
    assert out.returncode == 0, out.stdout[-2000:]
    assert "checks passed" in out.stdout
