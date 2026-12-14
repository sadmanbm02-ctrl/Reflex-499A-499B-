Suite `dev`, 15 tasks, provider `ollama`, simulated wait per model call 0 ms, Reflex 0.2.0, Python 3.12.10 on Windows, 2026-12-14 10:28:44.

Note: three repeats of the same command pooled (45 first runs and 90 repeats per system, but only 15 distinct tasks: the confidence intervals are narrower than the evidence supports), qwen3:8b on an RTX 5070 Ti laptop GPU.

| Condition | Runs | Success | Median ms (95% CI) | p90 ms | Median ms, successful runs only | Model calls / task | At R0 |
|---|---|---|---|---|---|---|---|
| Reflex, cold (first run) | 45 | 93% | 795.2 (751.4–926.3) | 1505.5 | 795.2 | 0.86 | 14% |
| Reflex, warm (repeats) | 90 | 93% | 3.7 (3.2–4.5) | 319.2 | 3.7 | 0.04 | 96% |
| B2 Tool-ReAct (first run) | 45 | 89% | 1072.8 (876.5–1168.7) | 3357.3 | 1071.0 | 2.67 | 0% |
| B2 Tool-ReAct (repeats) | 90 | 89% | 1085.4 (913.2–1121.6) | 3437.8 | 1075.0 | 2.67 | 0% |

| Comparison | Median: Reflex vs B2 | Mean: Reflex vs B2 | Model calls / task: Reflex vs B2 |
|---|---|---|---|
| First runs | 795.2 vs 1072.8 ms (26% lower) | 885.3 vs 1532.6 ms (42% lower) | 0.86 vs 2.67 |
| Repeats | 3.7 vs 1085.4 ms (99.6% lower) | 54.8 vs 1503.2 ms (96% lower) | 0.04 vs 2.67 |

| Run | Reflex median ms | Reflex calls | Reflex at R0 | B2 median ms | B2 calls |
|---|---|---|---|---|---|
| 1 | 795.2 | 0.86 | 14% | 1072.8 | 2.67 |
| 2 | 3.8 | 0.07 | 93% | 1101.5 | 2.67 |
| 3 | 3.2 | 0.00 | 100% | 1061.4 | 2.67 |

| Condition | One model call, median ms | Reading the prompt | Writing the plan | Runs with a rejected plan |
|---|---|---|---|---|
| Reflex, cold (first run) | 854 | 51 | 764 | 0 |
| Reflex, warm (repeats) | 756 | 56 | 675 | 0 |
| B2 Tool-ReAct (first run) | 417 | 51 | 318 | 0 |
| B2 Tool-ReAct (repeats) | 382 | 51 | 301 | 0 |

Expected failures (need rung R2, CSE499B): inapp-01. They count in the success column and are left out of latency and model calls.

Unexpected failures: multi-01 (b2_cold: opened_paths is empty); multi-01 (b2_warm: opened_paths is empty).
