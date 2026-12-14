Suite `dev`, 15 tasks, provider `ollama`, simulated wait per model call 0 ms, Reflex 0.2.0, Python 3.12.10 on Windows, 2026-12-14 10:25:32.

| Condition | Runs | Success | Median ms (95% CI) | p90 ms | Median ms, successful runs only | Model calls / task | At R0 |
|---|---|---|---|---|---|---|---|
| Reflex, cold (first run) | 15 | 87% | 859.4 (557.6–1209.9) | 1642.6 | 835.7 | 0.93 | 14% |
| Reflex, warm (repeats) | 30 | 87% | 3.5 (2.5–7.2) | 322.7 | 3.4 | 0.18 | 89% |
| B2 Tool-ReAct (first run) | 15 | 60% | 5508.7 (4993.3–8701.8) | 10225.6 | 5340.0 | 13.00 | 0% |
| B2 Tool-ReAct (repeats) | 30 | 73% | 5558.5 (4995.6–7064.9) | 10384.3 | 5467.3 | 13.00 | 0% |

| Comparison | Median: Reflex vs B2 | Mean: Reflex vs B2 | Model calls / task: Reflex vs B2 |
|---|---|---|---|
| First runs | 859.4 vs 5508.7 ms (84% lower) | 1078.0 vs 8244.2 ms (87% lower) | 0.93 vs 13.00 |
| Repeats | 3.5 vs 5558.5 ms (99.9% lower) | 348.5 vs 8151.4 ms (96% lower) | 0.18 vs 13.00 |

| Run | Reflex median ms | Reflex calls | Reflex at R0 | B2 median ms | B2 calls |
|---|---|---|---|---|---|
| 1 | 859.4 | 0.93 | 14% | 5508.7 | 13.00 |
| 2 | 4.5 | 0.21 | 86% | 5680.0 | 13.00 |
| 3 | 3.2 | 0.14 | 93% | 5558.5 | 13.00 |

| Condition | One model call, median ms | Reading the prompt | Writing the plan | Runs with a rejected plan |
|---|---|---|---|---|
| Reflex, cold (first run) | 906 | 47 | 820 | 0 |
| Reflex, warm (repeats) | 2058 | 90 | 1942 | 0 |
| B2 Tool-ReAct (first run) | 422 | 43 | 345 | 0 |
| B2 Tool-ReAct (repeats) | 422 | 41 | 349 | 0 |

Expected failures (need rung R2, CSE499B): inapp-01. They count in the success column and are left out of latency and model calls.

Unexpected failures: files-01 (b2_cold: Desktop/*.pdf: 9 != 3); files-02 (b2_cold: Desktop/CSE499/*.pdf: 40 != 4); files-02 (b2_warm: Desktop/Lab5/*.pdf: 40 != 4); files-03 (b2_cold: Documents/*: 14 != 2); info-01 (b2_cold: status failed, expected done); info-01 (b2_warm: status failed, expected done); info-02 (b2_cold: status failed, expected done); info-02 (b2_warm: status failed, expected done); multi-01 (reflex_cold: opened_paths is empty); multi-01 (reflex_warm: opened_paths is empty).
