"""Where does the time of one local planning call go? (constrained vs plain JSON)

    python scripts/probe_ollama.py qwen3:4b
"""

import json
import sys
import time
import urllib.request

import reflex.tools  # noqa: F401
from reflex.config import LLMConfig
from reflex.core.planner import Planner
from reflex.llm.client import LLMClient

model = sys.argv[1] if len(sys.argv) > 1 else "qwen3:8b"
client = LLMClient(LLMConfig(provider="ollama", ollama_model=model))
planner = Planner(client, "windows")
planner.warm_up()
user = ('Request: "Set the volume to 30% and turn on dark mode"\n\n'
        "Current state (structured summary):\n{}")
for constrain in (True, False, True, False):
    client.config.ollama_constrain = constrain
    body = client.ollama_request(planner.system_prompt(), user, planner._schema)
    t0 = time.perf_counter()
    req = urllib.request.Request("http://127.0.0.1:11434/api/chat", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    d = json.loads(urllib.request.urlopen(req).read())
    ms = {k: round(d[k] / 1e6) for k in ("total_duration", "load_duration",
                                          "prompt_eval_duration", "eval_duration")}
    print(f"constrained={constrain!s:<5} wall {round((time.perf_counter() - t0) * 1000)} ms  "
          f"{ms}  tokens {d['eval_count']}")

