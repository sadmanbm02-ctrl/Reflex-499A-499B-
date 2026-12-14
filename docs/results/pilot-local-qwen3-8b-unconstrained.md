Suite `dev`, 15 tasks, provider `ollama`, simulated wait per model call 0 ms, Reflex 0.2.0, Python 3.12.10 on Windows, 2026-12-14 10:33:29.

| Condition | Runs | Success | Median ms (95% CI) | p90 ms | Median ms, successful runs only | Model calls / task | At R0 |
|---|---|---|---|---|---|---|---|
| Reflex, cold (first run) | 15 | 93% | 805.5 (713.7–962.6) | 1517.9 | 805.5 | 0.86 | 14% |
| Reflex, warm (repeats) | 30 | 93% | 3.2 (2.8–4.8) | 8.2 | 3.2 | 0.04 | 96% |
| B2 Tool-ReAct (first run) | 15 | 93% | 1141.7 (861.4–1363.4) | 4242.9 | 1141.7 | 2.71 | 0% |
| B2 Tool-ReAct (repeats) | 30 | 93% | 1125.3 (797.4–1299.0) | 4127.0 | 1125.3 | 2.71 | 0% |

| Comparison | Median: Reflex vs B2 | Mean: Reflex vs B2 | Model calls / task: Reflex vs B2 |
|---|---|---|---|
| First runs | 805.5 vs 1141.7 ms (29% lower) | 896.6 vs 1609.1 ms (44% lower) | 0.86 vs 2.71 |
| Repeats | 3.2 vs 1125.3 ms (99.7% lower) | 54.0 vs 1571.9 ms (97% lower) | 0.04 vs 2.71 |

| Run | Reflex median ms | Reflex calls | Reflex at R0 | B2 median ms | B2 calls |
|---|---|---|---|---|---|
| 1 | 805.5 | 0.86 | 14% | 1141.7 | 2.71 |
| 2 | 3.8 | 0.07 | 93% | 1125.3 | 2.71 |
| 3 | 3.1 | 0.00 | 100% | 1115.0 | 2.71 |

| Condition | One model call, median ms | Reading the prompt | Writing the plan | Runs with a rejected plan |
|---|---|---|---|---|
| Reflex, cold (first run) | 868 | 49 | 794 | 0 |
| Reflex, warm (repeats) | 757 | 60 | 654 | 0 |
| B2 Tool-ReAct (first run) | 442 | 52 | 341 | 0 |
| B2 Tool-ReAct (repeats) | 403 | 51 | 317 | 0 |

Expected failures (need rung R2, CSE499B): inapp-01. They count in the success column and are left out of latency and model calls.
