Suite `dev`, 15 tasks, provider `ollama`, simulated wait per model call 0 ms, Reflex 0.2.0, Python 3.12.3 on Linux, 2026-12-14 17:27:39.

| Condition | Runs | Success | Median ms (95% CI) | p90 ms | Median ms, successful runs only | Model calls / task | At R0 |
|---|---|---|---|---|---|---|---|
| Reflex, cold (first run) | 15 | 93% | 825.0 (630.3–1021.2) | 1604.9 | 825.0 | 0.86 | 14% |
| Reflex, warm (repeats) | 30 | 93% | 1.2 (0.8–1.6) | 1.9 | 1.2 | 0.07 | 93% |
| B2 Tool-ReAct (first run) | 15 | 87% | 1041.3 (897.2–1316.5) | 2836.0 | 997.8 | 2.64 | 0% |
| B2 Tool-ReAct (repeats) | 30 | 93% | 1024.1 (857.6–1129.5) | 3307.1 | 1024.1 | 2.71 | 0% |

| Comparison | Median: Reflex vs B2 | Mean: Reflex vs B2 | Model calls / task: Reflex vs B2 |
|---|---|---|---|
| First runs | 825.0 vs 1041.3 ms (21% lower) | 863.3 vs 1362.8 ms (37% lower) | 0.86 vs 2.64 |
| Repeats | 1.2 vs 1024.1 ms (99.8% lower) | 56.9 vs 1372.3 ms (96% lower) | 0.07 vs 2.71 |

| Run | Reflex median ms | Reflex calls | Reflex at R0 | B2 median ms | B2 calls |
|---|---|---|---|---|---|
| 1 | 825.0 | 0.86 | 14% | 1041.3 | 2.64 |
| 2 | 1.3 | 0.07 | 93% | 1048.0 | 2.71 |
| 3 | 1.1 | 0.07 | 93% | 998.9 | 2.71 |

| Condition | One model call, median ms | Reading the prompt | Writing the plan | Runs with a rejected plan |
|---|---|---|---|---|
| Reflex, cold (first run) | 859 | 61 | 785 | 0 |
| Reflex, warm (repeats) | 780 | 43 | 724 | 0 |
| B2 Tool-ReAct (first run) | 443 | 62 | 356 | 0 |
| B2 Tool-ReAct (repeats) | 416 | 60 | 344 | 0 |

Expected failures (need rung R2, CSE499B): inapp-01. They count in the success column and are left out of latency and model calls.

Unexpected failures: multi-01 (b2_cold: opened_paths is empty).
