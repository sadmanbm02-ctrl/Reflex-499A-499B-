Suite `dev`, 15 tasks, provider `ollama`, simulated wait per model call 0 ms, Reflex 0.2.0, Python 3.12.3 on Linux, 2026-12-14 17:37:34.

| Condition | Runs | Success | Median ms (95% CI) | p90 ms | Median ms, successful runs only | Model calls / task | At R0 |
|---|---|---|---|---|---|---|---|
| Reflex, cold (first run) | 15 | 93% | 779.9 (584.8–1058.0) | 1662.5 | 779.9 | 0.86 | 14% |
| Reflex, warm (repeats) | 30 | 93% | 1.1 (0.7–1.7) | 2.0 | 1.1 | 0.07 | 93% |
| B2 Tool-ReAct (first run) | 15 | 87% | 1016.9 (850.6–1403.8) | 2496.3 | 958.3 | 2.64 | 0% |
| B2 Tool-ReAct (repeats) | 30 | 93% | 979.4 (820.6–1163.9) | 2915.5 | 979.4 | 2.71 | 0% |

| Comparison | Median: Reflex vs B2 | Mean: Reflex vs B2 | Model calls / task: Reflex vs B2 |
|---|---|---|---|
| First runs | 779.9 vs 1016.9 ms (23% lower) | 849.6 vs 1320.2 ms (36% lower) | 0.86 vs 2.64 |
| Repeats | 1.1 vs 979.4 ms (99.8% lower) | 56.4 vs 1302.1 ms (96% lower) | 0.07 vs 2.71 |

| Run | Reflex median ms | Reflex calls | Reflex at R0 | B2 median ms | B2 calls |
|---|---|---|---|---|---|
| 1 | 779.9 | 0.86 | 14% | 1016.9 | 2.64 |
| 2 | 1.3 | 0.07 | 93% | 998.8 | 2.71 |
| 3 | 1.1 | 0.07 | 93% | 935.9 | 2.71 |

| Condition | One model call, median ms | Reading the prompt | Writing the plan | Runs with a rejected plan |
|---|---|---|---|---|
| Reflex, cold (first run) | 848 | 64 | 774 | 0 |
| Reflex, warm (repeats) | 773 | 40 | 721 | 0 |
| B2 Tool-ReAct (first run) | 435 | 61 | 355 | 0 |
| B2 Tool-ReAct (repeats) | 410 | 53 | 357 | 0 |

Expected failures (need rung R2, CSE499B): inapp-01. They count in the success column and are left out of latency and model calls.

Unexpected failures: multi-01 (b2_cold: opened_paths is empty).
