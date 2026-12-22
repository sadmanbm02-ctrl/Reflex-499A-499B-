# 499B resume file (read this first after a /compact)

Last updated 22 December 2026.

## Done
* Commit `788cb04`: `web.read`, `web.download`, `data.fetch/info/split/train/predict`
  (worker process `reflex/ml/worker.py`), `ai.ask`, cancel/progress/time limit
  (`RunContext.cancelled/progress/ask`), Shield rules for the new write paths, `[ml]` extra,
  `tests/test_web_data.py`. All tests and ruff pass on Windows / Python 3.12.

## Measured (Qwen3 8B, sandbox)
* 41 tools: about 4k prompt tokens per call (num_ctx 8192); plan validity 40/40 and 14/14,
  median 862 ms (`docs/499B/results/`). It has no web/data requests yet.
* Real model: iris fetch, split, train in one call (after a description fix); wine in one
  call (act 3.3 s, plan 1.6 s). CSV-URL download and OpenML not yet tried with the model.
* Commit `14eafe8` plus one after it: half-written outputs are removed on Stop/failure,
  `--json` confirm text goes to stderr, scores on training rows are labelled "training".

## Next, in this order (advisor review, 22 December)
A. Finish the slice:
   1. Tests for Stop mid-download and mid-training (worker gone, no partial file).
   2. Count `ai.ask` model calls and tokens in the episode (now missing: an R0 replay with
      `ai.ask` would report 0 calls).
   3. Test R0 replay with a changed ratio, model and dataset; inspect the stored skill
      (old values must not be reused; "target" must not become a slot in `$s1.target`).
   4. Run a CSV URL and an OpenML name through Qwen.
   5. Write about 8 new web/data requests and score them before touching the prompt again
      (include a named target and a fetch that is not step s1).
   6. Cap tool outputs passed to `planner.repair` (web.read can overflow num_ctx).
   7. Time the pandas/sklearn import per `data.*` step; if it dominates, keep one worker.
B. GUI: Tkinter (stdlib) over `build_reflex`, one long-lived process, `reflex gui`.
   Only the main thread touches Tk (queue + `after()`); Stop or closing the window answers a
   pending confirmation "no"; `handle()` resets the kill switch, so an early Stop must not be
   lost; Ubuntu needs `python3-tk` (SETUP and `reflex doctor`). Timing panel.
C. R2: Windows `uiautomation` (per-thread CoInitialize), then Linux AT-SPI actions/editable
   text (26.04 is Wayland only, no screen coordinates). Give UI actions their own small prompt
   and grammar so the planner catalogue stays about this size.
D. R3 + B1, then Tool Forge. The compiler must not save coordinates or element ids.
E. DeskBench: freeze the 35 test tasks before final runs.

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
