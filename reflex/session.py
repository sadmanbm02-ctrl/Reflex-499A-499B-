"""
What both windows share (gui.py and window.py): one worker thread runs the requests, and the
rules (rules.py) while no request is waiting, and asks the person. Only messages cross the
threads: ``jobs`` brings requests in, ``ui.put`` brings ("result", ...), ("confirm", ...) and so
on back to the thread that owns the screen.
"""

from __future__ import annotations

import queue
import threading

from reflex.core.schemas import EpisodeResult
from reflex.rules import LOOK_EVERY, title


class Worker:
    """The window that inherits this sets ``agent``, ``jobs`` and ``ui``."""

    def start(self) -> None:
        self.thread = threading.Thread(target=self._work, daemon=True)
        self.thread.start()

    def end(self) -> None:
        """The window is closed. A rule that is at work stops before its database closes."""
        self.jobs.put(None)
        for _ in range(60):  # not once: a run that is just starting resets the switch
            self.agent.killswitch.trigger()
            self.thread.join(0.05)
            if not self.thread.is_alive():
                self.agent.close()
                return

    def confirm(self, step, decision) -> bool:
        reply: queue.Queue = queue.Queue()
        self.ui.put(("confirm", step, decision, reply))
        return reply.get()

    def _work(self) -> None:
        trouble = ""
        while True:
            try:
                request = self.jobs.get(timeout=LOOK_EVERY)
            except queue.Empty:
                try:
                    found, now = self.agent.watcher.look(), self.agent.watcher.waits
                except Exception as exc:
                    found, now = None, f"The rules do not work: {type(exc).__name__}: {exc}"
                if now and now != trouble:  # told once, not twice a second
                    self.ui.put(("note", now))
                trouble = now
                if found:
                    self._run_rule(*found)
                continue
            if request is None:
                return
            if not isinstance(request, str):
                self._run_call(request)
                continue
            try:
                result = self.agent.handle(request)
                # a copy: the compiler fills skill_compiled later, reported once below
                self.ui.put(("result", result.model_copy(update={"skill_compiled": None})))
                self.agent.wait_background()  # learning happens after the answer is shown
                if result.skill_compiled:
                    self.ui.put(("note", f"learned skill '{result.skill_compiled}': next time "
                                          f"this request needs {result.saved}"))
            except Exception as exc:  # a bug must not leave the window stuck on "Working"
                self.ui.put(("error", f"{type(exc).__name__}: {exc}"))
            finally:
                self.ui.put(("idle",))

    def _run_call(self, call) -> None:
        """A request from a terminal (door.py), which also gets the answer and the questions."""
        if not call.begin():
            return
        self.ui.put(("rule", f"from a terminal: {call.request}"))
        trouble = ""
        try:
            call.run(self.agent)
        except Exception as exc:  # a bug, or the terminal was closed in the middle
            trouble = f"{type(exc).__name__}: {exc}"
        self.ui.put(("ruled", 0, call.result or EpisodeResult(request=call.request,
                                                              message=trouble)))

    def _run_rule(self, saved, files) -> None:
        name = title(saved, files)
        self.ui.put(("rule", name))
        try:
            result = self.agent.watcher.run(saved, files)
        except Exception as exc:  # the window must hear that it is over
            result = EpisodeResult(request=name, message=f"{type(exc).__name__}: {exc}")
        self.ui.put(("ruled", saved.id, result))
