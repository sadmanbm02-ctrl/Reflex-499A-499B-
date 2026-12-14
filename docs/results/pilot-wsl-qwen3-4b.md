Suite `dev`, 15 tasks, provider `ollama`, simulated wait per model call 0 ms, Reflex 0.2.0, Python 3.12.3 on Linux, 2026-12-14 17:35:53.

| Condition | Runs | Success | Median ms (95% CI) | p90 ms | Median ms, successful runs only | Model calls / task | At R0 |
|---|---|---|---|---|---|---|---|
| Reflex, cold (first run) | 15 | 80% | 956.1 (555.1–1271.6) | 1861.6 | 809.3 | 0.93 | 14% |
| Reflex, warm (repeats) | 30 | 87% | 1.1 (0.8–1.4) | 2.3 | 1.1 | 0.18 | 89% |
| B2 Tool-ReAct (first run) | 15 | 67% | 5374.5 (5172.1–6738.0) | 10012.2 | 5322.3 | 13.00 | 0% |
| B2 Tool-ReAct (repeats) | 30 | 67% | 5666.2 (5237.6–6257.0) | 8907.0 | 5385.2 | 13.00 | 0% |

| Comparison | Median: Reflex vs B2 | Mean: Reflex vs B2 | Model calls / task: Reflex vs B2 |
|---|---|---|---|
| First runs | 956.1 vs 5374.5 ms (82% lower) | 1146.9 vs 7210.8 ms (84% lower) | 0.93 vs 13.00 |
| Repeats | 1.1 vs 5666.2 ms (99.9% lower) | 365.9 vs 7005.9 ms (95% lower) | 0.18 vs 13.00 |

| Run | Reflex median ms | Reflex calls | Reflex at R0 | B2 median ms | B2 calls |
|---|---|---|---|---|---|
| 1 | 956.1 | 0.93 | 14% | 5374.5 | 13.00 |
| 2 | 1.2 | 0.21 | 86% | 5615.0 | 13.00 |
| 3 | 1.0 | 0.14 | 93% | 5666.2 | 13.00 |

| Condition | One model call, median ms | Reading the prompt | Writing the plan | Runs with a rejected plan |
|---|---|---|---|---|
| Reflex, cold (first run) | 965 | 63 | 890 | 0 |
| Reflex, warm (repeats) | 2402 | 106 | 2280 | 0 |
| B2 Tool-ReAct (first run) | 413 | 48 | 355 | 0 |
| B2 Tool-ReAct (repeats) | 435 | 47 | 381 | 0 |

Expected failures (need rung R2, CSE499B): inapp-01. They count in the success column and are left out of latency and model calls.

Unexpected failures: files-01 (b2_cold: Desktop/*.pdf: 6 != 3); files-01 (b2_warm: Documents/*.pdf: 6 != 3); files-02 (b2_cold: Desktop/CSE499/*.pdf: 40 != 4); files-02 (b2_warm: Desktop/Lab5/*.pdf: 40 != 4); files-03 (reflex_cold: Documents/*: 3 != 2); info-01 (b2_cold: status failed, expected done); info-01 (b2_warm: status failed, expected done); info-02 (b2_cold: status failed, expected done); info-02 (b2_warm: status failed, expected done); multi-01 (reflex_cold: opened_paths is empty); multi-01 (reflex_warm: opened_paths is empty).
