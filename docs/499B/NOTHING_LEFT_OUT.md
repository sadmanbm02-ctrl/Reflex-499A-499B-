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
