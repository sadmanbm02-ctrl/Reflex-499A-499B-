"""The adapter for UFO2, without UFO2: what counts as its answer, its status, and the relay."""

import json
import threading
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer

from bench.ufo2 import Relay, outcome, told


def test_its_answer_is_the_comment_and_the_result_of_the_last_reply():
    assert told('{"status": "FINISH", "comment": "It is 5 GB.", "result": ""}') == "It is 5 GB."
    assert told("no JSON at all") == "no JSON at all"


def test_only_a_finish_of_the_host_agent_is_done(tmp_path):
    log = tmp_path / "response.log"
    assert outcome(log) == ("failed", [])
    log.write_text('{"agent_type": "HostAgent", "status": "FINISH"}\nhalf a li\n', "utf-8")
    status, taken = outcome(log)
    assert status == "done" and len(taken) == 1
    with log.open("a", encoding="utf-8") as text:
        text.write('{"agent_type": "HostAgent", "status": "ASSIGN"}\n'
                   '{"agent_type": "AppAgent", "status": "FINISH"}\n')
    assert outcome(log)[0] == "failed"


def test_the_relay_counts_the_calls_and_turns_thinking_off(monkeypatch):
    monkeypatch.delenv("UFO2_THINK", raising=False)
    got = []

    class Model(BaseHTTPRequestHandler):
        def do_POST(self):  # noqa: N802
            got.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            answer = json.dumps({"choices": [{"message": {"content": "hi"}}],
                                 "usage": {"prompt_tokens": 7, "completion_tokens": 2}}).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(answer)))
            self.end_headers()
            self.wfile.write(answer)

        def log_message(self, *args):
            pass

    model = HTTPServer(("127.0.0.1", 0), Model)
    threading.Thread(target=model.serve_forever, daemon=True).start()
    relay = Relay(0, f"http://127.0.0.1:{model.server_port}")
    try:
        with urllib.request.urlopen(urllib.request.Request(
                f"http://127.0.0.1:{relay.server_port}/v1/chat/completions",
                b'{"model": "m"}'), timeout=10) as reply:
            assert json.load(reply)["choices"][0]["message"]["content"] == "hi"
    finally:
        for server in (relay, model):
            server.shutdown()
            server.server_close()
    assert got == [{"model": "m", "reasoning_effort": "none"}]
    assert [(c["code"], c["text"], c["in"], c["out"]) for c in relay.calls] == [(200, "hi", 7, 2)]
