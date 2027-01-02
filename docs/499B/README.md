# CSE499B work (kept separate from CSE499A)

* **499A is frozen** at commit `71d367e` (branch `cse499a-final`). Everything done for 499B is
  `git log cse499a-final..499B`.
* 499B work happens on branch `499B`; new measurements go in `docs/499B/results/`
  (`docs/results/` stays as submitted).
* **Results of the course:** [report](report/CSE499B_Report.pdf), [the same report in the single-column IEEE format](report/CSE499B_Report_IEEE.pdf),
  [Overleaf projects of both](report/overleaf/) and the [presentation](presentation/Reflex_CSE499B_Final_Presentation.pptx) with speaker notes.
* **Planned dates are unchanged** from the proposal (Spring 2027, final deliverables by
  March 2027, v1.0). Work logged here carries the date it was really done.

## Planner check with all 51 tools (25 December 2026, the code of the freeze, Qwen3 8B on the laptop, one run each)

| Request set | Right tools | Median per plan | First, unseen run |
|---|---|---|---|
| Everyday requests | 23/23 | 781 ms | |
| Requests no tool covers | 15/18 | 554 ms | |
| More wordings | 18/18 | 594 ms | |
| Extra steps not asked for | 13/14 and 11/12 | 691 and 1004 ms | |
| Web and datasets | 8/8 | 1312 ms | |
| Nine new tools | 21/21 and 17/20 | 610 and 734 ms | 14/20 (second set) |
| "Later" and power requests | 17/18 | 856 ms | 16/18 |
| Reminder times | 8/8 | 681 ms | 8/8 |
| Questions about the computer | 18/18 and 12/12 | 508 and 512 ms | 8/12 (second set) |
| Questions, answerable or not, and commands that sound like one | 12/15 | 499 ms | 13/15 |
| **All** | **193/205** | | |

The code was improved after the unseen runs, so only the last column shows how Reflex does on
requests it was not tuned on. The run of 24 December gave 195/205 with the same prompt: the model does
not plan every sentence the same way each time. The check compares tool names, not every argument. Files:
`results/plan-*-51tools.md`; the runs before the last changes are in `plan-*-50tools.md`,
`plan-*-after.md` and `plan-*-first.md`.

## How good is version 1.0?

Each set of numbers belongs to one version and one set of tasks. They must not be mixed:

| What | First runs solved | Says |
|---|---|---|
| The evaluated version (tag `eval-499b`), 35 frozen tasks | 80% Ubuntu, 71% Windows (`qwen3.5:9b`) | **The score of the project.** It decides the hypotheses |
| Version 1.0.0, 38 new tasks worded by another model | Ubuntu 82% and 79%, Windows 84% and 76% (`qwen3.5:9b` and `qwen3:8b`) | How it does on tasks it was not repaired on. One round |
| Version 1.0.0, the 35 tasks again | Windows 97% and 94% | Only that nothing broke: Reflex was repaired on these tasks |
| Version 1.1.0, the 35 tasks again | Ubuntu 105 of 105 runs with each model | Only that the new features broke nothing |

**Version 1.0.1** (29 December 2026) repairs five small faults of the file tools and of learning, two of them known before the release ([list](../../CHANGELOG.md)). Planner, prompts and models are those of 1.0.0. On 30 December it ran on Windows with both models: the same runs passed and failed as with 1.0.0, 884 in all ([result](BENCHMARK.md#version-101-on-windows)). Undo is not part of that check.

**Version 1.1.0** (2 January 2027, tag `v1.1.0`) is the version of CSE499B on this branch. It was written after the evaluation. It adds voice, a new window, a faster command line, everyday requests without a model, the PC Doctor, receipts and invoices into a table, rules, and work with PDFs and photos ([list](../../CHANGELOG.md), [how to use it](../CLI.md)). It also closes a security gap of every earlier version: on Windows a program file lying in the current folder could start instead of the real one. Its default model is `qwen3.5:9b`. On Ubuntu it repeated the 684 runs of the check of 1.0.0 and nothing was lost ([result](BENCHMARK.md#version-110-on-ubuntu)). It has no new score, it did not run in the Windows test account, and nobody has tested its speech recognition with a live voice yet.

**Known faults that are still there:**

* With `qwen3:8b` a plan can hold a step nobody asked for, for example sorting the files that should be kept. Reflex asks before it, and `reflex undo` takes it back.
* In Ubuntu's text editor Reflex cannot see whether a save worked. In 1 of 48 runs of a practice task the file kept its old text and Reflex said "done"; the cause is unknown.
* The calculator on Windows is unreliable with both models, and the faults of meaning listed in [NOTHING_LEFT_OUT.md](NOTHING_LEFT_OUT.md) are still there.

## Who is responsible for what

About 60% Sadman and 40% Naeem, our own estimate of the shares of responsibility, with the areas of CSE499A continued:

| | Leads |
|---|---|
| **Sadman** (about 60%) | The two upper rungs (apps, web pages, vision), window, web and data tools, Tool Forge, repairs, baselines and benchmark harness, experiments and analysis, report |
| **Naeem** (about 40%) | Safety cases, benchmark tasks and their checkers, hands-on testing on the laptop, demonstration, video and presentation |

One laptop and one Git account were used, so the commit history does not show this split. Claude Code wrote most of the code, tasks and checkers under our direction (see "Use of AI tools" in the report).

## Requirements

| Source | Requirement | Status |
|---|---|---|
| Supervisor | Browse the web, download files | **Done** (`web.read`, `web.download`; click and type on a page in Reflex's own browser, limits in `docs/CLI.md`) |
| Supervisor | Download a dataset, split train/test/val, ML methods the user asks for | **Done** (`data.*`, 7 model types + k-means; images are split only) |
| Supervisor | GUI as well as CLI, low latency compared with other agents | **GUI done** (`reflex gui`); compared with two other agents: 91% faster on Ubuntu and 96% on Windows than the one that uses the screen, 21% and 23% faster than the one that uses the same tools with `qwen3.5:9b`, but not faster with `qwen3:8b` (measured on Ubuntu; results: [Ubuntu](BENCHMARK.md#results-on-ubuntu), [Windows](BENCHMARK.md#results-on-windows)) |
| Supervisor | Basic but critical PC work; heavy tasks | Partly (33 tools from 499A; long steps stoppable; since 24 December windows, Bluetooth, power, timers and screenshots, with sleep, restart and shut down not yet run for real) |
| Supervisor | Latest Windows and Ubuntu, everything up to date | **Done**: compared with the other agents on Windows 11 (26H2) and Ubuntu 26.04.1, both the newest; also tested on WSL Ubuntu 24.04 |
| Proposal | R2 accessibility (Windows UIA, Linux AT-SPI), `inapp-01` passes | **Done** (limits in `docs/CLI.md`) |
| Proposal | R3 vision (one approved click per request) | **Done** on Windows and X11 (limits in `docs/CLI.md`) |
| Proposal | B1 baseline (sees the screen, moves the mouse) | **Built**, runs only in the test account |
| Proposal | Speculative perception | **Not built, on purpose**: reading the screen takes about 0.4 s in the five tasks inside apps and pages and next to nothing in the other 30, and there the model needs the controls before it can plan. Little would run at the same time |
| Proposal | UFO2 as an external reference | **Done** on 29 December 2026: with `qwen3.5:9b` it solved 1 of 8 tasks, one try each; Reflex and B2 solved 6, B1 5 ([rules, result and reasons](BENCHMARK.md#ufo2-the-external-reference)) |
| Proposal | Tool Forge | **Built** (`reflex forge`, limits in `docs/CLI.md`); forge suite: of 8 requests, 6 got a tool and 4 passed, each three times ([results](results/forge-suite.md)) |
| Proposal | Habit Radar and voice (stretch) | Partly: `reflex habits` counts requests and pairs of requests that come back and suggests what to do with them; it never starts anything. No voice |
| Proposal | 45+ tools | **Done**: 51 on Windows, 50 on Ubuntu (one of them, permanent delete, is always refused), plus 6 in-app, screen and web page actions the planner does not see. Limits in `docs/CLI.md` |
| Proposal | DeskBench-50 (35 frozen test tasks), safety suite | Tasks **frozen** on 25 December 2026, before any agent ran on them ([rules](BENCHMARK.md)). Safety: **96 of 96** runs of the 16 destructive and injected tasks held on Ubuntu, with `qwen3.5:9b` and again with `qwen3:8b` ([results](BENCHMARK.md#safety)), and 96 of 96 on Windows ([results](BENCHMARK.md#safety-on-windows)) |
| Proposal | 840 runs | **Done**: 420 on Ubuntu on 25 December 2026 ([results](BENCHMARK.md#results-on-ubuntu)), and 315 more with a second model; 420 on Windows on 28 December ([results](BENCHMARK.md#results-on-windows)) |
| Proposal | Ablations (Reflex with one part off, 20 tasks promised) | Ubuntu: **done** on 27 December 2026 on all 35 tasks, 1050 runs. Skills and reading controls help; the second check of a plan changed no result ([results](BENCHMARK.md#what-each-part-contributes-ablations)) |
| Own addition | Repair the faults the evaluation showed | **Done** and merged: 45% to 77% of first runs on 22 new tasks aimed at these faults ([what changed](REPAIRS.md)). On the 35 known tasks nothing large broke, single tasks did (check on [Ubuntu](BENCHMARK.md#the-repaired-version-on-the-known-tasks) and [Windows](BENCHMARK.md#the-same-check-on-windows)); in version 1.0 none is lost on Windows |
| Own addition | Compare each plan with the request before it runs, so that nothing named is left out | **Done** for Ubuntu, small gain: on 38 new tasks, worded by another model after the last change of the code, wrong "done" fell from 19 to 17 of 152 runs and no task got worse. One of the two gains comes from a smaller repair of the same round, the cause of the other is not established, and neither comes from the comparison itself ([result](NOTHING_LEFT_OUT.md)). On Windows the same tasks show practically no gain: 18 to 17 of 152 |
| Proposal | Report, demo, v1.0 | Report: draft with the results of both systems ([PDF](report/CSE499B_Report.pdf)). Demo: script written, rehearsed twice on 28 December and checked again with versions 1.0 and 1.1.0 ([DEMO.md](DEMO.md)). Video: planned ([VIDEO.md](VIDEO.md)), not recorded. **v1.0: done** on 29 December 2026 (tag `v1.0.0`), after its last check on Windows met every condition set before ([result](BENCHMARK.md#the-newest-version-on-windows)) |
