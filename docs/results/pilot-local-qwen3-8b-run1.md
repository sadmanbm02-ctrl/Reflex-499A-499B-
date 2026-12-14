Suite `dev`, 15 tasks, provider `ollama`, simulated wait per model call 0 ms, Reflex 0.2.0, Python 3.12.10 on Windows, 2026-12-14 10:28:44.

| Condition | Runs | Success | Median ms (95% CI) | p90 ms | Median ms, successful runs only | Model calls / task | At R0 |
|---|---|---|---|---|---|---|---|
| Reflex, cold (first run) | 15 | 93% | 812.1 (693.8–995.5) | 1527.9 | 812.1 | 0.86 | 14% |
| Reflex, warm (repeats) | 30 | 93% | 3.4 (2.7–4.9) | 8.8 | 3.4 | 0.04 | 96% |
| B2 Tool-ReAct (first run) | 15 | 93% | 1098.8 (820.7–1367.0) | 3833.2 | 1098.8 | 2.71 | 0% |
| B2 Tool-ReAct (repeats) | 30 | 93% | 1071.5 (852.9–1136.5) | 3811.8 | 1071.5 | 2.71 | 0% |

| Comparison | Median: Reflex vs B2 | Mean: Reflex vs B2 | Model calls / task: Reflex vs B2 |
|---|---|---|---|
| First runs | 812.1 vs 1098.8 ms (26% lower) | 887.8 vs 1572.9 ms (44% lower) | 0.86 vs 2.71 |
| Repeats | 3.4 vs 1071.5 ms (99.6% lower) | 54.9 vs 1546.2 ms (96% lower) | 0.04 vs 2.71 |

| Run | Reflex median ms | Reflex calls | Reflex at R0 | B2 median ms | B2 calls |
|---|---|---|---|---|---|
| 1 | 812.1 | 0.86 | 14% | 1098.8 | 2.71 |
| 2 | 3.6 | 0.07 | 93% | 1093.3 | 2.71 |
| 3 | 3.2 | 0.00 | 100% | 1040.1 | 2.71 |

| Condition | One model call, median ms | Reading the prompt | Writing the plan | Runs with a rejected plan |
|---|---|---|---|---|
| Reflex, cold (first run) | 854 | 51 | 764 | 0 |
| Reflex, warm (repeats) | 743 | 54 | 652 | 0 |
| B2 Tool-ReAct (first run) | 416 | 51 | 316 | 0 |
| B2 Tool-ReAct (repeats) | 387 | 51 | 303 | 0 |

Expected failures (need rung R2, CSE499B): inapp-01. They count in the success column and are left out of latency and model calls.
