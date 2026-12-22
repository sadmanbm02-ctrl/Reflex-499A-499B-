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
   **Second Opus review: items 2-4 and 6 fixed 22 December; item 1 only partly** (tests, ruff, Linux
   window test pass):
   1. A toggle click carries the wanted state (`on`); it is pressed only if it differs and checked
      against that state. `ui_toggled` is gone. `ui.md` needed care: rewording it made Qwen press
      Italic for "bold" (9/16 on a saved Word window); the shipped wording scores 16/16.
   2. Undo raises when the app does not follow and says "Could not undo all of ...".
   3. Linux skips the question only for list/tree/tab items whose parent can select them.
   4. Two-word app names match as a phrase; "line" alone no longer picks the LINE app. Not tried
      on a real Linux app with such a name (Writer text may be in unmapped `paragraph` nodes).
   6. A window closing while being read is a clean failure; so is a "document" with no text.
   Live Word checks: line 1 bold, repeat from line 2 keeps it, "not bold" and undo work; a
   no-model select-then-bold loop was right 6/6. **Unexplained:** one run bolded line 2 although
   line 1 had been selected (maybe someone clicked in Word; not reproduced). Qwen still sometimes
   adds a stray click on real Word ("Page 1 content" asked first; once it pressed Italic on line 1,
   which is a safe toggle and did not ask).
   **Word online (Chrome, user's account, new blank "Document 8"):** UIA lists the ribbon, but the
   editor gives no selection through TextPattern, so formatting fails closed; document unchanged.
   Web pages belong to D (Playwright).
   **Left, do first, in this order (third advisor review). Item 1 is REOPENED and blocks D:**
   * 1a. Word's Bold button can be stale after a selection change (`repeat.py` run 1: line 2 plain,
     button still read on after 0.5 s; `act` waits 0.15 s and trusts it). For Bold/Italic/Underline
     on Windows read before/after from the selected range (FontWeight, IsItalic, UnderlineStyle;
     mixed = differs), keep the button reading for other toggles. Check that line 1 already bold
     then means no press.
   * 1b. In code, not prompt: a toggle whose name is not in the request is not `safe`, so it asks
     ("unbold" still matches Bold). Stops a stray Italic reported as done.
   * 1c. Better live test: 10+ rounds alternating on true/false, cursor to line 2 before each, no
     added sleeps, check weight and italic on both lines; ask the user not to touch Word. The
     "6/6" above was one press and five no-ops. The 16/16 score covers first-round prompts on one
     saved window only; live Word still pressed Italic for "bold" twice with the shipped wording.
   Then item 5 (try widening `planner.md` rule 4 to changing/selecting something in an open
   window; rerun base + web after every wording change):
   5. R1-to-R2 routing is weak: Qwen did not escalate "open document", "Select the file beta",
      "... in Chrome" (planned apps.open chrome) or "... of the open document" with a web page in
      front (planned files.open); all asked first. Add 5-6 must-escalate requests to
      `plan_validity` EXTRA (empty expected set = must escalate; dev tasks are not scored), 1-2
      examples in `planner.md` unlike `inapp-01`, rerun base + web. Drop `requires: R2` from
      `inapp-01` only if Qwen passes it.
   Then: R2 in `docs/CLI.md` (say: desktop apps, not web pages), Linux window test in CI if
   possible, then D.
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
