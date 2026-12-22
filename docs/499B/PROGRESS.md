# 499B resume file (read this first after a /compact)

Last updated 22 December 2026.

## Done
* Commit `788cb04`: `web.read`, `web.download`, `data.fetch/info/split/train/predict`
  (worker process `reflex/ml/worker.py`), `ai.ask`, cancel/progress/time limit
  (`RunContext.cancelled/progress/ask`), Shield rules for the new write paths, `[ml]` extra,
  `tests/test_web_data.py`. All tests and ruff pass on Windows / Python 3.12.

## Next, in this order (advisor's plan)
1. Real-model end-to-end run (download CSV, split, train); record prompt tokens and R1
   latency; add a dataset example to `reflex/llm/prompts/planner.md`; rerun
   `python -m bench.plan_validity`; then call the advisor with the numbers.
2. GUI: Tkinter (stdlib) over `build_reflex` in one long-lived process; worker thread;
   confirmations passed to the UI thread; Stop button (`killswitch.trigger`); progress via
   `router.on_event`; timing panel. Entry point `reflex gui`. Lazy imports.
3. R2: Windows `uiautomation` (per-thread CoInitialize, see the volume fix), then Linux
   AT-SPI actions/editable text (no screen coordinates; 26.04 is Wayland only).
4. R3 + B1, then Tool Forge. Compiler must not save R2/R3 coordinates or element ids.
5. DeskBench: freeze 35 test tasks before final runs.

## Facts checked on 22 December 2026
* Laptop: Windows 11 build 26300, Python 3.15.2 and 3.12.10 (venv is 3.12), RTX 5070 Ti
  12 GB, Ollama 0.40.25 with qwen3:8b and qwen3:4b, WSL Ubuntu-24.04, 171 GB free.
* Latest: Ubuntu 26.04 LTS (GNOME 50, Wayland only); PySide6 6.12.1, uiautomation 2.0.29,
  mss 10.2.0, playwright 1.66.1, scikit-learn 1.10.0 and pandas 3.1.2 (both installed).
* Vision candidates on Ollama (unverified blog-free listing): nemotron-3.5-bolt:e4b
  (7.9 GB), mimo-v2.6:9b (6.6 GB), lfm3-vl:2b (2.2 GB). Test which fits beside qwen3:8b.

## Needs the user
* One batch approval for large downloads: vision model(s), Ubuntu 26.04 ISO or WSL image,
  Playwright Chromium, LibreOffice if missing.
* Push branches `499b` and `cse499a-final` with GitHub Desktop when ready.

## Rules
* Keep context under 60%: check with `mcp__ccd_session_mgmt__get_usage`, update this file,
  then ask the user to type `/compact`. Do not rely on autocompact.
* Ponytail lite; commit on `499b` after each slice; never commit keys or `.env`.
* No subagents for building unless the user asks (web-fetch for pages is fine).
