"""Print every model reply of the B2 baseline for one request (sandbox, nothing real is touched).

    python scripts/show_b2.py qwen3:8b "Move all PDF files from Downloads to the Desktop"
"""

import sys
import tempfile
from pathlib import Path

from bench.setup import apply_setup  # noqa: E402
from reflex.app import build_reflex
from reflex.baselines.tool_react import ToolReActAgent
from reflex.config import Config
from reflex.llm.client import LLMClient

model, request = sys.argv[1], " ".join(sys.argv[2:])
config = Config()
config.llm.provider, config.llm.ollama_model = "ollama", model
agent = build_reflex(config, sandbox=Path(tempfile.mkdtemp(prefix="reflex-b2-")))
apply_setup(agent.ctx.home, agent.ctx.adapter,
            {"files": [f"Downloads/{n}.pdf" for n in "abc"] + ["Downloads/x.txt"]})
b2 = ToolReActAgent(agent)
b2.warm_up()
original = LLMClient.complete


def spy(self, *args, **kwargs):
    resp = original(self, *args, **kwargs)
    print("MODEL:", " ".join(resp.text.split()))
    return resp


LLMClient.complete = spy
result = b2.handle(request)
print(result.status, result.message)
agent.close()
