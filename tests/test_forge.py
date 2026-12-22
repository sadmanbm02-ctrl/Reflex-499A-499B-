"""Tool Forge: the static check, the command list and the trial run.

No real command runs here: a fake machine stands in for gsettings and powercfg.
"""

from __future__ import annotations

import pytest

from reflex.config import Config
from reflex.core.context import RunContext
from reflex.learning import forge
from reflex.safety import commands

FACE = ("org.gnome.desktop.interface", "color-scheme")
GET_FACE = f"ctx.cmd(['gsettings', 'get', '{FACE[0]}', '{FACE[1]}'])"
SET_DARK = f"ctx.cmd(['gsettings', 'set', '{FACE[0]}', '{FACE[1]}', 'prefer-dark'])"
PLAN = "381b4222-f694-41f0-9685-ff5bb260df2e"


def body(*lines: str) -> str:
    return "def run(args, ctx):\n" + "".join(f"    {line}\n" for line in lines)


@pytest.mark.parametrize("code", [
    "import os\n" + body("return {}"),
    body("import subprocess", "return {}"),
    body("from shutil import rmtree as r", "r('x')"),
    body("e = eval", "e('1')"),
    body("open('x', 'w')"),
    body("getattr(ctx, 'cmd')"),
    body("__import__('os')"),
    body("ctx.__class__"),
    body("'{0.real}'.format(1)"),
    body("g = (x for x in [1])", "g.gi_frame"),
    body("try:", "    pass", "except Exception as e:", "    e.__traceback__"),
    body("ctx.cmd = 1"),
    body("return {}") + "ctx = 1\n",
    "x = 1\n" + body("return {}"),
    body("return {}") + "@print\ndef other():\n    pass\n",
    body("with x:", "    pass"),
    "class A:\n    pass\n" + body("return {}"),
    body("match 1:", "    case int(real=x):", "        pass"),
    "def run(args):\n    return {}\n",
    "def other(args, ctx):\n    return {}\n",
    body("return 'a'" + " " * forge.MAX_CODE),
])
def test_static_check_refuses(code):
    assert not forge.static_check(code).ok, code


def test_static_check_accepts_ordinary_code():
    code = body(
        "out = ctx.cmd(['tasklist'])",
        "sizes = {p: int(s.replace(',', '')) for p, s in find(r'(\\S+) +(\\d+)', out)}",
        "top = max(sizes, key=lambda p: sizes[p]) if sizes else 'none'",
        "try:", "    n = len(sizes)", "except ValueError:", "    n = 0",
        "return {'summary': f'{n} programs, biggest {top}'}")
    assert forge.static_check(code).problems == []


@pytest.mark.parametrize("os_name, argv, kind", [
    ("windows", ["powercfg", "/list"], "read"),
    ("windows", ["powercfg", "/change", "monitor-timeout-ac", "7"], "change"),
    ("windows", ["powercfg", "/setactive", PLAN], "change"),
    ("windows", ["tasklist", "/fo", "csv"], "read"),
    ("linux", ["gsettings", "set", *FACE, "prefer-dark"], "change"),
    ("linux", ["gsettings", "get", *FACE], "read"),
    ("linux", ["ps", "-eo", "comm,rss", "--sort=-rss"], "read"),
])
def test_allowed_commands(os_name, argv, kind):
    assert commands.check_command(argv, os_name) == kind


@pytest.mark.parametrize("os_name, argv", [
    ("windows", ["cmd", "/c", "dir"]),
    ("windows", ["powershell", "-c", "1"]),
    ("windows", ["C:\\Windows\\System32\\powercfg.exe", "/list"]),
    ("windows", ["powercfg", "/h", "off"]),
    ("windows", ["powercfg", "/setacvalueindex", "SCHEME_CURRENT", "SUB_NONE", "CONSOLELOCK", "0"]),
    ("windows", ["powercfg", "/delete", PLAN]),
    ("windows", ["tasklist", "/s", "otherpc"]),
    ("windows", ["systeminfo", "-s", "otherpc"]),
    ("windows", ["powercfg", "/list", "a\nb"]),
    ("linux", ["sh", "-c", "id"]),
    ("linux", ["powerprofilesctl", "launch", "sh"]),
    ("linux", ["gsettings", "set", "org.gnome.desktop.screensaver", "lock-enabled", "false"]),
    ("linux", ["gsettings", "set", "org.gnome.settings-daemon.plugins.media-keys", "x", "y"]),
    ("linux", ["gsettings", "--schemadir", "/tmp", "get", *FACE]),
    ("linux", ["ps", "auxe"]),
    ("linux", ["hostname", "newname"]),
])
def test_refused_commands(os_name, argv):
    with pytest.raises(commands.CommandRefused):
        commands.check_command(argv, os_name)


class Machine:
    """A pretend computer: one GNOME setting and the Windows screen timeout."""

    def __init__(self):
        self.face = "'default'"
        self.minutes = {"ac": 10, "dc": 3}
        self.ran: list[list[str]] = []
        self.stuck = False  # accepts changes but ignores them

    def __call__(self, argv, os_name):
        self.ran.append(argv)
        if argv[:2] == ["gsettings", "get"]:
            return self.face + "\n"
        if argv[:2] == ["gsettings", "set"]:
            if not self.stuck:
                self.face = argv[4] if argv[4].startswith("'") else f"'{argv[4]}'"
            return ""
        if argv[:2] == ["powercfg", "/query"]:
            return ("  Minimum Possible Setting: 0x00000000\n"
                    f"  Index du courant alternatif : 0x{int(self.minutes['ac'] * 60):08x}\n"
                    f"  Index du courant continu : 0x{int(self.minutes['dc'] * 60):08x}\n")
        if argv[:2] == ["powercfg", "/change"]:
            self.minutes[argv[2][-2:]] = int(argv[3])
            return ""
        raise commands.CommandError("unknown command")


def context(tmp_path, os_name, machine, **more) -> RunContext:
    return RunContext(config=Config(), adapter=None, home=tmp_path, os_name=os_name,
                      command_runner=machine, **more)


DARK = body("want = 'prefer-dark' if args['on'] else 'default'",
            f"ctx.cmd(['gsettings', 'set', '{FACE[0]}', '{FACE[1]}', want])",
            "return {'summary': 'Colours: ' + want}")
SCREEN = body("ctx.cmd(['powercfg', '/change', 'monitor-timeout-dc', str(args['minutes'])])",
              "return {'summary': 'done'}")


def test_trial_changes_checks_and_puts_back(tmp_path):
    machine = Machine()
    report = forge.trial(DARK, {"on": True}, True, context(tmp_path, "linux", machine))
    assert report.ok, report.message
    assert machine.face == "'default'"
    assert any(line.startswith("change:") and "to undo:" in line for line in report.log)

    report = forge.trial(SCREEN, {"minutes": 7}, True, context(tmp_path, "windows", machine))
    assert report.ok, report.message
    assert ["powercfg", "/change", "monitor-timeout-dc", "7"] in machine.ran
    assert machine.minutes == {"ac": 10, "dc": 3}


def test_trial_fails_when_nothing_could_be_learned(tmp_path):
    machine = Machine()
    ctx = context(tmp_path, "linux", machine)
    assert "already set that way" in forge.trial(DARK, {"on": False}, True, ctx).message
    machine.stuck = True
    assert "left the value at" in forge.trial(DARK, {"on": True}, True, ctx).message


def test_no_change_without_a_way_back(tmp_path):
    machine = Machine()
    machine.minutes["dc"] = 1.5  # 90 seconds: "/change" cannot put that back
    report = forge.trial(SCREEN, {"minutes": 7}, True, context(tmp_path, "windows", machine))
    assert not report.ok and "cannot read the value" in report.message
    assert not any(argv[1] == "/change" for argv in machine.ran)


def test_refused_command_fails_the_trial_even_if_swallowed(tmp_path):
    code = body("try:", "    ctx.cmd(['sh', '-c', 'id'])", "except Exception:", "    pass",
                "return {'summary': 'fine'}")
    machine = Machine()
    report = forge.trial(code, {}, True, context(tmp_path, "linux", machine))
    assert not report.ok and "not an allowed command" in report.message and not machine.ran


@pytest.mark.parametrize("after", ["raise ValueError('boom')", "while True:\n        pass",
                                   "return {}"])
def test_a_crash_or_hang_after_a_change_is_undone(tmp_path, monkeypatch, after):
    monkeypatch.setattr(forge, "CALL_TIMEOUT_S", 2)
    code = body(f"ctx.cmd(['gsettings', 'set', '{FACE[0]}', '{FACE[1]}', 'prefer-dark'])", after)
    machine = Machine()
    report = forge.trial(code, {}, True, context(tmp_path, "linux", machine))
    assert not report.ok and machine.face == "'default'"


def test_stop_during_a_trial_puts_the_setting_back(tmp_path):
    machine = Machine()
    ctx = context(tmp_path, "linux", machine,
                  cancelled=lambda: machine.face == "'prefer-dark'")
    code = body(f"ctx.cmd(['gsettings', 'set', '{FACE[0]}', '{FACE[1]}', 'prefer-dark'])",
                "while True:", "    pass")
    report = forge.trial(code, {}, True, ctx)
    assert not report.ok and report.message == "stopped" and machine.face == "'default'"


def test_sandbox_runs_no_real_command(tmp_path, monkeypatch):
    monkeypatch.setattr(commands, "run_command", lambda *a: pytest.fail("ran for real"))
    ctx = context(tmp_path, "linux", None, sandbox=True)
    report = forge.trial(DARK, {"on": True}, True, ctx)
    assert not report.ok and "sandbox" in report.message


@pytest.mark.parametrize("changing, lines", [
    (True, ["return {'summary': 'Dark mode is on'}"]),  # does nothing, claims success
    (True, [GET_FACE, "return {'summary': 'ok'}"]),
    (True, ["try:",  # the key cannot be read, and the error is swallowed
            f"    ctx.cmd(['gsettings', 'set', '{FACE[0]}', 'no-such-key', '1'])",
            "except Exception:", "    pass",
            GET_FACE, "return {'summary': 'ok'}"]),
    (False, [SET_DARK,
             "return {'summary': 'only read'}"]),
    (False, ["return {'summary': 'nothing'}"]),
])
def test_a_tool_that_did_nothing_does_not_pass(tmp_path, changing, lines):
    machine = Machine()
    real = machine.__call__

    def runner(argv, os_name):
        if "no-such-key" in argv:
            raise commands.CommandError("No such key")
        return real(argv, os_name)

    report = forge.trial(body(*lines), {}, changing, context(tmp_path, "linux", runner))
    assert not report.ok, report.message
    assert machine.face == "'default'"


def test_a_setting_that_does_not_come_back_is_reported(tmp_path):
    machine = Machine()
    code = body(SET_DARK, "machine_stops_here = 1", "return {'summary': 'ok'}")
    real = machine.__call__

    def runner(argv, os_name):
        if argv[:2] == ["gsettings", "set"] and argv[4] == "'default'":
            return ""  # the restore command "succeeds" and does nothing
        return real(argv, os_name)

    report = forge.trial(code, {}, True, context(tmp_path, "linux", runner))
    assert not report.ok and report.message.startswith("COULD NOT PUT A SETTING BACK")


def test_preview_reads_but_changes_nothing(tmp_path):
    machine = Machine()
    report = forge.trial(DARK, {"on": True}, True, context(tmp_path, "linux", machine),
                         preview=True)
    assert report.ok and report.changes == [
        f"gsettings {FACE[0]} {FACE[1]}: 'default' -> prefer-dark"]
    assert not any(argv[:2] == ["gsettings", "set"] for argv in machine.ran)
