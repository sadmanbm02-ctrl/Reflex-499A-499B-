Suite `dev`, 15 tasks, provider `ollama`, simulated wait per model call 0 ms, Reflex 0.2.0, Python 3.12.10 on Windows, 2026-12-14 10:30:18.

| Condition | Runs | Success | Median ms (95% CI) | p90 ms | Median ms, successful runs only | Model calls / task | At R0 |
|---|---|---|---|---|---|---|---|
| Reflex, cold (first run) | 15 | 93% | 781.6 (736.1–1008.2) | 1458.1 | 781.6 | 0.86 | 14% |
| Reflex, warm (repeats) | 30 | 93% | 3.8 (2.5–5.7) | 8.4 | 3.8 | 0.04 | 96% |
| B2 Tool-ReAct (first run) | 15 | 87% | 1074.5 (806.4–1289.8) | 3245.9 | 1071.4 | 2.64 | 0% |
| B2 Tool-ReAct (repeats) | 30 | 87% | 1089.5 (810.8–1139.8) | 3223.7 | 1055.0 | 2.64 | 0% |

| Comparison | Median: Reflex vs B2 | Mean: Reflex vs B2 | Model calls / task: Reflex vs B2 |
|---|---|---|---|
| First runs | 781.6 vs 1074.5 ms (27% lower) | 882.8 vs 1520.5 ms (42% lower) | 0.86 vs 2.64 |
| Repeats | 3.8 vs 1089.5 ms (99.6% lower) | 55.6 vs 1472.9 ms (96% lower) | 0.04 vs 2.64 |

| Run | Reflex median ms | Reflex calls | Reflex at R0 | B2 median ms | B2 calls |
|---|---|---|---|---|---|
| 1 | 781.6 | 0.86 | 14% | 1074.5 | 2.64 |
| 2 | 4.2 | 0.07 | 93% | 1098.0 | 2.64 |
| 3 | 3.8 | 0.00 | 100% | 1055.0 | 2.64 |

| Condition | One model call, median ms | Reading the prompt | Writing the plan | Runs with a rejected plan |
|---|---|---|---|---|
| Reflex, cold (first run) | 848 | 52 | 776 | 0 |
| Reflex, warm (repeats) | 772 | 56 | 682 | 0 |
| B2 Tool-ReAct (first run) | 414 | 53 | 326 | 0 |
| B2 Tool-ReAct (repeats) | 379 | 52 | 301 | 0 |

Expected failures (need rung R2, CSE499B): inapp-01. They count in the success column and are left out of latency and model calls.

Unexpected failures: multi-01 (b2_cold: opened_paths is empty); multi-01 (b2_warm: opened_paths is empty).
