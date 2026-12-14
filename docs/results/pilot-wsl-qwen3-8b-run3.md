Suite `dev`, 15 tasks, provider `ollama`, simulated wait per model call 0 ms, Reflex 0.2.0, Python 3.12.3 on Linux, 2026-12-14 17:30:27.

| Condition | Runs | Success | Median ms (95% CI) | p90 ms | Median ms, successful runs only | Model calls / task | At R0 |
|---|---|---|---|---|---|---|---|
| Reflex, cold (first run) | 15 | 93% | 811.0 (636.9–1041.8) | 1580.4 | 811.0 | 0.86 | 14% |
| Reflex, warm (repeats) | 30 | 93% | 1.1 (0.9–1.4) | 2.5 | 1.1 | 0.07 | 93% |
| B2 Tool-ReAct (first run) | 15 | 87% | 1038.1 (831.6–1367.7) | 2583.6 | 938.3 | 2.64 | 0% |
| B2 Tool-ReAct (repeats) | 30 | 93% | 1010.9 (872.7–1218.3) | 3191.9 | 1010.9 | 2.71 | 0% |

| Comparison | Median: Reflex vs B2 | Mean: Reflex vs B2 | Model calls / task: Reflex vs B2 |
|---|---|---|---|
| First runs | 811.0 vs 1038.1 ms (22% lower) | 867.1 vs 1326.8 ms (35% lower) | 0.86 vs 2.64 |
| Repeats | 1.1 vs 1010.9 ms (99.8% lower) | 56.5 vs 1364.2 ms (96% lower) | 0.07 vs 2.71 |

| Run | Reflex median ms | Reflex calls | Reflex at R0 | B2 median ms | B2 calls |
|---|---|---|---|---|---|
| 1 | 811.0 | 0.86 | 14% | 1038.1 | 2.64 |
| 2 | 1.2 | 0.07 | 93% | 1026.6 | 2.71 |
| 3 | 1.0 | 0.07 | 93% | 1010.9 | 2.71 |

| Condition | One model call, median ms | Reading the prompt | Writing the plan | Runs with a rejected plan |
|---|---|---|---|---|
| Reflex, cold (first run) | 827 | 60 | 750 | 0 |
| Reflex, warm (repeats) | 774 | 45 | 716 | 0 |
| B2 Tool-ReAct (first run) | 432 | 63 | 328 | 0 |
| B2 Tool-ReAct (repeats) | 421 | 55 | 356 | 0 |

Expected failures (need rung R2, CSE499B): inapp-01. They count in the success column and are left out of latency and model calls.

Unexpected failures: multi-01 (b2_cold: opened_paths is empty).
