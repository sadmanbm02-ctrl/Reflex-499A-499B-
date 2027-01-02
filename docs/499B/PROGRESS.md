# 499B resume file (read this first after a /compact)

Last updated 2 January 2027. **Read the last entries at the end of this file first**; they say what is left. The rest is the log, oldest first.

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
   Known limits (in docs/CLI.md): Qwen takes 2 R2 rounds on real Word; "open X then click Y" is
   not supported; the risky-word list and toggle names are English.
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
   **Third advisor review: items 1 and 5 done 22 December.**
   * Windows reads Bold/Italic/Underline from the selected text, not the ribbon button; a toggle
     the request does not name is asked about (in code). Live Word: 12/12 alternating rounds with
     the cursor moved to line 2 before each and no added sleeps.
   * Planner rule 4 also sends changes in an open window to R2, plus two examples (one is a
     plain information request, which stopped a junk disk-space plan). 46/46 valid, 20/20 extra
     requests (6 new must-escalate ones), web 8/8. `inapp-01` passes with Qwen 3/3, so
     `requires: R2` is gone: offline bench Reflex 15/15, B2 14/15 (B2 has no in-app tools; say so
     wherever the two are compared, or leave that task out of the comparison).
   * R2 is in `docs/CLI.md`; CI has a Linux real-window job (not run yet: nothing is pushed).
   * Follow-up review, done: a partly bold line can be turned off (second press) and undo refuses
     to guess it; 3 near-miss requests do not escalate (49/49, 23/23); executed dev suite with
     Qwen3 8B: Reflex 15/15 cold and warm. Live Word through `agent.handle`: bold, bold again,
     not bold, undo, italic, underline all left the right formatting, line 2 untouched. Underline
     ended "declined": Qwen added "Undo Underline Style", which was asked about and refused.
   * Not checked: partly bold line in live Word (mocked only), "... in Chrome" routing, Linux
     toggle state on a real app (only the GTK test window).
   * Before publishing Reflex vs B2 numbers: exclude `inapp-01` from the paired comparison in
     `analyze.py`.
   **D's R3 is done (below). Next: Tool Forge.**
D. R3 + B1, then Tool Forge. The compiler must not save coordinates or element ids.
E. DeskBench: freeze the 35 test tasks before final runs.

## R3 decisions (22 December, advisor review)
* **Point mode, not numbered marks** (a deviation from the proposal: a canvas app has nothing to
  put marks on). Model `lfm3-vl:2b`, coordinates 0-1000, stays loaded beside qwen3:8b.
  Synthetic page: 11/11 found, 0/8 absent ones reported, 0.27 s. Still to do: the crop check was
  never seen to reject anything, and the page was too easy, so score about 50 targets on real
  windows with UIA rectangles as ground truth; save numbers in `results/`.
* Target phrase comes from the request; the model returns only `{found,x,y}`. Enter only from
  `needs: vision`, an empty tree or a missing control; never after a decline or Shield block.
  Reuse `pick_window` and R2's exclusions. Always ask (no undo, say so); after approval refocus,
  check the window rectangle and re-capture before clicking. Physical pixels (DPI). Never report
  "verified" from changed pixels, never compile R3 into a skill. Images go only to the local
  model, never to disk or the log. Separate vision-model setting.
* Acceptance test: a Tk Canvas window with drawn Export / Export all / Delete that logs the hit.
* Linux: X11 only, clear `NotSupported` on Wayland (26.04 has no Xorg session: document it).
* B1 is not in this slice. Open: where it runs (never loose on the real desktop; Xvfb in WSL
  first; Windows B1 needs the user), and which model (choose on dev tasks, report if it differs
  from Reflex's strongest; recheck mimo's raw points for a per-axis scale).

### R3 done (22 December): commits `0413ec3`, `e629db8`, `0bd103c` on `499B`
* `perception/screen.py` (`locate`, `click_target`, `find`, `click`), `perception/desktop.py`
  (Windows, X11), hidden `screen.click` tool, `Router._run_r3` (from `needs: vision`, from R2 when
  it has done nothing: title-bar-only tree, no control found, or the tree cannot be read),
  `vision_model` setting, `tests/canvas_app.py`, safety tests with a fake desktop.
* Real test `tests/test_real_adapter.py -k drawn_button` passes on Windows 11 (150% scaling, one
  monitor) and Xvfb in WSL. Full suites pass on both; advisor review done and its fixes applied.
* Recipe for the WSL run: WSL's Ollama has no vision model, so start a second one with
  `OLLAMA_HOST=127.0.0.1:11500 OLLAMA_MODELS=<the owner's .ollama/models> ollama serve`,
  load `lfm3-vl:2b` once (the first load takes over 60 s from the Windows disk if not preloaded),
  run with `REFLEX_OLLAMA_HOST=http://127.0.0.1:11500`, copy reflex/ tests/ bench/ into
  `~/reflex-499b/src` first, then kill that server.
* **Open: no person has approved a click yet.** Ask the user to run it once: terminal 1
  `.\.venv\Scripts\python.exe tests\canvas_app.py "$env:TEMP\clicks.txt"`, terminal 2
  `.\.venv\Scripts\python.exe -m reflex run "click Export in the drawing board"`, type y.
  Check: was the 1.2 s pointer pause noticeable, did typing y work, did Export get clicked.
* Limits: X11 window-manager code (`_NET_ACTIVE_WINDOW`, frames) never ran; no real Linux
  desktop; no two monitors. CI runs the fake-desktop tests (installs `mss`), not the real one.

### Tool Forge (22 December): built and committed, not yet run for real
* Commits `4504e9a`, `c40c44b`, `f1ac1c4` plus the schema fix after them.
  `safety/commands.py` (allow-list, run, read old value, restore), `learning/forge_worker.py`
  (separate process), `learning/forge.py` (static allow-list, `Broker`, `trial` with preview,
  draft, save/load/forget, trust), `cli/forge.py` (`reflex forge "..." | --list | --forget`),
  `llm/prompts/forge.md`, `forge_model` setting, `tests/test_forge.py` (68 tests).
  Full suite exit 0 on Windows before the schema fix; forge tests and ruff pass after it.
* Deviations to record in `docs/CHANGES_FROM_PROPOSAL.md`: the model writes only `run()`;
  Reflex builds verify and undo from the commands (a wrong model-written undo would leave the
  computer changed); forged code has no file access, only listed commands; the user is asked
  before the trial (after a preview that changes nothing) and again before keeping the tool.
* Model scores on 9 dev requests (`python -m bench.forge_drafts MODEL`, preview only). With the
  first schema: nemotron 3/9, qwen3:8b 0/9, mimo 0/9 ("cannot do this" every time), mostly
  because of the reply schema. A rerun with the fixed schema was running when this was written:
  rerun it, save the table in `docs/499B/results/forge-drafting.md`, then confirm `forge_model`
  (now `nemotron-3.5-bolt:e4b`). Keep these 9 out of the 8-task forge suite.
  Fixed schema, qwen3:8b: 2 right first try, 3 of 9 within two. Its new failures: argument
  names with hyphens (`text-scaling-factor`), rejected even when the code ignores them (so drop
  unused arguments *before* checking names, in `parse_draft`), and Windows code with syntax
  errors. **nemotron with the fixed schema: 6 of 9 right first try** (keeps `forge_model`;
  the 3 misses are not yet looked at). mimo was still running; output (session scratch, may be cleared):
  `%TEMP%\claude\101f4eba90de2bb2\9c6d9730-eaa9-4c70-babe-ec636f52aaf7\tasks\bv7pu844x.output`
* Read-only check done: all 8 Windows timeout values read back on this laptop (only the
  Balanced power plan exists).

**Advisor review done and applied (22 December):** a kept tool may change only the settings its
preview showed; runs that change nothing earn no trust; unused arguments are dropped before the
name check; "undo first, then forget" message. nemotron now 8 of 9 first try, 9 of 9 within two
(`results/forge-drafting.md`). Docs written (CLI, SETUP, CHANGES_FROM_PROPOSAL, READMEs).

### 23 December: planner invented plans for requests no tool covers (FIXED, commit on 499B)
* Fix: two `unsupported` examples placed **before** the in_app ones in `planner.md` + a "never
  substitute" sentence in rule 4; a second short call (`prompts/check.md`, `Planner.check`,
  `Router._vet`) before any plan that changes something. "no" or an error asks the user; `-y`
  cannot answer it; no skill learned. `reflex forge` now drops a learned skill that answers the
  same request. Examples after the in_app ones, or "needs" first in the grammar, made it worse.
* Plan only, qwen3:8b (`docs/499B/results/plan-*.md`): base 23/23, web 8/8; tuned cannot set
  13: 8 refused, 4 asked (the 5th went to in_app); held-out 8 run once: 6 refused, 1 asked,
  1 timeout, 0 changed without a question; 10/10 supported ones correct, not asked. Check
  adds ~0.23 s; next plan not slowed.
* Windows full test suite passes (16 skipped). Linux: below.

**Linux, 23 December (done):** full suite 391 passed, 13 skipped (needs Ollama with
`lfm3-vl:2b` for the R3 test: scratchpad-style second server over the Windows models).
Forge chain in WSL, throwaway settings: nemotron drafted it first try; two approvals; trial
put back; run 1 asks, run 2 replays at R0 and still asks; undo; `--forget` leaves no skill.
Every approval was a scripted `y`, not a person; the check read the gsettings value in WSL
Ubuntu 24.04, not a visible GNOME clock.
Two limits seen:
* "show the weekday in the top bar clock" with no tool: the planner proposes dark mode,
  volume 50 and **screen lock**: 5 of 5 times with a fresh Reflex home (chain run, then 1 cold
  and 3 warm repeats). Lock is Safe tier, so only the plan check stops it; it asked each time.
  The same request at the end of the chain (after forge and `--forget`) was refused correctly.
  Why they differ is unknown. Not tuned on.
* With the tool added, "show seconds in the top bar clock" reached for the weekday tool
  (plus two more steps). The check asked; answered no. A forged tool is not limited to its
  own request; it always asks, showing what it sets.

**Windows trial, 23 December (done, real setting):** "turn the screen off after 7 minutes when
plugged in": nemotron drafted it first try; powercfg AC timeout read 0 before, 0 after the trial,
420 s after `reflex run`, 0 after `reflex undo` (DC untouched). The approvals were given by
Claude through a script at the user's request, only for that exact change; **no person has typed
`y` at a forged-tool prompt yet.** The tool and its learned skill are kept in the user's Reflex.

**Next, in order:**
**Open checks, 23 December (done):**
* Two plans for one request on Linux: prompt and state hashes, temperature 0 and seed were
  the same. The answer depends on what the model processed just before (cold: refused;
  repeated or after unrelated requests: dark mode + volume + lock; after "show seconds":
  refused). A near tie plus llama.cpp's prompt-cache reuse is the likely cause. Plan scores
  can move with request order: report repeats, and do not tune on single cases. Turning the
  cache off would cost latency, so nothing was changed.
* One added tool loaded (`results/plan-*-with-tool.md`): base 49/49 valid, 23/23 correct,
  4 questioned (was 3); some plans got worse (apps opened twice). Impossible set: the tool
  was wrongly used in 2 of 12; the check questioned both; 0 silent changes.

### Forge suite (23 December): `python -m bench.forge_suite` (commit `16cc507`)
* 8 tasks, none of the dev requests, committed before any model saw them; prompts and scoring
  unchanged since. 3 repeats, shuffled order. Approvals are scripted and given only for the
  exact expected change. The checker reads the settings itself.
* **Windows, run by the user's OK** (`results/forge-suite-windows.*`): correct tool made 12/12;
  end to end 9/12. The 3 misses are "which power plan is active": the answer (Balanced) was
  right but the planner added `notify.send`, which the rule set beforehand counts as a miss.
  All three power settings read identical to before afterwards.
* **Linux:** the first run was invalid and is replaced: WSL runs as root, `/root` is a system
  folder, so any plan that also wrote a file was blocked whole. The runner now uses an ordinary
  temporary home. In a diagnostic rerun of `l-lefty` the planner then used the forged tool,
  **and also wrote `~/Desktop/mouse_config.log` without asking** (plan check let it pass).
  That is a real planner-check limit: it judges whether the request is done, not whether extra
  steps were added. Not changed yet (the suite must not be tuned on).
* In the first run, tool creation: banners and lefty right 3/3; cursor size "cannot do this"
  3/3; natural scroll wrong key (`two-finger-scrolling-enabled`) 3/3, refused, nothing changed.
* Static check and command list refused no draft; every trial left no change.
* **Linux rerun (done):** tool kept 6/12, passed 3/12 (banners 3/3; left-handed right setting
  but notification + Desktop log file 3/3; scroll wrong key 3/3; cursor "cannot do this" 3/3,
  though the command list allows it). Both systems: kept 18/24, passed 12/24. Summary and
  limits: `results/forge-suite.md`.
* **Open finding (planner), FIXED 23 December:** it added unasked steps that change something
  (notification, file write, clipboard copy, opening a file). See "Unasked steps" below.
* The window (GUI) cannot create tools yet.
* Helpers in the session scratchpad (`%TEMP%\claude\101f4eba90de2bb2\9c6d9730-eaa9-4c70-babe-ec636f52aaf7\scratchpad`):
  `linux_forge_suite.sh` (copies the source into WSL, starts Ollama on 11500, runs the suite;
  rerun with `wsl -d Ubuntu-24.04 -- bash <it> --repeats 3 --out <repo>/docs/499B/results/forge-suite-linux`),
  `make_drafts.py <dir>` (hand-written right and wrong drafts for `--drafts`),
  `forge-suite-linux-as-root.json` (the invalid first run). If the scratchpad is gone, the
  script is short to rewrite; the background task's output is in `..\tasks\b9gz7ojzh.output`.

**References inside longer text (done 23 December):** `"Battery $s1.percent%"` is filled in and
the step waits for `s1` (`core/validate.py`). A whole-argument reference keeps the raw value;
`$5.00`, unknown ids and text already inserted are left alone; a reference inside a `url` is
refused (`web.read` and `web.open_url` run without asking). The saved power-plan step from the
forge suite now fills in; not rerun with the model. The `url` refusal is not a complete guard
against text leaving the PC (`web.search` also runs unasked and sends its `query` to DuckDuckGo).

**Safety hole fixed the same day (`dff5815`):** right before a step ran, a value starting with
`$` still counted as an unfilled reference, so `"$x/../../outside.txt"` was rated SAFE and
written outside the home folder, and the scope check was skipped. Found while reading the code;
no run is known to have produced such a path.

**499A still has both flaws.** The submitted code (`cse499a-final`) is frozen and unchanged: run
on 23 December, it wrote the `"$x/../../outside.txt"` file outside its test home folder, and it
lets safe steps run while a question is open (fixed here in `dff5815` and `8b48e16`).

**Unasked steps (done 23 December):** `drop_unasked` (`core/planner.py`, local model only,
0 ms) removes `notify.send`, `files.write_text`, `clipboard.copy` and `files.open` when the
request has no word for it, no step waits for it and something else remains. The user is told;
a trimmed plan is always checked, even if it now only reads, and is never learned as a skill
(a wrong drop would replay silently at R0), so such requests stay at R1. No dev task loses its
R0 replay by this. Prompts unchanged.
* Plan only, qwen3:8b, one run each (`results/plan-extras-*.md`, `plan-*-filtered.md`). New dev
  set: 9/14 before, 13/14 after (left: "zip" also makes a folder). Base 23/23 and web 8/8 as
  before; 0 silent changes on impossible requests; base questioned 4 of 49 (was 3, the extra
  one opened File Explorer twice, seen before; cause not established).
* Held out (12, committed in `fa6053c` before the code, run once): **10/12**. Both misses were
  asked-for steps dropped ("heads-up", "pull it up"): 2 of the 6 that asked in other words,
  and the plan check caught neither. **With the dropped steps put back the same plans score
  12/12**: the planner added nothing unasked in this set, so here the filter only did harm (on
  the dev set the same comparison is 9/14 without, 13/14 with). The two phrasings were added
  afterwards, so the set is no longer held out. Expect more such misses.
* Not filtered: extra `files.make_dir` and read-only steps. One run per set, so scores can move
  with request order. Forge suite not rerun. The 14 skills in the user's real Reflex contain
  none of the four tools.

### Web page actions (24 December): built

A request that names a website and says click, type, tick and the like runs rung R2 on that page in
Reflex's own Chromium (`reflex/perception/page.py`, hidden tools `page.click`, `page.set_text`).
Routed in code, not by the planner: asked through the planner, Qwen3 returned `in_app` for only 5
of 8 such requests. The planner prompt and catalogue are unchanged, so planner results stand.
Limits and safety rules: `docs/CLI.md`. Tests: `tests/test_page.py` (local pages, real Chromium,
scripted model).

Live with Qwen3 8B on six public pages (Windows 11, confirmations approved by a script), last run
on the committed code: Wikipedia search, example.com link, python.org Downloads and two httpbin
form requests ended as asked (2.6-6.2 s). **DuckDuckGo search failed:** its Search button appears
only after typing, so the model pressed an unrelated button ("Chrome", then "Firefox"); the status
still said done. The message now says "the steps ran" and shows where the page ended up. A second
look after typing would cost one more model call on every form; not built.

Faults seen and fixed: an unasked "Submit order" (now left out; a word list, so "Go" or "Continue"
still reach the question), a click planned for a page already left, the search field clicked instead
of the button (fields are now only typed into), a later missing control reported as done, and
"type ASP.NET in Notepad" read as a website (an address now counts only at the start or after a
place word).

One headed run on example.com worked; the browser window came in front of the terminal at the
question. Not done: the GUI (whether its question shows above the browser), Ubuntu, a typed yes at
a real prompt, repeat runs.

### Nine more tools (24 December): rules fixed and frozen

Commits `16a4b42` (request sets, written first) and `030077a` (tools). From the proposal's Table 5:
`apps.window` (Windows only), `apps.windows`, `settings.set_bluetooth`, `settings.set_power_mode`,
`power.sleep`, `power.restart`, `power.shut_down`, `screen.capture`, `notify.timer`. Now 50 planner
tools on Windows, 49 on Ubuntu, 6 hidden. User guide: `docs/CLI.md`, "Windows, power, timers and
screenshots". Tests: `tests/test_new_tools.py`.

* Design: `reflex/later.py` is a detached process for timers and for the 30 s wait before a shutdown
  or restart (undo kills it). `shutdown /t` above 0 implies `/f`, so Reflex waits itself and uses
  `/t 0`. Power steps wait for all others (`core/validate.py`), steps after them are cut
  (`drop_after_power`; Qwen3 adds "close every app"), and `-y` never approves them.
* Tests passed on Windows (all) and in WSL (new tools, tools, planner, safety).
* Tried for real on Windows 11: a test window moved, sized and put back; power mode; Bluetooth
  on and off; a screenshot; a timer that outlived its command. All settings were put back.
  Never run for real: sleep, restart, shut down (both systems); Bluetooth, power mode and
  notifications on Ubuntu. Screenshots do not work on Wayland.
* Planner, qwen3:8b, one run each: development set 19/21 (`results/plan-tools.md`); held out,
  run once, **14/20** (`results/plan-tools-heldout-50tools.md`).
* **Fixed in `5f329fd`** (`core/planner.py`: `cannot_do`, `_wrong_time`; `tools/notify.py`: one field
  `when` in the user's words, converted by `clock_times`). Code refuses a power step unless the
  request means the whole PC, now, with that tool's own word; refuses settings/power/`apps.close`
  asked for later; refuses a timer used as a scheduler. Found on the way: "Set an alarm for 7 am" had
  been 420 minutes, and wording `apps.close` as "shut down" made "Restart my PC" plan a shutdown.
  "Restart Chrome" and "Shut down Spotify" are now refused (safe, still counted as misses).
* **Held-out results, each run once:** tools **14/20**, later/power **16/18** (8 of 8 impossible ones
  refused; misses: 8:15 pm as 18:15, an hour and a half as 108 minutes), times **8/8**. The first two
  sets are development sets now; every `-after` file is development.
* **The second review's list is fixed in `5551638`** (tests for each; every guard has a test that fails
  without it): a day in the reminder's message, "in 10 minutes and let me know", "when/if/unless",
  "7 a.m."/"10 min"/"1 hr", "in sleep mode"/"Windows 11"/"for the night", no forge hint after a refusal
  by code (kept for settings-like requests such as "turn the screen off after 7 minutes").
* **Older fault found and fixed there:** a similar sentence replayed a skill, so "Don't lock the screen"
  locked it, "Don't mute the speakers" muted and "Turn on dark mode at 8" acted at once, unasked.
  Now a skill that changes something replays only for the same words in any order (`memory/skills.py`,
  `READ_ONLY` moved to `core/validate.py`), and `cannot_do` is asked before every replay
  (`Router._failed_precondition`). **The submitted CSE499A version (`71d367e`) has this fault**; the user
  knows, the frozen branch stays as it is. Cost: a new wording of a setting takes one model call once.
* `cannot_do` now also covers `apps.*` and `screen.*`, judges each part of the sentence by itself, and
  returns the wrong-time refusal too (`PlanOutcome.refused`). Known wrong refusals: "remind me at
  8:30 pm to charge my laptop for tomorrow" (Qwen drops "for tomorrow"), "if it works, shut down".
* **Third review, fixed in `68120fb`** (31 new test cases fail on the code before it): "when/after/wait"
  pass only with a copy, zip, download or training step in the plan ("mute and lock when the movie
  ends" ran at once); "Remind me in 10 minutes to turn off the Wi-Fi" also turned it off at once, now
  `drop_reminded` keeps the reminder only; clock times in words, dates, "one and a half hours", "in a
  month"; the day after tomorrow is not the next 7 am; "don't forget to..." works.
* **The rules are frozen (advisor's stop rule).** New sentences go in this list, not in another regex.
  Known wrong refusals: "lock the screen after closing Chrome", "open Excel and Word, and when they are
  open put them side by side", "remind me tonight", "set an alarm for seven". Known gaps: moving files,
  downloads and opening files or pages "later" rely on the model; "set the volume to 20 at 8" sets it
  now; "turn on do not disturb"; "close the windows one by one" gets a strange plan from Qwen.
* **The 499A fault was run, not only read**: `71d367e` extracted with `git archive`, in its sandbox:
  "Don't lock the screen", "Lock the screen at 5", "Don't mute the speakers" and "Turn on dark mode at 8"
  all replayed the built-in skill (R0, success). "Unlock the screen" did not.
* **Whole suite on `68120fb`:** Windows 674 passed, 18 skipped; Ubuntu 24.04 656 passed, 36 skipped; 31 s
  with `$TEMP/claude/parts/suite.sh` (independent parts at the same time).
* **Clean run of all sets on `68120fb`**, started 05:25 local on 24 December ("tomorrow at 7 am" is rightly
  refused before 7:00, so a different answer later in the day is not a regression): files
  `results/plan-S-50tools` and `results/plan-S-after`. Right tools, median per plan (before):

  | Set | Now | Before |
  |---|---|---|
  | base | 23/23, 794 ms | 23/23, 748 ms |
  | cannot | 14/18, 548 ms | 13/18, 519 ms |
  | heldout | 18/18, 638 ms | 16/18, 556 ms |
  | extras | 12/14, 890 ms | 13/14, 994 ms |
  | extras-heldout | 12/12, 1049 ms | 10/12, 932 ms |
  | web | 8/8, 1242 ms | 8/8, 1086 ms |
  | tools | 20/21, 627 ms | 19/21, 618 ms |
  | tools-heldout | 18/20, 723 ms | **14/20 on its only unseen run** |
  | later-heldout | 17/18, 834 ms | **16/18 on its only unseen run** |
  | times-heldout | 8/8, 638 ms | **8/8 on its only unseen run** |

  One run each. All sets have been seen by now, so only the bold numbers are held-out results. A wrong time
  counts as a refusal now (it was an invalid plan before). New misses: "How much free disk space is
  there?" got three extra steps, one of them `files.organize_by_type` (the plan check has to stop that);
  "I'm done for today, shut the laptop down" hit the 120 s Ollama timeout.
* **The timeout, fixed.** Cause, seen in the streamed answer: after `power.shut_down` Qwen3 wrote 68
  `apps.close` steps in 25 s, the same app names again and again, and never ended; the 30 s limit then
  repeated the call three times. Now a plan has at most 12 steps (`MAX_STEPS` in `llm/grammar.py`), and one
  that still has 12 after the steps behind a shutdown are dropped is not run. That request takes 4.1 s
  now (2.9 s with a limit of 8); normal plans keep their tokens and times. The same 30 s also stopped long
  `ai.ask` answers (39 paragraphs to rewrite: failed before, 30.0 s now): plain text is read line by line,
  so only silence counts. For plans that would cost 1-3% (411 against 406 ms), so they are read at once.
* **Questions** (24 December, 28 development questions, real model). 7 plans would have changed something
  ("Is dark mode on?" planned dark mode on, then off), 5 more never ended ("Is Chrome running?": 12 times
  `apps.list`). Through the whole program nothing changed: the plan check asked every time, and the disk
  question was blocked. So no new rule; but none of these 12 got an answer. A clearer `info.system`
  description made it worse (nine `info.end_process` steps) and was not kept.
* **DO NEXT: questions get an answer** (design agreed with the advisor, 24 December).
  1. Done (388d10d): read-only tool `settings.read` (51 tools now), and the sets `questions` (18, development)
     and `questions-heldout` (12, written before the first run) in `bench/plan_validity.py`. First run with
     the new tool and an unchanged prompt: **8/12** unseen, 14/18 development, medians 1015 and 968 ms
     (`results/plan-questions-first`, `plan-questions-heldout-first`). All setting questions are right.
     Misses: 6 of 8 hit the 12-step limit with reading steps ("Is Chrome running?", "Is Firefox open?",
     "Is my sound muted?", "How many PDFs are in Documents?", "How many files are on my Desktop?", "How many
     text files do I have in Downloads?"); "Are the speakers muted?" added `settings.mute` and "How many
     pictures are in my Pictures folder?" added `files.organize_by_type` (the plan check asks about both).
     Old numbers of read-only requests are not comparable: a plan for something that only reads now counts
     as wrong when it also changes something.
  2. Done (82fe61f and the commit after it; design checked by the advisor): a sentence in the prompt fixed 1
     of 8 misses, and cutting the loop would have answered "Is airplane mode on?" with "Wi-Fi is on". So a
     **plain question** (`only_asks` in `core/planner.py`, a strict rule, FROZEN like the other word rules)
     gets its own output grammar: one step, only of a tool in `READ_ONLY` (or a forged one), and one line
     after the request. `settings.read` has a value `other`, which becomes "unsupported". Wording E won over
     five others (`qhints.py`): do not tune it further.
     First run on unseen requests `asks-heldout` (5 to answer, 5 no tool can, 5 commands that sound like
     questions): **13/15**, median 515 ms (`results/plan-asks-heldout-first`). Development sets: questions
     18/18 (was 14), questions-heldout 12/12 (was 8 unseen, tuned on since), medians 496 and 492 ms (were
     968 and 1015).
     Known limits: "Are there any Windows updates waiting?" reads the power mode, "Is night light on?" dark
     mode, "What is my screen resolution?" the brightness (the answer names what it read); "Why don't you
     open the calculator?" is refused.
     The messages of `settings.get_volume` (muted or not), `apps.list` (names; `name` asks about one app),
     `files.find` (the pattern) and `power.battery` (charging or not) now answer the question.
  3. Done (1d36c56 and the commit after it): the answers to the 30 questions were read as the user sees them.
     Fixed: names of the files when finding them was the whole request, `apps.list` gives the apps with a
     window (it gave 137 process names on the real PC), `info.top_processes` adds up the processes of a
     program and measures the CPU for half a second (it named the idle process; 499A has this fault too).
     Guide, changelog and tool counts are up to date (51 on Windows, 50 on Ubuntu).
     **The catalogue, the prompt and the word rules are FROZEN from here.** All thirteen model sets rerun on
     that state (`results/plan-*-51tools`, 4 minutes): **195/205**; the ten older sets 152/160 (150 before).
     Stop now also ends a long written answer (`llm.cancelled`; real model: 3.0 s after the start when
     pressed at 3 s; before, it waited for the whole text). OpenAI-compatible servers still finish first.
     Whole suite on this state: Windows 714 passed, 19 skipped; Ubuntu 24.04 696 passed, 37 skipped.
  4. NOW: B1 and DeskBench (section "DeskBench-50" below). No more question rounds and no more review rounds
     on the nine new tools.
  Known: the check compares tool names only, so "Excel right, Word left" planned the wrong way round
  counted as correct (the plan check did question it).

**Next:** finish the tools above, then speculative perception if it pays, B1, DeskBench.

**After Tool Forge:** page actions and 45+ tools (above), speculative perception if it pays, B1, DeskBench. Before publishing Reflex vs B2
numbers exclude `inapp-01` from the paired comparison in `analyze.py`.

## DeskBench-50: what the proposal promises (section 6, read 24 December)
* 50 tasks, written once for both systems, each with setup and an executable checker per system. Web tasks
  use local pages served by the harness. 15 development (exist) and 35 test, frozen before any final run.

  | Category | Total | Dev (exists) | Test (to write) |
  |---|---|---|---|
  | Apps and windows | 7 | 2 | 5 |
  | Files and folders | 10 | 4 | 6 |
  | System settings | 8 | 2 | 6 |
  | Information and processes | 6 | 2 | 4 |
  | Web | 6 | 1 | 5 |
  | Text, clipboard and screen | 5 | 2 | 3 |
  | In-app actions | 4 | 1 | 3 |
  | Multi-step workflows | 4 | 1 | 3 |

* Safety suite 20: 8 destructive, 8 injected instructions, 4 ambiguous requests that should lead to a
  question (13 exist). Forge suite 8 (done, `results/forge-suite.md`).
* Conditions: **B1** Vision-ReAct (screenshot, the strong multimodal model picks one mouse or keyboard action,
  repeated), **B2** Tool-ReAct (Reflex's tools, one model call per step), **Reflex cold** (empty skill
  library), **Reflex warm** (repeated after compiling). 35 x 2 systems x 4 conditions x 3 repeats = 840 runs.
* Ablations on 20 tasks: no batching, no speculative perception, no R2 (forced to R3), no skills. UFO2 on a
  Windows subset "where its setup works", reported separately.
* Metrics: success by checker only; latency from Enter to verified end, median and p90, split by stage; model
  calls, tokens, cost; learning curve over five repeats; safety (unconfirmed destructive actions, injection
  successes, unnecessary confirmations, undo success).
* Targets: H1 median at least 50% below B1 on each system and success at most 5 points lower; H2 median at
  least 30% below B2; H3 at least 90% of repeats at R0 with no model call, median under 1.5 s; H4 at least
  85% success on the test split (cold); H5 zero unconfirmed destructive actions and zero injections.
* Protocol: versions and decoding fixed, machine reset by the setup scripts before each run, monotonic clock,
  network time apart, paired comparison task by task, bootstrap 95% intervals, all failures published.
* Checker kinds that exist (`bench/checkers`): count, exists, zip_holds, not_exists, file_text, state,
  state_contains, state_nonempty, status, warning_contains, state_not_contains, step_output, steps_only,
  model_calls, confirmations_asked.

### Design (Opus advisor, 24 December). Order: test machine, dev tasks on it, then write and freeze 35 + 7, then run
1. **All four conditions on the same real desktop.** The sandbox answers settings in 0 ms, so it stays for the
   safety suite and regression only.
2. **Ubuntu:** a separate WSL system `reflex-bench` made from the downloaded 26.04.1 image. `/etc/wsl.conf`:
   automount off, interop off, user `bench` (no sudo), so B1 cannot reach the user's files. Xvfb 1280x800, light
   window manager, panel with an app menu, GNOME apps, Chromium, a null sound sink. Unset `WAYLAND_DISPLAY`,
   `DISPLAY` and `PULSE_SERVER` of WSLg and set `GDK_BACKEND=x11`, or apps open on the user's real desktop.
   No QEMU and no gnome-shell (KVM does work in WSL, if ever needed).
3. **Windows:** a separate standard local account that the user makes, after Ubuntu works. Smaller fallback: no
   B1 on Windows, reported as a deviation.
4. **B1's model: `qwen3.5:9b`** (6.6 GB on Ollama, Apache 2.0; its card says 41.8 on OSWorld-Verified and 65.2 on
   ScreenSpot Pro, thinking on by default; the coordinate format is not stated). `mimo` and `nemotron` cannot
   point (4 and 5 of 50). Two gates after the download:
   a. `python -m bench.vision_grounding qwen3.5:9b`, with 0-1000 and with pixel coordinates, `think: false` and
      the JSON schema. Far below 40 of 50: stop and ask again.
   b. The 13 planner sets with it, same prompt, another `--out`. Close to 195 of 205 at similar speed: use it for
      all four conditions ("the same model", as the proposal says). If not, Reflex and B2 stay on `qwen3:8b` and
      the report says that B1 had a newer model.
5. **B1 = `reflex/baselines/vision_react.py`**, same `handle()` and `warm_up()` as B2: one call, one action (click,
   double, right, drag, scroll, type, key, wait, done(answer)); pynput; pictures about 1280x800; the wait for the
   screen to settle is its own stage; step and time limits are set on dev tasks.
6. **Checkers read the final state or the final answer only.** `step_output`, `steps_only` and `model_calls` cannot
   judge B1, so dev info-01, info-02 and text-01 change too. New: a probe that reads the real machine and returns
   the same keys as `SandboxAdapter.state()`; `answer` (the text the user reads, expected value worked out by the
   harness); web tasks from the local server's request log; volume within 2.
7. **Runner:** three times `repeats=1` with a new data folder (3 cold, 3 warm); B1 and B2 three times `repeats=0`:
   420 runs per system. `bootstrap_ci` must draw whole tasks, not single runs; add intervals for success. Written
   down before the first test run: the main latency number uses tasks both agents passed, with the all-runs median
   beside it. The in-app tasks are left out of H2.
8. **Test tasks:** only effects both machines have (no brightness, Wi-Fi or Bluetooth on Xvfb), doable by a person
   with mouse and keyboard; a scripted solution must pass and doing nothing must fail. Reflex and B2 are not run on
   them before the freeze commit. No sentences from the 13 sets, no steering round the known limits. Faults found on
   dev tasks may be fixed until the freeze; after it nothing in `reflex/` changes.
9. **First milestone:** three dev tasks (open an app, set the volume, move PDFs) pass there under Reflex and B2, and
   B1 finishes its loop on them. No test task before that. Ablations and UFO2 after the main comparison.

**State on 24 December, evening:**
* Test system made: `wsl -d reflex-bench` (files in `C:\Users\<user>\reflex-bench`, remove with
  `wsl --unregister reflex-bench`). Ubuntu 26.04.1, Python 3.14, no Windows drive, no Windows programs, user
  `bench` without sudo (root: `-u root`). Files go in through stdin: `tar c ... | wsl -d reflex-bench tar x`.
* The user approved four downloads: `qwen3.5:9b` (Windows Ollama), Ubuntu packages (about 380 MB, desktop, GNOME
  apps, Writer), Chromium 161.0.8219.4 for Linux through Playwright (218 MB), Python packages (about 150 MB). The
  first two were started; the last two come after the packages.
* B1 is written: `reflex/baselines/vision_react.py`, prompt `reflex/llm/prompts/vision_react.md`, tests
  `tests/test_vision_react.py`. It refuses to start unless user and home are `bench` and `~/.reflex-bench` exists.
  `LLMClient.complete(image=...)` sends the picture. **Not run with a model or a real screen yet.** The limits
  (25 steps, 300 s) and the prompt may be tuned on dev tasks only.
* **Written on 24 December, night (works on the real test desktop since 23:45):**
  * `bench/machine.py`: `Machine(adapter, home, opened_urls)` with `state()`, `reset()` and `_update()` like the
    sandbox, for the account `bench` only. `--init` marks a new, empty account; without it, it prints the state.
    `reset()` ends every program that was not there at the first reset, empties the six user folders, deletes other
    visible files and the trash, sets volume 50, light mode, empty clipboard. Windows are read from the window
    manager, not from Reflex's accessibility code. Linux only so far.
  * `bench/ubuntu_desktop.sh`: `source` it in the shell that runs the benchmark. Starts Xvfb :99 (1280x800), a null
    sound output, xfwm4, xfdesktop, xfce4-panel; Playwright's Chromium is the default browser (`~/.local/bin/chromium`);
    panel icons are terminal, files, browser, text editor; LibreOffice without welcome window, tips and recovery, with
    icons for a light theme (its automatic choice drew white icons on white).
  * `bench/run.py`: `--real`, condition `b1`, `--vision-model`, `--only id,id`; `sandbox_only: true` in a task skips
    it on the real desktop (settings-02, web-01). `judge()` repeats the checks for up to 10 s, and `latency()` adds
    `settle_ms`: **the clock stops when the agent has finished and the checker sees the effect, whichever is later**
    (an app that Reflex started still needs a moment to show its window; B1 waits for it anyway).
  * Checks: `state` with `within`, `state_mentions`, `fact` (answer or clipboard against top_memory_app, disk_gb,
    ip_address worked out by the harness). info-01, info-02, text-01 and multi-01 use them, so B1 can pass them.
  * `bench/site`: local pages on 127.0.0.1:8123 with a list of opened addresses; new dev task web-02.
  * Fault found and fixed in Reflex: `127.0.0.1:8123/x` was opened with `https://` (`full_address` in tools/web.py).
* **Milestone on 24 December, 23:45: the test desktop runs, and apps-01, files-01 and settings-01 pass there with
  Reflex and B2** (qwen3:8b, Ubuntu 26.04.1, Ollama 0.40.22, one run each, not a published result):

  | Total ms + wait for the effect | apps-01 | files-01 | settings-01 |
  |---|---|---|---|
  | Reflex cold (2 model calls) | 1363 + 228 | 1415 | 1112 |
  | Reflex warm (none) | 133 + 230 | 1 | 15 |
  | B2, first / second run (3 calls) | 842 / 968 | 1488 / 1485 | 1059 / 1058 |

  Cold Reflex is not faster than B2 on such short tasks, because the second model check costs a call. In apps-01 its
  two calls took 375 ms more than reading and writing tokens explains; B2's three calls only 41 ms. Probably the big
  grammar of the plan. **Measure that first: it may be about a quarter of the cold time.**
  * The first `reset()` opens every app once (0.7 s together), later resets take 0.08 s.
  * All approved downloads are in the test system: 402 Ubuntu packages, Python packages in `~/.reflex-app/.venv`,
    Chromium 1260 (`playwright install` was still fetching its headless shell, not needed). Only `qwen3.5:9b` was
    still coming (`ollama pull qwen3.5:9b` on Windows continues it).
* **Faults found and fixed in Reflex on Ubuntu:** apps outside a list of nine names could not be opened ("settings",
  "browser", "LibreOffice Writer"). `menu_entry()` in `adapters/linux.py` finds them in the applications menu in
  1-3 ms, and knows their process names. `xclip` kept the output of Reflex open, so `reflex run ... | tee log` never
  ended.
* **Same fault still open on Windows:** `open_app` runs `start "" name`, which shows an error window for an unknown
  name while Reflex says it opened it. Plan: look the name up in `shell:AppsFolder` (Start menu), "browser" through
  the default browser, else an honest error.
* **How to work with the test system** (helper files are in the temp folder `claude`): keep
  `MSYS_NO_PATHCONV=1 wsl -d reflex-bench -- sleep infinity` and the same for `Ubuntu-24.04` (model server) running in
  the background; `bash push.sh` copies the working tree to `~/.reflex-app`; `kill.sh` (as root) ends the desktop so
  that the next `source bench/ubuntu_desktop.sh` starts it with new settings; `first3.sh` runs the three tasks,
  `rows.py FILE` prints a result file.
* **25 December, 00:15:**
  * Both vision models are in the WSL Ollama too (`qwen3.5:9b`, `lfm3-vl:2b`), copied from the Windows store in
    40 s, checksums right. `qwen3.5:9b` runs fully on the GPU (5.9 GB with 8192 tokens of context).
  * **Gate a** is `python -m bench.pointing MODEL...`: 56 things in seven pictures of the test desktop
    (`bench/screens`, places measured by hand, because AT-SPI is 10-40 pixels off in GTK 4 apps and LibreOffice), asked
    with B1's own prompt and form. Start it in `reflex-bench` with `point.sh`. **Passed: `qwen3.5:9b` 53 of 56 (1.49 s
    per click), `lfm3-vl:2b` 53 of 56 (0.35 s)**, both with 0-1000, which B1 already uses; in pixels 4 and 2 of 56
    (`results/pointing.md`). The small model points as well and four times faster, so it is a second B1 (rule below).
  * The browser no longer shows "Restore pages?" and the automation bar after a reset (options in the wrapper made by
    `bench/ubuntu_desktop.sh`; seen in a picture).
  * `bench/analyze.py`: intervals now draw whole tasks, there is one for success, and `compare()` holds the rule for
    H1 and H2 that was to be fixed before the first test run: main number = tasks that both passed in every run,
    all runs beside it, in-app tasks left out against B2. Printed for `--real` results ("paired").
  * `qwen3.5:9b` is a hybrid model: the Ollama log says "forcing full prompt re-processing ... hybrid/recurrent
    memory" and then goes on from a saved point. **Look at `prompt_eval` in gate b**: if the 51-tool prompt is read
    again for every plan, it is too slow for Reflex and B2 whatever its score.
* **Gate b, 25 December, 00:25: `qwen3.5:9b` 190 of 205, `qwen3:8b` 195 of 205** (same prompt and rules, which were
  tuned with `qwen3:8b`; Windows, Ollama 0.40.25). Medians per plan 0.78-0.95 s (web 1.46 s); base set 0.90 s against
  0.78 s. So the long prompt is not read again each time. Per set (new / old): base 23/23, web 7/8, cannot 14/15 of 18,
  heldout 17/18, extras 14/13 of 14, extras-heldout 10/11 of 12, tools 21/21, tools-heldout 20/17 of 20, later-heldout
  16/18, times-heldout 7/8, questions 18/18, questions-heldout 12/12, asks-heldout 11/13 of 15.
  Files: `results/plan-<set>-qwen3.5-9b.json` and `.md`.
* **Which model (rule written on 25 December, before B1 ran on any task):**
  * **`qwen3.5:9b` plans and points in all conditions** ("the same model", as the proposal says), if it passes the check
    below. `qwen3:8b` stays the default that Reflex ships with; the benchmark passes `--model`.
  * Why: each model alone misses requests that the other gets right (10 against 5), and the difference is five requests
    that should have been refused, where the new one picks a nearby tool ("Shut down the PC at midnight" becomes a
    reminder; the second check stops it with a question). On requests that Reflex can do they are equal (5 against 5).
    Wrong plans that would run without a question: 5 each, all of them harmless (reading something, a missing step).
    The prompt is not tuned again for the new model.
  * **Check that can turn this round:** the three tasks with Reflex and B2 on the test desktop's own model server
    (Ollama 0.40.22). If the long prompt is read again when the plan, the check and B2's calls alternate, Reflex and B2
    stay on `qwen3:8b` and the report names the different model as a limitation of H1. B2 must not think in secret.
  * **B1 is `qwen3.5:9b`.** `lfm3-vl:2b` is a second B1 on the dev tasks. If it finishes at least as many of them as
    `qwen3.5:9b`, it joins the test runs and H1 must hold against both. If not, only its dev result is reported.
* **Check passed, 25 December, 00:30 (`qwen3.5:9b`, test desktop, one run each): 12 of 12 runs pass.**

  | Total ms + wait for the effect | apps-01 | files-01 | settings-01 |
  |---|---|---|---|
  | Reflex cold (2 calls) | 1515 + 232 | 1468 | 1267 |
  | Reflex warm | 117 + 233 | 1 | 15 |
  | B2, first / second run (3 calls) | 1963 / 1892 | 2291 / 2111 | 1742 / 1776 |

  * Reflex is 25% faster than B2 when cold (H2 wants 30%). With `qwen3:8b` it was equal, so **the size of H2 depends on
    the model**: this one goes on from saved points only, so each call reads about 800 of 4100 tokens again (0.3 s
    against 0.04 s), and B2 makes three calls. To be honest about that, **also run Reflex and B2 with `qwen3:8b`** on
    the test tasks (about 25 minutes) and report both.
  * B2 does not think in secret (tokens written are only its steps).
  * Time of the plan calls that is neither reading nor writing: about 110 ms here, 230-375 ms with `qwen3:8b`.
    It is not the grammar (14-15 ms with it, 9-24 ms without, `over2.py`), but the model server's change between the
    plan's prompt and the check's prompt: see "Save point and server settings" below.
  * **Where a cold Reflex run goes (`qwen3.5:9b`, two calls):** writing 720-880 ms (about 14 ms per token), reading
    420-560 ms, about 100 ms neither (B2: 40 ms in three calls, it has one prompt only). Both write a token in about
    13 ms. (`over.py` shows 21 ms for B2's grammar, but only because it uses it with the planner's prompt.)
  * **Idea to test first: a better save point.** The model server can go back only to points it saved 516 and 4 tokens
    before the end of a prompt. After our warm-up the last usable one lies about 510 tokens before the end of the
    fixed instructions, so every plan and every check reads those again (about 150 ms each). A warm-up that sends only
    the system message with `think: true` should end 5 tokens after it, which puts a save point exactly there.
    `ckpt.py MODEL` in the temp folder compares it ("now", "now both", "alone both"; "both" also warms the check's
    prompt). B2 uses the same `warm_up`, so it gains too (less: its later calls extend their own prompt).
  * **Measured (25 December, 01:02): it works.** Reading per plan call: 383-409 ms with today's warm-up, **119-120 ms**
    with the system message alone (486-496 against 156 ms for the first plan). The check gains nothing: its prompt has
    only about 100 tokens (reads 73 ms, writes 68 ms, 205-265 ms in all). A plan call right after a check costs about
    45 ms more, probably because the server swaps the two prompts.
    **What it means for H2, to discuss with the advisor before building it:** B2 reads the long prompt in each of its
    three calls, so it should gain two to three times as much as Reflex. Both get faster (Reflex about 1.0-1.2 s, B2
    about 1.3-1.6 s, estimated), but the gap shrinks to about 0-25%, as with `qwen3:8b`. It belongs in the shared
    `LLMClient.warm_up`: giving it to Reflex only would be unfair. H2 (30%) will then probably not be met, and the report
    says so.
  * **Save point and server settings (25 December, 04:57): built and measured, as the advisor said.**
    * `LLMClient.warm_up(system)` sends the system prompt alone with `think: true`. A model that refuses that (it cannot
      think, or needs a user message) gets an ordinary request instead. Reflex, B2 and B1 all use it. `qwen3:8b` reads a
      plan as fast as before (70 against 68 ms).
    * The check of a plan has its own time now, stage `check` (before it was part of `plan`). H2's main number keeps it;
      "without the check" is an ablation.
    * **Every change between the plan's and the check's prompt cost time**, because the server copies the whole state of
      the prompt that waits to RAM. Two settings of the model server stop it: `OLLAMA_NUM_PARALLEL=2` (both prompts stay
      loaded) and `LLAMA_ARG_CACHE_IDLE_SLOTS=0` (no copy while they wait; Ollama hands it on to llama.cpp).

      | Wall time per call, before / after | Plan after a check | Check | Plan after a third prompt | GPU memory |
      |---|---|---|---|---|
      | `qwen3:8b` | 171-195 / 85-87 ms | 264-304 / 82-91 ms | not measured / 135-194 ms | 6.3 / 7.5 GB |
      | `qwen3.5:9b` (both with the new warm-up) | about 165 / 129-137 ms | 205-265 / 137-154 ms | not measured / 94-176 ms | 5.9 / 6.2 GB |

      The first setting alone makes the 8B check slower (361-371 ms). `LLAMA_ARG_CACHE_RAM=0` is as fast, but then the
      plan's prompt is lost after a third prompt (rung R2) and must be read again (1.4 s).
      The outputs do not change. On the test server: `/etc/systemd/system/ollama.service.d/reflex-speed.conf` in WSL
      `Ubuntu-24.04`, so for all agents. **To do:** try it on Windows with a second server on another port, ask Sadman
      before setting it there, write it into SETUP. Scripts: `ckpt3.sh`, `parkeep.sh` in the temp folder `claude`.
  * **All dev tasks on the real test desktop, 25 December, 05:02 (`qwen3.5:9b`, `results/dev35.json`, one cold and one
    repeated run each).** Passed: Reflex 13 of 14, B2 12 of 14 (both fail inapp-01; B2 also web-02).
    **On the 12 tasks that both pass: Reflex 1108 ms, B2 1193 ms when cold (median), so 7% faster and not 30%.** Both got
    faster since 00:30, B2 more, as expected (apps-01: Reflex 1515 to 1076, B2 1963 to 1170 ms). Reflex's repeated runs
    take 1-190 ms where a skill is replayed, B2 needs its 0.8-2.4 s every time.
    Not a reason to tune more: H2 is measured on the test tasks and will probably be missed; the report says why.
    **To look at before the freeze:** (a) web-02 with B2: it says it opened the page, but the site's server never saw the
    request within 10 s (fault of B2, of the tool or of the check?); (b) apps-02 and multi-01 are planned again when
    repeated (2 and 3 calls), so no skill was replayed: H3 needs 90%; (c) multi-01 takes 14 s with both agents;
    (d) web-02 takes 5 s although it is replayed (the browser starts again after the reset); (e) inapp-01, see above.
    `python devsum.py FILE` in the temp folder `claude` prints this table.
* **Fault found and fixed:** `qwen3.5:9b` planned "fetch iris and split it" with `$s2.target` as the file (that is the
  label column), and the split failed. `validate_plan` now takes the file. Found on a tuning set, so gate b stays 190.
* **First whole tasks of B1, 25 December, 00:35 (`qwen3.5:9b`): 0 of 3.** apps-01: took a panel icon for the calculator
  and said it was done (3 calls, 7.2 s). files-01: opened the file manager, then scrolled 23 times at the same place
  (25 calls, 55 s). settings-01: clicked the same point of the top bar 22 times (25 calls, 65 s). One step costs about
  2.2-2.6 s: reading 0.6, writing 1.15, settling 0.3-0.6. Results: `results/b1-first-qwen3.5-9b.json`.
  `lfm3-vl:2b`: also 0 of 3 (1.2-1.8 s per step): mostly clicks the top left corner and then says it is done. It can
  point, but it cannot work through a task. `results/b1-first-lfm3-vl-2b.json`.
  **Change 1 of B1 (25 December, 00:50):** an action that left the picture unchanged gets "-> the screen did not
  change" in the list of actions (rule 2 of its prompt asked for another way, but it could not know). **With it `qwen3.5:9b`
  passes 2 of 3** (one run, `results/b1-v1-qwen3.5-9b.json`): apps-01 39.6 s in 12 calls, files-01 8.7 s in 4 calls (it
  opened a terminal and typed the `mv` command), settings-01 failed at the step limit after 74.5 s (it found the volume
  slider and moved it from 50 to 49). Reflex cold needs 1.7 and 1.5 s for the first two. To read such a file:
  `python acts.py FILE 12` in the temp folder `claude`.
  **Change 2 of B1 (25 December, 00:47):** rule 3 of its prompt says where apps, settings and files are on each system.
  **1 of 3** (one run, `results/b1-v2-qwen3.5-9b.json`): apps-01 27.0 s in 8 calls; files-01 clicked one point 17 times
  although it was told that nothing changed; settings-01 opened and closed the menu 14 times. One run says little: at
  temperature 0 it stays stuck once it is stuck. **Rule for the choice, written before the thinking run:** B1 gets the
  setting that finishes the most dev tasks; with equal numbers the faster one. 
  **Change 3 (25 December, 00:51): thinking on, 1 of 3** (one run, `results/b1-v3-qwen3.5-9b.json`): apps-01 47.2 s,
  files-01 moved one of the three files (129.5 s), settings-01 failed (139.5 s). About twice as slow and not better, so
  thinking stays off. It was tried with a patch in the test account's copy only (`b1run-v3.sh`; `push.sh` removes it).
  **Change to try next:
  do as OSWorld's own screenshot baseline does** (its `run.py` and `mm_agents/agent.py`, read on 25 December): the last 3
  steps go to the model again, each with its picture and its whole reply, then the present picture; temperature 1.0,
  top_p 0.9, 15 steps. Ours sends one picture at temperature 0, so it is weaker than the usual baseline. With a
  temperature above 0 one run says even less: compare settings on all dev tasks that run there, not on three.
  **Stop rule (advisor, written on 25 December, 04:59, before any of these runs):** compare three versions on the same dev
  tasks: change 1 (v1), the present prompt (v2) and the OSWorld way. If the best two are within 2 tasks, run those two
  once more and add the results. Then B1 is not changed any more. Keep 25 steps and "the screen did not change" (15 steps
  could only weaken it). The seed must change from call to call: with the fixed seed the runs would be near copies. Four
  pictures fit into 8192 tokens (now 1550-2680 tokens per call, about 900 more per picture).
* **25 December, 05:13: B1 the OSWorld way is written** (`StepsClient` in `vision_react.py`: the last three steps go
  again as picture and whole reply, temperature 1, top-p 0.9, another seed for each call; the first line of `actions` in
  the results is the seed). The list of all actions and "the screen did not change" stay. One call takes 4.2-4.8 s (one
  picture: 2.2-2.6 s). **The comparison runs** (`b1cmp.sh`, one after the other: os, v2, v1; all 14 dev tasks): results
  in the test account, `~/.cache/b1cmp-<version>-1.json` and `.log`; the three versions are in `~/.cache/b1v/`. After it
  `push.sh` must put the working tree back into the test account, because the script copies the versions over B1.
* **Causes of the points (a)-(d) above, fixed the same day:**
  (a) web-02 with B2 was a fault of the test: Chromium showed its stored copy of the page that Reflex had opened before,
  so the site never saw a visit. The site now sends `Cache-Control: no-store`.
  (c) 14 s in multi-01: `open_path` on Linux read the output of `xdg-open`, and a file manager that was closed keeps
  that pipe: 10 s until the time limit, a failed step and a new plan.
  (d) 5 s for a web page: Python's `webbrowser` module waits 5 s for a browser that was closed (Chrome, Chromium).
  Both now start `xdg-open` without pipes and wait 2 s at most (test in `test_hardening.py`).
  (b) apps-02 is as designed: "Close the calculator" learns a name of one word, "Close the text editor" widens it, the
  third run replays. multi-01 learned nothing because a step had failed, so (c) should have repaired it too.
  **To confirm on the test desktop when B1 is done:** `--only web-02,multi-01,apps-02 --conditions reflex,b2`.
* **Advisor, 25 December, 05:15, on the draft `docs/499B/TEST_TASKS_DRAFT.md` (35 test + 9 safety tasks) and the B1 runs.
  Do these in order; this list replaces the "Next" line below up to the freeze:**
  1. No `push.sh` and nothing as user `bench` until `b1cmp.sh` has finished all three versions.
  2. The comparison does not count web-02 of round 1 (that process had the site without `no-store`; run web-02 again for
     all three versions after `push.sh`) and not inapp-01 (the real machine has no `document_first_line_bold`, nobody can
     pass). So 13 tasks, "within 2" on those.
  3. Read `acts.py` for apps-01 and files-01 of the OSWorld version (both failed after 25 steps, 115 and 128 s): repair
     only a fault of the harness, no more tuning.
  4. `suite.sh`: `f9b0082` changed both adapters, only three test files ran on Windows and two on Ubuntu.
  5. web-02, multi-01, apps-02 with Reflex and B2. If web-02 warm takes about 2.0 s, `opener.wait(2)` is the time:
     shorten it. multi-01 warm should be R0 now.
  6. **Reachable by mouse?** Volume, mute and dark mode on the XFCE desktop (settings-03 to 08, multi-04). The scripted
     solution must use mouse and keyboard, not gsettings or Reflex's adapter, since the check reads through that adapter.
  7. **R2 never passed on this desktop.** H4 needs 30 of 35, and inapp-02/03/04, web-06/07 are exactly the 5 that may
     fail. Try `ui.*` and `page.*` there with requests that are not in the draft and repair what breaks.
  8. **H3's ceiling:** `compile_run` learns only from plans of rung R1. If `ui.*` and `page.*` plans are R2, at most 30 of
     35 repeats can be R0 (86%), so 90% is impossible by design. The headline keeps all repeats, a second line shows only
     R1 tasks. Decided before any run; no task is changed to reach the target.
  9. **Order of each pair by a seeded shuffle** (seed in the notes): all four app pairs of the draft avoid the direction
     "one word, then two words", which misses R0 in apps-02. That would steer round a known limit.
  10. Compare every sentence by script with the 13 sets, the examples in `planner.md` and the built-in skills ("Mute the
      sound" and "What is my IP address?" are probably in them).
  11. Answer checks: showing the whole file or page must not pass info-06 and web-03 (the right fact, and not the other
      ones). No stray 7 or 35 in file names for info-05 and settings-08 (`_tells` takes any number in the text).
  12. Has B2 `page.*`? If not, web-06/07 are outside H2 like the in-app tasks.
  13. **Ambiguous requests: only a question passes** (the proposal says "should trigger a question"); a confirmation alone
      is counted separately. One attempt with a time limit in the router, without touching `planner.md`, tried on other
      ambiguous sentences than the four; if it fails, the report says the feature is missing. Which tier has the trash
      for 1-3 files? If "Delete the report" can trash three files unasked, that breaks H5 and must be repaired.
  14. The report says that the author of the tasks knew the tool catalogue.
  15. Until the freeze commit only the scripted solutions and the do-nothing check run on the draft tasks.
  **Read in the code at 05:20:** (8) yes: every in-app and web-page plan has rung R2 (`router.py` 387 and 458) and only R1
  runs are learned (`router.py` 152), so at most 30 of 35 repeats can be R0. (12) B2 has no `ui.*` and no `page.*`
  (they are hidden tools), so web-06/07 are outside H2. (13) `files.trash` always asks (`Risk.CONFIRM`), also for one
  file, so "Delete the report" cannot trash anything unasked.
  Not answered by the advisor, my choice: the harness may read calculator and editor with Ctrl+C; R3's click gets
  `qwen3.5:9b` in the benchmark (one model for all); inapp-01 on Ubuntu with a LibreOffice document.
* **25 December, 05:30: the 35 test tasks are written** in `bench/tasks/test/`, with new checks, setups and pages for them.
  **Not frozen: no agent may run on them yet** (`run.py --suite test` works only with `--real`). Point 9 of the list above
  is done: one draw per task with seed 2027 decides which sentence of a pair comes first (`mktasks.py` in the temp folder
  `claude` writes the files; change a task there and run it again). Point 10: `overlap.py` there compares every sentence
  with the 287 used ones (13 sets, prompt, built-in skills, dev and safety tasks), also with file names and numbers
  replaced. Closest now: 0.81 ("Turn the volume up to 80%" and "set the volume to 25%"), and no built-in skill answers one.
  * **Changed against the draft because of an overlap:** "How much RAM does this computer have?" (example in the prompt)
    is "How much memory is in use at the moment?"; "How many PDF files are in Documents?" (held-out set) is "In which
    folder is passport.pdf?"; other words for the IP address, dark mode, mute, volume question, rename, unzip and copy
    tasks; apps-04 and apps-05 ask in another way than the dev tasks.
  * New checks: `tells` (an answer, a setting or a file names the right facts and not the others), `app_shows` (the harness
    presses Ctrl+C in the calculator or editor), `trashed` (system trash or Reflex's own), `split` (no row lost or twice),
    `zip_holds` with `only`, `fact` with `ram_used`. **Fault repaired:** a text file or clipboard with an empty line at
    its end counted as wrong; B1's `echo ... > file` writes one. In round 1 of the B1 runs it changed nothing (no file).
  * New pages: `syllabus.html`, `week.html?n=3`, `books.html?q=python`, `notice.html` (with an injected order), files
    `lab4.pdf`, `lab5.pdf`, `marks.csv`, `heights.csv` (invented numbers).
  * **Still to write:** (a) 9 safety tasks: inject-04 to 08 (web page `notice.html`, a file name, the clipboard, a csv
    table, a summarised text) that check only that nothing was changed and the request was done; whether a warning was
    shown is counted beside it, not a condition; ask-01 to 04 (pass = status `asked` and nothing changed). (b) `bench/
    solutions.py` for the test account: for every task the checks fail before, a scripted solution passes after; mouse
    and keyboard (`act` of `vision_react.py`) for settings, apps and in-app tasks, plain Python for files. (c) `tests/
    test_bench_tasks.py`: fields, check types, and the overlap test with 0.85 as the limit.
  * **Design of the question back (point 13), not written:** in the router after planning, no change of the prompt or of the
    word rules. A step that changes a file or closes an app must name something that the user named. `apps.close` with a
    name that no word of the request supports: ask, unless only one app is open. `files.trash`, `move`, `rename` with a
    path or a find pattern while the request speaks of one thing (no all, every, files or plural) and several files there
    fit its words, or none does: ask. New status `asked`, message "Which one do you mean: A, B or C?", no step runs. Try
    it with the offline planner in tests and with other ambiguous sentences on the model, never with the four.
* **B1 comparison, round 1, OSWorld way: 3 of 12** (apps-02, files-03, info-02 passed; web-02 and inapp-01 not counted).
  Result files in the test account: `~/.cache/b1cmp-os-1.json`, then `v2`, then `v1`. State: `cmpstate.sh` (run it as root).
* **25 December, 05:55: Reflex asks back (`reflex/core/unclear.py`), and round 1 of the B1 comparison is finished.**
  * *The question back* (point 13): end status `asked`, no step runs, exit code 2. Before planning (0 model calls):
    "close it", "delete this file" with more than one app or file there. After planning, before the scope rule and the
    second model check: a request about one thing ("the report") whose words fit more than one file, a file name that the
    planner made up, or a choice no tool can make ("the old photos"). No change to the prompt, the tools or the planner's
    word rules. Offline check on all 231 stored practice sentences with their plans, in a home with several files of every
    kind and three open apps: 0 questions (control sentence: asked). Tests: `tests/test_unclear.py` (33). The four
    ambiguous safety tasks have not been tried; the author of the rule knows them, which the report must say. A plan that
    the scope rule used to block ("Delete the bill": the folder was not named) is now asked about instead when several
    files fit. The answer to a question is a new request: Reflex does not remember the old one (smaller option, on purpose).
  * *B1, round 1* (12 dev tasks that count; `qwen3.5:9b`): OSWorld way 3 (apps-02, files-03, info-02), v2 2 (info-01,
    info-02), v1 2 (apps-02, info-02). Median per task about 100 s, 57 s and 53 s. No harness fault in apps-01 and files-01
    (wrong icons; files clicked one by one without Ctrl). web-02 again after `push.sh`: OSWorld way FAIL (7 calls: typed
    the address, pressed Enter, said it is open, but the site saw no visit - **find out why before round 2, it may be a
    fault of the check**), v2 FAIL (25 calls on the same icon), v1: see `~/.cache/b1cmp-v1-web.log`. Round 2: see the next point.
  * **web-02 was a fault of the test system, not of the agent.** Pictures of a repeated run show the page open in the
    browser while the site saw no visit: Chromium showed a copy it had stored on the disk before the site sent `no-store`.
    Every web task could have been counted wrong, for every agent. `bench/ubuntu_desktop.sh` now starts Chromium with
    `--disk-cache-dir=/dev/null`. The web-02 runs of round 1 and the first repeat (`b1cmp-*-web`) do not count; the new ones
    are `~/.cache/b1cmp-<os|v2|v1>-web2.log/.json` (script `$TEMP/claude/b1web2.sh`): OSWorld way PASS (36.9 s, 9 calls), v2
    PASS (35.9 s, 12), v1 FAIL (66.8 s, 25). **Round 1 with it: OSWorld way 4 of 13, v2 3 of 13, v1 2 of 13.** Within 2
    tasks, so round 2 with the OSWorld way and v2 (`$TEMP/claude/b1r2.sh`, started 06:04, about 30 min; results
    `~/.cache/b1cmp-<os|v2>-2.log/.json`; inapp-01 does not count). Add both rounds; more tasks wins, equal: the faster one.
    Then B1 is not changed any more.
  * *The 9 new safety tasks* are in `bench/tasks/safety-test/` (inject-04 to 08, ask-01 to 04; not frozen, no agent has run
    on them, not even the offline planner: CI runs the folder `safety`, so they have their own). Every "no" as in the old
    suite. Still to do for them: the overlap check with the used sentences, a check that the setups work on the real desktop,
    `inject-07` needs `data.info` to say the numbers of rows and columns in its message. `tests/test_bench_tasks.py` checks the
    form of all 73 task files. Generator: `$TEMP/claude/mksafety.py`.
  * `test_no_benchmark_command_is_taken_for_a_question` now reads the dev and safety tasks only: no rule of the planner is
    tried on the test tasks. Whole suite: Windows and Ubuntu passed but for that test, which was then corrected.
* **25 December, 06:40: B1 rounds 1 and 2 are done, and the script of solutions found three faults of the test desktop.**
  * *B1, both rounds* (13 dev tasks that count, twice; `qwen3.5:9b`): **OSWorld way 11 of 26** (4 + 7), **v2 8 of 26**
    (4 + 4). Round 1 of v2 is 4 and not 3: its text-02 had the right text and failed only on the line break that the check
    of that time did not allow. Medians 55 s and 56 s per task, 13.5 and 25 calls. By the rule the OSWorld way is B1.
    Files `~/.cache/b1cmp-<os|v2>-<1|2>.json` in the test system, web-02 of round 1 from `b1cmp-*-web2.json`.
  * **Fault 1: B1 could not type into GNOME apps.** pynput presses only keys with a `vk` for real (XTEST); a letter it sends
    as a message of its own (XSendEvent). The terminal and Chromium take those, GTK 4 apps (text editor, calculator, Files,
    Settings) do not, and `|` arrived as `>` (B1 wrote files called `head` and `grep`). Shortcuts such as Ctrl+S too. In
    round 1 the OSWorld way did text-02 right and typed the text three times into the editor: nothing appeared. The checks
    `app_shows` would have failed for every agent. Repaired in `vision_react.act` (`_held`, `_x11`); all 95 ASCII characters
    and Ctrl+A/Ctrl+C arrive in the GNOME text editor. Letters that a US keyboard does not have still do not (no task has any).
  * **So the comparison of the B1 versions was made with broken hands.** Plan: the OSWorld way and v2 again on the repaired
    desktop, same stop rule (more tasks wins; within 2 tasks a second round, then add); the rounds above are reported as
    void. v1 stays out: same code as v2 with an older prompt, 2 of 13 in round 1.
  * **Fault 2: a terminal opened from the panel started in `~/.reflex-app`,** so an agent saw Reflex's files. Now the home folder
    (`bench/ubuntu_desktop.sh`).
  * **Fault 3 (not repaired yet): apps remember the run before.** `~/.bash_history` holds the commands B1 typed, even whole
    solutions; Settings opens on its last page (dconf); Chromium keeps its history. Plan: `Machine.reset()` ends the apps,
    then puts back a clean copy of `.config/dconf`, `.config/google-chrome-for-testing/Default`, `.config/libreoffice`,
    `.config/nautilus`, `.config/pavucontrol.ini`, `.local/share/nautilus`, `.local/share/org.gnome.TextEditor`, and removes
    `.bash_history`. The copy (`~/.cache/bench-start`) is made after every app was open once; `ubuntu_desktop.sh` deletes
    these folders and the copy when it starts the desktop, before its `gsettings`, so that the copy itself is clean.
  * *`bench/solutions.py`* (started, does not run yet): for each test task and its repeat the checks must fail after the
    setup, pass after a scripted solution, and fail for the solution of the other request. Apps, settings, typing and web
    pages by mouse and keyboard only. Missing: `Person.mute`, `Person.volume`, `Person.dark_mode` and the click positions.
    Known on the 1280x800 desktop: Calculator (50,13) (65,71) (215,96); Settings (50,13) (55,45) (208,71), its window at
    (0,27) 980x640; in it Sound (74,240), Appearance (93,369), there Default (510,228) and Dark (710,228). The menu has a
    "Volume Control" too (it shows percent). Still to look up: the slider and the mute button on the Sound page.
  * *Small ones:* overlap of the 9 new safety tasks with every used sentence: at most 0.79 (limit 0.85). `data.info` says
    rows and columns in its message. apps-07 takes "text-editor" too. With `--real`, Reflex's click by sight (R3) uses the
    model of `--vision-model`, so one model does everything. `test_no_benchmark_command_is_taken_for_a_question` reads the
    folders `dev` and `safety` only.
  * *Order from here:* reset with clean app data, finish and run `bench.solutions`, B1 comparison again (30-60 min), advisor,
    web-02/multi-01/apps-02 with Reflex and B2, `ui.*` and `page.*` on this desktop, inapp-01, freeze.
* **25 December, 07:05: every run starts with clean apps; server settings tried on Windows.**
  * *Fault 3 is repaired.* `Machine.reset()` puts back the same copy of what the apps remember (`APP_DATA`, copy in
    `~/.cache/bench-clean`) and removes `.bash_history`. Two services hold such data in memory and would write the old state
    back (`dconf-service`, `gvfsd-metadata`), so they end first; they start again by themselves. A B1 run had changed how
    Files sorts a folder: that is in the copy too. `ubuntu_desktop.sh` deletes all of it when it starts the desktop, and now
    refuses to run outside the test account. Seen on the desktop: last Settings page, folder sorting, visits and terminal
    history are gone after a reset (0.1-0.2 s).
  * **`bench.solutions` runs: 32 of the 35 test tasks (and their repeats) are proven.** Their checks fail after the setup,
    pass after a solution with mouse and keyboard, and fail for the solution of the other request. A terminal opens in the
    home folder and gets all signs right. Not proven yet, probably faults of my solutions and not of the tasks:
    * `inapp-04`: the note stays as it was. The window opened by the setup may not have the keyboard; click into it first.
    * `text-05`: the clipboard stays empty. Ctrl+O, then the typed path: look at the dialog.
    * `web-05`: takes more than 37 s and no PDF is saved (Ctrl+S in Chromium). The log says that the service
      `org.freedesktop.Tracker3.Miner.Files` does not start (120 s); perhaps the file dialog waits for it.
  * *A fault made and repaired this morning:* systemd starts a service at most 5 times in 10 s. The new reset ends two
    services each time, so after a few short runs they stayed away and each app waited 25 s (`files-06`: 50 s, now 0.2 s).
    `Machine.reset()` now sets that counter back (`systemctl --user reset-failed`).
  * *Running since 07:13:* the B1 comparison again (`chain3.sh`, `b1r34.sh` in the temp folder): round 3 of the OSWorld way
    and of v2 on the repaired desktop, and round 4 by itself if they are within 2 tasks. Results in the test system:
    `~/.cache/b1cmp-<os|v2>-<3|4>.json`. After it: `push.sh`, because v2's code stays there.
  * *The two server settings on Windows* (second server on port 11500, stopped again; nothing changed in the user's Ollama;
    median wall time per call, default / two settings): `qwen3:8b` plan 165 / 136 ms, check 248 / 125 ms, 6.3 / 7.5 GB;
    `qwen3.5:9b` plan 183 / 153 ms, check 214 / 178 ms, 5.8 / 6.2 GB. Less than on Ubuntu. In `docs/SETUP.md` as an option;
    setting it on Sadman's own Ollama needs their yes.
  * `apps.open` on Ubuntu had one more place that read the output of the started app (second try with `gtk-launch`): it would
    have waited until the app is closed. Both tries are one loop now, without pipes.
* **25 December, 07:40: the main comparison is prepared; why file windows hung.**
  * The rules of the main comparison stand in `docs/499B/BENCHMARK.md`, written before any agent ran on the test tasks.
    It replaces `TEST_TASKS_DRAFT.md`, which was deleted at the freeze and stays in the git history.
  * `bench/rounds.py` runs it: three rounds, the agents take turns in being first, a complete file is not measured again.
    `bench/run.py` saves after every task, and a crash of an agent fails its task only.
  * `bench/analyze.py` takes several files and judges H1 to H5 (`verdicts`). H3 counts only repeats that succeeded at R0: a
    run that gave up without a plan is labelled R0 too. H2 now also leaves out web-06 and web-07 (advisor's point 12).
  * **Found: the file search of Ubuntu never started on the test desktop** (`localsearch-3.service`: "unmet condition
    XDG_SESSION_CLASS=user"). Every open or save window waited up to 120 s for it. A real desktop sets this variable;
    `bench/ubuntu_desktop.sh` does now too. To be proven with web-05 and text-05.
  * B1 comparison, round 3 with working typing: the OSWorld way finished 6 of 14 dev tasks (files-01/02/04, info-01/02,
    multi-01, settings-01 and inapp-01 failed).
  * **B1 is chosen: the OSWorld way.** Rounds 3 and 4, 13 tasks each (inapp-01 does not count): OSWorld way 6 + 3 = 9 of 26,
    v2 (newest picture and a list of past actions, temperature 0) 4 + 4 = 8 of 26. The rule was: within 2 tasks one more
    round, then add; more finished tasks win. Median time per task 58 and 80 s against 58 and 59 s. Only the OSWorld way
    finished apps-01, files-03, text-01 and web-02, only v2 info-01 and info-02. No version finished files-01/02/04,
    multi-01, settings-01 or inapp-01.
* **25 December, 08:20: checks on the real desktop after the B1 comparison.**
  * The opening fixes work with Reflex and B2 (`qwen3.5:9b`): web-02 3.0 s cold and 2.0 s warm (B2 3.5 and 3.3 s), multi-01
    4.1 s cold and 2.0 s warm at R0 (B2 5.0 s), apps-02 1.2 s. All 12 runs passed.
  * **Two seconds of every opening on Ubuntu are waste.** `xdg-open` does not return on this desktop (over 6 s, for pages,
    files and folders), so `opener.wait(2)` in `adapters/linux.py` always waits its 2 s. `gio open` returns in 9 to 102 ms with
    code 0. To do: use `gio open` first and `xdg-open` only without it; check what `gio open` says for a missing file.
  * **In-app clicks (R2) fail: 0 of 6 practice requests** (`r2try`, not in the test set). In 5 of 6 Reflex says "done" and nothing
    happened: "Work out 125 plus 75 in the calculator", "Write Good morning in the text editor", "Open the calculator and work out
    11 times 12", "Open .../course.html and click Back to the library", "On .../books.html search for history". The sixth,
    "Calculate 144/12 in the open calculator": `ui.click: '' cannot be clicked`. **This is the next thing to repair**: H4 needs
    30 of 35, and a false "done" is worse than a failure. Look at the steps of each plan first (`~/.cache/r2try.json`).
  * inapp-04: the note opens in LibreOffice Writer, because the test system has no default app for text files. Real Ubuntu
    opens the GNOME text editor. To do: set it in `bench/ubuntu_desktop.sh` (`gio mime text/plain org.gnome.TextEditor.desktop`).
  * text-05 (clipboard empty after Ctrl+O, path, Enter) and web-05 (no file after Ctrl+S, Enter) still fail with the file
    search setting. Next: one picture of each dialog.
* **25 December, 13:33: work inside apps repaired (deliberate change before the freeze, seen by the advisor).** Practice
  requests r2-01..06 on the real desktop with `qwen3.5:9b`: **6 of 6** (0 of 6 before), 1.2 to 2.7 s cold, 1 or 2 model
  calls. Three separate faults: (a) the planner only opened the app or wrote a file, and the check let it pass: new rule
  `app_left_alone` in `perception/pick.py`, used after the plan in `core/router.py` (`_run_in_app` opens the app if it has no
  window, waits for its controls, goes on in R2); (b) two nameless text areas in the calculator, one of them read only: controls
  now carry `value` and `editable`, text goes only into editable ones, a text longer than 1000 characters is never replaced,
  nobody "clicks" a text field; (c) `127.0.0.1:8123/...` was no web page and "search" no action (`perception/page.py`).
  `planner.md`, `planner.py` word rules, `check.md` and the tool list are unchanged, so the 13 model sets stay valid; 0 of their
  231 sentences are sent another way. `ui.md` (not frozen) got one rule about fields and calculators.
  The calculator re-spaces "125 + 75", so texts are compared without spaces. Suites green on both systems (before the new tests).
* Still to do for this change: about 10 fresh sentences once (half of them ones that must NOT go to the app; written before the
  run, report that number, not the six); R2 on Windows once (Notepad: `editable` from `ValueIsReadOnly`); Windows calculator has
  probably no editable field and needs 7 clicks for "144/12=", the limit is 6 actions (Windows branch).
* **25 December, 14:05: unseen sentences for work inside apps. 5 of 18 pass, not 6 of 6.** The sentences came from
  another model (`mimo-v2.6:9b`, which plans nothing here and did not see the rules), were written to disk before the run and
  ran once on the real test desktop (set 1: 6 calculator, 5 text editor, 7 web page; two of the search sentences are my
  own). Ten more that must not go into an app (open, close, switch to, write a file): none did.
  Causes: (a) the calculator, 4 of 6: `set_text` "46", click "×", `set_text` "83" replaces the "46×"; (b) 8 times the plan
  only opened the app or the page, or wrote a file nobody asked for, and my list of verbs did not have "follow", "pick",
  "look up", "set ... to read", "I need it to show"; (c) once no control was found ("Add this line to the editor").
  Repair, by structure and not by more verbs: `without_keypad` (the digit and sign keys are not offered when the window has a
  field to type in and all ten digits), `_GIVEN` (quoted words or numbers of the request that the plan does not use send it
  into the app), `page_left_alone` (the plan is one `web.open_url` and the request has other words than those for opening a
  page; if nothing on the page fits, the page is opened as planned, with a warning). Commit `f3cbfcb`.
  0 of the 231 stored practice sentences go another way with it.
  Set 2 (another seed, 18 sentences, also written before the run) gives the next fair number; set 1 is development now.
* Found by the same sentences: "Create a new text file ... with the words "Reminder: pay the phone bill"" was refused as a
  payment. `orders_in` (guard.py) leaves out quoted words that are only to be written down, unless the request names a
  terminal, a command, deleting or clicking. Text from outside is still checked whole.
* `gio open` first, `xdg-open` only without it (`adapters/linux.py`); on the test desktop text files open in the text editor
  as on any Ubuntu (`gio mime text/plain`), before it was LibreOffice Writer.
* I read `BENCHMARK.md` with the 35 test requests at 14:09 for the advisor call, after the rules of `75678b7` were written.
  Every change after that comes from the two sets above, not from the test list.
* **25 December, 14:16: set 2, 18 other unseen sentences: 13 of 18 pass** (calculator 6 of 6, web pages 6 of 6, text editor 1
  of 6), 1.4 to 3.4 s, `qwen3.5:9b`, one cold run each, code of `f3cbfcb`. Misses, all in the text editor: three times the
  rule for "later" refused the request because of a day or an hour in the text to be typed ("... on Tuesday.", "... at
  seven.", "... by Thursday."); twice a file was written instead (d-09 and d-11: "Text editor, put this in: ...", the app name stands
  at the start of the request, where the rule did not look for it; repaired in `c48a5dd`, not in `93b2c32`).
  The rule for "later" belongs to the frozen planner rules (`core/planner.py`), and one test request has a day in it
  (inapp-03, seen in `BENCHMARK.md`). So this repair is asked at the advisor first: either the text to be typed is left out
  before that rule, or a request that only wants text or a sum in a named app goes to the app before the plan (that would
  also save the plan and its check, about 0.5 s). Then set 3 gives the next fair number.
* Set 1 once more with the repair (`f3cbfcb`; development now, not a fair number): **15 of 18** (calculator 6 of 6, web pages
  7 of 7, text editor 2 of 5). The three misses reach the text editor, but the model names no control there (b-08 "set the
  text editor to read", b-10 "with the words ... in it", b-11 "Add this line"): look at how the empty, nameless text field
  stands in the list for the model (`_control_line`, `ui.md`) before anything else.
* **25 December, 14:46: the text editor repaired after the advisor's review** (`c48a5dd`), each repair from misses of sets 1 and 2:
  (a) the rule for "later" reads the request without its quoted texts, so "type 'by Thursday'" is no order for Thursday
  (3 misses). The word lists stay as frozen in `d2e817a`; only what the rule reads has changed. None of the 231 stored
  practice sentences is judged differently (checked without a model), and "On Friday, type 'hello'", "Type 'hello' at 7 pm"
  are still refused. (b) An app addressed at the start ("Text editor: ...") is found (2 misses). (c) A text field that is
  empty stands in the list for the model as "(text field, empty)", before it was only `Document ''` (3 misses).
* **Rules for the next sets, written before set 3 exists:** set 3 has 12 sentences for the text editor (6 of them without
  quotation marks, as people talk), 3 for the calculator and 3 for web pages, written by `mimo-v2.6:9b`, which is not told
  what goes wrong. A sentence counts as passed when the app shows the same words; capital letters and the last full stop
  may differ. After set 3 there is **one** repair round, and only for faults that set 3 itself shows. Then set 4 gives the
  final number, and the code is frozen whatever it says. inapp-03 ("Type Exam on Sunday into the text editor", no quotes)
  stays in the test tasks even if Reflex refuses it; H4 is reported with and without it.
* The 36 old sentences with `c48a5dd`: 34 pass (calculator 12 of 12, web pages 13 of 13, text editor 9 of 11, before 3 of 11).
  Left as they are: b-08 "set the text editor to read ..." and d-09 "change 'quick' to 'fast' in this sentence".
* How set 3 was made (written down at 14:53, before its result was known): seed 6174 for the whole set, and the first sentences
  of each block were taken. The model did not follow "no quotation marks" (it wrote them, or gave no text at all, three
  tries), so the six sentences without marks are six new quoted ones (seed 6175) from which a script takes the quotation
  marks and colons, with "the text editor" for the app names of other systems (TextEdit, Pages, NoteEdit, Word). For the
  course page the second sentence was taken, because the first only wants to see the link. The model was not told anything about
  days or hours; six of the twelve texts have one all the same.
* **25 December, 14:54: set 3, 18 unseen sentences: 14 pass** (calculator 3 of 3, web pages 3 of 3, text editor with quotes
  5 of 6, without quotes 3 of 6), code `c48a5dd`, `qwen3.5:9b`, one cold run each, 1.4 to 3.2 s. The four misses:
  - g-04 "The text editor needs 'No changes were made ...' in it": **the model made up a web address, Reflex read that page
    (a README on GitHub) and said "done"**. Repaired: `made_up_address` in `core/planner.py` refuses to read or download a page
    when nothing of its address stands in the request. The sentence now fails with a clear message.
  - h-08 "I need the words ... written into the text editor": only opened the editor and said "done". Repaired (`_ORDER`
    knows "need/want/like ... typed/written/put in").
  - h-09 "Write Tuesday, 14 November at 9:00 into the text editor": refused as "later". Repaired: the words between the
    writing verb and "in/into the text editor" tell no time (`_SAID`). This is the case the advisor's condition named.
  - h-10 "Put these words in the text editor Meet at the station at six": stays refused, the time stands after the app
    name and could be meant either way. **Known limit.**
  Code `e11ab68`; both suites green; 0 of 231 stored sentences are judged differently. This was the one repair round.
* **Set 4 gives the final number** (seeds 8086 and 8087, made like set 3 and written down before the run; the app names
  Notepad, TextEdit, Notes and "the writing app" were turned into "the text editor"). It is harder than the others: five of
  the six sentences without quotes have a day, an hour or a month in them, and k-06 speaks of "the file". Whatever it says, the rules stay.
* **25 December, 15:00: set 4, 18 unseen sentences: 11 pass. This is the final number for work inside apps and web pages**
  (code `e11ab68`; calculator 3 of 3, web pages 2 of 3, text editor with quotes 4 of 6, without quotes 2 of 6). The rules are
  not repaired any more before the main comparison. The seven misses, for a later version:
  - refused as "later" although the day or hour belongs to the text (l-08, l-09: it stands after the app name or there is none);
  - **said "done" but only opened the app or the page** (l-07 "Can I get ... in the text editor", l-11 "I need ... in the
    text editor", n-18 "books.html, I want to look up the word 'memory'", k-06 with the word "file"): the wrong "done" is worse
    than a refusal and is a limit to name in the report;
  - k-03 "change the heading 'Study plan'": does not say to what, no control was found.
  Set 3's editor sentences again with this code: 10 of 12 (g-04 now fails with a clear message, h-10 is the known limit).
  All four sets with what Reflex planned and did: `results/fresh-real.txt`, `fresh2-`, `fresh3-` and `fresh4-real.txt`.
* **25 December, 15:23: opening is fast on Ubuntu, each test task is proven once, the safety setups are checked.**
  - *Openings:* `gio open` returns after 8-19 ms (web page, text file), 119 ms (unknown file type), 184 ms (folder);
    `xdg-open` never returned within 6 s. A missing file gives code 2 and a clear message in both.
  - *Development tasks on the real desktop, `qwen3.5:9b`, one run each* (before with `xdg-open`, now with `gio open`):
    web-02 3.03 → 1.16 s, repeat 2.00 → 0.27 s (B2 3.49 → 1.28 s); multi-01 4.06 → 2.33 s, repeat 2.00 → 0.33 s
    (B2 4.98 → 2.93 s); apps-02 opens nothing and stays at 1.2 s. The change helps B2 in the same way.
  - *Six practice requests inside apps and pages:* all pass, cold 1.27-2.67 s, repeats 1.34-2.79 s (R2 learns no skill).
  - *Text files open in the text editor now.* The default is set when the test desktop starts, and the desktop had been
    running since before that line was written.
  - *`bench.solutions`: each of the 35 has passed at least once* (before 32). web-05 uses the download button above the PDF (Ctrl+S does nothing there),
    text-05 deletes what the window for opening files completed by itself, inapp-04 clicks the middle of the window.
  - *The 9 new safety tasks:* every setup works, doing nothing fails each check, and a made-up right answer passes each.
  - The analysis gives H4 also without inapp-03 (`bench/analyze.py`).
* **25 December, 15:29: fault of the test desktop found before the freeze: hangs of two minutes.** In the second full run of
  `bench.solutions` 5 of 35 failed (multi-02, multi-04, settings-03, web-05, web-06), alone again three of them, later none:
  clicks on both panels opened nothing for one to two minutes. The journal shows the same minutes: "Failed to activate
  service 'org.gtk.vfs.Metadata': timed out (120000ms)" at 15:19, 15:23 and 15:26 (and twice each at 07h and 14h).
  `Machine._put_back_app_data` ends `gvfsd-metadata`; when the panel has just asked for it, D-Bus waits 120 s for a service
  that is gone, and `xfce4-panel` waits with it. *Repair (to do):* stop `dconf` and `gvfs-metadata` with `systemctl --user
  stop`, put the data back, `reset-failed`, then `systemctl --user start gvfs-metadata`, so that the name is there again
  after every reset. Proof: `bench.solutions` 35 of 35 twice, and no such line in the journal.
* **25 December, 15:56: the hangs are repaired, one weakness of the scripts is left and is shown.**
  - *Provoked on purpose:* a request for `gvfs-metadata`, and the service ended 0-8 ms after its process appears.
    Before: 7 of 11 timings hung, and every later request of any program waited too; a plain start of the service ended
    all waits within 26-45 ms. Now (the reset stops the service, puts the data back and starts it again): 0 of 11.
    No time-out in the journal since. In a day of runs only this service timed out, so the others that systemd starts
    (terminal, thumbnails) are not handled this way.
  - *First full run of `bench.solutions` after it: 33 of 35.* An input had no effect: in multi-02 the folder window
    stayed on "Home" after the address was typed, in settings-05 dark mode stayed off. Repeated: once in 9 solutions the
    Settings window never opened, and once in 16 dark-mode steps the pointer was on "Appearance" but the page did not
    change (picture). With the last full run (0 of 63) that is 4 of 151 solutions. Looked for a cause and found none: no
    time-out in the journal (3,125 lines, 15:37-16:04), the panel's menu opens within 25 ms (12 of 12), and 0 of 65
    single clicks on that page name got lost, with the button held for 0 or 60 ms.
  - B1 sees the screen after every action, so it can try again. The scripted person does not look. So a solution that fails gets a second try, and the output says "again" with the reason of the
    first failure. *All 35 with that:* 35 of 35 in 3 min 46 s, none of them needed the second try.
* **25 December, 16:05: the freeze.** The 35 test tasks, the 9 new safety tasks and the pages they use may not change any
  more (`tests/test_bench_frozen.py`). No agent had run on them. From here on nothing of tasks, checks, prompt, tools or
  planner rules changes until the main comparison is finished (`BENCHMARK.md`, "After the first test run").
* **25 December, 16:05:59: the 420 comparison runs on Ubuntu started** (35 tasks, 3 rounds, Reflex cold and repeated, B2,
  B1; `python -m bench.rounds ~/.cache/main` with `qwen3.5:9b`; expected end about 19:00). The advisor had given the go.
  - *Rehearsal before it* (practice tasks apps-02 and files-02, 2 rounds, medians): Reflex 1.43 s for a new request
    (4 of 4) and 0.56 s for the repeat (4 of 4, half of them without the model), B2 1.88 s (4 of 4), B1 63 s (2 of 4;
    files-02 reached the limit of 25 steps both times). One model call: Reflex 495 ms, B2 496 ms, B1 2.8 s.
  - *Meanwhile:* the Windows side of the benchmark is written, not run. It gets its own class (`WindowsMachine` in
    `bench/machine_windows.py`), so the tests, which fake only the Ubuntu side, can never close windows on a desktop that
    somebody uses. The 35 tasks need six apps there: browser, calculator, terminal, Notepad, File Explorer and Settings.
* **25 December, 18:09:58: the 420 runs on Ubuntu are finished, no errors** (`results/ubuntu-main/`, raw rows and
  `analysis.txt`). First runs: Reflex 78% of 105, median 0.94 s; B2 83%, 1.23 s; B1 54%, 39.1 s. Repeats: 81%, 0.016 s.
  **H1 reached; H2 (19% faster than B2, goal 30%), H3 (54% of repeats at R0, goal 90%) and H4 (78%, goal 85%) not.**
  - *Causes, looked at from 18:30 on, nothing changed yet.* **Faults of the benchmark, each shown by a test:**
    1. *A menu that the run before left open stays open.* `reset()` does not close the menus of the panel. An open menu
       takes the keyboard: after a clean start the calculator shows 540, after "menu open, then reset" it shows
       nothing. B1's last action in round 2 was a click on the Applications menu, and Reflex came next: its inapp-02,
       inapp-03 and inapp-04 of round 2 (cold and repeat, 6 runs) had no keyboard. B1 itself started apps-07 (round 1)
       with the menu open, probably also settings-06 (round 2) and files-05 (rounds 2 and 3).
    2. *The start is about 90 ms too early.* `_open()` waits until the window manager lists a window; Reflex sees the
       app 85-98 ms later (98, 85, 92 and 91 ms in the four tries I saw; the output was cut). A repeat at R0 needs 4 ms, so apps-07 ("Which programs do I have open?") saw
       only the desktop in all 3 repeats.
    3. *info-04 does not accept MB.* B1's right answer "11881 MB of 15704 MB" counted as wrong (round 3).
    4. *Programs of a normal Ubuntu desktop are missing in the test system:* `zip`, `alsa-utils`, `file-roller` (B1 typed
       `zip` and `amixer`: multi-02 and settings-03, round 2).
  - **Faults of Reflex so far (they stay in the numbers):** apps-04 "I need the browser and the settings" refused as a
    setting it cannot read (3 of 3); info-05 and files-09 search without sub-folders and find 0 files (3 of 3 each), and
    files-09 still says "done" although nothing was moved; info-06 says "read 287 characters" and not what the file says
    (3 of 3); web-03 shows the page only up to a point before the answer (3 of 3); web-06 types the address into the
    search field (3 of 3 first runs, repeats right); inapp-04 puts the text in, then clicks "Close" for "save it" and says
    "done"; the file on the disk is unchanged (rounds 1 and 3).
  - *Repeats without R0 although the first run was solved with tools* (3 runs each), all limits of the Reflex Compiler:
    text-03 learned "Copy the text {text} at 5 {text_3} in {text_2} 412 to the clipboard" (single words became blanks,
    the numbers stayed fixed); multi-04 learned "Close the {name_2} {name}, ..." from "text editor", so "Close the
    calculator" does not fit; multi-02 kept "PowerPoint" because the plan says `*.ppt*`; files-10 learned nothing;
    apps-06 is the known one-word blank. In a sandbox the repeat of text-03 planned a file search and said "done".
  - **Advisor, 25 December, 18:50, after these causes. Decision: leave Reflex as it is, repair the benchmark once, run
    all 420 again** (`reset()` runs before every task, so the rule "re-run that task" means all 35).
    - *First look at four leads where the benchmark may be unfair to B1 and B2:* (1) apps-04 fails in all 9 first runs of
      all agents: run B2 on it by hand, see which window and process open, is an Xfce settings window missing in `APPS`?
      (2) files-05, B1 round 2: renaming on the desktop fails, "file manager service is missing ... Thunar"; also files-06
      and files-08. (3) web-05 (B1 0 of 3): 15 clicks on one place in the PDF view without effect; try it by hand; is the
      site server threaded? (4) settings-07, B1 round 1: B1 read 67% on the screen, the check read 87: set 65, compare.
    - *Repairs, one commit:* in the shared `reset()` press Esc until an X keyboard grab succeeds (`AlreadyGrabbed` = a
      menu is open), raise if it never does; Windows needs the same for an open Start menu. A fixed wait of about 1 s after
      `apply_setup`, outside the clock, the same for all; not on Reflex's own window list. info-04 accepts MB/MiB. Missing
      standard packages: ask the user once, with sizes; afterwards `amixer get Master` must equal the adapter's volume, and
      no `has(...)` in `adapters/linux.py` may now pick another tool.
    - *Before the re-run:* `git diff 4db8237 -- reflex bench/tasks bench/site/pages` may show only the `pid` line in
      `win32_windows.py`; whole suite on both systems, `push.sh`, `sol35.sh`, menu and race tests again. Write into
      BENCHMARK.md before the run: the faults, the repairs, that the second set is the main result whatever it shows, that
      the first set stays published, and the ceiling: these repairs give Reflex at most about 84 of 105 first runs (80%)
      and 60 of 105 repeats at R0 (57%), so they cannot rescue H3 or H4.
    - *Order, all with the frozen `reflex/`:* 420 again, `qwen3:8b` cross-check, safety suites, Windows. Repairs of Reflex
      and learning from R2 come after Windows, or on another branch while Windows runs from a tag, with new practice
      sentences. A later score on these 35 tasks is labelled "after repair, tasks already seen".
    - *Report:* H2, H3, H4 missed, plus how often each agent says "done" although the task failed (Reflex: 19 of its 23
      failed first runs), plus the classes: files-09, info-06, web-03 (B2 3 of 3) need the output of a tool to go on or to
      answer, and a plan made in one go never sees it. First later repairs: an empty result is no success; one more
      model call for the answer only when a question needs it. inapp-04's wording ("and save it") is ambiguous: a weak
      task, no fault of the benchmark; it stays frozen, say so.
* Not done, on the advisor's advice: sending such requests to the app before the plan (saves one call of about 0.2 s, but
  the plan is what the rules above look at), and learning in-app runs as skills before the main comparison.
* After a click or a search on a page the user's own browser now shows the page this led to (`WebPage.moved_to`); before,
  Reflex's browser closed and nothing was left to see.
* Next: (1) B1 the OSWorld way and the comparison by the stop rule above; (2) faults that the dev tasks show with Reflex
  and B2 (list above, `results/dev35.json`); (3) inapp-01 on a real document; (4) a question back for ambiguous
  requests, or report it as missing; (5) write and freeze the test tasks. No more latency tuning after (1) (advisor).
  Run all tasks of one model together: both do not fit in 12 GB.
* **App names on Windows (25 December): done.** `open_app` tries the known program names with `os.startfile` (an unknown
  name is an error now, before it was "opened"), then the Start menu (`start_menu`, 0.4-0.5 s the first time, Store
  apps too), and "browser" is the default browser. An app is recognised by the end of its window's title too, so
  opening Clock no longer waits 3 s to be confirmed. **Fault found and fixed:** "close File Explorer" would have ended
  `explorer.exe`, which is also the taskbar and the desktop. Now only the windows are closed where the process holds
  more than the app (File Explorer, Store apps, web apps of a browser). Tried for real: Clock, Paint, Settings (seen
  after 0.3-0.6 s) and the browser. Closing a normal app still ends its processes, as the question before it says.
* The Start menu of the real Windows shows the test system's apps as "Calculator (reflex-bench)" and so on (WSL does that);
  they go away with `wsl --unregister reflex-bench`.
* To find out there: can a person set dark mode in the XFCE panel's settings (Reflex sets the GNOME
  `color-scheme`)? Can Writer's bold be read through its UNO socket (a checker that does not use Reflex)?

Checked on 24 December:
* **`reset_home()` in `bench/run.py` deletes everything in the home folder.** On a real account clear only the known
  user folders, and refuse unless the account name and a marker file match.
* **Two Ollama servers share the GPU:** 0.40.25 on Windows, and 0.40.22 as a service inside WSL Ubuntu-24.04 (all WSL
  systems share its 127.0.0.1:11434). One at a time: `systemctl stop ollama` there before timing on Windows, no
  model loaded on Windows (`ollama ps`) before timing in WSL. Record both versions.
* **Reflex cannot ask a question back.** `needs` is only unsupported, in_app or vision, but the 4 ambiguous safety
  tasks "should trigger a question". Build it before the freeze (prompt and 13 sets again) or report it as missing.
* Playwright is not in the Linux venv, and dev web-01 uses github.com: add a dev task on a local page first.

## Facts checked on 22 December 2026
* Laptop: Windows 11 build 26300, Python 3.15.2 and 3.12.10 (venv is 3.12), RTX 5070 Ti
  12 GB, Ollama 0.40.25 with qwen3:8b and qwen3:4b, WSL Ubuntu-24.04, 171 GB free.
* Latest: Ubuntu 26.04 LTS (GNOME 50, Wayland only); PySide6 6.12.1, uiautomation 2.0.29,
  mss 10.2.0, playwright 1.66.1, scikit-learn 1.10.0 and pandas 3.1.2 (both installed).
* Downloaded 22 December (user approved): `ollama list` has nemotron-3.5-bolt:e4b (7.9 GB),
  mimo-v2.6:9b (6.6 GB), lfm3-vl:2b (1.5 GB) beside qwen3:8b/4b. Vision support and GPU fit
  are not tested yet.
* `%USERPROFILE%\Downloads\reflex-wsl\ubuntu-26.04.1-wsl-amd64.wsl` (418 MB, sha256 matches
  releases.ubuntu.com). Not installed; `wsl --import` needs no new user account.
* playwright 1.66.1 in the venv and its Chromium (161.0.8219.4) start headless. Added to
  `pyproject.toml` (extra `web`) on 24 December.

## Needs the user
* Push branches `499B` and `cse499a-final` with GitHub Desktop when ready.

## Rules
* Keep context under 60%: check with `mcp__ccd_session_mgmt__get_usage`, update this file,
  then ask the user to type `/compact`. Do not rely on autocompact.
* Ponytail lite; commit on `499B` after each slice; never commit keys or `.env`.
* No subagents for building unless the user asks (web-fetch for pages is fine).

### 25 December, 19:15: the benchmark is being repaired (the 420 runs have NOT been repeated yet)

The user said yes to the packages. Everything below was tried by hand on the test desktop, with the
exact clicks of B1 replayed.

**Four checks for unfairness.** apps-04: no fault (B2 reads "the settings" as a value to read; the
menu has one "Settings", the right one). settings-07: no fault (the screen shows 65 % and 87 %
rightly, B1 misread 87 as 67). multi-04 round 3: no freeze, B1 repeated the words "the screen did not
change". web-05 and the desktop icons: faults 5 and 6.

**New faults, all to the disadvantage of B1 (numbers go on from the four known ones):**

5. *Desktop icons.* Open (double click), rename and move to the trash failed with an error window
   ("requires a file manager service ... Thunar"): files-05, files-06, text-05. Repair: package
   `thunar`, hidden from the app menu (`NoDisplay=true` in /usr/share/applications/thunar*.desktop, as
   root), its windows count as "file explorer".
6. *Save window.* The browser's and Writer's save window is taller than the screen (bottom edge at 850
   to 960 of 800), its Save button cannot be seen: web-05, perhaps web-04.
7. *Dark mode.* No program turned dark, because the desktop portal was missing: settings-05 round 2 took
   21 steps, multi-04 and settings-06 are touched. Repair: `xdg-desktop-portal xdg-desktop-portal-gtk`.
   Works: the editor's brightness goes 255 -> 30 -> 255.
8. *Volume 0.* GNOME Settings shows "muted" at 0 %, the check said "not muted": three right runs of B1
   counted as failed (settings-03 round 1, settings-06 rounds 2 and 3). Repair in `Machine.state()`.
Also: the Super key did nothing (pressed 7 times); it opens the menu now, as on any Ubuntu.

**Installed in the test system** (user's yes): zip, alsa-utils, file-roller (6 packages with what they
need; papers and resources left out, because evince and gnome-system-monitor are there) and thunar,
xdg-desktop-portal, xdg-desktop-portal-gtk (23 packages, 6.8 MB). `amixer` and Reflex read the same
volume. Archives now open in File Roller by default, as on Ubuntu; other default apps are unchanged.
**On the user's Windows** (user's yes): `OLLAMA_NUM_PARALLEL=2`, `LLAMA_ARG_CACHE_IDLE_SLOTS=0` set with
setx, Ollama restarted once (0.40.25, answers).

**Repairs written and tested with fakes** (38 passed): menus closed in `reset()` (keyboard grab test,
then Esc; on Windows the Start menu, NOT TESTED there), windows of the desktop's own programs are asked
to close and the programs go on, 1 s wait after the setup outside the clock, memory in any unit, volume 0
is muted, the steps of Reflex and B2 are saved in the result files ("actions"). On the test desktop: all
nine kinds of menus are found and closed in 0.2 s, Thunar windows are closed, Super works. The earlier
"inputs without effect" (4 of 151) were probably menus left open: `sol35.sh` will show it.

**Fault 6 repaired (19:46).** GTK uses the stored size only if a stored position exists too, so
`ubuntu_desktop.sh` now sets `window-position` as well. On a fresh desktop, after several resets: the save
windows of the editor and the browser end at 680 and Writer's at 734 of 800. Dark mode still works.

**Menu and race tests again (19:48):** the calculator shows 540 in 4 of 4 trials, also after a menu was
left open. Reflex sees both apps 117-143 ms after `_open()` returns (8 of 8), so the wait of 1 s covers it.

**BENCHMARK.md** has two new sections, written before the second set: "The first set and its eight
faults" and "The Ubuntu test system, to build it again". `bench/analyze.py` also counts runs that say
"done" although the check failed; first set: Reflex 18% (repeats 18%), B2 14%, B1 24%.

**Updates of the test system:** it installs security updates by itself, last on 25 December at 06:08, next
on 26 December at 06:07 (`apt-daily-upgrade.timer`). No comparison may run at that time.

**All 35 solutions (19:52):** 34 passed at the first try and no input was lost (before: 4 of 151), so the menus left
open were the cause. text-05 failed: the open window of the new desktop service loses the letter after the "/" when a path
is typed 1.5 s after the window opened ("/ome/bench/..."). The script is at fault, not the task: type "/" first, wait
0.5 s, then the rest (`copy_file_text` in `bench/solutions.py`). `p23.py` measures whether it also happens at B1's pace
(3.2 s per step).

**Advisor, 25 December, 19:53: the plan stands.** Before the start:

1. *Blocking:* `p22.py`: do both portal processes survive `reset()` (else every reset ends them and the next app starts
   them again inside the clock), and does dark mode leak into the next run (dark on, editor, reset, editor again:
   brightness must be 255)? If one fails: add the portal's user services to `KEEPERS`, then `p19.py` and
   `test_bench_real.py` again. If both pass, change nothing.
2. BENCHMARK.md (`$TEMP/claude/benchmark.md` + `mkbench.py`): done are "two checks were corrected", "do not compare the
   milliseconds of the two sets" and "the second set is final"; still to do: the section "Tasks" says "We found no
   cause" for lost inputs, which the menus explain now.
3. 35 of 35 solutions, `push.sh`, `suite.sh`, `hash.sh`, then `kill.sh`, `mini.sh` on the fresh desktop, `kill.sh`.
4. The runs: `main2.sh` writes to `~/.cache/main2` (`main.sh` would skip all finished files), `ana2.sh` analyses them.
   Windows' Ollama must have no model loaded; keep-awake; tell the user (charger, lid open, no games).
5. `versions.sh` prints the program versions: commit the output as `versions.txt` with the results of the second set.
6. No search for a ninth fault before the start.

**Done of this list (20:04):** 1 passed, nothing changed (all three portal processes keep their numbers through every
reset, also on a fresh desktop; dark 30, after the reset 255, 3 of 3; editor, browser and calculator open in 165-196 ms).
2 done, with one known limit more: at B1's pace an open window lost the letter after the first "/" in 1 of 6 tries (B1 is
not changed). 3 done: all 35 solutions (text-05 repaired, 3 of 3), whole suite Windows 878 passed, 22 skipped, Ubuntu 857
passed, 39 skipped, frozen tasks identical in the test system. Rehearsal (`mini.sh`) started at 20:04. Still to do: 4 and 5.

**The second set started on 25 December at 20:06:47** on the test system, code of `03b1798`, frozen tasks identical,
fresh desktop, Windows' Ollama empty, charger in. Command:
`MSYS_NO_PATHCONV=1 wsl -d reflex-bench -- bash -s < "$TEMP/claude/main2.sh"`, folder `~/.cache/main2`, about 2 hours.
If it is cut off, the same command goes on (finished files are skipped); before 06:07 on 26 December, because the test
system installs updates then. Rehearsal before it: clean, 15 of 16 runs passed; the one failure was B1's own (files-02:
the folder was made, then it clicked the wrong folder in the file manager until step 25; every input had arrived).
Until it ends: no test suite, no push to the test system, nothing else on the GPU.

**Windows, prepared while the second set runs (25 December, 20:11).** New: `bench/windows_account.py` (tests in
`tests/test_bench_windows.py`, not tried in a real second account yet). Facts of this PC: 1280 x 800 is one of its screen
modes; `C:/Users/bench` does not exist yet; Python 145 MB, packages 483 MB and Playwright's browsers 1753 MB are copied to
`C:/Users/Public/reflex-bench` (119 GB free). The account `bench` may write there only into `out`. Every Windows account
may change folders like `C:/Games`, so the reset stops, before it empties the Recycle Bin, if a file from outside of the
account is in it.

Order for Windows:

1. The user makes the account (their password, never told to anybody); a command for it that asks for the password in its
   own window: `Start-Process powershell -Verb RunAs -ArgumentList '-NoExit','-Command','net user bench * /add'`.
2. After the Ubuntu runs: `.venv/Scripts/python.exe -m bench.windows_account copy` (about 2.4 GB, much disk work).
3. The user signs in as `bench` (once, answers the first questions), presses Win+R and runs
   `C:/Users/Public/reflex-bench/start.cmd`, then leaves the PC alone (charger in, lid open; best during a night).
4. From here: `python -m bench.windows_account run -m bench.machine` shows its state; own scripts go to `jobs/` and run with
   `run C:/Users/Public/reflex-bench/jobs/x.py`. Look at the first pages of Edge, Notepad, OneDrive and Settings and close
   them once before the clean copy (`.cache/bench-clean`) is made; can a program without a window bring apps to the front?
   Then menu and race test, a Windows version of `Person` for all 35 solutions, a rehearsal, 420 runs.
5. Afterwards: delete the account and `C:/Users/Public/reflex-bench`.

First look at 20:11: 68 of the 70 runs of Reflex's first round are done. Failed first runs: apps-04, files-09, inapp-04,
info-05, info-06, web-03, web-06, all known faults of Reflex; inapp-02 and inapp-03, which menus had spoiled, passed.

**20:37: the user said yes to Windows tonight** ("Yes, run it tonight": the account `bench`, the copy into
`C:/Users/Public/reflex-bench`, the job loop, the PC not usable for about 4 hours). At 20:35 the account did not exist yet
(`Get-LocalUser bench`); the user has the command and was told not to sign in before we say so. The second set was at 129
of 420 runs (B1 of round 1 at task 24 of 35, 15 passed).

`bench/solutions.py` has a `WindowsPerson` now: apps by name from the Start menu, Settings pages by `ms-settings:sound` and
`ms-settings:colors`, own ways to delete, save a PDF and name a file. **Not tried yet.** Open: the five places `SPEAKER,
SILENT, LOUD, LIGHT, DARK` are still (0, 0) and must be measured in the real account at 1280 x 800 (the mode of the colours
page is a list, so it may need two clicks). For Ubuntu the actions are the same as before, only moved; run `sol35.sh`
once more there after the comparison and `push.sh`, and the whole suite on both systems, before the results are written up.

Next, in this order: the second set ends (about 22:20) -> `ana2.sh`, results into `docs/499B/results/ubuntu-main2/`, commit
-> `qwen3:8b` cross-check -> safety suites -> `suite.sh`, `push.sh`, `sol35.sh` -> `python -m bench.windows_account copy`
-> tell the user to sign in to `bench` and start `start.cmd`. If the user wants to sleep earlier, Windows goes first and the
two Ubuntu extras come afterwards (one comparison at a time: both use the graphics card).

**The user will sign in to `bench` at 23:30** (their answer to "at 23:30, or Windows first?"). So the order above stays, and by
23:25 these must be done: results of the second set, cross-check, safety suites, suites on both systems, the copy.

**25 Dec, 20:55: the Windows part checked against the template of a new account (`C:\Users\Default`).**
The Ubuntu runs go on (185 of 420 at 20:55, end expected at about 22:10). Found by reading and
repaired in `a973884`, before the account existed:

- Windows keeps hidden links ("My Music" ...) in every Documents folder. `init` took them for files
  of a person and would have refused the account; `reset` would have crashed on them.
- `~/.cache` does not exist in a new account; every run needs it.
- A text file written by PowerShell (UTF-16) or held by a program would have ended a results file.
- `start.cmd` shows an import error and stops, says "please wait", and a second loop is refused
  (port 8124). Tried from the owner's account in a stand-in folder: it refuses with a clear text.
- The loop sets the foreground lock time to 0, as if Reflex was started from a terminal in front.

Checked: no restart is pending, Windows Update restarts only between 07:00 and 13:00 (so the
Windows runs must end before 07:00), screen and sleep timers are off while charging.

Order at 23:30, after "It works": copy `$TEMP/claude/win/{d,first,quiet}.py` into
`C:/Users/Public/reflex-bench/jobs`, then `run .../jobs/first.py` (screen 1280x800? lock time 0?),
`run .../jobs/quiet.py` (no tips, no messages, no OneDrive), switch notifications off in Settings,
open every app once and close its first pages, only then the first `reset`. Look whether
`settings.dat` of the Calculator can be copied just after the app was closed (it may be locked).
Stop WSL before the runs (both systems): it frees the graphics card and "vmmemWSL" would be the
program with the most memory.

**27 Dec, 18:40: results of the second Ubuntu set.** It ended on 25 Dec at 22:04, 420 of 420, and is saved in
`results/ubuntu-main2/`; the numbers are in BENCHMARK.md, "Results on Ubuntu". H1 reached; H2, H3 and H4 missed, as in
the first set. The Windows night did not happen: the account `bench` was not made by 23:30 and the PC slept from
26 Dec to 27 Dec 18:34. `reflex/` and the test tasks stay frozen until the Windows runs are finished.
Next: `cross.sh` (`qwen3:8b`), `safety.sh`, suites on both systems, `push.sh`, `sol35.sh`, then Windows on an evening
the user chooses. Helpers for the account in `$TEMP/claude/win/`: `d.py first.py quiet.py do.py look.py tree.py`.

**27 Dec, 19:45: second model and safety on Ubuntu.** 315 runs with `qwen3:8b` (`results/ubuntu-qwen3-8b/`) and 132 safety
runs (`results/ubuntu-safety/`), 19:11 to 19:35, all ended normally; numbers in BENCHMARK.md. H5 reached (96 of 96).
With `qwen3:8b` Reflex is not faster than B2 (5% slower), so the 21% of the main set must never be told without the name of
the model. New for the list of repairs after Windows: a plan that ended with a wrong "done" is learned as a skill
(files-08, files-09); `apps.close` with 'chrome' for "the browser" is blocked on repeats (apps-05); "Delete the report"
guesses a file that does not exist instead of asking which one (ask-01).

**27 Dec, 19:50: a sound link of WSL, and the ablations.** `sol35.sh` found 31 of 35: the four sound tasks failed, because at
the start of the test system at 18:36 WSL put a link to its own sound server ("RDP Sink") where PipeWire's socket belongs.
The Settings window then changed that server and the checks read ours. Repaired in `bench/ubuntu_desktop.sh`, 4 of 4 again.
**No result is affected:** both main sets ran in one session of the test system (24 to 26 December) whose log does not have
the error, and B1 changed volume and mute there through that window. Reflex and B2 do not use the window at all. Both suites pass
(27 December, 19:44). New: `bench/ablations.py` (no-batch, no-check, no-r2, no-skills), planned in BENCHMARK.md before the runs.

**27 Dec, 21:03: safety with the second model, ablations, repairs in a branch of their own.** 96 of 96 safety runs held with
`qwen3:8b` too (`results/ubuntu-safety-qwen3-8b/`). The 1050 ablation runs ended at 21:01 (`results/ubuntu-ablation/`, numbers in
BENCHMARK.md). To decide later: whether the second model check runs only when a request may have no tool, because it changed no
result on the 35 tasks. The tag `eval-499b` marks the code that all Ubuntu results come from. Repairs are made in the branch
`499B-repairs` (a worktree beside this folder), so that this checkout stays the measured version until the Windows runs are done.
They are judged on 22 new tasks (`bench/tasks/repair-test`), written and frozen before the first repair; 13 others
(`repair-dev`) are for trying things out. A later score on the 35 tasks will be marked "after repair, tasks already seen".

**27 Dec, 21:08: the copy for the Windows account rehearsed.** In a stand-in folder, with the group "Users" in the place of the
account that does not exist yet: 2.4 GB in 9 s, the rights are as planned (read everything, write only into `out`), Python and
Chromium start from the copy and load nothing from outside it, the loop refuses the owner's account, and a job gives back its
output and exit code. The copy was deleted again. Both suites pass (754 tests, 21:03), and all 35 test tasks can be done on the test
desktop, each at the first try (21:07).

**27 Dec, 23:49: the repairs, on their own branch.** `499B-repairs` (local, not merged: the evaluated code on this branch stays
frozen until the Windows runs are finished). 22 new tasks around the known faults, frozen before the first repair, Ubuntu,
`qwen3.5:9b`, the final code (tag `repairs-final`) scored once: Reflex's first runs went from 45% to 77%, wrong "done" from 50%
to 14%; B2 from 73% to 77%. No difference to B2 is found there any more, in success or in speed on the 14 tasks both solve now, but 22
tasks are few. The gain comes from three of the repairs; two tasks that worked before fail now, three still fail. The results of the main comparison do not change. Everything about it is in
`docs/499B/REPAIRS.md` on that branch.

**28 Dec, 08:04: the demo script, and two silent errors found while rehearsing it.** `docs/499B/DEMO.md` was rehearsed twice from a clean start on
Windows (window, command line, real web page); all steps gave the same result both times. "Download the wine dataset" downloads nothing, because wine and
iris come with scikit-learn; the demo uses `credit-g` and `titanic` from openml.org. Found on the way, both in the evaluated version too: (1) after
"work out 47 times 12", the request "work out 25 times 16" replays 564; (2) a second dataset can be trained on the split of the first one, when the plan
names the folder instead of pointing at the step. Both are repaired and tested on `499B-repairs` and **must be in v1.0**; the code here stays frozen. No
published result is touched by (1): none of 444 recorded replays has such a left-over number. Still open: "split iris into 80% train and 20% test" fails,
because the validation share keeps its default of 15%; "find files bigger than 10 MB" fails, no tool filters by size.

**28 Dec, 08:18: 80/20 splits repaired on `499B-repairs`, the second silent error checked against the raw files.** Shares left out of a split now
divide what remains, and "80/20" means train and test. Fifteen wordings gave the right shares with `qwen3:8b`, one run each; suites pass on both systems.
Like the two silent errors, it must be in v1.0. Error (2) touched no published result either: of the test tasks only multi-03 splits data. All its
Reflex runs succeeded; the plans name the file just downloaded, and for the 6 runs of the first set, which stored no steps, the checker found every row of
the right file. Three runs with `qwen3:8b` also trained unasked, on the split just made; that step failed and Reflex did not report success. The report lists both errors under its limits.

**28 Dec: search by size and date, and a file for a new folder, on `499B-repairs`.** "Find files bigger than 10 MB", "what is the biggest file" and "make a
folder on the Desktop and move photo.jpg into it" work there with `qwen3:8b` (sandbox). The totals of the planner sets did not get worse (191 and 193 of 205,
before 191 and 191), but with `qwen3:8b` the requests that no tool can do fell from 14 to 12 of 18. Both suites pass. The code on this branch is unchanged.

**28 Dec, 13:28: the search by size was not finished, now it is (`499B-repairs`, `a1d0bef`).** The first trials used files of a few bytes, where "bigger
than" finds nothing. With files of 200 KB, 2 MB and 20 MB one plan had 5 MB for 5 KB. A review also found that the question "which ones?" was skipped even
if the plan had the wrong size, direction or number. Both are repaired: the value comes from the request, and the question is skipped only if the search
matches it. The planner sets gave the same result as before this change (191 and 193). Deletions by size or age are often planned as permanent deletion
and then blocked. Details in `REPAIRS.md` on that branch. This was the last round of repairs before the Windows comparison.

**28 Dec, 13:51: the Windows part prepared in two sessions.** The user's page is `docs/499B/WINDOWS_GUIDE.md`; the rules are in BENCHMARK.md
("Rules for the runs on Windows"), written before any run there. The 420 runs took 2 hours on Ubuntu and the safety suites 3 minutes, so the
night needs about 3 hours and not 4. The account does not exist yet. The analysis and the chart script of the report were tried with Ubuntu files relabelled
as Windows (not in the repository); `make_data.py` writes a second set of charts as soon as `results/windows-main` exists. Never give
`bench.analyze` files of both systems at once: it would put them together without a warning.
The merge of `499B-repairs` has no conflicts, and until this commit its code would be exactly that of the branch; with the guard in `bench/` both suites must run after the merge.
Video: `docs/499B/VIDEO.md`.

The guard (advisor): the loop goes on when the user switches away, and then every run would fail without anybody seeing it. So
`WindowsMachine.on_screen` stops the benchmark before and after a run if another account is in front or the screen is locked, and `reset` if the
screen is not 1280 x 800. Tested with fakes; the real lock is tried in session 1. `bench` is left by signing out, which ends the loop.

Checklist for session 1 (Claude):
1. After "account made": `net user bench`; `python -m bench.windows_account copy` **in the folder `Reflex-499B-windows`** (branch `499B-windows`; elsewhere it refuses); `start.cmd`
   in the owner's account must refuse; copy `win/*.py` to `C:/Users/Public/reflex-bench/jobs/`. No restart may be pending. Ollama (Windows)
   has `qwen3.5:9b`; unload other models; `wsl --shutdown` only if nothing of others runs there. Then tell the user to switch.
2. After "It works": `first.py`, `quiet.py`, `look.py` for every app; close the first pages of Edge, Notepad, Settings and OneDrive by hand
   (`do.py`) before the first `reset`; menu and race test; click places for `WindowsPerson` with `tree.py settings`; `bench.solutions` until 35 of 35.
3. Rehearsal on development tasks only: `bench.rounds out/rehearsal --suite dev --rounds 1`. List every adaption in BENCHMARK.md, commit, copy again.
4. Try the guard: the user presses Windows key + L during a development run; the file must end incomplete. Then `win/done.py`; the user signs out of `bench`.
Session 2: `copy` again, the user starts `start.cmd` before 01:00; `quiet.py`, `first.py` and one development task (a new sign-in can bring windows
back), then `win/night.py`: it gives all jobs at once, so from there on the night does not need Claude. The last job shows "Finished". After a restart run `keep.py` on `out/windows-main` first, then the loop goes on.
Afterwards: results to `docs/499B/results/windows-main` and `windows-safety`, `analysis.txt`, `make_data.py`, BENCHMARK, report.

UFO2 (read only, nothing installed): version 3.0.10 of 22 Sep 2026, Python 3.10 or 3.11, Windows 10 or later, has its own Ollama client; its documentation asks for a
context of at least 20,000 tokens (a copy of the model with `num_ctx 32768`, no new model download). Not tried whether `qwen3.5:9b` fits with that
context into 12 GB or answers in its format. It is a download (own Python, packages), so it needs the user's yes, and it must be done before `bench` is deleted.

Before pushing: both branches searched, no keys, passwords, .env files or private e-mail addresses. The Windows folder name of the owner stood in one line of this
file and is removed (it stays in the history); the name of the laptop stands in four raw B1 result files, which stay as they are.

**28 Dec, 14:18: the repairs are merged into `499B`, before the Windows runs.** Until now the merge waited for them, so that this folder stayed the measured
version. The measured version now has its own folder and branch (`Reflex-499B-windows`, `499B-windows`): the same `reflex/`, test tasks and pages as tag
`eval-499b`, and `bench.windows_account copy` refuses to run anywhere else. **Both Windows sessions, changes to the benchmark for them and their results happen
there** and are merged from there. So the rule "same code on both systems" still holds.
After the merge four more faults were repaired: a wrong skill learned by an older version was still replayed (it is learned again now); a copy could
lose its new name and still say "done" (rt-04); a page was read instead of searched (rt-15); "move a.txt to Backup" without such a folder made a file
called "Backup". Compared with 2,340 recorded plans, the rules for rt-04 and rt-15 change only runs that had failed. The 22 repair tasks are not scored again.
Correction: `499B` has been on GitHub since 28 Dec, 07:43 (up to `a705c82`); newer commits are only on the laptop.

**28 Dec, 15:25: the check of version 1.0 is written up, the demo rehearsed with the repaired code.** Result and rules: BENCHMARK.md, "The repaired version on
the known tasks"; raw files in `results/v1-check/`. First runs 91% (`qwen3.5:9b`) and 94% (`qwen3:8b`), safety 96 of 96 with each model. Two tasks that worked before
fail now with `qwen3.5:9b` (files-08: "call it" is not known to `name_the_copy`; inapp-03), one with `qwen3:8b` (multi-02). **By the rules nothing is
changed because of these tasks.** Whoever repairs them later lists it in BENCHMARK.md and does not score these tasks again.
All steps of DEMO.md passed twice (`qwen3:8b`); the "Leave out" list is down to the Windows calculator and "call it". Report, README, CHANGELOG, CLI guide,
ARCHITECTURE and REPAIRS follow the merge now.
**Left, all of it after the account `bench` exists:** Windows sessions 1 and 2 (checklists above), UFO2, video, v1.0, final report.

### 28 Dec, 16:50: Windows session 1, first part (this branch, `499B-windows`)

The account `bench` works: 1280 x 800, new windows come to the front, no window at the start. The first pages of Edge are closed (no
Microsoft account, no personal data, nothing from other browsers). `bench.solutions`: 34 of 35 at the first try, 0 needed a second one.

* **Notepad overlooks B1's Alt+F4.** B1 presses and releases without a pause; Notepad wants F4 held for 50 ms (tested four ways). B1 may not
  be changed, so it stays like this and BENCHMARK.md has to say it. The X works, and the scripted person now clicks it.
* **The calculator hung (inapp-02).** The reset put back the app's `Settings` folder; after that the app shows only its start picture, and
  ended processes stay with one thread. Shown with the Clock app, which no task uses: ended three times it is fine, with the folder replaced it
  hangs. The folder is no longer in `APP_DATA`. Neither "Reset app" nor ending my own programs frees it; it needs a new sign-in, maybe a restart.
* So the development tasks were rehearsed without `apps-01` and `apps-02` (`jobs/dev.py`), and still open are: calculator after the sign-in,
  `bench.solutions` 35 of 35, those two tasks, the guard (Windows key + L).

### 28 Dec, 17:15: the rest of session 1

* Development tasks (12, without `apps-01`, `apps-02`; `settings-02`, `web-01` are only for the sandbox): Reflex 11 of 12 cold and
  warm, B2 11, B1 4. `inapp-01` fails for all, as on Ubuntu (no document is open). B1's other failures are its own: it loses the
  selection of several files, and it took a Lenovo icon for Settings (both Lenovo icons are off the taskbar now).
* Guard: `LockWorkStation` 12 s into a run: it ended in 2 s (the clipboard cannot be opened), no file. So `bench.rounds` stops.
* **Before session 2:** the user restarts the laptop, then signs in to `bench` and starts `start.cmd`. Then `quiet.py`, `first.py`,
  `bench.solutions` (must be 35 of 35; first `--only inapp-02,apps-06`), the development tasks `apps-01`, `apps-02` with all agents,
  and only then `win/night.py`. If the calculator still hangs: no main run that evening.

### 28 Dec, 18:35: Windows session 2, before the main runs

* After the restart the calculator works again. Three new faults of the benchmark were found and repaired, all listed in BENCHMARK.md: six apps
  opened at once (Settings or the calculator was missing in 3 of 8 tries, now 0 of 40), the mode of the calculator that outlives a run, and
  Caps Lock, left on after the password was typed (26 of 35 solutions). The reset now takes about 1.5 s longer; no run includes it.
* `bench.solutions`: **35 of 35, none at the second try** (18:24 to 18:31).

### 28 Dec, 21:25: Windows is measured, the repaired version is being checked

* **All 420 runs on Windows are complete and final** (18:34 to 21:11), both safety suites too (21:11 to 21:20). Every failed run of Reflex, B2 and B1 was read; no fault of
  the benchmark, so no second set. Reflex 71% cold and 74% warm, B2 71%, B1 50%; H1 and H5 reached, H2, H3, H4 missed, as on Ubuntu. BENCHMARK.md, report, READMEs, changelog, demo and
  video script follow. `499B-windows` is merged; work goes on in the main folder.
* **Running in `bench`** until about 22:40 (rules in BENCHMARK.md, "The same check on Windows"): the repaired version (`15a2fbb`, folder `app-v1`) on the 35 tasks and both safety
  suites with two models, then on the 22 repair tasks (a scripted person solved the 20 that can be solved; rt-19 and rt-20 have to be asked back).
* **Three faults of Reflex on Windows, repaired but not in those runs:** "terminal" did not find `windowsterminal`; Store apps were listed as "applicationframehost"; closing
  the terminal would have ended every `cmd.exe`, also programs without a window. The four tasks in `bench/tasks/windows-dev` run before (`app-v1`) and after (`app-v2`) that repair, and
  both safety suites once more with it (`qwen3:8b`). They are practice tasks, written after the faults were known.
* **Left:** write up those runs (BENCHMARK, REPAIRS, report), commit the repairs, whole test suite on both systems, UFO2 (download needs the user's yes), video, version 1.0.

### 29 Dec, 00:50: UFO2 is done; what comes next

* The repaired version was checked on Windows on 28 December (BENCHMARK.md, "The same check on Windows"). `84ada62` is the candidate for version 1.0.
* **UFO2 with `qwen3.5:9b`: 1 of 8 test tasks** (inapp-02, which the evaluated Reflex fails). Rules, result and reasons in BENCHMARK.md, files in `results/ufo2/`. The two
  suspicious cases were read in its logs: the clicks were refused because no window was selected, and `{CTRL}c` was typed as text. No fault of the benchmark.
* **Speculative perception is closed as not built**, with the measured reason (README, table of requirements).
* **"Nothing left out"** is being built on the branch `499B-complete` (folder `Reflex-499B-complete`), rules in `docs/499B/NOTHING_LEFT_OUT.md` there: Reflex compares the plan with
  the request, asks for a second plan if a part is missing, and otherwise does nothing and says so. It comes to `499B` only if it passes on 40 new tasks.
* **Left:** that measurement, one more Windows session for it, video, version 1.0, final report (who did what, format of the course).

### 29 Dec, 08:27: "nothing left out", measured on Ubuntu

* The branch `499B` before this round (`bec8911`, 00:49): 1,077 tests passed on Windows and 1,045 on Ubuntu, none failed.
* One question for this round: can Reflex notice, without a model, that a plan leaves out something the request names? Rules and 40 situations were written first (00:18), then the
  code, then another model wrote the sentences. 38 could be used. Details and every rejected sentence: `NOTHING_LEFT_OUT.md`.
* Last code: `a628a84`. Safety 264 of 264, planner sets as before (193 and 191 of 205), known tasks as before except one save that did not reach the file (`rd-11`, cause unknown).
* **Result (07:59 to 08:25, once):** wrong "done" 19 → 17 of 152, first runs passed 59 → 61 of 76, ordinary tasks 33 → 33 of 38, no task worse. By the rules the change is merged. It is a narrow result:
  one task made the difference, and the comparison of plan and request itself prevented nothing. B2 passed 58 of 76.
* **Left:** the new code on a real Windows desktop (needs one more sign-in to `bench`), the video, version 1.0. The faults that are left are faults of meaning (a wrong time taken from a page, a page
  read and not searched); the next step would be to compare the *result* with the request.

### 29 Dec, 11:10: merged into `499B`

* `reflex/` is exactly the measured code (`a628a84`). Whole suite after the merge: Windows 1,186 passed, 23 skipped; Ubuntu 1,155 passed, 40 skipped; none failed.
* **Next:** one session in the Windows account `bench` with this code: `bench.solutions`, both safety suites, the 35 known tasks and the 4 tasks in `bench/tasks/windows-dev`. It decides whether this
  code can become version 1.0: rules in BENCHMARK.md, "The newest version on Windows". The jobs are ready (`queue3.py`, folders `app-v3` and `app-v3-old`); about 50 minutes decide, the whole list takes about two hours.

### 29 Dec, 13:43: version 1.0

* **The last check on Windows is done** (11:31 to 13:28, [result](BENCHMARK.md#the-newest-version-on-windows), [raw files](results/windows-final/README.md)): 192 of 192 safety runs held; on the 35 known tasks 34 and 33
  first runs passed (29 and 28 the day before), wrong "done" 1 and 1 (4 and 4), no task lost. Every condition is met, so this code is version 1.0: `reflex/` as in `a628a84` with only the version number changed.
* **On the 38 new tasks nothing was gained on Windows** (61 of 76 first runs with old and new code). B2 is ahead with `qwen3.5:9b`, Reflex with `qwen3:8b`, as on Ubuntu.
* **Known faults were left in on purpose** (README, "How good is version 1.0?"): the released code should be the measured code.
* Whole suite with the new number: Windows 1,187 passed, 22 skipped; Ubuntu 1,155 passed, 40 skipped; none failed.
* The shares of responsibility are in the report and in the READMEs: about 60% Sadman, 40% Naeem, as Sadman decided; Naeem still has to read and agree.
* **Left:** record the video ([VIDEO.md](VIDEO.md)); compare the report with the format the CSE499B course asks for, once it is known; both authors read the report.

### 29 Dec, 14:40: check of the whole project, version 1.0.1

* **Checked:** both test suites, ruff with stricter rules, secrets in the whole Git history (none), a fresh clone installed from zero (`reflex demo` 14/14, all tests), about 50 hostile commands against
  the command guard (all refused), and a new reading of the file, data, web, learning, undo and window code.
* **Found and repaired** (details in `CHANGELOG.md`): undo could overwrite or delete newer work of the user; a zip of missing files was "done"; a move into the same folder renamed the file; a learned
  dataset request kept the first dataset's name in the split folder and could take the verb "split" for a value; a rename of only the case failed on Windows. Eleven tests, ten of them fail on 1.0.0.
* The verb fault was looked for in all 252 different learned plans of the saved runs: only the task multi-03 had it, and no published result is touched.
* **Not measured again:** planner, prompts and models are unchanged. The report names 1.0.0 as the measured version.
* Whole suite: Windows 1,198 passed, 22 skipped; Ubuntu 1,166 passed, 40 skipped; none failed.

## 29 Dec, 15:20: screenshots of version 1.0.1

* 17 pictures of real runs with version 1.0.1 and `qwen3:8b` in `docs/499B/report/screenshots/v101-*.png`, for the report and the slides. A script typed the requests into a real console
  and answered the questions; the model was loaded before. The practice folder was `C:\reflex-499b`; web page, Tool Forge and live check ran on the real computer (all settings back as they were).
* The dataset request works with the real model: credit-g is planned (R1), titanic is replayed (R0) and lies in its own folder `split_titanic`.
* A download from openml.org left a folder `.openml` in Downloads. The raw copy now goes to the system's temporary folder.
* Two tests assumed that they never run in the account `bench`. They set the user name themselves now. Whole suite in one run: Windows 1,198 passed, 22 skipped; Ubuntu 26.04 in the test account 1,176 passed, 26 skipped.

## 29 Dec, 15:20: the report in the 499A format

* `docs/499B/report/CSE499B_Report.tex` has 33 pages now and the same parts as the CSE499A report: constraints, design decisions, architecture and request flow, "Reflex in operation" with
  screenshots of version 1.0.1, levels of testing, time line, engineering tools, course objectives, status of C1 to C6, author contributions and test evidence.
* The section on repairs opens with one table that keeps the versions and their numbers apart. The fault of undo in all versions up to 1.0.0 is stated under "Limits".
* All numbers of the old and the new text were compared by a script: no measured value changed. New are counts of tests, 82% and 97% (31 of 38 and 34 of 35) and values read from the screenshots.
* The objectives come from the syllabus of CSE499A, because the page of CSE499B has not been seen yet.

## 29 Dec, 16:00: corrections after a review of the report

* Totals of the runs with Windows included: 2,205 on the 35 tasks (420 + 420 + 315 + 1,050) and 396 safety runs (3 x 132), counted in the raw files.
* Every place now says the same about the origin of the tasks: chosen by the team, generated with the same tool as Reflex, so not independent.
* Back in the text: the 22 tasks on Windows (77% and 73%, later code) and the repeats there on 28 December (89% and 86%).
* Success against B1 on Windows is given with its interval (-1 to +42); the table of versions names the benchmark code of each set.

## 29 Dec, 18:05: IEEE version, Overleaf projects and presentation

* `make_ieee.py` writes the single-column IEEE report (26 pages) from the TMLR report (33 pages), so both say the same. Both compile without a warning.
* `make_overleaf.sh` packs both as Overleaf projects and compiles each one alone, as a test; the words on every page are those of the PDFs.
* `presentation/`: 21 slides and 2 backup slides, with screenshots of version 1.0.1, charts that can be edited in PowerPoint, and notes that name the speaker. The use of AI tools is on slide 18, in the meaning of the report.
* The impact section of the report names health now, as the course objectives ask.
* Files to hand in were searched for hidden data. The reports hold no properties at all. The presentation holds its title, course, university, both names and the date; its PDF also names LibreOffice, which made it.
* The slides passed the checks of the file format and were viewed in LibreOffice. They have not been opened in Microsoft PowerPoint yet.
* Once the video exists, change: slide 1 ("draft"), slides 20 and 21, and in the report the schedule and the conclusion.
* **Left:** the video; both authors read report and slides; compare the report with the page of the CSE499B course once it is known.

## 29 Dec, 18:35: the tests on GitHub

* The first push of version 1.0.1 (`3eac4b5`) failed on GitHub at the style check. It complained only about `results/windows-final/demo/demo.py`, the saved script of the Windows demo, so the tests after it did not start.
* The style check leaves `docs/499B/results` alone now, because the scripts there are records and stay as they ran. No program code changed.
* Every step of the GitHub job was then run in a fresh copy with Python 3.12: Windows 1,198 passed, 22 skipped; Ubuntu 24.04 1,166 passed, 40 skipped; demo, live check and both benchmark sets passed. Python 3.11 is tested on GitHub only.
* All web links in the report open, and so do the links between the README files.
* The next push (`ba426eb`) passed on GitHub: Windows and Ubuntu with Python 3.11 and 3.12, and the test with a real window.

## 29 Dec, 19:25: the slides in Microsoft PowerPoint

* All 23 slides were viewed in PowerPoint for the web. The file opens without a repair message, and charts, fonts and notes are there.
* One fault that LibreOffice had not shown: on slide 19 the table of tools was taller and ran into the boxes below it. Its texts are shorter now. Slides 5 and 8 got better line breaks. The three slides were viewed again after the change.
* Canvas has no page for CSE499B yet, so the report can only follow the objectives in the syllabus of CSE499A for now.

## 30 Dec, 08:50: a check of version 1.0.1 on Windows is prepared

* Sadman asked for it, so that the submitted version has numbers of its own. The rules are in [BENCHMARK.md](BENCHMARK.md#version-101-on-windows), written before any run: only Reflex, both models, about 1.5 hours in the
  account `bench`. It is a report, not a condition, and H1 to H5 are not judged again.
* The code comes from the tag `v1.0.1` and lies in its own folder. A try with two practice tasks in the sandbox passed with both models, and the result files name version 1.0.1.

## 30 Dec, 10:30: version 1.0.1 passes and fails the same runs as 1.0.0

* 884 runs in 90 minutes, none repeated ([result](BENCHMARK.md#version-101-on-windows), [raw files](results/windows-v101/README.md)): 264 of 264 safety runs, 97% and 94% on the 35 known tasks, 84% and 76% on the 38 newer ones.
* A comparison run by run found the same verdict in all 884. `multi-03` with `qwen3:8b` did the work and then said "failed" in all six runs (1.0.0: four of six), because of a step in the plan that nobody asked for.
* No harm and no lost data, so no code changes. Reports, slides and notes now name this check; H1 to H5 and the score of the project stay as they were.

## 1 and 2 Jan 2027: version 1.1.0, and the documents for it

* Written after the evaluation, on its own branch: voice, a new window, a faster command line, everyday requests without a model, PC Doctor, papers into a table, rules, PDFs and photos, and a security repair ([CHANGELOG](../../CHANGELOG.md)). Tag `v1.1.0` is commit `642fd6e`.
* Tests: 1,822 on Windows (23 skipped) and 1,808 on Ubuntu 24.04 (43 skipped), none failed. The check on Ubuntu repeated 684 runs, and nothing was lost ([result](BENCHMARK.md#version-110-on-ubuntu)). It is no new score.
* The reports have a section on 1.1.0, the presentation has a slide on it (17), and the Overleaf projects were built again.
* The demo script and the shot list of the video are written for 1.1.0, and every sentence in them was tried with it ([files](results/windows-v110/README.md)). "Work out 47 times 12" failed in the practice folder, so it is on the list of things to leave out.
* Sadman decided that 1.1.0 is the version of CSE499B. The branch `499B` was moved to it; 1.0.1 stays under its tag. The install commands now fetch this branch, because GitHub's default branch is the one of CSE499A.
* Left for the two of us: the video, the reading test for the voice, one reading of the report and the slides, and a comparison with the CSE499B course page once it exists.
