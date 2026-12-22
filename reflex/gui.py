"""
The window (CSE499B): the same agent as the CLI, in one long-lived process.

``reflex gui`` - Tkinter from the standard library, so nothing is added to the start
time or between the request and the agent: no web server, no second process.
One worker thread runs requests; only the main thread touches Tk and they talk
through a queue. Stop (or Esc, or closing the window) stops the task and answers a
pending confirmation with "no".
"""

from __future__ import annotations

import queue
import threading
import tkinter as tk
from tkinter import ttk

from reflex.app import build_reflex
from reflex.cli.display import Display

POLL_MS = 30
CLOSE_WAIT_MS = 5000  # a model call cannot be interrupted; do not hang the window on it


class Window:
    def __init__(self, root: tk.Tk, sandbox: bool = False):
        self.root = root
        self.agent = None
        self.busy = False
        self.stop = threading.Event()  # sticky: Router.handle resets the kill switch
        self.jobs: queue.Queue = queue.Queue()
        self.ui: queue.Queue = queue.Queue()
        self.asking: list[tuple] = []  # pending confirmations: (step, decision, reply queue)
        self._closing_ms: int | None = None
        self.display = Display(color=False, stream=self)  # reuse the CLI's formatting
        self._build(sandbox)

    # ---- layout -----------------------------------------------------------
    def _build(self, sandbox: bool) -> None:
        root = self.root
        root.title("Reflex" + (" (sandbox)" if sandbox else ""))
        root.geometry("900x600")
        root.minsize(560, 360)
        top = ttk.Frame(root, padding=8)
        top.pack(fill="x")
        self.entry = ttk.Entry(top, font=("", 12))
        self.entry.pack(side="left", fill="x", expand=True)
        self.entry.bind("<Return>", lambda event: self.submit())
        self.run_button = ttk.Button(top, text="Run", command=self.submit)
        self.stop_button = ttk.Button(top, text="Stop (Esc)", command=self.request_stop,
                                      state="disabled")
        self.undo_button = ttk.Button(top, text="Undo", command=lambda: self.submit("undo that"))
        for button in (self.run_button, self.stop_button, self.undo_button):
            button.pack(side="left", padx=(8, 0))
        root.bind("<Escape>", lambda event: self.request_stop())

        self.status = ttk.Label(root, text="Ready", padding=(8, 4))
        self.status.pack(side="bottom", fill="x")
        self.confirm_bar = ttk.Frame(root, padding=8)
        self.confirm_text = ttk.Label(self.confirm_bar, wraplength=640, justify="left")
        self.confirm_text.pack(side="left", fill="x", expand=True)
        self.approve = ttk.Button(self.confirm_bar, text="Approve",
                                  command=lambda: self.answer(True))
        self.approve.pack(side="left", padx=(8, 0))
        ttk.Button(self.confirm_bar, text="Decline", command=lambda: self.answer(False)).pack(
            side="left", padx=(8, 0))

        self.body = ttk.Frame(root, padding=(8, 0))
        self.body.pack(fill="both", expand=True)
        self.text = tk.Text(self.body, wrap="word", state="disabled", font="TkFixedFont")
        scroll = ttk.Scrollbar(self.body, command=self.text.yview)
        self.text.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.text.pack(side="left", fill="both", expand=True)
        self.entry.focus_set()
        root.protocol("WM_DELETE_WINDOW", self.close)

    def write(self, chunk: str) -> None:
        """Stream interface for Display (main thread only)."""
        self.text.configure(state="normal")
        self.text.insert("end", chunk)
        self.text.configure(state="disabled")
        self.text.see("end")

    def flush(self) -> None:
        pass

    encoding = "utf-8"

    # ---- main thread ------------------------------------------------------
    def attach(self, agent) -> None:
        self.agent = agent
        agent.on_event = lambda message: self.ui.put(("event", message))
        threading.Thread(target=self._work, daemon=True).start()
        self.display.print(f"Planner: {agent.llm.describe()}")
        if agent.llm.note:
            self.display.print(agent.llm.note)
        self.root.after(POLL_MS, self._poll)

    def submit(self, request: str | None = None) -> None:
        typed = request is None
        request = (self.entry.get() if typed else request).strip()
        if not request or self.busy or self._closing_ms is not None:
            return
        if typed:
            self.entry.delete(0, "end")
        self.stop.clear()
        self.agent.killswitch.reset()  # an earlier Stop or hotkey must not cancel this one
        self._set_busy(True)
        self.display.print(f"\nreflex> {request}")
        self.jobs.put(request)

    def request_stop(self) -> None:
        if self.busy:
            self.stop.set()
            self.agent.killswitch.trigger()
            self.status.configure(text="Stopping...")
            while self.asking:
                self.answer(False)

    def answer(self, approved: bool) -> None:
        if not self.asking:
            return
        step, _decision, reply = self.asking.pop(0)
        approved = approved and not self.stop.is_set()
        self.display.print(f"  {'approved' if approved else 'declined'}: {step.tool}")
        reply.put(approved)
        self._show_question()

    def _show_question(self) -> None:
        if not self.asking:
            self.confirm_bar.pack_forget()
            return
        decision = self.asking[0][1]
        why = f"\nReason: {decision.reason}" if decision.reason else ""
        self.confirm_text.configure(text=decision.effect + why)
        self.confirm_bar.pack(side="bottom", fill="x", before=self.body)
        # a double click must not approve the next question before it is read
        self.approve.configure(state="disabled")
        self.root.after(400, lambda: self.approve.configure(state="normal"))

    def _set_busy(self, busy: bool) -> None:
        self.busy = busy
        self.run_button.configure(state="disabled" if busy else "normal")
        self.undo_button.configure(state="disabled" if busy else "normal")
        self.stop_button.configure(state="normal" if busy else "disabled")
        if busy:
            self.status.configure(text="Working...")

    def _poll(self) -> None:
        try:
            # covers the global hotkey, and Router.handle resetting the switch after Stop
            if self.busy and (self.stop.is_set() or self.agent.killswitch.triggered):
                self.request_stop()
            while not self.ui.empty():
                self._handle(*self.ui.get())
            if self._closing_ms is not None:
                self._closing_ms += POLL_MS
                if not self.busy or self._closing_ms > CLOSE_WAIT_MS:
                    self.root.destroy()
                    return
        except Exception as exc:  # one bad message must not freeze Stop, Approve and Close
            self.display.print(f"  window error: {type(exc).__name__}: {exc}")
        self.root.after(POLL_MS, self._poll)

    def _handle(self, kind: str, *payload) -> None:
        if kind == "event":
            self.display.print(f"  {payload[0]}")
            if not self.stop.is_set():
                self.status.configure(text=payload[0][:120])
        elif kind == "note":  # shown in the log; the status bar keeps the timing
            self.display.print(f"  {payload[0]}")
        elif kind == "confirm":
            self.asking.append(payload)
            if self.stop.is_set():
                self.answer(False)
            else:
                self._show_question()
        elif kind == "result":
            res = payload[0]
            self.display.result(res)
            calls = f"{res.model_calls} model call{'' if res.model_calls == 1 else 's'}"
            self.status.configure(
                text=f"{res.status} · {res.rung} · {res.total_ms:.0f} ms · {calls}")
        elif kind == "error":
            self.display.print(f"  error: {payload[0]}")
            self.status.configure(text="Error")
        elif kind == "idle":
            self._set_busy(False)

    def close(self) -> None:
        if self._closing_ms is None:
            self.request_stop()
            self._closing_ms = 0

    # ---- worker thread ----------------------------------------------------
    def confirm(self, step, decision) -> bool:
        reply: queue.Queue = queue.Queue()
        self.ui.put(("confirm", step, decision, reply))
        return reply.get()

    def _work(self) -> None:
        while True:
            request = self.jobs.get()
            try:
                result = self.agent.handle(request)
                # a copy: the compiler fills skill_compiled later, reported once below
                self.ui.put(("result", result.model_copy(update={"skill_compiled": None})))
                self.agent.wait_background()  # learning happens after the answer is shown
                if result.skill_compiled:
                    self.ui.put(("note", f"learned skill '{result.skill_compiled}': next time "
                                          "this request needs no model call"))
            except Exception as exc:  # a bug must not leave the window stuck on "Working"
                self.ui.put(("error", f"{type(exc).__name__}: {exc}"))
            finally:
                self.ui.put(("idle",))


def run_gui(config, sandbox) -> int:
    try:  # sharp text on high-DPI Windows screens
        import ctypes

        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except (AttributeError, OSError):
        pass
    try:
        root = tk.Tk()
    except tk.TclError as exc:
        print(f"reflex: cannot open a window ({exc}). The CLI works without one.")
        return 1
    window = Window(root, sandbox is not None)
    agent = build_reflex(config, sandbox=sandbox, confirm=window.confirm)
    agent.killswitch.install_hotkey(config.killswitch_hotkey)
    window.attach(agent)
    if agent.llm.provider == "ollama":  # load the model while the user types
        threading.Thread(target=agent.planner.warm_up, daemon=True).start()
    root.mainloop()
    if not window.busy:
        agent.close()
    return 0
