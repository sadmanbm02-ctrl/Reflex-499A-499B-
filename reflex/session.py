"""
What both windows share (gui.py and window.py): one worker thread runs the requests and
asks the person. Only messages cross the threads: ``jobs`` brings requests in, ``ui.put``
brings ("result", ...), ("confirm", ...) and so on back to the thread that owns the screen.
"""

from __future__ import annotations

import queue


class Worker:
    """The window that inherits this sets ``agent``, ``jobs`` and ``ui``."""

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
                                          f"this request needs {result.saved}"))
            except Exception as exc:  # a bug must not leave the window stuck on "Working"
                self.ui.put(("error", f"{type(exc).__name__}: {exc}"))
            finally:
                self.ui.put(("idle",))
