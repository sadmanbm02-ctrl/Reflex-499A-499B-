"""
Kill switch (proposal Section 4.8): "A global hotkey stops the executor at
once and leaves the journal in a consistent state."

The executor checks ``KillSwitch.triggered`` before every step, so a stop
always happens *between* steps: a step that has started finishes and writes
its undo entry, and nothing after it runs. While the local model thinks, nothing
has started yet: its connection is closed at once (reflex/llm/client.py).

Triggers:
* Ctrl+C in the terminal (the CLI calls ``trigger()``)
* the global hotkey (default Ctrl+Alt+K) when the optional ``pynput``
  package is installed: ``pip install -e ".[hotkey]"``
"""

from __future__ import annotations

import threading


class KillSwitch:
    def __init__(self) -> None:
        self._event = threading.Event()
        self._listener = None

    @property
    def triggered(self) -> bool:
        return self._event.is_set()

    def trigger(self) -> None:
        self._event.set()

    def reset(self) -> None:
        self._event.clear()

    def install_hotkey(self, combo: str = "<ctrl>+<alt>+k") -> bool:
        """Start listening for the global hotkey. Returns False if pynput is missing."""
        try:
            from pynput import keyboard  # type: ignore
        except Exception:  # ImportError, or no display server available
            return False
        try:
            self._listener = keyboard.GlobalHotKeys({combo: self.trigger})
            self._listener.daemon = True
            self._listener.start()
            return True
        except Exception:
            return False
