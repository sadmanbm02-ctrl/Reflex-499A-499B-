"""
The benchmark's own web site, reachable only on this computer: http://127.0.0.1:8123/library.html

Web tasks use these pages, so that a run never depends on somebody else's site. ``seen`` lists the
addresses that were opened: a checker reads it, whatever browser the agent used.

The tables in ``pages/files`` are invented (random numbers), and so is everything else there.
"""

from __future__ import annotations

import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PORT = 8123
ROOT = Path(__file__).parent


def serve(port: int = PORT) -> list[str]:
    """Start the site in the background and return the (growing) list of opened addresses."""
    seen: list[str] = []

    class Pages(SimpleHTTPRequestHandler):
        def do_GET(self) -> None:
            seen.append(f"http://127.0.0.1:{port}{self.path}")
            super().do_GET()

        def translate_path(self, path: str) -> str:
            """The pages of the repair tasks are in a folder of their own: ``pages`` is frozen."""
            found = Path(super().translate_path(path))
            return str(found if found.exists() else ROOT / "repair" / found.name)

        def end_headers(self) -> None:
            self.send_header("Cache-Control", "no-store")  # a stored page is not asked for again
            super().end_headers()

        def log_message(self, *args) -> None:
            pass

    pages = partial(Pages, directory=str(ROOT / "pages"))
    threading.Thread(target=ThreadingHTTPServer(("127.0.0.1", port), pages).serve_forever,
                     daemon=True).start()
    return seen
