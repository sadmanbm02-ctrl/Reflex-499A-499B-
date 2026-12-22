"""
Find a control on screen with a local vision model - rung R3 ("See"), the last resort.

Point mode (the proposal's numbered marks need candidate boxes, and R3 runs when there are
none): the model gives a position, then is asked again inside a zoomed crop; both must agree
(docs/499B/results/vision-grounding.md). Screenshots stay in memory and go only to Ollama on
this machine.
"""

from __future__ import annotations

import base64
import json
import urllib.request
from collections.abc import Callable
from urllib.parse import urlsplit

from reflex.adapters.base import NotSupported

PROMPT = ('Find the "{target}" in this screenshot. If it is not there, set found to false. '
          "Otherwise give the x and y of its centre.")
SCHEMA = {"type": "object", "required": ["found", "x", "y"], "properties": {
    "found": {"type": "boolean"}, "x": {"type": "integer"}, "y": {"type": "integer"}}}
Ask = Callable[[bytes, str], dict]


def ollama_asker(host: str, model: str, timeout: float = 60.0) -> Ask:
    """One vision call to a local Ollama. A remote host is refused: it would get the screen."""
    if urlsplit(host).hostname not in ("127.0.0.1", "localhost", "::1"):
        raise NotSupported("Looking at the screen only works with a model on this computer.")

    def ask(png: bytes, prompt: str) -> dict:
        body = {"model": model, "stream": False, "think": False, "format": SCHEMA,
                "keep_alive": "30m", "options": {"temperature": 0, "num_ctx": 4096},
                "messages": [{"role": "user", "content": prompt,
                              "images": [base64.b64encode(png).decode()]}]}
        request = urllib.request.Request(f"{host.rstrip('/')}/api/chat", json.dumps(body).encode(),
                                         {"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(request, timeout=timeout) as reply:
                return json.loads(json.load(reply)["message"]["content"])
        except (OSError, ValueError, KeyError) as exc:
            raise NotSupported(f"The vision model did not answer. Is '{model}' installed? "
                               f"(ollama pull {model})") from exc

    return ask


def _png(rgb: bytes, width: int, box: tuple[int, int, int, int], scale: int = 1) -> bytes:
    """PNG of ``box`` (left, top, width, height) cut from RGB pixels, enlarged ``scale`` times."""
    import mss.tools

    left, top, w, h = box
    out = bytearray()
    for row in range(top, top + h):
        line = rgb[(row * width + left) * 3:(row * width + left + w) * 3]
        if scale > 1:
            line = b"".join(line[i:i + 3] * scale for i in range(0, len(line), 3))
        out += line * scale
    return mss.tools.to_png(bytes(out), (w * scale, h * scale))


def locate(rgb: bytes, size: tuple[int, int], target: str, ask: Ask) -> tuple[int, int] | None:
    """Pixel position of ``target`` in the picture, or None when the two looks do not agree."""
    width, height = size
    prompt = PROMPT.format(target=target)

    def look(png: bytes, w: int, h: int) -> tuple[int, int] | None:
        got = ask(png, prompt)
        if not (got.get("found") and 0 <= got.get("x", -1) <= 1000
                and 0 <= got.get("y", -1) <= 1000):
            return None
        return min(got["x"] * w // 1000, w - 1), min(got["y"] * h // 1000, h - 1)

    first = look(_png(rgb, width, (0, 0, width, height)), width, height)
    if first is None:
        return None
    w, h = min(480, width), min(300, height)
    left = max(0, min(first[0] - w // 2, width - w))
    top = max(0, min(first[1] - h // 2, height - h))
    second = look(_png(rgb, width, (left, top, w, h), scale=2), w, h)
    if second is None:
        return None
    x, y = second[0] + left, second[1] + top
    if abs(x - first[0]) >= 30 or abs(y - first[1]) >= 20:
        return None
    return x, y
