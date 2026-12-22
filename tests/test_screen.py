"""R3: what is clicked, when it is refused, and that the screen never leaves this machine."""

import contextlib
import io
import json
import threading
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from reflex.adapters.base import NotSupported
from reflex.cli.main import Display, make_confirm
from reflex.core.schemas import Risk, Step
from reflex.perception import screen
from reflex.perception.desktop import X11Desktop
from reflex.safety.policy import Decision

SIZE = (1000, 600)


def answers(*replies):
    queue = list(replies)
    return lambda png, prompt: queue.pop(0)


def test_locate_accepts_only_when_both_looks_agree():
    pytest.importorskip("mss")
    rgb = bytes(SIZE[0] * SIZE[1] * 3)
    first = {"found": True, "x": 500, "y": 500}  # pixel (500, 300); the crop starts at (260, 150)
    same = {"found": True, "x": 500, "y": 500}
    assert screen.locate(rgb, SIZE, "Export", answers(first, same)) == (500, 300)
    elsewhere = {"found": True, "x": 100, "y": 100}
    assert screen.locate(rgb, SIZE, "Export", answers(first, elsewhere)) is None
    assert screen.locate(rgb, SIZE, "Export", answers(first, {"found": False})) is None
    assert screen.locate(rgb, SIZE, "Export", answers({"found": False})) is None
    out_of_range = {"found": True, "x": 1500, "y": 500}
    assert screen.locate(rgb, SIZE, "Export", answers(out_of_range)) is None


def test_a_remote_model_is_never_given_the_screen():
    with pytest.raises(NotSupported):
        screen.ollama_asker("http://example.com:11434", "lfm3-vl:2b")


@pytest.mark.parametrize(("request_", "wanted"), [
    ("click Export in the drawing board", ("Export", "button")),
    ("Please click on the Export all button.", ("Export all", "button")),
    ("click the Log in button in Chrome", ("Log in", "button")),
    ("press 'Save and close'", ("Save and close", "button")),
    ("click the Help link", ("Help", "link")),
    ("click Export and then click Delete", None),
    ("what is on my screen", None),
    ("double click the photo", None),
    ("click Turn on notifications in Settings", ("Turn on notifications", "button")),
    ("click Sign in in Chrome", ("Sign in", "button")),
    ("click Sign in", ("Sign in", "button")),
    ("click the Zoom in button", ("Zoom in", "button")),
    ('click "Don\'t save"', ("Don't save", "button")),
    ("click Export on the drawing board", ("Export", "button")),
    ("press Enter", None),
    ("press Ctrl+S", None),
    ("press the Delete button", ("Delete", "button")),
])
def test_click_target_comes_from_the_request(request_, wanted):
    assert screen.click_target(request_) == wanted


class FakeDesktop:
    """One 1000x600 window at (100, 50). ``change`` is what happens while Reflex waits."""

    def __init__(self):
        self.box, self.top, self.pointer, self.clicks = (100, 50, 1000, 600), True, (0, 0), []

    def physical(self):
        return contextlib.nullcontext()

    def window(self, request, handle):
        return 7, "Drawing board"

    def foreground(self):
        return 3

    def activate(self, handle):
        return True

    def rect(self, handle):
        return self.box

    def grab(self, rect):
        return bytes(SIZE[0] * SIZE[1] * 3), SIZE

    def move(self, x, y):
        self.pointer = (x, y)

    def position(self):
        return self.pointer

    def on_top(self, handle, x, y):
        return self.top

    def click(self):
        self.clicks.append(self.pointer)


@pytest.fixture
def drawn(make_agent, monkeypatch):
    """(agent, desktop, run): a sandbox whose window shows a drawn button the model can see."""
    pytest.importorskip("mss")
    monkeypatch.setattr(screen, "HOLD_S", 0)
    desktop, asked = FakeDesktop(), []

    def run(during_question=lambda: None, approve=True, seen=True):
        def confirm(step, decision):
            asked.append((step.tool, decision.effect, desktop.pointer))
            during_question()
            return approve

        agent = make_agent(confirm=confirm)
        monkeypatch.setattr(agent.ctx.adapter, "screen", lambda: desktop)
        agent.vision_ask = lambda png, prompt: {"found": seen, "x": 500, "y": 500}
        return agent, agent.handle("click Export in the drawing board")

    return desktop, asked, run


def test_r3_shows_the_spot_asks_and_clicks(drawn):
    desktop, asked, run = drawn
    agent, result = run()
    assert (result.rung, result.status) == ("R3", "done"), result.message
    assert asked == [("screen.click", asked[0][1], (600, 350))]  # pointer there before asking
    assert "cannot be undone" in asked[0][1]
    assert desktop.clicks == [(600, 350)]
    assert not result.steps[0].verified  # nothing was read back
    assert result.model_calls == 6  # plan, R2 look, two to find, two to check after the yes
    undone = agent.handle("undo that")
    assert not undone.success and "Could not undo" in undone.message


def test_r3_does_not_click_after_no(drawn):
    desktop, _asked, run = drawn
    _agent, result = run(approve=False)
    assert result.status == "declined" and desktop.clicks == []


@pytest.mark.parametrize("change", [
    lambda d: setattr(d, "box", (300, 50, 1000, 600)),  # the window moved
    lambda d: setattr(d, "top", False),  # something covers the spot
])
def test_r3_does_not_click_when_the_screen_changed(drawn, change):
    desktop, _asked, run = drawn
    _agent, result = run(during_question=lambda: change(desktop))
    assert result.status == "failed" and "did not click" in result.message
    assert desktop.clicks == []


def test_r3_does_not_ask_about_something_it_cannot_see(drawn):
    desktop, asked, run = drawn
    _agent, result = run(seen=False)
    assert result.status == "failed" and "could not find 'Export'" in result.message
    assert asked == [] and desktop.clicks == []


def test_yes_flag_does_not_approve_a_screen_click(monkeypatch):
    monkeypatch.setattr("sys.stdin", io.StringIO(""))
    confirm = make_confirm(Display(stream=io.StringIO()), auto_yes=True)
    decision = Decision(Risk.CONFIRM, "", "click")
    assert not confirm(Step(id="s1", tool="screen.click"), decision)
    assert confirm(Step(id="s1", tool="files.trash"), decision)


def test_a_system_proxy_never_sees_the_screen(monkeypatch):
    class Model(BaseHTTPRequestHandler):
        def do_POST(self):
            self.rfile.read(int(self.headers["Content-Length"]))
            body = json.dumps({"message": {"content": '{"found": false}'}}).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Model)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    for name in ("HTTP_PROXY", "http_proxy"):
        monkeypatch.setenv(name, "http://127.0.0.1:1")  # nothing listens there
    for name in ("NO_PROXY", "no_proxy"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(urllib.request, "_opener", None)
    try:
        ask = screen.ollama_asker(f"http://127.0.0.1:{server.server_port}", "any", timeout=5)
        assert ask(b"png", "find it") == {"found": False}
    finally:
        server.shutdown()
        server.server_close()


def test_wayland_is_refused(monkeypatch):
    monkeypatch.setenv("XDG_SESSION_TYPE", "wayland")
    with pytest.raises(NotSupported, match="Wayland"):
        X11Desktop()
