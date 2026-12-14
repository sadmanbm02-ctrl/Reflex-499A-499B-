Suite `dev`, 15 tasks, provider `ollama`, simulated wait per model call 0 ms, Reflex 0.2.0, Python 3.12.3 on Linux, 2026-12-14 17:27:39.

Note: three repeats of the same command pooled: only 15 distinct tasks, so the confidence intervals are narrower than the evidence supports.

| Condition | Runs | Success | Median ms (95% CI) | p90 ms | Median ms, successful runs only | Model calls / task | At R0 |
|---|---|---|---|---|---|---|---|
| Reflex, cold (first run) | 45 | 93% | 834.1 (753.7–937.8) | 1604.9 | 834.1 | 0.86 | 14% |
| Reflex, warm (repeats) | 90 | 93% | 1.1 (0.9–1.3) | 2.3 | 1.1 | 0.07 | 93% |
| B2 Tool-ReAct (first run) | 45 | 89% | 1037.8 (903.8–1144.7) | 2836.0 | 968.7 | 2.67 | 0% |
| B2 Tool-ReAct (repeats) | 90 | 93% | 1006.6 (906.0–1118.7) | 3246.7 | 1006.6 | 2.71 | 0% |

| Comparison | Median: Reflex vs B2 | Mean: Reflex vs B2 | Model calls / task: Reflex vs B2 |
|---|---|---|---|
| First runs | 834.1 vs 1037.8 ms (20% lower) | 872.0 vs 1365.7 ms (36% lower) | 0.86 vs 2.67 |
| Repeats | 1.1 vs 1006.6 ms (99.8% lower) | 56.4 vs 1370.1 ms (96% lower) | 0.07 vs 2.71 |

| Run | Reflex median ms | Reflex calls | Reflex at R0 | B2 median ms | B2 calls |
|---|---|---|---|---|---|
| 1 | 834.1 | 0.86 | 14% | 1037.8 | 2.67 |
| 2 | 1.2 | 0.07 | 93% | 1018.7 | 2.71 |
| 3 | 1.1 | 0.07 | 93% | 993.4 | 2.71 |

| Condition | One model call, median ms | Reading the prompt | Writing the plan | Runs with a rejected plan |
|---|---|---|---|---|
| Reflex, cold (first run) | 844 | 60 | 772 | 0 |
| Reflex, warm (repeats) | 772 | 43 | 718 | 0 |
| B2 Tool-ReAct (first run) | 442 | 63 | 345 | 0 |
| B2 Tool-ReAct (repeats) | 417 | 58 | 355 | 0 |

Expected failures (need rung R2, CSE499B): inapp-01. They count in the success column and are left out of latency and model calls.

Unexpected failures: multi-01 (b2_cold: opened_paths is empty).
