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
