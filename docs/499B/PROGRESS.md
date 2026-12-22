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

## Slice A finished (22 December)
* Stop mid-training tested; `ai.ask` calls now counted (also on R0 replay).
* Safety fix: a learned skill with fixed arguments replays only on a template match (similarity
  would have replayed "80/10/10" for "70/15/15", score 0.89). Built-ins unchanged.
* One warm data worker is reused; Stop waits for it to exit (a venv launcher race on Windows
  left a half split). fetch + split + train act time 1.6 s (was 3.3 s cold).
* `plan_validity --set web`: Qwen3 8B 8/8 (tools and key arguments), base set still 40/40 and
  14/14. Extra steps are not penalised: the report.pdf plan also opens the file, the clustering
  plan opens the CSV and writes a summary file (overwrite, so the Shield asks).
* Real runs: GitHub CSV (penguins: test accuracy 0.971) and OpenML `titanic`, one call each.

## Next, in this order (advisor review, 22 December)
B. GUI: **done 22 December** (`reflex/gui.py`, `reflex gui`, `tests/test_gui.py`), then
   reviewed by the Opus advisor and fixed: approval wait is now `confirm_wait`, outside
   `total_ms`, `act` and skill medians; the hotkey and Stop close a pending question; the window
   loop survives an error. Full suite exit 0 on Windows.
B2. **done 22 December**: demo 14/14 and benchmarks rerun (same success and calls, in
   `docs/499B/results`); `reflex demo --dir` no longer deletes a real folder; all tests pass on
   WSL Ubuntu 24.04 (window test too; WSL's default user is root, apt installs need no
   password); window vs command line in `results/gui-latency.md`; CI runs tests under xvfb.
C. R2: **Windows slice done 22 December** (`4ea8938`): `perception/a11y_windows.py`
   (comtypes), hidden `ui.*` tools (`tools/ui.py`), `ui.md` + `ui_schema`, `Router._run_r2`
   (max 4 rounds), sandbox simulated editor, `tests/test_ui.py`; full suite exit 0. Real run:
   Word + Qwen3 8B bolded line 1 only (weight 700 / 400), 2 model calls, 2.2 s.
   Speculative a11y thread removed (put back under D if it pays). `ui.click` asks when the
   control name is risky or missing; `ui.set_text` always asks; terminals and Reflex's own
   window are never targets; password fields are skipped.
   **Windows side of C finished 22 December** (`5d42937`, Opus review): `ui.click` asks unless the
   control is toggle/selectable; a repeated toggle is skipped; undo is newest-first, reselects the
   line and refuses if already undone; app text stays in the data block; same app across rounds;
   `pick_window` is pure (reuse it on Linux). Checked live: Word (CLI and `reflex gui`), undo
   after moving the cursor, File Explorer select (done) and "New" button (asked, declined).
   Planner checks rerun 40/40, 14/14, 8/8; `results/r2-latency.md`.
   Known limits (put in docs): "Select X in File Explorer" is planned as open X (asks first);
   Qwen takes 2 R2 rounds on real Word; in the sandbox Qwen plans "open document" as
   `files.open`, so `inapp-01` only passes with the offline planner (label it plumbing, B2 has no
   ui tools); "open X then click Y" is not supported; risky-word list is English.
   **Linux side done 22 December** (`48c4c67`): `perception/a11y_linux.py` (gi Atspi),
   `perception/pick.py` shared, test `test_linux_bold_and_undo_in_a_real_window` PASSED in WSL:
   `REFLEX_REAL_DESKTOP=1 dbus-run-session -- xvfb-run -a pytest tests/test_real_adapter.py
   -k linux_bold` (venv ~/reflex-499b/venv now has system site packages; copy reflex/ tests/
   bench/ into ~/reflex-499b/src first; installed gir1.2-gtk-3.0). Full Linux suite passed.
   Not tried on Linux: a real GNOME desktop, GTK4 apps, set_text, list selection, Ubuntu 26.04.
   `Atspi.Action.get_action_name` warns as deprecated; `get_name` does not exist in 2.52.
   **Left from C - second Opus review, do these first, in order. Items 1-3 block D.**
   1. Toggle can go the wrong way and still say done: Bold state is read before `select_line`, and
      `checked` only means "it changed". Model gives the wanted state
      (`{"do":"click","element":"e7","on":true}`); `act()` re-reads after the selection (short
      settle), presses only if different, checks `after == wanted`; replaces the `ui_toggled` skip.
      Update `ui_schema`, `ui.md`, offline planner, sandbox. Live check: bold line 1, `move.py`
      (cursor to line 2), send the same request again; line 1 must stay bold.
   2. `_undo` ignores `ui_act`'s result: raise on `checked is False` (reselect and click).
   3. Linux `safe` is fail-open: any SELECTABLE (maybe GTK menu items too) skips confirmation and
      may go to `do_action`, or only highlight and report done. One predicate for both places:
      list/tree/tab item whose parent has Selection; all else asks and uses `do_action`.
   4. Multi-word app names never match ("text editor", "libreoffice writer"): match the phrase,
      add a test; try one real app in WSL (Writer text may be in `paragraph` children, unmapped).
   5. R1-to-R2 routing is weak: Qwen did not escalate "open document" (4 sandbox runs) or "Select
      the file beta". Add 5-6 must-escalate requests to `plan_validity` EXTRA (dev tasks are not
      scored), 1-2 examples in `planner.md` unlike `inapp-01`, rerun base + web. Drop `requires:
      R2` only if Qwen passes it.
   6. `_run_r2` misses COMError / GLib.Error when a window closes mid-read: convert to
      `NotSupported` in both `get_tree`s.
   Then: R2 in `docs/CLI.md`, Linux window test in CI if possible, then D. The `pick.py` move has
   not been tried on real Windows apps (item 1's live check covers it).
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
* Push branches `499B` and `cse499a-final` with GitHub Desktop when ready.

## Rules
* Keep context under 60%: check with `mcp__ccd_session_mgmt__get_usage`, update this file,
  then ask the user to type `/compact`. Do not rely on autocompact.
* Ponytail lite; commit on `499B` after each slice; never commit keys or `.env`.
* No subagents for building unless the user asks (web-fetch for pages is fine).
