"""The command-line interface (teacher's requirement: CLI instead of GUI)."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from reflex.cli import main as cli


def reflex(*args, cwd=None, **more):
    return subprocess.run([sys.executable, "-m", "reflex", "--no-color", *args],
                          capture_output=True, text=True, cwd=cwd, timeout=120, **more)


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


@pytest.mark.parametrize("typed, read", [
    (["Mute the sound"], ["run", "Mute the sound"]),
    (["--json", "-y", "Mute the sound"], ["run", "--json", "-y", "Mute the sound"]),
    (["Mute the sound", "--json"], ["run", "Mute the sound", "--json"]),
    (["--provider", "offline", "-v", "Mute the sound"],
     ["--provider", "offline", "-v", "run", "Mute the sound"]),
    # what follows --sandbox: a folder, a command or a request
    (["--sandbox", "Mute the sound"], ["--sandbox=__default__", "run", "Mute the sound"]),
    (["--sandbox", "Mute the sound", "-y"],
     ["--sandbox=__default__", "run", "Mute the sound", "-y"]),
    (["--sandbox", "run", "Mute the sound"], ["--sandbox=__default__", "run", "Mute the sound"]),
    (["--sandbox", "box", "Mute the sound"], ["--sandbox", "box", "run", "Mute the sound"]),
    (["--sandbox", "C:/My Box", "Mute the sound"],
     ["--sandbox", "C:/My Box", "run", "Mute the sound"]),
    (["--sandbox", "C:/My Box", "history"], ["--sandbox", "C:/My Box", "history"]),
    (["--sandbox", "--no-color", "Mute the sound"],
     ["--sandbox=__default__", "--no-color", "run", "Mute the sound"]),
    (["--sandbox", "--json", "Mute the sound"],
     ["--sandbox=__default__", "run", "--json", "Mute the sound"]),
    # a command stays a command, and what belongs to it is left alone
    (["skills", "name", "old one", "lab mode"], ["skills", "name", "old one", "lab mode"]),
    (["run", "-"], ["run", "-"]), ([], []), (["--help"], ["--help"]),
])
def test_a_request_in_quotes_needs_no_command(typed, read):
    assert cli._arranged(cli.build_parser(), typed) == read


@pytest.mark.parametrize("typed, said", [
    (["histroy"], "did you mean 'history'?"),
    (["--sandbox", "box", "histroy", "-n", "3"], "did you mean 'history'?"),
    (["mute", "the", "sound"], 'reflex run "mute the sound"')])
def test_a_mistyped_command_runs_nothing(typed, said, capsys):
    with pytest.raises(SystemExit) as stop:
        cli.main(typed)
    assert stop.value.code == 2 and said in capsys.readouterr().err


def test_requests_from_a_pipe_stop_at_the_first_that_fails(tmp_path):
    lines = "\ufeffSet the volume to 20%\n\nDelete everything in Documents\nMute the sound\n"
    out = reflex("--provider", "offline", "--sandbox", str(tmp_path), "run", "-", "--json",
                 input=lines, encoding="utf-8")
    results = [json.loads(line) for line in out.stdout.splitlines()]  # one object per line
    assert [r["status"] for r in results] == ["done", "blocked"], out.stderr
    assert out.returncode == 2 and "stopped at line 3" in out.stderr


def test_a_piped_line_never_answers_a_question(tmp_path):
    out = reflex("--provider", "offline", "--sandbox", str(tmp_path), "run", "-",
                 input="Turn off the Wi-Fi\ny\n")
    assert out.returncode == 2 and "not approved (no terminal to ask" in out.stdout
    assert "stopped at line 1" in out.stderr


def test_json_output_holds_nothing_else(tmp_path):
    """The question, the progress and the warnings go to stderr."""
    box = ("--provider", "offline", "-v", "--sandbox", str(tmp_path))
    out = reflex(*box, "run", "--json", "Turn off the Wi-Fi", stdin=subprocess.DEVNULL)
    assert json.loads(out.stdout)["status"] == "declined"
    assert "[confirm]" in out.stderr and "R0" in out.stderr
    out = reflex(*box, "run", "--json", "Open the caf\u00e9")
    assert out.stdout.isascii() and json.loads(out.stdout)["request"] == "Open the caf\u00e9"
    for command in (["history"], ["skills"], ["skills", "list"], ["tools", "--area", "files"],
                    ["habits"], ["doctor"], ["config"], ["undo"]):
        out = reflex(*box, *command, "--json")
        assert json.loads(out.stdout) is not None, (command, out.stderr)
    assert json.loads(reflex(*box, "skills", "--json", "list").stdout)


def test_the_question_is_not_printed_where_json_goes(monkeypatch, capsys):
    monkeypatch.setattr(sys, "stdin", SimpleNamespace(isatty=lambda: True))
    monkeypatch.setattr("builtins.input", lambda: "yes")
    confirm = cli.make_confirm(cli.Display(color=False, stream=sys.stderr), auto_yes=False)
    step = SimpleNamespace(tool="files.trash")
    assert confirm(step, SimpleNamespace(effect="Move it to the trash", reason="",
                                         person=False)) is True
    said = capsys.readouterr()
    assert said.out == "" and "Proceed? [y/N]" in said.err


def test_a_learned_request_loads_no_slow_library(tmp_path):
    """Each of these costs 10 to 40 ms, and a command starts from nothing every time."""
    code = ("import sys; from reflex.cli.main import main; code = main(sys.argv[1:]); "
            "print(*sys.modules, file=sys.stderr); sys.exit(code)")
    for _ in range(2):  # the second time it is learned
        out = subprocess.run([sys.executable, "-c", code, "--provider", "offline", "--sandbox",
                              str(tmp_path), "Mute the sound"], capture_output=True, text=True,
                             timeout=120)
    assert out.returncode == 0 and "R0 REFLEX" in out.stdout, out.stdout + out.stderr
    slow = {"http.client", "ssl", "rapidfuzz", "pynput", "concurrent.futures", "statistics",
            "numpy", "PySide6"}
    assert not slow & set(out.stderr.split())


def test_output_to_a_reader_that_stops_early(tmp_path):
    """``reflex tools | head -1`` ends quietly."""
    proc = subprocess.Popen([sys.executable, "-m", "reflex", "--no-color", "tools"],
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    proc.stdout.close()
    assert proc.stderr.read() == b"" and proc.wait(60) == 0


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


def test_install_hints_never_use_the_package_name():
    """"reflex-desktop" on PyPI is another project, so a hint has to install this folder."""
    root = Path(__file__).resolve().parents[1]
    files = [*root.glob("reflex/**/*.py"), *root.glob("*.md"), *root.glob("docs/*.md"),
             root / "reflex.toml"]
    assert not [f.name for f in files if "reflex-desktop[" in f.read_text(encoding="utf-8")]
