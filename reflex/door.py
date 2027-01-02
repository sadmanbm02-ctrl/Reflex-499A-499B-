"""
The quick way from a terminal to the open window: ``reflex "mute the sound"`` hands its request
over instead of starting a Reflex of its own, which takes about 0.4 s.

The terminal's side (``hand_over``) runs before anything else is loaded and takes plain requests
only. For everything else, and whenever something does not fit, it returns None and the program
starts the normal way. It can only do that before the request is sent: no request runs twice.

The way itself is a named pipe (Windows) or a socket file (Ubuntu), never a network port. Its
address is in ``~/.reflex/door``, with two new random words: the terminal says the first, the
window answers with the second. Only this user can read the file. A program with administrator
rights neither opens nor uses the door, so nobody gains rights through it.

A message is one letter, the length as 8 hex digits, and the text in UTF-8:

    terminal -> window    h hello, q request, a answer, s stop
    window -> terminal    r ready, b not now, o and e text for stdout and stderr, ? question,
                          x exit code
"""

from __future__ import annotations

import os
import sys

from reflex import __version__

WAIT_MS = 300  # for an answer before the request is sent; then the program starts normally
FREE_S = 0.05  # a free worker takes a call at once; after this it counts as busy


def place() -> str:
    return os.path.join(os.path.expanduser("~"), ".reflex", "door")


def usable() -> bool:
    """Not with settings of its own (``REFLEX_...``), and not as an administrator."""
    if any(name.startswith("REFLEX_") for name in os.environ):
        return False
    if os.name != "nt":
        return os.geteuid() != 0
    try:  # Windows lets only an administrator's program look into this folder
        os.scandir(os.path.join(os.environ.get("SystemRoot", r"C:\Windows"),
                                "System32", "config")).close()
    except PermissionError:
        return True
    except OSError:
        pass
    return False


# --------------------------------------------------------------------------- #
# Messages, the same on both sides
# --------------------------------------------------------------------------- #
class _Line:
    _got = b""

    def send(self, kind: str, text: str = "") -> None:
        data = text.encode("utf-8", "replace")  # a file name on Ubuntu may be no UTF-8
        self._write(b"%s%08x%s" % (kind.encode(), len(data), data))

    def read(self, wait_ms: int | None = None) -> tuple[str, str]:
        """The next message. Raises OSError: the other side is gone, or it took too long."""
        while len(self._got) < 9 or len(self._got) < 9 + int(self._got[1:9], 16):
            self._got += self._more(wait_ms)
        end = 9 + int(self._got[1:9], 16)
        message, self._got = self._got[:end], self._got[end:]
        return chr(message[0]), message[9:].decode("utf-8")


class _Pipe(_Line):
    """Windows. Overlapped, as in Python's own multiprocessing: Ctrl+C can end a wait, and one
    thread can write while another one reads."""

    def __init__(self, where: str | int):
        import _winapi

        self.api, self._reading = _winapi, None
        self.handle = where if isinstance(where, int) else _winapi.CreateFile(
            where, _winapi.GENERIC_READ | _winapi.GENERIC_WRITE, 0, _winapi.NULL,
            _winapi.OPEN_EXISTING, _winapi.FILE_FLAG_OVERLAPPED, _winapi.NULL)

    def _done(self, work, wait_ms: int | None) -> int:
        ms = self.api.INFINITE if wait_ms is None else wait_ms
        if self.api.WaitForMultipleObjects([work.event], False, ms) != self.api.WAIT_OBJECT_0:
            raise TimeoutError
        return work.GetOverlappedResult(True)[0]

    def _write(self, data: bytes) -> None:
        work, _ = self.api.WriteFile(self.handle, data, overlapped=True)
        try:
            self._done(work, 5000)  # a terminal that reads nothing must not hold up the window
        except TimeoutError:
            work.cancel()
            raise

    def _more(self, wait_ms: int | None) -> bytes:
        if self._reading is None:  # else Ctrl+C came while it waited: go on with the same one
            self._reading, _ = self.api.ReadFile(self.handle, 65536, overlapped=True)
        count = self._done(self._reading, wait_ms)
        data, self._reading = bytes(self._reading.getbuffer()[:count]), None
        if not data:
            raise ConnectionResetError
        return data


class _Socket(_Line):
    """Ubuntu."""

    def __init__(self, where: str | int):
        import socket

        if isinstance(where, int):
            self.socket = socket.socket(fileno=os.dup(where))
            # a terminal that reads nothing must not hold up the window: 5 s
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_SNDTIMEO,
                                   (5).to_bytes(8, sys.byteorder) + bytes(8))
        else:
            self.socket = socket.socket(socket.AF_UNIX)
            self.socket.connect(where)

    def _write(self, data: bytes) -> None:
        self.socket.sendall(data)

    def _more(self, wait_ms: int | None) -> bytes:
        self.socket.settimeout(None if wait_ms is None else wait_ms / 1000)
        data = self.socket.recv(65536)
        if not data:
            raise ConnectionResetError
        return data


_line = _Pipe if os.name == "nt" else _Socket


# --------------------------------------------------------------------------- #
# The terminal's side: nothing here may load a big library
# --------------------------------------------------------------------------- #
def plain(argv: list[str]) -> tuple[str, str] | None:
    """(options, request) if the program was called with one request and nothing unusual."""
    given = list(argv)
    command = given[:1] == ["run"]
    if command:
        given.pop(0)
    options = ""
    while given and given[0] in _OPTIONS:
        options += _OPTIONS[given.pop(0)]
    while given and given[-1] in _OPTIONS:
        options += _OPTIONS[given.pop()]
    if not given or any(word.startswith("-") for word in given):
        return None
    # without `run` only a quoted request is one: `reflex histroy` stays a mistake
    if not command and (len(given) > 1 or " " not in given[0].strip()):
        return None
    request = " ".join(given)
    return (options, request) if request.strip() else None


_OPTIONS = {"-y": "y", "--yes": "y", "--json": "j"}


def _settings() -> str:
    """The settings file that a normal start in this folder would read."""
    for folder in (os.getcwd(), os.path.dirname(place())):
        if os.path.isfile(path := os.path.join(folder, "reflex.toml")):
            return path
    return ""


def hand_over(argv: list[str]) -> int | None:
    """The exit code if an open window has done this request, None for a normal start."""
    if (asked := plain(argv)) is None or not usable():
        return None
    try:
        with open(place(), encoding="utf-8") as file:
            version, address, word, reply = file.read().split("\n")
        if version != __version__:
            return None
        line = _line(address)
        _ready_terminal()  # now: the window gives the request only 1 s after its answer
        line.send("h", f"{word}\n{_settings()}")
        request = f"{asked[0]}{_terminal()}\n{asked[1]}"
        request.encode("utf-8")
        if line.read(WAIT_MS) != ("r", reply):
            return None
    except (OSError, ValueError):  # no window, an old file, a word that is no UTF-8
        return None
    return _talk(line, request, sys.stderr if "j" in asked[0] else sys.stdout)


def _ready_terminal() -> None:
    for stream in (sys.stdout, sys.stderr):
        if stream:
            stream.reconfigure(errors="replace")
    if os.name == "nt":
        import ctypes

        # so that what the window opens comes to the front, as it would from here
        ctypes.windll.user32.AllowSetForegroundWindow(-1)
        if sys.stdout and sys.stdout.isatty():
            ansi_console()


def ansi_console() -> None:
    """Switch ANSI escape codes on in the Windows console."""
    import ctypes

    kernel32 = ctypes.windll.kernel32
    for number in (-11, -12):  # stdout, stderr
        handle, mode = kernel32.GetStdHandle(number), ctypes.c_ulong()
        if kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            kernel32.SetConsoleMode(handle, mode.value | 4)  # ENABLE_VIRTUAL_TERMINAL_PROCESSING


def _terminal() -> str:
    """What this terminal can do: c/u colours and marks on stdout, C/U on stderr, t can answer."""
    found = "t" if sys.stdin and sys.stdin.isatty() else ""
    for stream, colour, marks in ((sys.stdout, "c", "u"), (sys.stderr, "C", "U")):
        if stream:
            if stream.isatty() and "NO_COLOR" not in os.environ:
                found += colour
            if "utf" in (stream.encoding or "").lower():
                found += marks
    return found


def _talk(line: _Line, request: str, notes) -> int:
    """Send the request and show what the window sends, until that is the exit code. From here
    on there is no way back to a normal start: the request may be running already."""
    message = ("q", request)
    while True:
        try:
            if message:  # only sent here, where a closed window or Ctrl+C does no harm
                now, message = message, None
                line.send(*now)
            kind, text = line.read()
            if kind == "x":
                return int(text)
            if kind == "?":
                print(text, end="", file=notes, flush=True)
                try:
                    message = ("a", input())
                except EOFError:
                    message = ("a", "")
            else:
                try:
                    print(text, end="", file=sys.stderr if kind == "e" else sys.stdout, flush=True)
                except OSError:  # `reflex "..." | head -1` has read enough; the request goes on
                    pass
        except KeyboardInterrupt:
            message = ("s",)
            print("\n  kill switch: stopping after the current step...", file=sys.stderr,
                  flush=True)
        except (OSError, ValueError):
            print("reflex: the window was closed before the request was finished; `reflex "
                  "history` shows how far it came", file=sys.stderr)
            return 1


def main() -> int:
    """The ``reflex`` command."""
    code = hand_over(sys.argv[1:])
    if code is None:
        from reflex.cli.main import main as start

        return start()
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.flush()
        except (AttributeError, OSError, ValueError):  # no console, or the reader went away
            pass
    os._exit(code)  # nothing to close here, and Python's own way out takes longer


# --------------------------------------------------------------------------- #
# The window's side
# --------------------------------------------------------------------------- #
class Door:
    """Puts a ``Call`` into the queue of the window's worker (session.py) for every terminal."""

    def __init__(self, worker, config):
        import threading

        self.worker, self.config, self.listener = worker, config, None
        self.word, self.reply = os.urandom(16).hex(), os.urandom(16).hex()
        self.open = threading.Event()
        threading.Thread(target=self._serve, daemon=True).start()

    def _serve(self) -> None:
        import threading
        from multiprocessing.connection import Listener

        self.listener = Listener()  # a random name; Ubuntu: in a folder only for this user
        new = place() + ".new"
        with os.fdopen(os.open(new, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w",
                       encoding="utf-8") as file:
            file.write("\n".join((__version__, self.listener.address, self.word, self.reply)))
        os.replace(new, place())
        self.open.set()
        while self.open.is_set():
            try:
                guest = self.listener.accept()
            except OSError:  # it went away again, or the door is closed
                continue
            threading.Thread(target=self._guest, args=(guest,), daemon=True).start()

    def _guest(self, connection) -> None:
        line = _line(connection.fileno())
        try:
            if (call := self._let_in(line)) is None:
                line.send("b")
                return
        except (OSError, ValueError):
            return
        try:
            line.send("r", self.reply)
            call.asked.put(line.read(1000))
            while True:
                kind, text = line.read()
                if kind == "a":
                    call.answers.put(text)
                elif kind == "s":
                    self._stop(call)
        except (OSError, ValueError):  # the terminal is gone, which also ends its request
            call.asked.put(("", ""))
            self._stop(call)

    def _let_in(self, line: _Line) -> Call | None:
        import hmac

        kind, text = line.read(WAIT_MS)
        word, _, settings = text.partition("\n")
        if kind != "h" or not hmac.compare_digest(word.encode(), self.word.encode()):
            return None
        call = Call(line)
        return call if self._same(settings) and call.taken(self.worker.jobs) else None

    def _stop(self, call: Call) -> None:
        call.stopped = True
        while not call.done.wait(0.05):  # not once: a run that is just starting resets the switch
            self.worker.agent.killswitch.trigger()

    def _same(self, settings: str) -> bool:
        """Would a normal start there work with the settings of this window?"""
        from reflex.config import read_config

        return read_config(settings or None) == self.config

    def close(self) -> None:
        self.open.clear()
        try:
            with open(place(), encoding="utf-8") as file:
                mine = self.word in file.read()
            if mine:  # not that of a window opened later
                os.unlink(place())
        except OSError:
            pass
        if self.listener:
            self.listener.close()


class Call:
    """One request of a terminal. The worker runs it like one that was typed in the window, but
    what it prints and asks goes to that terminal."""

    def __init__(self, line: _Line):
        import queue
        import threading

        self.line, self.options, self.request, self.result = line, "", "", None
        self.asked, self.answers = queue.Queue(), queue.Queue()
        self.stopped, self.done = False, threading.Event()
        self._claim, self._taken = threading.Lock(), threading.Event()

    def taken(self, jobs) -> bool:
        """Offer it to the worker. False if that one is busy; then it will never run there."""
        jobs.put(self)
        return self._taken.wait(FREE_S) or not self._claim.acquire(blocking=False)

    def begin(self) -> bool:
        """The worker is free. False if the terminal did not wait for it, or is gone."""
        if not self._claim.acquire(blocking=False):
            return False
        self._taken.set()
        kind, text = self.asked.get()
        self.options, _, self.request = text.partition("\n")
        if kind == "q" and not self.stopped:
            return True
        self.done.set()  # Ctrl+C came first, or the terminal is gone
        try:
            self.line.send("x", "1")
        except OSError:
            pass
        return False

    def run(self, agent) -> None:
        from reflex.cli.display import Display
        from reflex.cli.main import EXIT_FAILED, _run, make_confirm

        def work(_, request):
            self.result = agent.handle(request)
            agent.wait_background()  # learning is reported with the result
            return self.result

        out, err = (_Stream(self.line, kind, "utf-8" if marks in self.options else "ascii")
                    for kind, marks in (("o", "u"), ("e", "U")))
        ui = Display(color="c" in self.options, stream=out)
        as_json = "j" in self.options
        notes = Display(color="C" in self.options, stream=err) if as_json else ui
        usual, self.agent = agent.executor.confirm, agent
        agent.executor.confirm = make_confirm(notes, "y" in self.options, self.ask)
        code = EXIT_FAILED
        try:
            code = _run(ui, agent, self.request, as_json, work=work, out=out, err=err)
        except Exception as exc:
            print(f"reflex: {type(exc).__name__}: {exc}", file=err)
            raise
        finally:  # whatever happened, the terminal must not be left waiting
            agent.executor.confirm = usual
            self.done.set()
            try:
                out.flush()
                err.flush()
            finally:
                self.line.send("x", str(code))

    def ask(self, text: str) -> str | None:
        """What the person at the terminal types. None: nobody is there."""
        import queue

        if "t" not in self.options:
            return None
        self.line.send("?", text)
        while not self.stopped and not self.agent.killswitch.triggered:
            try:
                return self.answers.get(timeout=0.1)
            except queue.Empty:
                pass
        return ""


class _Stream:
    """stdout or stderr of the terminal, as print and Display need it."""

    def __init__(self, line: _Line, kind: str, encoding: str):
        self.line, self.kind, self.encoding, self.text = line, kind, encoding, ""

    def write(self, text: str) -> None:
        self.text += text

    def flush(self) -> None:
        text, self.text = self.text, ""
        if text:
            self.line.send(self.kind, text)
