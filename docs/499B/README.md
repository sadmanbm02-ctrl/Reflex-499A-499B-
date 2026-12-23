# CSE499B work (kept separate from CSE499A)

* **499A is frozen** at commit `71d367e` (branch `cse499a-final`). Everything done for 499B is
  `git log cse499a-final..499B`.
* 499B work happens on branch `499B`; new measurements go in `docs/499B/results/`
  (`docs/results/` stays as submitted).
* **Planned dates are unchanged** from the proposal (Spring 2027, final deliverables by
  March 2027, v1.0). Work logged here carries the date it was really done.

## Planner check with all 50 tools (24 December 2026, Qwen3 8B on the laptop, one run each)

| Request set | Right tools | Median per plan | First, unseen run |
|---|---|---|---|
| Everyday requests | 23/23 | 794 ms | |
| Requests no tool covers | 14/18 | 548 ms | |
| More wordings | 18/18 | 638 ms | |
| Extra steps not asked for | 12/14 and 12/12 | 890 and 1049 ms | |
| Web and datasets | 8/8 | 1242 ms | |
| Nine new tools | 20/21 and 18/20 | 627 and 723 ms | 14/20 (second set) |
| "Later" and power requests | 17/18 | 834 ms | 16/18 |
| Reminder times | 8/8 | 638 ms | 8/8 |

The code was improved after the unseen runs, so only the last column shows how Reflex does on
requests it was not tuned on. The check compares tool names, not every argument. Files:
`results/plan-*-50tools.md` and `results/plan-*-after.md`.

## Requirements

| Source | Requirement | Status |
|---|---|---|
| Supervisor | Browse the web, download files | **Done** (`web.read`, `web.download`; click and type on a page in Reflex's own browser, limits in `docs/CLI.md`) |
| Supervisor | Download a dataset, split train/test/val, ML methods the user asks for | **Done** (`data.*`, 7 model types + k-means; images are split only) |
| Supervisor | GUI as well as CLI, low latency compared with other agents | **GUI done** (`reflex gui`); comparison with other agents not run |
| Supervisor | Basic but critical PC work; heavy tasks | Partly (33 tools from 499A; long steps stoppable; since 24 December windows, Bluetooth, power, timers and screenshots, with sleep, restart and shut down not yet run for real) |
| Supervisor | Latest Windows and Ubuntu, everything up to date | Partly (Windows 11 and WSL Ubuntu 24.04 tested; 26.04 not yet) |
| Proposal | R2 accessibility (Windows UIA, Linux AT-SPI), `inapp-01` passes | **Done** (limits in `docs/CLI.md`) |
| Proposal | R3 vision (one approved click per request) | **Done** on Windows and X11 (limits in `docs/CLI.md`) |
| Proposal | Speculative perception, B1 baseline | Not started |
| Proposal | Tool Forge | **Built** (`reflex forge`, limits in `docs/CLI.md`); forge suite: of 8 requests, 6 got a tool and 4 passed, each three times ([results](results/forge-suite.md)) |
| Proposal | Habit Radar and voice (stretch) | Not started |
| Proposal | 45+ tools | **Done**: 50 on Windows, 49 on Ubuntu (one of them, permanent delete, is always refused), plus 6 in-app, screen and web page actions the planner does not see. Limits in `docs/CLI.md` |
| Proposal | DeskBench-50 (35 frozen test tasks), safety suite, 840 runs, report, demo, v1.0 | Not started |
