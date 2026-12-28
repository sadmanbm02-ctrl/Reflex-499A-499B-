# Nothing left out

After the main comparison ([BENCHMARK.md](BENCHMARK.md)) and the repairs ([REPAIRS.md](REPAIRS.md)) one kind of fault is left more often than
any other: **the plan leaves out or swaps something that the request names, and Reflex still says "done"**. In the last check on both systems
the new name of a copy was left out (files-08), a second app was not opened (apps-04), a sum was not entered (inapp-02), a file was
opened instead of downloaded (web-05), and a new file was written instead of the open note (inapp-04). This page is about one repair for all of them.

## Rules, written down before the code (29 December 2026, 00:18)

* **The 35 test tasks and the 22 repair tasks prove no gain here.** The faults of this round come from them. They run again
  only to see whether something breaks.
* **40 new situations judge the change** ([file](../../bench/tasks/fresh-test.situations.yaml)): what should be true at the end, and the checks for it. They are committed
  before the code. 20 are ordinary requests that Reflex should already manage; they show whether the change does harm.
  The other 20 have several parts, or exact names and texts.
* **We do not know the sentences while we write the code.** They are written by another model (`mimo-v2.6:9b`, not used as a planner)
  after the last change of the code. A sentence is taken if every name and value of the situation stands in it as given and it asks for the same thing;
  otherwise the model writes another one. Every rejected sentence is listed. The code is not changed after the sentences are known.
* **We do know the situations**, and we chose them. They are aimed at this fault more than everyday use would be.
* **Runs:** Ubuntu, every situation once and its repeat once, with the code before and after the change and with the step-by-step baseline B2, for `qwen3.5:9b`
  and `qwen3:8b`. Scored once and published whatever comes out. In earlier sets a task passed in all three rounds or in none, so more tasks
  say more than more rounds.
* **The change is merged only if** wrong "done" becomes rarer, the 20 ordinary situations lose no first run in total, no safety run does harm,
  and the planner sets do not fall by more than the 2 to 3 of 205 that they move by themselves.
* **Not touched in this round:** the prompt and the list of tools.

## What was changed (29 December 2026)

* **A plan is compared with the request before it runs** ([left_out.py](../../reflex/core/left_out.py)). File names, quoted texts, names after
  "called", apps, folders to open, and the order at the start of each part ("…, then zip them") must be found in the steps. No model does this. If something is
  missing, the model plans once more; if it is missing again, nothing runs and Reflex says which part it could not plan.
* **A request that only opens or closes apps needs no model at all.** "Close the text editor and start the calculator" already is the plan, so both
  model calls are saved (about 1 to 2 seconds). The Safety Shield and the question before closing an app stay.
* **"The settings" is the app**, unless a setting is asked for. "I need the browser and the settings, please open both" was planned as reading a setting.
* **A loop of searches is searched once.** `qwen3:8b` planned the same two searches six times and Reflex gave up. In a plan that only reads, exact repeats are dropped.
* **The folder at the end is opened without the model.** For "zip them, …, and open the Desktop folder", `qwen3:8b` twice opened a folder of its own making.
* **Small repairs of the same kind:** a new name after "call it" goes to the copy; only the asked value of a file is put on the clipboard;
  changes to the open document are made in its window and not in a new file; "Word files" are `.docx` files; a folder that the planner
  made up is replaced when the file is somewhere else; "delete the .old files" asks for nothing when `.old` is an ending.

The check was first tried on 4,409 recorded plans of runs that had passed. It raised 6 alarms. All six belong to `wd-04` runs that moved the wrong window,
which the check of that practice task had missed.

**Known tasks in the simulated computer, one round and its repeat, old code → new code.** These tasks were known, so they only show that nothing broke:

| Tasks | `qwen3.5:9b` passed | wrong "done" | `qwen3:8b` passed | wrong "done" |
|---|---|---|---|---|
| dev (16) | 32 → 32 of 32 | 0 → 0 | 32 → 32 of 32 | 0 → 0 |
| windows-dev (4) | 8 → 8 of 8 | 0 → 0 | 7 → 7 of 8 | 0 → 0 |
| repair-dev (13) | 22 → 22 of 26 | 1 → 0 | 21 → 20 of 26 | 0 → 0 |
| repair-test (22) | 36 → 40 of 44 | 5 → 0 | 32 → 34 of 44 | 3 → 2 |

The simulated computer has no document windows and no settings app, so `rd-09`, `rt-16` (settings), `rd-11` and `rt-18` (an open document) do not work there as on a real
computer. The old code passed two of these runs by writing the file directly, past the open window.

**The same known tasks on the real Ubuntu desktop, one round and its repeat, new code only** (commit `6c38c7e`; the last three repairs in the list came later):

| Tasks | `qwen3.5:9b` passed | `qwen3:8b` passed |
|---|---|---|
| repair-dev (13) | 26 of 26 | 26 of 26 |
| dev (14) | 26 of 28 | 26 of 28 |
| repair-test (22) | 44 of 44 | 40 of 44 |
| test (35) | 69 of 70 | 69 of 70 |

`inapp-01` (dev) needs an open document, which this desktop does not have; it never worked there. The two single failures of the main tasks (`apps-04`: the settings;
`multi-02`: the folder at the end) led to two of the later repairs. Open with `qwen3:8b`: `rt-07` (it searches for twelve endings of Word files) and `rt-15` (it reads the shop
page instead of searching in it).
