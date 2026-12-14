"""
Model access. Reflex plans with a local open-weight model (Qwen3 through Ollama).

    client.py          model client: ollama (local, default), openai_compat (local servers),
                       offline (rule planner), anthropic (optional, comparison only)
    grammar.py         our own compiler from the tool catalogue to an output grammar
    offline.py         rule-based planner used when no model is configured
    prompts/planner.md system prompt for rung R1 (with worked examples)
    prompts/react.md   system prompt for the B2 baseline
"""
