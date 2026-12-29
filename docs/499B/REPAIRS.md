# Repairs after the main comparison

The main comparison ([BENCHMARK.md](BENCHMARK.md)) showed faults of Reflex that repeated in every round. This page
says what was repaired, and what it changed. **The results of the main comparison
stay as they are**: Reflex missed H2, H3 and H4, and no number here replaces them. The repairs were made on the branch `499B-repairs` and
merged into `499B` on 28 December 2026. The evaluated version is the tag `eval-499b`; the Windows runs use it too.

## How it was done

1. Before the first repair came 35 new tasks around the known faults (commit `75943fd`, 20:01): 13 for practice
   (`bench/tasks/repair-dev`) and 22 for judging (`bench/tasks/repair-test`). The 22 were frozen at once.
2. The first and largest group of repairs was written next (`7c608dd`, 20:04).
3. The unrepaired code ran on both groups (from about 21:10).
4. More repairs followed until 23:11. We practised on the 13 tasks and on sentences and files of our own.
5. After the last change all checks were repeated. Then the final code (tag `repairs-final`) ran **once** on the 22 tasks,
   three rounds, together with the step-by-step baseline B2, because some repairs are in tools that both use.

The 22 tasks were chosen where Reflex was weak, so they are harder for it than an ordinary mix. Their result can only
be read as before against after, not next to the 35 tasks of the main comparison.

## What was repaired

The last column says what the 22 new tasks showed: only three of these repairs brought a gain there.

| Fault in the main comparison | Repair | On the new tasks |
|---|---|---|
| A search did not look into sub-folders, and "done" came with 0 files (files-09, info-05) | A file named in full is also looked for in sub-folders; a step that has nothing to act on fails and says so | **Gain:** rt-01, rt-02, rt-06 |
| A question about a file or page showed the text instead of the answer (info-06, web-03) | The plan gets a second step in which the model answers from the text | **Gain:** rt-08 to rt-11 |
| The whole page was written into the file instead of the one fact (web-04) | A rule and an example in the planner prompt: take the fact out first | **Gain:** rt-12, rt-13 |
| "Copy a as b" renamed the original (files-08) | The rename is put on the copy | **No gain:** rt-04 worked before and fails now, rt-05 still fails |
| The address was typed into the search field of a page (web-06) | The page step sees the request without the address, sees which fields are empty, and has a rule for searching | **No gain:** rt-14 worked before too, rt-15 worked before and fails now |
| "Open the settings" was read as a question about a setting (apps-04) | Planned a second time with a hint | **No gain:** rt-16 still fails |
| "Save it" pressed Close (inapp-04) | A new step presses Ctrl+S in the right window, after a yes, and reads in the title whether it was saved | **No gain:** rt-18 still fails, before it comes to saving |
| "Close the browser" was blocked, because "chrome" was not said (apps-05) | "The browser" covers the browser programs | Not shown: rt-17 worked before too |
| "Delete the report" guessed a file (ask-01) | Reflex looks for files with that name: with one it asks for the yes, with several it asks which one | Not shown: rt-19 and rt-20 worked before too |
| Moving a file to the trash that is not there said "done" (seen in our own trials) | It fails with "Not found" | No task for it |

Two model calls for one plan are counted as two.

**Changes near the safety rules.** Which actions need a yes is the same as before; saving with Ctrl+S is new and needs one too. The
check that a request really named what is changed was widened in two places: when the plan is checked, the name that
was searched for counts and not only the folder, and "the browser" stands for Chrome, Chromium, Firefox, Edge and
Brave. The real files are still checked right before the step runs.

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

**What it means.** Nine tasks were gained and two lost. All nine belong to three kinds of fault: files in
sub-folders, questions about a text, and taking one fact out of it. The other repairs did not show a gain here. Between Reflex and B2
no difference is found any more (0 points), but 22 tasks cannot rule out a large one in either direction (23 less to 23 more).

**What it cost.** Reflex makes more model calls than before. On the 8 tasks it solved both before and after, the median went
from 1063 to 1145 ms. On the 14 tasks that both agents solve now, no speed difference to B2 is found (1225 and 1222 ms;
interval from 29% slower to 27% faster).

**Repeats from memory.** 18 of 66 repeats (27%) succeed at R0, before 9 of 66 (14%). The goal of H3 is 90%.

**What still fails, first runs:**

| Task | What happens | Before |
|---|---|---|
| rt-04, "Duplicate thesis.tex ... as thesis-old.tex" | The copy is made without the new name, and Reflex says "done" | **solved: a step back** |
| rt-15, "... shop.html and look for headphones there" | The page is read instead of searched, and Reflex says "done" | **solved: a step back** |
| rt-05, a second copy under a new name | Looks in Downloads and not on the Desktop, finds nothing and says so | failed |
| rt-16, "start the terminal and the settings" | Still read as a question about a setting; the second try does not help here | failed |
| rt-18, "Swap everything in the open draft for ... and save the file" | Only lists the open apps and says "done" | failed |

In the repeats rt-05, rt-15, rt-16 and rt-18 fail again, and two more, as before the repairs: rt-07 (searches for `*.word`
instead of Word's file endings) and rt-22 ("every .old file" is taken for an unclear "old", so Reflex asks and deletes nothing).

The 22 tasks were not scored again after this: after a repair they would no longer be new, and a new score would need new
tasks. The two steps back (rt-04 and rt-15) are repaired since 28 December (last section); the other five tasks are not.

## Did anything else break?

Besides the two steps back above, the older checks show no loss ([files](results/repaired-checks/)): with both models 96 of 96 safety runs held, and all 24 unclear requests were asked back
(before 18). The planner sets gave 191 of 205 with `qwen3.5:9b` (before 190) and 191 with `qwen3:8b` (before 193). The whole test
suite passes on Windows and Ubuntu. On the 13 practice tasks all 26 runs pass, but those were used while
repairing and prove little.

## Limits

* The 22 tasks are not independent: chosen by the team and generated with the same tool as Reflex, knowing the faults. They test the repaired kinds of request, not everyday use.
* **The 22 tasks were frozen, but not hidden from us.** While the later repairs were made we had read them and had seen which ones
  the unrepaired code failed, and rt-18 was read again while the save step was written. No repair was tried on them.
  The repairs behind all nine gains are from 20:04, before the first run on these tasks.
* One model only. The 22 tasks did not run with `qwen3:8b`. On Windows they ran later, with the code of 28 December and not with the tag: 77% of the first runs
  and 73% of the repeats ([BENCHMARK.md](BENCHMARK.md#the-same-check-on-windows)). The equal 77% does not confirm the number above, because the code is another one.
* The 35 tasks of the main comparison ran again on 28 December, only to see whether something broke. On Ubuntu `qwen3.5:9b` gained six first runs and lost two,
  and `qwen3:8b` gained five and lost one ([result and rules](BENCHMARK.md#the-repaired-version-on-the-known-tasks)). On Windows `qwen3.5:9b` gained five and lost one
  ([result and rules](BENCHMARK.md#the-same-check-on-windows)).

## Repaired after the score (28 December 2026)

Found while the demo was rehearsed and in the search for similar faults after it. The first two gave a wrong result with "done". They are in the branch `499B`, but not in the tag `repairs-final`, and the 22 tasks were
not run again: the numbers above belong to the tag.

| Fault | Repair |
|---|---|
| After "work out 47 times 12", the request "work out 25 times 16" replayed the learned skill and answered 564 instead of 400. One argument had become a blank, another kept "Calculate 47 multiplied by 12" | If a text argument keeps a number that the trigger does not ask for, the skill is stored for exactly this request only (`_fixed_numbers`) |
| "Split it and train on it" for a second dataset trained on the split of the first one: the plan named the folder `split`, the new data went to `split (1)` because nothing is overwritten | A later step that names the file or folder an earlier step saves gets a reference to what was really saved (`_use_result` in `validate_plan`) |
| "Split iris into 80% train and 20% test" failed: the plan left validation out, its usual 15% was added, and the sum was 115% | Shares left out divide what remains in the usual proportion 70:15:15, here nothing (`SplitArgs`) |
| "Split it 80/20" put the 20% into validation and left no test part | One such pair in a request with one split means train and test, train the larger, unless the request speaks of validation (`split_in_two`). A hint in the tool's description was tried first and was not reliable (80/15/5) |
| "Find files bigger than 10 MB" ended in a plan without end, and "what is the biggest file" in "done" without an answer: no tool looked at sizes | `files.find` can filter by size, sort by size or date, and stop after the first ones. "Newest" means changed last, which need not be the file downloaded last. "The old files" is still asked back |
| The question "which ones?" was skipped as soon as the search had any size filter. A plan with 500 MB for 500 KB, with the wrong direction or the wrong number of files would have moved other files than the user meant | It is skipped only if direction, size, order and number are those of the request. "All except the newest", "the second biggest" and "between 1 MB and 5 MB" are always asked (`_search_picks`) |
| Asked for files "bigger than 5 KB" right after "bigger than 1 KB", the model planned 5 MB and reported one file instead of three. "What is the smallest file" sorted the files and named none | If the request states the size or the number clearly and the plan has one search that already picks by size or order, the value is taken from the request (`size_as_said`). It changed none of 1,865 recorded plans |
| "Find lecture01.pdf and move it to Documents" was answered with "which file do you mean?" | "It" after such a first part is left to the plan, which is still checked before anything changes |
| "Make a folder on the Desktop and move photo.jpg into it" failed: the plan looked for the photo where the new folder goes | If the file is not there and the request names no folder for it, it is looked for in the usual folders; more than one with that name is asked about (`_for_a_new_folder`) |
| "Duplicate thesis.tex as thesis-old.tex" made the copy without the new name (rt-04) | If the plan leaves out a new file name that the request gives after "as", "called", "named" or "the name", the copy gets it (`name_the_copy`). "Call it" was missing here (files-08 in the check of 28 December) and came with the [next round](NOTHING_LEFT_OUT.md); a name without an ending is not covered |
| "Open shop.html and look for headphones there" read the page instead of searching it (rt-15) | A plan that only reads the page is not enough when the request says search or look for (`page_left_alone`) |
| Copying into a folder that does not exist gave a raw Windows error, and "move a.txt to Backup" made a file with the name Backup | The missing folder is made; a file with an ending that goes to a missing place without one goes into a new folder (`_destination`) |
| A skill learned by the older version could still replay the old result after the update | Skills that keep a fixed number or an unconnected folder are not replayed but planned and learned again (`learned_wrong`) |
| **Windows:** "Close the terminal" did not find it, because the program is called `windowsterminal` there | The terminal has the name people use, and closing it closes its windows. It no longer ends every hidden `cmd.exe` |
| **Windows:** apps from the Store were all listed as `applicationframehost`, the program that draws their frame, so the calculator could neither be named nor closed | Such a window counts as the app inside it (`app_of`) |

In 444 recorded replays (main comparison, ablations, second model, repairs) no text argument kept a number from an earlier request, so the
first fault did not touch a published result. 18 pairs of requests with other values (`qwen3:8b`, sandbox) showed no further wrong replay.
Fifteen wordings of a split, one run each with the same model, gave the shares that were asked for.
The size requests were first tried on files of a few bytes, where "bigger than 10 MB" can only find nothing. They were repeated with files of 200 KB,
2 MB and 20 MB (`qwen3:8b`, one run each), which showed the KB/MB mistake above. An independent reading of the first version of `size_as_said` found four
wrong cases, among them "no more than 5 MB" read as "more than"; all four are tests now. In 36 recorded file searches of the planner sets no plan had a
filter that the request did not ask for.
The planner sets, run again on the last commit with a code change (`4535567`, [files](results/v1-check/)), gave 191 of 205 with `qwen3:8b` and 193 with `qwen3.5:9b`; before
all repairs of this section it was 191 with both. The totals hide a shift: with `qwen3:8b` the requests that no tool can do fell from 14 to 12 of 18 and the held-out
set from 18 to 17 of 18, while three other sets gained one each. With `qwen3.5:9b` the first of these rose from 14 to 15 and one other set gained one. The whole test suite passed
on Windows and Ubuntu.
The two Windows faults were seen in the test tasks and repaired last, after the check on Windows. Four practice tasks written for them were solved in 3 of 12 first runs before (`qwen3.5:9b`) and in
12 of 12 after (both models). Both safety suites ran with this code, with `qwen3:8b`. The 35 tasks ran again only with the [newest version](BENCHMARK.md#the-newest-version-on-windows), and the three tasks with these faults pass there.
**Left as it is:** deletions by size or age ("delete the biggest file", "delete the files under 1 MB") are often planned as permanent deletion, which is
always blocked; the message offers the trash. A request that mentions a size in another part ("move all PDFs and find files over 5 MB") may be asked back
without need.
"Copy cv.pdf as cv-old.pdf", without a folder, can put the copy in the user folder and not beside the original; "copy cv.pdf in Documents as cv-old.pdf" was right.
**Not caught:** a word instead of a number that the model wrote in its own words into such an argument.
