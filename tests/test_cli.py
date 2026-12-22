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


def test_sandbox_without_a_folder_before_the_command(tmp_path):
    """``reflex --sandbox run "..."`` (as in the demo guide) uses the default sandbox.

    Found while rehearsing the demo: argparse read "run" as the sandbox folder
    and then rejected the request as an unknown command.
    """
    data = str(tmp_path / "data")
    out = reflex("--data-dir", data, "--sandbox", "run", "Format the C drive")
    assert out.returncode == 2 and "blocked" in out.stdout, out.stdout + out.stderr
    reflex("--data-dir", data, "--sandbox", "run", "Set the volume to 30% and turn on dark mode")
    skills = reflex("--data-dir", data, "--sandbox", "skills")
    assert "set_volume_set_dark_mode" in skills.stdout, skills.stdout + skills.stderr
    hist = reflex("--data-dir", data, "--sandbox", "history")
    assert "Format the C drive" in hist.stdout
    assert (tmp_path / "data" / "sandbox").is_dir()  # the default sandbox, not "./run"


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


def test_demo_with_a_real_model_uses_the_configured_one(monkeypatch, tmp_path):
    from reflex.cli import demo
    from reflex.cli.main import main

    cfg = tmp_path / "small.toml"
    cfg.write_text('[llm]\nollama_model = "qwen3:4b"\n', encoding="utf-8")
    seen = {}

    def stop(config, **kwargs):
        seen["llm"] = config.llm
        raise KeyboardInterrupt

    monkeypatch.setattr(demo, "build_reflex", stop)
    try:
        main(["--config", str(cfg), "--provider", "ollama", "demo", "--dir", str(tmp_path / "d")])
    except KeyboardInterrupt:
        pass
    assert (seen["llm"].provider, seen["llm"].ollama_model) == ("ollama", "qwen3:4b")


def test_demo_reports_fail_instead_of_crashing_when_planning_fails(monkeypatch, tmp_path, capsys):
    from reflex.cli.main import main
    from reflex.llm.client import LLMError
    from reflex.llm.offline import OfflinePlanner

    def broken(self, system, user):
        raise LLMError("model not found")

    monkeypatch.setattr(OfflinePlanner, "complete", broken)
    assert main(["--no-color", "demo", "--dir", str(tmp_path / "d")]) == 1
    assert "checks passed" in capsys.readouterr().out


def test_demo_never_wipes_a_folder_that_is_not_a_sandbox(tmp_path, capsys):
    from reflex.cli.main import main

    mine = tmp_path / "Documents"
    mine.mkdir()
    (mine / "thesis.docx").write_text("keep me", encoding="utf-8")
    assert main(["--no-color", "demo", "--dir", str(mine)]) == 2
    assert (mine / "thesis.docx").read_text(encoding="utf-8") == "keep me"
    assert "Nothing was deleted" in capsys.readouterr().out
