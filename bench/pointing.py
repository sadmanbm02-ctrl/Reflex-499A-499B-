"""
Can a vision model point at things on the test desktop? This decides the model of B1.

    python -m bench.pointing qwen3.5:9b lfm3-vl:2b

Asks the model, with the prompt and the reply form of B1, to click on 56 things in seven pictures of
the test desktop (``bench/screens``). Each model gives the place in two ways: 0-1000 across the
picture, and in pixels. Results: docs/499B/results/pointing.md
"""

import json
import sys
import time
from pathlib import Path

import yaml

from reflex.baselines.vision_react import SCHEMA
from reflex.config import load_config
from reflex.core.planner import first_json_object
from reflex.llm.client import LLMClient, LLMError

ROOT = Path(__file__).resolve().parent
SCREENS, SIZE = ROOT / "screens", (1280, 800)
PROMPT = (ROOT.parent / "reflex" / "llm" / "prompts" / "vision_react.md").read_text("utf-8")
SCALE = "x and y go from 0 to 1000 across the whole screenshot."
assert SCALE in PROMPT


def ask(llm: LLMClient, png: bytes, target: str, pixels: bool) -> tuple[int, int] | None:
    system, schema = PROMPT.replace("{os}", "Linux"), SCHEMA
    if pixels:
        system = system.replace(SCALE, "x and y are pixels of the screenshot, which is 1280 wide "
                                       "and 800 high.")
        schema = json.loads(json.dumps(schema).replace("1000", "1280"))
    user = (f"Request: {json.dumps(f'Click on {target}.')}\n\nActions taken so far:\nnone\n\n"
            "The screen now:")
    reply = first_json_object(llm.complete(system, user, schema=schema, image=png).text)
    if "x" not in reply:
        return None
    return (reply["x"], reply["y"]) if pixels else (reply["x"] * SIZE[0] // 1000,
                                                    reply["y"] * SIZE[1] // 1000)


def main(models: list[str]) -> None:
    targets = [(picture, name, box) for picture, places in yaml.safe_load(
        (SCREENS / "targets.yaml").read_text("utf-8")).items() for name, box in places.items()]
    for model in models:
        config = load_config(None).llm
        config.provider, config.ollama_model = "ollama", model
        llm = LLMClient(config)
        llm.warm_up(PROMPT, SCHEMA)
        for pixels in (False, True):
            times, missed = [], []
            for picture, name, (x, y, w, h) in targets:
                start = time.perf_counter()
                try:
                    point = ask(llm, (SCREENS / picture).read_bytes(), name, pixels)
                except (LLMError, ValueError) as exc:
                    point = exc
                times.append(time.perf_counter() - start)
                if not (isinstance(point, tuple)
                        and x <= point[0] < x + w and y <= point[1] < y + h):
                    missed.append(f"{picture[:-4]}: {name} at {x + w // 2},{y + h // 2}, "
                                  f"model {point}")
            print(f"{model}, {'pixels' if pixels else '0-1000'}: {len(times) - len(missed)} of "
                  f"{len(times)} right, median {sorted(times)[len(times) // 2]:.2f} s")
            print("  missed " + "\n  missed ".join(missed), flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
