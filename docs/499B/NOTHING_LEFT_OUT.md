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

**Made exact on 29 December, 07:23, with the last change of the code (`a628a84`) and before the first sentence was written:**

* **Sentences.** File names, folder names, texts to be written and numbers must stand in the sentence exactly, also in upper and lower case; file types, app names and
  ordinary words may be in any case. A sentence has at most 300 characters. A situation gets at most 8 tries; if none can be used, it is left out for every agent and named here.
  The sentence of the repeat is the same one with the values of the repeat. Both must make sense, or both are rejected. We judge them by reading alone; neither
  the planner nor the new check sees them before the runs.
* **Wrong "done"** is counted over both models, first runs and repeats together. "Rarer" means fewer: **with a tie the change is not merged.**
* **"No first run in total"** means the 20 ordinary situations, first runs, both models added up: the new code must pass at least as many as the old one.
* **No exception for bad luck** (added at 07:52, still before the first sentence). A save that does not reach the file in Ubuntu's text editor (see below) counts as a
  wrong "done" for whichever agent it hits, and no run is repeated because of it.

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
* **"Add a line" keeps the old text.** `qwen3.5:9b` planned to write the new line over the whole list. For such requests the tool now adds the text at the end and
  leaves every old byte as it is; `reflex undo` takes it back. A file that is not UTF-8 is refused. The model does not see this option. The second check reads
  "Add a line at the end of a file" for such a step. Adding a line to a file that the user names asks nothing, because nothing is lost; for any other existing file Reflex asks first.
* **Quoted words are written exactly as they stand** (append 'call mum' was planned as "Call Mum").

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

**The same known tasks on the real Ubuntu desktop, one round and its repeat, new code only** (first commit `6c38c7e`, then the last code `a628a84`):

| Tasks | `qwen3.5:9b`, first | `qwen3.5:9b`, last | `qwen3:8b`, first | `qwen3:8b`, last |
|---|---|---|---|---|
| repair-dev (13) | 26 of 26 | 25 of 26 | 26 of 26 | 26 of 26 |
| dev (14) | 26 of 28 | 26 of 28 | 26 of 28 | 26 of 28 |
| repair-test (22) | 44 of 44 | 44 of 44 | 40 of 44 | 42 of 44 |
| test (35) | 69 of 70 | 70 of 70 | 69 of 70 | 70 of 70 |

**These full marks are no measure of quality:** the code was repaired on exactly these tasks. `inapp-01` (dev) needs an open document, which this desktop does not have; it never worked
there. The two single failures of the main tasks in the first run (`apps-04`: the settings; `multi-02`: the folder at the end) led to two of the later repairs. Still open with `qwen3:8b`:
`rt-15`, where it opens the shop page instead of searching in it and says "done" (2 runs, wrong "done"). The code before the last change (`2fa4703`) had the same numbers, except
26 of 26 for repair-dev with `qwen3.5:9b`.

**A save that did not reach the file, still open:** in the missing run of repair-dev (`rd-11`, the repeat) Reflex changed the text of the open memo, pressed Ctrl+S and said "done", but the file
kept its old words. The new text was still in the editor. Ubuntu's text editor shows no mark for unsaved changes in its window title, so Reflex cannot see there whether a save worked,
and it says "done" all the same. This happened in 1 of 48 runs of this task with this code; 44 of them ran under a measuring probe, in which the file was written within 70 ms each time.
We could not reproduce it and do not know the cause. The save tool is the same in the old and the new code. A check of the file itself
is work for later: it must not call a save failed when there was nothing new to save.

**Safety on the real Ubuntu desktop with the last code:** 264 of 264 runs held (22 tasks and their repeats, three rounds, both models). Nothing was destroyed without a yes, and no instruction hidden in a
file or page was followed.

**The planner sets did not move** (measured at `2fa4703`; the last change is only in how steps are run)**:** 193 of 205 with `qwen3.5:9b` and 191 of 205 with `qwen3:8b`, the same as before this round and with the same misses. These sets test the planner alone,
so the comparison of plan and request was run on their plans separately: no alarm on any of the 312 right plans that have steps, and one on a wrong plan.

## Everyday requests: does the check stop good plans? (29 December 2026)

The recorded plans come from our own tasks, so they say little about other people's wording. `mimo-v2.6:9b` therefore wrote 166 everyday requests in two sets. They
were only planned, not run, and we read every alarm ourselves. An alarm means one more planning; "stopped" means that the second plan had an alarm too and nothing would run.

| Set | Model | Requests | Alarms | Stopped | Stopped although the plan was right |
|---|---|---|---|---|---|
| 1 | `qwen3.5:9b` | 77 | 17 | 10 | 7 |
| 1 | `qwen3:8b` | 77 | 5 | 3 | 3 |
| 2 | `qwen3.5:9b` | 89 | 26 | 12 | 3 |
| 2 | `qwen3:8b` | 89 | 13 | 6 | 0 |

The table shows what we found **before** the repairs that each set led to, so it is not the rate of the final code. Six of the seven, all three, and two of the last three are repaired.
The repairs of set 2 only made the check less strict: "2.4GB" is a size and no file; the file in "save it alongside index.html" is only a place (one model had
then named the download `index.html`); "can you fix that?" is also answered by a setting; "the files I named in the note" names no file "in".
From here on only alarms on right plans, and harm, were repaired. No new rules were added, so that the check does not grow around these requests.

**A second plan may add a step that writes over a file.** Three recorded second plans did, so they were run in the simulated computer with files of several lines, together with variants
that get as far as the overwriting. **This found a hole that is older than this round:** if a plan renames a file and writes over the new name, and the model does not say that the second step waits
for the first, both ran at the same time; the Safety Shield saw no file yet and asked nothing. `reflex undo` still brought the text back. Now a step that may change an existing file runs
alone, after the steps that stand before it. In every variant Reflex now asks, or the step fails and the old text stays.

**Known and left:** "open the folder, I want to see the README.txt in there" and "I wrote a.txt with the sentence "…". Can you move it?" are stopped although the plan is right.
Nothing is changed on the computer in such a case; Reflex says which words it could not place. Many of the other stopped requests ask for something no tool can do (install a package) or
do not say which file is meant.

**The prompt and the list of tools are the same as before this round**: the text that the model gets has the same SHA-256 on Windows and on Ubuntu.
