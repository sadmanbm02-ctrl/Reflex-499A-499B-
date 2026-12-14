Suite `dev`, 15 tasks, provider `ollama`, simulated wait per model call 0 ms, Reflex 0.2.0, Python 3.12.3 on Linux, 2026-12-14 17:29:03.

| Condition | Runs | Success | Median ms (95% CI) | p90 ms | Median ms, successful runs only | Model calls / task | At R0 |
|---|---|---|---|---|---|---|---|
| Reflex, cold (first run) | 15 | 93% | 847.8 (611.8–1065.2) | 1691.6 | 847.8 | 0.86 | 14% |
| Reflex, warm (repeats) | 30 | 93% | 1.1 (0.8–1.4) | 2.0 | 1.1 | 0.07 | 93% |
| B2 Tool-ReAct (first run) | 15 | 93% | 994.4 (875.8–1332.4) | 3167.3 | 994.4 | 2.71 | 0% |
| B2 Tool-ReAct (repeats) | 30 | 93% | 999.0 (887.9–1171.2) | 3173.7 | 999.0 | 2.71 | 0% |

| Comparison | Median: Reflex vs B2 | Mean: Reflex vs B2 | Model calls / task: Reflex vs B2 |
|---|---|---|---|
| First runs | 847.8 vs 994.4 ms (15% lower) | 885.5 vs 1407.6 ms (37% lower) | 0.86 vs 2.71 |
| Repeats | 1.1 vs 999.0 ms (99.8% lower) | 55.9 vs 1373.9 ms (96% lower) | 0.07 vs 2.71 |

| Run | Reflex median ms | Reflex calls | Reflex at R0 | B2 median ms | B2 calls |
|---|---|---|---|---|---|
| 1 | 847.8 | 0.86 | 14% | 994.4 | 2.71 |
| 2 | 1.2 | 0.07 | 93% | 1011.1 | 2.71 |
| 3 | 1.1 | 0.07 | 93% | 993.4 | 2.71 |

| Condition | One model call, median ms | Reading the prompt | Writing the plan | Runs with a rejected plan |
|---|---|---|---|---|
| Reflex, cold (first run) | 858 | 59 | 781 | 0 |
| Reflex, warm (repeats) | 767 | 43 | 710 | 0 |
| B2 Tool-ReAct (first run) | 442 | 62 | 346 | 0 |
| B2 Tool-ReAct (repeats) | 410 | 58 | 347 | 0 |

Expected failures (need rung R2, CSE499B): inapp-01. They count in the success column and are left out of latency and model calls.
