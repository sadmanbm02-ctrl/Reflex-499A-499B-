"""The way from a terminal to the open window (door.py). The agent behind the door works in a
sandbox, and the home folder with the door file is one of the test's own."""

import itertools
import json
import os
import queue
import subprocess
import sys
import threading
import time
from multiprocessing.connection import Listener

import pytest
from conftest import count

from reflex import door
from reflex.cli import main as cli
from reflex.config import _find_config_file, read_config
from reflex.core.schemas import EpisodeResult
from reflex.session import Worker

TIME = ["what time is it"]  # needs no model, changes nothing
TRASH = "move all pdf files in Downloads to the trash"  # more than three files: it asks


class Window(Worker):
    """The part of the real window that matters here: the worker and what it reports."""

    def __init__(self, agent):
        self.agent, self.jobs, self.ui, self.seen = agent, queue.Queue(), self, []

    def put(self, message):
        self.seen.append(message)


@pytest.fixture
def own_home(tmp_path, monkeypatch):
    (tmp_path / ".reflex").mkdir()
    monkeypatch.chdir(tmp_path)
    for name in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(name, str(tmp_path))
    return tmp_path


@pytest.fixture
def window(agent, own_home, monkeypatch):
    # the tests set a REFLEX_ variable, and GitHub's Windows runs them as an administrator
    monkeypatch.setattr(door, "usable", lambda: True)
    monkeypatch.setattr(door, "FREE_S", 10)  # a slow machine is not a busy window
    monkeypatch.setattr(door, "WAIT_MS", 10_000)
    made = Window(agent)
    made.start()
    made.door = door.Door(made, read_config(None))
    assert made.door.open.wait(10)
    yield made
    made.door.close()
    made.jobs.put(None)
    made.thread.join(10)


def finished(window):
    """What the window showed, once it also heard that the request is over."""
    end = time.monotonic() + 10
    while window.seen[-1:] and window.seen[-1][0] != "ruled" and time.monotonic() < end:
        time.sleep(0.01)
    return window.seen


# --------------------------------------------------------------------------- #
# One request, as if the program had been started for it
# --------------------------------------------------------------------------- #
def test_the_open_window_answers(window, capsys):
    usual = window.agent.executor.confirm
    assert door.hand_over(TIME) == cli.EXIT_OK
    assert "info.clock" in capsys.readouterr().out
    shown = finished(window)
    assert shown[0] == ("rule", "from a terminal: what time is it")
    assert shown[-1][0] == "ruled" and shown[-1][2].success
    assert window.agent.executor.confirm is usual


def test_a_reader_that_has_enough_does_not_look_like_a_closed_window(window, monkeypatch, capsys):
    """``reflex "..." | head -1``"""
    class Gone:
        encoding = "utf-8"
        isatty = staticmethod(lambda: False)
        reconfigure = staticmethod(lambda **how: None)

        def write(self, text):
            raise BrokenPipeError

        flush = write

    monkeypatch.setattr("sys.stdout", Gone())
    assert door.hand_over(TIME) == cli.EXIT_OK
    assert "closed" not in capsys.readouterr().err


def test_json_and_the_exit_code_are_the_same_as_without_a_window(window, capsys):
    for request in (TIME[0], "please juggle three oranges"):
        code = door.hand_over([request, "--json"])
        through = json.loads(capsys.readouterr().out)
        ui = cli.Display(color=False)
        assert cli._run(ui, window.agent, request, True) == code
        assert json.loads(capsys.readouterr().out).keys() == through.keys()
        assert through["success"] is (code == cli.EXIT_OK)
    assert code == cli.EXIT_FAILED


@pytest.mark.parametrize("answer, left", [("y", 0), ("", 4)])
def test_questions_are_asked_in_the_terminal(window, home, monkeypatch, capsys, answer, left):
    monkeypatch.setattr(door, "_terminal", lambda: "tu")
    monkeypatch.setattr("builtins.input", lambda: answer)
    door.hand_over([TRASH])
    assert "Proceed? [y/N]" in capsys.readouterr().out
    assert count(home / "Downloads", "*.pdf") == left


def test_yes_answers_only_what_it_answers_without_a_window(window, home, capsys):
    door.hand_over(["-y", TRASH])
    assert "approved (--yes)" in capsys.readouterr().out
    assert count(home / "Downloads", "*.pdf") == 0
    door.hand_over(["-y", "restart the pc"])  # a person has to say that, and nobody is there
    assert "no terminal to ask" in capsys.readouterr().out


# --------------------------------------------------------------------------- #
# What goes through the door
# --------------------------------------------------------------------------- #
def test_whatever_is_handed_over_means_the_same_to_the_real_command_line():
    parser, taken = cli.build_parser(), set()
    words = ["run", "undo", "gui", "-y", "--yes", "--json", "-v", "--sandbox", "--", "-", "", " ",
             "mute", "mute the sound", " -y x"]
    for length in range(1, 5):
        for argv in itertools.product(words, repeat=length):
            if (found := door.plain(list(argv))) is None:
                continue
            args = parser.parse_args(cli._arranged(parser, list(argv)))
            assert args.command == "run", argv
            assert " ".join(args.request) == found[1], argv
            assert args.yes is ("y" in found[0]), argv
            assert getattr(args, "json", False) is ("j" in found[0]), argv
            taken.add(argv)
    for argv in (["mute the sound"], ["run", "mute"], ["-y", "mute the sound", "--json"]):
        assert tuple(argv) in taken
    for argv in (["mute"], ["run", "-"], ["--sandbox", "mute the sound"], ["undo"], ["gui"], []):
        assert door.plain(argv) is None, argv


def test_the_settings_file_is_the_one_a_normal_start_would_read(own_home):
    assert door._settings() == "" and _find_config_file(None) is None
    for folder in (own_home / ".reflex", own_home):
        (folder / "reflex.toml").write_text("", encoding="utf-8")
        assert door._settings() == str(_find_config_file(None))


def test_an_administrator_and_own_settings_do_not_use_it(monkeypatch):
    assert not door.usable()  # conftest.py sets REFLEX_PROVIDER
    for name in [n for n in os.environ if n.startswith("REFLEX_")]:
        monkeypatch.delenv(name)
    if os.name == "nt":
        import ctypes

        assert door.usable() is not bool(ctypes.windll.shell32.IsUserAnAdmin())
    else:
        assert door.usable() is (os.geteuid() != 0)
        monkeypatch.setattr(os, "geteuid", lambda: 0)
        assert not door.usable()


# --------------------------------------------------------------------------- #
# When it does not fit, the program starts the normal way (None), and nothing has run
# --------------------------------------------------------------------------- #
def test_other_settings_are_not_handed_over(window, own_home):
    (own_home / "reflex.toml").write_text("[llm]\nmodel = 'another'\n", encoding="utf-8")
    assert door.hand_over(TIME) is None
    assert not window.seen


def test_a_busy_window_is_not_waited_for(window, monkeypatch):
    monkeypatch.setattr(door, "FREE_S", 0.05)

    class Other:
        begun, go = threading.Event(), threading.Event()

        def begin(self):
            self.begun.set()
            self.go.wait(10)
            return False

    window.jobs.put(Other())
    assert Other.begun.wait(5)
    assert door.hand_over(TIME) is None
    Other.go.set()
    window.jobs.put(None)
    window.thread.join(10)
    assert not window.seen  # and it does not run there later either


@pytest.mark.parametrize("line", [0, 1, 2, 3])
def test_a_door_file_that_is_not_right(window, line):
    with open(door.place(), encoding="utf-8") as file:
        right = file.read().split("\n")
    right[line] = right[line][:-1] + "x"  # version, address, the terminal's word, the window's
    with open(door.place(), "w", encoding="utf-8") as file:
        file.write("\n".join(right))
    assert door.hand_over(TIME) is None
    assert not window.seen


def test_no_window_is_open(own_home, monkeypatch):
    monkeypatch.setattr(door, "usable", lambda: True)
    assert door.hand_over(TIME) is None


def test_closing_a_window_leaves_the_door_of_a_newer_one(window):
    newer = door.Door(window, window.door.config)
    assert newer.open.wait(10)
    window.door.close()
    assert door.hand_over(TIME) == 0
    newer.close()
    assert not os.path.exists(door.place())


# --------------------------------------------------------------------------- #
# When something goes wrong in the middle
# --------------------------------------------------------------------------- #
def test_after_the_request_is_sent_there_is_no_second_start(own_home, monkeypatch, capsys):
    monkeypatch.setattr(door, "usable", lambda: True)
    got = queue.Queue()
    with Listener() as listener:
        with open(door.place(), "w", encoding="utf-8") as file:
            file.write(f"{door.__version__}\n{listener.address}\nword\nreply")

        def closes_too_early():
            with listener.accept() as guest:
                line = door._line(guest.fileno())
                got.put(line.read(5000))
                line.send("r", "reply")
                got.put(line.read(5000))
                if os.name != "nt":
                    line.socket.close()

        threading.Thread(target=closes_too_early, daemon=True).start()
        assert door.hand_over(TIME) == 1
    assert got.get(timeout=5) == ("h", "word\n") and got.get(timeout=5)[0] == "q"
    assert "the window was closed" in capsys.readouterr().err


def waits_for_the_kill_switch(window, monkeypatch):
    """Requests that run until somebody stops them."""
    running, real = threading.Event(), window.agent.handle

    def handle(request):
        running.set()
        end = time.monotonic() + 10
        while not window.agent.killswitch.triggered and time.monotonic() < end:
            time.sleep(0.005)
        assert window.agent.killswitch.triggered
        window.agent.killswitch.reset()
        return real(TIME[0])

    monkeypatch.setattr(window.agent, "handle", handle)
    return running


def test_closing_the_terminal_stops_its_request(window, monkeypatch):
    running = waits_for_the_kill_switch(window, monkeypatch)
    with open(door.place(), encoding="utf-8") as file:
        _, address, word, reply = file.read().split("\n")
    line = door._line(address)
    line.send("h", f"{word}\n")
    assert line.read(5000) == ("r", reply)
    line.send("q", "\nsomething long")
    assert running.wait(5)
    if os.name == "nt":
        line.api.CloseHandle(line.handle)
    else:
        line.socket.close()
    assert finished(window)[-1][0] == "ruled"
    monkeypatch.undo()
    assert window.thread.is_alive()


def test_ctrl_c_is_sent_to_the_window(capsys):
    class Line:
        sent = []
        comes = iter([("o", "working"), KeyboardInterrupt, ("o", " stopped"), ("x", "1")])

        def send(self, *message):
            self.sent.append(message)

        def read(self):
            if (now := next(self.comes)) is KeyboardInterrupt:
                raise now
            return now

    assert door._talk(Line(), "t\ndo it", sys.stdout) == 1
    assert Line.sent == [("q", "t\ndo it"), ("s",)]
    shown = capsys.readouterr()
    assert shown.out == "working stopped" and "kill switch" in shown.err


def test_ctrl_c_before_the_request_arrives_ends_the_terminal_too(window):
    with open(door.place(), encoding="utf-8") as file:
        _, address, word, reply = file.read().split("\n")
    line = door._line(address)
    line.send("h", f"{word}\n")
    assert line.read(5000) == ("r", reply)
    line.send("s")
    assert line.read(5000) == ("x", "1")
    assert not window.seen


@pytest.mark.parametrize("breaks", [False, True])
def test_the_terminal_always_hears_the_end(window, monkeypatch, capsys, breaks):
    strange = EpisodeResult(request="x", success=True, status="done", message="caf\udce9.txt")
    monkeypatch.setattr(window.agent, "handle", lambda request: strange)
    if breaks:
        monkeypatch.setattr(door._Stream, "flush", lambda self: 1 / 0)
    assert door.hand_over(TIME) == (cli.EXIT_FAILED if breaks else cli.EXIT_OK)
    assert ("caf?.txt" in capsys.readouterr().out) is not breaks


# --------------------------------------------------------------------------- #
# The program of its own
# --------------------------------------------------------------------------- #
def test_long_messages_arrive_whole():
    text = "Ünï–côdé " * 40_000  # more than one reading takes
    with Listener() as listener:
        def sends():
            with listener.accept() as guest:
                line = door._line(guest.fileno())
                line.send("o", text)
                line.send("x", "0")
                line.read(5000)

        threading.Thread(target=sends, daemon=True).start()
        line = door._line(listener.address)
        assert line.read(5000) == ("o", text)
        assert line.read(5000) == ("x", "0")
        line.send("a", "")


def test_the_terminals_side_loads_nothing_slow(window):
    code = ("import sys; from reflex import door; door.usable = lambda: True; "
            "door.WAIT_MS = 10_000; sys.stdout.isatty = lambda: True; "  # as in a real terminal
            f"print(door.hand_over({TIME!r})); print(*sys.modules)")
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                          timeout=60)
    *shown, code, loaded = done.stdout.splitlines()
    assert code == "0" and "info.clock" in "".join(shown), done.stderr
    slow = {"multiprocessing", "argparse", "pydantic", "httpx", "subprocess", "tomllib",
            "reflex.config", "reflex.cli"}
    assert not slow & set(loaded.split())
