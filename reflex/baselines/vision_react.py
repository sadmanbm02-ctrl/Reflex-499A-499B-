"""
B1 Vision-ReAct baseline (proposal Section 6.2).

"Screenshot, then the strong multimodal model chooses one mouse or keyboard action, repeated.
The common screenshot-first loop." Hypothesis H1 compares Reflex with this agent.

It has no tools, no plan and no Safety Shield: it sees the screen and moves the mouse. So it
runs only in an account made for the benchmark (``require_test_account``), never on a desktop
somebody uses.
"""

from __future__ import annotations

import base64
import copy
import getpass
import json
import random
import sys
import time
from functools import cache
from pathlib import Path
from typing import Any

from reflex.core.context import Cancelled
from reflex.core.planner import first_json_object
from reflex.core.router import Router, StageTimer
from reflex.core.schemas import EpisodeResult
from reflex.llm.client import LLMClient, LLMError

ACCOUNT, MARKER = "bench", ".reflex-bench"
AXIS = {"type": "integer", "minimum": 0, "maximum": 1000}
TEXT = {"type": "string"}


def _form(action: str, **fields: dict) -> dict:
    return {"type": "object", "required": ["thought", "action", *fields],
            "additionalProperties": False,
            "properties": {"thought": TEXT, "action": {"const": action}, **fields}}


SCHEMA = {"anyOf": [
    *(_form(a, x=AXIS, y=AXIS) for a in ("click", "double_click", "right_click")),
    _form("drag", x=AXIS, y=AXIS, x2=AXIS, y2=AXIS),
    _form("scroll", x=AXIS, y=AXIS, direction={"enum": ["up", "down"]}),
    _form("type", text=TEXT), _form("key", key=TEXT), _form("wait"),
    _form("done", answer=TEXT), _form("fail", answer=TEXT)]}


def require_test_account(home: Path | None = None) -> None:
    """Stop unless this is the benchmark's own account, set up with ``bench.machine --init``."""
    home = home or Path.home()
    if getpass.getuser() != ACCOUNT or home.name != ACCOUNT or not (home / MARKER).is_file():
        raise PermissionError(f"This runs only in the test account '{ACCOUNT}' made for the "
                              "benchmark, never on a desktop somebody uses.")


class StepsClient(LLMClient):
    """The model client of B1. Like OSWorld's own screenshot agent it sends the last three steps
    again, each with its picture and the whole reply, and samples (temperature 1, top-p 0.9)."""

    past: list[dict] = []
    seed = 0

    def ollama_request(self, system: str, user: str, schema: dict | None = None) -> dict:
        body = super().ollama_request(system, user, schema)
        body["messages"][1:1] = self.past
        self.seed += 1  # one seed for all calls would make the runs near copies of each other
        body["options"] |= {"temperature": 1.0, "top_p": 0.9, "seed": self.seed}
        return body


class VisionReActAgent:
    """One screenshot, one model call, one mouse or keyboard action, until the model says done."""

    def __init__(self, agent: Router, model: str, max_steps: int = 25, max_s: float = 300.0):
        require_test_account()
        self.agent, self.ctx = agent, agent.ctx
        config = copy.deepcopy(agent.llm.config)
        config.ollama_model = model
        self.llm = StepsClient(config)
        self.llm.cancelled = lambda: agent.killswitch.triggered
        self.max_steps, self.max_s = max_steps, max_s
        self.desk = agent.ctx.adapter.screen()
        prompt = Path(__file__).parent.parent / "llm" / "prompts" / "vision_react.md"
        self.system = prompt.read_text(encoding="utf-8").replace("{os}", agent.ctx.os_name)

    def warm_up(self) -> dict:
        """Load the model and pre-read the prompt, as the other agents do."""
        try:
            return self.llm.warm_up(self.system)
        except (LLMError, OSError, ValueError) as exc:
            return {"error": str(exc)}

    def handle(self, request: str) -> EpisodeResult:
        start = time.perf_counter()
        self.agent.killswitch.reset()
        episode_id = self.agent.episodes.start(request, self.ctx.os_name)
        timer = StageTimer()
        taken: list[str] = []
        calls = tin = tout = 0
        status, message = "failed", "step limit reached"
        before = None
        self.llm.past, self.llm.seed = [], random.randrange(2**30)
        seed = self.llm.seed
        while calls < self.max_steps:
            if self.agent.killswitch.triggered:
                status, message = "stopped", "stopped by the user"
                break
            if time.perf_counter() - start > self.max_s:
                message = "time limit reached"
                break
            with timer.stage("settle"):
                png, size = self._settled()
            if png == before:  # it sees one picture only, so it repeated one click 22 times
                taken[-1] += " -> the screen did not change"
            before = png
            user = (f"Request: {json.dumps(request)}\n\nActions taken so far:\n"
                    + ("\n".join(taken) or "none") + "\n\nThe screen now:")
            calls += 1
            try:
                with timer.stage("plan"):
                    resp = self.llm.complete(self.system, user, schema=SCHEMA, image=png)
                reply = first_json_object(resp.text)
            except Cancelled:
                continue  # the loop ends at its first line
            except (LLMError, ValueError) as exc:
                message = f"model error: {exc}"
                break
            tin, tout = tin + resp.tokens_in, tout + resp.tokens_out
            self.llm.past = [*self.llm.past,
                             {"role": "user", "content": f"The screen before action {calls}:",
                              "images": [base64.b64encode(png).decode()]},
                             {"role": "assistant", "content": resp.text}][-6:]
            for name, ms in (("model_load", resp.load_ms), ("prompt_eval", resp.prompt_eval_ms),
                             ("generate", resp.generate_ms)):
                timer.add(name, ms)
            if reply["action"] in ("done", "fail"):
                status = "done" if reply["action"] == "done" else "failed"
                message = reply["answer"]
                break
            shown = {k: v for k, v in reply.items() if k != "thought"}
            line = f"{calls}. {json.dumps(shown)} ({reply['thought']})"
            with timer.stage("act"):
                try:
                    act(self.desk, reply, size)
                except ValueError as exc:  # a key that does not exist
                    line += f" -> not done: {exc}"
            taken.append(line)
        result = EpisodeResult(episode_id=episode_id, request=request, rung="R3",
                               success=status == "done", status=status,
                               message=f"[B1 Vision-ReAct] {message}", model_calls=calls,
                               tokens_in=tin, tokens_out=tout, stage_ms=timer.ms)
        result.total_ms = round((time.perf_counter() - start) * 1000, 2)
        self.agent.episodes.finish(episode_id, result)
        self.taken = [f"seed {seed}", *taken]  # published with the results, to explain failures
        return result

    def _settled(self, longest: float = 2.5) -> tuple[bytes, tuple[int, int]]:
        """The screen as soon as two pictures 0.25 s apart are the same (or after ``longest``)."""
        until, before = time.perf_counter() + longest, None
        while True:
            with self.desk.physical():
                png, size = self.desk.picture()
            if png == before or time.perf_counter() > until:
                return png, size
            before = png
            time.sleep(0.25)


def _key(name: str) -> Any:
    from pynput.keyboard import Key

    name = {"control": "ctrl", "escape": "esc", "return": "enter", "del": "delete",
            "super": "cmd", "win": "cmd", "windows": "cmd", "meta": "cmd", "pageup": "page_up",
            "pagedown": "page_down", "arrowup": "up", "arrowdown": "down", "arrowleft": "left",
            "arrowright": "right"}.get(name, name)
    if len(name) == 1:
        return name
    try:
        return Key[name]
    except KeyError:
        raise ValueError(f"there is no key '{name}'") from None


@cache
def _x11() -> Any:
    """The X display on Linux, nothing on Windows."""
    if sys.platform != "linux":
        return None
    from Xlib.display import Display

    return Display()


def _held(key: Any) -> list:
    """What to hold down for this key. On X11 pynput sends a character as a message of its own,
    which GTK 4 apps do not take ("|" even arrives as ">"). Only a key with a ``vk``, there the
    X11 name of the key, is pressed for real."""
    from pynput.keyboard import Key, KeyCode

    if _x11() is None or not isinstance(key, str):
        return [key]
    name = ord(key) if ord(key) < 256 else 0x1000000 + ord(key)
    place = next(iter(_x11().keysym_to_keycodes(name)), None)
    if place is None:  # shortcut: a character that is not on this keyboard stays a message
        return [key]
    return [Key.shift] * (place[1] % 2) + [KeyCode.from_vk(name)]


def act(desk, reply: dict[str, Any], size: tuple[int, int]) -> None:
    """Do one action. x and y go from 0 to 1000 across the picture."""
    from pynput.keyboard import Controller as Keyboard
    from pynput.mouse import Button
    from pynput.mouse import Controller as Mouse

    def point(x: str, y: str) -> tuple[int, int]:
        return tuple(min(reply[k] * n // 1000, n - 1) for k, n in zip((x, y), size, strict=True))

    action = reply["action"]
    if action == "wait":
        time.sleep(1.5)
    elif action in ("type", "key"):
        if action == "type":
            strokes = [[{"\n": "enter", "\t": "tab"}.get(char, char)] for char in reply["text"]]
        else:  # "ctrl++" is ctrl and plus
            strokes = [[n.strip() or "+"
                        for n in reply["key"].lower().replace("++", "+ ").split("+")]]
        keyboard = Keyboard()
        for names in strokes:
            keys = [key for name in names for key in _held(_key(name))]
            for key in keys:
                keyboard.press(key)
            for key in reversed(keys):
                keyboard.release(key)
            time.sleep(0.01)  # some apps lose letters that come all at once
    else:
        with desk.physical():
            mouse = Mouse()
            mouse.position = point("x", "y")
            time.sleep(0.1)
            if action == "drag":
                mouse.press(Button.left)
                time.sleep(0.1)
                mouse.position = point("x2", "y2")
                time.sleep(0.1)
                mouse.release(Button.left)
            elif action == "scroll":
                mouse.scroll(0, 5 if reply["direction"] == "up" else -5)
            else:
                mouse.click(Button.right if action == "right_click" else Button.left,
                            2 if action == "double_click" else 1)
