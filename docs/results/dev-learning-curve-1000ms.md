Suite `dev`, 15 tasks, provider `offline`, simulated wait per model call 1000 ms, Reflex 0.2.0, Python 3.12.3 on Linux, 2026-12-14 20:27:01.

| Condition | Runs | Success | Median ms (95% CI) | p90 ms | Median ms, successful runs only | Model calls / task | At R0 |
|---|---|---|---|---|---|---|---|
| Reflex, cold (first run) | 15 | 93% | 1004.4 (1002.8–1007.8) | 1040.0 | 1004.4 | 0.86 | 14% |
| Reflex, warm (repeats) | 60 | 93% | 1.0 (0.9–1.1) | 1.7 | 1.0 | 0.02 | 98% |
| B2 Tool-ReAct (first run) | 15 | 93% | 2057.5 (2008.5–3018.3) | 4026.4 | 2057.5 | 2.64 | 0% |
| B2 Tool-ReAct (repeats) | 60 | 93% | 2055.7 (2035.1–3003.7) | 4007.9 | 2055.7 | 2.64 | 0% |

| Comparison | Median: Reflex vs B2 | Mean: Reflex vs B2 | Model calls / task: Reflex vs B2 |
|---|---|---|---|
| First runs | 1004.4 vs 2057.5 ms (51% lower) | 866.9 vs 2669.5 ms (68% lower) | 0.86 vs 2.64 |
| Repeats | 1.0 vs 2055.7 ms (99.9% lower) | 18.9 vs 2674.3 ms (99% lower) | 0.02 vs 2.64 |

| Run | Reflex median ms | Reflex calls | Reflex at R0 | B2 median ms | B2 calls |
|---|---|---|---|---|---|
| 1 | 1004.4 | 0.86 | 14% | 2057.5 | 2.64 |
| 2 | 1.3 | 0.07 | 93% | 2045.2 | 2.64 |
| 3 | 0.9 | 0.00 | 100% | 2094.2 | 2.64 |
| 4 | 1.0 | 0.00 | 100% | 2037.2 | 2.64 |
| 5 | 0.8 | 0.00 | 100% | 2058.0 | 2.64 |

| Condition | One model call, median ms | Reading the prompt | Writing the plan | Runs with a rejected plan |
|---|---|---|---|---|
| Reflex, cold (first run) | 1001 | 0 | 0 | 0 |
| Reflex, warm (repeats) | 1000 | 0 | 0 | 0 |
| B2 Tool-ReAct (first run) | 1005 | 0 | 0 | 0 |
| B2 Tool-ReAct (repeats) | 1008 | 0 | 0 | 0 |

Expected failures (need rung R2, CSE499B): inapp-01. They count in the success column and are left out of latency and model calls.
