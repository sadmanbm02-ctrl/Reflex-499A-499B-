"""Print the plan the configured model makes for a request (nothing is executed).

    python scripts/show_plan.py qwen3:8b "Copy my IP address to the clipboard"
"""

import sys
import tempfile
from pathlib import Path

from reflex.app import build_reflex
from reflex.config import Config
from reflex.perception.state import collect_state

model, request = sys.argv[1], " ".join(sys.argv[2:])
config = Config()
config.llm.provider, config.llm.ollama_model = "ollama", model
agent = build_reflex(config, sandbox=Path(tempfile.mkdtemp(prefix="reflex-plan-")))
agent.warm_up()
out = agent.planner.plan(request, collect_state(agent.ctx))
print(out.error or out.response.text)
agent.close()
