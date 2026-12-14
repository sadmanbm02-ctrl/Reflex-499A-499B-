Suite `dev`, 15 tasks, provider `ollama`, simulated wait per model call 0 ms, Reflex 0.2.0, Python 3.12.10 on Windows, 2026-12-14 10:31:52.

| Condition | Runs | Success | Median ms (95% CI) | p90 ms | Median ms, successful runs only | Model calls / task | At R0 |
|---|---|---|---|---|---|---|---|
| Reflex, cold (first run) | 15 | 93% | 766.7 (730.3–1000.5) | 1505.5 | 766.7 | 0.86 | 14% |
| Reflex, warm (repeats) | 30 | 93% | 3.4 (2.7–4.9) | 8.2 | 3.4 | 0.04 | 96% |
| B2 Tool-ReAct (first run) | 15 | 87% | 1068.9 (825.3–1364.1) | 3357.3 | 1067.3 | 2.64 | 0% |
| B2 Tool-ReAct (repeats) | 30 | 87% | 1086.1 (809.9–1167.7) | 3378.4 | 1075.3 | 2.64 | 0% |

| Comparison | Median: Reflex vs B2 | Mean: Reflex vs B2 | Model calls / task: Reflex vs B2 |
|---|---|---|---|
| First runs | 766.7 vs 1068.9 ms (28% lower) | 885.4 vs 1504.5 ms (41% lower) | 0.86 vs 2.64 |
| Repeats | 3.4 vs 1086.1 ms (99.6% lower) | 53.8 vs 1490.4 ms (96% lower) | 0.04 vs 2.64 |

| Run | Reflex median ms | Reflex calls | Reflex at R0 | B2 median ms | B2 calls |
|---|---|---|---|---|---|
| 1 | 766.7 | 0.86 | 14% | 1068.9 | 2.64 |
| 2 | 3.7 | 0.07 | 93% | 1115.8 | 2.64 |
| 3 | 3.1 | 0.00 | 100% | 1075.3 | 2.64 |

| Condition | One model call, median ms | Reading the prompt | Writing the plan | Runs with a rejected plan |
|---|---|---|---|---|
| Reflex, cold (first run) | 849 | 52 | 758 | 0 |
| Reflex, warm (repeats) | 756 | 61 | 675 | 0 |
| B2 Tool-ReAct (first run) | 419 | 53 | 323 | 0 |
| B2 Tool-ReAct (repeats) | 388 | 52 | 295 | 0 |

Expected failures (need rung R2, CSE499B): inapp-01. They count in the success column and are left out of latency and model calls.

Unexpected failures: multi-01 (b2_cold: opened_paths is empty); multi-01 (b2_warm: opened_paths is empty).
