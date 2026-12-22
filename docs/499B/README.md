# CSE499B work (kept separate from CSE499A)

* **499A is frozen** at commit `71d367e` (branch `cse499a-final`). Everything done for 499B is
  `git log cse499a-final..499b`.
* 499B work happens on branch `499b`; new measurements go in `docs/499B/results/`
  (`docs/results/` stays as submitted).
* **Planned dates are unchanged** from the proposal (Spring 2027, final deliverables by
  March 2027, v1.0). Work logged here carries the date it was really done.

## Requirements

| Source | Requirement | Status |
|---|---|---|
| Supervisor | Browse the web, download files | **Done** (`web.read`, `web.download`) |
| Supervisor | Download a dataset, split train/test/val, ML methods the user asks for | **Done** (`data.*`, 7 model types + k-means; images are split only) |
| Supervisor | GUI as well as CLI, low latency compared with other agents | Not started |
| Supervisor | Basic but critical PC work; heavy tasks | Partly (33 tools from 499A; long steps now stoppable) |
| Supervisor | Latest Windows and Ubuntu, everything up to date | Not started |
| Proposal | R2 accessibility (Windows UIA, Linux AT-SPI), `inapp-01` passes | Not started |
| Proposal | R3 vision, speculative perception, B1 baseline | Not started |
| Proposal | Tool Forge; Habit Radar and voice (stretch) | Not started |
| Proposal | 45+ tools | 41 |
| Proposal | DeskBench-50 (35 frozen test tasks), safety/forge suites, 840 runs, report, demo, v1.0 | Not started |
