"""The sentences of docs/499B/DEMO.md for a room without internet, once, in a new practice folder."""
import tempfile, time
from pathlib import Path
from reflex import __version__
from reflex.app import build_reflex
from reflex.cli.demo import seed_sandbox
from reflex.config import load_config

with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
    root = Path(t, "demo")
    seed_sandbox(root / "home")
    c = load_config()
    c.data_dir = root / ".reflex"
    asked = []
    a = build_reflex(c, sandbox=root, confirm=lambda step, decision: asked.append(step.tool) or True)
    print("Reflex", __version__, "model", c.llm.ollama_model)
    for name in ("iris", "wine"):
        asked.clear()
        time.sleep(2)
        r = a.handle(f"download the {name} dataset, split it into train, validation and test sets and train a random forest on it")
        print(f"{r.rung} {r.status} {r.total_ms:.0f} ms {r.model_calls} calls asked {asked} | {name}")
        rows = {p.name: sum(1 for _ in p.open(encoding="utf-8")) - 1 for p in sorted(root.rglob("*.csv")) if name in str(p)}
        print("  ", "CHECKED" if len(rows) >= 4 else "WRONG", rows)
    a.close()
