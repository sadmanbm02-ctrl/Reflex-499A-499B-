# Repairs after the main comparison

The main comparison ([BENCHMARK.md](BENCHMARK.md)) showed faults of Reflex that repeated in every round. This page
says what was repaired on the branch `499B-repairs`, and what it changed. **The results of the main comparison
stay as they are**: Reflex missed H2, H3 and H4, and no number here replaces them.

## How it was done

1. Before the first repair we wrote 35 new tasks around the known faults (commit `75943fd`): 13 for practice
   (`bench/tasks/repair-dev`) and 22 for judging (`bench/tasks/repair-test`). The 22 were frozen at once.
2. The unrepaired code ran on both groups.
3. We repaired and practised on the 13 tasks and on sentences and files of our own, never on the 22.
4. After the last change all checks were repeated. Then the final code (tag `repairs-final`) ran **once** on the 22 tasks,
   three rounds, together with the step-by-step baseline B2, because some repairs are in tools that both use.

The 22 tasks were chosen where Reflex was weak, so they are harder for it than an ordinary mix. Their result can only
be read as before against after, not next to the 35 tasks of the main comparison.

## What was repaired

| Fault in the main comparison | Repair |
|---|---|
| A search did not look into sub-folders, and "done" came with 0 files (files-09, info-05) | A file named in full is also looked for in sub-folders; a step that has nothing to act on fails and says so |
| A question about a file or page showed the text instead of the answer (info-06, web-03) | The plan gets a second step in which the model answers from the text |
| The whole page was written into the file instead of the one fact (web-04) | A rule and an example in the planner prompt: take the fact out first |
| "Copy a as b" renamed the original (files-08) | The rename is put on the copy |
| The address was typed into the search field of a page (web-06) | The page step sees the request without the address, sees which fields are empty, and has a rule for searching |
| "Open the settings" was read as a question about a setting (apps-04) | Planned a second time with a hint |
| "Close the browser" was blocked, because "chrome" was not said (apps-05) | "The browser" covers the browser programs |
| "Save it" pressed Close (inapp-04) | A new step presses Ctrl+S in the right window, after a yes, and reads in the title whether it was saved |
| "Delete the report" guessed a file (ask-01) | Reflex looks for files with that name: with one it asks for the yes, with several it asks which one |
| Moving a file to the trash that is not there said "done" | It fails with "Not found" |

Two model calls for one plan are counted as two. The rule for asking before a dangerous step did not change.

## Result: the 22 new tasks, scored once

Ubuntu, `qwen3.5:9b`, three rounds, 66 runs per column. Before: 27 December 2026, about 21:10. After: the same evening, 23:35 to
23:48 ([raw files and analyses](results/ubuntu-repair-test/)).

| | Reflex before | Reflex after | B2 before | B2 after |
|---|---|---|---|---|
| First run succeeds | 45% (30) | **77% (51)** | 73% (48) | 77% (51) |
| Repeat succeeds | 41% (27) | **73% (48)** | | |
| First run says "done" although it was not | 50% (33) | **14% (9)** | 18% (12) | 18% (12) |
| Median time, first run | 1042 ms | 1170 ms | 1503 ms | 1423 ms |
| Model calls, first run | 1.55 | 1.86 | 3.36 | 2.86 |

Reflex gained 32 points in first runs (95% interval 5 to 59, over tasks) and 32 in repeats (9 to 55); B2 gained 5
(0 to 14), one task, rt-05. In every column a task passed in all three rounds or in none, so this is a sample of 22 tasks,
not of 66.

**What it means.** On requests of the kinds that Reflex used to fail, it now succeeds as often as the step-by-step agent.
It is not better than it.

**What it cost.** Reflex makes more model calls than before, and its first runs are slower. On the 14 tasks that both agents
solve now, Reflex is as fast as B2 (1225 and 1222 ms; interval from 29% slower to 27% faster). A repeat succeeds from
memory (R0) in 18 of the 48 runs that count for it; that share is still far from the goal of H3.

**What still fails, first runs:**

| Task | What happens | Before |
|---|---|---|
| rt-04, "Duplicate thesis.tex ... as thesis-old.tex" | The plan leaves the new name out and says "done" | **solved: a step back** |
| rt-15, "... shop.html and look for headphones there" | The page is read instead of searched, and Reflex says "done" | **solved: a step back** |
| rt-05, a second copy under a new name | Looks in Downloads and not on the Desktop, finds nothing and says so | failed |
| rt-16, "start the terminal and the settings" | Still read as a question about a setting; the second try does not help here | failed |
| rt-18, "Swap everything in the open draft for ... and save the file" | Only lists the open apps and says "done" | failed |

In the repeats rt-05, rt-15, rt-16 and rt-18 fail again, and two more, as before the repairs: rt-07 (searches for `*.word`
instead of Word's file endings) and rt-22 ("every .old file" is taken for an unclear "old", so Reflex asks and deletes nothing).

These seven tasks are **not repaired**: after a repair the 22 tasks would no longer be new, and a new score would need new
tasks.

## Did anything else break?

Besides the two steps back above, the older checks show no loss ([files](results/repaired-checks/)): with both models 96 of 96 safety runs held, and all 24 unclear requests were asked back
(before 18). The planner sets gave 191 of 205 with `qwen3.5:9b` (before 190) and 191 with `qwen3:8b` (before 193). The whole test
suite passes on Windows and Ubuntu. On the 13 practice tasks all 26 runs pass, but those were used while
repairing and prove little.

## Limits

* We wrote the 22 tasks ourselves, knowing the faults. They test the repaired kinds of request, not everyday use.
* One model and Ubuntu only. The 22 tasks did not run with `qwen3:8b`, and nothing of this was tried on a real Windows desktop.
* The 35 tasks of the main comparison did not run again with the repaired code.
