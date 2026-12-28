"""
UFO2 as an external reference (proposal Section 6.2): Microsoft's desktop agent for Windows,
https://github.com/microsoft/UFO, MIT license. It is not part of this repository. How it was
installed and which settings it got: docs/499B/BENCHMARK.md.

    python -m bench.run --real --provider offline --conditions ufo2 --vision-model qwen3.5-ufo2 ...

Its code is not changed. It runs as a program of its own, and its calls to the model pass through
a relay here, which counts them, takes their time and turns thinking off, as for our agents.
Like B1 it can do anything on the screen, so it runs only in the test account.
"""

from __future__ import annotations

import json
import os
import subprocess
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import psutil

from reflex.baselines.vision_react import require_test_account
from reflex.core.planner import first_json_object
from reflex.core.schemas import EpisodeResult

BASE = Path(os.environ.get("PUBLIC", "."), "reflex-bench")
PYTHON, WORK = BASE / "ufo2/venv/Scripts/python.exe", BASE / "out/ufo2"
OLLAMA, PORT = "http://127.0.0.1:11434", 8125  # the port stands in its config/ufo/agents.yaml


class Relay(ThreadingHTTPServer):
    def __init__(self, port: int = PORT, target: str = OLLAMA):
        super().__init__(("127.0.0.1", port), Handler)
        self.target, self.calls = target, []
        threading.Thread(target=self.serve_forever, daemon=True).start()


class Handler(BaseHTTPRequestHandler):
    server: Relay

    def do_POST(self) -> None:  # noqa: N802 - the name http.server asks for
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if not os.environ.get("UFO2_THINK"):
            body["reasoning_effort"] = "none"
        start = time.perf_counter()
        try:
            with urllib.request.urlopen(urllib.request.Request(
                    self.server.target + self.path, json.dumps(body).encode(),
                    {"Content-Type": "application/json"}), timeout=600) as reply:
                code, answer = reply.status, reply.read()
        except urllib.error.HTTPError as exc:
            code, answer = exc.code, exc.read()
        reply = json.loads(answer)
        usage = reply.get("usage") or {}
        self.server.calls.append({"start": start, "end": time.perf_counter(), "code": code,
                                  "text": reply["choices"][0]["message"]["content"]
                                  if reply.get("choices") else "",
                                  "in": usage.get("prompt_tokens", 0),
                                  "out": usage.get("completion_tokens", 0)})
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(answer)))
        self.end_headers()
        self.wfile.write(answer)

    def log_message(self, *args) -> None:
        pass


def told(reply: str) -> str:
    """What it shows the user at the end. Its log leaves out the comment, where its prompt wants
    the answer to a question."""
    try:
        last = first_json_object(reply)
    except ValueError:
        return reply
    return "\n".join(str(last[k]) for k in ("comment", "result") if last.get(k))


def outcome(log: Path) -> tuple[str, list[str]]:
    """Its status and what it did, from its response.log."""
    status, taken = "failed", []
    for line in log.read_text(encoding="utf-8").splitlines() if log.exists() else []:
        try:
            step = json.loads(line)
        except ValueError:
            continue
        taken.append(json.dumps({k: step.get(k) for k in (
            "agent_type", "status", "subtask", "action", "result") if step.get(k)},
            ensure_ascii=False)[:600])
        if step.get("agent_type") == "HostAgent":
            status = "done" if str(step.get("status")).upper() == "FINISH" else "failed"
    return status, taken


class Ufo2Agent:
    def __init__(self, model: str, max_s: float = 600.0):
        require_test_account()
        self.model, self.max_s, self.taken = model, max_s, []

    def warm_up(self) -> None:
        """Load the model, as for the other agents. The start of UFO2 itself is timed apart."""
        urllib.request.urlopen(urllib.request.Request(
            OLLAMA + "/api/generate", json.dumps({"model": self.model}).encode()), timeout=300)

    def handle(self, request: str) -> EpisodeResult:
        start, name, relay = time.perf_counter(), str(time.time_ns()), Relay()
        env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"} | {"PYTHONUTF8": "1"}
        late = False
        with (WORK / f"{name}.txt").open("wb") as text:
            process = subprocess.Popen(
                [PYTHON, "-m", "ufo", "--task", name, "--request", request], cwd=WORK, env=env,
                stdin=subprocess.PIPE, stdout=text, stderr=subprocess.STDOUT,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            try:
                process.communicate(b"N\n" * 9, self.max_s)  # no, there is no further request
            except subprocess.TimeoutExpired:
                late = True
                for child in psutil.Process(process.pid).children(recursive=True):
                    child.kill()
                process.kill()
        end = time.perf_counter()
        relay.shutdown()
        relay.server_close()
        calls = relay.calls
        status, self.taken = outcome(WORK / "logs" / name / "response.log")
        message = told(calls[-1]["text"]) if calls else "it ended before it asked the model"
        if late:
            status, message = "failed", "time limit reached"
        stages = {"start_up": calls[0]["start"] - start, "last_answer": calls[-1]["end"] - start,
                  "plan": sum(c["end"] - c["start"] for c in calls)} if calls else {}
        return EpisodeResult(
            request=request, rung="R2", success=status == "done", status=status,
            message=f"[UFO2] {message}", total_ms=round((end - start) * 1000, 2),
            stage_ms={k: round(v * 1000, 1) for k, v in stages.items()}, model_calls=len(calls),
            tokens_in=sum(c["in"] for c in calls), tokens_out=sum(c["out"] for c in calls))
