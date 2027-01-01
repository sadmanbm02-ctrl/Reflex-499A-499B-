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
import re
import time
from collections.abc import Callable
from urllib.parse import urlsplit

from reflex.adapters.base import NotSupported
from reflex.core.context import Cancelled
from reflex.llm.client import local_urlopen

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
        import urllib.request

        request = urllib.request.Request(f"{host.rstrip('/')}/api/chat", json.dumps(body).encode(),
                                         {"Content-Type": "application/json"})
        try:
            with local_urlopen(request, timeout) as reply:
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
    if not _near((x, y), first):
        return None
    return x, y


def _near(a: tuple[int, int], b: tuple[int, int]) -> bool:
    return abs(a[0] - b[0]) < 30 and abs(a[1] - b[1]) < 20


# "click Export in Paint" -> "Export". The name comes from the user's words, never from a model.
_VERB = r"(?:please\s+)?(?P<verb>click|press|tap|push|hit)(?:\s+on)?\s+(?:the\s+)?"
_KIND = r"(?P<kind>button|icon|link|tab|checkbox|menu item)"
# "on" starts a place only before the/this/my, so "Turn on notifications" stays whole
_PLACE = r"\s+(?:in|inside|on(?=\s+(?:the|this|my)\s))(?=\s)"  # "in in" matches twice
_QUOTED = r"\"[^\"]+\"|(?<!\w)'[^']+'(?!\w)"
_KEYS = (r"(?:enter|return|escape|esc|tab|space(?:bar)?|backspace|delete|f\d\d?|"
         r"(?:ctrl|control|alt|shift|win|cmd)\b.*)")


def click_target(request: str) -> tuple[str, str] | None:
    """(name, kind) when the request is one click on one named control, else None."""
    if re.search(r"\b(?:and|then)\b|[,;]", re.sub(_QUOTED, "", request), re.IGNORECASE):
        return None  # several steps: R3 does one click
    text = request.strip().rstrip(".!")

    def match(pattern: str, against: str):
        return re.fullmatch(_VERB + pattern, against, re.IGNORECASE)

    if found := match(rf"(?P<name>{_QUOTED})(?:\s+{_KIND})?(?:{_PLACE}.+)?", text):
        return found["name"][1:-1].strip(), (found["kind"] or "button").lower()
    # "Zoom in button": with the kind said, the name is everything before it
    if found := match(rf"(?P<name>.+?)\s+{_KIND}(?:{_PLACE}.+)?", text):
        return found["name"], found["kind"].lower()
    places = list(re.finditer(_PLACE, text, re.IGNORECASE))
    found = match(r"(?P<name>.+)", text[:places[-1].start()] if places else text)
    if not found or (found["verb"].lower() != "click"
                     and re.fullmatch(_KEYS, found["name"], re.IGNORECASE)):
        return None  # "press Enter" is a key, not something on the screen
    return found["name"], "button"


HOLD_S = 1.2  # long enough to see where the pointer went


def _look(desk, handle: int, target: str, ask: Ask) -> tuple[tuple, tuple[int, int] | None]:
    """The window's rectangle, and where the target is on the screen."""
    rect = desk.rect(handle)
    rgb, size = desk.grab(rect)
    point = locate(rgb, size, target, ask)
    return rect, point and (rect[0] + point[0], rect[1] + point[1])


def _front(desk, handle: int, title: str) -> None:
    if not desk.activate(handle):
        raise NotSupported(f"I could not bring '{title}' to the front. Click on it once and ask "
                           "again.")


def find(desk, request: str, handle, target: str, ask: Ask,
         cancelled: Callable[[], bool]) -> dict:
    """Look for ``target``, show it with the pointer, then give the previous window back.

    ``point`` is None when the model did not find it.
    """
    with desk.physical():
        handle, title = desk.window(request, handle)
        before = desk.foreground()
        try:
            _front(desk, handle, title)
            rect, point = _look(desk, handle, target, ask)
            if point and not cancelled():
                desk.move(*point)
                time.sleep(HOLD_S)
        finally:
            if before and before != handle:  # or the question stays hidden behind the window
                desk.activate(before)
    return {"handle": handle, "title": title, "target": target, "rect": rect, "point": point}


def click(desk, found: dict, ask: Ask, cancelled: Callable[[], bool]) -> None:
    """Check everything again after the yes, then click the approved spot. Never guesses."""
    x, y = found["point"]
    with desk.physical():
        _front(desk, found["handle"], found["title"])
        desk.move(x, y)
        time.sleep(0.3)
        if desk.rect(found["handle"]) != found["rect"]:
            raise NotSupported("The window moved or changed size while I was waiting, so I did "
                               "not click.")
        _rect, again = _look(desk, found["handle"], found["target"], ask)
        if again is None or not _near(again, (x, y)):
            raise NotSupported("It is no longer where it was, so I did not click.")
        if cancelled():
            raise Cancelled
        desk.move(x, y)  # the user may have moved the mouse while the model was looking
        if desk.position() != (x, y):
            raise NotSupported("The pointer did not go where I sent it, so I did not click.")
        if not desk.on_top(found["handle"], x, y):
            raise NotSupported("Another window is over that spot, so I did not click.")
        desk.click()
