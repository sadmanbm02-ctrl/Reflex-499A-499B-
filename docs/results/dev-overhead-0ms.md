Suite `dev`, 15 tasks, provider `offline`, simulated wait per model call 0 ms, Reflex 0.1.0, Python 3.13.18 on Linux, 2026-11-30 01:53:05.

| Condition | Runs | Success | Median ms (95% CI) | p90 ms | Model calls / task | At R0 |
|---|---|---|---|---|---|---|
| Reflex, cold (first run) | 15 | 93% | 1.8 (1.3–3.7) | 4.3 | 0.86 | 14% |
| Reflex, warm (repeats) | 60 | 93% | 0.9 (0.7–1.7) | 2.7 | 0.02 | 98% |
| B2 Tool-ReAct (first run) | 15 | 93% | 0.8 (0.6–1.6) | 2.1 | 2.64 | 0% |
| B2 Tool-ReAct (repeats) | 60 | 93% | 0.7 (0.6–1.0) | 1.8 | 2.64 | 0% |

| Comparison | Median: Reflex vs B2 | Mean: Reflex vs B2 | Model calls / task: Reflex vs B2 |
|---|---|---|---|
| First runs | 1.8 vs 0.8 ms (126% higher) | 2.6 vs 1.2 ms (116% higher) | 0.86 vs 2.64 |
| Repeats | 0.9 vs 0.7 ms (28% higher) | 1.4 vs 1.0 ms (34% higher) | 0.02 vs 2.64 |

| Run | Reflex median ms | Reflex calls | Reflex at R0 | B2 median ms | B2 calls |
|---|---|---|---|---|---|
| 1 | 1.8 | 0.86 | 14% | 0.8 | 2.64 |
| 2 | 1.2 | 0.07 | 93% | 0.7 | 2.64 |
| 3 | 0.8 | 0.00 | 100% | 0.7 | 2.64 |
| 4 | 0.7 | 0.00 | 100% | 0.7 | 2.64 |
| 5 | 0.8 | 0.00 | 100% | 0.7 | 2.64 |

Expected failures (need rung R2, CSE499B): inapp-01. They count in the success column and are left out of latency and model calls.
