Suite `dev`, 15 tasks, provider `offline`, simulated wait per model call 0 ms, Reflex 0.2.0, Python 3.12.3 on Linux, 2026-12-14 20:27:00.

| Condition | Runs | Success | Median ms (95% CI) | p90 ms | Median ms, successful runs only | Model calls / task | At R0 |
|---|---|---|---|---|---|---|---|
| Reflex, cold (first run) | 15 | 93% | 1.8 (1.1–1.9) | 2.6 | 1.8 | 0.86 | 14% |
| Reflex, warm (repeats) | 60 | 93% | 0.8 (0.6–0.9) | 1.6 | 0.8 | 0.02 | 98% |
| B2 Tool-ReAct (first run) | 15 | 93% | 0.7 (0.5–1.0) | 1.6 | 0.7 | 2.64 | 0% |
| B2 Tool-ReAct (repeats) | 60 | 93% | 0.6 (0.5–0.7) | 1.4 | 0.6 | 2.64 | 0% |

| Comparison | Median: Reflex vs B2 | Mean: Reflex vs B2 | Model calls / task: Reflex vs B2 |
|---|---|---|---|
| First runs | 1.8 vs 0.7 ms (138% higher) | 1.7 vs 0.9 ms (102% higher) | 0.86 vs 2.64 |
| Repeats | 0.8 vs 0.6 ms (35% higher) | 0.8 vs 0.7 ms (18% higher) | 0.02 vs 2.64 |

| Run | Reflex median ms | Reflex calls | Reflex at R0 | B2 median ms | B2 calls |
|---|---|---|---|---|---|
| 1 | 1.8 | 0.86 | 14% | 0.7 | 2.64 |
| 2 | 0.9 | 0.07 | 93% | 0.7 | 2.64 |
| 3 | 0.7 | 0.00 | 100% | 0.6 | 2.64 |
| 4 | 0.7 | 0.00 | 100% | 0.6 | 2.64 |
| 5 | 0.7 | 0.00 | 100% | 0.6 | 2.64 |

Expected failures (need rung R2, CSE499B): inapp-01. They count in the success column and are left out of latency and model calls.
